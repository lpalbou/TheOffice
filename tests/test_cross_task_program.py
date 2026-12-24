"""Same-room application diagnostics preserve task identity and review authority."""
import copy
import json

import pytest

import theoffice.programs as programs
from theoffice.engine import Office


@pytest.fixture
def office(tmp_path):
    o = Office(tmp_path, llm=object())
    o.new_project('Cross-task diagnostics')
    o.path('app.py').write_text('print("ACTUAL ENTRY")\n')
    yield o
    o.pool.shutdown(wait=True)
    o.preview_sites.shutdown()


def arrangement(o, kind='task'):
    source = o.create_task('Published application', owner='Linus', state='backlog')
    source.update(program={'command': 'python3 app.py'}, state='done', version=3,
                  produced_artifacts=['app.py'], evidence=[])
    diagnostic = o.create_task('Investigate published behavior', owner='Riley', state='backlog', deliverable_type='document')
    run = dict(id='cross-observer', kind=kind, task_id=diagnostic['id'], task_version=diagnostic['version'],
               agent='Riley', cancel=False, trace=[])
    return source, diagnostic, run, o.tools_for(o.agents['Riley'], run)


def test_actual_other_entry_runs_and_records_only_diagnostic_evidence(office):
    source, task, run, tools = arrangement(office)
    before = copy.deepcopy(source)
    report = json.loads(tools['run_program'](task_id=source['id'], expect_output='ACTUAL ENTRY'))
    assert report['passed'] and report['diagnostic'] and not report['stale']
    assert report['executing_task_id'] == task['id']
    assert report['source_task_id'] == source['id'] and report['source_task_version'] == 3
    assert report['source_files']['app.py'] == office.review_sources(source)['app.py']
    assert report['program_identity'] == programs.identity(source['program'])
    assert 'program_checks' not in run and 'verdict' not in run
    assert source == before
    assert task['evidence'][-1]['kind'] == 'diagnostic'
    assert json.loads(task['evidence'][-1]['result'])['source_task_id'] == source['id']
    assert run['trace'][report['full_report']['trace_index']]['report']['source_task_id'] == source['id']
    assert task.get('program') is None
    assert tools['run_program']._tool_definition.parameters['task_id']['type'] == 'integer'


@pytest.mark.parametrize('target', [-1, True, '1', '../other-room', 1.5, None, 999999])
def test_invalid_or_foreign_target_never_executes_or_mutates(office, monkeypatch, target):
    source, task, run, tools = arrangement(office)
    snapshot = copy.deepcopy((source, task, run))
    monkeypatch.setattr(programs, 'run', lambda *a, **k: pytest.fail('Must not execute'))
    with pytest.raises(ValueError):
        tools['run_program'](task_id=target)
    assert (source, task, run) == snapshot


@pytest.mark.parametrize('change', ['version', 'program', 'source', 'delete_source', 'cancel', 'remove_task'])
def test_cross_task_change_during_execution_is_historical_not_current(office, monkeypatch, change):
    source, task, run, tools = arrangement(office)
    version = source['version']
    def execute(*args, **kwargs):
        if change == 'version': source['version'] += 1
        elif change == 'program': source['program']['command'] = 'python3 other.py'
        elif change == 'source': office.path('app.py').write_text('print("CHANGED")')
        elif change == 'delete_source': office.path('app.py').unlink()
        elif change == 'cancel': source['state'] = 'cancelled'
        else: office.tasks.remove(source)
        return {'passed': True, 'exit_code': 0, 'expected_output': 'ACTUAL ENTRY'}
    monkeypatch.setattr(programs, 'run', execute)
    report = json.loads(tools['run_program'](task_id=source['id']))
    assert report['stale'] and report['source_task_version'] == version
    assert 'program_checks' not in run
    assert task['evidence'][-1]['kind'] == 'diagnostic'


def test_target_without_program_has_actionable_selection_error(office):
    source, task, run, tools = arrangement(office)
    with pytest.raises(ValueError, match='same-room task_id'):
        tools['run_program']()
    source['state'] = 'cancelled'
    with pytest.raises(ValueError, match='cancelled'):
        tools['run_program'](task_id=source['id'])


def test_cross_task_same_command_cannot_pass_or_fail_current_review(office, monkeypatch):
    source, task, run, tools = arrangement(office, 'review')
    task.update(deliverable_type='application', program=copy.deepcopy(source['program']))
    monkeypatch.setattr(programs, 'run', lambda *a, **k: {'passed': True, 'exit_code': 0, 'expected_output': 'ACTUAL ENTRY'})
    tools['run_program'](task_id=source['id'])
    with pytest.raises(ValueError, match='run_program'):
        tools['finish_review']('pass', 'Other program passed')
    monkeypatch.setattr(programs, 'run', lambda *a, **k: {'passed': False, 'exit_code': 1, 'failure_class': 'product'})
    tools['run_program'](task_id=source['id'])
    tools['finish_review']('changes_requested', 'Other program failed', defects=['Other entry returned error'])
    assert run['verdict']['verdict'] == 'blocked'
    assert source['evidence'] == []


def test_explicit_current_task_retains_existing_review_semantics(office):
    source, task, run, tools = arrangement(office, 'review')
    task.update(deliverable_type='application', program=copy.deepcopy(source['program']))
    report = json.loads(tools['run_program'](task_id=task['id'], expect_output='ACTUAL ENTRY'))
    assert report['passed'] and not report.get('diagnostic')
    assert run['program_checks'][-1]['passed']
    assert task['evidence'][-1]['kind'] == 'program'
    tools['finish_review']('pass', 'Current entry checked')
    assert run['verdict']['verdict'] == 'pass'


def test_cross_task_environment_failure_does_not_change_either_environment_state(office, monkeypatch):
    source, task, run, tools = arrangement(office)
    source['environment_status'] = {'status': 'existing'}
    monkeypatch.setattr(programs, 'run', lambda *a, **k: {'passed': False, 'exit_code': 126, 'failure_class': 'infrastructure'})
    tools['run_program'](task_id=source['id'])
    assert source['environment_status'] == {'status': 'existing'}
    assert 'environment_status' not in task


def test_current_run_permission_and_cancellation_still_control_target(office, monkeypatch):
    source, task, run, tools = arrangement(office)
    monkeypatch.setattr(programs, 'run', lambda *a, **k: pytest.fail('Must not execute'))
    run['cancel'] = True
    with pytest.raises(InterruptedError):
        tools['run_program'](task_id=source['id'])
    assert source['evidence'] == [] and not task.get('evidence')


def test_target_does_not_grant_execution_to_disallowed_current_role(office, monkeypatch):
    import theoffice.engine as engine
    source, task, run, tools = arrangement(office)
    monkeypatch.setattr(engine, 'allowed_tools', lambda *args: [])
    monkeypatch.setattr(programs, 'run', lambda *a, **k: pytest.fail('Must not execute'))
    with pytest.raises(ValueError, match='not enabled'):
        tools['run_program'](task_id=source['id'])
    assert source['evidence'] == [] and not task.get('evidence')


def test_cross_task_binding_survives_index_migration_and_context_rebuild(office, monkeypatch):
    from theoffice.task_experiments import VERSION, reconcile_experiments
    from theoffice.team_context import build_context
    source, task, run, tools = arrangement(office)
    monkeypatch.setattr(programs, 'run', lambda *a, **k: {'passed': True, 'exit_code': 0, 'expected_output': 'answer'})
    tools['run_program'](task_id=source['id'])
    runs = {run['id']: run}
    assert reconcile_experiments(office.tasks, runs) == 1
    row = task['experiments'][0]
    assert row['diagnostics']['source_task_id'] == source['id']
    assert row['diagnostics']['executing_task_id'] == task['id']
    assert row['diagnostics']['source_task_version'] == 3
    assert row['diagnostics']['diagnostic'] is True
    assert 'diagnostic only, not QA approval' in row['summary']
    # A saved old projection is upgraded in place without duplicate observations.
    original_id = row['id']
    row['diagnostics'].pop('source_task_id')
    row['summary'] = 'run_program: passed'
    run['experiment_index']['version'] = VERSION - 1
    assert reconcile_experiments(office.tasks, runs) == 0
    assert len(task['experiments']) == 1 and task['experiments'][0]['id'] == original_id
    assert task['experiments'][0]['diagnostics']['source_task_id'] == source['id']
    context = build_context({'project': office.project, 'tasks': office.tasks, 'runs': runs,
                             'agents': office.agents, 'workspace': str(office.workspace)},
                            {'name': 'Riley', 'role': 'qa'}, task_id=task['id'])
    serialized = json.dumps(context)
    assert 'diagnostic only, not QA approval' in serialized
    assert 'source_task_id' in serialized and 'source_task_version' in serialized
    assert reconcile_experiments(office.tasks, runs) == 0
