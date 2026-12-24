"""Cancellation and failure must not leave phantom specialist conversations."""
from types import SimpleNamespace
import threading
import time

import pytest

from theoffice.engine import Office
from theoffice.research_tools import RESEARCH_TOOLS


def setup_consultation(tmp_path, model):
    office = Office(tmp_path, llm=model)
    office.new_project('Consultation lifecycle')
    task = office.create_task('Verify production behavior', owner='Linus', state='backlog')
    task.update(state='review', review={'status': 'running'})
    parent = {'id': 'parent', 'agent': 'Riley', 'kind': 'review', 'task_id': task['id'],
              'task_version': task['version'], 'cancel': False, 'status': 'running'}
    office.runs[parent['id']] = parent
    office.agents['Riley']['busy'] = True
    model.office = office
    model.parent = parent
    model.task = task
    return office, task, parent, office.tools_for(office.agents['Riley'], parent)['consult_specialist']


@pytest.mark.parametrize('change', ['parent_stop', 'task_version'])
def test_consultation_cancelled_during_provider_call_has_no_delivered_advice(tmp_path, change):
    class Model:
        def generate(self, *args, **kwargs):
            if change == 'parent_stop':
                self.office.stop('parent')
            else:
                self.task['version'] += 1
            return SimpleNamespace(content='This stale advice must not be delivered.', tool_calls=[], finish_reason='stop', metadata={})
    office, task, parent, consult = setup_consultation(tmp_path, Model())
    try:
        with pytest.raises(InterruptedError):
            consult('Linus', 'Which update function should I test?')
        assert all(dm['status'] not in ('queued', 'reading', 'visiting') for dm in office.dms)
        assert not any(dm['status'] == 'delivered' for dm in office.dms)
        assert not office.agents['Linus']['busy']
        assert task['state'] == 'review' and task['review']['status'] == 'running'
        assert next(r for r in office.runs.values() if r['kind'] == 'consultation')['status'] == 'stopped'
    finally:
        office.pool.shutdown(wait=True)


def test_failed_consultation_consumes_recipient_attempt_and_cleans_state(tmp_path):
    class Model:
        calls = 0
        def generate(self, *args, **kwargs):
            self.calls += 1
            raise RuntimeError('Provider unavailable')
    model = Model()
    office, task, parent, consult = setup_consultation(tmp_path, model)
    try:
        with pytest.raises(ValueError, match='failed'):
            consult('Linus', 'Where is the score updated?')
        with pytest.raises(ValueError, match='already consulted'):
            consult('Linus', 'Try again')
        assert model.calls == 1
        assert len(office.dms) == 1 and office.dms[0]['status'] == 'failed'
        assert not office.agents['Linus']['busy']
        assert task['review']['status'] == 'running'
    finally:
        office.pool.shutdown(wait=True)


def test_consultation_cannot_loop_on_rogue_tool_calls(tmp_path):
    class Model:
        calls = 0
        def generate(self, *args, **kwargs):
            self.calls += 1
            assert not {tool.__name__ for tool in kwargs['tools']} & {'write_file', 'edit_file', 'execute_command', 'publish_preview'}   # read-only (0330)
            return SimpleNamespace(content='', finish_reason='tool_calls', metadata={},
                tool_calls=[{'name': 'write_file', 'arguments': {'path': 'rogue.txt', 'content': 'No'}, 'call_id': 'rogue'}])
    model = Model()
    office, task, parent, consult = setup_consultation(tmp_path, model)
    try:
        with pytest.raises(ValueError, match='failed'):
            consult('Linus', 'Give advice only')
        assert model.calls == 1
        assert not office.path('rogue.txt').exists()
        assert office.dms[0]['status'] == 'failed'
        assert task['review']['status'] == 'running'
    finally:
        office.pool.shutdown(wait=True)


def test_scheduler_cannot_assign_work_to_reserved_specialist(tmp_path):
    entered, release = threading.Event(), threading.Event()
    class Model:
        def generate(self, *args, **kwargs):
            entered.set()
            assert release.wait(5), 'Test failed to release provider'
            return SimpleNamespace(content='Inspect the actual collision function.', tool_calls=[], finish_reason='stop', metadata={})
    office, task, parent, consult = setup_consultation(tmp_path, Model())
    queued = office.create_task('Separate implementation', owner='Linus', state='todo')
    result = []
    def run():
        try:
            result.append(consult('Linus', 'Which function should be inspected?'))
        except Exception as exc:
            result.append(exc)
    worker = threading.Thread(target=run)
    try:
        worker.start()
        assert entered.wait(5)
        office.tick(.1)
        assert office.agents['Linus']['busy']
        assert queued['state'] == 'todo'
        assert len(office.runs) == 2
        release.set()
        worker.join(5)
        assert not worker.is_alive()
        assert result and isinstance(result[0], str)
        assert not office.agents['Linus']['busy']
        assert queued['state'] == 'todo'
    finally:
        release.set()
        worker.join(5)
        office.pool.shutdown(wait=True)


def test_manager_consultation_reads_real_source_without_verification_authority(tmp_path):
    class Model:
        calls = 0
        def generate(self, *args, **kwargs):
            self.calls += 1
            names = {tool.__name__ for tool in kwargs['tools']}
            # Read-only inspection only (and looking at a rendered file, 0330): no writes, edits, browser or verdict authority.
            assert names == ({'project_info', 'task_experiments', 'read_file', 'list_files', 'search_files', 'render_file', 'run_program', 'run_check'} | RESEARCH_TOOLS)
            if self.calls == 1:
                return SimpleNamespace(content='', finish_reason='tool_calls', metadata={}, tool_calls=[
                    {'name': 'read_file', 'arguments': {'path': 'implementation.md'}, 'call_id': 'source'}])
            assert kwargs['messages'][-1]['role'] == 'tool'
            assert 'GROUND_TRUTH' in kwargs['messages'][-1]['content']
            return SimpleNamespace(content='The recorded source contains GROUND_TRUTH; QA should test its behavior.',
                                   tool_calls=[], finish_reason='stop', metadata={})
    model = Model()
    office, task, parent, _ = setup_consultation(tmp_path, model)
    office.path('implementation.md').write_text('GROUND_TRUTH')
    parent.update(agent='Theo', kind='orchestration')
    office.agents['Riley']['busy'] = False
    office.agents['Theo']['busy'] = True
    task['orchestration_recovery'] = {'status': 'running', 'source_files': office.source_manifest()}
    responses = []
    def invoke():
        try:
            responses.append(office.tools_for(office.agents['Theo'], parent)['consult_specialist']('Linus', 'Inspect the actual source and advise.'))
        except Exception as exc:
            responses.append(exc)
    worker = threading.Thread(target=invoke)
    try:
        worker.start()
        deadline = time.monotonic() + 5
        while worker.is_alive() and time.monotonic() < deadline:
            office.tick(1)
            time.sleep(.01)
        worker.join(.5)
        assert not worker.is_alive()
        answer = responses[0]
        assert isinstance(answer, str), repr(answer)
        assert model.calls == 2 and 'GROUND_TRUTH' in answer
        assert 'verify claims independently' in answer
        assert task['review'] == {'status': 'running'}
        child = next(run for run in office.runs.values() if run['kind'] == 'consultation')
        assert child['parent_run_id'] == parent['id']
        assert any(e.get('name') == 'read_file' and e['kind'] == 'tool_result' for e in child['trace'])
        assert not task.get('evidence')
    finally:
        parent['cancel'] = True
        worker.join(2)
        office.pool.shutdown(wait=True)


def test_explicit_task_anchor_allows_advisory_check_without_changing_task(tmp_path):
    import copy
    import json
    class AdvisoryModel:
        def __init__(self): self.calls=0;self.names=[]
        def generate(self,*args,**kwargs):
            self.calls+=1;self.names=[f.__name__ for f in kwargs['tools']]
            if self.calls==1:
                return SimpleNamespace(content='',tool_calls=[dict(name='run_program',arguments={'expect_output':'ADVISORY'},call_id='check')],finish_reason='stop',metadata={})
            report=json.loads(kwargs['messages'][-1]['content'])
            assert report['advisory'] and report['passed'] and not report['stale']
            return SimpleNamespace(content='Observed advisory output; independent QA is still needed.',tool_calls=[],finish_reason='stop',metadata={})
    model=AdvisoryModel();o=Office(tmp_path,llm=model);o.new_project('Advisory')
    try:
        o.path('app.py').write_text('print("ADVISORY")\n')
        t=o.create_task('App',owner='Linus',state='backlog')
        t['program']={'command':'python3 app.py'};t['environment_status']={'status':'blocked','detail':'keep'}
        before=copy.deepcopy(t)
        parent=dict(id='audit',agent='Theo',kind='audit',cancel=False,status='running',trace=[]);o.runs['audit']=parent
        answer=o.tools_for(o.agents['Theo'],parent)['consult_specialist']('Riley','Check the app',task_id=t['id'])
        consult=next(r for r in o.runs.values() if r.get('kind')=='consultation')
        assert 'independent QA' in answer and consult['task_id']==t['id']
        assert {'run_program','run_check'} <= set(model.names) and 'finish_review' not in model.names
        assert {k:v for k,v in t.items() if k not in ('attempts','experiments')}==before and 'program_checks' not in consult
        assert t['experiments'][-1]['advisory'] is True
        assert t['attempts'][-1]['run_id']==consult['id'] and t['attempts'][-1]['kind']=='consultation'
        report=next(e['report'] for e in consult['trace'] if e.get('kind')=='program_report')
        assert report['advisory'] and not report['stale']
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def test_advisory_permissions_and_source_staleness(tmp_path,monkeypatch):
    import copy
    import json
    import theoffice.programs as programs
    from theoffice.collaboration_policy import allowed_tools
    o=Office(tmp_path,llm=object());o.new_project('Advisory')
    try:
        path=o.path('app.py');path.write_text('print(1)\n')
        t=o.create_task('App',owner='Linus',state='backlog');t['program']={'command':'python3 app.py'}
        parent=dict(id='parent',agent='Theo',kind='audit',cancel=False,status='running',trace=[]);o.runs['parent']=parent
        r=dict(id='advice',agent='Riley',kind='consultation',task_id=t['id'],task_version=t['version'],parent_run_id='parent',cancel=False,trace=[])
        before=copy.deepcopy(t);a=o.agents['Riley'];tools=o.tools_for(a,r)
        def fake(*args,**kwargs):
            path.write_text('print(2)\n')
            return dict(passed=False,exit_code=1,stdout='',stderr='failed',files=[],failure_class='product')
        monkeypatch.setattr(programs,'run',fake)
        result=json.loads(tools['run_program']())
        assert result['advisory'] and result['stale'] and t==before and 'program_checks' not in r
        assert r['trace'][-1]['kind']=='program_report'
        path.write_text('print(1)\n')
        result=json.loads(tools['run_check']('python3 app.py'))
        assert result['advisory'] and result['stale'] and t==before and r['trace'][-1]['kind']=='diagnostic_report'
        a['tools'].remove('run_program')
        assert not {'run_program','run_check'} & allowed_tools(a,r,t)
        with pytest.raises(ValueError,match='not enabled'):tools['run_program']()
        with pytest.raises(ValueError,match='not enabled'):tools['run_check']('python3 app.py')
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def test_queued_consultation_retains_anchor_and_cancelled_task_fails(tmp_path):
    import time
    class Model:
        def generate(self,*args,**kwargs):
            return SimpleNamespace(content='Advice.',tool_calls=[],finish_reason='stop',metadata={})
    o=Office(tmp_path,llm=Model());o.new_project('Queued')
    try:
        t=o.create_task('App',owner='Linus',state='backlog');parent=dict(id='p',agent='Theo',kind='audit',cancel=False,status='running',trace=[]);o.runs['p']=parent
        o.agents['Riley']['busy']=True
        o.tools_for(o.agents['Theo'],parent)['consult_specialist']('Riley','Inspect',task_id=t['id'])
        assert o.dms[-1]['task_id']==t['id']
        o.agents['Riley']['busy']=False;o._deliver_consultations()
        deadline=time.monotonic()+5
        while time.monotonic()<deadline and o.dms[0]['status']=='reading':time.sleep(.01)
        assert o.dms[0]['status']=='answered'
        assert next(r for r in o.runs.values() if r.get('kind')=='consultation')['task_id']==t['id']
        p2=dict(id='p2',agent='Theo',kind='audit',cancel=False,status='running',trace=[]);o.runs['p2']=p2
        o.agents['Ada']['busy']=True;o.tools_for(o.agents['Theo'],p2)['consult_specialist']('Ada','Inspect',task_id=t['id'])
        t['state']='cancelled';o._deliver_consultations()
        assert o.dms[-1]['status']=='failed' and 'cancelled' in o.dms[-1]['error']
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def test_queued_anchor_changed_before_dispatch_fails_explicitly(tmp_path):
    class Model:
        def generate(self,*args,**kwargs): raise AssertionError('stale question dispatched')
    o=Office(tmp_path,llm=Model());o.new_project('Queued revision')
    try:
        t=o.create_task('App',owner='Linus',state='backlog');parent=dict(id='p',agent='Theo',kind='audit',cancel=False,status='completed',trace=[]);o.runs['p']=parent
        o.agents['Riley']['busy']=True;o.tools_for(o.agents['Theo'],parent)['consult_specialist']('Riley','Inspect',task_id=t['id'])
        t['version']+=1;o.agents['Riley']['busy']=False;o._deliver_consultations()
        assert o.dms[-1]['status']=='failed' and 'changed' in o.dms[-1]['error']
        assert not any(r.get('kind')=='consultation' for r in o.runs.values())
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def test_queued_consultation_stops_if_parent_cancelled_during_provider_call(tmp_path):
    class Model:
        def generate(self,*args,**kwargs):
            self.office.runs['p']['cancel']=True
            return SimpleNamespace(content='Must not deliver',tool_calls=[],finish_reason='stop',metadata={})
    model=Model();o=Office(tmp_path,llm=model);model.office=o;o.new_project('Queued cancellation')
    try:
        t=o.create_task('App',owner='Linus',state='backlog');parent=dict(id='p',agent='Theo',kind='audit',cancel=False,status='completed',trace=[]);o.runs['p']=parent
        o.agents['Riley']['busy']=True;o.tools_for(o.agents['Theo'],parent)['consult_specialist']('Riley','Inspect',task_id=t['id'])
        o.agents['Riley']['busy']=False;o._deliver_consultations()
        deadline=time.monotonic()+5
        while time.monotonic()<deadline and o.dms[0]['status']=='reading':time.sleep(.01)
        assert o.dms[0]['status']=='failed'
        assert not any(d.get('reply_to')==o.dms[0]['id'] for d in o.dms)
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def test_advisory_diagnostic_detects_unlisted_source_change(tmp_path,monkeypatch):
    import json
    import theoffice.programs as programs
    o=Office(tmp_path,llm=object());o.new_project('Diagnostic source')
    try:
        o.path('app.py').write_text('pass\n');unlisted=o.path('other.txt');unlisted.write_text('before')
        t=o.create_task('App',owner='Linus',state='backlog',output_paths=['app.py']);t['program']={'command':'python3 app.py'}
        parent=dict(id='p',agent='Theo',kind='audit',cancel=False,status='completed',trace=[]);o.runs['p']=parent
        r=dict(id='r',agent='Riley',kind='consultation',queued_consultation=True,parent_run_id='p',task_id=t['id'],task_version=t['version'],cancel=False,trace=[])
        def fake(*args,**kwargs):
            unlisted.write_text('after')
            return dict(passed=True,exit_code=0,stdout='',stderr='',files=[])
        monkeypatch.setattr(programs,'run',fake)
        result=json.loads(o.tools_for(o.agents['Riley'],r)['run_check']('python3 app.py'))
        assert result['advisory'] and result['stale'] and 'other.txt' in result['source_files']
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()
