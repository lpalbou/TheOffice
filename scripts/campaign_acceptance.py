"""Independent, opt-in evaluation of explicitly allowlisted experiment products.

Inspection is the default. --launch executes only the published entry, in the
existing disposable program sandbox. Scenario actions are supplied explicitly;
this utility never invents UI controls, changes a product, or creates a proxy.
"""
import argparse
import copy
import fcntl
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
import theoffice.programs as programs
import theoffice.terminal_script as terminal_script
from independent_tui_oracle import PROMPT, EXPECTED


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


@contextmanager
def evaluation_lock(projects_root, project_id):
    """Reject concurrent evaluator launches for the same project, not external calls."""
    root = Path(projects_root).resolve()
    lockdir = root / '.campaign-evaluation-locks'
    try: lockdir.mkdir(mode=0o700)
    except FileExistsError: pass
    directory = os.open(lockdir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    fd = None
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError('Evaluator lock directory must be private and owned by the current user.')
        project = str((root / project_id).resolve())
        name = hashlib.sha256(project.encode()).hexdigest() + '.lock'
        fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=directory)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError('Evaluator lock file must be a private, owned regular file.')
        try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc: raise ValueError('Another evaluation is already running for this project.') from exc
        try: yield
        finally: fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        if fd is not None: os.close(fd)
        os.close(directory)


def capture_source_snapshot(site, receipt_parent, hashes):
    """Privately preserve the exact manifested source, omitting the live endpoint credential."""
    site = Path(site).resolve()
    receipt_parent = Path(receipt_parent).resolve()
    if receipt_parent.is_relative_to(site): raise ValueError('Snapshot must remain outside the project workspace.')
    version = digest(hashes)
    parent = receipt_parent / 'source-snapshots-v2'
    if parent.is_symlink(): raise ValueError('Snapshot directory must not be a symlink.')
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    parent.chmod(0o700)
    target = parent / version
    omitted = 'references/application-endpoint.json'
    expected = {p: h for p, h in hashes.items() if p != omitted}
    modes = {}
    for rel in hashes:
        path = site / rel
        if Path(rel).is_absolute() or '..' in Path(rel).parts or any((site / Path(*Path(rel).parts[:i])).is_symlink() for i in range(1, len(Path(rel).parts)+1)):
            raise ValueError('Source snapshot path is unsafe.')
        mode = path.stat().st_mode
        if not stat.S_ISREG(mode): raise ValueError('Source snapshot requires regular files.')
        modes[rel] = stat.S_IMODE(mode)
    metadata = dict(format_version=2, source_version=version, source_hashes=hashes, original_modes=modes,
                    omitted={omitted: hashes[omitted]} if omitted in hashes else {},
                    note='Private source may contain sensitive data. Original owner permission bits are preserved; group/other access is removed. Supply fresh endpoint configuration before use.')
    def read_source(rel):
        parts = Path(rel).parts
        directory = os.open(site, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for part in parts[:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
                os.close(directory); directory = child
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != modes[rel]:
                    raise ValueError('Source changed during snapshot.')
                return stream.read()
        finally:
            os.close(directory)
    def verify(directory):
        if directory.is_symlink() or not directory.is_dir(): raise ValueError('Invalid source snapshot.')
        allowed_dirs = {'.', 'files'} | {str(Path('files') / parent) for rel in expected for parent in Path(rel).parents if str(parent) != '.'}
        allowed_files = {'metadata.json'} | {str(Path('files') / rel) for rel in expected}
        for base, dirs, files in os.walk(directory, followlinks=False):
            if any((Path(base)/name).is_symlink() for name in dirs + files): raise ValueError('Snapshot contains a symlink.')
            if stat.S_IMODE(Path(base).stat().st_mode) != 0o700 or str(Path(base).relative_to(directory)) not in allowed_dirs:
                raise ValueError('Snapshot directory permissions or contents differ.')
            if any(str((Path(base)/name).relative_to(directory)) not in allowed_files for name in files):
                raise ValueError('Snapshot contains unexpected files.')
        if stat.S_IMODE((directory/'metadata.json').stat().st_mode) != 0o600: raise ValueError('Snapshot metadata is not private.')
        try: saved = json.loads((directory/'metadata.json').read_text())
        except (OSError, ValueError) as exc: raise ValueError('Invalid snapshot metadata.') from exc
        if saved != metadata or programs.manifest(directory/'files', skip=()) != expected:
            raise ValueError('Existing source snapshot differs or was modified.')
        for rel in expected:
            item = directory/'files'/rel
            if stat.S_IMODE(item.stat().st_mode) != (modes[rel] & 0o700):
                raise ValueError('Existing source snapshot mode differs.')
        if programs.manifest(site) != hashes: raise ValueError('Source changed during snapshot.')
    if target.exists() or target.is_symlink():
        verify(target)
    else:
        temp = Path(tempfile.mkdtemp(prefix='.snapshot-', dir=parent))
        try:
            files = temp/'files'; files.mkdir(mode=0o700)
            for rel, wanted in expected.items():
                dest = files/rel
                directory = files
                for part in Path(rel).parts[:-1]:
                    directory = directory / part
                    directory.mkdir(mode=0o700, exist_ok=True)
                data = read_source(rel)
                if hashlib.sha256(data).hexdigest() != wanted: raise ValueError('Source changed during snapshot.')
                fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'wb') as stream: stream.write(data)
                dest.chmod(modes[rel] & 0o700)
            fd = os.open(temp/'metadata.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w') as stream: stream.write(json.dumps(metadata, indent=2)+'\n')
            verify(temp)
            os.rename(temp, target)
        finally:
            if temp.exists(): shutil.rmtree(temp)
    return dict(path=str(target), source_version=version, omitted=metadata['omitted'],
                configuration_required=bool(metadata['omitted']), private=True)


def candidate(projects_root, project_id, task_id, manifest, allow_active=False):
    allowed = manifest.get('project_ids', []) or [r.get('project_id') for r in manifest.get('rooms', {}).values()]
    if project_id not in allowed:
        raise ValueError('Project is not explicitly allowlisted in this experiment manifest.')
    root = Path(projects_root).resolve()
    site = (root / project_id).resolve()
    if site.parent != root or not (site / '.office.json').is_file():
        raise ValueError('Expected one direct project workspace under the projects root.')
    saved = json.loads((site / '.office.json').read_text())
    project = saved.get('project') or {}
    if project.get('id') != project_id:
        raise ValueError('Saved project identity differs from the requested project.')
    drained = not any(r.get('status') in ('running', 'queued') for r in saved.get('runs', {}).values())
    if not allow_active and (not project.get('paused_at') or not drained):
        raise ValueError('Pause and drain the experiment room, or explicitly select a read-only phase snapshot.')
    tasks = [t for t in saved.get('tasks', []) if t.get('id') == task_id and t.get('program')]
    if len(tasks) != 1:
        raise ValueError('The selected task must publish exactly one executable entry.')
    program = copy.deepcopy(tasks[0]['program'])
    programs.parse_command(program.get('command'))
    return site, saved, tasks[0], program


def validate_scenario(scenario):
    if scenario.get('kind') not in ('cli', 'tui'):
        raise ValueError('Scenario kind must be cli or tui.')
    if type(scenario.get('network_enabled', False)) is not bool:
        raise ValueError('Scenario network_enabled must be a boolean.')
    if not isinstance(scenario.get('checks'), list) or not scenario['checks']:
        raise ValueError('Supply explicit observable behavior checks; launch alone is not acceptance.')
    for check in scenario['checks']:
        if not isinstance(check, dict) or not check.get('name') or not isinstance(check.get('text'), str) or not check['text']:
            raise ValueError('Each check needs a name and a nonempty expected text.')
    file_checks = scenario.get('file_checks', [])
    if not isinstance(file_checks, list) or len(file_checks) > 20:
        raise ValueError('Supply at most 20 changed-file checks.')
    for check in file_checks:
        if not isinstance(check, dict) or not check.get('name'):
            raise ValueError('Each changed-file check needs a name.')
        path = check.get('path')
        if not isinstance(path, str) or not path or Path(path).is_absolute() or '..' in Path(path).parts or path != Path(path).as_posix():
            raise ValueError('Changed-file checks require a normalized relative workspace path.')
        predicates = set(check) & {'equals', 'contains', 'exists'}
        if len(predicates) != 1:
            raise ValueError('Use exactly one equals, contains or exists predicate.')
        if 'exists' in check:
            if type(check['exists']) is not bool: raise ValueError('The exists predicate must be a boolean.')
            continue
        value = check[next(iter(predicates))]
        if not isinstance(value, str) or len(value.encode('utf-8')) > 4000 or ('contains' in check and not value):
            raise ValueError('Changed-file expected text must fit the 4000-byte report limit; contains cannot be empty.')
    programs.validate_observe_files(list(dict.fromkeys(c['path'] for c in file_checks)))
    args = scenario.get('args', [])
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ValueError('Scenario args must be a string list.')
    sent = [*args, scenario.get('stdin', '')]
    if scenario['kind'] == 'tui':
        actions = scenario.get('actions')
        terminal_script.validate(actions, scenario.get('rows', 30), scenario.get('cols', 100))
        if not scenario.get('readiness_text') or actions[0].get('action') != 'wait_for' or actions[0].get('text') != scenario['readiness_text']:
            raise ValueError('TUI scenario must first wait for an explicitly supplied readiness marker.')
        sent += [a.get('text', '') for a in actions if a.get('action') == 'send']
        for check in scenario['checks']:
            if not any(a.get('action') in ('wait_for', 'assert_screen') and a.get('text') == check['text'] for a in actions):
                raise ValueError('Each TUI behavior check requires a wait_for or assert_screen observation.')
    if scenario.get('provider_check'):
        if not any(PROMPT in value for value in sent) or any(EXPECTED in value for value in sent):
            raise ValueError('Provider check must submit the independent question and never type its expected answer.')
        if not any(c['text'] == EXPECTED for c in scenario['checks']):
            raise ValueError('Provider scenario must independently check the expected response.')
    return scenario


def phase_environment(phase, project_id, site=None, environment_names=None):
    if not phase or not phase.get('active') or phase.get('project_id') != project_id:
        raise ValueError('A live phase for this exact experiment room is required.')
    expiry = datetime.fromisoformat(phase['expires_at'].replace('Z', '+00:00'))
    if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
        raise ValueError('Campaign phase expired.')
    pid = phase.get('runner_pid')
    if type(pid) is not int or pid <= 0:
        raise ValueError('Campaign runner process identity is required.')
    try: os.kill(pid, 0)
    except OSError as exc: raise ValueError('Campaign runner is no longer alive.') from exc
    if phase.get('provider', '').lower() != 'airelays' or phase.get('model') != 'gpt-6-luna':
        raise ValueError('Only the campaign AIRelays gpt-6-luna proxy is permitted.')
    url = urlparse(phase.get('proxy_url', ''))
    if url.scheme != 'http' or url.hostname not in ('127.0.0.1', 'localhost', '::1') or not url.port or url.username or url.password:
        raise ValueError('Expected the existing local campaign proxy URL.')
    environment = phase.get('environment') or {}
    if phase.get('environment_file'):
        path = Path(phase['environment_file']).resolve()
        if site is None or not path.is_relative_to(Path(site).resolve()) or path.stat().st_mode & 0o077:
            raise ValueError('Proxy configuration must be a private file inside this project.')
        config = json.loads(path.read_text())
        if config.get('base_url') != phase['proxy_url'] or config.get('model') != phase['model']:
            raise ValueError('Saved application connection differs from the active phase proxy.')
        names = environment_names or {'base_url':'OPENAI_BASE_URL', 'api_key':'OPENAI_API_KEY', 'model':'HARNESS_MODEL'}
        if set(names) != {'base_url', 'api_key', 'model'}:
            raise ValueError('Explicit environment mapping must name base_url, api_key and model.')
        environment = {names[key]: config[key] for key in names}
    environment = programs.validate_environment_variables(environment)
    if not environment or phase['proxy_url'] not in environment.values():
        raise ValueError('Explicit application environment must select the existing campaign proxy.')
    return environment


def rubric(result, scenario, attestations=()):
    terminal = result.get('terminal') or {}
    observations = []
    def add(name, status, detail): observations.append(dict(name=name, status=status, detail=detail))
    build = result.get('build')
    add('declared build', 'not_declared' if build is None else 'passed' if build.get('exit_code') == 0 and not build.get('timed_out') and not build.get('error') else 'failed',
        'Only the published build stage is evaluated; no build override is added.')
    started = not result.get('launch_failed') and result.get('failure_class') != 'infrastructure' and result.get('failure_stage') not in ('setup', 'preflight', 'build') and ('duration_s' in result or bool(terminal.get('steps')))
    add('entry started', 'passed' if started else 'failed', 'Process startup does not establish application behavior.')
    if scenario['kind'] == 'tui':
        steps = terminal.get('steps') or []
        ready = bool(steps and steps[0].get('action') == 'wait_for' and steps[0].get('passed'))
        add('application ready', 'passed' if ready else 'failed', 'Observed the supplied ready-screen marker before input.')
        complete = len(steps) == len(scenario['actions']) and all(step.get('passed') for step in steps)
        add('interaction script', 'passed' if complete else 'failed', 'Every explicitly supplied input, assertion and exit action must complete.')
    else:
        ready = started
        add('application ready', 'not_assessed', 'CLI output checks assess behavior; no interactive ready screen was specified.')
    for check in scenario['checks']:
        if scenario['kind'] == 'tui':
            matching = [a for a in programs.screen_observations(terminal) if a.get('text') == check['text']]
            executed = zip(scenario.get('actions', []), terminal.get('steps', []))
            matching_steps = [step for action, step in executed if action.get('action') in ('wait_for', 'assert_screen') and action.get('text') == check['text']]
            passed = bool(matching) and any(a.get('passed') and not a.get('matches_prior_input') for a in matching)
            failed = any(not step.get('passed') for step in matching_steps) or any(not a.get('passed') or a.get('matches_prior_input') for a in matching)
            status = 'unverified' if not ready else 'failed' if failed else 'passed' if passed else 'unverified'
        else:
            sent = '\n'.join([*scenario.get('args', []), scenario.get('stdin', '')])
            passed = check['text'] in (result.get('stdout', '') + result.get('stderr', '')) and check['text'] not in sent
            status = 'unverified' if not ready else 'passed' if passed else 'failed'
        add(check['name'], status, 'Expected behavior must be observed distinctly from typed input. A check not reached after an earlier failure remains unverified.')
    for check in scenario.get('file_checks', []):
        if not ready:
            add(check['name'], 'unverified', 'Application readiness was not established; changed files cannot establish the requested application behavior.')
            continue
        if scenario['kind'] == 'tui' and not complete:
            add(check['name'], 'unverified', 'The interaction script did not complete successfully; final file state cannot establish an unreached or failed interaction.')
            continue
        file_observations = [row for row in result.get('file_observations', []) if row.get('path') == check['path']]
        if 'file_observations' in result:
            if len(file_observations) != 1 or file_observations[0].get('status') not in ('observed', 'missing'):
                add(check['name'], 'unverified', 'The selected final path could not be safely and completely observed.')
                continue
            observed = file_observations[0]
            if 'exists' in check:
                if type(observed.get('exists')) is not bool:
                    add(check['name'], 'unverified', 'Final path existence was not established.')
                    continue
                passed = observed['exists'] == check['exists']
            elif observed.get('exists') is False or observed.get('type') != 'file':
                passed = False
            elif not observed.get('text_complete') or observed.get('text_redacted') or not isinstance(observed.get('text'), str):
                add(check['name'], 'unverified', 'Final file exists, but complete unredacted UTF-8 content was not captured.')
                continue
            else:
                actual = observed['text']
                passed = actual == check['equals'] if 'equals' in check else check['contains'] in actual
            add(check['name'], 'passed' if passed else 'failed', 'Checked the exact final path before sandbox cleanup, including unchanged files. This proves final state, not which action produced it.')
            continue
        if 'exists' in check:
            add(check['name'], 'unverified', 'Existence predicates require a direct final-path observation; legacy changed-file reports are insufficient.')
            continue
        matches = [entry for entry in result.get('files', []) if entry.get('path') == check['path']]
        if len(matches) != 1 or not isinstance(matches[0].get('text'), str):
            add(check['name'], 'unverified', 'No unique complete changed-file text was returned. Unchanged, missing, binary or omitted files cannot establish this predicate.')
            continue
        actual = matches[0]['text']
        passed = actual == check['equals'] if 'equals' in check else check['contains'] in actual
        add(check['name'], 'passed' if passed else 'failed', 'Compared actual changed-file content from the disposable execution workspace; a model statement is not evidence.')
    exit_ok = result.get('exit_code') == scenario.get('expect_exit', 0) and not result.get('timed_out') and not result.get('runner_terminated')
    add('clean exit', 'passed' if exit_ok else 'failed', 'Runner cleanup is not a normal application exit.')
    if scenario.get('provider_check'):
        correlated = any(a.get('request_prompt_matches') and a.get('response_contains_expected') and a.get('usage_settled', True) for a in attestations)
        add('real provider response', 'passed' if correlated else 'unverified', 'Requires one correlated proxy request and response within this evaluation, not screen text alone.')
    assessed = [r for r in observations if r['status'] not in ('not_declared', 'not_assessed')]
    return dict(checks=observations, passed=sum(r['status'] == 'passed' for r in assessed), total=len(assessed),
                scenario_passed=bool(assessed) and all(r['status'] == 'passed' for r in assessed),
                product_accepted=False, meaning='This scores only the supplied scenario. Unspecified product requirements remain unverified.')


def receipt_result(result, credentials_present):
    raw = copy.deepcopy(result)
    if not credentials_present: return raw
    # A TUI can wrap or transform a secret. Preserve observations/qualifications
    # but withhold freeform transcripts rather than claim regex redaction is safe.
    def remove_text(value):
        if isinstance(value, dict):
            return {k: ('[withheld: credential-bearing application]' if k in ('stdout', 'stderr', 'screen', 'transcript', 'command', 'text', 'error') and isinstance(v, str) else remove_text(v)) for k, v in value.items()}
        if isinstance(value, list): return [remove_text(v) for v in value]
        return value
    return remove_text(raw)


def _evaluate(projects_root, project_id, task_id, scenario, manifest, output_path, *, launch=False,
             phase=None, allow_active=False, observer=None, capture=False, private_output=False):
    if private_output and not launch:
        raise ValueError('Private output is available only for an executed evaluation.')
    if capture and not launch and allow_active:
        raise ValueError('Manual source capture requires a paused, drained room.')
    scenario = validate_scenario(scenario)
    site, saved, task, program = candidate(projects_root, project_id, task_id, manifest, allow_active)
    output_path = Path(output_path).resolve()
    if output_path.is_relative_to(site): raise ValueError('Evaluation receipts must remain outside the project workspace.')
    hashes = programs.manifest(site)
    receipt = dict(project_id=project_id, task_id=task_id, task_version=task.get('version'),
                   recorded_at=datetime.now(timezone.utc).isoformat(), mode='execute' if launch else 'inspect',
                   program_identity=programs.identity(program), artifact_hashes=hashes, source_version=digest(hashes),
                   scenario_sha256=digest(scenario), manifest_sha256=digest(manifest),
                   published_entry_unchanged=True, requirements_assessed=[c['name'] for c in scenario['checks'] + scenario.get('file_checks', [])])
    if launch or capture:
        receipt['source_snapshot'] = capture_source_snapshot(site, output_path.parent, hashes)
    if launch:
        network_enabled = bool(scenario.get('provider_check') or scenario.get('network_enabled', False))
        environment = phase_environment(phase, project_id, site, scenario.get('environment_names')) if network_enabled else {}
        if observer is None and phase and phase.get('observations_file'):
            def observer():
                path = Path(phase['observations_file'])
                return json.loads(path.read_text()).get('observations', []) if path.is_file() else []
        before = len(observer()) if observer else 0
        result = programs.run(site, program, args=scenario.get('args', []), stdin=scenario.get('stdin', ''),
                              timeout=scenario.get('timeout', 120), expect_exit=scenario.get('expect_exit', 0),
                              scratch=output_path.parent / '.acceptance-scratch', network_enabled=network_enabled,
                              terminal_actions=scenario.get('actions') if scenario['kind'] == 'tui' else None,
                              terminal_rows=scenario.get('rows', 30), terminal_cols=scenario.get('cols', 100), environment_variables=environment,
                              observe_files=list(dict.fromkeys(c['path'] for c in scenario.get('file_checks', []))))
        if private_output:
            private_path = output_path.with_name(output_path.stem + '.private.json')
            output_path.parent.mkdir(parents=True, exist_ok=True)
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            fd = os.open(private_path, flags, 0o600)
            with os.fdopen(fd, 'w') as stream:
                json.dump(result, stream, indent=2, default=str)
                stream.write('\n')
            receipt['private_output'] = dict(path=str(private_path), sensitive=True,
                public_sharing=False, note='May contain sensitive application output; environment values are redacted where supported, but this is not guaranteed secret-free.')
        attestations = observer()[before:] if observer else []
        receipt['raw_check'] = receipt_result(result, bool(environment) or (site/'references/application-endpoint.json').is_file())
        receipt['rubric'] = rubric(result, scenario, attestations)
        receipt['proxy_attestations'] = [{k: a[k] for k in ('request_prompt_matches', 'response_contains_expected', 'response_sha256', 'usage_settled', 'request_id') if k in a} for a in attestations]
        receipt['source_unchanged'] = programs.manifest(site) == hashes
        latest = json.loads((site/'.office.json').read_text())
        current = next((t for t in latest.get('tasks', []) if t.get('id') == task_id), {})
        receipt['declaration_unchanged'] = current.get('version') == task.get('version') and programs.identity(current.get('program') or {}) == receipt['program_identity']
        if not receipt['source_unchanged'] or not receipt['declaration_unchanged']:
            receipt['rubric']['scenario_passed'] = False
            receipt['rubric']['stale'] = True
        receipt['network_enabled'] = network_enabled
        receipt['network_note'] = 'Network-enabled execution uses the existing validated campaign proxy environment, including for declared builds. The program sandbox permits outbound network generally; provider_check=False omits provider attestation requirements and does not prove absence of inference or other network traffic.' if network_enabled else 'Network disabled.'
        receipt['observation_scope'] = 'Evaluator launches for this project are serialized; unrelated manual or external proxy calls may still overlap and are not isolated by this lock.'
    else:
        receipt['rubric'] = dict(scenario_passed=False, product_accepted=False, meaning='Inspection only; no program or model request executed.')
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(receipt, indent=2) + '\n')
    output_path.chmod(0o600)
    return receipt


def evaluate(projects_root, project_id, task_id, scenario, manifest, output_path, *, launch=False,
             phase=None, allow_active=False, observer=None, capture=False, private_output=False):
    options = dict(launch=launch, phase=phase, allow_active=allow_active, observer=observer,
                   capture=capture, private_output=private_output)
    if launch:
        with evaluation_lock(projects_root, project_id):
            return _evaluate(projects_root, project_id, task_id, scenario, manifest, output_path, **options)
    return _evaluate(projects_root, project_id, task_id, scenario, manifest, output_path, **options)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--projects-root', type=Path, default=ROOT / 'projects')
    parser.add_argument('--project-id', required=True); parser.add_argument('--task-id', required=True, type=int)
    parser.add_argument('--manifest', required=True, type=Path); parser.add_argument('--actions-json', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path); parser.add_argument('--phase-json', type=Path)
    parser.add_argument('--launch', action='store_true'); parser.add_argument('--read-only-phase', action='store_true')
    parser.add_argument('--capture', action='store_true', help='Capture private source without running the entry.')
    parser.add_argument('--private-output', action='store_true', help='Save sensitive raw execution output beside the receipt (owner-only).')
    args = parser.parse_args()
    result = evaluate(args.projects_root, args.project_id, args.task_id, json.loads(args.actions_json.read_text()),
                      json.loads(args.manifest.read_text()), args.output, launch=args.launch,
                      phase=json.loads(args.phase_json.read_text()) if args.phase_json else None, allow_active=args.read_only_phase, capture=args.capture,
                      private_output=args.private_output)
    print(json.dumps(dict(receipt=str(args.output), mode=result['mode'], scenario_passed=result['rubric']['scenario_passed'])))


if __name__ == '__main__': main()
