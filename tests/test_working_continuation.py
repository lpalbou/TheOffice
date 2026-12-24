"""Working checkpoints keep one bounded assignment; they never imply acceptance."""
import copy
import json
import time
from types import SimpleNamespace

import pytest

from theoffice.engine import Office
from theoffice.collaboration_policy import MAX_DIRECTIONS
from theoffice.board_memory import latest_progress


def answer(text='Still working.', calls=None):
    return SimpleNamespace(content=text,tool_calls=calls or [],finish_reason='stop',metadata={})


def tool(name, **arguments):
    return answer('',[dict(name=name,arguments=arguments,call_id=name)])


def progress(status='working', **extra):
    return tool('report_progress',status=status,summary='Saved the implementation progress.',
                next_step='Finish the assigned behavior.',**extra)


class Script:
    def __init__(self, actions): self.actions=list(actions);self.calls=[]
    def generate(self,*args,**kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        action=self.actions.pop(0) if self.actions else answer()
        return action() if callable(action) else action


def settled(room,run):
    deadline=time.monotonic()+5
    while room.agents['Linus']['busy'] and time.monotonic()<deadline:time.sleep(.005)
    assert not room.agents['Linus']['busy'],run


@pytest.fixture
def room(tmp_path):
    model=Script([]);o=Office(tmp_path,llm=model);o.new_project('Bounded working continuation')
    yield o,model
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def start(room, limit=12):
    o,model=room;o.agents['Linus']['turn_limit']=limit
    task=o.create_task('Implement a scoped behavior',owner='Linus',state='backlog',audience='internal')
    task['state']='ongoing'
    with o.lock:run=o._start(o.agents['Linus'],'Implement the assigned behavior.','task',task['id'])
    return task,run


def test_working_final_continues_to_real_work_then_ready_in_same_run(room):
    o,m=room;m.actions=[progress(),answer(),tool('write_file',path='behavior.txt',content='implemented'),progress('ready')]
    task,run=start(room);version=task['version'];settled(o,run)
    assert run['status']=='completed' and len(m.calls)==4
    assert o.path('behavior.txt').read_text()=='implemented'
    assert task['version']==version and task['state']=='review' and task['review']['status']=='pending'
    assert len(o.runs)==1 and not task.get('resume_required') and not task.get('submission_hold')
    assert len([t for t in run['trace'] if t['kind']=='working_continuation'])==1
    assert 'no manager reauthorization' in m.calls[2]['messages'][-1]['content']
    assert 'Finishing without ready parks' not in run['trace'][0]['text']
    assert len(task['attempts'])==1


def test_repeated_working_finals_reach_existing_watch_stop_without_new_budget(room,monkeypatch):
    o,m=room;m.actions=[progress()];watch_ids=[];original=o._checkin
    def checkin(a,run,history,watch,signal,turn_limit):
        watch_ids.append(id(watch))
        if watch.directions<MAX_DIRECTIONS:watch.checked(True)
        else:original(a,run,history,watch,signal,turn_limit)
    monkeypatch.setattr(o,'_checkin',checkin)
    task,run=start(room,20);settled(o,run)
    assert run['status']=='failed' and 'Stopped after repeated check-ins' in run['error']
    assert len(watch_ids)==MAX_DIRECTIONS+1 and len(set(watch_ids))==1
    assert len(m.calls)<20 and len(o.runs)==1 and task['version']==0
    assert not task.get('review')


def test_last_turn_saves_checkpoint_without_fresh_run_or_allowance(room):
    o,m=room;m.actions=[progress(),answer(),answer()]
    task,run=start(room,3);settled(o,run)
    assert len(m.calls)==3 and run['steps']==3 and run['status']=='completed'
    assert task['state']=='backlog' and task['submission_hold'] and task['resume_required']
    assert task['version']==0 and len(o.runs)==1 and not task.get('review')


@pytest.mark.parametrize('hold',['pause','spend'])
def test_next_inference_obeys_hold_and_resumes_once_with_saved_watch_and_turn(room,monkeypatch,hold):
    o,m=room;held=[False]
    if hold=='spend':monkeypatch.setattr(o,'spend_held',lambda:held[0])
    def final_with_hold():
        if hold=='pause':o.pause_project()
        else:held[0]=True
        return answer()
    m.actions=[progress(),final_with_hold,progress('ready')]
    task,run=start(room,4);settled(o,run)
    assert run['status']=='parked' and len(m.calls)==2
    continuation=run['continuation'];assert continuation['next_step']==2
    assert continuation['watch']['turns']==2 and continuation['watch']['idle']==2
    assert continuation['history'][-1]['role']=='user'
    o.resume_parked_runs();assert len(m.calls)==2
    if hold=='pause':o.resume_project()
    else:held[0]=False
    o.resume_parked_runs();settled(o,run)
    assert run['status']=='completed' and run['steps']==3 and len(m.calls)==3
    assert len(o.runs)==1 and task['version']==0 and task['state']=='review'


def test_pause_inside_checkin_preserves_consumed_final_step(room,monkeypatch):
    o,m=room;m.actions=[progress(),answer(),answer(),progress('ready')]
    def checkin(a,run,history,watch,signal,turn_limit):
        o.pause_project();o.inference_boundary(run)
    monkeypatch.setattr(o,'_checkin',checkin)
    task,run=start(room,5);settled(o,run)
    assert run['status']=='parked' and len(m.calls)==3
    assert run['continuation']['next_step']==3 and run['continuation']['watch']['turns']==3
    o.resume_project();o.resume_parked_runs();settled(o,run)
    assert run['steps']==4 and len(m.calls)==4 and run['status']=='completed'
    assert len(o.runs)==1


@pytest.mark.parametrize('change',['cancel','version'])
def test_cancel_or_revision_after_working_report_prevents_continuation(room,change):
    o,m=room
    def changed_final():
        run=next(iter(o.runs.values()))
        with o.lock:
            if change=='cancel':run['cancel']=True
            else:o.task(run['task_id'])['version']+=1
        return answer()
    m.actions=[progress(),changed_final,progress('ready')]
    task,run=start(room);settled(o,run)
    assert run['status']=='stopped' and len(m.calls)==2 and len(o.runs)==1
    assert not any(t['kind']=='working_continuation' for t in run['trace'])
    assert not task.get('review')


@pytest.mark.parametrize('status',['ready','blocked'])
def test_explicit_terminal_progress_is_not_intercepted(room,status):
    o,m=room;m.actions=[progress(status,**({'blocker':'Need the missing input from its owner.'} if status=='blocked' else {}))]
    task,run=start(room);settled(o,run)
    assert len(m.calls)==1 and run['status']=='completed'
    assert not any(t['kind']=='working_continuation' for t in run['trace'])
    assert task['state']==('review' if status=='ready' else 'backlog')


@pytest.mark.parametrize('obstruction',['missing_report','rejected_report','stale_report','blocker','dependency','team_hold','feedback','ready_submission','review_run'])
def test_only_valid_current_actionable_owned_work_qualifies(room,obstruction):
    o,m=room;task=o.create_task('Owned work',owner='Linus',state='backlog');task['state']='ongoing'
    run=dict(id='r',kind='task',task_id=task['id'],task_version=task['version'],agent='Linus',trace=[])
    report=dict(status='working',task_version=task['version'],agent='Linus',summary='Work saved',next_step='Continue',blocker='')
    task['progress']=report
    run['trace'].append(dict(kind='tool_result',name='report_progress',text=json.dumps(dict(task_id=task['id'],progress=report))))
    assert o._can_continue_working(o.agents['Linus'],run)
    if obstruction=='missing_report':run['trace']=[]
    elif obstruction=='rejected_report':run['trace'][0]['text']='ERROR: stale task'
    elif obstruction=='stale_report':task['progress']=dict(report,summary='Another run changed the progress')
    elif obstruction=='blocker':task['progress']['blocker']='Missing input'
    elif obstruction=='dependency':task['dependencies']=[999]
    elif obstruction=='team_hold':task['team_hold']='Replan required'
    elif obstruction=='feedback':task['feedback_for']=123
    elif obstruction=='ready_submission':run['task_submission']={'status':'ready'}
    elif obstruction=='review_run':run['kind']='review'
    assert not o._can_continue_working(o.agents['Linus'],run)


def test_parallel_handoff_proposal_does_not_create_an_implicit_dependency(room):
    o,m=room
    def final_with_proposal():
        task=o.tasks[0]
        o.project['coordination_actions']=[dict(id='parallel-help',owner='Ada',action='Contribute interface advice',
                                              status='pending',source_kind='handoff',task_id=task['id'])]
        return answer()
    m.actions=[progress(),final_with_proposal,progress('ready')]
    task,run=start(room);settled(o,run)
    assert len(m.calls)==3 and task['state']=='review'
    assert any(t['kind']=='working_continuation' for t in run['trace'])


def test_latest_progress_does_not_accept_rejected_update(room):
    run={'task_id':1,'task_version':0,'trace':[
        dict(kind='tool_call',name='report_progress',arguments={'status':'working'}),
        dict(kind='tool_result',name='report_progress',text='ERROR: rejected')
    ]}
    assert latest_progress(run) is None


@pytest.mark.parametrize('new_status',['blocked','ready'])
def test_later_rejected_submission_cannot_revive_earlier_working_intent(room,new_status):
    o,m=room;task=o.create_task('Owned work',owner='Linus',state='backlog');task['state']='ongoing'
    report=dict(status='working',task_version=task['version'],agent='Linus',summary='Saved work',next_step='Continue',blocker='')
    task['progress']=report
    run=dict(id='r',kind='task',task_id=task['id'],task_version=task['version'],agent='Linus',trace=[
        dict(kind='tool_result',name='report_progress',text=json.dumps(dict(task_id=task['id'],progress=report))),
        dict(kind='tool_call',name='report_progress',arguments={'status':new_status}),
        dict(kind='tool_result',name='report_progress',text='ERROR: incomplete report')])
    assert latest_progress(run) is None
    assert not o._can_continue_working(o.agents['Linus'],run)
    run['trace'].append(dict(kind='tool_result',name='report_progress',text=json.dumps(dict(task_id=task['id'],progress=report))))
    assert o._can_continue_working(o.agents['Linus'],run)
