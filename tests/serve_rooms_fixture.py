"""Temporary concurrent-room browser fixture with no external provider."""
import sys, tempfile, threading, time
from pathlib import Path
from functools import partial
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.server import Handler, HERE, OfficeHTTPServer
from theoffice.engine import OfficeRooms

class DelayedModel:
    def generate(self,*args,**kwargs):
        time.sleep(20)
        return SimpleNamespace(content='Completed this room’s isolated request.',tool_calls=[],finish_reason='stop',metadata={})

with tempfile.TemporaryDirectory() as tmp:
    app=OfficeRooms(tmp,llm=DelayedModel())
    for title in ('Amber Studio','Cobalt Studio'):
        app.create(title,'Independent work',defer_kickoff=True)
        app.room().start_chat('Theo','Work independently in '+title)
    Handler.manager=app
    server=OfficeHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(HERE)))
    app.base.preview_sites.office_origins[:]=[f'http://127.0.0.1:{server.server_port}']
    stop=threading.Event()
    def tick():
        while not stop.wait(.05):app.tick(.05)
    threading.Thread(target=tick,daemon=True).start()
    print(server.server_port,flush=True)
    try:server.serve_forever()
    finally:stop.set();server.server_close();app.shutdown()
