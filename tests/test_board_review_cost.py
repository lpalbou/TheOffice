"""What a board review costs.

The dashboard tool answers with what changed (not with the board) and saves nothing when nothing changed; a board
review ends at its own turn cap as a finished review; and it gives way to a customer message at the next turn."""
import copy, json, sys, time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import AUDIT_TURNS, AUDIT_WRAP_UP, AUDIT_CAPPED, AUDIT_YIELDED


def answer(text='Reviewed.', calls=None): return SimpleNamespace(content=text, tool_calls=calls or [], finish_reason='stop', metadata={})


def tool(name, **arguments): return answer('', [dict(name=name, arguments=arguments, call_id=name)])


class Script:
    def __init__(self): self.actions = []; self.calls = []; self.before = None
    def generate(self, *args, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        if self.before: self.before(len(self.calls))
        action = self.actions.pop(0) if self.actions else self.default()
        return action
    default = staticmethod(answer)


@pytest.fixture
def room(tmp_path):
    model = Script(); o = Office(tmp_path, llm=model); o.new_project('Board cost')
    yield o, model
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def settle(o, name='Theo'):
    deadline = time.monotonic() + 10
    while o.agents[name]['busy'] and time.monotonic() < deadline: time.sleep(.005)
    assert not o.agents[name]['busy']


CRITERIA = ['The ship moves in eight directions.', 'Three stages end with a boss.', 'A score is shown.']


def test_the_dashboard_tool_answers_with_the_change_not_the_board(room):
    o, _ = room
    for i in range(40): o.create_task('Module %d' % i, owner='Linus', context='x' * 400, acceptance_criteria=['It works.'])
    saved = o.update_delivery_plan('Theo', 'An original shooter', CRITERIA, 'First playable stage', decision='Start with the ship.')
    assert saved['status'] == 'saved' and saved['revision'] == 1 and set(saved['changed']) == {'objective', 'acceptance_criteria', 'next_milestone', 'decision'}
    assert 'tasks' not in saved and 'graph' not in saved and len(json.dumps(saved)) < 700, 'the answer does not grow with the board'
    assert len(json.dumps(o.delivery_dashboard())) > 5000, 'while the dashboard itself, still available through project_info, does'
    later = o.update_delivery_plan('Theo', 'An original shooter', CRITERIA, 'Second stage', expected_revision=1)
    assert later['revision'] == 2 and later['changed'] == ['next_milestone'] and later['next_milestone'] == 'Second stage'


def test_saving_the_same_dashboard_again_records_nothing(room):
    o, _ = room
    o.update_delivery_plan('Theo', 'An original shooter', CRITERIA, 'First playable stage', decision='Start with the ship.')
    plans = lambda: len([e for e in o.events if e.get('kind') == 'plan'])
    before = plans(); plan = copy.deepcopy(o.project['delivery_plan'])
    for decision in ('', 'Start with the ship.'):       # nothing new, or the decision already recorded last
        again = o.update_delivery_plan('Theo', 'An original shooter', list(CRITERIA), 'First playable stage', decision=decision, expected_revision=1)
        assert again['status'] == 'unchanged' and again['revision'] == 1 and 'Do not send it again' in again['note']
    assert o.project['delivery_plan'] == plan and plans() == before, 'no revision, no decision and no event were added'
    new = o.update_delivery_plan('Theo', 'An original shooter', list(CRITERIA), 'First playable stage', decision='The boss comes after the waves.')
    assert new['status'] == 'saved' and new['revision'] == 2 and new['changed'] == ['decision'] and len(o.project['delivery_plan']['decisions']) == 2


def test_a_board_review_ends_at_its_cap_as_a_finished_review(room):
    o, m = room
    # A review that never concludes while always doing something new: it re-plans the next milestone at every turn. (One
    # that only re-reads is already ended by the office for lack of progress.)
    m.default = staticmethod(lambda: tool('update_dashboard', objective='An original shooter', acceptance_criteria=CRITERIA, next_milestone='Milestone %d' % len(m.calls)))
    with o.lock: run = o._start(o.agents['Theo'], 'DELIVERY DASHBOARD REVIEW. What changed: nothing.', 'audit')
    settle(o)
    assert run['status'] == 'completed' and run['result'] == AUDIT_CAPPED and not run.get('error'), run.get('error')
    assert len(m.calls) == AUDIT_TURNS and run['steps'] == AUDIT_TURNS
    assert AUDIT_WRAP_UP in json.dumps(m.calls[AUDIT_TURNS - 2]['messages']) and AUDIT_WRAP_UP not in json.dumps(m.calls[AUDIT_TURNS - 3]['messages'])
    assert o.project.get('delivery_audit_signature') and not o.project.get('audit_failure'), 'the board counts as reviewed and nothing is retried'
    assert o.agents['Linus']['turn_limit'] is None, 'only board reviews are capped'


def test_a_short_board_review_is_untouched(room):
    o, m = room; m.actions = [tool('project_info', project_field='dashboard'), answer('Everyone has work.')]
    with o.lock: run = o._start(o.agents['Theo'], 'DELIVERY DASHBOARD REVIEW. What changed: nothing.', 'audit')
    settle(o)
    assert run['status'] == 'completed' and run['result'] == 'Everyone has work.' and len(m.calls) == 2
    assert not [r for r in run['trace'] if r['kind'] in ('audit_wrap_up', 'audit_ended')]


def test_a_customer_message_is_read_at_the_next_turn_of_a_board_review(room):
    o, m = room; m.default = staticmethod(lambda: tool('project_info', project_field='dashboard'))
    o.project['delivery_audit_signature'] = 'what-was-reviewed-before'
    def customer_writes(call):
        if call == 3: assert o.start_chat('Theo', 'Do not contact anyone outside the project.') is None, 'Theo is busy: the message is queued'
    m.before = customer_writes
    with o.lock:
        run = o._start(o.agents['Theo'], 'DELIVERY DASHBOARD REVIEW. What changed: two tasks.', 'audit'); run['audit_previous_signature'] = 'what-was-reviewed-before'
    settle(o)
    assert run['status'] == 'completed' and run['result'] == AUDIT_YIELDED and len(m.calls) == 3, 'the review stopped at the turn after the message, not at its cap'
    assert o.project['delivery_audit_signature'] == 'what-was-reviewed-before', 'the same changes are reviewed again after the answer'
    assert o.agents['Theo']['queued_messages'], 'the message is next'
    m.default = staticmethod(lambda: answer('Understood: nobody outside the project will be contacted.'))
    with o.lock: o.audit_board()
    assert not [r for r in o.runs.values() if r['kind'] == 'audit' and r['status'] in ('queued', 'running')], 'no new review starts ahead of the customer'
    with o.lock: o._deliver_chats()
    settle(o)
    chats = [r for r in o.runs.values() if r['kind'] == 'chat']
    assert len(chats) == 1 and chats[0]['status'] == 'completed' and 'nobody outside' in chats[0]['result']
