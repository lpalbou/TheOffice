"""Technical recovery stays inside the team for any project or deliverable."""
import copy
from unittest.mock import patch

import pytest
from theoffice.engine import Office
from theoffice.task_graph import recovery_exhausted, recovery_plan
from theoffice.collaboration_policy import allowed_tools, customer_attention
from theoffice.delivery_process import board_signature


@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path,llm=object());o.new_project('Autonomous team')
    yield o
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def held(o,kind='application'):
    t=o.create_task('Deliver working outcome',owner='Linus',state='backlog',audience='internal',
                    context='Original approach',acceptance_criteria=['Outcome works'],deliverable_type=kind)
    t.update(state='review',review={'status':'blocked'},team_hold='Verification needs repair',
             verification_recovery={'status':'exhausted','attempts':3,'epoch':0,'plan':recovery_plan(t)})
    return t


@pytest.mark.parametrize('kind',['application','document','design'])
@pytest.mark.parametrize('state',['review','todo'])
def test_theo_replans_and_resumes_without_customer_or_duplicate(office,kind,state):
    o=office;t=held(o,kind);previous=copy.deepcopy(t['verification_recovery'])
    t['state']=state
    with pytest.raises(ValueError,match='exhausted'):
        o.manage_delivery_task('Theo',t['id'],'resume','Retry unchanged')
    o.revise_delivery_task('Theo',t['id'],'Replace the failing dependency with an isolated implementation; independently verify the original outcome',
                          ['Outcome works','Failure is reproducibly repaired'],[],t['owner'],t['version'])
    assert recovery_exhausted(t) and not o.snapshot()['attention']
    o.manage_delivery_task('Theo',t['id'],'resume','A different repair approach now has an owner and verification criteria',expected_version=t['version'])
    assert t['state']=='todo' and t.get('recovery_epoch',0)==0 and not recovery_exhausted(t) and not t.get('team_hold')
    assert t['verification_recovery']['status']=='repair' and t['verification_recovery']['attempts']==3
    assert len(o.tasks)==1 and not t.get('verification_recovery_history')
    assert o.delivery_dashboard()['graph']['nodes'][0]['ready']
    assert not o.snapshot()['attention']


def test_title_only_edits_and_previously_failed_plans_do_not_reset_recovery(office):
    o=office;t=held(o);original=recovery_plan(t)
    o._update_task(t['id'],{'title':'A new label'},actor='Theo')
    with pytest.raises(ValueError,match='exhausted'):o.manage_delivery_task('Theo',t['id'],'resume','Renamed')
    o.revise_delivery_task('Theo',t['id'],'Different approach',['Outcome works'],[],t['owner'],t['version'])
    o.manage_delivery_task('Theo',t['id'],'resume','Implement different approach')
    t.update(state='review',team_hold='Failed again',review={'status':'blocked'})
    t['verification_recovery'].update(status='exhausted',attempts=3)
    o.revise_delivery_task('Theo',t['id'],original['context'],original['acceptance_criteria'],[],t['owner'],t['version'])
    with pytest.raises(ValueError,match='exhausted'):o.manage_delivery_task('Theo',t['id'],'resume','Recycle original approach')
    assert t.get('recovery_epoch',0)==0 and recovery_exhausted(t)


def test_reload_migrates_hold_to_manager_without_resuming_paused_room(office):
    o=office;t=held(o);t['verification_recovery'].pop('plan');o.project['delivery_audit_signature']='old'
    o.pause_project();o._save();restored=Office(o.root,llm=object())
    try:
        saved=restored.task(t['id']);assert restored.paused() and recovery_exhausted(saved)
        assert saved['verification_recovery']['plan']==recovery_plan(saved)
        assert not restored.project.get('delivery_audit_signature')
        assert not restored.snapshot()['attention']
        with patch.object(restored,'_start') as start:restored.tick();start.assert_not_called()
        restored.revise_delivery_task('Theo',saved['id'],'Repair the environment',['Real entry verified'],[],saved['owner'],saved['version'])
        restored.manage_delivery_task('Theo',saved['id'],'resume','Revised repair')
        with patch.object(restored,'_start') as start:restored.tick();start.assert_not_called()
        assert restored.paused()
    finally:restored.pool.shutdown();restored.preview_sites.shutdown()


def test_exhaustion_wakes_manager_and_not_customer(office):
    o=office;t=held(o);t['verification_recovery']['status']='failed';before=board_signature(o.project,o.tasks)
    t['verification_recovery']['status']='exhausted'
    assert board_signature(o.project,o.tasks)!=before
    assert o.customer_status(t)['action']=='wait'
    assert not o.snapshot()['attention']
    # Attention remains an explicit product question or reviewable result, even if a status provider is stale.
    rows=customer_attention([t],[{'id':'q','question':'Which visual direction?'}],lambda _: {'action':'inspect'})
    assert [r['kind'] for r in rows]==['question']
    assert [r['kind'] for r in customer_attention([t],[],lambda _: {'action':'decide'})]==['result']


@pytest.mark.parametrize('kind',['orchestration','audit','meeting','review','peer_review'])
def test_technical_runs_cannot_ask_customer_even_via_direct_tool(office,kind):
    o=office;t=held(o);a=o.agents['Theo'];run=dict(id='technical',kind=kind,task_id=t['id'],task_version=t['version'],cancel=False)
    assert 'ask_customer' not in allowed_tools(a,run)
    with pytest.raises(ValueError,match='team-owned'):
        o.tools_for(a,run)['ask_customer']('Please debug the failure')
    assert not o.project.get('customer_questions')


def test_product_question_still_works(office):
    o=office;run=dict(id='planning',kind='chat',cancel=False)
    o.tools_for(o.agents['Theo'],run)['ask_customer']('Which visual direction?',choices=['Light','Dark'])
    assert len(o.snapshot()['attention'])==1
    assert o.snapshot()['attention'][0]['kind']=='question'


def test_floor_summary_does_not_count_internal_recovery_as_customer_attention(office):
    o=office;t=held(o)
    data=dict(project=o.project,tasks=o.tasks,runs=o.runs)
    summary=o.project_summary(data,o.workspace)
    assert summary['attention']==0 and summary['status']=='on hold'
    o.project['customer_questions']=[dict(id='choice',question='Which layout?',choices=[])]
    assert o.project_summary(data,o.workspace)['attention']==1
