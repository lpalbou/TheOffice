import copy
from types import SimpleNamespace
from theoffice.engine import Office

def response(content='',calls=None):
    return SimpleNamespace(content=content,tool_calls=calls or [],finish_reason='stop',metadata={})

def test_timeout_retries_same_turn_without_replaying_tools(tmp_path):
    class Fake:
        def __init__(self):self.calls=[]
        def generate(self,*args,**kwargs):
            self.calls.append(copy.deepcopy(kwargs['messages']))
            if len(self.calls)==1:return response(calls=[{'name':'whiteboard_write','arguments':{'text':'Only once'},'call_id':'1'}])
            if len(self.calls)==2:raise TimeoutError('provider timed out')
            return response('Finished')
    fake=Fake();office=Office(tmp_path,llm=fake);office.new_project('Timeout')
    rid=office.start_chat('Theo','Do work');office.pool.shutdown(wait=True)
    assert office.runs[rid]['status']=='completed'
    assert fake.calls[1]==fake.calls[2]
    assert office.agents['Theo']['pending_notes'].count('Only once')==1
    assert sum(x['kind']=='retry' for x in office.runs[rid]['trace'])==1

def test_timed_out_kickoff_manager_retries_once_without_replaying_work(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Recovery','brief')
    office.runs['old']={'id':'old','status':'failed','cancel':False,'kind':'chat','error':'timed out'};office.project['kickoff_run_id']='old'
    office.project['orchestration_recovery']={'status':'failed','reason':'kickoff','kickoff_run_id':'old','source_files':{},'error':'provider timed out'}
    calls=[]
    def kickoff(automatic=False):
        calls.append(1);office.project['kickoff_run_id']='new';office.project.pop('orchestration_recovery',None);return 'new'
    office.kickoff=kickoff;office.recover_orchestration();assert len(calls)==1 and office.project['automatic_kickoff_retries']==1
    office.runs['new']={'id':'new','status':'failed','cancel':False,'kind':'chat','error':'timed out'}
    office.project['orchestration_recovery']={'status':'failed','reason':'kickoff','kickoff_run_id':'new','source_files':{},'error':'timed out'}
    office.recover_orchestration();assert len(calls)==1
    office.pool.shutdown()

def test_timeout_retry_does_not_resume_stopped_or_changed_project(tmp_path):
    for reason in ('stopped','tasks','attachments','changed','question'):
        office=Office(tmp_path/reason,llm=object());office.new_project(reason,'brief')
        office.runs['old']={'id':'old','status':'failed','cancel':reason=='stopped','kind':'chat','error':'timed out'};office.project['kickoff_run_id']='old'
        office.project['orchestration_recovery']={'status':'failed','reason':'kickoff','kickoff_run_id':'old','source_files':{},'error':'timed out'}
        if reason=='tasks':office.create_task('existing',state='backlog')
        if reason=='attachments':office.project['pending_attachments']=['missing.txt']
        if reason=='changed':office.path('new.txt').write_text('different')
        if reason=='question':office.project['customer_questions']=[{'id':'q','question':'Choose an outcome'}]
        calls=[];office.kickoff=lambda **kwargs: calls.append(1)
        office.recover_orchestration();assert not calls
        office.pool.shutdown()

def test_provider_retry_respects_stop_before_retry(tmp_path):
    class Fake:
        def __init__(self):self.calls=0;self.office=None
        def generate(self,*args,**kwargs):
            self.calls+=1
            for run in self.office.runs.values(): run['cancel']=True
            raise TimeoutError('provider timed out')
    fake=Fake();office=Office(tmp_path,llm=fake);fake.office=office;office.new_project('Stopped')
    rid=office.start_chat('Theo','Work');office.pool.shutdown(wait=True)
    assert fake.calls==1 and office.runs[rid]['status']=='stopped'

def test_no_office_output_or_context_caps_and_full_history(tmp_path):
    from unittest.mock import patch
    with patch('theoffice.engine.create_llm') as factory:
        office=Office(tmp_path);office.new_project('Full context')
        office.client()
        assert factory.call_args.kwargs['timeout'] is None
        assert 'max_tokens' not in factory.call_args.kwargs
        assert 'max_output_tokens' not in factory.call_args.kwargs
        office.pool.shutdown()
    class Fake:
        def __init__(self):self.messages=None
        def generate(self,*args,**kwargs):self.messages=kwargs['messages'];return response('Done')
    fake=Fake();office=Office(tmp_path/'history',llm=fake);office.new_project('History')
    for i in range(20):office.say(office.agents['Theo'],f'Prior message {i}','user')
    office.start_chat('Theo','Latest');office.pool.shutdown(wait=True)
    assert any('Prior message 0' in x['content'] for x in fake.messages)
    assert any('Prior message 19' in x['content'] for x in fake.messages)

def test_incomplete_turn_keeps_diagnostic_and_never_executes_tools(tmp_path):
    class Fake:
        def generate(self,*args,**kwargs):
            return SimpleNamespace(content='partial model output',reasoning='partial reasoning',finish_reason='length',metadata={'provider_finish':'length','_provider_request':{'payload':{'max_completion_tokens':16384}}},usage={'output_tokens':6000},tool_calls=[{'name':'whiteboard_write','arguments':{'text':'must not happen'},'call_id':'partial'}])
    office=Office(tmp_path,llm=Fake());office.new_project('Partial')
    rid=office.start_chat('Theo','Work');office.pool.shutdown(wait=True)
    run=office.runs[rid];assert run['status']=='failed' and '#TRUNCATION' in run['error']
    diag=next(x for x in run['trace'] if x['kind']=='incomplete_model_turn')
    assert diag['limits']['request_output_tokens']==16384
    assert 'Office set no output-token cap' not in run['error']
    assert diag['content']=='partial model output' and diag['reasoning']=='partial reasoning'
    assert diag['tool_calls'][0]['arguments']['text']=='must not happen'
    assert 'must not happen' not in office.agents['Theo']['pending_notes']

def test_failed_dispatched_recovery_records_the_actual_failure(tmp_path):
    class Fake:
        def generate(self,*args,**kwargs):
            return SimpleNamespace(content='partial',reasoning=None,finish_reason='length',metadata={},tool_calls=[],usage=None)
    office=Office(tmp_path,llm=Fake());office.new_project('Recovery')
    task=office.create_task('Build',state='backlog');task.update(state='ongoing',orchestration_recovery={'status':'dispatched','decision':'retry','task_version':0})
    with office.lock:run=office._start(office.agents['Linus'],'Work','task',task['id'])
    office.pool.shutdown(wait=True)
    assert task['orchestration_recovery']['run_id']==run['id']
    assert task['orchestration_recovery']['status']=='failed'
    assert '#TRUNCATION' in task['orchestration_recovery']['error']

def test_legacy_dispatched_recovery_reconciles_only_later_matching_run(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Legacy')
    task=office.create_task('Build',state='backlog');task['orchestration_recovery']={'status':'dispatched','decision':'retry','error':'initial error','task_version':0}
    office.runs={
        'initial':{'id':'initial','agent':'Linus','kind':'task','task_id':task['id'],'task_version':0,'status':'failed','error':'initial error'},
        'decision':{'id':'decision','agent':'Theo','kind':'orchestration','task_id':task['id'],'task_version':0,'status':'completed','stall_resolution':'retry'},
        'retry':{'id':'retry','agent':'Linus','kind':'task','task_id':task['id'],'task_version':0,'status':'failed','error':'actual later error'},
    }
    office._save();office.open_project(office.project['id'])
    recovery=office.task(task['id'])['orchestration_recovery']
    assert recovery['status']=='failed' and recovery['run_id']=='retry' and recovery['error']=='actual later error'
    assert office.task(task['id'])['state']=='backlog'
    office.update_task(task['id'],{'state':'todo'})
    assert office.task(task['id'])['state']=='todo'
    office.pool.shutdown()


def test_an_answer_cut_at_the_output_limit_is_followed_by_a_note_and_the_run_goes_on(tmp_path):
    # A local model wrote a whole long file in one call: nine minutes and 32,768 tokens, cut before the call was complete, and the run was lost.
    class Fake:
        def __init__(self):self.requests=[]
        def generate(self,*args,**kwargs):
            self.requests.append(kwargs['messages'])
            if len(self.requests)==1:
                return SimpleNamespace(content='',reasoning=None,finish_reason='length',metadata={},usage={'output_tokens':32768},tool_calls=[{'name':'whiteboard_write','arguments':{'text':'must not happen'},'call_id':'c1'}])
            return response('Done in smaller steps.')
    fake=Fake();office=Office(tmp_path,llm=fake);office.new_project('Cut')
    rid=office.start_chat('Theo','Work');office.pool.shutdown(wait=True)
    run=office.runs[rid]
    assert run['status']=='completed' and run['truncations']==1 and 'cut_last' not in run, run.get('error')
    note=fake.requests[1][-1]['content']
    assert note.startswith('Your last answer was cut at the output limit (32,768 tokens) before its tool call was complete, so NOTHING in it was executed')
    assert 'write a long file in parts' in note
    assert any(x['kind']=='incomplete_model_turn' for x in run['trace']) and 'must not happen' not in office.agents['Theo']['pending_notes']
