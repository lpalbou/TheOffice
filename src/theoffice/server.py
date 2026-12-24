"""Local office UI/API; previews run on separate per-site origins (preview.py)."""
import re
import io
import gzip
import hashlib
import signal
import time
import zipfile
import subprocess
import sys
import argparse
import json
import os
import threading
from functools import partial
from contextlib import nullcontext
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs
from theoffice.ui_assets import render_index

HERE=Path(__file__).resolve().parent
os.environ.setdefault('ABSTRACTCORE_CONFIG_DIR',str(Path.cwd()/'.abstractcore-config'))
from theoffice.engine import OfficeRooms, customer_delivery
import theoffice.quality_path as quality_path
from theoffice.task_experiments import query_experiments
from theoffice.collaboration_policy import DRAIN_SECONDS
import http.client

# Cookies are scoped to the host, not the port: a preview on 127.0.0.1:<any> can fill the
# jar the office shares (browsers keep up to ~180 cookies x 4 KB per host). The office
# ignores cookies, but the stdlib parser rejects any header line over 64 KB with 431,
# which would lock the human out of the office. Accept the browser's full jar instead.
http.client._MAXLINE = max(http.client._MAXLINE, 1 << 20)

UNLOCKED_GETS=('/api/files','/api/state','/api/run','/api/history','/api/events','/api/terminal-session','/api/terminal-output')

class OfficeHTTPServer(ThreadingHTTPServer):
    # Module imports, polling and previews can arrive in the same browser burst.
    request_queue_size=128

class Handler(SimpleHTTPRequestHandler):
    office=None
    manager=None
    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            # A browser cancelled a fetch or navigated away while a response was sent.
            self.close_connection=True

    def _send(self,code,obj):
        body=json.dumps(obj).encode()
        self.send_response(code); self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def _accepts_gzip(self):
        for part in (self.headers.get('Accept-Encoding') or '').split(','):
            name,_,params=part.strip().partition(';')
            if name.strip().lower() in ('gzip','*'): return params.replace(' ','').lower() not in ('q=0','q=0.0','q=0.00','q=0.000')
        return False

    def _send_state(self,read,etag=False):
        """The polled state and its on-demand pages (0350). `read()` builds the records while the office lock is held and
        they are serialized under it too: the records are shallow copies of live ones (light_state.py), so nothing may
        change while they are written. The body is gzipped when the client accepts it; with `etag`, the response
        carries the body's sha1 and a client that already has it (If-None-Match) gets 304 with no body."""
        if etag:
            with self.office.lock: body=json.dumps(read()).encode()
        else:
            try:
                with self.office.lock: body=json.dumps(read()).encode()
            except KeyError as exc: return self._send(404,{'error':exc.args[0] if exc.args else 'Not found'})
            except (TypeError,ValueError) as exc: return self._send(400,{'error':str(exc)})
        tag='"'+hashlib.sha1(body).hexdigest()+'"' if etag else None
        # A reverse proxy that compresses may weaken the tag (W/"…"); the body is the same.
        if tag and tag in [t.strip().removeprefix('W/') for t in (self.headers.get('If-None-Match') or '').split(',')]:
            self.send_response(304); self.send_header('ETag',tag); self.send_header('Cache-Control','no-store'); self.end_headers(); return
        packed=self._accepts_gzip() and len(body)>1024
        if packed: body=gzip.compress(body,compresslevel=1)   # level 1: a third of the size in a few ms; higher levels cost more than they save
        self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('Vary','Accept-Encoding')
        if tag: self.send_header('ETag',tag)
        if packed: self.send_header('Content-Encoding','gzip')
        self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if urlparse(self.path).path == '/api/concierge-profile':
            office = self.manager.base if self.manager else self.office
            return self._send(200, office.concierge.get_profile())
        if urlparse(self.path).path == '/api/concierge':
            office = self.manager.base if self.manager else self.office
            session_id = parse_qs(urlparse(self.path).query).get('session_id', [''])[0]
            try: return self._send(200, office.concierge.snapshot(session_id))
            except KeyError as exc: return self._send(404, {'error': exc.args[0]})
        scope=parse_qs(urlparse(self.path).query).get('project_id',[None])[0]
        if self.manager:
            try: self.office=self.manager.room(scope)
            except ValueError as exc: return self._send(404,{'error':str(exc)})
        # Reading the project folder (/api/files) needs no office state and must not block it; the state and its pages
        # hold the lock only while they are built and serialized, never while they are compressed and sent (0350).
        with self.office.lock if scope is not None and urlparse(self.path).path not in UNLOCKED_GETS else nullcontext():
            if not self.manager and scope is not None and urlparse(self.path).path != '/api/archive' and (not self.office.project or scope!=self.office.project['id']):
                return self._send(409,{'error':'The project changed. Reopen this item in its original project.'})
            return self._get()

    def _get(self):
        path=urlparse(self.path).path
        if path in ('/api/terminal-session','/api/terminal-output'):
            query=parse_qs(urlparse(self.path).query)
            if not query.get('project_id'):return self._send(400,{'error':'Terminal requests must name their project.'})
            origin=self.headers.get('Origin')
            if origin and origin!=f'http://{self.headers.get("Host")}':return self._send(403,{'error':'Cross-origin terminal request refused.'})
            try:session=self.office.terminals.get(query.get('id',[''])[0],self.office.project['id'])
            except KeyError as exc:return self._send(404,{'error':str(exc.args[0])})
            if path=='/api/terminal-session':return self._send(200,session.metadata())
            try:cursor=int(query.get('after',['0'])[0]);session.read(cursor,wait=0)
            except ValueError as exc:return self._send(400,{'error':str(exc)})
            self.send_response(200);self.send_header('Content-Type','application/x-ndjson; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Accel-Buffering','no');self.send_header('Connection','close');self.end_headers()
            while True:
                packet=session.read(cursor);self.wfile.write(json.dumps(packet).encode()+b'\n');self.wfile.flush();cursor=packet['next']
                if not packet['running'] and cursor>=session.end:break
            self.close_connection=True
            return
        if path=='/api/attachment':
            aid=parse_qs(urlparse(self.path).query).get('id',[''])[0]
            item=next((a for a in (self.office.project or {}).get('attachments',[]) if a['id']==aid),None)
            if not item: return self._send(404,{'error':'Attachment not found'})
            p=self.office.path(item['path'])
            if not p.is_file(): return self._send(404,{'error':'Attachment missing'})
            body=p.read_bytes(); self.send_response(200); self.send_header('Content-Type',item['type']); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+__import__('urllib.parse',fromlist=['quote']).quote(item['name'])); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body); return
        if path=='/api/artifact-text':
            try:
                relative=parse_qs(urlparse(self.path).query).get('path',[''])[0];p=self.office.path(relative)
                if not p.is_file() or p.stat().st_size>500000: return self._send(400,{'error':'Not a supported text artifact'})
                body=p.read_text().encode();self.send_response(200);self.send_header('Content-Type','text/plain; charset=utf-8');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
            except (ValueError,OSError): return self._send(400,{'error':'Artifact not available'})
        if path=='/api/task-experiments':
            query=parse_qs(urlparse(self.path).query)
            if not query.get('project_id'):return self._send(400,{'error':'Name the project for experiment history.'})
            try:
                with self.office.lock:
                    value=query_experiments(self.office.task(int(query.get('task_id',['0'])[0])),self.office.runs,
                                            offset=int(query.get('offset',['0'])[0]),limit=int(query.get('limit',['10'])[0]),
                                            outcome=query.get('outcome',[''])[0],query=query.get('query',[''])[0],experiment_id=query.get('experiment_id',[''])[0])
                return self._send(200,value)
            except (ValueError,KeyError) as exc:return self._send(400,{'error':str(exc)})
        if path=='/api/files':
            return self._send(200,self.office.file_index())
        if path=='/api/qa-image':
            name=parse_qs(urlparse(self.path).query).get('name',[''])[0]
            # Browser frames (<run>-<n>.png) and rendered files (renders/<sha1>.png) both live under .qa.
            if not re.fullmatch(r'(?:[a-f0-9]{32}-[0-9]+|renders/[a-f0-9]{40})[.]png',name): return self._send(400,{'error':'Invalid frame'})
            p=self.office.workspace/'.qa'/name
            if not p.is_file(): return self._send(404,{'error':'Frame not captured yet'})
            body=p.read_bytes();self.send_response(200);self.send_header('Content-Type','image/png');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        if path=='/api/archive':
            with self.office.lock:
                scope=parse_qs(urlparse(self.path).query).get('project_id',[None])[0]
                if scope and (not self.office.project or scope!=self.office.project['id']):
                    if not re.fullmatch(r'[a-z0-9-]+',scope): return self._send(400,{'error':'Invalid project id'})
                    try: project=json.loads((self.office.root/scope/'.office.json').read_text())['project']
                    except (OSError,ValueError,KeyError): return self._send(404,{'error':'Project not found'})
                    root=self.office.root/scope
                else: project=self.office.project; root=self.office.workspace
                delivery_id=parse_qs(urlparse(self.path).query).get('delivery',[''])[0]
                if scope and scope!=self.office.project['id'] and not delivery_id: return self._send(400,{'error':'Select an accepted delivery'})
                if delivery_id:
                    delivery=next((d for d in project.get('deliveries',[]) if d['id']==delivery_id),None)
                    if not delivery or not any(customer_delivery(t,delivery) for t in json.loads((root/'.office.json').read_text()).get('tasks',[])): return self._send(404,{'error':'Accepted build not found'})
                    root=root/'accepted-builds'/delivery['id']
                    if not root.is_dir(): return self._send(404,{'error':'Accepted build files are missing'})
                archive_name=f'{project["id"]}-accepted-{delivery_id}' if delivery_id else root.name
                archive=io.BytesIO()
                with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
                    for p in root.rglob('*'):
                        rel=p.relative_to(root)
                        if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()) and not any(x.startswith('.') for x in rel.parts) and rel.parts[0] not in ('accepted-builds','dossier'):
                            z.write(p,str(Path(archive_name)/rel))
                body=archive.getvalue()
            self.send_response(200);self.send_header('Content-Type','application/zip')
            self.send_header('Content-Disposition',f'attachment; filename="{archive_name}.zip"')
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        if path=='/api/state': return self._send_state(lambda:self.manager.snapshot(self.office.project['id'] if self.office.project else None) if self.manager else self.office.snapshot(),etag=True)
        # What the light state leaves out, for the view that shows it (0350, static/office-data.js): a run with its trace,
        # a teammate's history from an index on, older events. Scoped like /api/state: project_id names the room.
        query=parse_qs(urlparse(self.path).query);arg=lambda name,default=None:query.get(name,[default])[0]
        if path=='/api/office-history': return self._send_state(self.office.office_history)
        if path=='/api/run': return self._send_state(lambda:self.office.run_record(arg('id',''),int(arg('after','0'))))
        if path=='/api/history': return self._send_state(lambda:self.office.history_page(arg('agent',''),int(arg('after','0'))))
        if path=='/api/events': return self._send_state(lambda:self.office.events_page(int(arg('before')) if arg('before') not in (None,'') else None,int(arg('limit')) if arg('limit') else None,
                                                                                  [k for k in arg('kinds','').split(',') if k] or None))
        if path in ('/','/index.html','/static/index.html'):
            body=render_index(HERE/'static')
            self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        elif not path.startswith('/static/') or '..' in unquote(path).split('/'):
            return self._send(404,{'error':'Not found'})
        return super().do_GET()
    def do_POST(self):
        # Local API is same-origin; preview pages on another port cannot mutate it.
        origin=self.headers.get('Origin')
        if origin and origin!=f'http://{self.headers.get("Host")}': return self._send(403,{'ok':False,'error':'Cross-origin request refused'})
        if self.headers.get_content_type()!='application/json': return self._send(415,{'ok':False,'error':'Use application/json'})
        try:
            size=int(self.headers.get('Content-Length',0))
            if size>(14000000 if urlparse(self.path).path=="/api/attachments" else 6000000 if urlparse(self.path).path=="/api/screen-feedback" else 1000000): raise ValueError('Request too large')
            data=json.loads(self.rfile.read(size))
            route=urlparse(self.path).path
            if route == '/api/concierge-stop':
                office = self.manager.base if self.manager else self.office
                return self._send(200, {'ok': True, 'result': office.concierge.stop(data.get('session_id'))})
            if route == '/api/concierge-profile':
                office = self.manager.base if self.manager else self.office
                return self._send(200, {'ok': True, 'result': office.concierge.set_profile(data)})
            if route == '/api/concierge':
                office = self.manager.base if self.manager else self.office
                result = office.concierge.start(data.get('message'), data.get('session_id'), data.get('floor_id'))
                return self._send(200, {'ok': True, 'result': result})
            project_scope=data.get('project_id') if route=='/api/screen-feedback' else data.pop('project_id',None)
            configuration_route=route in ('/api/settings','/api/endpoint','/api/models','/api/test')
            if route in ('/api/endpoint','/api/models','/api/office-layout','/api/office-floor'): project_scope=None
            if self.manager:
                app=self.manager.room(None if project_scope in (None,'__installation__') else project_scope)
                self.office=app
            else: app=self.office
            if route in ('/api/settings','/api/test','/api/project-budget','/api/project-budget-ack') and project_scope is None: raise ValueError('Configuration requests must identify their project or installation scope.')
            # Slow routes (a connection test, a program run) must not hold the office lock.
            with app.lock if project_scope is not None and route not in ('/api/test','/api/program-run','/api/power','/api/terminal') else nullcontext():
                if project_scope=='__installation__':
                    if not configuration_route or app.project: raise ValueError('The project changed. Reopen settings in the current project.')
                elif not self.manager and project_scope is not None and (not app.project or project_scope!=app.project['id']):
                    raise ValueError('The project changed. Reopen this item in its original project.')
                ids=data.get('attachment_ids',[])
                if ids:
                    app.attachment_paths(ids)
                    refs='\nAttachments in shared dossier: '+', '.join(a['path']+' ('+a['name']+')' for a in app.project.get('attachments',[]) if a['id'] in ids)
                    for field in (() if route=='/api/chat' else ('message','context','feedback','answer')):
                        if field in data: data[field]=str(data[field])+refs; break
                if route=='/api/project' and data.get('action')=='rounds':
                    room=self.manager.room(data['id']) if self.manager else app
                    result=room.set_rounds(data.get('rounds'))
                elif route=='/api/project' and data.get('action') in ('archive','restore','close','reopen','pause','resume'):
                    room=self.manager.room(data['id']) if self.manager else app
                    result=dict(archive=room.archive_project,restore=room.reopen_project,close=room.close_project,reopen=room.reopen_project,pause=room.pause_project,resume=room.resume_project)[data['action']]()
                elif route=='/api/project':
                    target=self.manager if self.manager else app
                    if 'id' in data:result=target.select(data['id']) if self.manager else app.open_project(data['id'])
                    else:
                        create=target.create if self.manager else app.new_project
                        result=create(data['title'],data.get('brief',''),data.get('defer_kickoff',False),data.get('initial_attachment_names'),data.get('model_config'),floor_id=data.get('floor_id'),room_slot=data.get('room_slot'),program_network_enabled=data.get('program_network_enabled',False),level=data.get('level'),path=data.get('path',quality_path.PATH),kind=data.get('kind'),rounds=data.get('rounds'))
                elif route=='/api/attachments': result=app.add_attachment(data['name'],data['data'])
                elif route=='/api/terminal':
                    if project_scope in (None,'__installation__'):raise ValueError('Terminal requests must name their project.')
                    action=data.get('action')
                    if action=='create':result=app.start_terminal(data.get('mode','expert'),data.get('task_id'),data.get('args',''),data.get('cols',100),data.get('rows',28))
                    else:
                        try:session=app.terminals.get(data.get('id'),app.project['id'])
                        except KeyError as exc:return self._send(404,{'ok':False,'error':str(exc.args[0])})
                        if action=='input':result=session.write(data.get('data',''),data.get('sequence'))
                        elif action=='resize':result=session.resize(data.get('cols'),data.get('rows'))
                        elif action=='close':session.close();result=session.metadata()
                        else:raise ValueError('Unknown terminal action.')
                elif route=='/api/program-run': result=app.run_customer_program(data['task_id'],data.get('args',''),data.get('stdin',''),data.get('source',''))
                elif route=='/api/power': result=app.probe_power()
                elif route=='/api/kickoff': result={'run_id':app.kickoff()}
                elif route=='/api/open-folder':
                    with app.lock:
                        pid=data.get('target_project_id')
                        if pid and (not re.fullmatch(r'[a-z0-9-]+',pid) or not (app.root/pid/'.office.json').is_file()): raise ValueError('Project not found.')
                        folder=str(app.root/pid if pid else app.workspace)
                    command=['open',folder] if sys.platform=='darwin' else ['explorer',folder] if sys.platform=='win32' else ['xdg-open',folder]
                    subprocess.run(command,check=True,timeout=10,capture_output=True)
                    result={'folder':folder}
                elif route=='/api/chat':
                    run_id=app.start_chat(data['agent'],data['message'],data.get('attachment_ids'))
                    result={'run_id':run_id,'queued':run_id is None}
                elif route=='/api/peer-review': result=app.request_peer_review(data['run_id'],data['agents'],data.get('focus',''),data.get('artifact',''))
                elif route=='/api/review': result=app.queue_review(data['id'])
                elif route=='/api/presentation': result=app.prepare_presentation(data['id'])
                elif route=='/api/changes': result=app.request_changes(data['id'],data.get('feedback',''))
                elif route=='/api/design': result=app.update_design(data)
                elif route=='/api/customer-answer': result=app.answer_question(data['id'],data.get('answer',''),action=data.get('assignment_action'))
                elif route=='/api/screen-feedback':
                    # The comment and screenshot go to the owner of the work (0340), not to a feedback task for Theo.
                    with app.lock:
                        if data.get('project_id')!=app.project['id']: raise ValueError('Project changed; reopen the preview.')
                        result=app.screen_feedback(data['task_id'],data.get('message',''),data.get('image',''),data.get('viewport',{}),data['task_version'] if 'task_version' in data else ...)
                elif route=='/api/task':
                    result=app.update_task(data['id'],data) if 'id' in data else app.create_task(data['title'],data.get('owner','Linus'),data.get('context',''),data.get('problem',''),data.get('dependencies',[]),state=data.get('state','todo'),people=data.get('people',[]),deliverable_type=data.get('deliverable_type','application'),audience=data.get('audience'),acceptance_criteria=data.get('acceptance_criteria'),input_paths=data.get('input_paths'),created_by='customer')
                elif route=='/api/agent': result=app.set_agent(data.pop('agent'),**data)
                elif route=='/api/office-floor':
                    if not self.manager:raise ValueError('Floor controls require the multi-room office server.')
                    result=self.manager.floor_control(data.get('floor_id'),data.get('action'))
                elif route=='/api/office-layout': result=app.office_layout.update(data,app.projects())
                elif route=='/api/endpoint': result=app.save_endpoint(data)
                elif route=='/api/models': result=app.discover_models(data['id'])
                elif route=='/api/project-budget':
                    if project_scope in (None,'__installation__'): raise ValueError('Spending allowances require a project.')
                    if not {'input_tokens','output_tokens'} <= data.keys(): raise ValueError('Specify both spending allowances; use null explicitly for unlimited.')
                    result=app.set_project_budget(input_tokens=data['input_tokens'],output_tokens=data['output_tokens'])
                elif route=='/api/project-budget-ack':
                    reason=data.get('reason')
                    if reason not in ('unknown_usage','provider_exceeded_reservation') or app.spending_snapshot().get('hold_reason')!=reason:
                        raise ValueError('The accounting hold changed; reopen room settings.')
                    result=(app.acknowledge_project_budget_usage() if reason=='unknown_usage' else app.acknowledge_project_budget_overrun())
                elif route=='/api/settings': result=app.configure(data)
                elif route=='/api/test': result=app.check_connection()
                elif route=='/api/stop': result=app.stop(data['id'])
                elif route=='/api/clear':
                    with app.lock:
                        app.events=[]; app._save()
                    result=None
                else: return self._send(404,{'ok':False,'error':'Not found'})
            self._send(200,{'ok':True,'result':result})
        except (ValueError,KeyError,StopIteration,FileNotFoundError) as exc: self._send(400,{'ok':False,'error':str(exc) or 'Record not found'})
        except Exception as exc: self._send(502,{'ok':False,'error':str(exc)})
    def end_headers(self):
        # Previews run with their own origin (allow-same-origin) and may embed other
        # pages; the office itself must never be framed, or a preview could overlay it
        # invisibly and steer real clicks (clickjacking).
        self.send_header('Content-Security-Policy',"frame-ancestors 'none'")
        self.send_header('X-Frame-Options','DENY')
        super().end_headers()
    def list_directory(self,path): self.send_error(404)
    def log_message(self,*args): pass

def drain(app,seconds,poll=.2):
    """The graceful stop (0340): nothing new starts in any room, the runs under way finish for up to `seconds` (a teammate
    walking a finished task to the board gets there), then whatever still runs is recorded as cut and every room is
    saved; the next start continues it from its saved files. A second signal (`app.base.drain['now']`) ends the wait at once.
    Returns the (room id, run id) pairs that were cut."""
    app.begin_drain(seconds)
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline and not app.base.drain.get('now') and not app.settled(): time.sleep(poll)
    return app.stop_now()

def main(argv=None,llm=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',type=int,default=8766); p.add_argument('--projects',type=Path,default=Path.cwd()/'projects')
    p.add_argument('--preview-cors',choices=('any','office','off'),default=os.getenv('OFFICE_PREVIEW_CORS','any'),help='who may read preview sites cross-origin (default any; see docs/configuration.md)')
    p.add_argument('--public-origin',default=os.getenv('OFFICE_PUBLIC_ORIGIN',''),help='the origin browsers reach the office at when it is behind a reverse proxy, e.g. https://host:8443 (see docs/configuration.md)')
    p.add_argument('--drain-seconds',type=float,default=float(os.getenv('OFFICE_DRAIN_SECONDS',DRAIN_SECONDS)),help=f'on SIGTERM or Ctrl-C, how long runs under way may finish before the office exits (default {DRAIN_SECONDS}; a second signal exits at once; see docs/configuration.md)')
    args=p.parse_args(argv); app=OfficeRooms(args.projects,llm=llm); Handler.manager=app
    api=OfficeHTTPServer(('127.0.0.1',args.port),partial(Handler,directory=str(HERE)))
    # Only the office page may ask a preview for a screenshot (static/preview-capture.js).
    app.base.preview_sites.office_origins[:]=[f'http://127.0.0.1:{args.port}',f'http://localhost:{args.port}']+([args.public_origin.rstrip('/')] if args.public_origin else [])
    app.base.preview_sites.cors=args.preview_cors
    stop=threading.Event()
    def ticker():
        while not stop.wait(.1):
            try: app.tick(.1)
            except Exception as exc:
                with app.lock: app.room().event('Office',str(exc),'error')
    threading.Thread(target=ticker,daemon=True).start()
    threading.Thread(target=app.base.refresh_capacities,daemon=True,name='refresh-capacities').start()
    threading.Thread(target=app.watch_power,kwargs=dict(stop=stop),daemon=True,name='watch-power').start()
    # Previews are served per site on their own loopback ports (see preview.py).
    # A graceful stop (0340): SIGTERM or Ctrl-C lets the runs under way finish (up to --drain-seconds) while the office keeps
    # answering the page, then exits; a second signal stops the wait. What still runs then continues after the next start.
    stopping=threading.Event(); cut=[]
    def graceful():
        print(f'Office stopping: {len(app.active_runs())} run(s) under way may finish for up to {args.drain_seconds:g} s; nothing new starts.',flush=True)
        try: cut.extend(drain(app,args.drain_seconds))
        finally: api.shutdown()
    def on_signal(signum,frame):
        if stopping.is_set(): app.base.drain['now']=True; return
        stopping.set(); threading.Thread(target=graceful,daemon=True,name='drain').start()
    signal.signal(signal.SIGTERM,on_signal); signal.signal(signal.SIGINT,on_signal)
    print(f'Office: http://127.0.0.1:{api.server_port}/ | previews: one loopback origin per site',flush=True)
    try: api.serve_forever()
    finally:
        stop.set(); app.base.terminals.shutdown(); api.server_close()
        if not stopping.is_set(): app.shutdown()
        else:
            print('Office stopped: every run finished.' if not cut else f'Office stopped: {len(cut)} run(s) still under way continue from their saved files at the next start.',flush=True)
            app.base.preview_sites.shutdown()
            # Exit without waiting for the model calls of the runs that were cut: each room is saved (stop_now), and the
            # next start marks those runs interrupted and resumes their work (0320, 0340).
            sys.stdout.flush(); os._exit(0)
if __name__=='__main__': main()
