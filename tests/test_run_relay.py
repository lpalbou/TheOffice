"""A task's own checkpoints and stops.

A run whose conversation is exhausted ends on the checkpoint its owner saved, and the task resumes in a fresh run
without a board decision. A run that used up its turns stays the board's to schedule. After two stops before any
submission the team can no longer resume the task as it is, by any route: it is cut to one reviewable step, and a
successor task carries the rest of what it promised."""
import copy, sys, time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import RELAY_LIMIT, STOPS_BEFORE_NARROWING


def answer(text='Checkpoint saved; the next step is in the report.', calls=None):
    return SimpleNamespace(content=text, tool_calls=calls or [], finish_reason='stop', metadata={})


def tool(name, **arguments): return answer('', [dict(name=name, arguments=arguments, call_id=name)])


def progress(status='working'):
    return tool('report_progress', status=status, summary='Wired the loader; the transition is not connected yet.', next_step='Connect the transition timer in src/main.js.')


class Script:
    def __init__(self): self.actions = []; self.calls = []
    def generate(self, *args, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        return self.actions.pop(0) if self.actions else answer()


@pytest.fixture
def room(tmp_path):
    model = Script(); o = Office(tmp_path, llm=model); o.new_project('Checkpoints')
    yield o, model
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def start(room, limit=12):
    o, model = room; o.agents['Linus']['turn_limit'] = limit
    task = o.create_task('Integrate the boss', owner='Linus', state='backlog', audience='internal',
                         acceptance_criteria=['The boss appears after the last wave.', 'Defeating it starts stage two.', 'Lives and score carry over.'])
    task['state'] = 'ongoing'
    with o.lock: run = o._start(o.agents['Linus'], 'Integrate the boss.', 'task', task['id'])
    deadline = time.monotonic() + 5
    while o.agents['Linus']['busy'] and time.monotonic() < deadline: time.sleep(.005)
    assert not o.agents['Linus']['busy']
    return task, run


def events(o, task): return [e['text'] for e in o.events if e.get('task_id') == task['id']]


def test_a_full_conversation_ends_the_run_and_the_task_resumes_fresh(room, monkeypatch):
    o, m = room; m.actions = [progress(), answer()]
    monkeypatch.setattr(o, 'relay_due', lambda run: True)
    task, run = start(room)
    assert run['status'] == 'completed' and len(m.calls) == 2, 'the run ended on its checkpoint instead of being continued in place'
    assert not [r for r in run['trace'] if r['kind'] == 'working_continuation']
    assert task['state'] == 'todo' and not task.get('resume_required') and not task.get('submission_hold') and not task.get('error')
    assert 'fresh conversation' in task['restart_note'] and 'its conversation was full' in task['restart_note']
    assert task['relay']['count'] == 1 and task['relay']['run_id'] == run['id'] and not task.get('unsubmitted_stops'), 'a checkpoint is not a stop'
    assert any('continues from the saved checkpoint in a fresh run' in text for text in events(o, task))
    assert not task.get('review'), 'a checkpoint is not a submission'


def test_a_conversation_with_room_left_is_continued_in_place_as_before(room):
    o, m = room; m.actions = [progress(), answer(), tool('write_file', path='boss.js', content='export const boss = 1;'), progress('ready')]
    task, run = start(room)
    assert len([r for r in run['trace'] if r['kind'] == 'working_continuation']) == 1 and task['state'] == 'review'
    assert not task.get('relay') and not task.get('unsubmitted_stops')


def test_fresh_runs_from_checkpoints_are_bounded(room, monkeypatch):
    o, m = room; m.actions = [progress(), answer()]
    monkeypatch.setattr(o, 'relay_due', lambda run: True)
    task, run = start(room)
    for expected in range(2, RELAY_LIMIT + 1):
        task['state'] = 'ongoing'
        with o.lock: assert o.relay(task, run, 'its conversation was full') and task['relay']['count'] == expected
    task['state'] = 'ongoing'
    with o.lock: assert not o.relay(task, run, 'its conversation was full'), 'after %d the board sees the task' % RELAY_LIMIT
    assert task['state'] == 'ongoing'


def stop(room, task=None):
    """One run that uses all its turns without submitting: the task ends as a checkpoint on the board."""
    o, m = room; m.actions = [progress(), answer(), answer()]
    if task is None: return start(room, limit=3)[0]
    task['state'] = 'ongoing'
    with o.lock: o._start(o.agents['Linus'], 'Integrate the boss.', 'task', task['id'])
    deadline = time.monotonic() + 5
    while o.agents['Linus']['busy'] and time.monotonic() < deadline: time.sleep(.005)
    return task


def test_a_run_that_used_up_its_turns_stays_with_the_board_and_counts_as_a_stop(room):
    o, _ = room; task = stop(room)
    assert task['state'] == 'backlog' and task['submission_hold'] and task['resume_required'] and not task.get('relay')
    assert task['unsubmitted_stops']['count'] == 1 and not o.needs_narrowing(task)


def test_the_count_survives_a_resume_and_every_team_route_then_requires_narrowing(room):
    """The path that was missed: each resume bumps the task's version. One stop, a manager resume, a second stop; after
    that the manager, a teammate's message, the idle-room recovery and the rescue all refuse, and the customer does not."""
    o, _ = room; task = stop(room); version = task['version']
    o.manage_delivery_task('Theo', task['id'], 'resume', 'Continue from the checkpoint.')
    assert task['state'] == 'todo' and task['version'] > version and task['unsubmitted_stops']['count'] == 1, 'a status-only version bump keeps the count'
    stop(room, task)
    assert task['state'] == 'backlog' and task['unsubmitted_stops']['count'] == STOPS_BEFORE_NARROWING and o.needs_narrowing(task)
    with pytest.raises(ValueError, match='cannot be resumed as it is'): o.manage_delivery_task('Theo', task['id'], 'resume', 'A more precise brief this time.')
    with pytest.raises(ValueError, match='cannot be resumed as it is'): o._update_task(task['id'], {'state': 'todo'}, actor='Theo')
    with o.lock:
        assert not o._resume_task(task, 'Mara', 'Linus'), 'a message does not resume it'
        o._rescue_resume(task, 'no way forward')
        task.pop('submission_hold', None); o._rescue_resume(task, 'no way forward')
        moved = o._move_board([dict(id=task['id'])], None)
    assert task['state'] == 'backlog' and not moved, 'neither the rescue nor the idle-room recovery resumes it'
    assert any('cannot resume as it is: narrow it' in why for row in o.stalled_board() if row['id'] == task['id'] for why in row['why']), 'the board is told what to do'
    assert any('has to be narrowed first' in text for text in events(o, task))
    o._update_task(task['id'], {'state': 'todo'}, actor='You')
    assert task['state'] == 'todo', 'the customer may still release it themselves'


def test_narrowing_cuts_the_task_to_one_step_and_a_successor_carries_the_rest(room):
    o, _ = room; task = stop(room); o.manage_delivery_task('Theo', task['id'], 'resume', 'Continue.'); stop(room, task)
    criteria = list(task['acceptance_criteria']); title = task['title']; version = task['version']; created = task['created']
    waiting = o.create_task('Stage two entry', owner='Linus', dependencies=[task['id']], audience='internal')
    with pytest.raises(ValueError, match='single next step'): o.manage_delivery_task('Theo', task['id'], 'narrow', 'Too large.', step='smaller')
    assert task['state'] == 'backlog' and task['acceptance_criteria'] == criteria, 'a refused narrowing changes nothing'
    step = 'Load the stage-two entry in src/main.js and pass the validated result to createEncounter; check: node tests/boss.test.mjs passes.'
    o.manage_delivery_task('Theo', task['id'], 'narrow', 'Five reads for every edit: it does not fit one run.', step=step)
    successor = next(t for t in o.tasks if t.get('narrowed_from') == task['id'])
    assert task['state'] == 'todo' and task['version'] == version + 1 and not task.get('resume_required') and not task.get('submission_hold')
    assert task['acceptance_criteria'] == [step] and step in task['context'] and 'task #%d' % successor['id'] in task['context']
    assert task['title'] == title + ' · step', 'a pass of the step does not read as the original outcome'
    assert not task.get('unsubmitted_stops') and not o.needs_narrowing(task)
    assert (successor['title'], successor['acceptance_criteria'], successor['owner'], successor['dependencies'], successor['state']) == (title, criteria, 'Linus', [task['id']], 'todo')
    assert successor['obligation_since'] == created and 'carries what remains of #%d' % task['id'] in successor['context']
    assert waiting['dependencies'] == [successor['id']], 'what waited for the whole outcome waits for the task that now carries it'
    assert task['narrowed'][-1]['successor'] == successor['id'] and task['narrowed'][-1]['criteria'] == criteria
    o.manage_delivery_task('Theo', task['id'], 'postpone', 'Wait for the asset.'); o.manage_delivery_task('Theo', task['id'], 'resume', 'The asset is there.')
    assert task['state'] == 'todo', 'the narrowed task resumes normally'


def diagnosis(o, task):
    task['orchestration_recovery'] = dict(status='running', reason='owner', task_version=task['version'], source_files=o.review_sources(task), attempts=1)
    run = dict(id='diagnosis', agent='Theo', kind='orchestration', task_id=task['id'], task_version=task['version'], cancel=False)
    o._guard(o.agents['Theo'], run)
    return run


def test_a_diagnosis_offers_narrowing_instead_of_a_retry(room):
    o, _ = room; task = stop(room); o.manage_delivery_task('Theo', task['id'], 'resume', 'Continue.'); stop(room, task)
    with o.lock: run = diagnosis(o, task)
    with pytest.raises(ValueError, match='cannot be resumed as it is'): o.resolve_stall(run, 'retry', 'Be more precise this time.')
    step = 'Wire the boss trigger in src/game/encounter.js at the last wave; check: node tests/encounter.test.mjs passes.'
    assert o.resolve_stall(run, 'narrow', 'It does not fit one run.', step) == 'Decision recorded: narrow'
    assert task['state'] == 'todo' and task['acceptance_criteria'] == [step] and any(t.get('narrowed_from') == task['id'] for t in o.tasks)
    recovery = task['orchestration_recovery']
    assert recovery['status'] == 'dispatched' and recovery['decision'] == 'retry' and recovery['task_version'] == task['version'] == run['task_version']


def test_one_stop_can_still_be_retried_and_a_submission_clears_the_count(room):
    o, m = room; task = stop(room)
    with o.lock: run = diagnosis(o, task)
    assert o.resolve_stall(run, 'retry', 'The owner continues from the checkpoint.') == 'Decision recorded: retry'
    assert task['state'] == 'todo' and len(task['acceptance_criteria']) == 3 and not task.get('narrowed')
    m.actions = [tool('write_file', path='boss.js', content='export const boss = 1;'), progress('ready')]
    task['state'] = 'ongoing'
    with o.lock: o._start(o.agents['Linus'], 'Integrate the boss.', 'task', task['id'])
    deadline = time.monotonic() + 5
    while o.agents['Linus']['busy'] and time.monotonic() < deadline: time.sleep(.005)
    assert task['state'] == 'review' and not task.get('unsubmitted_stops') and not task.get('relay')


def test_a_message_restarts_the_task_it_is_about_not_one_it_mentions(room):
    o, _ = room; stuck = stop(room)
    other = o.create_task('Stage three content', owner='Linus', state='backlog', audience='internal'); other.update(resume_required=True)
    linus = o.agents['Linus']
    with o.lock: o._resume_from_dm(dict(id='d1', sender='Mara', text='For #%d I reuse the registry; please flag conflicts when #%d permits.' % (other['id'], stuck['id']), task_id=other['id']), linus)
    assert stuck['state'] == 'backlog', 'a task only mentioned in a message about another task is not restarted'
    with o.lock: o._resume_from_dm(dict(id='d2', sender='Theo', text='Please resume #%d from your checkpoint.' % stuck['id'], task_id=None), linus)
    assert stuck['state'] == 'todo', 'a message about no task still resumes the task it names'


def test_an_owner_who_keeps_testing_a_published_result_is_told_to_submit(room):
    """One integration was written in twenty seconds and then tested by its owner for 49 turns, never submitted."""
    from theoffice.collaboration_policy import SUBMIT_NUDGE_CALLS
    o, m = room; quiet = []
    def owner(*args, **kwargs):                              # builds, publishes, then only tests until told to submit
        m.calls.append(copy.deepcopy(kwargs)); text = str(kwargs.get('messages'))
        if 'check-in' in str(kwargs.get('system_prompt', '')).lower() and 'report_progress' not in str(kwargs.get('tools', '')): return answer('Keep going.')
        if 'index.html' not in text: return tool('write_file', path='index.html', content='<h1>Comet Run</h1>')
        if 'Preview ready' not in text: return tool('publish_preview', entry='index.html', instructions='Open it.')
        if 'you are testing, not building' in text: return progress('ready')
        quiet.append(1); return tool('read_file', path='index.html', start_line=1, end_line=len(quiet))
    m.generate = owner
    task, run = start(room, limit=40)
    nudges = [r for r in run['trace'] if r['kind'] == 'submit_nudge']
    assert len(nudges) == 1 and 'you are testing, not building' in nudges[0]['text'] and 'verification_pending' in nudges[0]['text'], (run['status'], run.get('error'), len(quiet))
    made = [r.get('name') for r in run['trace'][:run['trace'].index(nudges[0])] if r['kind'] == 'tool_call']
    assert len(made) - 1 - max(i for i, name in enumerate(made) if name in ('write_file', 'publish_preview')) == SUBMIT_NUDGE_CALLS, 'after %d calls that changed no file, not before' % SUBMIT_NUDGE_CALLS
    assert task['state'] == 'review', 'and the owner then submits'


def test_an_owner_who_is_still_building_is_not_told_to_submit(room):
    o, m = room
    m.actions = [tool('write_file', path='index.html', content='<h1>v%d</h1>' % i) for i in range(12)] + [tool('publish_preview', entry='index.html', instructions='Open it.'), progress('ready')]
    task, run = start(room, limit=30)
    assert not [r for r in run['trace'] if r['kind'] == 'submit_nudge'] and task['state'] == 'review'


def test_an_owner_who_ends_turns_in_prose_is_told_to_go_on_up_to_three_times(room):
    """A model that wanted a "working" status ended every sitting at its eighth turn with "in progress": one reminder was not enough, and the
    task was parked twice and narrowed. It is told three times that prose submits nothing; then it submits."""
    from theoffice.engine import SUBMISSION_REMINDERS
    o, m = room
    m.actions = [answer('In progress; the progress tool offers no working status.')] * SUBMISSION_REMINDERS + [progress('ready')]
    task, run = start(room, limit=12)
    assert run['submission_reminders'] == SUBMISSION_REMINDERS
    reminders = [c for c in m.calls if c['messages'][-1]['role'] == 'user' and c['messages'][-1]['content'].startswith('Nothing is submitted: an answer in words ends this sitting as a stop')]
    assert len(reminders) == SUBMISSION_REMINDERS and task['state'] != 'backlog' and not task.get('unsubmitted_stops'), 'submitted in the end: not a stop'
