"""Adversarial contract: persisted attempt memory precedes scheduling eligibility.

Only temporary rooms and deterministic state are used; no provider requests.
"""
import copy

import pytest

from theoffice.engine import Office
from theoffice.board_memory import record_attempt


@pytest.fixture
def office(tmp_path):
    room = Office(tmp_path, llm=object())
    room.new_project('Attempt memory isolation')
    yield room
    room.pool.shutdown(wait=True)
    room.preview_sites.shutdown()


def work(office, owner='Linus', **kwargs):
    task = office.create_task('Integrate a real user journey', owner=owner,
                              state='backlog', audience='internal', **kwargs)
    task['state'] = 'todo'
    return task


def attempt(task, status='completed', **kwargs):
    return dict(id='attempt-1', agent=task['owner'], kind='task', status=status,
                task_id=task['id'], task_version=task['version'],
                trace=[], result='Verified application entry; provider step remains.',
                **kwargs)


@pytest.mark.parametrize('status', ['completed', 'failed', 'stopped', 'interrupted'])
def test_terminal_observation_is_idempotent_and_never_changes_authority(office, status):
    task = work(office)
    run = attempt(task, status, error='Provider unreachable' if status != 'completed' else '')
    original = copy.deepcopy(task)
    record_attempt(task, run)
    record_attempt(task, run)
    assert len(task['attempts']) == 1
    assert task['attempts'][0]['run_id'] == run['id']
    assert task['attempts'][0]['status'] == status
    assert task['attempts'][0]['task_version'] == run['task_version']
    assert {k: v for k, v in task.items() if k != 'attempts'} == original


@pytest.mark.parametrize('status', ['running', 'queued', 'parked'])
def test_live_and_parked_continuations_are_not_terminal_attempts(office, status):
    task = work(office)
    run = attempt(task, status, continuation={'history': [{'role': 'tool', 'content': 'saved'}], 'next_step': 7})
    before = copy.deepcopy(run)
    record_attempt(task, run)
    assert not task.get('attempts')
    assert run == before


def test_old_attempt_keeps_its_original_version_without_overwriting_current_progress(office):
    task = work(office)
    run = attempt(task)
    task['version'] += 1
    task['progress'] = {'summary': 'Current instruction and fresh evidence', 'task_version': task['version']}
    progress = copy.deepcopy(task['progress'])
    record_attempt(task, run)
    assert task['attempts'][0]['task_version'] < task['version']
    assert task['progress'] == progress


def test_owned_task_query_is_pure_and_returns_empty_for_idle_or_paused_member(office):
    task = work(office)
    before = copy.deepcopy(task)
    assert [t['id'] for t in office.task_for_me('Linus')] == [task['id']]
    assert office.task_for_me('Ada') == []
    assert office.task_for_me('Linus') == office.task_for_me('Linus')
    assert task == before
    office.pause_project()
    assert office.task_for_me('Linus') == []
    assert not office.runs


def test_successor_waits_until_predecessor_attempt_is_on_board(office):
    predecessor = work(office)
    successor = work(office, owner='Mara', dependencies=[predecessor['id']])
    predecessor['state'] = 'done'
    run = attempt(predecessor)
    office.runs[run['id']] = run
    assert office.task_for_me('Mara') == []
    record_attempt(predecessor, run)
    assert [t['id'] for t in office.task_for_me('Mara')] == [successor['id']]


def test_owner_and_qa_cannot_outrun_completion_receipt(office):
    task = work(office)
    run = attempt(task)
    office.runs[run['id']] = run
    assert office.task_for_me('Linus') == []
    task.update(state='review', review={'status': 'pending'})
    assert office.next_review() is None
    record_attempt(task, run)
    assert office.next_review() is task
    # Receipt is evidence about the attempt, not QA or permission to implement.
    assert office.task_for_me('Linus') == []


def test_parked_attempt_cannot_be_dispatched_as_fresh_owner_work(office):
    task = work(office)
    run = attempt(task, 'parked', continuation={'history': [], 'next_step': 9})
    office.runs[run['id']] = run
    assert office.task_for_me('Linus') == []
    assert not task.get('attempts')


def test_restart_reconciles_interrupted_run_once_before_owner_is_eligible(office):
    task = work(office)
    task['state'] = 'ongoing'
    run = attempt(task, 'running')
    office.runs[run['id']] = run
    office._save()
    for _ in range(2):
        restored = Office(office.root, llm=object())
        try:
            saved = restored.task(task['id'])
            assert restored.runs[run['id']]['status'] == 'interrupted'
            receipts = [r for r in saved.get('attempts', []) if r['run_id'] == run['id']]
            assert len(receipts) == 1 and receipts[0]['status'] == 'interrupted'
            assert [t['id'] for t in restored.task_for_me('Linus')] == [task['id']]
            assert len(restored.runs) == 1
        finally:
            restored.pool.shutdown(wait=True)
            restored.preview_sites.shutdown()


def test_failed_finalization_updates_existing_receipt_instead_of_duplicating_it(office):
    task = work(office)
    run = attempt(task)
    record_attempt(task, run)
    run.update(status='failed', error='Finalization failed after model response')
    record_attempt(task, run)
    assert len(task['attempts']) == 1
    assert task['attempts'][0]['status'] == 'failed'
    assert task['attempts'][0]['error'] == run['error']


def test_rejected_progress_is_not_saved_as_validated_progress(office):
    task = work(office)
    run = attempt(task)
    run['trace'] = [
        {'kind': 'tool_call', 'name': 'report_progress', 'call_id': 'rejected',
         'arguments': {'status': 'ready', 'summary': 'Everything works', 'next_step': 'Accept'}},
        {'kind': 'tool_result', 'name': 'report_progress', 'call_id': 'rejected',
         'text': 'Error: task version changed; this run cannot update the current task.'},
    ]
    record_attempt(task, run)
    assert not task['attempts'][0].get('progress')
    assert any(ref['trace_index'] == 1 for ref in task['attempts'][0]['evidence_refs'])


def test_evidence_reference_retrieves_original_observation_without_duplication(office):
    task = work(office)
    run = attempt(task)
    run['trace'] = [
        {'kind': 'diagnostic_report', 'text': 'Application started, actual provider response timed out.'},
        {'kind': 'program_report', 'text': 'Exit code 1; no successful user journey observed.'},
    ]
    office.runs[run['id']] = run
    record_attempt(task, run)
    refs = task['attempts'][0]['evidence_refs']
    assert {ref['trace_index'] for ref in refs} == {0, 1}
    assert all(office.runs[ref['run_id']]['trace'][ref['trace_index']] == run['trace'][ref['trace_index']] for ref in refs)
    assert task['state'] == 'todo' and not task.get('accepted_by')


def test_unchanged_held_board_does_not_poll_any_model(office, monkeypatch):
    from theoffice.delivery_process import board_signature
    task = work(office)
    task['team_hold'] = 'Missing external input, already assigned and recorded'
    office.project['delivery_audit_signature'] = board_signature(office.project, office.tasks)
    calls = []
    def unexpected_start(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError('An unchanged waiting board must not start inference')
    monkeypatch.setattr(office, '_start', unexpected_start)
    for _ in range(20):
        office.tick(.1)
    assert not calls and office.task_for_me('Linus') == []


def test_only_successful_normalized_progress_is_carried_forward(office):
    import json
    task = work(office)
    run = attempt(task)
    normalized = {'status': 'blocked', 'summary': 'Provider route is missing',
                  'next_step': 'Repair route', 'blocker': 'Missing route',
                  'task_version': task['version']}
    run['trace'] = [
        {'kind': 'tool_result', 'name': 'report_progress',
         'text': json.dumps({'task_id': task['id'], 'state': 'ongoing', 'progress': normalized})},
        {'kind': 'tool_call', 'name': 'report_progress', 'arguments': {'status': 'ready'}},
        {'kind': 'tool_result', 'name': 'report_progress', 'text': 'Error: known gaps remain'},
    ]
    record_attempt(task, run)
    assert task['attempts'][0]['progress'] == normalized
    assert not task.get('progress')  # recording a receipt does not overwrite the live dashboard


def test_reconciliation_never_rescans_unchanged_terminal_trace(office):
    from theoffice.board_memory import reconcile_attempts
    class ScanOnce(list):
        scans = 0
        def __iter__(self):
            self.scans += 1
            assert self.scans == 1, 'Unchanged terminal history was scanned again'
            return super().__iter__()
    task = work(office)
    run = attempt(task)
    run['trace'] = ScanOnce([{'kind': 'diagnostic_report', 'text': 'Real observation'}])
    runs = {run['id']: run}
    assert reconcile_attempts([task], runs) == 1
    assert reconcile_attempts([task], runs) == 0
    assert record_attempt(task, run) is task['attempts'][0]
    assert len(task['attempts']) == 1


def test_reconciliation_replaces_changed_status_and_ignores_forged_cached_flag(office):
    from theoffice.board_memory import reconcile_attempts, attempts_settled
    task = work(office)
    run = attempt(task, board_reconciled=True)
    runs = {run['id']: run}
    assert not attempts_settled(task['id'], [task], runs)
    assert reconcile_attempts([task], runs) == 1
    assert attempts_settled(task['id'], [task], runs)
    run.update(status='failed', error='Persistence finalization failed')
    assert not attempts_settled(task['id'], [task], runs)
    assert reconcile_attempts([task], runs) == 1
    assert attempts_settled(task['id'], [task], runs)
    assert len(task['attempts']) == 1 and task['attempts'][0]['status'] == 'failed'
