"""A recorded question must not serialize independent owners' work."""
import copy
import time
from types import SimpleNamespace

import pytest

from theoffice.engine import Office


class Model:
    def generate(self, *args, **kwargs):
        return SimpleNamespace(content='Use the documented JSONL entry; the answer is recorded.',
                               tool_calls=[], finish_reason='stop', metadata={})


@pytest.fixture
def office(tmp_path, monkeypatch):
    room = Office(tmp_path, llm=Model())
    room.new_project('Independent workstreams')
    for name in ('resume_parked_runs', 'recover_verification', 'recover_reviews',
                 'recover_orchestration', 'rescue_stranded', '_clear_waits', 'audit_board'):
        monkeypatch.setattr(room, name, lambda: None)
    yield room
    room.pool.shutdown(wait=True)
    room.preview_sites.shutdown()


def arrange(room):
    task = room.create_task('Integrate user journey', owner='Linus', state='backlog')
    task['state'] = 'todo'
    room.send_dm('Ada', 'Linus', 'Which launch command should my client use?', task_id=task['id'])
    for agent in room.agents.values():
        agent.update(target=None, after=None, waypoints=[], pending_notes=[])
    return task, room.dms[-1], room.agents['Ada'], room.agents['Linus']


def capture(monkeypatch, room):
    calls = []
    def start(agent, prompt, kind, task_id=None, extra=None, **kwargs):
        calls.append(dict(agent=agent['name'], prompt=prompt, kind=kind, task_id=task_id, extra=extra))
        agent['busy'] = True
    monkeypatch.setattr(room, '_start', start)
    return calls


@pytest.mark.parametrize('sender_state', ['busy', 'moving', 'visiting', 'reserved'])
def test_unavailable_sender_does_not_block_idle_recipient(office, monkeypatch, sender_state):
    task, dm, sender, recipient = arrange(office)
    if sender_state == 'busy': sender['busy'] = True
    elif sender_state == 'moving': sender['target'] = [sender['x']+5, sender['z']]
    elif sender_state == 'visiting': sender['visit'] = 'different-conversation'
    else: office.meetings.append(dict(a='Ada', b='Mara', kind='consultation'))
    before = {k: copy.deepcopy(sender.get(k)) for k in ('busy', 'visit', 'target', 'x', 'z')}
    assert task in office.task_for_me('Linus')
    calls = capture(monkeypatch, office)
    office.tick(0)
    assert [(r['agent'], r['kind']) for r in calls] == [('Linus', 'dm')]
    assert calls[0]['extra']['dm'] == dm['id']
    assert dm['status'] == 'reading' and recipient['target'] is None
    assert {k: sender.get(k) for k in before} == before
    assert task['state'] == 'todo'  # answering is not implementation or QA
    office.tick(0)
    assert len(calls) == 1


@pytest.mark.parametrize('hold', ['pause', 'customer', 'spend'])
def test_hold_never_starts_a_desk_answer(office, monkeypatch, hold):
    _, dm, sender, _ = arrange(office)
    sender['busy'] = True
    if hold == 'pause': office.project['paused_at'] = '2026-11-14T00:00:00+00:00'
    elif hold == 'customer': office.project['customer_questions'] = [dict(id='q', question='Scope?', answer=None)]
    else: monkeypatch.setattr(office, 'spend_held', lambda: True)
    calls = capture(monkeypatch, office)
    office.tick(0)
    assert not calls and dm['status'] == 'queued'


def test_busy_recipient_is_never_dispatched_twice(office, monkeypatch):
    _, dm, sender, recipient = arrange(office)
    sender['busy'] = recipient['busy'] = True
    calls = capture(monkeypatch, office)
    office.tick(0)
    assert not calls and dm['status'] == 'queued'


def test_free_sender_keeps_physical_visit(office, monkeypatch):
    _, dm, sender, recipient = arrange(office)
    calls = capture(monkeypatch, office)
    office.tick(0)
    assert not calls and dm['status'] == 'visiting'
    assert sender['visit'] == dm['id']
    assert recipient['after'] == dict(kind='dm', dm=dm['id']) and recipient['target']


def test_desk_answer_completion_preserves_unrelated_sender_visit(office):
    task, dm, sender, recipient = arrange(office)
    task['state'] = 'backlog'  # exercise only one question, never start implementation
    sender.update(busy=True, visit='another-active-conversation')
    office.tick(0)
    deadline = time.monotonic()+10
    while recipient['busy'] and time.monotonic() < deadline:
        time.sleep(.01)
    assert not recipient['busy']
    assert dm['status'] == 'answered'
    assert sender['visit'] == 'another-active-conversation' and sender['busy']
    replies = [d for d in office.dms if d.get('reply_to') == dm['id']]
    assert len(replies) == 1 and replies[0]['status'] == 'delivered'
    assert task['answers'][0]['dm'] == dm['id']


def test_paused_physical_arrival_releases_only_its_own_reservation(office, monkeypatch):
    _, dm, sender, recipient = arrange(office)
    sender['visit'] = 'another-active-conversation'
    dm['status'] = 'visiting'
    recipient.update(target=[recipient['x'], recipient['z']], after=dict(kind='dm', dm=dm['id']), waypoints=[])
    office.project['paused_at'] = '2026-11-14T00:00:00+00:00'
    calls = capture(monkeypatch, office)
    office.tick(0)
    assert not calls and dm['status'] == 'queued'
    assert sender['visit'] == 'another-active-conversation'
