"""Interactive real-PTY fixture. No model calls or live customer projects."""
import json
import os
os.environ['HISTFILE']=os.devnull
import signal
import sys
import tempfile
import threading
from functools import partial
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import OfficeRooms
from theoffice.server import Handler,OfficeHTTPServer,HERE
from test_engine import response
class Model:
    def generate(self,*args,**kw):return response('Ready.')
with tempfile.TemporaryDirectory() as tmp:
    manager=OfficeRooms(tmp,llm=Model())
    manager.create('Terminal studio','Interactive fixture',defer_kickoff=True)
    app=manager.room();pid=app.project['id']
    (app.workspace/'interactive.py').write_text('import os,sys\nprint("TTY:",sys.stdin.isatty(),sys.stdout.isatty(),flush=True)\nprint("\\x1b[32mReady for input\\x1b[0m",flush=True)\nname=input("Name? ")\nprint("HELLO "+name,flush=True)\n')
    (app.workspace/'tui.py').write_text('import os,sys,tty,termios\nold=termios.tcgetattr(0)\ntry:\n tty.setraw(0); print("\\x1b[?1049h\\x1b[2J\\x1b[HFull screen TUI ready",end="",flush=True); key=os.read(0,1)\nfinally:\n termios.tcsetattr(0,termios.TCSANOW,old); print("\\x1b[?1049l",end="",flush=True)\nprint("TUI_EXIT:"+key.decode())\n')
    (app.workspace/'README.md').write_text('# Terminal studio\n\nA working project file.\n')
    (app.workspace/'unsafe.txt').write_text('<script>window.FILE_EXECUTED=true</script>')
    (app.workspace/'index.html').write_text('<button onclick="this.textContent=\'Works\'">Try me</button>')
    web=app.create_task('Evidence board',owner='Ada',deliverable_type='design',state='backlog');web.update(state='done',preview='index.html')
    (app.workspace/'game.html').write_text('<button id="start">Start</button><canvas tabindex="0" width="200" height="80"></canvas><output></output><script>const c=document.querySelector("canvas"),o=document.querySelector("output");start.onclick=()=>c.focus();c.addEventListener("keydown",e=>{o.textContent+=e.key+" "});</script>')
    game=app.create_task('Arcade page',deliverable_type='application',state='backlog');game.update(state='done',preview='game.html')
    pages=dict(
        ticker='<output id="o"></output><div id="t"></div><script>addEventListener("keydown",e=>{o.textContent+=e.key+" "});setInterval(()=>{t.textContent=Date.now()},40)</script>',
        late='<output id="o"></output><script>setTimeout(()=>{const c=document.createElement("canvas");c.tabIndex=0;c.width=200;c.height=80;c.addEventListener("keydown",e=>{o.textContent+=e.key+" "});document.body.append(c)},900)</script>',
        form='<input id="name"><canvas tabindex="0" width="200" height="80"></canvas>',
        reloader='<output id="o"></output><canvas tabindex="0" width="200" height="80"></canvas><script>const c=document.querySelector("canvas");c.addEventListener("keydown",e=>{o.textContent+=e.key+" "});setTimeout(()=>location.reload(),1000)</script>')
    extra={}
    for name,html in pages.items():
        (app.workspace/(name+'.html')).write_text(html)
        t=app.create_task('Page '+name,deliverable_type='application',state='backlog');t.update(state='done',preview=name+'.html');extra[name]=t['id']
    both=app.create_task('Web page with a server',deliverable_type='application',state='backlog');both.update(state='done',preview='index.html',program=dict(command='python3 -m http.server 8000',instructions='Serves the page.'))
    program=app.create_task('Interactive solution',deliverable_type='application',state='backlog');program.update(state='ongoing',program=dict(command='python3 interactive.py',instructions='Enter your name.'))
    # A checkpoint: the build QA last passed, frozen. The working page changes afterwards, as it does while the team goes on.
    app.project['delivery_plan']=dict(objective='A page',acceptance_criteria=['It answers a click'],next_milestone='First page',integration_task_id=both['id'],revision=1,decisions=[])
    both['review']=dict(status='complete',verdict='pass',coverage_gaps=['Sound was not heard in this review.'])
    checkpoint=app.freeze_checkpoint(both,dict(id='qa-run',kind='review',created='2026-01-01T00:00:00+00:00',source_files={}))
    (app.workspace/'index.html').write_text('<button onclick="this.textContent=\'Works\'">Try me</button><p id="later">edited after the checkpoint</p>')
    app._save()
    manager.create('Second studio','Separate project',defer_kickoff=True);other=manager.room().project['id'];manager.select(pid)
    fixture=type('TerminalFixture',(Handler,),dict(manager=manager,office=app))
    server=OfficeHTTPServer(('127.0.0.1',0),partial(fixture,directory=str(HERE)))
    manager.base.preview_sites.office_origins[:]=[f'http://127.0.0.1:{server.server_port}']
    def stop(*args):manager.base.terminals.shutdown();raise SystemExit(0)
    signal.signal(signal.SIGTERM,stop)
    print(json.dumps(dict(port=server.server_port,project=pid,other=other,program=program['id'],web=web['id'],both=both['id'],game=game['id'],checkpoint=checkpoint['id'],**extra)),flush=True)
    try:server.serve_forever()
    finally:manager.base.terminals.shutdown();server.server_close()
