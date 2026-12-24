"""Pause means no next inference: durable continuation, retries, check-ins and capacity waits."""
import copy
import threading
import time
from types import SimpleNamespace

import pytest

from theoffice.engine import Office


def reply(text='',calls=None):return SimpleNamespace(content=text,tool_calls=calls or [],finish_reason='stop',metadata={})
def ready():return reply(calls=[dict(name='report_progress',arguments=dict(status='ready',summary='Task completed.',next_step='Review the task.'),call_id='ready')])


class Model:
    def __init__(self,first=None):
        self.entered=threading.Event();self.release=threading.Event();self.calls=[];self.first=first
    def generate(self,*args,**kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        if len(self.calls)==1:
            self.entered.set();assert self.release.wait(5)
            if isinstance(self.first,Exception):raise self.first
            return self.first or ready()
        return ready()


def until(predicate):
    end=time.monotonic()+5
    while time.monotonic()<end:
        if predicate():return
        time.sleep(.01)
    assert predicate()


@pytest.fixture
def room(tmp_path):
    model=Model(reply(calls=[dict(name='write_file',arguments=dict(path='saved.txt',content='written once'),call_id='write-once')]))
    o=Office(tmp_path,llm=model);o.new_project('Pause check')
    yield o,model
    model.release.set();o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def start(o):
    task=o.create_task('Implement increment',state='backlog',audience='internal');task['state']='ongoing'
    with o.lock:run=o._start(o.agents['Linus'],'TASK: implement the increment','task',task['id'])
    return task,run


def test_pause_parks_before_next_call_and_resume_does_not_repeat_tool_actions(room):
    o,model=room;task,run=start(o);assert model.entered.wait(2)
    o.pause_project();model.release.set();until(lambda:run['status']=='parked' and not o.agents['Linus']['busy'])
    assert len(model.calls)==1 and o.path('saved.txt').read_text()=='written once'
    assert task['state']=='ongoing' and not task['error']
    assert run['continuation']['history'][-1]['role']=='tool'
    for _ in range(4):o.tick(1)
    assert len(model.calls)==1
    assert 'continuation' not in next(r for r in o.snapshot()['runs'] if r['id']==run['id'])
    o.resume_project();o.resume_parked_runs();until(lambda:run['status']=='completed')
    assert len(model.calls)==2
    assert model.calls[1]['messages'][-1]['content'].startswith('✅')
    assert sum(e.get('name')=='write_file' and e['kind']=='tool_call' for e in run['trace'])==1


def test_parked_continuation_survives_server_restart(room):
    o,model=room;task,run=start(o);assert model.entered.wait(2)
    o.pause_project();model.release.set();until(lambda:run['status']=='parked' and not o.agents['Linus']['busy'])
    restored_model=Model();restored_model.release.set()
    restored=Office(o.root,llm=restored_model)
    try:
        saved=restored.runs[run['id']]
        assert restored.paused() and saved['status']=='parked'
        assert restored.task(task['id'])['state']=='ongoing'
        restored.tick(1);assert not restored_model.calls
        restored.resume_project();restored.resume_parked_runs();until(lambda:saved['status']=='completed')
        assert len(restored_model.calls)==1
        assert restored_model.calls[0]['messages'][-1]['role']=='tool'
    finally:restored.pool.shutdown(wait=True);restored.preview_sites.shutdown()


def test_pause_blocks_transient_retry(room):
    o,model=room;model.first=RuntimeError('empty completion')
    task,run=start(o);assert model.entered.wait(2)
    o.pause_project();model.release.set();until(lambda:run['status']=='parked')
    assert len(model.calls)==1
    assert not task['error']


def test_pause_stops_wait_for_model_capacity_without_request(room):
    o,model=room
    o.save_endpoint(dict(id=o.config['endpoints'][0]['id'],max_concurrent_requests=1))
    pool=o.inference.server_for_config(dict(o.run_config(),server_slots=1))
    entered=threading.Event();release=threading.Event()
    def hold():
        with pool.reserve(0,label='another room'):entered.set();release.wait(5)
    thread=threading.Thread(target=hold);thread.start();assert entered.wait(2)
    try:
        task,run=start(o);until(lambda:run.get('activity','').startswith('Queued for '))
        o.pause_project();until(lambda:run['status']=='parked')
        assert not model.calls
    finally:release.set();thread.join()


def test_pause_at_checkin_boundary_does_not_call_checker(room):
    from theoffice.collaboration_policy import RunWatch
    from theoffice.pause_control import RunParked
    o,model=room;task=o.create_task('Work',state='backlog');task['state']='ongoing'
    run=dict(id='checkin',kind='task',task_id=task['id'],task_version=task['version'],agent='Linus',trace=[],cancel=False,configuration=o.run_config())
    o.pause_project()
    with pytest.raises(RunParked):o._checkin(o.agents['Linus'],run,[],RunWatch(),dict(kind='periodic',signal='periodic',turn=6,text='Routine check'),50)
    assert not model.calls


def test_nested_consultation_parks_both_runs_and_does_not_repeat_the_question(tmp_path):
    class Team:
        def __init__(self):self.entered=threading.Event();self.release=threading.Event();self.calls=[]
        def generate(self,*args,**kwargs):
            name=kwargs['system_prompt'].split(',',1)[0].replace('You are ','')
            self.calls.append(name)
            if name=='Linus' and self.calls.count(name)==1:
                return reply(calls=[dict(name='consult_specialist',arguments=dict(recipient='Mara',question='Confirm the module contract'),call_id='consult-once')])
            if name=='Mara' and self.calls.count(name)==1:
                self.entered.set();assert self.release.wait(5)
                return reply(calls=[dict(name='read_file',arguments=dict(path='contract.txt'),call_id='read-contract')])
            return ready() if name=='Linus' else reply('Contract verified; continue integration.')
    model=Team();o=Office(tmp_path,llm=model);o.new_project('Consultation pause');o.path('contract.txt').write_text('A verified contract')
    try:
        task,parent=start(o);assert model.entered.wait(2)
        o.pause_project();model.release.set()
        until(lambda:len([r for r in o.runs.values() if r['status']=='parked'])==2 and not any(a['busy'] for a in o.agents.values()))
        assert len(model.calls)==2
        assert parent['continuation']['history'][-1]['role']=='tool'
        assert 'paused with the room' in parent['continuation']['history'][-1]['content']
        o.resume_project();o.resume_parked_runs()
        until(lambda:all(r['status']=='completed' for r in o.runs.values()))
        assert len([d for d in o.dms if d.get('consultation') and not d.get('reply_to')])==1
        assert len(model.calls)==4
    finally:model.release.set();o.pool.shutdown(wait=True);o.preview_sites.shutdown()
