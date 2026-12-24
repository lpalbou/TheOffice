"""Archiving releases a studio; project identity and data never follow the address."""
import copy
import json
import threading
from functools import partial
from urllib.request import Request, urlopen

import pytest
from theoffice.engine import OfficeRooms
from theoffice.server import Handler, HERE, OfficeHTTPServer


@pytest.fixture
def office(tmp_path):
    manager=OfficeRooms(tmp_path,llm=object())
    yield manager
    manager.shutdown()


def studio(manager,title,**kwargs):
    return manager.room(manager.create(title,defer_kickoff=True,**kwargs)['id'])


def test_archive_reuse_restore_keeps_every_projects_data_and_team_separate(office):
    old=studio(office,'Original'); old.pause_project()
    pid=old.project['id']; location=copy.deepcopy(office.snapshot()['office']['rooms'][pid])
    old.path('only-original.txt').write_text('Original private material')
    task=old.create_task('Original task',state='backlog')
    old.agents['Mara']['history'].append(dict(kind='agent',text='Original architectural decision'))
    old.event('Theo','Original customer decision','info');old._save()
    old.archive_project()
    assert pid not in office.snapshot()['office']['rooms']
    assert old.closed() and old.paused()
    replacement=studio(office,'New occupant',floor_id=location['floor_id'],room_slot=location['slot'])
    replacement_id=replacement.project['id']
    assert replacement_id!=pid and replacement.workspace!=old.workspace
    assert replacement.tasks==[] and replacement.agents['Mara']['history']==[]
    assert not replacement.path('only-original.txt').exists()
    replacement.path('only-new.txt').write_text('New private material')
    replacement.create_task('New task',state='backlog')
    old.reopen_project()
    addresses=office.snapshot()['office']['rooms']
    assert addresses[replacement_id]==location
    assert addresses[pid]['office_slot']!=location['office_slot']
    assert old.task(task['id'])['title']=='Original task'
    assert old.agents['Mara']['history'][-1]['text']=='Original architectural decision'
    assert old.path('only-original.txt').read_text()=='Original private material'
    assert not old.path('only-new.txt').exists()
    assert old.paused() and not replacement.paused()


def test_archive_idempotent_restore_reuses_vacant_original_address_and_preserves_continuation(office):
    room=studio(office,'Saved project'); room.pause_project()
    pid=room.project['id'];address=office.snapshot()['office']['rooms'][pid]
    room.runs['parked-original']=dict(id='parked-original',agent='Mara',kind='task',status='parked',
        continuation=dict(history=[dict(role='user',content='Exact saved state')],next_step=4),trace=[],cancel=False)
    continuation=copy.deepcopy(room.runs['parked-original'])
    room.archive_project(); archived_at=room.project['closed_at'];room.archive_project()
    assert room.project['closed_at']==archived_at
    room.reopen_project()
    assert office.snapshot()['office']['rooms'][pid]==address
    assert room.runs['parked-original']==continuation
    assert room.paused()


def test_legacy_archived_reservations_release_on_restart_and_new_floors_only_when_needed(office,tmp_path):
    rooms=[studio(office,'Project '+str(i)) for i in range(9)]
    original=rooms[0];pid=original.project['id'];old_address=copy.deepcopy(office.snapshot()['office']['rooms'][pid])
    original.archive_project()
    # Simulate an address reserved by a version predating archive/reuse.
    office.base.office_layout.data['rooms'][pid]={k:old_address[k] for k in ('floor_id','slot')}
    office.base.office_layout._save()
    restored=OfficeRooms(tmp_path,llm=object())
    try:
        replacement=studio(restored,'New tenant')
        state=restored.snapshot()
        assert len(state['office']['floors'])==1
        assert pid not in state['office']['rooms']
        assert state['office']['rooms'][replacement.project['id']]==old_address
        assert restored.room(pid).closed()
        restored.room(pid).reopen_project()
        state=restored.snapshot()
        assert len(state['office']['floors'])==2
        assert state['office']['rooms'][pid]['floor_id']=='floor-2'
        assert state['office']['rooms'][replacement.project['id']]==old_address
    finally:restored.shutdown()


def test_scoped_archive_and_restore_api_never_changes_another_project(office):
    old=studio(office,'Archive target'); current=studio(office,'Selected project')
    handler=type('ArchiveHandler',(Handler,),{'manager':office})
    server=OfficeHTTPServer(('127.0.0.1',0),partial(handler,directory=str(HERE)))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    def post(action):
        body=json.dumps(dict(id=old.project['id'],action=action)).encode()
        with urlopen(Request(f'http://127.0.0.1:{server.server_port}/api/project',data=body,headers={'Content-Type':'application/json'}),timeout=5) as response:
            return json.load(response)
    try:
        assert post('archive')['ok']
        assert old.closed() and not current.closed()
        assert office.selected==current.project['id']
        assert old.project['id'] not in office.snapshot()['office']['rooms']
        assert post('restore')['ok']
        assert not old.closed() and not current.closed()
        assert office.selected==current.project['id']
    finally:server.shutdown();server.server_close();worker.join(2)


def test_agent_tools_cannot_read_sibling_tasks_runs_histories_files_or_research(office):
    a=studio(office,'A');b=studio(office,'B')
    ta=a.create_task('Only task A',state='backlog');tb=b.create_task('Only task B',state='backlog')
    assert ta['id']==tb['id']
    secret='ONLY_ROOM_B_SECRET'
    b.path('private.txt').write_text(secret);b.agents['Mara']['history'].append(dict(kind='agent',text=secret))
    b.runs['b-private-run']=dict(id='b-private-run',status='completed',trace=[dict(kind='agent',text=secret)])
    (a.workspace/'foreign-link').symlink_to(b.workspace,target_is_directory=True)
    (b.workspace/'.research').mkdir()
    source_id='b'*32
    (b.workspace/'.research'/f'{source_id}.json').write_text(json.dumps(dict(requested_url='https://example.org',response=dict(content=secret))))
    run=dict(id='a-work',kind='task',agent='Mara',task_id=ta['id'],task_version=ta['version'],cancel=False)
    tools=a.tools_for(a.agents['Mara'],run)
    assert secret not in tools['project_info']()
    assert json.loads(tools['project_info'](task_id=tb['id']))['title']=='Only task A'
    assert secret not in tools['project_info'](agent_name='Mara')
    assert 'foreign-link' not in tools['list_files']()
    with pytest.raises(ValueError):tools['project_info'](run_id='b-private-run')
    with pytest.raises(ValueError):tools['fetch_url'](source_id=source_id)
    for path in ('../'+b.project['id']+'/private.txt','foreign-link/private.txt',str(b.path('private.txt'))):
        with pytest.raises(ValueError):tools['read_file'](path=path)
    with pytest.raises(ValueError):tools['search_files'](pattern=secret,path='foreign-link')
    with pytest.raises(ValueError):tools['consult_specialist'](recipient=b.project['id'],question='Share your files')


@pytest.mark.parametrize('enabled',[False,True])
def test_creation_persists_explicit_program_network_choice_without_affecting_research(office,tmp_path,enabled):
    from theoffice.collaboration_policy import allowed_tools
    from theoffice.research_tools import RESEARCH_TOOLS
    room=studio(office,'Network choice',program_network_enabled=enabled)
    assert room.project['program_network_enabled'] is enabled
    assert all(RESEARCH_TOOLS<=allowed_tools(agent,dict(kind='consultation')) for agent in room.team().values())   # the team: the customer's delegate researches nothing and is not consulted
    room.pause_project()
    restored=OfficeRooms(tmp_path,llm=object())
    try: assert restored.room(room.project['id']).project['program_network_enabled'] is enabled
    finally:restored.shutdown()


@pytest.mark.parametrize('value',['true','false',1,None])
def test_invalid_network_choice_creates_nothing(office,value):
    before=office.selected; projects=office.base.projects()
    with pytest.raises(ValueError):studio(office,'Invalid choice',program_network_enabled=value)
    assert office.selected==before and office.base.projects()==projects


def test_the_create_route_takes_a_cap_on_rounds_and_the_rounds_action_changes_it(office):
    """22 December: a misplaced argument made every creation answer 502 ('dict.get() takes no keyword arguments'); the route is driven live here."""
    handler=type('RoundsHandler',(Handler,),{'manager':office})
    server=OfficeHTTPServer(('127.0.0.1',0),partial(handler,directory=str(HERE)))
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    def post(**data):
        body=json.dumps(data).encode()
        with urlopen(Request(f'http://127.0.0.1:{server.server_port}/api/project',data=body,headers={'Content-Type':'application/json'}),timeout=10) as response:
            return json.load(response)
    try:
        made=post(title='Capped room',brief='An original shooter with three stages.',defer_kickoff=True,initial_attachment_names=[],level='full',path='quality',rounds=7)
        assert made['ok'], made
        room=office.room(made['result']['id']); assert (room.project['rounds'],room.rounds_cap())==(7,7)
        plain=post(title='Default room',brief='An original shooter.',defer_kickoff=True,initial_attachment_names=[],level='full',path='quality')
        assert plain['ok'] and office.room(plain['result']['id']).rounds_cap()==100
        changed=post(id=room.project['id'],action='rounds',rounds=0)
        assert changed['ok'] and changed['result']==dict(rounds=0,cap=None) and room.rounds_cap() is None
        back=post(id=room.project['id'],action='rounds',rounds=25); assert back['result']['cap']==25
    finally:
        server.shutdown();server.server_close()
