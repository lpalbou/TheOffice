"""Offline checks for the opt-in visible-room trial driver."""
import threading
import pytest
from theoffice.inference_spend import ProjectTokenBudget
from live_visible_delivery import ApplicationGate, safe_rooms


def test_proxy_gate_shares_project_ledger_and_accounts_concurrent_calls(tmp_path):
    ledger=ProjectTokenBudget.for_project(tmp_path);ledger.set_limit(input_tokens=500_000,output_tokens=30_000)
    gate=ApplicationGate(tmp_path);barrier=threading.Barrier(2);errors=[]
    def worker(n):
        try:
            gate.begin();barrier.wait(timeout=2);gate.finish({'prompt_tokens':n,'completion_tokens':2})
        except Exception as exc:errors.append(exc)
    threads=[threading.Thread(target=worker,args=(n,)) for n in (10,20)]
    for thread in threads:thread.start()
    for thread in threads:thread.join(timeout=5)
    assert not errors and all(not thread.is_alive() for thread in threads)
    state=ledger.snapshot();assert state['charged']=={'input_tokens':30,'output_tokens':4}
    assert state['outstanding_calls']==0 and gate.inflight==0


def test_proxy_gate_fail_closed_on_unknown_usage_and_budget(tmp_path):
    ledger=ProjectTokenBudget.for_project(tmp_path);ledger.set_limit(input_tokens=500_000,output_tokens=30_000)
    gate=ApplicationGate(tmp_path);gate.begin();gate.finish(None,failed=True)
    assert gate.reason=='unknown_usage' and ledger.snapshot()['charged']=={'input_tokens':200_000,'output_tokens':8192}
    with pytest.raises(RuntimeError):gate.begin()
    other=tmp_path/'other';other.mkdir();second=ProjectTokenBudget.for_project(other);second.set_limit(input_tokens=100_000,output_tokens=30_000)
    held=ApplicationGate(other)
    with pytest.raises(Exception):held.begin()
    assert held.reason=='reservation_failed' and held.inflight==0


def test_receipt_room_state_does_not_include_briefs_or_credentials():
    result=safe_rooms({'projects':[{'id':'x','paused':True,'closed':False,'brief':'private','token':'secret'}]})
    assert result[0]['id']=='x' and 'brief' not in result[0] and 'token' not in result[0]


def test_offline_driver_scaffold_creates_only_new_rooms_and_budgets_before_start(tmp_path,monkeypatch):
    import json
    import live_visible_delivery as driver
    root=tmp_path/'office3d';root.mkdir();projects=root/'projects';projects.mkdir()
    (projects/'.settings.json').write_text(json.dumps({'endpoints':[{'id':'air','name':'AIRelays','base_url':'https://example.invalid/v1','models':['gpt-6-luna']}]}))
    for name in ('abstractcore','abstracttui'):
        source=tmp_path/name;source.mkdir();(source/'README.md').write_text(name)
    for file in ('engine.py','delivery_process.py','context_packets.py','inference_spend.py','spending_control.py','programs.py','terminal_script.py','tests/live_visible_delivery.py','tests/experiment_inference_proxy.py'):
        p=root/file;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('source')
    calls=[];rooms={};started=set()
    class FakeProxy:
        def __init__(self,base,credential,gate):self.url='http://127.0.0.1:12345/v1';self.token='temporary-test-token';self.closed=False;self.gate=gate
        def close(self):self.closed=True
    def api(base,path,data=None):
        calls.append((path,data))
        if data is None:
            if path.startswith('state?'):
                pid=path.split('project_id=')[1];return {'project':rooms[pid],'runs':[],'tasks':[]}
            return {'office':{'floors':[{'id':'floor-1'}]},'projects':[{'id':'old','paused':True,'closed':False}]+list(rooms.values())}
        if path=='office-layout':return {'floors':[{'id':'floor-1'},{'id':'floor-2'}]}
        if path=='project' and data.get('action')=='pause':
            rooms[data['id']]['paused_at']='paused';return {}
        if path=='project':
            pid='new-'+str(len(rooms));workspace=projects/pid;workspace.mkdir();rooms[pid]={'id':pid,'folder':str(workspace),'paused_at':None,'spending_budget':{'hold_reason':None}};return rooms[pid]
        if path=='project-budget':
            rooms[data['project_id']]['limits']=(data['input_tokens'],data['output_tokens'])
            rooms[data['project_id']]['spending_budget']['limits']={'input_tokens':data['input_tokens'],'output_tokens':data['output_tokens']}
            return {}
        if path=='kickoff':
            assert rooms[data['project_id']]['limits']==(driver.INPUT_LIMIT,driver.OUTPUT_LIMIT)
            started.add(data['project_id']);rooms[data['project_id']]['spending_budget']['hold_reason']='budget_exhausted';return {}
        raise AssertionError((path,data))
    monkeypatch.setattr(driver,'ROOT',root);monkeypatch.setattr(driver,'request',api);monkeypatch.setattr(driver,'Proxy',FakeProxy)
    monkeypatch.setattr(driver,'load_keys',lambda source:{('air','https://example.invalid/v1'):'credential-not-in-receipt'})
    driver.main(['--launch','--seconds','1','--hold-grace','0'])
    creates=[data for path,data in calls if path=='project' and data and 'title' in data]
    assert [x['room_slot'] for x in creates]==[0,1] and len(started)==2
    assert {data['id'] for path,data in calls if path=='project' and data.get('action')=='pause'}==set(rooms)
    receipt=next((root/'test-results').glob('visible-delivery-*/summary.json')).read_text()
    start=next((root/'test-results').glob('visible-delivery-*/start.json')).read_text()
    assert 'credential-not-in-receipt' not in receipt+start and 'temporary-test-token' not in receipt+start
    assert all('application-endpoint.json' not in x['path'] for room in json.loads(receipt)['rooms'] for x in room['files'])


def test_drain_reports_pending_at_bounded_deadline():
    from types import SimpleNamespace
    from live_visible_delivery import drain_rooms
    current=[0.0]
    def clock():return current[0]
    def sleep(value):current[0]+=value
    gate=SimpleNamespace(inflight=1,budget=SimpleNamespace(snapshot=lambda:{'outstanding_calls':2}))
    drained,pending=drain_rooms([('team','room')],{'room':gate},lambda pid:{'runs':[{'id':'run','status':'running'}]},seconds=240,clock=clock,sleep=sleep)
    assert not drained and current[0]>=240
    assert pending['room']=={'active_run_ids':['run'],'outstanding_calls':2,'proxy_inflight':1}


def test_hold_checkpoint_resets_when_a_room_resumes():
    from live_visible_delivery import HoldCheckpoint
    checkpoint=HoldCheckpoint(300)
    assert not checkpoint.expired(True,10)
    assert not checkpoint.expired(True,309)
    assert not checkpoint.expired(False,310)
    assert not checkpoint.expired(True,311)
    assert not checkpoint.expired(True,610)
    assert checkpoint.expired(True,611)
    assert HoldCheckpoint(0).expired(True,1)


def test_proxy_reservation_hold_clears_only_after_allowance_extension(tmp_path):
    ledger=ProjectTokenBudget.for_project(tmp_path);ledger.set_limit(input_tokens=100_000,output_tokens=30_000)
    gate=ApplicationGate(tmp_path)
    with pytest.raises(Exception):gate.begin()
    gate.refresh();assert gate.reason=='reservation_failed'
    ledger.set_limit(input_tokens=300_000,output_tokens=30_000)
    gate.refresh();assert gate.reason is None
    gate.begin();gate.finish({'prompt_tokens':1,'completion_tokens':1})


def test_resume_reuses_room_and_proxy_without_reseeding_or_budget_changes(tmp_path,monkeypatch):
    import json
    import live_visible_delivery as driver
    root=tmp_path/'office3d';root.mkdir();projects=root/'projects';projects.mkdir()
    (projects/'.settings.json').write_text(json.dumps({'endpoints':[{'id':'air','name':'AIRelays','base_url':'https://example.invalid/v1','models':['gpt-6-luna']}]}))
    for file in ('engine.py','delivery_process.py','context_packets.py','inference_spend.py','spending_control.py','programs.py','terminal_script.py','tests/live_visible_delivery.py','tests/experiment_inference_proxy.py'):
        path=root/file;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('source')
    trial=root/'test-results'/'visible-delivery-existing';trial.mkdir(parents=True)
    rooms={};room_list=[];binds=[];calls=[]
    for i,arm in enumerate(('baseline','team')):
        pid='room-'+str(i);workspace=projects/pid;refs=workspace/'references';refs.mkdir(parents=True)
        (refs/'application-endpoint.json').write_text(json.dumps({'base_url':f'http://127.0.0.1:{21000+i}/v1','model':'gpt-6-luna','api_key':'token-'+str(i)}))
        rooms[pid]={'id':pid,'folder':str(workspace),'paused_at':'paused','model_config':{'endpoint_id':'air','model':'gpt-6-luna','reasoning':'medium'},'spending_budget':{'hold_reason':'budget_exhausted','limits':{'input_tokens':3100000+i,'output_tokens':125000+i}}}
        room_list.append({'arm':arm,'project_id':pid})
    (trial/'start.json').write_text(json.dumps({'floor_id':'floor-4','rooms':room_list,'references':{}}))
    (trial/'original-room-state.json').write_text(json.dumps([{'id':'old','paused':True}]))
    class FakeProxy:
        def __init__(self,base,credential,gate,observer=None,port=0,token=None):self.gate=gate;self.token=token;binds.append((port,token))
        def close(self):pass
    def api(base,path,data=None):
        calls.append((path,data))
        if data is None:
            if path.startswith('state?'):
                pid=path.split('project_id=')[1];return {'project':rooms[pid],'office':{'rooms':{pid:{'floor_id':'floor-4'}}},'runs':[],'tasks':[]}
            return {'projects':[{'id':'old','paused':True}]+list(rooms.values()),'office':{'floors':[]}}
        if path=='project' and data.get('action') in ('pause','resume'):
            rooms[data['id']]['paused_at']='paused' if data['action']=='pause' else None;return {}
        raise AssertionError(('unexpected state-changing request',path,data))
    monkeypatch.setattr(driver,'ROOT',root);monkeypatch.setattr(driver,'request',api);monkeypatch.setattr(driver,'Proxy',FakeProxy)
    monkeypatch.setattr(driver,'load_keys',lambda source:{('air','https://example.invalid/v1'):'upstream-secret'})
    driver.main(['--launch','--resume',str(trial),'--hold-grace','0','--seconds','1'])
    assert binds==[(21000,'token-0'),(21001,'token-1')]
    assert len([1 for path,data in calls if path=='project' and data.get('action')=='resume'])==2
    assert not [1 for path,data in calls if path in ('project-budget','kickoff','office-layout')]
    resumed_start=json.loads(next(trial.glob('resume-*/start.json')).read_text())
    assert resumed_start['limits'] is None
    assert resumed_start['limits_by_room']['room-0']=={'input_tokens':3100000,'output_tokens':125000}
    assert resumed_start['limits_by_room']['room-1']=={'input_tokens':3100001,'output_tokens':125001}
    summary=next(trial.glob('resume-*/summary.json')).read_text()
    assert 'token-0' not in summary and 'upstream-secret' not in summary


def test_state_read_retries_disconnect_but_post_does_not(monkeypatch):
    import http.client
    import io
    import live_visible_delivery as driver
    attempts=[]
    class Response(io.BytesIO):
        def __enter__(self):return self
        def __exit__(self,*args):self.close()
    def flaky(request,timeout):
        attempts.append(request.method)
        if len(attempts)==1:raise http.client.RemoteDisconnected('temporary')
        return Response(b'{"projects":[]}')
    monkeypatch.setattr(driver.urllib.request,'urlopen',flaky);monkeypatch.setattr(driver.time,'sleep',lambda _:None)
    assert driver.request('http://127.0.0.1:1','state')=={'projects':[]} and attempts==['GET','GET']
    attempts.clear()
    with pytest.raises(http.client.RemoteDisconnected):driver.request('http://127.0.0.1:1','project',{'action':'pause'})
    assert attempts==['POST']
