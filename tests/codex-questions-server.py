"""Two concurrent advisory questions in a disposable real Office. No model or live room."""
from functools import partial
from pathlib import Path
import tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office,now
from theoffice.server import Handler,HERE,OfficeHTTPServer
with tempfile.TemporaryDirectory() as d:
    o=Office(d,llm=object())
    o.new_project('Lunar Rivals',brief='Run a fictional Moon mission.')
    o.project['initialization']=dict(started='t',gate_opened='t',signoff=dict(status='done'))
    o.project['intent']=dict(revision=1,words=[dict(quote=o.project['brief'])],first_minutes='Start a mission.',conditions=[],answers=[],verdicts=[])
    o.project['customer_questions']=[dict(id=key,question=question,choices=[],created=now(),delegate=True,advisory=True)
        for key,question in [('art','Do you have reference images for the visual direction?'),('game','How often should the rival win on normal difficulty?')]]
    o._start=lambda *a,**kw:dict(id='intercepted',kind='chat',status='completed')
    Handler.office=o
    server=OfficeHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(HERE)))
    o.preview_sites.office_origins[:]=['http://127.0.0.1:'+str(server.server_port)]
    print(server.server_port,flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.server_close()
        o.pool.shutdown(wait=True)
        o.preview_sites.shutdown()
