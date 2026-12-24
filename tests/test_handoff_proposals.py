"""Explicit unscheduled handoffs use board planning, never prose execution."""
import copy

import pytest

from theoffice.engine import Office
from theoffice.delivery_process import board_signature, delivery_changes


@pytest.fixture
def office(tmp_path):
    room=Office(tmp_path,llm=object());room.new_project('Handoff decisions')
    yield room
    room.pool.shutdown(wait=True);room.preview_sites.shutdown()


def topic(room):
    return room.create_task('Integrate the application',owner='Linus',state='backlog')


def handoff(room, task, text='Connect the existing UI to the product runtime.', sender='Linus', recipient='Mara'):
    return room.send_dm(sender,recipient,text,run={'id':'caller-run','kind':'task'},task_id=task['id'],purpose='handoff')


def test_unassigned_handoff_creates_one_proposal_without_assigning_work(office):
    task=topic(office);before=board_signature(office.project,office.tasks)
    result=handoff(office,task)
    [proposal]=office.project['coordination_actions'];[dm]=office.dms
    assert proposal['status']=='pending' and proposal['task_id']==task['id']
    assert proposal['owner']=='Mara' and proposal['source_kind']=='handoff'
    assert proposal['sources'][0]['dm']==dm['id'] and proposal['sources'][0]['run_id']=='caller-run'
    assert dm['proposal_id']==proposal['id'] and task['handoffs'][0]['proposal_id']==proposal['id']
    assert 'No work was scheduled' in result
    assert len(office.tasks)==1 and not office.runs and task['state']=='backlog'
    changes=delivery_changes(before,board_signature(office.project,office.tasks),office.tasks,office.project)
    assert changes['pending_action_ids']==[proposal['id']]


def test_identical_pending_requests_preserve_sources_without_another_wakeup(office):
    task=topic(office);handoff(office,task);signature=board_signature(office.project,office.tasks)
    handoff(office,task)
    [proposal]=office.project['coordination_actions']
    assert len(proposal['sources'])==2 and len({s['dm']for s in proposal['sources']})==2
    assert board_signature(office.project,office.tasks)==signature
    assert not delivery_changes(signature,board_signature(office.project,office.tasks),office.tasks,office.project)['pending_action_ids']


def test_materially_changed_request_or_task_revision_is_not_lost(office):
    task=topic(office);handoff(office,task)
    handoff(office,task,'Connect the UI and preserve stream cancellation.')
    assert len(office.project['coordination_actions'])==2
    task['version']+=1;handoff(office,task)
    proposals=office.project['coordination_actions']
    assert len(proposals)==3 and proposals[0]['task_version']!=proposals[2]['task_version']


def test_recipient_change_requires_its_own_decision(office):
    task=topic(office);handoff(office,task);handoff(office,task,recipient='Ada')
    assert {p['owner']for p in office.project['coordination_actions']}=={'Mara','Ada'}


def test_questions_and_answers_do_not_create_planning_actions(office):
    task=topic(office)
    office.send_dm('Linus','Mara','Could the library support streaming?',task_id=task['id'])
    dm=office.dms[0]
    office._complete(office.agents['Mara'],{'kind':'dm','dm':dm['id']},'I can investigate when assigned.')
    assert not office.project.get('coordination_actions') and len(office.tasks)==1


def test_eligible_owner_handoff_uses_existing_task_only(office):
    task=office.create_task('Integrate UI',owner='Mara',state='todo')
    handoff(office,task)
    assert not office.project.get('coordination_actions')
    assert office.dms[0]['handoff']=='brief' and 'Connect the existing UI' in task['context']


@pytest.mark.parametrize('state',['done','cancelled'])
def test_closed_recipient_work_is_never_reopened(office,state):
    task=office.create_task('Old UI',owner='Mara',state='backlog');task['state']=state
    handoff(office,task)
    assert task['state']==state and len(office.tasks)==1
    assert office.project['coordination_actions'][0]['status']=='pending'


def test_qa_handoff_does_not_create_manual_review_proposal(office):
    task=topic(office);handoff(office,task,recipient='Riley')
    assert not office.project.get('coordination_actions') and not office.runs


def test_pending_handoff_is_durable_and_does_not_run_while_paused(office):
    task=topic(office);office.pause_project();handoff(office,task)
    original=copy.deepcopy(office.project['coordination_actions'])
    office.tick(0)
    assert not office.runs
    other=Office(office.root,llm=object())
    try:
        assert other.project['coordination_actions']==original
        assert other.paused() and not other.runs
    finally:
        other.pool.shutdown(wait=True);other.preview_sites.shutdown()


def test_manager_resolves_proposal_via_existing_dashboard_without_automatic_work(office):
    task=topic(office);handoff(office,task);proposal=office.project['coordination_actions'][0]
    office.update_delivery_plan('Theo','Deliver a working app',['Real journey'],
                                'Continue existing implementation',decision='Decline additional UI work for this milestone.',action_ids=[proposal['id']])
    assert proposal['status']=='resolved' and not office.delivery_dashboard()['pending_actions']
    assert len(office.tasks)==1 and not office.runs


@pytest.mark.parametrize('kind,actor,can_handoff',[('task','Linus',True),('dm','Mara',False),('review','Riley',False)])
def test_planning_guidance_respects_current_tool_permissions(office,kind,actor,can_handoff):
    import time
    from types import SimpleNamespace
    class Capture:
        def __init__(self): self.calls=[]
        def generate(self,*args,**kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(content='Implementation requires an eligible assignment.',tool_calls=[],finish_reason='stop',metadata={})
    model=Capture();office.injected_llm=model
    task=office.create_task('Scoped implementation',owner='Linus',state='backlog')
    extra=None
    if kind=='dm':
        office.send_dm('Linus','Mara','Can you explain the interface?',task_id=task['id'])
        extra={'dm':office.dms[-1]['id']};office.dms[-1]['status']='reading'
    run=office._start(office.agents[actor],'Give your scoped contribution.',kind,task_id=task['id'] if kind!='dm' else None,extra=extra)
    deadline=time.monotonic()+5
    while office.agents[actor]['busy'] and time.monotonic()<deadline: time.sleep(.01)
    assert model.calls,run.get('error')
    prompt=model.calls[0]['system_prompt']
    tools={t.__name__ for t in model.calls[0].get('tools',[])}
    assert ('Use an explicit handoff for the planning decision.' in prompt)==can_handoff
    assert ('send_dm' in tools)==can_handoff
    # The conversation guidance goes to conversations only; a QA review carries neither (prompt audit 2026-12).
    assert ('In your answer, state that implementation requires an eligible assignment' in prompt)==(kind=='dm')
