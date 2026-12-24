"""No-network checks of the experiment's concurrent inference reservations."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('experiment', Path(__file__).with_name('live_orchestration_experiment.py'))
experiment = importlib.util.module_from_spec(spec)
spec.loader.exec_module(experiment)


def test_inflight_reservations_never_overcommit():
    gate = experiment.Gate(200, 20, 60, reserve_input=100, reserve_output=10)
    assert gate.begin() and gate.begin()
    assert not gate.begin()
    gate.finish({'input_tokens': 50, 'output_tokens': 5})
    assert not gate.begin()  # only 50 input and 5 output unreserved
    gate.finish({'input_tokens': 50, 'output_tokens': 5})
    assert gate.begin()
    gate.finish({'input_tokens': 100, 'output_tokens': 10})
    try:
        gate.begin()
    except experiment.RunParked:
        pass
    else:
        raise AssertionError('exhausted room must park')
    assert gate.reason == 'token_reservation_limit'


def test_unknown_usage_fails_closed():
    gate = experiment.Gate(200, 20, 60, reserve_input=100, reserve_output=10)
    assert gate.begin()
    gate.finish(None)
    assert gate.reason == 'unknown_provider_usage'
    try:
        gate.begin()
    except experiment.RunParked:
        pass
    else:
        raise AssertionError('unknown usage must park')


def test_walltime_holds_without_inference():
    gate = experiment.Gate(200, 20, 0, reserve_input=100, reserve_output=10)
    try:
        gate.begin()
    except experiment.RunParked:
        pass
    else:
        raise AssertionError('expired room must park')
    assert gate.reason == 'walltime'


def test_proxy_routes_model_and_counts_usage():
    import json
    import threading
    import urllib.error
    import urllib.request
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from experiment_inference_proxy import Proxy
    class Upstream(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            assert self.headers['Authorization'] == 'Bearer upstream-secret'
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            assert body['model'] == 'gpt-6-luna' and body['max_tokens'] == 10
            raw = json.dumps({'usage': {'prompt_tokens': 20, 'completion_tokens': 3}, 'choices': []}).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(raw)
    upstream = ThreadingHTTPServer(('127.0.0.1', 0), Upstream)
    thread = threading.Thread(target=upstream.serve_forever, daemon=True); thread.start()
    gate = experiment.Gate(200, 20, 60, reserve_input=100, reserve_output=10)
    proxy = Proxy('http://127.0.0.1:%s/v1' % upstream.server_port, 'upstream-secret', gate)
    def call(path, model, token):
        request = urllib.request.Request(proxy.url + path, data=json.dumps({'model':model}).encode(),
                                         headers={'Authorization':'Bearer ' + token, 'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request) as response: return response.status
        except urllib.error.HTTPError as exc: return exc.code
    try:
        assert call('/other', 'gpt-6-luna', proxy.token) == 403
        assert call('/chat/completions', 'other-model', proxy.token) == 400
        assert call('/chat/completions', 'gpt-6-luna', 'wrong') == 403
        assert not gate.calls
        assert call('/chat/completions', 'gpt-6-luna', proxy.token) == 200
        assert gate.used_input == 20 and gate.used_output == 3
        assert gate.calls[0]['source'] == 'application'
    finally:
        proxy.close(); upstream.shutdown(); upstream.server_close(); thread.join()


def test_interrupted_reconciliation_reserves_full_cap_and_resume_validates(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    monkeypatch.setattr(experiment.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout=''))
    for arm in experiment.ARMS:
        room = tmp_path / arm / 'room'; room.mkdir(parents=True)
        (room / '.office.json').write_text(json.dumps({'project':{'id':arm,'paused_at':'now','usage':{'input_tokens':7,'output_tokens':2}},'runs':{}}))
        refs = room / 'references'; refs.mkdir()
        for name in ('abstractcore-readme.md', 'abstracttui-readme.md'): (refs/name).write_text(name)
        (tmp_path / (arm + '-progress.json')).write_text(json.dumps({'input_tokens':8,'output_tokens':2,'in_flight':0}))
    result = experiment.reconcile_interrupted(tmp_path, 100, 20)
    assert result['team']['input_tokens'] == 100
    assert result['team']['accounting_basis'] == 'full_prior_budget_reserved_usage_unknown'
    _, prior, phase = experiment.read_resume_receipts(tmp_path)
    assert phase == 2 and prior['team']['input_tokens'] == 100
    gate = experiment.Gate(200, 40, 60, reserve_input=100, reserve_output=10, used_input=100, used_output=20)
    assert gate.begin()
    gate.finish({'input_tokens':50,'output_tokens':5})
    assert gate.used_input == 150 and gate.used_output == 25


def test_interrupted_reconciliation_refuses_active_room(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    monkeypatch.setattr(experiment.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout=''))
    for arm in experiment.ARMS:
        room=tmp_path/arm/'room'; room.mkdir(parents=True)
        (room/'.office.json').write_text(json.dumps({'project':{'id':arm,'paused_at':'now'},'runs':{'x':{'status':'running'}}}))
    try:
        experiment.reconcile_interrupted(tmp_path, 100, 20)
    except ValueError:
        pass
    else:
        raise AssertionError('running room must be rejected')
    assert not list(tmp_path.glob('*-summary.json'))


def test_phase_setup_preserves_traces_and_updates_each_parked_history():
    import copy
    from types import SimpleNamespace
    original = [{'kind':'tool_call','arguments':{'url':'old-history'}}]
    room = SimpleNamespace(runs={
        'a':{'status':'parked','trace':copy.deepcopy(original),'continuation':{'history':[{'role':'user','content':'old'}]}},
        'b':{'status':'parked','trace':copy.deepcopy(original),'continuation':{'history':[{'role':'assistant','content':'old'}]}},
        'c':{'status':'completed','trace':copy.deepcopy(original)}}, _save=lambda:None)
    assert experiment.inject_phase_context(room, 2) == 2
    assert room.runs['a']['trace'] == original and room.runs['b']['trace'] == original
    for name in ('a','b'):
        msg = room.runs[name]['continuation']['history'][-1]
        assert msg['role'] == 'user' and 'phase-0002-preflight.py' in msg['content']
        assert 'old endpoint/key' in msg['content'] and 'terminal_actions' in msg['content']
        assert 'run_check(command=' in msg['content'] and 'execute_command' not in msg['content']
        assert 'Theo delegates' in msg['content']
    assert room.runs['a']['continuation']['history'][-1] == room.runs['b']['continuation']['history'][-1]


def test_setup_audit_ignores_previously_acknowledged_board_signature():
    import threading
    class Room:
        lock = threading.RLock()
        agents = {'Theo':{'busy':False}}
        runs = {}
        project = {'delivery_audit_signature':'unchanged'}
        def held(self): return False
        def _start(self, agent, prompt, kind, extra):
            assert agent is self.agents['Theo'] and kind == 'audit'
            assert 'phase-0002-preflight.py' in prompt
            assert extra == {'phase_setup_audit':2}
            return {'id':'fresh-audit'}
    assert experiment.start_phase_audit(Room(), 2) == 'fresh-audit'


def test_resume_only_selected_arm_uses_its_latest_receipt(tmp_path):
    import json
    for arm in experiment.ARMS:
        room = tmp_path/arm/'room'; room.mkdir(parents=True)
        (room/'.office.json').write_text(json.dumps({'project':{'id':arm,'paused_at':'now','usage':{}},'runs':{}}))
        refs=room/'references'; refs.mkdir()
        for name in ('abstractcore-readme.md','abstracttui-readme.md'): (refs/name).write_text(name)
        (tmp_path/(arm+'-summary.json')).write_text(json.dumps({'room_id':arm,'calls':[], 'input_tokens':0,'output_tokens':0}))
    phase=tmp_path/'phases/phase-0002'; phase.mkdir(parents=True)
    (phase/'phase-start.json').write_text(json.dumps({'rooms':{'baseline':'baseline','team':'team'}}))
    (phase/'team-summary.json').write_text(json.dumps({'room_id':'team','calls':[], 'input_tokens':0,'output_tokens':0}))
    # Baseline has no phase 2 receipt; do not consult it for a team-only resume.
    dirs, prior, number = experiment.read_resume_receipts(tmp_path, ['team'])
    assert number == 3 and list(prior) == ['team'] and dirs['team'] == phase
    try: experiment.read_resume_receipts(tmp_path, ['baseline'])
    except ValueError: pass
    else: raise AssertionError('incomplete selected phase must not be skipped')


def test_phase_reset_preserves_manager_history_and_worker_parked():
    import copy
    from types import SimpleNamespace
    manager={'id':'m','agent':'Theo','kind':'audit','status':'parked',
             'trace':[{'kind':'request','text':'old'}], 'continuation':{'history':[{'role':'user','content':'old'}]}}
    worker={'id':'w','agent':'Linus','kind':'task','status':'parked',
            'trace':[{'kind':'request','text':'work'}], 'continuation':{'history':[{'role':'user','content':'work'}]}}
    before=copy.deepcopy((manager,worker)); office=SimpleNamespace(runs={'m':manager,'w':worker},_save=lambda:None)
    assert experiment.supersede_parked_manager_audits(office,3) == ['m']
    assert manager['status'] == 'stopped' and manager['trace'] == before[0]['trace']
    assert manager['continuation'] == before[0]['continuation']
    assert manager['phase_intervention']['phase'] == 3
    assert worker == before[1]


def test_independent_evidence_is_allowlisted_and_phase_setup_points_to_it():
    import json
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        original_root=experiment.ROOT
        try:
            experiment.ROOT=Path(tmp); directory=Path(tmp)/'test-results'; directory.mkdir()
            receipt=directory/'receipt.json'; secret='never-save-this-secret'
            receipt.write_text(json.dumps({'room_id':'r','task_id':3,'secret':secret,'note':secret,'prompt_sha256':experiment.ORACLE_PROMPT_SHA256,'published_command':'cargo run --manifest-path tui/Cargo.toml','artifact_hashes':{'src/engine.py':'b'*64,secret:secret},
                'published_program_identity':'a'*64, 'preparation_override':{'build_command':'cargo build --manifest-path tui/Cargo.toml','differs_from_published':True,'environment_injected':['OPENAI_BASE_URL','OPENAI_API_KEY','HARNESS_MODEL',secret]},
                'attempts':[{'initial_tab':True,'exit_code':0,'expected_screen_assertion_passed':True,'usage_settled':True,'application_calls_before':0,'application_calls_after':1,'observations_before':0,'observations_after':1,'terminal_steps':[{'action':name,'passed':name!='wait_exit'} for name in experiment.ORACLE_TABBED_ACTIONS],'screen':secret}],
                'application_calls':[{'secret':secret,'source':'application','usage_known':True,'failed':False}],'proxy_observations':[{'request_prompt_matches':True,'response_contains_expected':True,'content':secret}], 'usage_complete':True,'provider_screen_exit_correlated':False}))
            result=experiment.sanitized_qa_evidence(receipt,'r'); note=experiment.qa_interpretation(result)
            assert secret not in json.dumps(result) + note
            assert result['attempts'][0]['matching_prompt_and_response'] and not result['complete_oracle_pass']
            assert 'initial-Tab' in note and 'exited 0' in note and 'not a full pass' in note
            assert 'wait for the Coding harness screen' in note and 'Tab then Enter' in note and 'does not inherit' in note
            assert result['artifact_hashes'] == {'src/engine.py':'b'*64} and result['source_receipt_sha256']
            setup=experiment.phase_setup_message(5,'team','references/phase-0005-independent-qa.md')
            assert 'references/phase-0005-independent-qa.md' in setup
        finally: experiment.ROOT=original_root


def test_phase6_diagnostic_reuses_task_and_increment_does_not_complete_product():
    message=experiment.phase_setup_message(6,'team')
    assert 'existing implementation owner' in message and 'existing task' in message
    assert 'no separate probe task or document' in message
    assert 'relevant environment change or an unresolved environment blocker' in message
    assert 'an accepted increment is not completion of the whole product' in message
    assert 'preserving their diagnostic evidence' in message
    assert 'First milestone:' not in message


def test_phase9_mentions_generic_per_run_environment_configuration():
    message=experiment.phase_setup_message(9,'team')
    assert 'run_program supports per-run environment_variables' in message
    assert 'without embedding configuration values' in message
    assert 'OPENAI_API_KEY' not in message


def test_manager_instruction_only_in_fresh_audit_and_receipt_is_hash_only():
    import hashlib
    import tempfile
    import threading
    from pathlib import Path
    from types import SimpleNamespace
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'instruction.txt'; path.write_text('Ask a specialist for source-level evidence.')
        instruction, metadata=experiment.read_manager_instruction(path)
        assert metadata['sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
        assert metadata['path']==str(path.resolve()) and instruction not in str(metadata)
        class Room:
            lock=threading.RLock();agents={'Theo':{'busy':False}};runs={}
            def held(self): return False
            def _start(self, agent, prompt, kind, extra):
                assert instruction in prompt and 'assisted intervention' in prompt
                return {'id':'audit'}
        assert experiment.start_phase_audit(Room(),11,'team',None,instruction)=='audit'
        saved={'id':'w','status':'parked','trace':[], 'continuation':{'history':[]}}
        office=SimpleNamespace(runs={'w':saved},_save=lambda:None)
        experiment.inject_phase_context(office,11,'team')
        assert instruction not in str(saved['continuation']['history'])
        path.write_text('x'*8193)
        try: experiment.read_manager_instruction(path)
        except ValueError: pass
        else: raise AssertionError('oversized instruction must fail')
