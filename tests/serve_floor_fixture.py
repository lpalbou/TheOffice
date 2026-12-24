"""A complete floor and a second floor, with paused, lit and unavailable-inferencer rooms."""
import sys,tempfile,threading
from pathlib import Path
from functools import partial
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import OfficeRooms
from theoffice.server import Handler,HERE,OfficeHTTPServer
with tempfile.TemporaryDirectory() as tmp:
    class Model:
        def generate(self,*args,**kwargs):return SimpleNamespace(content='The project brief is recorded.',tool_calls=[],finish_reason='stop',metadata={})
    manager=OfficeRooms(tmp,llm=Model())
    manager.base.config['endpoints'][0]['models']=[manager.base.config['model']]
    for i in range(11):
        p=manager.create('Project '+str(i),defer_kickoff=True)
        room=manager.room(p['id'])
        room.create_task('Delivered work',owner='Linus',state='backlog')['state']='done'
        room.create_task('Open work',owner='Mara',state='backlog')
        if i in (1,3,5):room.pause_project()
    # A single unreachable inferencer, without probing any real machine.
    room=manager.room(next(pid for pid,r in manager.rooms.items() if r.project['title']=='Project 2'))
    endpoint=room.save_endpoint(dict(name='Offline fixture',base_url='http://127.0.0.1:9/v1'))
    room.configure(dict(endpoint_id=endpoint['id']))
    manager.base.power.probe_fn=lambda url,headers:False
    manager.base.power.report_failure(endpoint['base_url'],'Offline fixture',ConnectionRefusedError('Connection refused'))
    manager.select(next(pid for pid,r in manager.rooms.items() if r.project['title']=='Project 0'))
    Handler.manager=manager
    server=OfficeHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(HERE)))
    print(server.server_port,flush=True)
    try:server.serve_forever()
    finally:server.server_close();manager.shutdown()
