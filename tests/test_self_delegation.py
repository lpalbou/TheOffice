"""Assigned workers continue their current task rather than enqueueing it for themselves."""
import copy
import json

import pytest

from theoffice.engine import Office


@pytest.fixture
def office(tmp_path):
    room=Office(tmp_path,llm=object())
    room.new_project('Delegation ownership')
    yield room
    room.pool.shutdown(wait=True)
    room.preview_sites.shutdown()


def assigned(office,owner='Linus'):
    task=office.create_task('Existing assigned work',owner=owner,state='backlog',
                            deliverable_type='document' if owner=='Theo' else 'application',audience='internal')
    task['state']='ongoing'
    run=dict(id='owner-run',agent=owner,kind='task',task_id=task['id'],
             task_version=task['version'],cancel=False,trace=[])
    return task,run


@pytest.mark.parametrize('owner',['Linus','Ada','Mara','Theo'])
@pytest.mark.parametrize('variant',['empty','dependency','outputs','architecture','duplicates_off'])
def test_self_owned_delegation_is_rejected_without_mutation(office,owner,variant):
    task,run=assigned(office,owner)
    options={'dependencies':[task['id']]} if variant=='dependency' else {'output_paths':['different-module']} if variant=='outputs' else {'architecture':True} if variant=='architecture' else {'duplicates':False} if variant=='duplicates_off' else {}
    before=copy.deepcopy((office.tasks,office.events,office.project,run))
    with pytest.raises(ValueError,match=f'already assigned task #{task["id"]}'):
        office.create_team_task(run,owner,'Completely different title to evade similarity',owner,**options)
    assert (office.tasks,office.events,office.project,run)==before


def test_public_tool_refusal_does_not_increment_children_and_owner_can_continue(office):
    task,run=assigned(office)
    tools=office.tools_for(office.agents['Linus'],run)
    with pytest.raises(ValueError,match='does not delegate'):
        tools['create_task'](title='Different words',owner='Linus')
    assert not run.get('children') and not run.get('created_task_ids')
    assert not office.agents['Linus']['pending_notes']
    tools['write_file'](path='main.py',content='print("working increment")\n')
    tools['report_progress'](summary='Implemented the current assignment entry',next_step='Test its actual behavior',status='working')
    assert office.path('main.py').is_file()
    assert task['state']=='ongoing' and task['version']==0
    assert task['progress']['summary']=='Implemented the current assignment entry'
    assert len(office.tasks)==1 and not office.runs


def test_other_owner_delegation_remains_available_and_depth_limit_still_applies(office):
    task,run=assigned(office)
    tools=office.tools_for(office.agents['Linus'],run)
    child=json.loads(tools['create_task'](title='Design the input interaction',owner='Ada',
        context='Implement an independently owned interaction view',output_paths=['ui'],
        acceptance_criteria=['Keyboard interaction is usable']))
    stored=office.task(child['id'])
    assert (stored['parent'],stored['owner'],stored['created_by'])==(task['id'],'Ada','Linus')
    assert run['children']==1 and run['created_task_ids']==[stored['id']]
    child_run=dict(id='child',kind='task',task_id=stored['id'],task_version=stored['version'],agent='Ada',cancel=False)
    with pytest.raises(ValueError,match='Delegation depth'):
        office.tools_for(office.agents['Ada'],child_run)['create_task'](title='Nested research',owner='Mara')
    assert len(office.tasks)==2


@pytest.mark.parametrize('phase',['chat','audit'])
def test_manager_future_planning_for_same_owner_is_not_self_delegation(office,phase):
    task,_=assigned(office)
    run=dict(id='manager',kind=phase,agent='Theo')
    future=office.create_team_task(run,'Theo','Later persistence increment','Linus',dependencies=[task['id']])
    own=office.create_team_task(run,'Theo','Reconcile future release decisions','Theo',deliverable_type='document')
    assert future['owner']=='Linus' and future['dependencies']==[task['id']]
    assert own['owner']=='Theo' and own['parent'] is None


def test_manager_in_task_can_delegate_to_specialist_and_final_authority_stays(office):
    parent,run=assigned(office,'Theo')
    child=office.create_team_task(run,'Theo','Integrated final candidate','Linus',delivery_scope='final',acceptance_criteria=['Complete user journey works'])
    assert child['parent']==parent['id'] and child['delivery_scope']=='final'
    specialist=dict(kind='task',task_id=child['id'],agent='Linus')
    with pytest.raises(ValueError,match='Theo explicitly proposes'):
        office.create_team_task(specialist,'Linus','Another final solution','Ada',delivery_scope='final',acceptance_criteria=['Works'])
