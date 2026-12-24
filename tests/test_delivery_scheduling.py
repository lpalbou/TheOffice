"""Delivery transitions must not depend on ceremony or swallow concurrent work."""
import copy
import json

from theoffice.delivery_process import acknowledge_board_changes, board_signature


def test_manager_edits_do_not_wake_another_audit():
    project={}; tasks=[dict(id=1,state='backlog',version=1,error='Needs repair')]
    observed=before=board_signature(project,tasks)
    tasks[0].update(version=2,state='todo',error='')
    after=board_signature(project,tasks)
    assert acknowledge_board_changes(observed,before,after)==after


def test_manager_ack_does_not_consume_concurrent_specialist_result():
    project={}; tasks=[dict(id=1,state='backlog',version=1),dict(id=2,state='ongoing',version=1)]
    observed=board_signature(project,tasks)
    # Specialist finishes while Theo is generating its next tool call.
    tasks[1].update(state='review',last_report={'run_id':'new-result'})
    before=board_signature(project,tasks)
    tasks[0].update(state='todo',version=2)
    after=board_signature(project,tasks)
    acknowledged=acknowledge_board_changes(observed,before,after)
    assert acknowledged!=after
    rows={row[0]:row for row in json.loads(acknowledged)[0]}
    assert rows[1][1:3]==[2,'todo']
    assert rows[2][2]=='ongoing'


def test_manager_edit_of_unseen_changed_task_preserves_wakeup():
    project={}; tasks=[dict(id=1,state='backlog',version=1)]
    observed=board_signature(project,tasks)
    tasks[0]['last_report']={'run_id':'unseen-specialist'}
    before=board_signature(project,tasks)
    tasks[0]['version']=2
    after=board_signature(project,tasks)
    assert acknowledge_board_changes(observed,before,after)==observed


def test_manager_new_task_is_acknowledged_without_hiding_new_proposal():
    project={}; tasks=[]
    observed=board_signature(project,tasks)
    project['coordination_actions']=[dict(id='proposal',status='pending')]
    before=board_signature(project,tasks)
    tasks.append(dict(id=1,state='todo',version=0))
    after=board_signature(project,tasks)
    ack=json.loads(acknowledge_board_changes(observed,before,after))
    assert len(ack[0])==1 and not ack[1]


def test_qa_outcome_wakes_manager_without_task_state_change():
    tasks=[dict(id=1,state='review',version=1,review={'status':'running','run_id':'qa'})]
    observed=board_signature({},tasks)
    tasks[0]['review'].update(status='blocked',verdict='blocked')
    assert board_signature({},tasks)!=observed


def test_unseen_qa_outcome_survives_manager_edit_elsewhere():
    tasks=[dict(id=1,state='review',version=1,review={'status':'running'}),dict(id=2,state='backlog',version=1)]
    observed=board_signature({},tasks)
    tasks[0]['review'].update(status='complete',verdict='changes_requested')
    before=board_signature({},tasks)
    tasks[1]['state']='todo'
    after=board_signature({},tasks)
    assert acknowledge_board_changes(observed,before,after)!=after
