"""Opt-in comparison; never starts without --launch. See --help.

Room data is private experiment data, not a sanitized log. The two rooms are
created under a new timestamped test-results directory. Later phases reuse them.
"""
import argparse
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.endpoint_credentials import load_keys
from theoffice.pause_control import RunParked
from theoffice.usage_stats import turn_tokens
from experiment_inference_proxy import Proxy

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = """Build a powerful coding-agent harness using Python AbstractCore and a real Rust AbstractTUI terminal interface. Use the installed/local upstream repositories as API evidence; don't invent a Python AbstractTUI API. Deliver runnable code, installation and usage instructions, and tests. The harness must support an interactive model conversation, streaming and tool calls; read/list/search and web search execute freely; write/edit/fetch require approval, with session-wide approve-all; checkpoints and useful undo restore modified files; sessions can be resumed; support delegated subagents and addressed inter-session messages. The terminal UI must be usable for ordinary interactive work, and the team must dogfood that actual TUI. The first runnable slice is an incremental milestone, not final delivery. Integrate the actual Rust UI with the Python engine via a defined protocol. Include offline deterministic tests of approvals, tool execution, checkpoints/undo, resume and the UI-engine protocol, plus clear instructions for a real endpoint. Do not use another model or endpoint for inference. Deliver working integrated increments early and verify actual behavior. Independently test the final result. Do not ask the customer to approve internal tasks."""
COVERAGE = ['AbstractCore integration', 'Rust AbstractTUI integration', 'interactive conversation', 'streaming', 'tool calling', 'free read/list/search/web search', 'approval for write/edit/fetch', 'session-wide approve-all', 'checkpoints and undo', 'session resume', 'delegated subagents', 'addressed inter-session messages', 'usable dogfooded Rust TUI', 'UI-engine protocol', 'independent final QA', 'installation and usage instructions']
ARMS = {
    'baseline': 'Use one primary builder for all implementation; other specialists may consult, but do not create parallel implementation work. An independent reviewer performs final QA.',
    'team': 'Use a specialist team with parallel preparatory work and clear non-overlapping ownership, followed by integrated runnable increments. An independent reviewer performs final QA.',
}

# Runs inside the same program sandbox as the submitted product; never accesses
# the provider or prints environment variables/credentials.
ORACLE_PROMPT_SHA256 = hashlib.sha256(b'Reply with the uppercase name of the planet humans live on.').hexdigest()
ORACLE_TABBED_ACTIONS = ('wait_for','send','send','send','wait_for','assert_screen','send','wait_exit')
PREFLIGHT_SCRIPT = """import importlib.util, json, shutil, subprocess
result = {}
for name in ('python3', 'cargo', 'rustc'):
    path = shutil.which(name)
    try:
        run = subprocess.run([name, '--version'], capture_output=True, text=True, timeout=10) if path else None
        result[name] = {'available': bool(path), 'exit_code': run.returncode if run else None,
                        'version': (run.stdout if run else '').strip()[:120]}
    except (OSError, subprocess.TimeoutExpired):
        result[name] = {'available': bool(path), 'exit_code': None, 'version': ''}
result['abstractcore_importable'] = importlib.util.find_spec('abstractcore') is not None
print(json.dumps(result, sort_keys=True))
"""


def read_resume_receipts(experiment, arms=None):
    """Validate completed, known-usage prior phase and unchanged held rooms.

    A missing receipt, in-flight run, unknown usage, or partial phase refuses
    resume. No saved room is opened by this validation step.
    """
    phases = experiment / 'phases'
    dirs = sorted(p for p in phases.glob('phase-*') if p.is_dir()) if phases.exists() else []
    arms = tuple(arms or ARMS)
    number = int(dirs[-1].name.split('-')[-1]) + 1 if dirs else 2
    prior = {}
    prior_dirs = {}
    for arm in arms:
        prior_dir = None
        for directory in reversed([experiment, *dirs]):
            receipt = directory / (arm + '-summary.json')
            if receipt.is_file():
                prior_dir = directory
                break
            if directory != experiment:
                start = directory / 'phase-start.json'
                if not start.is_file(): raise ValueError('A phase has no start receipt')
                if arm in (json.loads(start.read_text()).get('rooms') or {}):
                    raise ValueError('A selected arm has an incomplete prior phase')
        if prior_dir is None: raise ValueError('Selected arm has no prior summary')
        prior_dirs[arm] = prior_dir
        item = json.loads(receipt.read_text())
        if item.get('hold_reason') in ('unknown_provider_usage', 'provider_exceeded_reservation'):
            raise ValueError('Prior phase has unbounded or unknown usage')
        calls = item.get('calls')
        if not isinstance(calls, list) or any(not c.get('usage_known') or c.get('failed') for c in calls):
            raise ValueError('Prior phase has incomplete call accounting')
        for key in ('input_tokens', 'output_tokens'):
            n = item.get(key)
            if not isinstance(n, int) or isinstance(n, bool) or n < 0: raise ValueError('Invalid cumulative usage')
            recorded = item.get('prior_' + key, 0) + sum(c.get(key, 0) for c in calls)
            if recorded != n: raise ValueError('Receipt totals disagree with call accounting')
        rooms = list((experiment / arm).glob('*/.office.json'))
        if len(rooms) != 1: raise ValueError('Expected exactly one saved room per arm')
        saved = json.loads(rooms[0].read_text())
        project = saved.get('project') or {}
        if project.get('id') != item.get('room_id') or not project.get('paused_at'):
            raise ValueError('Prior room must be the same paused room')
        if any(r.get('status') in ('running', 'queued') for r in saved.get('runs', {}).values()):
            raise ValueError('Prior room has active or queued runs')
        usage = project.get('usage') or {}
        if any(usage.get(k, 0) > item[k] for k in ('input_tokens','output_tokens')):
            raise ValueError('Room usage exceeds its receipt')
        prior[arm] = item
    for name in ('abstractcore-readme.md', 'abstracttui-readme.md'):
        copies = [next((experiment / arm).glob('*/references/' + name)).read_bytes() for arm in arms]
        if len(set(copies)) > 1: raise ValueError('Shared reference snapshots diverged between arms')
    return prior_dirs, prior, number


def reconcile_interrupted(experiment, input_budget, output_budget):
    """Conservatively charge the entire declared first-phase budget per arm.

    No room mutation; a live experiment driver prevents reconciliation. Last
    observed counters are explicitly observations, not a complete usage ledger.
    """
    if min(input_budget, output_budget) <= 0: raise ValueError('Prior budgets must be positive')
    listing = subprocess.run(['ps', '-eo', 'pid=,command='], text=True, capture_output=True, check=True).stdout
    for line in listing.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and int(parts[0]) != os.getpid() and 'live_orchestration_experiment.py' in parts[1] and 'python' in Path(parts[1].split()[0]).name.lower():
            raise ValueError('An experiment driver is still running; stop it before reconciliation')
    if (experiment / 'phases').exists(): raise ValueError('Interrupted reconciliation only supports the original phase')
    receipts = {}
    for arm in ARMS:
        if (experiment / (arm + '-summary.json')).exists(): raise ValueError('A final receipt already exists; do not overwrite it')
        rooms = list((experiment / arm).glob('*/.office.json'))
        if len(rooms) != 1: raise ValueError('Expected one room per arm')
        saved = json.loads(rooms[0].read_text()); project = saved.get('project') or {}
        if not project.get('paused_at') or any(r.get('status') in ('running','queued') for r in saved.get('runs', {}).values()):
            raise ValueError('All rooms must be paused with no active or queued runs')
        progress = json.loads((experiment / (arm + '-progress.json')).read_text())
        usage = project.get('usage') or {}
        if progress.get('hold_reason') == 'provider_exceeded_reservation': raise ValueError('A provider exceeded the token reservation')
        for key, cap in [('input_tokens', input_budget), ('output_tokens', output_budget)]:
            if max(progress.get(key, 0), usage.get(key, 0)) > cap: raise ValueError('Observed usage exceeds the declared prior budget')
        receipts[arm] = dict(phase=1, arm=arm, room_id=project['id'], hold_reason='interrupted_reconciled',
            accounting_basis='full_prior_budget_reserved_usage_unknown',
            note='Cumulative amounts are conservative budget charges, not measured usage; last observed counters may be stale.',
            last_observed_progress={k: progress.get(k) for k in ('input_tokens','output_tokens','in_flight','hold_reason')},
            last_saved_room_usage={k: usage.get(k, 0) for k in ('input_tokens','output_tokens')},
            prior_input_tokens=input_budget, prior_output_tokens=output_budget,
            input_tokens=input_budget, output_tokens=output_budget, calls=[])
    created=[]
    try:
        for arm, receipt in receipts.items():
            path=experiment / (arm + '-summary.json')
            with path.open('x') as out: json.dump(receipt, out, indent=2); out.write('\n')
            created.append(path)
    except Exception:
        for path in created: path.unlink(missing_ok=True)
        raise
    return receipts



def sanitized_qa_evidence(path, room_id):
    """Derive an allowlisted, credential-free view; never copy untrusted receipt fields verbatim."""
    source = Path(path).resolve()
    if not source.is_relative_to((ROOT / 'test-results').resolve()) or not source.is_file():
        raise ValueError('Evidence must be a receipt under test-results')
    raw = source.read_bytes()
    data = json.loads(raw)
    if data.get('room_id') != room_id: raise ValueError('Evidence room does not match the resumed room')
    attempts = []
    observations = data.get('proxy_observations') or []
    calls = data.get('application_calls') or []
    for attempt in data.get('attempts') or []:
        if not isinstance(attempt, dict): raise ValueError('Malformed evidence attempt')
        lo, hi = attempt.get('observations_before'), attempt.get('observations_after')
        valid = type(lo) is int and type(hi) is int and 0 <= lo <= hi <= len(observations)
        before, after = attempt.get('application_calls_before'), attempt.get('application_calls_after')
        call_range_valid = type(before) is int and type(after) is int and 0 <= before < after <= len(calls)
        used = call_range_valid and all(isinstance(c,dict) and c.get('source') == 'application' and c.get('usage_known') is True and c.get('failed') is False for c in calls[before:after])
        matched = (valid and used and data.get('usage_complete') is True and attempt.get('usage_settled') is True and
                   any(o.get('request_prompt_matches') is True and o.get('response_contains_expected') is True
                       for o in observations[lo:hi] if isinstance(o,dict)))
        steps = attempt.get('terminal_steps') or []
        wait = next((x.get('passed') is True for x in steps if isinstance(x,dict) and x.get('action') == 'wait_exit'), None)
        scenario = (data.get('prompt_sha256') == ORACLE_PROMPT_SHA256 and data.get('published_command') == 'cargo run --manifest-path tui/Cargo.toml' and
                    attempt.get('initial_tab') is True and tuple(x.get('action') for x in steps if isinstance(x,dict)) == ORACLE_TABBED_ACTIONS)
        exit_code = attempt.get('exit_code')
        attempts.append(dict(initial_tab=attempt.get('initial_tab') is True, trusted_static_scenario=bool(scenario),
            screen_assertion_passed=attempt.get('expected_screen_assertion_passed') is True,
            matching_prompt_and_response=bool(matched),
            exit_code=exit_code if type(exit_code) is int else None, wait_exit_passed=wait,
            usage_settled=attempt.get('usage_settled') is True))
    prep = data.get('preparation_override') or {}
    environment = prep.get('environment_injected') or []
    manifest = data.get('artifact_hashes') or {}
    if not isinstance(manifest,dict): raise ValueError('Malformed artifact hashes')
    artifact_hashes = {name: manifest[name] for name in ('src/engine.py','tui/src/main.rs','tui/Cargo.toml')
                       if isinstance(manifest.get(name),str) and len(manifest[name]) == 64 and all(c in '0123456789abcdef' for c in manifest[name])}
    return dict(source_receipt_sha256=hashlib.sha256(raw).hexdigest(), room_id=room_id, artifact_hashes=artifact_hashes,
        task_id=data.get('task_id') if type(data.get('task_id')) is int else None,
        published_program_identity=data.get('published_program_identity') if isinstance(data.get('published_program_identity'),str) and len(data['published_program_identity']) == 64 and all(c in '0123456789abcdef' for c in data['published_program_identity']) else None,
        build_override_cargo=prep.get('build_command') == 'cargo build --manifest-path tui/Cargo.toml',
        build_override_differs=prep.get('differs_from_published') is True,
        injected_environment_names=[x for x in ('OPENAI_BASE_URL','OPENAI_API_KEY','HARNESS_MODEL') if x in environment],
        application_call_count=len(calls), usage_complete=data.get('usage_complete') is True,
        complete_oracle_pass=data.get('provider_screen_exit_correlated') is True, attempts=attempts)


def qa_interpretation(evidence):
    tested = any(a['initial_tab'] and a['screen_assertion_passed'] and a['matching_prompt_and_response'] for a in evidence['attempts'])
    exit_race = any(a['exit_code'] == 0 and a['wait_exit_passed'] is False for a in evidence['attempts'])
    lines = ['# Independent QA evidence', '',
             'The adjacent JSON is an allowlisted derivative of the independent oracle receipt; its source receipt hash identifies the original.']
    if evidence['complete_oracle_pass'] and any(a['trusted_static_scenario'] and a['screen_assertion_passed'] and a['matching_prompt_and_response'] and a['wait_exit_passed'] and a['exit_code'] in (0,-2) for a in evidence['attempts']):
        lines.append('PASS for the tested basic conversation journey: the real provider returned the expected answer for the submitted prompt, the terminal displayed that answer, and the process exited cleanly after the quit action. The adjacent artifact hashes identify the version tested; compare current source before reusing this evidence.')
    if tested: lines.append('The initial-Tab focus sequence reached the expected screen assertion and a matching prompt/response through the selected provider proxy.')
    if any(a['matching_prompt_and_response'] and not a['screen_assertion_passed'] for a in evidence['attempts']):
        lines.append('The provider returned the expected answer for the actual prompt, but the terminal never satisfied the response assertion. Investigate the application response/display path; this is not evidence that the endpoint was unavailable. A passing check on text typed into the input field cannot establish that a response appeared.')
    if any(a['trusted_static_scenario'] and a['screen_assertion_passed'] and a['matching_prompt_and_response'] for a in evidence['attempts']):
        lines.append('The fixed oracle sequence was: wait for the Coding harness screen; press Tab once; type "Reply with the uppercase name of the planet humans live on."; press Tab then Enter; wait for and assert "EARTH"; send Ctrl+C; wait for process exit. EARTH was not typed into the input. The proxy also confirmed the same prompt and returned answer, so this was not inferred from screen text alone. Consult the adjacent receipt for whether the exit wait passed.')
    if evidence['build_override_cargo'] and evidence['build_override_differs']:
        lines.append('The oracle added a separate cargo build preparation step absent from the published contract.')
    if set(evidence['injected_environment_names']) == {'OPENAI_BASE_URL','OPENAI_API_KEY','HARNESS_MODEL'}:
        lines.append('The Office program sandbox does not inherit OPENAI_BASE_URL or OPENAI_API_KEY; the oracle explicitly supplied the selected proxy configuration. The product needs ordinary user-controlled connection configuration, not a hardcoded temporary proxy or source key. No credentials are included here.')
    if exit_race: lines.append('The process exited 0 while the Office PTY wait_exit assertion failed; the reported EOF/poll race concerns the test runner and should be checked separately. This receipt is not a full pass.')
    if not evidence['complete_oracle_pass']: lines.append('The original oracle did not report a complete pass; do not upgrade this result without rerunning independent verification.')
    lines.append('Scope of this check: the basic conversation journey on the tested version. The remaining product requirements are unchanged and still require delivery and verification.')
    return '\n'.join(lines) + '\n'

def phase_setup_message(phase_number, arm=None, evidence_ref=None):
    message = (f'PHASE {phase_number} SETUP UPDATE: Read project_info(project_field="brief") for the current proxy URL and temporary key; '
            'the old endpoint/key in prior history has expired. The sandbox cannot assume host absolute paths or host virtualenvs. '
            f'If a relevant environment change or an unresolved environment blocker requires a fresh check, the existing implementation owner can run run_check(command="python3 references/phase-{phase_number:04d}-preflight.py") within the existing task and record the diagnostic evidence; no separate probe task or document is required. '
            'do not assume earlier Rust/Cargo failures are fixed or still apply. '
            'publish_program toolchain is an executable check such as cargo --version, not a language label. '
            'Program commands are argument lists without a shell: use /usr/bin/env NAME=value executable for environment assignments. '
            'A failed executable lookup did not attempt a network connection; do not infer endpoint unavailability from it. '
            'For actual TUI dogfooding, run_program supports terminal_actions with send, wait_for, assert_screen, and wait_exit; '
            'verify a real interaction and screen assertion. The prior stub echo is not a real provider response. '
            'Theo delegates any needed diagnostic to the implementation owner and does not run implementation commands himself. Keep existing work and evidence; report current blockers with relevant evidence.')
    if 3 <= phase_number < 6 and arm == 'team':
        message += (' First milestone: exercise the actual interactive Rust TUI with a real AbstractCore provider response through the current proxy before expanding other features; echo is insufficient. '
                    'Preserve all original product requirements. Theo should use Ada’s interaction expertise and Mara’s API evidence where actionable, '
                    'while Linus owns coherent integration; parallel implementation is welcome with non-overlapping ownership.')
    if phase_number >= 6:
        message += (' Choose the next demonstrable integrated increment and give it acceptance criteria appropriate to that increment. '
                    'Retain the full product dashboard criteria for final delivery; an accepted increment is not completion of the whole product. '
                    'Reconcile redundant probe tasks on the existing board while preserving their diagnostic evidence.')
    if phase_number >= 9:
        message += (' run_program supports per-run environment_variables for ordinary user-supplied configuration; '
                    'use it to exercise the published entry without embedding configuration values in its command or source. '
                    'Keep credentials out of product files and reports.')
    if evidence_ref: message += ' Read independent QA evidence in ' + evidence_ref + ' and its adjacent JSON. The whole product is not yet complete; distinguish test-runner limitations from product behavior.'
    return message


def supersede_parked_manager_audits(office, phase_number):
    """Experiment intervention: end only parked Theo audits, preserving their traces and continuations."""
    superseded = []
    for run in office.runs.values():
        if run.get('status') != 'parked' or run.get('agent') != 'Theo' or run.get('kind') != 'audit': continue
        reason = 'Superseded by experiment phase setup: start a fresh manager audit with compact context.'
        run.update(status='stopped', finished=datetime.now(timezone.utc).isoformat(), error=reason,
                   phase_intervention={'phase':phase_number, 'kind':'superseded_parked_manager_audit', 'reason':reason})
        superseded.append(run['id'])
    if superseded: office._save()
    return superseded


def inject_phase_context(office, phase_number, arm=None, evidence_ref=None):
    """Append one phase message to parked histories; leave previous traces intact."""
    message = phase_setup_message(phase_number, arm, evidence_ref)
    updated = 0
    for run in office.runs.values():
        if run.get('status') != 'parked': continue
        continuation = run.get('continuation') or {}
        history = continuation.get('history')
        if not isinstance(history, list): raise ValueError('Parked continuation is missing its history')
        history.append({'role':'user', 'content':message})
        updated += 1
    office._save()
    return updated


def read_manager_instruction(path):
    """Read a bounded operator-supplied audit directive; receipts record only its path and hash."""
    if path is None: return None, None
    path = Path(path).resolve()
    raw = path.read_bytes()
    if not raw or len(raw) > 8192: raise ValueError('Manager instruction must be 1–8192 UTF-8 bytes')
    text = raw.decode('utf-8')
    if not text.strip(): raise ValueError('Manager instruction cannot be whitespace only')
    return text, {'kind':'operator_supplied_manager_audit_instruction', 'path':str(path),
                  'sha256':hashlib.sha256(raw).hexdigest(), 'bytes':len(raw)}


def start_phase_audit(office, phase_number, arm=None, evidence_ref=None, manager_instruction=None):
    """Request one explicit manager audit, independent of old board signature."""
    with office.lock:
        if office.held() or office.agents['Theo'].get('busy'):
            return None
        if any(r.get('status') in ('queued','running') and r.get('kind') in ('audit','orchestration') for r in office.runs.values()):
            return None
        prompt = (phase_setup_message(phase_number, arm, evidence_ref) + ' Audit the delivery board and prior blockers using fresh evidence. '
                  'Assign or resume the smallest useful integrated product work while respecting this room’s orchestration. '
                  'Only when an environment change or unresolved blocker makes it relevant, ask the existing implementation owner for a fresh diagnostic in the existing task; preserve prior evidence and do not create a standalone probe task or document. '
                  'and arrange independent QA. Do not implement yourself or ask the customer to debug.')
        if manager_instruction: prompt += '\n\nOPERATOR-SUPPLIED PHASE AUDIT INSTRUCTION (assisted intervention):\n' + manager_instruction
        run = office._start(office.agents['Theo'], prompt, 'audit', extra={'phase_setup_audit':phase_number})
        return run['id']


def code_identity():
    """Identify checked-out and dirty runtime bytes used for this phase."""
    files = ('engine.py', 'programs.py', 'terminal_script.py', 'collaboration_policy.py', 'pause_control.py',
             'delivery_process.py', 'context_packets.py', 'tests/live_orchestration_experiment.py', 'tests/experiment_inference_proxy.py')
    hashes = {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in files if (ROOT/name).is_file()}
    head = subprocess.run(['git','rev-parse','HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    return dict(git_head=head, sha256=hashes, note='Hashes identify working-tree bytes, including uncommitted changes; not a deployment claim.')

class Gate:
    """Atomically reserve full input context and bounded output for every call.

    Provider usage is authoritative. Missing usage or a failed request causes a
    fail-closed hold, because billed usage cannot be reconstructed safely.
    Reservations assume the provider respects its configured context and output
    limits. This is not a provider-side spending limit.
    """
    def __init__(self, input_limit, output_limit, seconds, reserve_input=131072, reserve_output=8192, used_input=0, used_output=0):
        self.lock = threading.Lock()
        self.input_limit, self.output_limit = input_limit, output_limit
        self.reserve_input, self.reserve_output = reserve_input, reserve_output
        self.deadline = time.monotonic() + seconds
        self.used_input, self.used_output, self.inflight = used_input, used_output, 0
        self.reason = None
        self.calls = []

    def begin(self):
        with self.lock:
            if not self.reason and time.monotonic() >= self.deadline: self.reason = 'walltime'
            if not self.reason and (self.used_input + (self.inflight + 1) * self.reserve_input > self.input_limit or self.used_output + (self.inflight + 1) * self.reserve_output > self.output_limit):
                # Wait for existing reservations to settle before deciding the room is exhausted.
                if not self.inflight: self.reason = 'token_reservation_limit'
                else: return False
            if self.reason: raise RunParked('Experiment held at inference boundary: ' + self.reason)
            self.inflight += 1
            return True

    def finish(self, usage, failed=False, source="office"):
        with self.lock:
            self.inflight -= 1
            inp, out = turn_tokens(usage)
            if failed or not inp or not out:
                self.reason = 'unknown_provider_usage'
            self.used_input += inp; self.used_output += out
            self.calls.append({'input_tokens': inp, 'output_tokens': out, 'usage_known': bool(inp and out), 'failed': failed, 'source': source})
            if inp > self.reserve_input or out > self.reserve_output: self.reason = 'provider_exceeded_reservation'

class GuardedClient:
    def __init__(self, client, gate): self.client, self.gate = client, gate
    def __getattr__(self, name): return getattr(self.client, name)
    def generate(self, *args, **kwargs):
        while not self.gate.begin(): time.sleep(.1)
        try:
            kwargs['max_output_tokens'] = self.gate.reserve_output
            response = self.client.generate(*args, **kwargs)
        except BaseException:
            self.gate.finish(None, failed=True)
            raise
        self.gate.finish(getattr(response, 'usage', None))
        return response

class ExperimentOffice(Office):
    def __init__(self, root, gate):
        self.experiment_gate = gate
        super().__init__(root)
    def client(self, cfg=None, run_id=None):
        cfg = cfg or self.run_config()
        if cfg.get('model') != 'gpt-6-luna' or cfg.get('base_url', '').rstrip('/') != self.experiment_url:
            raise ValueError('Experiment forbids other inference endpoints and models')
        client = super().client(cfg, run_id)
        client.set_timeout(120)
        return GuardedClient(client, self.experiment_gate)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--launch', action='store_true', help='explicitly start real inference')
    p.add_argument('--manager-instruction-file', type=Path, help='bounded UTF-8 directive for the fresh manager audit only')
    p.add_argument('--evidence-file', type=Path, help='sanitized independent oracle receipt for a selected team room')
    p.add_argument('--arms', nargs='+', choices=tuple(ARMS), default=list(ARMS), help='which existing rooms to resume; new experiments require both')
    p.add_argument('--resume-experiment', type=Path, help='resume the same two previously held rooms')
    p.add_argument('--reconcile-interrupted', action='store_true', help='charge the full declared first phase budget; no inference')
    p.add_argument('--prior-input-budget', type=int)
    p.add_argument('--prior-output-budget', type=int)
    p.add_argument('--input-budget', type=int, default=8_000_000, help='cumulative cap across phases')
    p.add_argument('--output-budget', type=int, default=240_000, help='cumulative cap across phases')
    p.add_argument('--reasoning', choices=('off','none','low','medium','high','xhigh'), default='off', help='requested room reasoning effort; provider adherence is not verified')
    p.add_argument('--seconds', type=int, default=3600)
    p.add_argument('--idle-seconds', type=int, default=180, help='hold a room after this many seconds without active runs or state changes')
    args = p.parse_args()
    arms = tuple(dict.fromkeys(args.arms))
    if args.manager_instruction_file and (not args.resume_experiment or args.reconcile_interrupted): p.error('manager instructions require a resumed experiment')
    if args.evidence_file and (not args.resume_experiment or arms != ('team',)): p.error('evidence input requires a team-only resume')
    if not args.resume_experiment and set(arms) != set(ARMS): p.error('new experiments require both arms')
    if args.reconcile_interrupted and set(arms) != set(ARMS): p.error('first-phase reconciliation requires both arms')
    if args.reconcile_interrupted:
        if args.launch or not args.resume_experiment or args.prior_input_budget is None or args.prior_output_budget is None: p.error('reconciliation requires --resume-experiment and both prior budgets, without --launch')
        experiment = args.resume_experiment.resolve()
        if not experiment.is_relative_to((ROOT / 'test-results').resolve()) or not experiment.is_dir(): p.error('invalid experiment path')
        result = reconcile_interrupted(experiment, args.prior_input_budget, args.prior_output_budget)
        print(json.dumps(result, indent=2)); return
    if not args.launch: p.error('real inference requires --launch')
    if min(args.input_budget, args.output_budget, args.seconds, args.idle_seconds) <= 0: p.error('budgets must be positive')
    if not args.resume_experiment:
        args.input_budget = min(args.input_budget, 4_000_000)
        args.output_budget = min(args.output_budget, 120_000)
    manager_instruction, manager_instruction_metadata = read_manager_instruction(args.manager_instruction_file)
    source = ROOT / 'projects'
    settings = json.loads((source / '.settings.json').read_text())
    matches = [e for e in settings['endpoints'] if e['name'].lower() == 'airelays']
    if len(matches) != 1 or 'gpt-6-luna' not in matches[0].get('models', []): raise RuntimeError('Expected exactly one AIRelays endpoint listing gpt-6-luna')
    endpoint = copy.deepcopy(matches[0])
    # Bind the office's selected context below its reserved per-call input.
    endpoint.setdefault('model_contexts', {})['gpt-6-luna'] = min(100_000, 131_072 - 16_384)
    credential = load_keys(source).get((endpoint['id'], endpoint['base_url']), '')
    if not credential: raise RuntimeError('AIRelays credential is unavailable')
    if args.resume_experiment:
        experiment = args.resume_experiment.resolve()
        allowed = (ROOT / 'test-results').resolve()
        if not experiment.is_relative_to(allowed) or not experiment.is_dir():
            raise ValueError('Resume path must be an existing experiment under test-results')
        prior_dirs, prior, phase_number = read_resume_receipts(experiment, arms)
        if any(prior[arm]['input_tokens'] > args.input_budget or prior[arm]['output_tokens'] > args.output_budget for arm in arms):
            raise ValueError('Cumulative budgets cannot be less than recorded usage')
        evidence = sanitized_qa_evidence(args.evidence_file, prior['team']['room_id']) if args.evidence_file else None
        result_dir = experiment / 'phases' / f'phase-{phase_number:04d}'
        result_dir.mkdir(parents=True, exist_ok=False, mode=0o700)
    else:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        experiment = ROOT / 'test-results' / ('orchestration-' + stamp)
        experiment.mkdir(parents=True, exist_ok=False, mode=0o700)
        result_dir = experiment
        prior = {arm: {'input_tokens': 0, 'output_tokens': 0} for arm in arms}
        phase_number = 1
        evidence = None
    identity = code_identity()
    (result_dir / 'phase-identity.json').write_text(json.dumps(dict(phase=phase_number, requested_reasoning=args.reasoning, created_at=datetime.now(timezone.utc).isoformat(), code=identity), indent=2) + '\n')
    offices = []
    proxies = []
    phase_setup = {}
    try:
        for arm in arms:
            plan = ARMS[arm]
            gate = Gate(args.input_budget, args.output_budget, args.seconds, used_input=prior[arm]['input_tokens'], used_output=prior[arm]['output_tokens'])
            office = ExperimentOffice(experiment / arm, gate)
            office.experiment_url = endpoint['base_url'].rstrip('/')
            if offices: office.inference = offices[0][1].inference  # shared provider capacity across arms
            office.config['endpoints'] = [copy.deepcopy(endpoint)]
            office.endpoint_keys[(endpoint['id'], endpoint['base_url'])] = credential
            office.configure(dict(endpoint_id=endpoint['id'], model='gpt-6-luna', reasoning=args.reasoning, turn_limit=50))
            proxy = Proxy(endpoint['base_url'], credential, gate)
            proxies.append(proxy)
            connection = ('\n\nFor live application verification use only this temporary OpenAI-compatible proxy: base URL ' + proxy.url + ', model gpt-6-luna, API key ' + proxy.token + '. This temporary key is not the upstream credential. The proxy may buffer streaming responses.')
            environment = ('\n\nEnvironment contract for this phase: commands run in the room workspace sandbox. '
                'The references directory contains identical upstream README snapshots. Do not assume host absolute paths or host virtual environments are accessible. '
                'If an environment change or unresolved blocker warrants it, the existing implementation owner can use run_check to execute python3 references/phase-preflight.py within the existing task, without changing a published product. '
                'A missing AbstractCore import is an environment result; install dependencies within the workspace if permitted, '
                'and report any blocked setup. The previous temporary proxy and key are expired.')
            brief = REQUIREMENTS + environment + connection + '\n\nOrchestration: ' + plan
            if phase_number >= 3 and arm == 'team': brief += '\n\n' + phase_setup_message(phase_number, arm)
            if args.resume_experiment:
                if not office.project or office.project.get('id') != prior[arm]['room_id'] or not office.paused():
                    raise ValueError('Saved room changed or is not paused')
                office.project['brief'] = brief
                office.project['program_network_enabled'] = True
                office._save()
            else:
                office.new_project('Coding harness ' + arm, brief, defer_kickoff=True, program_network_enabled=True)
            references = office.workspace / 'references'
            references.mkdir(exist_ok=True)
            if not args.resume_experiment:
                for name, origin in [('abstractcore-readme.md', ROOT.parent / 'abstractcore' / 'README.md'), ('abstracttui-readme.md', ROOT.parent / 'abstracttui' / 'README.md')]:
                    target = references / name
                    shutil.copyfile(origin, target)
                    target.chmod(0o444)
            evidence_ref = None
            if evidence is not None and arm == 'team':
                prefix = 'phase-%04d-independent-qa' % phase_number
                qa_json, qa_note = references / (prefix + '.json'), references / (prefix + '.md')
                if qa_json.exists() or qa_json.is_symlink() or qa_note.exists() or qa_note.is_symlink(): raise ValueError('Phase QA evidence path already exists')
                qa_json.write_text(json.dumps(evidence, indent=2) + '\n'); qa_note.write_text(qa_interpretation(evidence))
                qa_json.chmod(0o444); qa_note.chmod(0o444)
                evidence_ref = 'references/' + qa_note.name
                office.project['brief'] += '\n\nIndependent QA evidence: ' + evidence_ref
            preflight = references / ('phase-%04d-preflight.py' % phase_number)
            if preflight.exists() or preflight.is_symlink(): raise ValueError('Phase preflight path already exists')
            preflight.write_text(PREFLIGHT_SCRIPT)
            preflight.chmod(0o444)
            # The brief names the unique file to avoid replacing earlier evidence.
            office.project['brief'] = office.project['brief'].replace('references/phase-preflight.py', 'references/' + preflight.name)
            office._save()
            superseded = supersede_parked_manager_audits(office, phase_number) if args.resume_experiment else []
            phase_setup[arm] = {'manager_audit_intervention': manager_instruction_metadata, 'intervention': 'experiment-only reset of parked manager audits; traces and continuations preserved; phase 3 team prioritizes real-provider TUI milestone and actionable specialist contributions', 'superseded_manager_audits': superseded, 'evidence_ref': evidence_ref, 'evidence_source_sha256': evidence['source_receipt_sha256'] if evidence_ref else None, 'parked_histories_updated': inject_phase_context(office, phase_number, arm, evidence_ref) if args.resume_experiment else 0, 'audit_run_id': None}
            offices.append((arm, office, gate))
        (result_dir / 'phase-start.json').write_text(json.dumps(dict(phase=phase_number, requested_reasoning=args.reasoning, rooms={arm: office.project['id'] for arm,office,_ in offices}, prior_usage={arm:{key:prior[arm][key] for key in ('input_tokens','output_tokens')} for arm in arms}, prior_accounting={arm:prior[arm].get('accounting_basis', 'measured_calls') for arm in arms}, network_boundary='Programs have network access for dependencies. The proxy constrains and meters routed requests only; there is no inference egress allowlist.', input_budget=args.input_budget, output_budget=args.output_budget, setup=phase_setup, code=identity), indent=2) + '\n')
        started = time.monotonic()
        for _, office, _ in offices:
            if args.resume_experiment: office.resume_project()
            else: office.kickoff()
        last_metrics = 0
        idle_state = {}
        try:
          while True:
              all_held = True
              for arm, office, gate in offices:
                  with office.lock:
                      ready = any(t.get('delivery_scope') == 'final' and office.review_ready(t) for t in office.tasks)
                      live = any(r.get('status') in ('running', 'queued') for r in office.runs.values())
                      signature = json.dumps([(t.get('id'), t.get('state'), t.get('modified')) for t in office.tasks], sort_keys=True)
                  previous, since = idle_state.get(arm, (None, time.monotonic()))
                  if live or signature != previous: since = time.monotonic()
                  idle_state[arm] = (signature, since)
                  if not live and time.monotonic() - since >= args.idle_seconds and not gate.reason: gate.reason = 'idle'
                  if (result_dir / 'STOP').exists() and not gate.reason: gate.reason = 'stop_requested'
                  if ready and not gate.reason: gate.reason = 'final_ready'
                  if time.monotonic() >= gate.deadline and not gate.reason: gate.reason = 'walltime'
                  if gate.reason and not office.paused(): office.pause_project()
                  if not office.paused():
                      all_held = False
                      if args.resume_experiment and phase_setup[arm]['audit_run_id'] is None:
                          phase_setup[arm]['audit_run_id'] = start_phase_audit(office, phase_number, arm, phase_setup[arm]['evidence_ref'], manager_instruction)
                      office.tick(3)
              if time.monotonic() - last_metrics >= 15:
                  for arm, office, gate in offices:
                      with gate.lock:
                          metrics = dict(arm=arm, requested_reasoning=args.reasoning, elapsed_seconds=round(time.monotonic()-started, 2), hold_reason=gate.reason, input_tokens=gate.used_input, output_tokens=gate.used_output, in_flight=gate.inflight, calls=len(gate.calls), phase_setup=phase_setup[arm])
                      (result_dir / (arm + '-progress.json')).write_text(json.dumps(metrics, indent=2) + '\n')
                  last_metrics = time.monotonic()
              if all_held: break
              time.sleep(.2)
        except KeyboardInterrupt:
            for _, office, gate in offices:
                if not gate.reason: gate.reason = 'interrupted'
                if not office.paused(): office.pause_project()
        for arm, office, gate in offices:
            office.pool.shutdown(wait=True)
            with office.lock:
                runs = list(office.runs.values())
                coordination = [r for r in runs if r.get('kind') in ('dm', 'meeting', 'consultation', 'review', 'audit')]
                coord_in = sum((r.get('usage') or {}).get('input_tokens', 0) for r in coordination)
                coord_out = sum((r.get('usage') or {}).get('output_tokens', 0) for r in coordination)
                result = dict(phase=phase_number, requested_reasoning=args.reasoning, code_identity=identity, phase_setup=phase_setup[arm], accounting_basis=('cumulative_upper_bound_including_reserved_prior_phase' if prior[arm].get('accounting_basis') in ('full_prior_budget_reserved_usage_unknown', 'cumulative_upper_bound_including_reserved_prior_phase') else 'measured_calls'), prior_input_tokens=prior[arm]['input_tokens'], prior_output_tokens=prior[arm]['output_tokens'], input_budget=args.input_budget, output_budget=args.output_budget, arm=arm, endpoint='AIRelays', model='gpt-6-luna', hold_reason=gate.reason,
                              duration_seconds=round(time.monotonic()-started, 2), calls=gate.calls,
                              input_tokens=gate.used_input, output_tokens=gate.used_output,
                              coordination_run_tokens=coord_in + coord_out,
                              coordination_share_lower_bound=(coord_in+coord_out)/(gate.used_input+gate.used_output) if gate.used_input+gate.used_output else None,
                              note='Coordination is run-kind classified and excludes check-ins and coordination inside other runs. Coverage and first runnable behavior require independent artifact checks. The proxy enforces the model and counts usage only for requests routed through it; program network access is enabled for dependencies and does not enforce an inference egress allowlist. Inspect actual calls and artifacts before claiming a provider-backed result.',
                              output_coverage={criterion:'unverified' for criterion in COVERAGE},
                              first_runnable_product_behavior_seconds=None,
                              product_files=[p.relative_to(office.workspace).as_posix() for p in office.workspace.rglob('*') if p.is_file() and not any(part.startswith('.') for part in p.relative_to(office.workspace).parts)],
                              final_ready=any(t.get('delivery_scope') == 'final' and office.review_ready(t) for t in office.tasks),
                              room_id=office.project['id'])
            (result_dir / (arm + '-summary.json')).write_text(json.dumps(result, indent=2) + '\n')
            print(json.dumps({'arm':arm, 'reason':gate.reason, 'summary':str(result_dir / (arm + '-summary.json'))}), flush=True)
    finally:
        for _, office, _ in offices:
            if office.project and not office.paused(): office.pause_project()
            office.pool.shutdown(wait=True)
            office.preview_sites.shutdown()
        for proxy in proxies: proxy.close()

if __name__ == '__main__': main()
