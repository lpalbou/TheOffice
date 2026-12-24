"""Task/final acceptance and noisy-artifact fixture. Never contacts a model."""
import json
import sys
import tempfile
import threading
from functools import partial
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.server import Handler,OfficeHTTPServer,HERE
with tempfile.TemporaryDirectory() as tmp:
    o=Office(tmp,llm=object());o.new_project('Delivery scopes')
    (o.workspace/'index.html').write_text('<button onclick="this.textContent=\'Works\'">Try me</button>')
    final='--final' in sys.argv
    t=o.create_task('The runnable application',created_by='Theo',delivery_scope='final' if final else 'task',acceptance_criteria=['The main user workflow works.'])
    t.update(state='review',preview='index.html',review=dict(status='complete',verdict='pass',source_files=o.source_manifest()))
    doc=o.create_task('Design proposal',owner='Ada',deliverable_type='design');doc.update(state='done',preview='index.html',accepted_by='team')
    probe=o.create_task('Extract API source evidence',audience='internal');probe.update(state='done',program=dict(command='python3 -m unittest discover -s tests -v'),accepted_by='team')
    if '--no-solution' in sys.argv:t['program']=dict(command='python3 -m unittest discover -s tests -p test_ui.py');t['preview']=''
    if not final:o.create_task('The real TUI is still missing',audience='internal')
    o.update_delivery_plan('Theo','Deliver a functioning application', ['The main user workflow works.'],
                           'Verify the integrated application',integration_task_id=t['id'])
    t['progress']=dict(summary='Application published',next_step='Independent product verification',blocker='')
    if '--recovery' in sys.argv:
        t.update(preview='',program={'command':'python3 cli.py'},review={'status':'blocked'},team_hold='Environment repair exhausted',verification_recovery={'status':'exhausted','attempts':3,'epoch':0},dependencies=[doc['id']])
        child=o.create_task('Connect terminal to runtime',owner='Linus',state='todo',dependencies=[t['id']],audience='internal')
    o._save()
    h=type('ScopeHandler',(Handler,),dict(office=o,manager=None));server=OfficeHTTPServer(('127.0.0.1',0),partial(h,directory=str(HERE)))
    o.preview_sites.office_origins[:]=[f'http://127.0.0.1:{server.server_port}']
    print(json.dumps(dict(port=server.server_port,task=t['id'],probe=probe['id'])),flush=True)
    try:server.serve_forever()
    finally:o.terminals.shutdown();o.preview_sites.shutdown();server.server_close()
