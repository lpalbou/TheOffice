import json
from unittest.mock import patch

import pytest
from theoffice.engine import Office


def test_project_defaults_agent_overrides_and_restart(tmp_path):
    o=Office(tmp_path)
    o.new_project('A')
    a=o.project['id'];seed=o.config.copy()
    o.configure(dict(model='project-a',base_url='http://a.local/v1',reasoning='high',turn_limit=80))
    o.set_agent('Ada',model='ada-a',reasoning='low',turn_limit=12)
    assert o.run_config(o.agents['Linus'])['model']=='project-a'
    assert o.run_config(o.agents['Ada'])['turn_limit']==12
    frozen=o.run_config(o.agents['Linus'])
    o.new_project('B',model_config=dict(model='project-b',base_url='http://b.local/v1',reasoning='medium',turn_limit=30))
    b=o.project['id']
    assert o.run_config(o.agents['Ada'])['model']=='project-b'
    assert o.run_config(o.agents['Ada'])['turn_limit']==30
    assert o.config==seed
    o.open_project(a)
    assert o.public_config()['model']=='project-a'
    assert o.agents['Ada']['model']=='ada-a'
    o.configure(dict(model='a-new'))
    assert frozen['model']=='project-a'
    assert o.run_config(o.agents['Ada'])['model']=='ada-a'
    o.set_agent('Ada',model='',reasoning='',turn_limit=None)
    assert o.run_config(o.agents['Ada'])['model']=='a-new'
    assert o.run_config(o.agents['Ada'])['reasoning']=='high'
    assert o.run_config(o.agents['Ada'])['turn_limit']==80
    reloaded=Office(tmp_path)
    assert reloaded.public_config()['model']=='a-new'
    reloaded.open_project(b)
    assert reloaded.public_config()['model']=='project-b'
    assert reloaded.public_config()['turn_limit']==30
    o.pool.shutdown();reloaded.pool.shutdown()


def test_shared_connections_and_url_bound_credentials(tmp_path):
    o=Office(tmp_path);o.new_project('A');a=o.project['id']
    endpoint=o.save_endpoint(dict(id='provider',name='Provider',base_url='http://provider-a.local/v1',api_key='endpoint-secret-a'))
    o.set_agent('Ada',endpoint_id=endpoint['id'],model='a-special');a_config=o.run_config(o.agents['Ada'])
    o.new_project('B');b=o.project['id']
    assert any(e['id']=='provider' for e in o.public_config()['endpoints'])
    o.set_agent('Ada',endpoint_id='provider',model='b-special')
    assert o.credential(o.run_config(o.agents['Ada']))=='endpoint-secret-a'
    o.save_endpoint(dict(id='provider',name='Provider',base_url='http://provider-b.local/v1'))
    assert o.credential(o.run_config(o.agents['Ada']))==''
    assert o.credential(a_config)=='endpoint-secret-a'
    o.open_project(a);assert o.run_config(o.agents['Ada'])['base_url']=='http://provider-b.local/v1'
    for p in tmp_path.rglob('*.json'):
        if p.name!='.endpoint-keys.json': assert 'endpoint-secret-a' not in p.read_text()
    restarted=Office(tmp_path);assert restarted.credential(restarted.run_config(restarted.agents['Ada']))==''
    assert any(e['id']=='provider' for e in restarted.public_config()['endpoints'])
    o.pool.shutdown();restarted.pool.shutdown()


def test_legacy_project_freezes_installation_defaults_once(tmp_path):
    o=Office(tmp_path);o.new_project('Legacy');pid=o.project['id'];path=o.workspace/'.office.json'
    data=json.loads(path.read_text());data['project'].pop('model_config');data['agents']['Ada'].pop('turn_limit',None);data['agents']['Ada']['model']='pinned-model';path.write_text(json.dumps(data))
    settings=dict(o.config,model='legacy-default');(tmp_path/'.settings.json').write_text(json.dumps(settings))
    restored=Office(tmp_path)
    assert restored.public_config()['model']=='legacy-default'
    assert restored.run_config(restored.agents['Ada'])['model']=='pinned-model'
    assert json.loads(path.read_text())['project']['model_config']['model']=='legacy-default'
    restored.new_project('Other');restored.configure({'model':'other'})
    restored.open_project(pid);assert restored.public_config()['model']=='legacy-default'
    o.pool.shutdown();restored.pool.shutdown()


def test_invalid_new_project_config_does_not_create_workspace(tmp_path):
    o=Office(tmp_path);o.new_project('First');pid=o.project['id']
    with pytest.raises(ValueError):o.new_project('Bad',model_config={'turn_limit':True})
    assert o.project['id']==pid
    assert len(o.projects())==1
    with pytest.raises(ValueError):o.set_agent('Ada',turn_limit=0)
    o.pool.shutdown()


def test_migration_preserves_colliding_endpoint_ids_and_run_snapshots(tmp_path):
    o=Office(tmp_path);o.new_project('A');a=o.project['id'];o.new_project('B');b=o.project['id'];o.pool.shutdown()
    for pid,url,model in [(a,'http://a.local/v1','alpha'),(b,'http://b.local/v1','beta')]:
        path=tmp_path/pid/'.office.json';data=json.loads(path.read_text());data['project']['model_config'].update(base_url=url,model=model,endpoints=[dict(id='same',name='Provider',base_url=url,models=[model])]);data['agents']['Ada']['endpoint_id']='same';data['runs']['old']=dict(id='old',agent='Ada',kind='chat',status='completed',configuration={'base_url':url,'model':model});path.write_text(json.dumps(data))
    migrated=Office(tmp_path);migrated.open_project(a);ea=migrated.agents['Ada']['endpoint_id'];assert migrated.run_config(migrated.agents['Ada'])['base_url']=='http://a.local/v1'
    migrated.open_project(b);eb=migrated.agents['Ada']['endpoint_id'];assert ea!=eb;assert migrated.run_config(migrated.agents['Ada'])['base_url']=='http://b.local/v1';assert migrated.runs['old']['configuration']['model']=='beta'
    migrated.pool.shutdown()


def test_discovery_stale_token_response_cannot_restore_catalog(tmp_path):
    import threading
    from unittest.mock import patch
    o=Office(tmp_path);e=o.save_endpoint({'id':'shared','base_url':'http://example.local/v1','api_key':'old'})
    entered=threading.Event();release=threading.Event();errors=[]
    class Response:
        def __enter__(self): entered.set();release.wait(3);return self
        def __exit__(self,*args): pass
        def read(self): return b'{"data":[{"id":"old-model"}]}'
    def discover():
        try:o.discover_models(e['id'])
        except Exception as exc:errors.append(exc)
    with patch('theoffice.engine.urlopen',return_value=Response()):
        thread=threading.Thread(target=discover);thread.start();assert entered.wait(3)
        o.save_endpoint({'id':'shared','base_url':'http://example.local/v1','api_key':'new'});release.set();thread.join()
    assert errors and not next(x for x in o.public_config()['endpoints'] if x['id']=='shared')['models']
    o.pool.shutdown()


def test_agent_selection_enforces_discovered_capabilities_without_partial_change(tmp_path):
    o=Office(tmp_path);o.new_project('Test')
    e=o.save_endpoint({'id':'provider','base_url':'http://p.local/v1'});entry=next(x for x in o.config['endpoints'] if x['id']==e['id']);entry.update(models=['known'],model_capabilities={'known':{'reasoning_levels':['low']}})
    with pytest.raises(ValueError):o.set_agent('Ada',endpoint_id='provider',model='missing',reasoning='off')
    assert not o.agents['Ada']['endpoint_id']
    with pytest.raises(ValueError):o.set_agent('Ada',endpoint_id='provider',model='known',reasoning='high')
    o.set_agent('Ada',endpoint_id='provider',model='known',reasoning='low')
    entry['models']=[];entry['models'].append('different')
    with pytest.raises(ValueError,match='not available'):o.run_config(o.agents['Ada'])
    o.pool.shutdown()


def test_registry_reasoning_levels_accept_none(tmp_path):
    o=Office(tmp_path);o.new_project('Model')
    eid=o.project['model_config']['endpoint_id'];entry=next(e for e in o.config['endpoints'] if e['id']==eid);entry['models']=['gpt-5.6-luna']
    assert 'none' in o.model_capabilities(entry)['gpt-5.6-luna']['reasoning_levels']
    o.configure({'endpoint_id':eid,'model':'gpt-5.6-luna','reasoning':'none'})
    assert o.run_config()['reasoning']=='none'
    o.pool.shutdown()


def test_state_remains_available_when_project_selection_is_stale(tmp_path):
    o=Office(tmp_path);o.new_project('Stale')
    eid=o.project['model_config']['endpoint_id'];endpoint=next(e for e in o.config['endpoints'] if e['id']==eid)
    endpoint['models']=['different-model']
    with pytest.raises(ValueError,match='not available'):o.run_config()
    assert o.snapshot()['config']['model']==o.project['model_config']['model']
    assert o.snapshot()['config']['endpoints']
    o.pool.shutdown()


def test_a_key_protected_endpoint_is_not_probed_without_its_key(tmp_path):
    # A gateway counts unauthenticated requests as failed logins and blocks the machine after a few,
    # so one 401 marks the endpoint and start-up discovery leaves it alone until a key is entered.
    from urllib.error import HTTPError
    o=Office(tmp_path,llm=object()); e=o.config['endpoints'][0]; calls=[]
    def refused(req,*a,**k):
        calls.append(req.full_url); raise HTTPError(req.full_url,401,'Unauthorized',{},None)
    with patch('theoffice.engine.urlopen',refused):
        with pytest.raises(ValueError,match='requires an API key'): o.discover_models(e['id'])
        assert e.get('auth_required') is True and len(calls)==1
        o.refresh_capacities()
        assert len(calls)==1   # not probed again without a key
        o.endpoint_keys[(e['id'],e['base_url'])]='secret'
        o.refresh_capacities()
        assert len(calls)==2   # probed once a key exists; the 401 is swallowed by the best-effort refresh
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def test_new_rooms_take_the_least_used_theme_and_every_theme_is_accepted(tmp_path):
    # Each new project starts in the theme the fewest existing rooms use, in the themes' order on ties (round-robin
    # while nobody changes a theme), so each office looks different by default.
    from theoffice.engine import ROOM_THEMES
    assert ROOM_THEMES[:3]==('atelier','midnight','daylight') and len(ROOM_THEMES)==6
    o=Office(tmp_path)
    made=[]
    for i in range(7):
        o.new_project(f'Room {i}');made.append(o.project['theme'])
    assert made==['atelier','midnight','daylight','forge','greenhouse','loft','atelier']
    # A room changed to another theme counts under its new theme: two forge rooms now, no atelier left but the first.
    o.configure({'theme':'forge'})
    assert Office(tmp_path).project['theme']=='forge'
    o.new_project('Eighth');assert o.project['theme']=='atelier'
    # Rooms saved before themes existed count as atelier; a fresh office reads the counts from disk.
    legacy=tmp_path/'legacy-room'/'.office.json';legacy.parent.mkdir()
    legacy.write_text(json.dumps({'project':{'id':'legacy-room','title':'Old'},'tasks':[],'dms':[],'events':[],'agents':{},'runs':{}}))
    reopened=Office(tmp_path);reopened.new_project('Ninth')
    assert reopened.project['theme']=='midnight'
    # A closed room has left the office: its theme is free again for the next new room.
    small=Office(tmp_path/'small');small.new_project('A');small.new_project('B');assert small.project['theme']=='midnight'
    small.close_project();small.new_project('C');assert small.project['theme']=='midnight'
    small.new_project('D');assert small.project['theme']=='daylight'
    small.pool.shutdown()
    for theme in ROOM_THEMES:
        reopened.configure({'theme':theme});assert reopened.project['theme']==theme
    with pytest.raises(ValueError):reopened.configure({'theme':'neon'})
    o.pool.shutdown();reopened.pool.shutdown()


def test_public_config_says_which_endpoints_hold_a_key_but_never_the_key(tmp_path):
    o=Office(tmp_path,llm=object())
    a=o.save_endpoint({'name':'A','base_url':'http://a.local/v1','api_key':'secret-a'}); b=o.save_endpoint({'name':'B','base_url':'http://b.local/v1'})
    keys={e['id']:e['has_key'] for e in o.public_config()['endpoints']}
    assert keys[a['id']] is True and keys[b['id']] is False
    assert 'secret-a' not in json.dumps(o.public_config())
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()
