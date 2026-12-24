"""No-network tests for campaign manifest, room selection and accounting."""
import importlib.util
import json
from pathlib import Path
import pytest
from theoffice.inference_spend import ProjectTokenBudget

spec=importlib.util.spec_from_file_location('campaign_driver',Path(__file__).resolve().parents[1]/'scripts/collaboration_campaign.py')
driver=importlib.util.module_from_spec(spec);spec.loader.exec_module(driver)


def manifest():
    return {'campaign_id':'campaign','replicate_id':'r1','brief':'Build a complete usable application.',
            'arms':[{'id':'a','floor_name':'EXP A Builder','branch':'experiment/a','commit':'2346098','plan':'One builder', 'personality_supplements':{'Theo':'Keep tasks scoped.'},'disabled_tools':{'Theo':['consult_specialist'],'Linus':['consult_specialist']}},
                    {'id':'b','floor_name':'EXP B Team','branch':'experiment/b','commit':'2346098','plan':'Parallel team'}]}


def test_manifest_validation_and_selection(tmp_path):
    path=tmp_path/'m.json';path.write_text(json.dumps(manifest()));data,sha=driver.load_manifest(path)
    assert len(sha)==64 and [a['id'] for a in driver.select_arms(data,['b'])]==['b']
    for selection in ([],['missing'],['a','a']):
        with pytest.raises(ValueError):driver.select_arms(data,selection)
    invalid=manifest();invalid['arms'][1]['floor_name']='EXP A Builder';path.write_text(json.dumps(invalid))
    with pytest.raises(ValueError,match='floor'):driver.load_manifest(path)


def test_attestation_records_no_request_or_response_contents(tmp_path):
    observer=driver.Attestations(tmp_path/'observations.json')
    request={'messages':[{'role':'user','content':'Reply with the uppercase name of the planet humans live on.'}],'secret':'never-save'}
    response=json.dumps({'choices':[{'message':{'content':'EARTH never-save'}}]}).encode()
    observer(request,response,False)
    saved=json.loads((tmp_path/'observations.json').read_text())
    assert saved['observations'][0]['request_prompt_matches'] and saved['observations'][0]['response_contains_expected']
    assert 'never-save' not in json.dumps(saved) and request['messages'][0]['content'] not in json.dumps(saved)
    assert (tmp_path/'observations.json').stat().st_mode & 0o777 == 0o600


def test_create_selected_rooms_then_resume_only_selected(tmp_path,monkeypatch):
    root=tmp_path/'office';root.mkdir();projects=root/'projects';projects.mkdir();results=root/'test-results';results.mkdir()
    (projects/'.settings.json').write_text(json.dumps({'endpoints':[{'id':'air','name':'AIRelays','base_url':'https://example.invalid/v1','models':['gpt-6-luna']}]}))
    refs={}
    for name in ('abstractcore-readme.md','abstracttui-readme.md'):
        file=tmp_path/name;file.write_text(name);refs[name]=file
    mf=tmp_path/'manifest.json';mf.write_text(json.dumps(manifest()));campaign=results/'campaign'
    rooms={};floors=[];calls=[];ports=[]
    class FakeProxy:
        counter=21000
        def __init__(self,base,credential,gate,observer=None,port=0,token=None,failure_observer=None):
            self.gate=gate;self.token=token or 'temporary-secret';self.port=port or FakeProxy.counter;FakeProxy.counter+=1
            self.url=f'http://127.0.0.1:{self.port}/v1';ports.append(self.port)
        def close(self):pass
    def api(base,path,data=None):
        calls.append((path,data))
        if data is None:
            if path.startswith('state?'):
                pid=urllib.parse.parse_qs(urllib.parse.urlparse(path).query)['project_id'][0];r=rooms[pid]
                return {'project':r,'agents':[{'name':n,'personality':'default','tools':r['tools'][n]} for n in driver.ROLES],
                        'runs':[],'tasks':[],'office':{'rooms':{pid:{'floor_id':r['floor_id']}}}}
            return {'projects':[{'id':'unrelated','paused':False}]+list(rooms.values()),'office':{'floors':list(floors)}}
        if path=='office-layout' and data['action']=='add-floor':
            floors.append({'id':'floor-'+str(len(floors))});return {'floors':list(floors)}
        if path=='office-layout':return {'floors':list(floors)}
        if path=='project' and 'title' in data:
            pid='new-'+str(len(rooms));workspace=projects/pid;workspace.mkdir()
            rooms[pid]={'id':pid,'folder':str(workspace),'floor_id':data['floor_id'],'paused_at':None,'model_config':data['model_config'],'spending_budget':{'limits':None},'tools':{n:['consult_specialist','read_file'] for n in driver.ROLES}}
            return rooms[pid]
        if path=='project-budget':
            r=rooms[data['project_id']];r['spending_budget']={'limits':{'input_tokens':data['input_tokens'],'output_tokens':data['output_tokens']},'hold_reason':None}
            ProjectTokenBudget.for_project(r['folder']).set_limit(input_tokens=data['input_tokens'],output_tokens=data['output_tokens']);return {}
        if path=='agent':
            if 'tools' in data:rooms[data['project_id']]['tools'][data['agent']]=data['tools']
            return {}
        if path=='kickoff':return {}
        if path=='project' and data.get('action') in ('pause','resume'):
            rooms[data['id']]['paused_at']='paused' if data['action']=='pause' else None;return {}
        raise AssertionError((path,data))
    import urllib.parse
    monkeypatch.setattr(driver,'ROOT',root);monkeypatch.setattr(driver,'REF_NAMES',refs);monkeypatch.setattr(driver,'request',api)
    monkeypatch.setattr(driver,'room_state',lambda base,pid:api(base,'state?project_id='+pid))
    monkeypatch.setattr(driver,'Proxy',FakeProxy);monkeypatch.setattr(driver,'load_keys',lambda source:{('air','https://example.invalid/v1'):'real-secret'})
    monkeypatch.setattr(driver,'runtime_identity',lambda:{'server_execution_identity':'unverified'})
    clock=[0.0]
    def now():clock[0]+=.6;return clock[0]
    monkeypatch.setattr(driver.time,'monotonic',now);monkeypatch.setattr(driver.time,'sleep',lambda _:None)
    driver.main(['create','--launch','--manifest',str(mf),'--campaign',str(campaign),'--arms','a','--seconds','1'])
    record=json.loads((campaign/'campaign.json').read_text());assert set(record['rooms'])=={'a'}
    first_start=json.loads(next(campaign.glob('phases/*/start.json')).read_text())
    assert 'consult_specialist' not in first_start['tools_actual']['new-0']['Theo']
    assert 'consult_specialist' not in first_start['tools_actual']['new-0']['Linus']
    assert 'read_file' in first_start['tools_actual']['new-0']['Linus']
    original=rooms['new-0'].copy();calls.clear()
    driver.main(['create','--launch','--manifest',str(mf),'--campaign',str(campaign),'--arms','b','--seconds','1'])
    assert rooms['new-0']==original
    assert not [x for path,x in calls if x and x.get('project_id')=='new-0']
    assert set(json.loads((campaign/'campaign.json').read_text())['rooms'])=={'a','b'}
    calls.clear();driver.main(['resume','--launch','--campaign',str(campaign),'--arms','a','--seconds','1'])
    assert ports[-1]==ports[0]
    mutations=[data for path,data in calls if data and path=='project']
    assert mutations and all(x.get('id')=='new-0' for x in mutations)
    calls.clear();driver.main(['verify','--launch','--campaign',str(campaign),'--arms','a','--seconds','1'])
    assert rooms['new-0']['paused_at']
    assert not [data for path,data in calls if path=='kickoff' or (data and data.get('action')=='resume')]
    assert all(data.get('id')=='new-0' for path,data in calls if data and path=='project')
    for receipt in campaign.glob('phases/*/*.json'):
        assert 'real-secret' not in receipt.read_text() and 'temporary-secret' not in receipt.read_text()


def test_observe_is_read_only_and_requires_explicit_arm(tmp_path, monkeypatch, capsys):
    root=tmp_path/'office';root.mkdir();campaign=root/'test-results'/'campaign';campaign.mkdir(parents=True)
    (campaign/'campaign.json').write_text(json.dumps({'manifest':manifest(),'manifest_sha256':'x','rooms':{'a':{'project_id':'room-a'},'b':{'project_id':'room-b'}}}))
    reads=[]
    def read(base,pid):
        reads.append(pid)
        return {'project':{'id':pid,'paused_at':'paused','spending_budget':{'limits':{'input_tokens':3,'output_tokens':4}}},'runs':[],'tasks':[]}
    monkeypatch.setattr(driver,'ROOT',root);monkeypatch.setattr(driver,'room_state',read)
    monkeypatch.setattr(driver,'request',lambda *args,**kwargs: (_ for _ in ()).throw(AssertionError('observe may not mutate')))
    driver.main(['observe','--campaign',str(campaign),'--arms','b'])
    assert reads==['room-b'] and json.loads(capsys.readouterr().out)['b']['budget']['limits']['input_tokens']==3


def test_runtime_budget_accounting_does_not_double_count_cached_usage(tmp_path):
    gate=driver.ApplicationGate(tmp_path);gate.budget.set_limit(input_tokens=300000,output_tokens=10000)
    gate.begin();gate.finish({'prompt_tokens':101,'completion_tokens':8,'prompt_tokens_details':{'cached_tokens':70}})
    snap=gate.budget.snapshot()
    assert snap['charged']=={'input_tokens':101,'output_tokens':8}
    assert snap['cached_input_tokens']==70 and snap['outstanding_calls']==0


def test_failed_setup_pauses_created_room_and_emits_partial_receipt(tmp_path,monkeypatch):
    root=tmp_path/'office';root.mkdir();projects=root/'projects';projects.mkdir();results=root/'test-results';results.mkdir()
    (projects/'.settings.json').write_text(json.dumps({'endpoints':[{'id':'air','name':'AIRelays','base_url':'https://example.invalid/v1','models':['gpt-6-luna']}]}))
    refs={}
    for name in ('abstractcore-readme.md','abstracttui-readme.md'):
        file=tmp_path/name;file.write_text(name);refs[name]=file
    mf=tmp_path/'manifest.json';mf.write_text(json.dumps(manifest()));campaign=results/'campaign'
    floors=[];rooms={};mutations=[]
    def state(base,pid):return {'project':rooms[pid],'runs':[],'tasks':[],'agents':[]}
    def api(base,path,data=None):
        if data is None:return {'projects':list(rooms.values()),'office':{'floors':list(floors)}}
        mutations.append((path,data))
        if path=='office-layout' and data['action']=='add-floor':floors.append({'id':'floor-1'});return {'floors':floors}
        if path=='office-layout':return {'floors':floors}
        if path=='project' and 'title' in data:
            workspace=projects/'new-0';workspace.mkdir();rooms['new-0']={'id':'new-0','folder':str(workspace),'paused_at':None};return rooms['new-0']
        if path=='project-budget':raise RuntimeError('simulated setup failure')
        if path=='project' and data.get('action')=='pause':rooms[data['id']]['paused_at']='paused';return {}
        raise AssertionError((path,data))
    monkeypatch.setattr(driver,'ROOT',root);monkeypatch.setattr(driver,'REF_NAMES',refs);monkeypatch.setattr(driver,'request',api)
    monkeypatch.setattr(driver,'room_state',state);monkeypatch.setattr(driver,'load_keys',lambda _: {('air','https://example.invalid/v1'):'secret'})
    with pytest.raises(RuntimeError,match='simulated setup failure'):
        driver.main(['create','--launch','--manifest',str(mf),'--campaign',str(campaign),'--arms','a','--seconds','1'])
    summary=json.loads(next(campaign.glob('phases/*/summary.json')).read_text())
    assert rooms['new-0']['paused_at']=='paused' and summary['partial']
    assert summary['rooms'][0]['partial'] and summary['rooms'][0]['proxy_inflight'] is None


def test_failure_attestation_omits_unapproved_fields(tmp_path):
    observer=driver.Attestations(tmp_path/'observations.json')
    observer.failure({'event':'proxy_failure','stage':'upstream_open','error_type':'HTTPError','streamed':True,
                      'upstream_http_status':429,'response_bytes_received':0,'private':'do-not-save'})
    text=(tmp_path/'observations.json').read_text();item=json.loads(text)['observations'][0]
    assert item['stage']=='upstream_open' and item['upstream_http_status']==429
    assert item['request_prompt_matches'] is False and 'do-not-save' not in text
