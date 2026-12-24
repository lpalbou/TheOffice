"""Opt-in independent PTY test of a paused experimental team's published TUI.

No model calls without --launch. Runs a disposable sandbox copy, with a temporary
credential-in-memory AIRelays proxy; receipts contain no request credentials.
This is a narrowly scoped observation, not product acceptance or an A/B outcome.
"""
import argparse
import copy
import hashlib
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from theoffice.endpoint_credentials import load_keys
from experiment_inference_proxy import Proxy
from live_orchestration_experiment import Gate, RunParked
import theoffice.programs as programs

PROMPT = 'Reply with the uppercase name of the planet humans live on.'
EXPECTED = 'EARTH'


class OracleGate(Gate):
    """Two requests total, including failed requests and concurrent requests."""
    def __init__(self):
        super().__init__(262144, 16384, 600, reserve_input=131072, reserve_output=8192)
        self.admission = threading.Lock()
        self.started = 0
    def begin(self):
        with self.admission:
            if self.started >= 2: raise RunParked('Oracle request limit')
            admitted = super().begin()
            if admitted: self.started += 1
            return admitted


def find_candidate(experiment, task_id):
    experiment = Path(experiment).resolve()
    if not experiment.is_relative_to((ROOT/'test-results').resolve()): raise ValueError('Experiment must be under test-results')
    rooms = list((experiment/'team').glob('*/.office.json'))
    if len(rooms) != 1: raise ValueError('Expected exactly one team room')
    data = json.loads(rooms[0].read_text()); project = data.get('project') or {}
    if not project.get('paused_at') or any(r.get('status') in ('running','queued') for r in data.get('runs', {}).values()):
        raise ValueError('Team room must be paused and drained')
    matches = [t for t in data.get('tasks', []) if t.get('id') == task_id and t.get('program')]
    if len(matches) != 1: raise ValueError('Expected one published program for selected task')
    program = copy.deepcopy(matches[0]['program'])
    argv = programs.parse_command(program.get('command'))
    if argv != ['cargo', 'run', '--manifest-path', 'tui/Cargo.toml']:
        raise ValueError('Published command changed; independently review and update the oracle')
    return rooms[0].parent, project['id'], program


def safe_report(result, secrets):
    """Allowlist results; terminal content can wrap or transform credentials, so never save it."""
    terminal = result.get('terminal') or {}
    screen = str(terminal.get('screen') or '')
    return dict(exit_code=result.get('exit_code'), timed_out=result.get('timed_out'),
                duration_seconds=result.get('duration_s'), failure_class=result.get('failure_class'),
                failure_stage=result.get('failure_stage'),
                screen_contains_expected=EXPECTED in screen,
                expected_screen_assertion_passed=any(x.get('text') == EXPECTED and x.get('passed') for x in terminal.get('assertions', [])),
                terminal_steps=[{'action':x.get('action'), 'passed':x.get('passed')} for x in terminal.get('steps', [])],
                build={'exit_code':(result.get('build') or {}).get('exit_code'), 'timed_out':(result.get('build') or {}).get('timed_out')},
                preflight={'exit_code':(result.get('preflight') or {}).get('exit_code'), 'timed_out':(result.get('preflight') or {}).get('timed_out')})



def response_text(data, streamed):
    """Extract assistant content transiently; no request/response text is persisted."""
    if streamed:
        events=[]
        for line in data.splitlines():
            if not line.startswith(b'data:'): continue
            try: events.append(json.loads(line[5:].strip()))
            except (ValueError, TypeError): continue
    else:
        try: events=[json.loads(data)]
        except (ValueError, TypeError): return ''
    parts=[]
    for event in events:
        if not isinstance(event, dict): continue
        for choice in event.get('choices') or []:
            if not isinstance(choice, dict): continue
            content=(choice.get('delta') or choice.get('message') or {}).get('content')
            if isinstance(content, str): parts.append(content)
            elif isinstance(content, list):
                parts.extend(x.get('text','') for x in content if isinstance(x,dict) and isinstance(x.get('text'),str))
    return ''.join(parts)


class RequestObserver:
    def __init__(self): self.lock=threading.Lock(); self.observations=[]
    def __call__(self, request, data, streamed):
        messages=request.get('messages') or []
        def contents(value):
            if isinstance(value,str): return [value]
            if isinstance(value,list): return [part.get('text','') for part in value if isinstance(part,dict) and isinstance(part.get('text'),str)]
            return []
        prompt_match=any(PROMPT in value for m in messages if isinstance(m,dict) and m.get('role')=='user' for value in contents(m.get('content')))
        reply=response_text(data,streamed)
        item=dict(request_prompt_matches=prompt_match, response_contains_expected=EXPECTED in reply,
                  response_sha256=hashlib.sha256(reply.encode()).hexdigest(), streamed=streamed)
        with self.lock: self.observations.append(item)
    def snapshot(self):
        with self.lock: return list(self.observations)


def provenance_matches(attempt, observations):
    if not attempt.get('usage_settled') or attempt['application_calls_after'] <= attempt['application_calls_before']:
        return False
    return any(item['request_prompt_matches'] and item['response_contains_expected']
               for item in observations[attempt['observations_before']:attempt['observations_after']])

def actions(initial_tab):
    sequence = [{'action':'wait_for','text':'Coding harness','timeout':15}]
    if initial_tab: sequence.append({'action':'send','text':'\t'})
    sequence.extend([{'action':'send','text':PROMPT}, {'action':'send','text':'\t\r'},
                     {'action':'wait_for','text':EXPECTED,'timeout':15}, {'action':'assert_screen','text':EXPECTED},
                     {'action':'send','text':'\x03'}, {'action':'wait_exit','timeout':15}])
    return sequence



def prepare_program(published):
    """Retain the published entry and add only the explicitly disclosed build stage."""
    prepared=copy.deepcopy(published)
    prepared['build_command']='cargo build --manifest-path tui/Cargo.toml'
    return prepared

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--launch', action='store_true'); p.add_argument('--experiment',type=Path,required=True)
    p.add_argument('--task-id',type=int,default=3); args=p.parse_args()
    if not args.launch: p.error('real application inference requires --launch')
    site, room_id, published = find_candidate(args.experiment, args.task_id)
    settings=json.loads((ROOT/'projects/.settings.json').read_text())
    endpoints=[e for e in settings['endpoints'] if e['name'].lower()=='airelays']
    if len(endpoints)!=1 or 'gpt-6-luna' not in endpoints[0].get('models',[]): raise ValueError('Expected AIRelays with gpt-6-luna')
    endpoint=endpoints[0]
    credential=load_keys(ROOT/'projects').get((endpoint['id'],endpoint['base_url']), '')
    if not credential: raise ValueError('AIRelays credential unavailable')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    result_dir=ROOT/'test-results'/('independent-tui-oracle-'+stamp)
    result_dir.mkdir(parents=True,exist_ok=False,mode=0o700)
    hashes=programs.manifest(site)
    gate=OracleGate(); observer=RequestObserver(); proxy=Proxy(endpoint['base_url'], credential, gate, observer=observer)
    try:
        runtime_environment={'OPENAI_BASE_URL':proxy.url, 'OPENAI_API_KEY':proxy.token, 'HARNESS_MODEL':'gpt-6-luna'}
        # Build separately in each disposable copy; leave the published entry and source unchanged.
        prepared=prepare_program(published)
        original_build=published.get('build_command') or ''
        attempts=[]
        for initial_tab in (False,True):
            before=len(gate.calls)
            observations_before=len(observer.snapshot())
            result=programs.run(site,prepared,timeout=180,scratch=result_dir/'scratch',network_enabled=True,
                                terminal_actions=actions(initial_tab),terminal_rows=30,terminal_cols=100,
                                environment_variables=runtime_environment)
            deadline=time.monotonic()+125
            while gate.inflight and time.monotonic()<deadline: time.sleep(.1)
            report=safe_report(result,[credential,proxy.token,proxy.url,endpoint['base_url']])
            report.update(initial_tab=initial_tab, application_calls_before=before, application_calls_after=len(gate.calls), observations_before=observations_before, observations_after=len(observer.snapshot()), usage_settled=(gate.inflight==0))
            attempts.append(report)
            # A provider-backed screen with clean Ctrl+C termination ends the test early.
            if (report['expected_screen_assertion_passed'] and report['exit_code'] in (0,-2) and
                    all(x['passed'] for x in report['terminal_steps']) and report['application_calls_after']>before and
                    any(x['request_prompt_matches'] and x['response_contains_expected'] for x in observer.snapshot()[observations_before:])): break
            if gate.reason or gate.started>=2 or gate.inflight: break
        # The upstream request can outlive a failed terminal step; wait for usage to settle.
        deadline=time.monotonic()+125
        while gate.inflight and time.monotonic()<deadline: time.sleep(.1)
        settled=gate.inflight==0
        calls=list(gate.calls)
        observations=observer.snapshot()
        complete_usage=settled and all(c.get('usage_known') and not c.get('failed') for c in calls)
        correlated=any(a['expected_screen_assertion_passed'] and a['exit_code'] in (0,-2) and
                       len(a['terminal_steps'])==len(actions(a['initial_tab'])) and all(x['passed'] for x in a['terminal_steps']) and
                       provenance_matches(a, observations) for a in attempts)
        receipt=dict(room_id=room_id, task_id=args.task_id, artifact_hashes=hashes,
                     published_program_identity=programs.identity(published),
                     published_command='cargo run --manifest-path tui/Cargo.toml',
                     preparation_override={'build_command':'cargo build --manifest-path tui/Cargo.toml',
                                           'published_build_command_present':bool(original_build),
                                           'differs_from_published':original_build != 'cargo build --manifest-path tui/Cargo.toml',
                                           'environment_injected':['OPENAI_BASE_URL','OPENAI_API_KEY','HARNESS_MODEL'],
                                           'environment_injection_method':'per-run environment_variables; application only',
                                           'published_entry_unchanged':prepared['command']==published['command']},
                     prompt_sha256=hashlib.sha256(PROMPT.encode()).hexdigest(), attempts=attempts,
                     application_calls=calls, proxy_observations=observations, request_count_started=gate.started, usage_complete=complete_usage,
                     provider_screen_exit_correlated=bool(correlated and complete_usage and calls),
                     note='Observation is independent QA of the submitted TUI with an explicit environment and build override, not autonomous delivery acceptance. Proxy enforces model only for routed calls; sandbox permits network for dependencies. Streaming is buffered.')
        (result_dir/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print(json.dumps({'receipt':str(result_dir/'receipt.json'),'provider_screen_exit_correlated':receipt['provider_screen_exit_correlated']}),flush=True)
    finally: proxy.close()

if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('Oracle stopped: ' + type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
