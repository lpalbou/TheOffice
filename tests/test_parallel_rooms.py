import json, threading, urllib.request, urllib.error
from functools import partial
from types import SimpleNamespace
from theoffice.engine import OfficeRooms
from theoffice.server import Handler, OfficeHTTPServer, HERE

class Model:
    def __init__(self): self.entered=threading.Event();self.release=threading.Event()
    def generate(self,*args,**kwargs):
        self.entered.set();self.release.wait(4)
        return SimpleNamespace(content='Finished',tool_calls=[],finish_reason='stop',metadata={})

def test_scoped_requests_keep_running_room_and_selected_view(tmp_path):
    model=Model();manager=OfficeRooms(tmp_path,llm=model)
    first=manager.create('First','one')['id'];a=manager.room(first);rid=a.start_chat('Theo','Continue first')
    assert model.entered.wait(2)
    second=manager.create('Second','two')['id'];b=manager.room(second)
    assert a.agents['Theo']['busy'] and manager.selected==second
    Handler.manager=manager;server=OfficeHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(HERE)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
    def post(route,payload):
        req=urllib.request.Request(base+route,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        return json.load(urllib.request.urlopen(req))['result']
    try:
        post('/api/task',{'project_id':first,'title':'First room task','state':'backlog'})
        assert manager.selected==second and len(a.tasks)==1 and not b.tasks
        state=json.load(urllib.request.urlopen(base+'/api/state'))
        assert state['project']['id']==second and {x['id'] for x in state['room_scenes']}=={first,second}
        assert next(x for x in state['room_scenes'] if x['id']==first)['agents'][0]['busy']
        post('/api/project',{'id':first});assert manager.selected==first and a.runs[rid]['status'] in ('running','queued')
        with urllib.request.urlopen(base+f'/api/state?project_id={second}') as response: assert json.load(response)['project']['id']==second
        assert manager.selected==first
        try:post('/api/task',{'project_id':'unknown','title':'wrong'})
        except urllib.error.HTTPError:pass
        else:raise AssertionError('Unknown room accepted')
    finally:
        model.release.set();manager.base.pool.shutdown(wait=True);server.shutdown();server.server_close();thread.join();Handler.manager=None
