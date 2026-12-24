"""The light office state (0350): what the page polls every 800 ms, and the pages of what it leaves out.

`/api/state` used to carry every record of the room: each run with its whole trace, each teammate with their whole
history and every event (42 MB for a room after a day's work, deep-copied under the office lock on every poll). The
polled state now carries:

- every run without its `trace` and without the records only the workstation's selected run shows (RUN_DETAIL); a
  light run says how long its trace is (`trace_length`) and what its last entry was (`last_step`), keeps its
  configuration's model, reasoning and limits (RUN_CONFIGURATION) and its context figures (CONTEXT_FIGURES), and keeps
  its `result` only when it is the latest completed task run of its task (what the task brief shows as progress);
- every teammate without `history`: `history_length`, the last HISTORY_TAIL entries without their payloads (the voice
  reads new messages from them), the user messages still queued (`queued_entries`, the conversation's "queued" tag),
  what they last said in the room (`last_said`, the name card) and the check-ins they gave (`checkins_given`, the
  newest CHECKINS_SHOWN of `checkins_given_total`, the architect's and the manager's desks);
- the newest STATE_EVENTS events (`events_total` counts them all), a tool event's text cut to TOOL_EVENT_TEXT (the
  Events feed shows its head: "Calling x", "x finished");
- every task without the records the page never reads (TASK_UNREAD; tests/test_light_state.py fails when static/
  starts reading one).

The rest is fetched by the views that show it (static/office-data.js): a run with its trace (`/api/run`), a
teammate's history from an index on (`/api/history`) and older events (`/api/events`). Nothing here copies a trace or
a history: light records are shallow copies of the live dicts without the heavy keys, and the server serializes the
state while it holds the office lock (server.py), so nothing changes under the serializer."""

STATE_EVENTS = 300        # the newest events the polled state carries
EVENTS_PAGE = 300         # the most events one /api/events page returns
TOOL_EVENT_TEXT = 200     # a tool event's text in the state and the event pages (its result follows the head)
HISTORY_TAIL = 2          # the newest history entries of each teammate in the state
TAIL_TEXT = 4000          # their text, at most
CHECKINS_SHOWN = 8        # the check-ins a desk lists ("latest 8 of n")
STEP_TEXT = 120           # `last_step.text`, at most

# Records of a run that only the selected run's views show (the workstation's Session, Desk, Inputs and Ships read
# the whole run from /api/run). `meeting` never left the server.
RUN_DETAIL = frozenset({'board_signature', 'continuation', 'trace', 'meeting', 'browser_checks', 'program_checks', 'source_files', 'read_paths',
                        'requested_media', 'delivered_dms', 'result', 'context_records', 'context_manifest', 'experiment_index'})
RUN_CONFIGURATION = ('model', 'reasoning', 'turn_limit', 'context_tokens', 'input_context_tokens')
CONTEXT_FIGURES = ('estimated_input_tokens', 'context_tokens', 'input_context_tokens', 'response_headroom_tokens')
# Task records no view reads: recovery and review logs, the customer's answers as the team received them, handoffs,
# resumed messages, migration and restart markers. The task's current review, recovery, revisions, evidence, context
# and solution stay.
TASK_UNREAD = frozenset({'orchestration_recovery_history', 'review_history', 'answers', 'handoffs', 'architecture_review',
                         'spec_criteria', 'dm_resumes', 'deliverable_type_migrated', 'restart_note', 'architecture_round',
                         'cancellation_history', 'attempts', 'experiments'})
ENTRY_PAYLOAD = ('result', 'arguments')   # what a history tail entry leaves out


def _cut(text, limit):
    text = str(text)
    return text if len(text) <= limit else text[:limit - 1] + '…'


def last_step(trace):
    """A short summary of a trace's last entry: {kind, time, name?, text}, or None for an empty trace."""
    if not trace: return None
    entry = trace[-1]
    if not isinstance(entry, dict): return None
    text = next((entry[k] for k in ('text', 'result', 'content') if isinstance(entry.get(k), str) and entry[k].strip()), '')
    return dict(kind=entry.get('kind'), time=entry.get('time'), **({'name': entry['name']} if entry.get('name') else {}), text=_cut(text, STEP_TEXT))


def result_runs(runs):
    """The ids of the runs whose `result` the state keeps: the latest completed task run with a result of each task."""
    latest = {}
    for r in runs:
        if r.get('kind') == 'task' and r.get('status') == 'completed' and r.get('result'): latest[r.get('task_id')] = r.get('id')
    return set(latest.values())


def light_run(run, keep_result=False):
    """A run as the state carries it (see the module docstring)."""
    light = {k: v for k, v in run.items() if k not in RUN_DETAIL}
    configuration, usage = run.get('configuration'), run.get('context_usage')
    if isinstance(configuration, dict): light['configuration'] = {k: configuration[k] for k in RUN_CONFIGURATION if k in configuration}
    if isinstance(usage, dict): light['context_usage'] = {k: usage[k] for k in CONTEXT_FIGURES if k in usage}
    trace = run.get('trace') if isinstance(run.get('trace'), list) else []
    light['trace_length'] = len(trace); light['last_step'] = last_step(trace)
    if keep_result and 'result' in run: light['result'] = run['result']
    return light


def light_event(event):
    """An event as the state and the event pages carry it: a tool event's text cut to its head (`text_length` keeps
    the whole length)."""
    text = event.get('text')
    if event.get('kind') != 'tool' or not isinstance(text, str) or len(text) <= TOOL_EVENT_TEXT: return event
    return dict(event, text=_cut(text, TOOL_EVENT_TEXT), text_length=len(text))


def light_task(task):
    return {k: v for k, v in task.items() if k not in TASK_UNREAD}


def tail_entry(entry):
    light = {k: v for k, v in entry.items() if k not in ENTRY_PAYLOAD}
    if isinstance(light.get('text'), str) and len(light['text']) > TAIL_TEXT: light['text'] = _cut(light['text'], TAIL_TEXT)
    return light


def last_said(events, names):
    """{name: {text, time}} of the last room message (event kind 'agent') of each teammate in `names`."""
    found, wanted = {}, set(names)
    for e in reversed(events):
        if len(found) == len(wanted): break
        name = e.get('agent')
        if e.get('kind') == 'agent' and name in wanted and name not in found: found[name] = dict(text=e.get('text', ''), time=e.get('time'))
    return found


def checkins_given(runs, cache):
    """{name: [check-in, ...]} newest first, over every run's trace: the check-ins a manager gave (trace entries of kind
    'checkin' naming their author in `agent`), as {time, text, decision, run_id, to, task_id}. `cache` keeps each
    run's check-ins by its trace length, so a poll reads only the traces that grew."""
    given = {}
    for r in runs:
        trace = r.get('trace') if isinstance(r.get('trace'), list) else []
        hit = cache.get(r.get('id'))
        if not hit or hit[0] != len(trace):
            hit = (len(trace), [e for e in trace if isinstance(e, dict) and e.get('kind') == 'checkin' and e.get('agent')])
            cache[r.get('id')] = hit
        for e in hit[1]:
            given.setdefault(e['agent'], []).append(dict(time=e.get('time'), text=e.get('text', ''), decision=e.get('decision'), run_id=r.get('id'),
                                                         to=r.get('agent'), task_id=r.get('task_id')))
    for entries in given.values(): entries.sort(key=lambda x: str(x['time']), reverse=True)
    return given


def light_agent(agent, said=None, checkins=()):
    """A teammate as the state carries it, from the live record (the caller adds the computed fields)."""
    history = agent.get('history') or []
    light = {k: v for k, v in agent.items() if k != 'history'}
    light.update(history_length=len(history), history_tail=[tail_entry(h) for h in history[-HISTORY_TAIL:]],
                 queued_entries=[h['id'] for h in history if h.get('queued') and h.get('id')], last_said=said,
                 checkins_given=list(checkins[:CHECKINS_SHOWN]), checkins_given_total=len(checkins))
    return light


def history_page(history, after=0):
    """A teammate's history from index `after` on: {total, after, entries}."""
    after = max(0, min(int(after), len(history)))
    return dict(total=len(history), after=after, entries=history[after:])


def events_page(events, before=None, limit=EVENTS_PAGE, kinds=None):
    """Up to `limit` events older than index `before` (default: the newest events), oldest first, optionally only of
    `kinds`: {total, start, start_time, events, more}, each event with its `index`. `start` is the index of the oldest
    event the page looked at (the next page's `before`) and `start_time` its time; `more` says whether older events
    remain to look at."""
    total = len(events)
    before = total if before is None else max(0, min(int(before), total))
    limit = max(1, min(int(limit), EVENTS_PAGE))
    page, index = [], before
    while index > 0 and len(page) < limit:
        index -= 1
        e = events[index]
        if not kinds or e.get('kind') in kinds: page.append(dict(light_event(e), index=index))
    page.reverse()
    return dict(total=total, start=index, start_time=events[index].get('time') if index < total else None, events=page, more=index > 0)
