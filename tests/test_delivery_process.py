"""Delivery authority, communication, live board and pause regression checks."""
import copy
import json
from types import SimpleNamespace

import pytest

from theoffice.collaboration_policy import allowed_tools
from theoffice.context_packets import project_packet, team_rules
from theoffice.engine import Office
try:
    from tests.test_project_info_paging import collect
except ModuleNotFoundError:
    from test_project_info_paging import collect


@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path,llm=object());o.new_project('Product','A complete useful product')
    yield o
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def plan(o,**fields):
    values=dict(author='Theo',objective='Deliver a functioning product',acceptance_criteria=['The real user workflow works'],next_milestone='First working increment')
    values.update(fields)
    return o.update_delivery_plan(**values)


@pytest.mark.parametrize('status,paused', [('running',False),('queued',False),('parked',True)])
def test_resume_current_owner_run_is_idempotent(office,status,paused):
    o=office;t=o.create_task('Active task',owner='Linus',audience='internal')
    t['state']='ongoing'
    run=dict(id='active-owner',kind='task',task_id=t['id'],task_version=t['version'],
             agent='Linus',status=status,cancel=False,trace=[{'kind':'note','text':'working context'}],
             continuation={'next_step':36,'history':[{'role':'user','content':'preserve'}]})
    o.runs[run['id']]=run
    if paused: o.project['paused_at']='2026-11-14T00:00:00Z'
    before=(copy.deepcopy(t),copy.deepcopy(run),copy.deepcopy(o.events),copy.deepcopy(o.project))
    result=o.manage_delivery_task('Theo',t['id'],'resume','Continue existing work',expected_version=t['version'])
    assert result is t
    assert (t,run,o.events,o.project)==before


def test_resume_backlog_still_schedules_work(office):
    o=office;t=o.create_task('Postponed task',owner='Linus',audience='internal')
    t.update(state='backlog',resume_required=True)
    o.manage_delivery_task('Theo',t['id'],'resume','Resume postponed work')
    assert t['state']=='todo' and not t.get('resume_required')


def test_manager_postpone_stop_message_does_not_claim_user_action(office):
    o=office;t=o.create_task('Active work',owner='Linus',audience='internal');t['state']='ongoing'
    run=dict(id='active-owner',kind='task',task_id=t['id'],task_version=t['version'],
             agent='Linus',status='running',cancel=False,trace=[])
    o.runs[run['id']]=run
    o.manage_delivery_task('Theo',t['id'],'postpone','Revise the milestone')
    assert run['cancel']
    with pytest.raises(InterruptedError,match='^Run stopped\\. Completed tool actions remain saved\\.$'):
        o._guard(o.agents['Linus'],run)
    assert any(e.get('agent')=='Theo' and 'Postpone' in e.get('text','') for e in o.events)


@pytest.mark.parametrize('status,cancel,continuation', [('running',True,{}),('queued',True,{}),('parked',False,{})])
def test_resume_does_not_treat_cancelled_or_unresumable_run_as_active(office,monkeypatch,status,cancel,continuation):
    o=office;t=o.create_task('Recover work',owner='Linus',audience='internal');t['state']='ongoing'
    o.runs['old']=dict(id='old',kind='task',task_id=t['id'],task_version=t['version'],agent='Linus',
                       status=status,cancel=cancel,continuation=continuation,trace=[])
    def reached_update(*args,**kwargs): raise RuntimeError('normal resume path reached')
    monkeypatch.setattr(o,'_update_task',reached_update)
    with pytest.raises(RuntimeError,match='normal resume path reached'):
        o.manage_delivery_task('Theo',t['id'],'resume','Recover this work')


def test_dashboard_is_live_for_every_role_and_survives_restart(office):
    o=office;task=o.create_task('Storage module',owner='Mara',audience='internal')
    plan(o,integration_task_id=task['id'])
    o.record_progress('Mara',dict(kind='task',task_id=task['id']),'Storage implemented','Integrate into application')
    for role in o.agents:
        packet=project_packet(o.project,o.tasks,o.agents,task_id=task['id'])
        assert packet['project']['dashboard']['tasks'][0]['next_step']=='Integrate into application'
        assert 'Every step MUST move towards delivering' in team_rules(role)
    task['state']='review'
    assert o.delivery_dashboard()['tasks'][0]['state']=='review'
    o.pause_project();o._save()
    restored=Office(o.root,llm=object())
    try:
        assert restored.paused()
        assert restored.delivery_dashboard()['next_milestone']=='First working increment'
        assert restored.delivery_dashboard()['tasks'][0]['state']=='review'
    finally: restored.pool.shutdown();restored.preview_sites.shutdown()


def test_plan_authority_validation_and_stale_updates_are_atomic(office):
    o=office;plan(o);before=copy.deepcopy(o.project)
    with pytest.raises(ValueError,match='Theo'):plan(o,author='Linus')
    with pytest.raises(ValueError,match='observable'):plan(o,acceptance_criteria=[])
    with pytest.raises(ValueError,match='dashboard changed'):plan(o,expected_revision=0)
    assert o.project==before


def test_meeting_proposals_do_not_change_tasks_or_permissions(office):
    o=office;t=o.create_task('Implement application',audience='internal');before=copy.deepcopy(t)
    meeting=dict(a='Linus',b='Mara',task_id=t['id'],discussion=[dict(text='DECISION: use the real provider\nACTION: Linus: integrate provider access')])
    o._talk_outcome(meeting);o._talk_outcome(meeting)
    assert len(o.tasks)==1 and t['context']==before['context'] and t['version']==before['version']
    proposals=o.delivery_dashboard()['pending_actions'];assert len(proposals)==1
    plan(o,action_ids=[proposals[0]['id']],decision='Incorporated into the existing provider task.')
    assert o.delivery_dashboard()['pending_actions']==[]
    assert o.delivery_dashboard()['decisions'][-1]['text'].startswith('Incorporated')


def test_owner_blocker_moves_work_to_board_without_fake_delivery(office):
    o=office;t=o.create_task('Real application',audience='internal');t['state']='ongoing'
    run=dict(id='owner',kind='task',task_id=t['id'],task_version=t['version'],agent='Linus')
    with pytest.raises(ValueError,match='assigned owner'):o.record_progress('Ada',run,'Read dependency','Implement UI')
    o.record_progress('Linus',run,'Real provider is unavailable','Mara checks actual endpoint access','Endpoint connection refused')
    o._complete(o.agents['Linus'],run,'Blocked on endpoint; no mock substitute published.')
    assert t['state']=='backlog' and not t['review']
    assert o.delivery_dashboard()['tasks'][0]['blocker']=='Endpoint connection refused'
    assert not t.get('presentation')


def test_supersession_rewires_dependencies_and_preserves_history(office):
    o=office;old=o.create_task('Old core');new=o.create_task('Replacement core');consumer=o.create_task('Integration',dependencies=[old['id']])
    o.manage_delivery_task('Theo',old['id'],'supersede','Replace obsolete module plan',replacement_task_id=new['id'])
    assert old['state']=='cancelled' and old['superseded_by']==new['id']
    assert old['cancellation']['actor']=='Theo'
    assert consumer['dependencies']==[new['id']]
    assert old['id'] in [t['id'] for t in o.tasks]


@pytest.mark.parametrize('running,cycle',[(True,False),(False,True)])
def test_invalid_supersession_rolls_back_entire_board(office,running,cycle):
    o=office;old=o.create_task('Old core');consumer=o.create_task('Consumer',dependencies=[old['id']])
    replacement=o.create_task('Replacement',dependencies=[consumer['id']] if cycle else [])
    if running:consumer['state']='ongoing'
    before=copy.deepcopy(o.tasks)
    with pytest.raises(ValueError):o.manage_delivery_task('Theo',old['id'],'supersede','New plan',replacement_task_id=replacement['id'])
    assert o.tasks==before
    saved=json.loads((o.workspace/'.office.json').read_text())
    assert saved['tasks'][0]['state']=='todo'


def test_revising_existing_work_invalidates_earlier_qa(office):
    o=office;t=o.create_task('User workflow');t.update(state='review',review=dict(status='complete',verdict='pass',source_files={}))
    version=t['version']
    o.revise_delivery_task('Theo',t['id'],'Implement real persistence',['Survives reload'],[],'Linus',version)
    assert t['version']>version and t['review']=={'status':'pending'}
    with pytest.raises(ValueError,match='changed'):o.revise_delivery_task('Theo',t['id'],'Other brief',['Other check'],[],'Linus',version)


def test_role_and_run_permissions_match_coordination_authority(office):
    o=office
    for name,a in o.agents.items():
        for kind in ('chat','task','audit','review','meeting','dm','consultation'):
            available=allowed_tools(a,dict(kind=kind))
            assert ('update_dashboard' in available)==(name=='Theo' and kind in ('chat','task','audit'))
            assert ('revise_task' in available)==(name=='Theo' and kind in ('chat','task','audit'))
            if kind!='task': assert 'report_progress' not in available
            if kind in ('meeting','dm','consultation'):assert not {'manage_task','create_task','write_file'}&available


def test_delivery_outcome_wakes_manager_once_even_after_components_finish(office):
    o=office;t=o.create_task('Internal component',audience='internal');t['state']='done'
    starts=[]
    o._start=lambda *args,**kwargs:starts.append((args,kwargs)) or {}
    o.audit_board();assert len(starts)==1 and starts[0][0][2]=='audit'
    assert 'final integrated application' in starts[0][0][1]
    o.project['board_audit_at']=0;o.audit_board();assert len(starts)==1
    t['version']+=1;o.pause_project();o.project['board_audit_at']=0;o.audit_board();assert len(starts)==1


def test_final_proposal_keeps_product_contract(office):
    o=office;plan(o)
    with pytest.raises(ValueError,match='every product criterion'):
        o.create_team_task(dict(kind='chat'),'Theo','Final application','Linus',delivery_scope='final',acceptance_criteria=['Mock PONG'])
    final=o.create_team_task(dict(kind='chat'),'Theo','Final application','Linus',delivery_scope='final')
    assert final['acceptance_criteria']==o.project['delivery_plan']['acceptance_criteria']
    plan(o,acceptance_criteria=['The real user workflow works','Usable with keyboard'])
    # The open final follows the dashboard: a list that had drifted from it could never pass or reach the customer.
    assert final['acceptance_criteria']==['The real user workflow works','Usable with keyboard']
    assert not any('omits product criteria' in x for x in o.final_delivery_blockers(final))
    final['acceptance_criteria']=['Usable with keyboard']   # an older room, or an edit that bypassed the dashboard: still a blocker
    assert any('omits product criteria' in x for x in o.final_delivery_blockers(final))


def test_parallel_ownership_is_enforced_but_serial_changes_can_be_planned(office):
    o=office
    design=o.create_task('Actual stylesheet',owner='Ada',deliverable_type='design',audience='internal',output_paths=['styles.css'])
    app=o.create_task('Application',owner='Linus',output_paths=['index.html','app.js'])
    with pytest.raises(ValueError,match='overlaps'):o.create_task('Conflicting style writer',owner='Linus',output_paths=['styles.css'])
    future=o.create_task('Next style increment',owner='Ada',deliverable_type='design',dependencies=[design['id']],output_paths=['styles.css'])
    for t in (design,app):t['state']='ongoing'
    ada=o.tools_for(o.agents['Ada'],dict(id='design',kind='task',task_id=design['id'],task_version=0,cancel=False))
    linus=o.tools_for(o.agents['Linus'],dict(id='app',kind='task',task_id=app['id'],task_version=0,cancel=False))
    ada['write_file']('styles.css','body { color: white; }')
    with pytest.raises(ValueError,match='outside this task'):linus['write_file']('styles.css','body {}')
    linus['write_file']('index.html','<h1>Application</h1>')
    assert o.path('styles.css').read_text()=='body { color: white; }'
    assert future['dependencies']==[design['id']]
    design.update(state='review',review=dict(status='complete',verdict='pass',source_files={}))
    assert o.dependency_ready(design)
    assert not o._dependencies_ready(future)  # another writer cannot invalidate QA
    design['state']='done';assert o._dependencies_ready(future)


def test_dashboard_memory_is_bounded_and_indexes_original_runs(office):
    o=office;t=o.create_task('Implement feature',owner='Linus')
    full='evidence ' * 100
    t['progress']=dict(summary=full,next_step=full,remaining_gaps=[full]*8,blocker=full)
    t['last_report']=dict(text=full,run_id='run-one')
    o.runs['run-one']=dict(id='run-one',task_id=t['id'],agent='Linus',kind='task',status='completed',trace=[dict(kind='response',text=full)])
    o.runs['run-two']=dict(id='run-two',task_id=t['id'],agent='Riley',kind='review',status='completed',trace=[])
    row=o.delivery_dashboard()['tasks'][0]
    assert len(row['summary']) == 240 and len(row['remaining_gaps']) == 5
    assert row['records']['latest_report_run_id']=='run-one'
    info=o.tools_for(o.agents['Theo'],{})['project_info']
    index=json.loads(info(task_id=t['id'],field='runs'))
    assert [run['id'] for run in index['runs']]==['run-one','run-two']
    assert json.loads(info(task_id=t['id'],field='progress'))['summary']==full
    assert json.loads(info(run_id='run-one',trace_index=0))['record']['text']==full


def test_exhausted_repair_needs_observable_intervention(office):
    from theoffice.task_graph import recovery_plan, recovery_exhausted
    o=office;t=o.create_task('Repair',owner='Linus',state='backlog',context='Old approach',acceptance_criteria=['Works'])
    t.update(state='review',team_hold='Failure',verification_recovery=dict(status='exhausted',epoch=0,attempts=3,plan=recovery_plan(t),source_files={},program_identity=__import__('theoffice.programs').programs.identity({})))
    o.revise_delivery_task('Theo',t['id'],'Try a focused repair',['Works'],[],t['owner'],t['version'])
    o.manage_delivery_task('Theo',t['id'],'resume','One owner repair')
    assert t['verification_recovery']['status']=='repair'
    assert not o.finish_verification_repair(t)
    assert recovery_exhausted(t) and t.get('recovery_epoch',0)==0
    o.revise_delivery_task('Theo',t['id'],'Different wording',['Works'],[],t['owner'],t['version'])
    with pytest.raises(ValueError,match='already used'):
        o.manage_delivery_task('Theo',t['id'],'resume','Try again')
    assert recovery_exhausted(t)
    t['program']={'command':'python app.py'}
    o.manage_delivery_task('Theo',t['id'],'resume','Program contract repaired')
    assert not recovery_exhausted(t) and t['recovery_epoch']==1


def test_agent_task_reads_and_mutations_keep_large_evidence_indexed(office):
    o=office;t=o.create_task('Implement',owner='Linus',state='backlog',context='Full requirements',acceptance_criteria=['Works'])
    evidence=[dict(kind='record',text='unique evidence '+('x'*110000))]
    t['evidence']=evidence
    run=dict(id='manager',kind='task',agent='Theo',cancel=False)
    tools=o.tools_for(o.agents['Theo'],run);info=tools['project_info']
    brief=json.loads(info(task_id=t['id']))
    assert brief['context']=='Full requirements' and brief['acceptance_criteria']==['Works']
    assert 'evidence' not in brief and brief['indexed_fields']['evidence']['characters']>110000
    assert len(json.dumps(brief))<5000
    assert collect(info,task_id=t['id'],field='evidence')==evidence
    assert collect(info,task_id=t['id'],field='full')['evidence']==evidence
    revised=json.loads(tools['revise_task'](t['id'],'Revised requirements',['Works'],[],'Linus',t['version']))
    assert revised['context']=='Revised requirements' and 'evidence' not in revised and revised['indexed_fields']['evidence']['characters']>110000
    managed=json.loads(tools['manage_task'](t['id'],'postpone','Schedule later'))
    assert managed['state']=='backlog' and 'evidence' not in managed
    assert t['evidence']==evidence
