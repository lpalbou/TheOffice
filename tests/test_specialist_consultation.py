import json
from types import SimpleNamespace
import pytest
from theoffice.engine import Office
from theoffice.research_tools import RESEARCH_TOOLS
from theoffice.collaboration_policy import allowed_tools, DM_TOOLS

# A consultation may look things up to ground its answer (0330): the read-only tools a DM has, never a write.
CONSULT_TOOLS={'project_info','task_experiments','read_file','list_files','search_files','render_file'} | RESEARCH_TOOLS


def destination(a):
    """Where a teammate is walking to (the last point of their route), or where they stand."""
    return list((a.get('waypoints') or [a['target']])[-1]) if a['target'] else [a['x'],a['z']]

class Model:
    def __init__(self):self.calls=[]
    def generate(self,*args,**kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(content='Use the actual collision update and inspect the resulting score.',tool_calls=[],finish_reason='stop',metadata={})


def test_reviewer_consults_engineer_directly_and_retains_independence(tmp_path):
    model=Model();office=Office(tmp_path,llm=model);office.new_project('Consult')
    task=office.create_task('Review game',owner='Linus',state='backlog');task.update(state='review',review={'status':'running'})
    reviewer=office.agents['Riley'];run={'id':'parent','agent':'Riley','kind':'review','task_id':task['id'],'task_version':task['version'],'cancel':False}
    endpoint=office.save_endpoint({'name':'Engineer endpoint','base_url':'http://engineer.local/v1'})
    office.set_agent('Linus',endpoint_id=endpoint['id'],model='engineer-model')
    assert 'consult_specialist' in allowed_tools(reviewer,run,task)
    answer=office.tools_for(reviewer,run)['consult_specialist']('Linus','Which real update path handles score?')
    assert 'actual collision update' in answer and 'verify claims independently' in answer
    assert [(d['sender'],d['recipient'],d['status']) for d in office.dms]==[('Riley','Linus','answered'),('Linus','Riley','delivered')]
    consultation=next(r for r in office.runs.values() if r['kind']=='consultation')
    assert consultation['status']=='completed' and consultation['agent']=='Linus'
    assert consultation['configuration']['endpoint_id']==endpoint['id'] and consultation['configuration']['model']=='engineer-model'
    assert {f.__name__ for f in model.calls[0]['tools']}==CONSULT_TOOLS | {'run_program','run_check'} and task['state']=='review' and task['review']['status']=='running'
    request=model.calls[0]['messages'][-1]['content']   # the PROJECT STATUS, the brief of the task it is about, then the question (0330)
    assert request.startswith('PROJECT STATUS') and 'THE TASK THIS IS ABOUT (its brief)' not in request and request.endswith('From Riley: Which real update path handles score?')
    assert not office.agents['Linus']['busy']
    with pytest.raises(ValueError,match='already consulted'):office.tools_for(reviewer,run)['consult_specialist']('Linus','Again?')
    assert len(office.runs)==1
    office.pool.shutdown()


def test_consultations_respect_opt_out_no_recursion_and_busy_teammates(tmp_path):
    office=Office(tmp_path,llm=Model());office.new_project('Consent')
    reviewer=office.agents['Riley'];run={'id':'parent','agent':'Riley','kind':'review','cancel':False}
    reviewer['tools'].remove('consult_specialist')
    assert 'consult_specialist' not in allowed_tools(reviewer,run)
    assert allowed_tools(office.agents['Linus'],{'kind':'consultation'})==CONSULT_TOOLS==DM_TOOLS
    assert 'consult_specialist' not in allowed_tools(office.agents['Linus'],{'kind':'meeting'})
    assert 'consult_specialist' not in allowed_tools(office.agents['Linus'],{'kind':'dm'})
    reviewer['tools'].append('consult_specialist')
    office.agents['Linus']['busy']=True   # a busy teammate answers when free (0330): the question is queued, nothing runs yet
    assert 'your question is queued' in office.tools_for(reviewer,run)['consult_specialist']('Linus','Question?')
    assert [(d['sender'],d['recipient'],d['status'],d['queued']) for d in office.dms]==[('Riley','Linus','waiting',True)] and not office.runs
    with pytest.raises(ValueError,match='cannot start'):office.tools_for(reviewer,{'kind':'consultation'})['consult_specialist']('Ada','Question?')
    office.pool.shutdown()


def test_legacy_migration_enables_consultation_only_for_existing_communication_permission(tmp_path):
    office=Office(tmp_path,llm=Model());office.new_project('Legacy');pid=office.project['id'];office._save()
    path=office.workspace/'.office.json';data=json.loads(path.read_text());data.pop('consultation_version')
    for agent in data['agents'].values():agent['tools']=[t for t in agent['tools'] if t!='consult_specialist']
    data['agents']['Ada']['tools'].remove('send_dm');path.write_text(json.dumps(data))
    office.open_project(pid)
    assert 'consult_specialist' in office.agents['Riley']['tools']
    assert 'consult_specialist' not in office.agents['Ada']['tools']
    office.agents['Riley']['tools'].remove('consult_specialist');office._save();office.open_project(pid)
    assert 'consult_specialist' not in office.agents['Riley']['tools']
    office.pool.shutdown()


def test_consultation_reply_reaches_reviewing_model_as_tool_result(tmp_path):
    class Conversational:
        def __init__(self):self.reviewer_calls=[];self.specialist_tools=None
        def generate(self,*args,**kwargs):
            if kwargs['system_prompt'].startswith('You are Linus,'):
                self.specialist_tools=kwargs['tools']
                return SimpleNamespace(content='The production update increments the score.',tool_calls=[],finish_reason='stop',metadata={})
            self.reviewer_calls.append(kwargs)
            if len(self.reviewer_calls)==1:
                return SimpleNamespace(content='',tool_calls=[{'name':'consult_specialist','arguments':{'recipient':'Linus','question':'Where does score change?'},'call_id':'consult-1'}],finish_reason='stop',metadata={})
            return SimpleNamespace(content='I still need independent evidence.',tool_calls=[],finish_reason='stop',metadata={})
    model=Conversational();office=Office(tmp_path,llm=model);office.new_project('Reviewer')
    task=office.create_task('Game',state='backlog');task.update(state='review',review={'status':'running'})
    with office.lock:run=office._start(office.agents['Riley'],'Review the game','review',task['id'])
    office.pool.shutdown(wait=True)
    assert run['status']=='completed' and {f.__name__ for f in model.specialist_tools}==CONSULT_TOOLS | {'run_program','run_check'}
    assert 'production update increments the score' in model.reviewer_calls[1]['messages'][-1]['content']
    assert task['review']['verdict']=='blocked'
    assert len(office.dms)==2


def test_manager_meets_specialist_and_grounds_reply_in_real_file(tmp_path):
    import threading,time
    class Grounded:
        def __init__(self):self.calls=0;self.tools=[];self.office=None;self.at_desk=False;self.meetings=[]
        def generate(self,*args,**kwargs):
            self.calls+=1;self.tools=[f.__name__ for f in kwargs['tools']]
            theo,linus=self.office.agents['Theo'],self.office.agents['Linus'];self.meetings.extend(self.office.meetings)
            self.at_desk|=not theo['target'] and abs(theo['x']-linus['x']-1.1)<.01 and abs(theo['z']-linus['z'])<.01
            if self.calls==1:return SimpleNamespace(content='',tool_calls=[{'name':'read_file','arguments':{'path':'evidence.txt'},'call_id':'read'}],finish_reason='stop',metadata={})
            assert 'Actual collision path' in kwargs['messages'][-1]['content']
            return SimpleNamespace(content='Inspect the actual collision path.',tool_calls=[],finish_reason='stop',metadata={})
    model=Grounded();office=Office(tmp_path,llm=model);model.office=office;office.new_project('Recovery')
    office.path('evidence.txt').write_text('Actual collision path')
    task=office.create_task('Build',state='backlog');task['orchestration_recovery']={'source_files':office.source_manifest()}
    parent={'id':'parent','agent':'Theo','kind':'orchestration','task_id':task['id'],'task_version':task['version'],'status':'running','cancel':False}
    office.runs['parent']=parent;office.agents['Theo']['busy']=True
    office.meetings.append(dict(a='Ada',b='Riley',task_id=task['id'],version=task['version'],kind='talk',topic='Another meeting',status='first'))   # the meeting space is in use
    result=[];errors=[]
    def invoke():
        try:result.append(office.tools_for(office.agents['Theo'],parent)['consult_specialist']('Linus','What source should we inspect?'))
        except Exception as exc:errors.append(exc)
    thread=threading.Thread(target=invoke);thread.start();deadline=time.monotonic()+5
    while thread.is_alive() and time.monotonic()<deadline:office.tick(1);time.sleep(.01)
    thread.join(2)
    assert not thread.is_alive() and not errors and 'actual collision path' in result[0]
    # Theo walked to Linus's desk although the meeting space was in use (0330), and walks back.
    assert model.at_desk and not any(m.get('kind')=='consultation' for m in model.meetings)
    assert 'read_file' in model.tools and 'write_file' not in model.tools and 'consult_specialist' not in model.tools
    assert len(office.dms)==2 and office.dms[0]['parent_run_id']=='parent' and office.dms[0]['place']=='desk'
    assert destination(office.agents['Theo'])==office.agents['Theo']['home'] and len(office.meetings)==1 and task['state']=='backlog'
    office.pool.shutdown()


def test_manager_consultation_cancelled_while_walking_cleans_up(tmp_path):
    import threading,time
    office=Office(tmp_path,llm=Model());office.new_project('Recovery')
    task=office.create_task('Build',state='backlog');task['orchestration_recovery']={'source_files':office.source_manifest()}
    parent={'id':'parent','agent':'Theo','kind':'orchestration','task_id':task['id'],'task_version':task['version'],'status':'running','cancel':False}
    office.runs['parent']=parent;office.agents['Theo']['busy']=True;errors=[]
    def invoke():
        try:office.tools_for(office.agents['Theo'],parent)['consult_specialist']('Linus','What next?')
        except Exception as exc:errors.append(exc)
    thread=threading.Thread(target=invoke);thread.start();deadline=time.monotonic()+3
    while not office.dms and time.monotonic()<deadline:time.sleep(.01)
    with office.lock: walking=destination(office.agents['Theo'])
    assert walking==[office.agents['Linus']['x']+1.1,office.agents['Linus']['z']] and office.agents['Linus']['busy']   # on his way to Linus's desk
    office.stop('parent');thread.join(2)
    assert not thread.is_alive() and isinstance(errors[0],InterruptedError)
    assert not office.meetings and office.dms[0]['status']=='failed' and not office.agents['Linus']['busy']
    assert destination(office.agents['Theo'])==office.agents['Theo']['home']   # and back to his own
    assert next(r for r in office.runs.values() if r['kind']=='consultation')['status']=='stopped'
    office.pool.shutdown()


def test_manager_consults_then_records_real_recovery_decision(tmp_path):
    import threading,time
    class Model:
        def __init__(self):self.theo=0;self.linus=0;self.specialist_tools=[]
        def generate(self,*args,**kwargs):
            if kwargs['system_prompt'].startswith('You are Linus,'):
                self.linus+=1;self.specialist_tools=[f.__name__ for f in kwargs['tools']]
                if self.linus==1:return SimpleNamespace(content='',tool_calls=[{'name':'read_file','arguments':{'path':'evidence.txt'},'call_id':'read'}],finish_reason='stop',metadata={})
                return SimpleNamespace(content='The existing file has the actual update path.',tool_calls=[],finish_reason='stop',metadata={})
            self.theo+=1
            if self.theo==1:return SimpleNamespace(content='',tool_calls=[{'name':'consult_specialist','arguments':{'recipient':'Linus','question':'What work is already present?'},'call_id':'consult'}],finish_reason='stop',metadata={})
            assert 'existing file has the actual update path' in kwargs['messages'][-1]['content']
            return SimpleNamespace(content='',tool_calls=[{'name':'resolve_stall','arguments':{'action':'retry','rationale':'Continue from the inspected implementation.'},'call_id':'decision'}],finish_reason='stop',metadata={})
    model=Model();office=Office(tmp_path,llm=model);office.new_project('Recovery')
    office.path('evidence.txt').write_text('Actual update path')
    task=office.create_task('Build',state='backlog');task['dependencies']=[99]
    task['orchestration_recovery']={'status':'running','reason':'owner','task_version':task['version'],'source_files':office.source_manifest()}
    office.agents['Linus']['tools'].remove('list_files')
    with office.lock:run=office._start(office.agents['Theo'],'Resolve the stalled work','orchestration',task['id'])
    deadline=time.monotonic()+5
    while run['status'] in ('queued','running') and time.monotonic()<deadline:office.tick(1);time.sleep(.01)
    assert run['status']=='completed' and run['stall_resolution']=='retry'
    assert task['orchestration_recovery']['status']=='dispatched' and task['dependencies']==[99]
    assert 'read_file' in model.specialist_tools and 'list_files' not in model.specialist_tools
    assert not {'browser_test','finish_review','write_file','consult_specialist'} & set(model.specialist_tools)
    assert len(office.dms)==2 and not office.meetings
    office.pool.shutdown(wait=True)


def test_manager_decision_requires_relevant_consult_or_documented_unavailability(tmp_path):
    office=Office(tmp_path,llm=Model());office.new_project('Recovery')
    task=office.create_task('Build',state='backlog')
    task['orchestration_recovery']={'status':'running','reason':'owner','task_version':task['version'],'source_files':office.source_manifest()}
    run={'id':'manager','agent':'Theo','kind':'orchestration','task_id':task['id'],'task_version':task['version'],'status':'running','cancel':False}
    office.runs['manager']=run
    with pytest.raises(ValueError,match='Consult Linus'):office.resolve_stall(run,'retry','Try the existing work')
    assert task['state']=='backlog'
    office.agents['Linus']['busy']=True
    office.resolve_stall(run,'retry','The owner is currently busy; queue the existing work.')
    assert task['state']=='todo' and 'Linus' in task['orchestration_recovery']['consultation_unavailable']
    office.pool.shutdown()


def test_consultation_indexes_specialist_work_and_omits_asker_brief(tmp_path):
    model=Model();o=Office(tmp_path,llm=model);o.new_project('Consult evidence')
    own=o.create_task('API investigation',owner='Linus',state='backlog')
    own['last_report']=dict(text='Verified API evidence '+('x'*500),run_id='saved-run',time='2026-01-01')
    task=o.create_task('Caller task',owner='Mara',state='backlog',context='FULL BRIEF SHOULD NOT BE IN REQUEST')
    run={'id':'parent','agent':'Mara','kind':'task','task_id':task['id'],'task_version':task['version'],'cancel':False}
    o.tools_for(o.agents['Mara'],run)['consult_specialist']('Linus','What API was verified?')
    request=model.calls[0]['messages'][-1]['content']
    assert 'YOUR RELEVANT PRIOR WORK' in request and 'Verified API evidence' in request and 'saved-run' in request
    assert 'FULL BRIEF SHOULD NOT BE IN REQUEST' not in request
    assert json.loads(o.tools_for(o.agents['Mara'],run)['project_info'](task_id=own['id'],field='last_report'))['text']==own['last_report']['text']
    o.pool.shutdown();o.preview_sites.shutdown()


def test_consultation_last_turn_requests_answer_without_tools(tmp_path):
    class ToolLoop:
        def __init__(self): self.calls=[]
        def generate(self,*args,**kwargs):
            self.calls.append(kwargs)
            if not kwargs['tools']:
                return SimpleNamespace(content='Partial answer; source remains uncertain.',tool_calls=[],finish_reason='stop',metadata={})
            return SimpleNamespace(content='',tool_calls=[dict(name='list_files',arguments={},call_id='call-'+str(len(self.calls)))],finish_reason='stop',metadata={})
    model=ToolLoop();o=Office(tmp_path,llm=model);o.new_project('Bounded consultation')
    o.agents['Linus']['turn_limit']=2
    run={'id':'parent','agent':'Mara','kind':'task','cancel':False}
    answer=o.tools_for(o.agents['Mara'],run)['consult_specialist']('Linus','Which source?')
    assert len(model.calls)==2 and not model.calls[-1]['tools']
    assert 'final consultation turn' in model.calls[-1]['messages'][-1]['content']
    assert 'Partial answer' in answer
    o.pool.shutdown();o.preview_sites.shutdown()
