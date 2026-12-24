"""Planning creates tasks explicitly; manager messages cannot guess task contracts."""
import copy

import pytest

from theoffice.engine import Office


@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path,llm=object());o.new_project('Explicit manager assignments')
    yield o
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def state(o):
    return copy.deepcopy(dict(tasks=o.tasks,dms=o.dms,project=o.project,events=o.events,runs=o.runs,agents=o.agents))


@pytest.mark.parametrize('recipient',['Mara','Ada','Linus'])
@pytest.mark.parametrize('status',['ongoing','review','done','cancelled'])
def test_unmatched_manager_handoff_rejected_without_any_mutation(office,recipient,status):
    owner='Ada' if recipient!='Ada' else 'Mara'
    task=office.create_task('Original assignment',owner=owner,state='backlog');task['state']=status
    office._save(force=True);before=state(office);saved=(office.workspace/'.office.json').read_bytes()
    with pytest.raises(ValueError,match='No message or task was created') as exc:
        office.send_dm('Theo',recipient,'Implement a new runtime behavior.',task_id=task['id'],purpose='handoff')
    assert all(word in str(exc.value) for word in ('create_task','revise_task','owner','deliverable_type','acceptance_criteria','output_paths','dependencies','task_id'))
    assert state(office)==before and (office.workspace/'.office.json').read_bytes()==saved


def test_assignment_error_precedes_audit_suppression_side_effects(office,monkeypatch):
    task=office.create_task('Assigned runtime',owner='Linus',state='backlog')
    run=dict(id='audit',kind='audit',audit_dms=999,suppressed_nudges=2)
    office.runs[run['id']]=run;before=state(office)
    def forbidden(*args):pytest.fail('Audit suppression must not run before assignment validation')
    monkeypatch.setattr(office,'_audit_nudge_refusal',forbidden)
    with pytest.raises(ValueError,match='Use create_task'):
        office.send_dm('Theo','Mara','Repair the launcher.',run=run,task_id=task['id'],purpose='handoff')
    assert state(office)==before


def test_closed_task_requires_structured_followup_not_implicit_reopen(office):
    old=office.create_task('Verified boundary',owner='Mara',state='backlog');old['state']='done'
    office._save(force=True)
    original=copy.deepcopy(old)
    with pytest.raises(ValueError,match='Completed work stays completed'):
        office.send_dm('Theo','Mara','Change the launcher.',task_id=old['id'],purpose='handoff')
    contract=dict(title='Integrate provider launcher',owner='Mara',deliverable_type='application',audience='internal',
                  acceptance_criteria=['Launch the configured engine and observe its response.'],
                  input_paths=['boundary-fixture/src/main.rs'],output_paths=['boundary-fixture/src/main.rs'],dependencies=[old['id']])
    new=office.create_team_task({'kind':'audit'},'Theo',**contract)
    office.send_dm('Theo','Mara','Use the recorded interface evidence.',task_id=new['id'],purpose='handoff')
    assert old==original and len(office.tasks)==2
    assert new['deliverable_type']=='application' and new['acceptance_criteria']==contract['acceptance_criteria']
    assert new['output_paths']==contract['output_paths'] and new['dependencies']==[old['id']]
    assert office.dms[-1]['handoff']=='brief' and office.dms[-1]['handoff_task']==new['id']
    assert not office.runs
    with pytest.raises(ValueError,match='repeats open task'):
        office.create_team_task({'kind':'audit'},'Theo',**contract)


def test_handoff_does_not_add_blanket_file_or_criteria_requirements(office):
    task=office.create_team_task({'kind':'audit'},'Theo','Assess integration alternatives','Mara',
                                deliverable_type='document',acceptance_criteria=[],output_paths=[])
    office.send_dm('Theo','Mara','Compare runtime ownership alternatives.',task_id=task['id'],purpose='handoff')
    assert task['acceptance_criteria']==[] and task['output_paths']==[] and len(office.tasks)==1


def test_legacy_handoff_task_data_survives_reload_without_migration(office):
    task=office.create_task('Existing follow-up',owner='Mara',state='backlog',deliverable_type='document')
    task.update(handoff_from=7,state='done',accepted_by='Riley')
    office._save(force=True);original=copy.deepcopy(task)
    restored=Office(office.root,llm=object())
    try:
        assert restored.task(task['id'])==original
        assert not restored.runs
    finally:restored.pool.shutdown(wait=True);restored.preview_sites.shutdown()
