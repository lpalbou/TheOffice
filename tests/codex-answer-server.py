"""Temporary instance of the real customer-answer handler. No live rooms, model or scheduler."""
from functools import partial
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import DELIVERY_CHOICES, Office, now
from theoffice.server import Handler, HERE, OfficeHTTPServer

with tempfile.TemporaryDirectory() as tmp:
    office=Office(tmp,llm=object())
    office.new_project("Decision test",brief="Review a saved draft offline.")
    office.project["initialization"]=dict(started="t",gate_opened="t",signoff=dict(status="done"))
    office.project["customer_questions"]=[]
    for i in range(4):
        t=office.create_task("Check draft "+str(i+1),owner="Linus",state="todo",acceptance_criteria=["Draft opens"])
        office.project["customer_questions"].append(dict(id="decision-"+str(i),question=f"How should we handle draft {i+1}?",
            task_id=t["id"],task_version=t["version"],choices=list(DELIVERY_CHOICES),office=True,created=now()))
    office.project["customer_questions"].append(dict(id="color",question="Pick a colour.",choices=["Green","Amber"],created=now()))
    office._start=lambda *args,**kw:dict(id="intercepted",kind="chat",status="completed")
    Handler.office=office
    httpd=OfficeHTTPServer(("127.0.0.1",0),partial(Handler,directory=str(HERE)))
    office.preview_sites.office_origins[:]=[f"http://127.0.0.1:{httpd.server_port}"]
    print(httpd.server_port,flush=True)
    try:httpd.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        httpd.server_close()
        office.pool.shutdown(wait=True)
        office.preview_sites.shutdown()
