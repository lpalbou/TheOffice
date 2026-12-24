"""Opt-in, phase-bounded visible-room collaboration campaign.

No inference, room creation, or room mutation occurs without --launch. `observe`
is read-only. Runtime branch labels are declared metadata, not proof of what the
running Office server loaded; source digests are recorded separately.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import uuid
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
from theoffice.endpoint_credentials import load_keys
from theoffice.engine import TOOL_META
from experiment_inference_proxy import Proxy
from live_visible_delivery import ApplicationGate, request, room_state, safe_rooms, drain_rooms, digest, redact
from live_orchestration_experiment import PREFLIGHT_SCRIPT
from independent_tui_oracle import RequestObserver
from theoffice.workfiles import iter_working_files

DEFAULT_INPUT=3_000_000
DEFAULT_OUTPUT=200_000
ROLES={'Theo','Linus','Mara','Ada','Riley'}
IDENTIFIER=re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}\Z')
REF_NAMES={'abstractcore-readme.md':ROOT.parent/'abstractcore'/'README.md',
           'abstracttui-readme.md':ROOT.parent/'abstracttui'/'README.md'}
RUNTIME_FILES=('engine.py','delivery_process.py','context_packets.py','collaboration_policy.py','programs.py',
               'spending_control.py','inference_spend.py','team_context.py','task_experiments.py','board_memory.py','terminal_script.py','terminal_keys.py','tests/experiment_inference_proxy.py','scripts/collaboration_campaign.py')



class Attestations:
    """Per-call prompt/answer predicates and hashes only; never retain request/response text."""
    def __init__(self,path):
        self.path=path;self.observer=RequestObserver();self.lock=threading.Lock();self.rows=[]
    def __call__(self,request_body,response_body,streamed):
        with self.lock:
            self.observer(request_body,response_body,streamed)
            item=dict(self.observer.snapshot()[-1],request_id=uuid.uuid4().hex,time=datetime.now(timezone.utc).isoformat())
            self.rows.append(item);atomic_json(self.path,{'observations':self.rows})
            self.path.chmod(0o600)
    def failure(self,diagnostic):
        with self.lock:
            allowed=('event','stage','error_type','streamed','upstream_http_status','response_bytes_received')
            item={key:diagnostic.get(key) for key in allowed}
            item.update(request_id=uuid.uuid4().hex,time=datetime.now(timezone.utc).isoformat(),
                        request_prompt_matches=False,response_contains_expected=False)
            self.rows.append(item);atomic_json(self.path,{'observations':self.rows});self.path.chmod(0o600)

def load_manifest(path):
    path=Path(path).resolve(); raw=path.read_bytes()
    if len(raw)>262144: raise ValueError('Manifest is too large')
    data=json.loads(raw)
    if not isinstance(data,dict): raise ValueError('Manifest must be an object')
    for key in ('campaign_id','replicate_id'):
        if not isinstance(data.get(key),str) or not IDENTIFIER.fullmatch(data[key]):raise ValueError('Invalid '+key)
    if not isinstance(data.get('brief'),str) or not data['brief'].strip() or len(data['brief'])>30000:raise ValueError('A bounded common brief is required')
    arms=data.get('arms')
    if not isinstance(arms,list) or not arms or len(arms)>12:raise ValueError('Choose 1–12 arms')
    normalized=[];seen=set();floors=set()
    for arm in arms:
        if not isinstance(arm,dict):raise ValueError('Arm must be an object')
        arm=copy.deepcopy(arm);name=arm.get('id')
        if not isinstance(name,str) or not IDENTIFIER.fullmatch(name) or name in seen:raise ValueError('Invalid or duplicate arm id')
        seen.add(name)
        if arm.get('config_file'):
            config_path=(path.parent/arm['config_file']).resolve()
            config=json.loads(config_path.read_text())
            if not isinstance(config,dict) or not set(config)<= {'plan','personality_supplements','disabled_tools'}:raise ValueError('Arm config has unsupported fields')
            if any(k in arm for k in ('plan','personality_supplements','disabled_tools')):raise ValueError('Use inline or file arm configuration, not both')
            arm.update(config);arm['config_sha256']=digest(config_path);arm.pop('config_file')
        floor=arm.get('floor_name')
        if not isinstance(floor,str) or not floor.strip() or len(floor)>100 or floor in floors:raise ValueError('Each arm needs a distinct floor name')
        floors.add(floor)
        for key in ('branch','commit','plan'):
            if not isinstance(arm.get(key),str) or not arm[key].strip() or len(arm[key])>12000:raise ValueError('Arm needs bounded '+key)
        if not re.fullmatch(r'[0-9a-f]{7,64}',arm['commit']):raise ValueError('Commit must be a hexadecimal git identifier')
        personalities=arm.get('personality_supplements',{})
        if not isinstance(personalities,dict) or not set(personalities)<=ROLES or any(not isinstance(v,str) or not v.strip() or len(v)>5000 for v in personalities.values()):raise ValueError('Invalid personality supplements')
        arm['personality_supplements']=personalities
        disabled=arm.get('disabled_tools',{})
        if not isinstance(disabled,dict) or not set(disabled)<=ROLES:
            raise ValueError('Invalid disabled tools roles')
        for role,names in disabled.items():
            if not isinstance(names,list) or any(not isinstance(x,str) or x not in TOOL_META for x in names) or len(set(names))!=len(names):
                raise ValueError('Disabled tools must be distinct known tool names')
        arm['disabled_tools']=disabled
        if len(f"{data['campaign_id']} {data['replicate_id']} {name}")>120:raise ValueError('Room title is too long')
        normalized.append(arm)
    preflight=data.get('preflight_report')
    if preflight:
        source=(path.parent/preflight).resolve()
        if not source.is_file() or source.is_symlink():raise ValueError('Preflight report must be a regular file')
        data['preflight_report']=str(source);data['preflight_sha256']=digest(source)
    data['arms']=normalized
    return data,hashlib.sha256(raw).hexdigest()


def select_arms(data, names):
    by_id={a['id']:a for a in data['arms']}
    if not names or len(set(names))!=len(names) or any(n not in by_id for n in names):raise ValueError('Choose distinct existing arm IDs')
    return [by_id[n] for n in names]


def atomic_json(path,data):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n');tmp.replace(path)


def runtime_identity():
    proc=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,text=True,capture_output=True,check=True)
    return {'local_checkout_commit':proc.stdout.strip(),'source_sha256':{p:digest(ROOT/p) for p in RUNTIME_FILES if (ROOT/p).is_file()},
            'server_execution_identity':'unverified; confirm running server deployment independently'}


def validate_workspace(project,pid,source):
    workspace=(source/pid).resolve()
    if project.get('id')!=pid or not workspace.is_relative_to(source.resolve()) or workspace!=Path(project['folder']).resolve():
        raise ValueError('Room identity or workspace mismatch')
    return workspace


def load_proxy_config(workspace):
    path=workspace/'references'/'application-endpoint.json'
    if path.is_symlink() or not path.is_file():raise ValueError('Saved proxy configuration missing')
    conf=json.loads(path.read_text());url=urllib.parse.urlparse(conf.get('base_url',''))
    if url.scheme!='http' or url.hostname!='127.0.0.1' or url.path!='/v1' or not url.port or url.username or url.password or conf.get('model')!='gpt-6-luna' or not isinstance(conf.get('api_key'),str) or not conf['api_key']:
        raise ValueError('Saved proxy configuration invalid')
    return url.port,conf['api_key']


def room_receipt(arm,pid,state,workspace,gate):
    project=state['project']; files=[]
    for rel,path in iter_working_files(workspace,prune=('node_modules','target','__pycache__')):
        if rel!='references/application-endpoint.json':files.append({'path':rel,'sha256':digest(path)})
    return {'arm':arm,'project_id':pid,'paused':bool(project.get('paused_at')),'budget':project.get('spending_budget'),
            'proxy_inflight':gate.inflight if gate else None,'proxy_hold':gate.reason if gate else None,'partial':gate is None,'files':files,
            'tasks':[{**{k:t.get(k) for k in ('id','title','owner','state','version','dependencies','delivery_scope','review_mode')},
                      'review':{k:(t.get('review') or {}).get(k) for k in ('status','verdict')},
                      'evidence':[{k:e.get(k) for k in ('kind','run_id','time')} for e in t.get('evidence',[])]} for t in state.get('tasks',[])]}


def parser():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('create','resume','verify','observe'))
    p.add_argument('--launch',action='store_true');p.add_argument('--manifest',type=Path);p.add_argument('--campaign',type=Path,required=True)
    p.add_argument('--arms',nargs='+',required=True);p.add_argument('--seconds',type=int,default=480)
    p.add_argument('--checkpoint-seconds',type=int,default=0,help='keep proxies alive after pausing for independent evaluation')
    p.add_argument('--input-limit',type=int,default=DEFAULT_INPUT);p.add_argument('--output-limit',type=int,default=DEFAULT_OUTPUT)
    p.add_argument('--server',default='http://127.0.0.1:8780')
    return p


def main(argv=None):
    p=parser();args=p.parse_args(argv)
    if args.action!='observe' and not args.launch:p.error('create, resume and verify require --launch')
    if args.action=='observe' and args.launch:p.error('observe never launches')
    if args.seconds<=0 or args.checkpoint_seconds<0 or min(args.input_limit,args.output_limit)<=0:p.error('time and allowances must be positive')
    server=urllib.parse.urlparse(args.server)
    if server.scheme!='http' or server.hostname not in ('127.0.0.1','localhost','::1') or server.username or server.password or server.path not in ('','/'):
        p.error('server must be a local HTTP origin')
    campaign=args.campaign.resolve(); allowed=(ROOT/'test-results').resolve()
    if not campaign.is_relative_to(allowed) or campaign==allowed:raise ValueError('Campaign must be a dedicated test-results directory')
    source=ROOT/'projects'
    if args.action=='create':
        if not args.manifest:p.error('create requires --manifest')
        data,manifest_sha=load_manifest(args.manifest);selected=select_arms(data,args.arms)
        if campaign.exists():
            record=json.loads((campaign/'campaign.json').read_text())
            if record.get('manifest_sha256') != manifest_sha or record.get('manifest') != data:
                raise ValueError('Existing campaign manifest differs')
            if any(a['id'] in record['rooms'] for a in selected):raise ValueError('Selected arm already has a room')
        for path in REF_NAMES.values():
            if not path.is_file() or path.is_symlink():raise ValueError('Common reference unavailable')
    else:
        if args.manifest:p.error('resume, verify and observe use the saved campaign manifest')
        record=json.loads((campaign/'campaign.json').read_text());data=record['manifest'];manifest_sha=record['manifest_sha256']
        selected=select_arms(data,args.arms)
        if any(a['id'] not in record['rooms'] for a in selected):raise ValueError('Selected arm has no recorded room')
    base=args.server
    if args.action=='observe':
        result={}
        for a in selected:
            pid=record['rooms'][a['id']]['project_id'];state=room_state(base,pid);project=state['project']
            result[a['id']]={'project_id':pid,'paused':bool(project.get('paused_at')),'budget':project.get('spending_budget'),
                             'runs':[{'id':r.get('id'),'kind':r.get('kind'),'status':r.get('status')} for r in state.get('runs',[])],
                             'tasks':[{'id':t.get('id'),'owner':t.get('owner'),'state':t.get('state')} for t in state.get('tasks',[])]}
        print(json.dumps(result,indent=2));return
    before=request(base,'state');original=safe_rooms(before)
    settings=json.loads((source/'.settings.json').read_text())
    matches=[e for e in settings.get('endpoints',[]) if e.get('name','').lower()=='airelays' and 'gpt-6-luna' in e.get('models',[])]
    if len(matches)!=1:raise ValueError('Expected exactly one AIRelays endpoint listing gpt-6-luna')
    endpoint=matches[0];credential=load_keys(source).get((endpoint['id'],endpoint['base_url']),'')
    if not credential:raise ValueError('AIRelays credential unavailable')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    if args.action=='create':
        if not campaign.exists():
            campaign.mkdir(parents=True,exist_ok=False,mode=0o700)
            record={'manifest':data,'manifest_sha256':manifest_sha,'rooms':{},'original_rooms':original}
            atomic_json(campaign/'campaign.json',record)
    phase=campaign/'phases'/stamp;phase.mkdir(parents=True,exist_ok=False,mode=0o700)
    created=[];gates={};proxies=[];active_files=[];interrupted=False;started=time.monotonic();pending={};drained=False
    try:
        for arm in selected:
            name=arm['id']
            if args.action=='create':
                if name in record['rooms']:raise ValueError('Arm already has a room')
                prior={f['id'] for f in request(base,'state')['office']['floors']}
                layout=request(base,'office-layout',{'action':'add-floor','name':arm['floor_name']})
                floors=[x for x in layout['floors'] if x['id'] not in prior]
                if len(floors)!=1:raise ValueError('Cannot identify newly created floor')
                floor=floors[0]['id']
                request(base,'office-layout',{'action':'edit-floor','floor_id':floor,'name':arm['floor_name'],'specialty':'Agent Systems'})
                title=f"{data['campaign_id']} {data['replicate_id']} {name}"
                brief=(data['brief']+'\n\nOrchestration: '+arm['plan']+'\n\nDeclared experiment branch: '+arm['branch']+'; declared commit: '+arm['commit']+
                       '. Runtime deployment must be verified separately. Endpoint settings for application tests are in references/application-endpoint.json; use only that proxy for inference. Common references and sandbox preflight are in references/.')
                project=request(base,'project',{'title':title,'brief':brief,'defer_kickoff':True,'floor_id':floor,'room_slot':0,'program_network_enabled':True,
                    'model_config':{'endpoint_id':endpoint['id'],'model':'gpt-6-luna','reasoning':'medium','turn_limit':50}})
                pid=project['id'];workspace=validate_workspace(project,pid,source)
                # Record ownership before any later operation can fail.
                record['rooms'][name]={'project_id':pid,'floor_id':floor,'branch':arm['branch'],'commit':arm['commit']}
                atomic_json(campaign/'campaign.json',record);created.append((name,pid))
                request(base,'project-budget',{'project_id':pid,'input_tokens':args.input_limit,'output_tokens':args.output_limit})
                gate=ApplicationGate(workspace);observer=Attestations(phase/(name+'-observations.json'));proxy=Proxy(endpoint['base_url'],credential,gate,observer=observer,failure_observer=observer.failure);gates[pid]=gate;proxies.append(proxy)
                refs=workspace/'references';refs.mkdir(exist_ok=True)
                for target,path in REF_NAMES.items():shutil.copyfile(path,refs/target);(refs/target).chmod(0o444)
                if data.get('preflight_report'):
                    src=Path(data['preflight_report'])
                    if digest(src)!=data['preflight_sha256']:raise ValueError('Preflight report changed since manifest load')
                    shutil.copyfile(src,refs/'preflight-report.json');(refs/'preflight-report.json').chmod(0o444)
                (refs/'preflight.py').write_text(PREFLIGHT_SCRIPT);(refs/'preflight.py').chmod(0o444)
                config=refs/'application-endpoint.json'
                fd=os.open(config,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,'w') as handle:json.dump({'base_url':proxy.url,'model':'gpt-6-luna','api_key':proxy.token},handle);handle.write('\n')
                state=room_state(base,pid);agents={x['name']:x for x in state.get('agents',[])}
                for agent in set(arm['personality_supplements']) | set(arm['disabled_tools']):
                    if agent not in agents:raise ValueError('Agent missing from room')
                    update={'project_id':pid,'agent':agent}
                    if agent in arm['personality_supplements']:
                        update['personality']=agents[agent].get('personality','')+'\n\nExperiment supplement: '+arm['personality_supplements'][agent]
                    if agent in arm['disabled_tools']:
                        current=agents[agent].get('tools')
                        if not isinstance(current,list) or any(x not in TOOL_META for x in arm['disabled_tools'][agent]):raise ValueError('Cannot validate requested disabled tools')
                        update['tools']=[x for x in current if x not in arm['disabled_tools'][agent]]
                    request(base,'agent',update)
            else:
                entry=record['rooms'][name];pid=entry['project_id'];state=room_state(base,pid);project=state['project']
                if not re.fullmatch(r'[a-z0-9-]+',str(pid)) or not project.get('paused_at') or project.get('closed_at'):
                    raise ValueError('Selected room must be paused and open')
                if any(x.get('status') in ('queued','running') for x in state.get('runs',[])):raise ValueError('Selected room has active runs')
                if (state.get('office',{}).get('rooms',{}).get(pid) or {}).get('floor_id')!=entry['floor_id']:raise ValueError('Room floor changed')
                cfg=project.get('model_config') or {}
                if cfg.get('endpoint_id')!=endpoint['id'] or cfg.get('model')!='gpt-6-luna' or cfg.get('reasoning')!='medium':raise ValueError('Room inference configuration changed')
                workspace=validate_workspace(project,pid,source);port,token=load_proxy_config(workspace)
                gate=ApplicationGate(workspace);observer=Attestations(phase/(name+'-observations.json'));proxy=Proxy(endpoint['base_url'],credential,gate,observer=observer,port=port,token=token,failure_observer=observer.failure)
                gates[pid]=gate;proxies.append(proxy);created.append((name,pid))
        expiry=(datetime.now(timezone.utc)+timedelta(seconds=args.seconds+args.checkpoint_seconds+240)).isoformat()
        for name,pid in created:
            config=source/pid/'references'/'application-endpoint.json'
            conf=json.loads(config.read_text())
            active=phase/(name+'-active.json')
            atomic_json(active,{'project_id':pid,'active':True,'runner_pid':os.getpid(),'expires_at':expiry,'model':'gpt-6-luna','provider':'AIRelays','proxy_url':conf['base_url'],'environment_file':str(config),'observations_file':str(phase/(name+'-observations.json'))})
            active.chmod(0o600);active_files.append(active)
        states={pid:room_state(base,pid) for _,pid in created}
        tools_actual={};profiles_actual={}
        for name,pid in created:
            agents=states[pid].get('agents') or []
            if {a.get('name') for a in agents} != ROLES:raise ValueError('Room agent roster is incomplete')
            for a in agents:
                if (a.get('endpoint_id') and a['endpoint_id']!=endpoint['id']) or (a.get('model') and a['model']!='gpt-6-luna') or (a.get('reasoning') and a['reasoning']!='medium'):
                    raise ValueError('Agent inference assignment differs from the experiment model')
                if not isinstance(a.get('tools'),list):raise ValueError('Room agent tool list is unavailable')
            tools_actual[pid]={a['name']:list(a['tools']) for a in agents}
            profiles_actual[pid]={a['name']:{'role':a.get('role',''),'personality':a.get('personality','')} for a in agents}
            disabled=next(a for a in selected if a['id']==name)['disabled_tools']
            if any(tool in tools_actual[pid][agent] for agent,names in disabled.items() for tool in names):raise ValueError('Requested tool restriction did not apply')
        budgets={pid:(states[pid]['project'].get('spending_budget') or {}).get('limits') for _,pid in created}
        if any(not isinstance(v,dict) or not all(k in v for k in ('input_tokens','output_tokens')) for v in budgets.values()):raise ValueError('Missing authoritative per-room allowance')
        start={'phase':stamp,'action':args.action,'campaign_id':data['campaign_id'],'replicate_id':data['replicate_id'],
               'selected':[{'arm':a,'project_id':pid,'floor_id':record['rooms'][a]['floor_id'],
                            'declared_branch':record['rooms'][a]['branch'],'declared_commit':record['rooms'][a]['commit']} for a,pid in created],
               'manifest_sha256':manifest_sha,'runtime':runtime_identity(),'limits_by_room':budgets,'tools_actual':tools_actual,'profiles_actual':profiles_actual,'model':'gpt-6-luna','reasoning':'medium',
               'seconds':args.seconds,'checkpoint_seconds':args.checkpoint_seconds,'original_rooms_before':original,'network_boundary':'Programs have network access; only proxy-routed inference is constrained and metered.'}
        atomic_json(phase/'start.json',start)
        for _,pid in created:
            if args.action=='create':request(base,'kickoff',{'project_id':pid})
            elif args.action=='resume':request(base,'project',{'id':pid,'action':'resume','project_id':pid})
            # verify starts only the scoped application proxy; agents remain parked.
        started=time.monotonic()
        last_progress=0
        while time.monotonic()-started<args.seconds:
            for gate in gates.values():gate.refresh()
            if time.monotonic()-last_progress>=30:
                for name,pid in created:
                    project=room_state(base,pid)['project']
                    print(json.dumps({'arm':name,'project_id':pid,'elapsed_seconds':round(time.monotonic()-started,2),'budget':project.get('spending_budget')}),flush=True)
                last_progress=time.monotonic()
            time.sleep(min(1,max(0,args.seconds-(time.monotonic()-started))))
        if args.checkpoint_seconds:
            for _,pid in created:request(base,'project',{'id':pid,'action':'pause','project_id':pid})
            checkpoint_drained,checkpoint_pending=drain_rooms(created,gates,lambda pid:room_state(base,pid),seconds=240)
            atomic_json(phase/'checkpoint.json',{'drained':checkpoint_drained,'pending':checkpoint_pending,'proxy_available':True})
            if checkpoint_drained:
                deadline=time.monotonic()+args.checkpoint_seconds
                while time.monotonic()<deadline: time.sleep(min(1,deadline-time.monotonic()))
    except KeyboardInterrupt:interrupted=True
    finally:
        for active in active_files:
            data_active=json.loads(active.read_text());data_active['active']=False;atomic_json(active,data_active);active.chmod(0o600)
        for _,pid in created:
            try:request(base,'project',{'id':pid,'action':'pause','project_id':pid})
            except Exception:pass
        drained,pending=drain_rooms(created,gates,lambda pid:room_state(base,pid),seconds=240)
        rooms=[]
        for name,pid in created:
            try:rooms.append(room_receipt(name,pid,room_state(base,pid),source/pid,gates.get(pid)))
            except Exception as exc:rooms.append({'arm':name,'project_id':pid,'error_type':type(exc).__name__})
        try: after=safe_rooms(request(base,'state'))
        except Exception: after=[]
        selected_ids={pid for _,pid in created}
        untouched_before=[x for x in original if x['id'] not in selected_ids]
        summary={'phase':stamp,'interrupted':interrupted,'drained':drained,'pending':pending,'elapsed_seconds':round(time.monotonic()-started,2),
                 'rooms':rooms,'partial':not drained or any(r.get('partial') or r.get('error_type') for r in rooms),'original_rooms_before':untouched_before,'original_rooms_after':[x for x in after if x['id'] in {r['id'] for r in untouched_before}],
                 'note':'Partial if not drained. Ledger charges may be conservative; summaries do not imply independent acceptance.'}
        atomic_json(phase/'summary.json',redact(summary,[credential]+[x.token for x in proxies]))
        for proxy in proxies:
            if not proxy.gate.inflight:proxy.close()
        print(json.dumps({'phase':str(phase),'drained':drained,'selected':[a for a,_ in created]}),flush=True)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('Campaign stopped: '+type(exc).__name__,file=sys.stderr)
        raise SystemExit(1)
