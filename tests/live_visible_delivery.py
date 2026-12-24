"""Opt-in visible-room delivery comparison. Never creates rooms without --launch."""
import argparse
import hashlib
import http.client
import urllib.error
import json
import os
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from theoffice.endpoint_credentials import load_keys
from theoffice.inference_spend import ProjectTokenBudget, BudgetExhausted
from experiment_inference_proxy import Proxy
from live_orchestration_experiment import REQUIREMENTS, ARMS, PREFLIGHT_SCRIPT
from theoffice.workfiles import iter_working_files

INPUT_LIMIT=3_000_000
OUTPUT_LIMIT=200_000


class ApplicationGate:
    """Adapter for Proxy; each concurrent handler owns its ledger ticket."""
    reserve_input=200_000
    reserve_output=8_192
    def __init__(self,workspace):
        self.budget=ProjectTokenBudget.for_project(workspace)
        self.local=threading.local();self.lock=threading.Lock();self.inflight=0;self.reason=None
    def refresh(self):
        with self.lock: reason=self.reason
        if not reason:return
        try:
            snapshot=self.budget.snapshot();remaining=snapshot.get('remaining') or {}
            sufficient=all(remaining.get(key) is None or remaining[key]>=amount for key,amount in
                           (('input_tokens',self.reserve_input),('output_tokens',self.reserve_output)))
            if not snapshot.get('hold_reason') and sufficient:
                with self.lock:
                    if self.reason==reason:self.reason=None
        except Exception: pass
    def begin(self):
        self.refresh()
        with self.lock:
            if self.reason: raise RuntimeError('Application inference is held')
        try:
            ticket=self.budget.reserve(input_tokens=self.reserve_input,output_tokens=self.reserve_output,
                                       metadata={'purpose':'application','model':'gpt-6-luna'})
        except Exception:
            with self.lock:self.reason='reservation_failed'
            raise
        self.local.ticket=ticket
        with self.lock:self.inflight+=1
        return True
    def finish(self,usage,failed=False,source='application'):
        ticket=getattr(self.local,'ticket',None)
        if ticket is None: raise RuntimeError('Missing application reservation')
        try:
            ticket.settle(None if failed else usage)
            snapshot=self.budget.snapshot()
            with self.lock:
                if snapshot.get('hold_reason'):self.reason=snapshot['hold_reason']
        finally:
            self.local.ticket=None
            with self.lock:self.inflight-=1


def request(base,path,data=None):
    url=base.rstrip('/')+'/api/'+path
    body=None if data is None else json.dumps(data).encode()
    req=urllib.request.Request(url,data=body,headers={'Content-Type':'application/json'} if body else {},method='POST' if body else 'GET')
    # Loading large saved rooms can exceed 30 seconds during a deployment.
    # Keep application proxies alive while the control server returns.
    deadline=time.monotonic()+120
    while True:
        try:
            with urllib.request.urlopen(req,timeout=min(5,max(.1,deadline-time.monotonic())) if data is None else 30) as response: result=json.load(response)
            break
        except urllib.error.HTTPError:
            raise
        except (urllib.error.URLError,http.client.RemoteDisconnected,TimeoutError,ConnectionError,OSError):
            if data is not None or time.monotonic()>=deadline:raise
            time.sleep(min(.5,max(0,deadline-time.monotonic())))
    if data is not None:
        if not result.get('ok'):raise RuntimeError(result.get('error','API request failed'))
        return result.get('result')
    return result


def room_state(base,pid): return request(base,'state?'+urllib.parse.urlencode({'project_id':pid}))
def safe_rooms(state):
    return [{k:p.get(k) for k in ('id','paused','closed','archived','paused_at','closed_at','archived_at')} for p in state.get('projects',[])]
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda:source.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def redact(value, secrets):
    if isinstance(value,str):
        for secret in secrets:
            if secret:value=value.replace(secret,'[REDACTED]')
        return value
    if isinstance(value,list):return [redact(item,secrets) for item in value]
    if isinstance(value,dict):return {k:redact(v,secrets) for k,v in value.items()}
    return value


def drain_rooms(created, gates, read_state, *, seconds=240, clock=time.monotonic, sleep=time.sleep):
    """Wait for room runs and ledger/proxy reservations; report any incomplete drain."""
    start=clock();pending={}
    while True:
        pending={}
        for _,pid in created:
            item={'active_run_ids':[],'outstanding_calls':0,'proxy_inflight':0}
            try:
                item['active_run_ids']=[r.get('id') for r in read_state(pid).get('runs',[]) if r.get('status') in ('queued','running')]
                gate=gates.get(pid)
                if gate:
                    item['outstanding_calls']=gate.budget.snapshot().get('outstanding_calls',0)
                    item['proxy_inflight']=gate.inflight
            except Exception as exc:item['status_error']=str(exc)
            if item['active_run_ids'] or item['outstanding_calls'] or item['proxy_inflight'] or item.get('status_error'):pending[pid]=item
        if not pending:return True,{}
        if clock()-start>=seconds:return False,pending
        sleep(min(.2,max(0,seconds-(clock()-start))))


class HoldCheckpoint:
    """Only end after all rooms remain held for the full review grace period."""
    def __init__(self,grace):self.grace=grace;self.since=None
    def expired(self,all_held,now):
        if not all_held:self.since=None;return False
        if self.since is None:self.since=now
        return now-self.since>=self.grace


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--launch',action='store_true',help='create or resume visible rooms and start real inference')
    parser.add_argument('--resume',type=Path,help='resume the two rooms named in an existing visible-delivery receipt')
    parser.add_argument('--seconds',type=int,default=720,help='maximum active trial time (default 720)')
    parser.add_argument('--hold-grace',type=int,default=300,help='seconds to allow review while all rooms are held (default 300)')
    parser.add_argument('--preflight-report',type=Path,help='optional common preflight report to copy into both rooms')
    args=parser.parse_args(argv)
    if not args.launch:parser.error('real inference requires --launch')
    if args.seconds<=0:parser.error('--seconds must be positive')
    if args.hold_grace<0:parser.error('--hold-grace must be nonnegative')
    base='http://127.0.0.1:8780';source=ROOT/'projects'
    before=request(base,'state');original=safe_rooms(before)
    settings=json.loads((source/'.settings.json').read_text())
    choices=[e for e in settings['endpoints'] if e.get('name','').lower()=='airelays' and 'gpt-6-luna' in e.get('models',[])]
    if len(choices)!=1:raise RuntimeError('Expected exactly one AIRelays endpoint listing gpt-6-luna')
    endpoint=choices[0];credential=load_keys(source).get((endpoint['id'],endpoint['base_url']),'')
    if not credential:raise RuntimeError('AIRelays credential is unavailable')
    sources=[('abstractcore-readme.md',ROOT.parent/'abstractcore'/'README.md'),('abstracttui-readme.md',ROOT.parent/'abstracttui'/'README.md')]
    if args.preflight_report:sources.append(('preflight-report.json',args.preflight_report))
    if not args.resume:
        for _,path in sources:
            if not path.is_file() or path.is_symlink():raise ValueError('A reference source is missing or not a regular file')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    if args.resume:
        trial=args.resume.resolve();results=(ROOT/'test-results').resolve()
        if not trial.is_relative_to(results) or not trial.name.startswith('visible-delivery-') or not (trial/'start.json').is_file():raise ValueError('Choose an existing visible-delivery receipt directory.')
        initial=json.loads((trial/'start.json').read_text());original=json.loads((trial/'original-room-state.json').read_text())
        rooms=initial.get('rooms') or []
        if len(rooms)!=2 or {r.get('arm') for r in rooms}!=set(ARMS) or len({r.get('project_id') for r in rooms})!=2:raise ValueError('Invalid original room receipt.')
        out=trial/('resume-'+stamp)
    else:
        initial=None;out=ROOT/'test-results'/('visible-delivery-'+stamp)
    out.mkdir(parents=True,exist_ok=False,mode=0o700)
    if not args.resume:(out/'original-room-state.json').write_text(json.dumps(original,indent=2)+'\n')
    created=[];proxies=[];gates={};started=time.monotonic();interrupted=False
    try:
        if args.resume:
            floor=initial['floor_id']
            for entry in rooms:
                arm,pid=entry['arm'],entry['project_id']
                if not isinstance(pid,str) or not __import__('re').fullmatch(r'[a-z0-9-]+',pid):raise ValueError('Invalid room identifier in receipt.')
                state=room_state(base,pid);project=state['project']
                location=(state.get('office',{}).get('rooms') or {}).get(pid) or {}
                cfg=project.get('model_config') or {}
                if cfg.get('endpoint_id')!=endpoint['id'] or cfg.get('model')!='gpt-6-luna' or cfg.get('reasoning')!='medium':raise ValueError('Original room model settings no longer match the trial.')
                if project.get('id')!=pid or location.get('floor_id')!=floor or not project.get('paused_at') or project.get('closed_at'):
                    raise ValueError('Original room is not paused at its receipt location.')
                if any(r.get('status') in ('queued','running') for r in state.get('runs',[])):raise ValueError('Original room still has active work.')
                workspace=(source/pid).resolve()
                if workspace!=Path(project['folder']).resolve() or not workspace.is_relative_to(source.resolve()):raise ValueError('Original workspace does not match receipt.')
                config_path=workspace/'references'/'application-endpoint.json'
                if config_path.is_symlink() or not config_path.is_file():raise ValueError('Original proxy configuration is missing.')
                config=json.loads(config_path.read_text());url=urllib.parse.urlparse(config.get('base_url',''))
                if url.scheme!='http' or url.hostname!='127.0.0.1' or url.path!='/v1' or not url.port or url.username or url.password or config.get('model')!='gpt-6-luna' or not isinstance(config.get('api_key'),str) or not config['api_key']:
                    raise ValueError('Original proxy configuration is invalid.')
                gate=ApplicationGate(workspace);proxy=Proxy(endpoint['base_url'],credential,gate,port=url.port,token=config['api_key'])
                gates[pid]=gate;proxies.append(proxy);created.append((arm,pid))
        else:
            prior={f['id'] for f in before['office']['floors']}
            layout=request(base,'office-layout',{'action':'add-floor','name':'Delivery Lab'})
            floors=[f for f in layout['floors'] if f['id'] not in prior]
            if len(floors)!=1:raise RuntimeError('Could not identify the new floor')
            floor=floors[0]['id']
            request(base,'office-layout',{'action':'edit-floor','floor_id':floor,'name':'Delivery Lab','specialty':'Agent Systems'})
            for slot,(arm,plan) in enumerate(ARMS.items()):
                brief=REQUIREMENTS+'\n\nApplication endpoint configuration for testing is in references/application-endpoint.json (base_url, model, api_key); use only that proxy for model inference. A sandbox preflight script is at references/preflight.py. References contain upstream READMEs'+(' and a common preflight report' if args.preflight_report else '')+'.\n\nOrchestration: '+plan
                project=request(base,'project',{'title':'Delivery Lab '+arm,'brief':brief,'defer_kickoff':True,'floor_id':floor,'room_slot':slot,
                    'program_network_enabled':True,'model_config':{'endpoint_id':endpoint['id'],'model':'gpt-6-luna','reasoning':'medium','turn_limit':50}})
                pid=project['id'];created.append((arm,pid));workspace=Path(project['folder'])
                if not workspace.is_dir() or not workspace.resolve().is_relative_to(source.resolve()):raise RuntimeError('New room workspace is unavailable')
                request(base,'project-budget',{'project_id':pid,'input_tokens':INPUT_LIMIT,'output_tokens':OUTPUT_LIMIT})
                gate=ApplicationGate(workspace);proxy=Proxy(endpoint['base_url'],credential,gate);gates[pid]=gate;proxies.append(proxy)
                refs=workspace/'references';refs.mkdir(exist_ok=True)
                for name,path in sources:
                    shutil.copyfile(path,refs/name);(refs/name).chmod(0o444)
                preflight=refs/'preflight.py';preflight.write_text(PREFLIGHT_SCRIPT);preflight.chmod(0o444)
                config=refs/'application-endpoint.json';config.write_text(json.dumps({'base_url':proxy.url,'model':'gpt-6-luna','api_key':proxy.token},indent=2)+'\n');config.chmod(0o600)
        # All budgets, references and proxies exist before either team starts.
        code_paths=['engine.py','delivery_process.py','context_packets.py','inference_spend.py','spending_control.py',
                    'programs.py','terminal_script.py','tests/live_visible_delivery.py','tests/experiment_inference_proxy.py']
        limits_by_room={}
        for arm,pid in created:
            budget=(room_state(base,pid).get('project') or {}).get('spending_budget') or {}
            limits=budget.get('limits')
            if not isinstance(limits,dict) or not all(k in limits for k in ('input_tokens','output_tokens')):
                raise ValueError('Room budget snapshot has no authoritative limits')
            limits_by_room[pid]={k:limits[k] for k in ('input_tokens','output_tokens')}
        same_limits=list(limits_by_room.values())
        (out/'start.json').write_text(json.dumps({'floor_id':floor,'rooms':[{'arm':a,'project_id':p} for a,p in created],
            'limits':same_limits[0] if same_limits and all(x==same_limits[0] for x in same_limits) else None,
            'limits_by_room':limits_by_room,'model':'gpt-6-luna','reasoning':'medium',
            'references':initial.get('references',{}) if initial else {name:digest(path) for name,path in sources},'source_sha256':{path:digest(ROOT/path) for path in code_paths}},indent=2)+'\n')
        for _,pid in created:
            if args.resume:request(base,'project',{'id':pid,'action':'resume','project_id':pid})
            else:request(base,'kickoff',{'project_id':pid})
        started=time.monotonic();last=0;checkpoint=HoldCheckpoint(args.hold_grace)
        while time.monotonic()-started<args.seconds:
            now=time.monotonic()
            if now-last>=30:
                for arm,pid in created:
                    state=room_state(base,pid);budget=state['project'].get('spending_budget') or {}
                    print(json.dumps({'arm':arm,'project_id':pid,'elapsed_seconds':round(now-started),'budget':budget,'proxy_hold':gates[pid].reason}),flush=True)
                last=now
            for gate in gates.values():gate.refresh()
            all_held=all((lambda state: bool(state['project'].get('paused_at') or (state['project'].get('spending_budget') or {}).get('hold_reason') or gates[pid].reason))(room_state(base,pid)) for _,pid in created)
            if checkpoint.expired(all_held,time.monotonic()):break
            time.sleep(1)
    except KeyboardInterrupt:
        interrupted=True
    finally:
        for _,pid in created:
            try:request(base,'project',{'id':pid,'action':'pause','project_id':pid})
            except Exception as exc:print('Could not pause new project '+pid+': '+str(exc),file=sys.stderr,flush=True)
        drained,pending=drain_rooms(created,gates,lambda pid:room_state(base,pid),seconds=240)
        if not drained:
            print('WARNING: drain deadline reached; receipt is partial and in-flight usage may change.',file=sys.stderr,flush=True)
        for proxy in proxies:
            if proxy.gate.inflight:
                print('WARNING: application proxy still has in-flight requests at the deadline; process exit can interrupt them.',file=sys.stderr,flush=True)
            else:proxy.close()
        receipts=[]
        for arm,pid in created:
            try:
                state=room_state(base,pid);p=state['project'];workspace=source/pid
                tasks=[{**{k:t.get(k) for k in ('id','title','owner','state','version','dependencies','delivery_scope','review_mode')},
                        'review':{k:(t.get('review') or {}).get(k) for k in ('status','verdict')},
                        'evidence':[{k:e.get(k) for k in ('kind','run_id','time')} for e in t.get('evidence',[])]} for t in state.get('tasks',[])]
                files=[{'path':rel,'sha256':digest(path)} for rel,path in iter_working_files(workspace,prune=('node_modules','target','__pycache__')) if rel!='references/application-endpoint.json']
                receipts.append({'arm':arm,'project_id':pid,'paused':bool(p.get('paused_at')),'budget':p.get('spending_budget'),
                                 'proxy_inflight':gates[pid].inflight,'proxy_hold':gates[pid].reason,'pending':pending.get(pid),'tasks':tasks,'files':files})
            except Exception as exc:receipts.append({'arm':arm,'project_id':pid,'error':str(exc)})
        after=safe_rooms(request(base,'state'))
        summary={'interrupted':interrupted,'drained':drained,'settled':drained,'pending':pending,'elapsed_seconds':round(time.monotonic()-started,2),
            'original_rooms_before':original,'original_rooms_after':[x for x in after if x['id'] in {r['id'] for r in original}],
            'rooms':receipts,'note':'Budget charges and reservations are not necessarily measured provider usage; when drained is false this is a partial receipt and later usage can change. Task completion is not independently verified.'}
        (out/'summary.json').write_text(json.dumps(redact(summary,[credential]+[proxy.token for proxy in proxies]),indent=2)+'\n')
        print('Receipts: '+str(out/'summary.json'),flush=True)


if __name__=='__main__':main()
