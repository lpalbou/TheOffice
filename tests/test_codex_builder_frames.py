"""An item builder may choose to see a browser capture, without getting a growing gallery every turn."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
import test_codex_items as items
from test_tool_offer import Recorder


class Seeing(Recorder):
    def generate(self, *args, **kwargs):
        answer=super().generate(*args, **kwargs)
        files=[Path(s)for s in kwargs.get('media',[])]
        self.requests[-1].update(paths=[p.name for p in files], digests=[hashlib.sha256(p.read_bytes()).hexdigest() for p in files])
        return answer


@pytest.fixture
def scratch():
    case = items.ItemAcceptance()
    case.setUp()
    try:
        office=case.office
        task,old,_=case.start()
        agent=office.agents[task['owner']]
        assert 'browser_test' in agent['tools']
        task.update(preview='index.html')
        case.write('index.html', '<!doctype html><meta charset="utf-8"><title>Trial</title><body style="background:#182433;color:white">New route</body>')
        office.runs.pop(old['id'])
        yield office,task,agent
    finally:
        case.doCleanups()


def request_tool(n, **kwargs):
    tool=kwargs.pop('_tool','browser_test')
    return dict(content='Inspect.',tool_calls=[dict(name=tool,arguments=kwargs,call_id='tool'+str(n))])


def screen(n, view='yes'):
    args=dict(origin='file',actions=[dict(action='evaluate',expression=f"document.body.style.background='rgb({32*n},33,44)'"),
                               dict(action='assert',expression='document.title',expected='Trial')])
    if view!='default':
        args['inspect_frame']=view=='yes'
    return request_tool(n, **args)


def actual(sample, *commands):
    office,task,agent=sample
    llm=Seeing(*commands, request_tool('stop',_tool='report_progress',summary='Saw output.',status='blocked',
                     next_step='Wait for a file.',blocker='Missing dataset.'),dict(content='Await dataset.'))
    office.injected_llm=llm
    agent['turn_limit']=len(commands)+4
    with office.lock:
        run=office._start(agent,office.item_request(task),'task',task['id'])
    office.pool.shutdown(wait=True)
    return run,llm.requests


def test_browser_work_is_text_only_by_default(scratch):
    r,req=actual(scratch,screen(1,'default'),request_tool(2,_tool='read_file',path='query.js'))
    assert len(req)>=3, r.get('error')
    assert len(r.get('browser_checks',[]))==1, str(r['trace'])[-2800:]
    assert r['browser_checks'][0]['screenshot'] and r['browser_checks'][0]['passed'],r['browser_checks'][0]
    assert all(not x['paths'] for x in req)


def test_images_appear_on_request_and_clear_after_each_next_turn(scratch):
    read=lambda n:request_tool(n,_tool='read_file',path='query.js')
    r,req=actual(scratch,screen(1),read(2),screen(3),read(4),screen(5),read(6))
    assert len(req)>=7,r.get('error')
    assert 'inspect_frame' in req[0]['tools']['browser_test']
    assert len(r.get('browser_checks',[]))==3,str(r['trace'])[-900:]
    checks=[row['screenshot'] for row in r['browser_checks']]
    assert all(checks) and all(t['passed']for t in r['browser_checks'])
    assert [r['paths']for r in req[:7]]==[[],checks[:1],[],checks[:2],[],checks[1:3],[]]
    assert all('.qa/' not in json.dumps(x['messages']) for x in req)
    assert len(set(req[3]['digests']+req[5]['digests']))==3
    assert not r.get('requested_media') and not r.get('pending_browser_frame')
    assert 'inspect_frame' in (req[0]['system']+json.dumps(req[0]['messages']))



def test_exact_scope_and_missing_screenshot_never_expose_another_image(scratch):
    office,task,agent=scratch
    folder=office.workspace/'.qa'
    folder.mkdir(exist_ok=True)
    old=folder/'builder-0.png'
    old.write_bytes(b'old')
    latest=folder/'builder-1.png'
    foreign=folder/'other-1.png'
    foreign.write_bytes(b'different run')
    run=dict(kind='task',id='builder',task_id=task['id'],pending_browser_frame=latest.name,
             browser_checks=[dict(screenshot=p.name,inspect_frame=True) for p in (old,latest)])
    assert office.builder_frames(run)==[]
    latest.symlink_to(foreign)
    assert office.builder_frames(run)==[]
    latest.unlink()
    latest.write_bytes(b'new')
    assert office.builder_frames(run)==[str(old),str(latest)]
    assert office.builder_frames(dict(run,kind='review'))==[]
    assert office.builder_frames(dict(run,id='other'))==[]
    assert office.builder_frames(dict(run,pending_browser_frame=''))==[]
    run['browser_checks'][0]['inspect_frame']=False
    assert office.builder_frames(run)==[str(latest)]
    run['browser_checks'][1]['screenshot']=run['pending_browser_frame']=foreign.name
    assert office.builder_frames(run)==[]
    run['browser_checks'][1]['screenshot']=run['pending_browser_frame']='../index.html'
    assert office.builder_frames(run)==[]


def test_model_cannot_name_an_image_or_make_a_string_true(scratch):
    office,task,agent=scratch
    r=dict(id='scope',kind='task',agent=agent['name'],task_id=task['id'],trace=[])
    tool=office.tools_for(agent,r)['browser_test']
    for value in (1, 'false', '../other-run.png', ['other']):
        with pytest.raises(ValueError,match='inspect_frame'):
            tool(actions=[dict(action='evaluate',expression='true')], inspect_frame=value)
    assert not r.get('pending_browser_frame')
    review=office.tools_for(office.agents['Riley'],dict(kind='review',task_id=task['id']))
    assert 'inspect_frame' not in review['browser_test']._tool_definition.parameters


def test_no_capture_leaves_text_only_feedback(scratch,monkeypatch):
    office,task,agent=scratch
    import theoffice.engine as engine
    original=engine.subprocess.run
    def tool(args,*a,**kw):
        if isinstance(args,list) and args[0]=='node' and str(args[1]).endswith('browser-check.mjs'):
            return SimpleNamespace(returncode=0,stderr='',stdout=json.dumps(dict(passed=True,errors=[],steps=[
                dict(action='evaluate',actual='shown',passed=True),
                dict(action='assert',actual='Trial',expected='Trial',passed=True)])))
        return original(args,*a,**kw)
    monkeypatch.setattr(engine.subprocess,'run',tool)
    r,req=actual(scratch,screen(1))
    assert not any(x['paths'] for x in req)
    assert 'No frame was captured' in r['browser_checks'][0]['visual_input']
    assert not r.get('pending_browser_frame')



def test_a_failed_assertion_can_still_return_the_rendered_page(scratch):
    command=screen(1)
    command['tool_calls'][0]['arguments']['actions'][1]['expected']='Missing page title'
    run,requests=actual(scratch,command,request_tool(2,_tool='read_file',path='query.js'))
    result=run['browser_checks'][0]
    assert not result['passed']
    assert requests[1]['paths']==[result['screenshot']]
    assert not requests[2]['paths']
