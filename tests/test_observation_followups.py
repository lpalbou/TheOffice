"""Regressions from all-room observations; only temporary rooms, no live models."""
import copy
import json
from unittest.mock import patch

import pytest
from theoffice.engine import Office
from theoffice.task_graph import recovery_exhausted

@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path,llm=object());o.new_project('Observation regression')
    yield o
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()

def exhausted(o):
    t=o.create_task('Integrated CLI',owner='Linus',state='backlog',audience='internal')
    t.update(state='review',program={'command':'python3 cli.py'},review={'status':'blocked'},team_hold='Needs verification',
             verification_recovery={'status':'exhausted','attempts':3,'epoch':0})
    return t

def implementation(o):
    t=o.create_task('Integrated product',owner='Linus',state='backlog',audience='internal',acceptance_criteria=['Production path works'])
    t['state']='ongoing'
    run=dict(id='implementation',agent='Linus',kind='task',status='running',task_id=t['id'],task_version=t['version'],cancel=False,trace=[],submission_required=True)
    return t,run

def test_plan_edit_preserves_exhausted_hold_and_all_dispatch_gates(office):
    o=office;t=exhausted(o)
    o.revise_delivery_task('Theo',t['id'],'Repair exact environment',['Real entry starts'],[],t['owner'],t['version'])
    assert recovery_exhausted(t) and t['team_hold'] and t['review']['status']=='blocked'
    assert o.next_review() is None
    # Even a legacy inconsistent snapshot cannot bypass the scheduler or dispatch.
    t.update(state='todo',team_hold='')
    assert not o.delivery_dashboard()['graph']['nodes'][0]['ready']
    assert o._recovery_plan(t) is None
    with pytest.raises(ValueError,match='exhausted'): o._start(o.agents['Linus'],'implement','task',t['id'])
    assert not o._resume_task(t,'Theo','Linus')
    o._rescue_resume(t,'Retry');assert t['state']=='todo' and recovery_exhausted(t)
    t.update(state='review',review={'status':'pending'})
    assert o.next_review() is None
    with pytest.raises(InterruptedError,match='exhausted'):
        o._guard(o.agents['Riley'],dict(kind='review',task_id=t['id'],task_version=t['version'],cancel=False))

def test_exhausted_cancellation_and_explicit_customer_restart(office):
    o=office;t=exhausted(o)
    o.manage_delivery_task('Theo',t['id'],'postpone','Keep revised plan')
    assert recovery_exhausted(t) and t['team_hold']
    o.update_task(t['id'],{'state':'todo'})
    assert t['recovery_epoch']==1 and not recovery_exhausted(t) and not t.get('team_hold')
    t=exhausted(o)
    o.manage_delivery_task('Theo',t['id'],'cancel','Superseded requirements')
    assert t['state']=='cancelled'

def test_explicit_changes_open_exactly_one_epoch_and_agent_retest_is_refused(office):
    o=office;t=exhausted(o)
    with pytest.raises(ValueError,match='exhausted'):o.queue_review(t['id'],author='Mara')
    o.request_changes(t['id'],'Try the repaired toolchain')
    assert t['recovery_epoch']==1
    t=exhausted(o);o.queue_review(t['id']);assert t['recovery_epoch']==1

@pytest.mark.parametrize('completed,cancelled',[(True,False),(False,False),(False,True)])
def test_meeting_cleanup_preserves_completed_handoff(office,completed,cancelled):
    o=office;t=exhausted(o);t.pop('verification_recovery')
    o.recover_verification();m=o.meetings[0]
    if completed:
        m['status']='first';o._complete(o.agents['Theo'],{'kind':'meeting','meeting':m},'Repair')
        m['status']='second';o._complete(o.agents['Linus'],{'kind':'meeting','meeting':m},'Use declared setup')
    else:
        t['version']+=1
        if cancelled:t['state']='cancelled'
    with patch.object(o,'_start'),patch.object(o,'audit_board'),patch.object(o,'recover_orchestration'),patch.object(o,'rescue_stranded'),patch.object(o,'recover_verification'):
        o.tick()
    assert t['verification_recovery']['status']==('dispatched' if completed else 'failed')
    assert t['verification_recovery']['attempts']==1

@pytest.mark.parametrize('progress',[False,True])
def test_checkpoint_is_not_an_acceptance_submission(office,progress):
    o=office;t,r=implementation(o)
    if progress:o.record_progress('Linus',r,'Isolated tests pass','Connect production entry',remaining_gaps=['Production dispatcher disconnected'])
    o._complete(o.agents['Linus'],r,'Isolated component works; integration remains')
    assert t['state']=='backlog' and t['submission_hold'] and t['resume_required']
    assert o.next_review() is None and o._recovery_plan(t) is None
    o.manage_delivery_task('Theo',t['id'],'resume','Connect dispatcher next')
    assert t['state']=='todo' and not t.get('submission_hold')

def test_ready_submission_enters_board_handoff_and_can_be_retracted(office):
    o=office;t,r=implementation(o)
    with pytest.raises(ValueError,match='Known acceptance gaps'):
        o.record_progress('Linus',r,'Unit passes','Connect entry',status='ready',remaining_gaps=['Not connected'])
    o.record_progress('Linus',r,'Production path verified','Riley independently checks',status='ready')
    assert r['task_submission']['task_version']==t['version']
    o._complete(o.agents['Linus'],r,'Production path verified')
    assert t['state']=='review' and t['review']['status']=='pending'
    assert o.agents['Linus']['after']['kind']=='note'
    o.record_progress('Linus',r,'New concern','Fix it',status='working')
    assert 'task_submission' not in r

def test_stale_ready_and_environment_block_do_not_enter_qa(office):
    o=office;t,r=implementation(o)
    o.path('cli.py').write_text('print(1)')
    t['program']={'command':'python3 cli.py'}
    t['environment_status']={'status':'blocked'}
    with pytest.raises(ValueError,match='environment startup failure'):
        o.record_progress('Linus',r,'Ready','QA',status='ready')
    t.pop('environment_status');o.record_progress('Linus',r,'Entry tested','QA',status='ready')
    o.path('cli.py').write_text('print(2)')
    o._complete(o.agents['Linus'],r,'Ready')
    assert t['submission_hold'] and t['state']=='backlog'

def test_technical_stop_cannot_auto_deliver_unsubmitted_checkpoint(office):
    o=office;t,r=implementation(o);t['program']={'command':'python3 cli.py'}
    o.deliver_for_testing(t,r,'Turn budget reached','budget')
    assert t['state']=='backlog' and t['submission_hold']
    assert not t.get('review') and o._recovery_plan(t) is None

def test_project_info_real_tool_alias_absence_and_error(office):
    o=office;t,r=implementation(o);info=o.tools_for(o.agents['Linus'],r)['project_info']
    assert info(task_id=t['id'],field='last_report')=='null'
    t['review']={'status':'blocked'}
    assert json.loads(info(task_id=t['id'],field='qa'))==t['review']
    with pytest.raises(ValueError,match='Available task fields:'):info(task_id=t['id'],field='invented')
    with pytest.raises(ValueError,match='Choose task_id or run_id'):info(task_id=t['id'],field='qa',run_id='outside-room')


def test_explicit_restart_repairs_legacy_exhausted_todo(office):
    o=office;t=exhausted(o);t['state']='todo';t.pop('team_hold')
    o.update_task(t['id'],{'state':'todo'})
    assert t['recovery_epoch']==1 and not recovery_exhausted(t)
    assert o.delivery_dashboard()['graph']['nodes'][0]['ready']


def test_overlapping_atomic_saves_publish_complete_snapshots(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from threading import Barrier
    from theoffice.engine import atomic_json
    path=tmp_path/'state.json';barrier=Barrier(2);replace=Path.replace
    def overlap(source,target):
        barrier.wait(timeout=5)
        return replace(source,target)
    values=[{'a':'x'*10000},{'b':'y'*20000}]
    with patch.object(Path,'replace',overlap),ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda value:atomic_json(path,value),values))
    assert json.loads(path.read_text()) in values
    assert list(tmp_path.iterdir())==[path]
    before=path.read_bytes()
    with pytest.raises(TypeError):atomic_json(path,{'bad':object()})
    assert path.read_bytes()==before


def test_restart_restores_visible_exhaustion_hold_from_legacy_snapshot(office):
    o=office;t=exhausted(o);t.pop('team_hold');t['review']={'status':'pending'}
    o.pause_project();o._save()
    restored=Office(o.root,llm=object())
    try:
        restored.open_project(o.project['id'])
        saved=restored.task(t['id'])
        assert saved['review']['status']=='blocked' and saved['team_hold']
        assert restored.paused() and restored.next_review() is None
        assert saved['verification_recovery']['attempts']==3
    finally:
        restored.pool.shutdown(wait=True);restored.preview_sites.shutdown()
