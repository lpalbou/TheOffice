"""Usage statistics of a room and of each teammate (0300): model tokens, tasks created and solved, and the room's
elapsed time without its pauses. Pure functions over a room's saved records; engine.Office keeps the records.

Tokens. Every model turn's usage (`response.usage`: a dict or an object, with `input_tokens` or `prompt_tokens` and
`output_tokens` or `completion_tokens`) is added as it arrives to the run's `usage` and to the room's running totals
`project['usage']` ({input_tokens, output_tokens, turns, agents: {name: {input_tokens, output_tokens, turns, runs}}}),
so the totals never need a scan of the runs. A turn without usage counts as a turn with 0 tokens.

Tasks. Counted from the board, never kept as counters: the room created every task on it; solved = done (accepted by
the customer or completed inside the team), open = neither done nor cancelled. A teammate created the tasks whose
`created_by` names them ('customer' and 'office' are the other creators) and solved the done tasks whose `solved_by`
(else owner) names them.

Elapsed time. Wall-clock from `project['created']` to now, or to `closed_at` while the room is closed, minus the spans
of `project['pause_log']` ([{from, to}], an open pause has no `to`; a room's closed spans are logged there too, with
`kind: "closed"`, when it is reopened). Time the office server was not running counts: the room existed.
"""
from datetime import datetime, timezone, timedelta

def activity_periods(tasks, runs, at=None):
    """Current local day and rolling seven days, using recorded completion times."""
    at = at or datetime.now().astimezone()
    day = at.replace(hour=0, minute=0, second=0, microsecond=0)
    result = {}
    for name, start in (('today', day), ('week', at - timedelta(days=7))):
        def within(value):
            stamp = _stamp(value)
            return bool(stamp and start <= stamp <= at)
        result[name] = dict(solved=sum(t.get('state') == 'done' and within(t.get('solved_at')) for t in tasks),
                            runs=sum(r.get('status') == 'completed' and within(r.get('finished')) for r in runs.values()))
    return result

INPUT_FIELDS = ('input_tokens', 'prompt_tokens')
OUTPUT_FIELDS = ('output_tokens', 'completion_tokens')
NO_TASKS = ('dm', 'review', 'meeting')   # run kinds whose create_task is refused
CREATORS = ('customer', 'office')   # who else creates tasks: the + Task dialog and the customer's requests; the office itself


def _stamp(value):
    try: parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError): return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _count(value):
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0


def turn_tokens(usage):
    """(input, output) tokens of one model turn's usage, a dict or an object; the first positive of `input_tokens` /
    `prompt_tokens` and of `output_tokens` / `completion_tokens`. No usage, or no such field, counts 0."""
    if usage is None: return 0, 0
    def first(names):
        for name in names:
            value = _count(usage.get(name) if isinstance(usage, dict) else getattr(usage, name, None))
            if value: return value
        return 0
    return first(INPUT_FIELDS), first(OUTPUT_FIELDS)


def empty_usage():
    return dict(input_tokens=0, output_tokens=0, turns=0, agents={})


def _agent_totals(usage, name):
    return usage.setdefault('agents', {}).setdefault(name, dict(input_tokens=0, output_tokens=0, turns=0, runs=0))


def _add(record, inp, out, turns=1):
    record['input_tokens'] = record.get('input_tokens', 0) + inp
    record['output_tokens'] = record.get('output_tokens', 0) + out
    record['turns'] = record.get('turns', 0) + turns


def add_turn(usage, name, turn_usage, run=None):
    """Add one model turn of teammate `name` to the room's totals `usage` (project['usage']) and, for a turn of a run,
    to run['usage'] ({input_tokens, output_tokens, turns}); the run counts in the teammate's `runs` at its first turn.
    A check-in answered for another teammate's run is that teammate's turn with no run of its own. Returns (in, out)."""
    inp, out = turn_tokens(turn_usage)
    mine = _agent_totals(usage, name)
    if run is not None:
        own = run.setdefault('usage', dict(input_tokens=0, output_tokens=0, turns=0))
        if not own.get('turns'): mine['runs'] = mine.get('runs', 0) + 1
        _add(own, inp, out)
    _add(usage, inp, out); _add(mine, inp, out)
    return inp, out


def rebuild_usage(runs):
    """The room's totals rebuilt from its saved runs, for a room saved before 0300. A run with `usage` counts exactly.
    An older run kept only `provider_usage`, the usage of its LAST model turn, so its tokens are a lower bound (its
    earlier turns' are lost) and its turns are its `steps`; such a run marks the totals and its teammate `approximate`.
    Check-in calls made before 0300 were never recorded and are not in the totals."""
    usage = empty_usage(); counted = approximate = 0
    for run in (runs or {}).values():
        name = run.get('agent')
        if not name: continue
        own = run.get('usage')
        if isinstance(own, dict):
            inp, out, turns, rough = _count(own.get('input_tokens')), _count(own.get('output_tokens')), _count(own.get('turns')), False
        else:
            last = run.get('provider_usage')
            inp, out = turn_tokens(last) if isinstance(last, dict) else (0, 0)
            turns = _count(run.get('steps')) or (1 if isinstance(last, dict) else 0)
            rough = turns > 1 or not isinstance(last, dict)
        if not turns: continue
        mine = _agent_totals(usage, name); mine['runs'] = mine.get('runs', 0) + 1
        _add(usage, inp, out, turns); _add(mine, inp, out, turns); counted += 1
        if rough: approximate += 1; mine['approximate'] = True
    usage['rebuilt'] = dict(runs=counted, approximate_runs=approximate)
    if approximate: usage['approximate'] = True
    return usage


def elapsed_seconds(project, at=None):
    """Seconds the room has existed and run: from `created` to `at` (default now), or to `closed_at` while it is
    closed, minus the spans of `pause_log` (an open span runs to that end). A pause saved before 0300 (`paused_at`
    with no open span in the log) counts from `paused_at`."""
    created = _stamp((project or {}).get('created'))
    if created is None: return 0
    end = _stamp(project.get('closed_at')) or at or datetime.now(timezone.utc)
    if end <= created: return 0
    log = [p for p in project.get('pause_log') or [] if isinstance(p, dict)]
    spans = [(_stamp(p.get('from')), _stamp(p.get('to')) if p.get('to') else end) for p in log]
    if project.get('paused_at') and not any(not p.get('to') for p in log): spans.append((_stamp(project['paused_at']), end))
    spans = sorted((max(s, created), min(e, end)) for s, e in spans if s and e)
    run = end - created; reach = created   # timedeltas, exact to the microsecond: a float difference would drop a second
    for s, e in spans:   # merged, so overlapping spans never count twice
        s = max(s, reach)
        if e > s: run -= e - s; reach = e
    return max(0, int(run.total_seconds()))


def infer_creators(tasks, runs):
    """Who most likely created each task saved before 0300 without `created_by`, as {task id: name}. The run whose
    create_task made it (`created_task_ids`, recorded since 0200) is exact; then the task's own marks: an escalation,
    a meeting's action item, an architecture follow-up or the implementation of an accepted design is the office's,
    customer feedback or a requested peer review is the customer's, a recovery replacement is Theo's and a handoff is
    its sender's; then the owner of its parent task (tasks created in a task run name that task as parent); then the
    one teammate whose run with no task (a chat, the kickoff, a board audit) was under way when it was created, or the
    customer when none was (the + Task dialog); 'unknown' when several such runs were."""
    by_id = {t.get('id'): t for t in tasks}
    made, senders = {}, {}
    for run in (runs or {}).values():
        for tid in run.get('created_task_ids') or []: made.setdefault(tid, run.get('agent'))
    for t in tasks:
        for h in t.get('handoffs') or []:
            if h.get('task_id') is not None and h.get('sender'): senders.setdefault(h['task_id'], h['sender'])
    designs = {t.get('implementation_task') for t in tasks if t.get('implementation_task') is not None}
    # The runs that can create a task with no parent, each span parsed once: create_task names a task run's task as the
    # parent and is refused in conversations, reviews and meetings. A run with no recorded end (interrupted by a restart)
    # counts only while it is running.
    spans = [(r['agent'], _stamp(r.get('created')), _stamp(r.get('finished')), r.get('status')) for r in (runs or {}).values()
             if r.get('agent') and r.get('task_id') is None and r.get('kind') not in NO_TASKS]
    found = {}
    for t in tasks:
        if t.get('created_by'): continue
        tid = t.get('id')
        if made.get(tid): found[tid] = made[tid]; continue
        if t.get('escalation_for') is not None or t.get('from_meeting') is not None or t.get('architecture_follow_up') or tid in designs and str(t.get('title', '')).startswith('Implement accepted design'):
            found[tid] = 'office'; continue
        if t.get('feedback_for') is not None or t.get('peer_review') and t.get('source_run_id'): found[tid] = 'customer'; continue
        if t.get('recovery_replacement_for') is not None: found[tid] = 'Theo'; continue
        if senders.get(tid): found[tid] = senders[tid]; continue
        parent = by_id.get(t.get('parent'))
        if parent and parent.get('owner'): found[tid] = parent['owner']; continue
        created = _stamp(t.get('created'))
        working = {name for name, start, end, status in spans if created and start and start <= created and (end >= created if end else status == 'running')}
        found[tid] = working.pop() if len(working) == 1 else 'customer' if not working else 'unknown'
    return found


def room_usage(project, tasks, runs=None, names=()):
    """The room's usage as the state shows it: the token totals (project['usage'], rebuilt from `runs` when the room
    has none yet), the board's tasks created / solved / open / cancelled, who created them (`created_by`, teammates,
    'customer', 'office', 'unknown') and, for every teammate in `names` and every one with usage or tasks, their
    {input_tokens, output_tokens, turns, runs, tasks_created, tasks_solved[, approximate]}."""
    saved = (project or {}).get('usage')
    tokens = saved if isinstance(saved, dict) else rebuild_usage(runs)
    inferred = infer_creators(tasks, runs) if any(not t.get('created_by') for t in tasks) else {}
    creator = lambda t: t.get('created_by') or inferred.get(t.get('id')) or 'unknown'
    done = [t for t in tasks if t.get('state') == 'done']
    created_by = {}
    for t in tasks: created_by[creator(t)] = created_by.get(creator(t), 0) + 1
    solved_by = {}
    for t in done:
        name = t.get('solved_by') or t.get('owner')
        if name: solved_by[name] = solved_by.get(name, 0) + 1
    agents = {}
    for name in list(names) + [n for n in list(tokens.get('agents', {})) + list(created_by) + list(solved_by) if n not in CREATORS and n != 'unknown']:
        if name in agents: continue
        mine = tokens.get('agents', {}).get(name, {})
        agents[name] = dict(input_tokens=_count(mine.get('input_tokens')), output_tokens=_count(mine.get('output_tokens')), turns=_count(mine.get('turns')),
                            runs=_count(mine.get('runs')), tasks_created=created_by.get(name, 0), tasks_solved=solved_by.get(name, 0),
                            **({'approximate': True} if mine.get('approximate') else {}))
    return dict(input_tokens=_count(tokens.get('input_tokens')), output_tokens=_count(tokens.get('output_tokens')), turns=_count(tokens.get('turns')),
                tasks_created=len(tasks), tasks_solved=len(done), tasks_open=sum(t.get('state') not in ('done', 'cancelled') for t in tasks),
                tasks_cancelled=sum(t.get('state') == 'cancelled' for t in tasks), created_by=created_by,
                **({'approximate': True} if tokens.get('approximate') else {}), agents=agents)
