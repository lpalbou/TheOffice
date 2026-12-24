"""Temporary-room adversarial checks for lifecycle handoff gates."""
import pytest
from theoffice.engine import Office


@pytest.fixture
def office(tmp_path):
    o = Office(tmp_path, llm=object())
    o.new_project('Handoff tests')
    o.path('cli.py').write_text('print("ok")')
    yield o
    o.pool.shutdown(wait=True)
    o.preview_sites.shutdown()


def task_run(o):
    t = o.create_task('CLI', owner='Linus', state='backlog', audience='internal')
    t.update(state='ongoing', program={'command': 'python3 cli.py', 'instructions': 'try it'})
    r = dict(id='run', kind='task', agent='Linus', task_id=t['id'], task_version=t['version'], cancel=False, submission_required=True)
    return t, r


@pytest.mark.parametrize('change', ['source', 'version', 'program', 'preview', 'environment'])
@pytest.mark.parametrize('technical', [False, True])
def test_changed_ready_submission_cannot_reach_review(office, change, technical):
    t, r = task_run(office)
    office.record_progress('Linus', r, 'Verified', 'QA', status='ready')
    if change == 'source': office.path('cli.py').write_text('print("changed")')
    elif change == 'version': t['version'] += 1
    elif change == 'program': t['program']['instructions'] = 'changed'
    elif change == 'preview': t['preview'] = 'changed.html'
    else: t['environment_status'] = {'status': 'blocked'}
    if technical: office.deliver_for_testing(t, r, 'budget', 'budget')
    else: office._complete(office.agents['Linus'], r, 'Done')
    assert t['state'] == 'backlog' and t['submission_hold']
    assert office.next_review() is None


def test_republishing_does_not_clear_environment_failure(office):
    t, r = task_run(office)
    t['environment_status'] = {'status': 'blocked', 'program_identity': 'old'}
    t['program']['instructions'] = 'new instructions'
    with pytest.raises(ValueError, match='environment startup failure'):
        office.record_progress('Linus', r, 'Ready', 'QA', status='ready')


def test_exhausted_prerequisite_cannot_unblock_dependent(office):
    office.path('index.html').write_text('page')
    parent = office.create_task('Parent', owner='Linus', audience='internal')
    child = office.create_task('Child', owner='Mara', audience='internal', dependencies=[parent['id']])
    parent.update(state='review', preview='index.html', review={'status': 'pending'},
                  verification_recovery={'status': 'exhausted', 'attempts': 3, 'epoch': 0})
    child['state'] = 'todo'
    assert not office.dependency_ready(parent)
    graph = {n['id']: n for n in office.delivery_dashboard()['graph']['nodes']}
    assert not graph[child['id']]['ready']


def test_customer_can_restart_legacy_exhausted_todo(office):
    t, _ = task_run(office)
    t.update(state='todo', team_hold='', verification_recovery={'status': 'exhausted', 'attempts': 3, 'epoch': 0})
    office.update_task(t['id'], {'state': 'todo'})
    assert t['recovery_epoch'] == 1
    graph = {n['id']: n for n in office.delivery_dashboard()['graph']['nodes']}
    assert graph[t['id']]['ready']
