"""What the prompt audit (2026-12) changed in what agents read: the board review names who is free and ends with an action
on the board; the recovery paragraph only when a task is exhausted; text that cannot apply to a run kind is left out of it;
a task run ends with report_progress; implementers start from their inputs; the architecture splits ownership."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
from theoffice.engine import Office
from theoffice.collaboration_policy import ARCHITECTURE_CRITERIA, BOARD_AUDIT_EVERY, DELIVERY_RULE, KICKOFF_PROMPT
from theoffice.context_packets import RULES_DELIVERY_SCOPE, RULES_OWNER, RULES_TASK_END, team_rules


class Model:
    def __init__(self): self.calls = []
    def generate(self, *args, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(content='Board in order.', tool_calls=[], finish_reason='stop', metadata={})


@pytest.fixture
def office(tmp_path):
    o = Office(tmp_path, llm=Model()); o.new_project('Game')
    yield o
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def audit_request(o):
    o.project['board_audit_at'] = time.time() - BOARD_AUDIT_EVERY - 1
    o.audit_board()
    audits = [r for r in o.runs.values() if r['kind'] == 'audit']
    assert audits
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and any(r['status'] in ('queued', 'running') for r in audits): time.sleep(.005)
    return audits[-1]['trace'][0]['text']


def test_board_review_names_who_is_free_and_ends_with_an_action_on_the_board(office):
    t = office.create_task('Build the loader', owner='Linus', state='todo')
    office.audit_board()
    t['state'] = 'done'
    request = audit_request(office)
    assert 'DELIVERY DASHBOARD REVIEW' in request
    team = next(line for line in request.splitlines() if line.startswith('Team now: '))
    for name in ('Ada', 'Linus', 'Mara', 'Riley'): assert name in team
    assert 'Theo' not in team
    assert 'no open task' in team
    assert 'Recovery is exhausted' not in request and 'Coordination actions are proposals' not in request
    assert 'next concrete delivery step' not in request
    assert request.rstrip().endswith('Your final message says who does what next.')
    assert 'delivery_scope="final"' in request and 'final integrated application' in request


def test_board_review_carries_the_recovery_paragraph_only_for_an_exhausted_task(office):
    t = office.create_task('Build the loader', owner='Linus', state='todo')
    stuck = office.create_task('Build the sound', owner='Ada', state='backlog')
    stuck['verification_recovery'] = dict(status='exhausted', epoch=0)
    office.audit_board()
    t['state'] = 'done'
    request = audit_request(office)
    t = stuck
    assert f'Recovery is exhausted on #{t["id"]}' in request
    assert 'manage_task(action="resume")' in request


def test_text_that_cannot_apply_to_a_run_kind_is_left_out():
    assert RULES_TASK_END in team_rules('Linus', 'task') and RULES_OWNER in team_rules('Linus', 'task')
    for kind in ('review', 'dm', 'consultation', 'architecture_review', 'meeting'):
        assert RULES_TASK_END not in team_rules('Riley', kind) and RULES_OWNER not in team_rules('Riley', kind)
    assert 'If asked in CHAT' in team_rules('Theo', 'chat') and 'If asked in CHAT' not in team_rules('Theo', 'audit')
    assert RULES_TASK_END not in team_rules('Theo', 'task')   # Theo's task runs delegate customer feedback
    assert 'while still implementing' not in team_rules('Theo')
    assert 'browser_test accepts action objects' not in team_rules('Mara', 'dm')
    # Without a run kind every rule is there (the shared rules are not shortened wholesale).
    assert RULES_TASK_END in team_rules('Linus') and 'If asked in CHAT' in team_rules('Linus')


def test_a_task_run_ends_with_report_progress_not_a_prose_report():
    for name in ('Ada', 'Linus', 'Mara', 'Riley', 'Theo'):
        rules = team_rules(name)
        assert 'in your final message' not in rules
    assert 'End every task run by calling report_progress' in RULES_TASK_END


def test_final_delivery_says_one_thing():
    assert 'As soon as every other task is done' in RULES_DELIVERY_SCOPE and 'only for an integrated final solution' not in RULES_DELIVERY_SCOPE


def test_planning_inputs_and_ownership():
    assert DELIVERY_RULE['application'].startswith('Start from your input_paths: render_file each design file')
    interface = next(c for c in ARCHITECTURE_CRITERIA if c.startswith('The content interface'))   # until 2026-12-13: a module-ownership table
    assert 'one new file without rewriting the core' in interface and 'two deliberately different units' in interface
    assert any('Every builder registers their own unit' in c for c in ARCHITECTURE_CRITERIA)
    assert 'browser_test(origin="file")' in KICKOFF_PROMPT and 'customer check' in KICKOFF_PROMPT


def test_the_appended_sentences_go_only_where_they_apply(office):
    model = office.injected_llm
    t = office.create_task('Write the review', owner='Riley', state='backlog')
    run = office._start(office.agents['Theo'], 'Review the board.', 'audit')
    deadline = time.monotonic() + 5
    while office.agents['Theo']['busy'] and time.monotonic() < deadline: time.sleep(.01)
    theo = model.calls[-1]['system_prompt']
    assert 'Reconcile pending coordination actions' in theo and 'Theo must reconcile' not in theo
    assert run['status'] == 'completed'
