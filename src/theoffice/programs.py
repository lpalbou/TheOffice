"""Run the team's non-web deliverables: a declared program, executed in the OS sandbox.

Not everything the team builds is a web page: command-line tools, scripts, data
pipelines, terminal games, libraries with a demo. A task declares how to run its
program (`publish_program`); QA, the engineer and the customer then run it here.

Every run happens in a disposable copy of the site (the live workspace or a saved
snapshot) inside AbstractCore's OS sandbox, confined to that copy:

- a run can never change the files under review (QA verdicts are bound to them),
  and the files a run produces are reported back instead;
- the command is an argument vector (no shell): pipelines belong in a script;
- interpreters resolve to real executables (version-manager shims read the home
  folder, which the sandbox does not allow);
- if the host cannot enforce the sandbox, the run is refused (fail closed).

Scripted terminal checks use a bounded PTY inside this same sandbox. GUI windows and
long-running services are not hosted automatically.
"""
import ast
import errno
import hashlib
import json
import os
import re
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import uuid

from pathlib import Path

from abstractcore.tools.sandbox import KIND_BWRAP, KIND_MACOS, sandbox_for_tool_call, host_sandbox_kind
from theoffice.workfiles import SNAPSHOT_DIRS, iter_working_files, manifest

# #[WARNING:TIMEOUT] Program run safeguard (ADR-0014 runtime authority, ADR-0027 labelled
# limits): every run states its limit, reports `timed_out` loudly, and callers may raise it.
DEFAULT_TIMEOUT = 60
MAX_TIMEOUT = 900
BUILD_TIMEOUT = 900
REAP_TIMEOUT = 1
OUTPUT_LIMIT = 20_000
OBSERVED_FILE_LIMIT = 4096


def _bounded_reap(proc):
    try:
        proc.wait(timeout=REAP_TIMEOUT)
        return False
    except subprocess.TimeoutExpired:
        return True


def screen_observations(terminal):
    """Screen predicates, including waits; old reports retain explicit assertions."""
    terminal = terminal or {}
    return terminal.get('observations', terminal.get('assertions', [])) or []


def has_review_screen_evidence(terminal):
    """Preserve explicit assertions; a startup-only wait is just a smoke check.

    After-input waits can establish behavior, including input-widget behavior.
    Echo qualification and the task's actual acceptance criteria remain required.
    """
    return any(item.get('passed') and (item.get('action') in (None, 'assert_screen') or
               (item.get('action') == 'wait_for' and item.get('after_input')))
               for item in screen_observations(terminal))

# Process-local and bounded: never persist program output or credentials.
_INFRA_FAILURES = {}
_LAUNCH_FAILURES = {}
_INFRA_LOCK = threading.Lock()

# A separate descriptor reports exec failure. It is closed on successful exec,
# so program output cannot impersonate a launcher failure or poison the cache.
_LAUNCH_CODE = '''import json, os, resource, sys
fd, timeout, env_fd = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
try:
    os.set_inheritable(fd, False)
    resource.setrlimit(resource.RLIMIT_CPU, (timeout + 30, timeout + 30))
    resource.setrlimit(resource.RLIMIT_FSIZE, (536870912, 536870912))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
except (OSError, ValueError) as exc:
    os.write(fd, json.dumps({'stage': 'limits', 'message': str(exc)}).encode()[:4096])
    sys.exit(126)
try:
    if env_fd >= 0:
        with os.fdopen(env_fd, 'rb') as source:
            os.environ.update(json.load(source))
    os.execvpe(sys.argv[4], sys.argv[4:], os.environ)
except (OSError, ValueError) as exc:
    os.write(fd, json.dumps({'stage': 'exec', 'errno': getattr(exc, 'errno', None), 'message': str(exc)}).encode()[:4096])
    sys.exit(126)
'''


def parse_command(command):
    """Validate a declared command as an argument vector."""
    try: argv = shlex.split(str(command or ''))
    except ValueError as exc: raise ValueError(f'The command is not a valid argument list: {exc}.')
    if not argv: raise ValueError('Declare the command that runs the program, e.g. "python3 main.py".')
    if re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', argv[0]):
        raise ValueError('Commands are executable argument lists, not shell lines: a leading environment assignment is not an executable. Use /usr/bin/env NAME=value executable [args], or put setup in a script. No program or network request was started.')
    if re.match(r'^https?://', argv[0], re.I):
        raise ValueError('Commands are executable argument lists: a URL is not an executable. Supply a program first and pass the URL as its argument.')
    return argv


def _interpreter_path(env_path):
    """Prefer Office's selected interpreter, then its base; exclude manager shims."""
    first = [os.path.dirname(os.path.abspath(sys.executable)), os.path.dirname(os.path.realpath(sys.executable))]
    node = shutil.which('node')
    if node: first.append(os.path.dirname(os.path.realpath(node)))
    rest = [p for p in (env_path or '').split(os.pathsep) if p and '/shims' not in p]
    return os.pathsep.join(dict.fromkeys(first + rest + ['/opt/homebrew/bin', '/usr/local/bin', '/usr/bin', '/bin']))


def _clip(data):
    text = data.decode('utf-8', 'replace') if isinstance(data, bytes) else str(data or '')
    if len(text) <= OUTPUT_LIMIT: return text
    half = OUTPUT_LIMIT // 2
    return f'{text[:half]}\n… #TRUNCATION: {len(text) - OUTPUT_LIMIT} characters omitted …\n{text[-half:]}'


def _package_scope(site, copy):
    """Give the run copy its own package scope when the project has none and a folder above it does.

    Node decides how to load a .js file from the nearest package.json, looking in every folder above the file. A project
    without one, kept under a folder that has one (a room under the office's own folder), sent Node to that file, which the
    sandbox does not let it read, and Node stops on a refusal where "not found" is harmless: "Cannot read package config
    .../package.json: operation not permitted". An empty package.json at the root of the copy ends the search there and
    means exactly what the customer gets when they run the delivered folder on its own: no package settings at all.
    Returns the hash to add to the copy's manifest, so the file is not reported as written by the program."""
    if (copy / 'package.json').exists() or not any((folder / 'package.json').is_file() for folder in Path(site).resolve().parents): return {}
    (copy / 'package.json').write_text('{}\n')
    return {'package.json': hashlib.sha256(b'{}\n').hexdigest()}


def _copy_tree(source, target, skip=SNAPSHOT_DIRS):
    """Copy the working files of `source` into `target`; return their hashes (from the bytes copied)."""
    hashes = {}
    for rel, p in iter_working_files(source, skip=skip):
        data = p.read_bytes(); dest = target / rel; dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data); shutil.copystat(p, dest)
        hashes[rel] = hashlib.sha256(data).hexdigest()
    return hashes


class _Capped:
    """Collect a stream keeping its head and tail: a huge output cannot exhaust the office's memory."""
    def __init__(self, limit=OUTPUT_LIMIT):
        self.half, self.head, self.tail, self.total = limit // 2, bytearray(), bytearray(), 0

    def add(self, chunk):
        self.total += len(chunk)
        room = self.half - len(self.head)
        if room > 0: self.head += chunk[:room]; chunk = chunk[room:]
        if chunk: self.tail = (self.tail + chunk)[-self.half:]

    def text(self):
        head, tail = self.head.decode('utf-8', 'replace'), self.tail.decode('utf-8', 'replace')
        omitted = self.total - len(self.head) - len(self.tail)
        return head + (f'\n… #TRUNCATION: {omitted} bytes omitted …\n' if omitted > 0 else '') + tail


def _isolate_network(sandbox, argv):
    """Programs never reach the network: not the office API, not other previews, not the internet."""
    if sandbox.kind == KIND_MACOS and argv[:2] == ['/usr/bin/sandbox-exec', '-p']:
        return [argv[0], argv[1], argv[2] + '\n(deny network*)\n'] + argv[3:]
    if sandbox.kind == KIND_BWRAP and argv and argv[0].endswith('bwrap'):
        return [argv[0], '--unshare-net'] + argv[1:]
    raise ValueError(f'Program runs need an OS sandbox that also isolates the network; this machine provides {sandbox.label}.')


def _environment(copy, rust_bin=None):
    """A minimal environment: no office secrets, a home folder inside the run copy."""
    home = Path(copy) / '.home'; home.mkdir(exist_ok=True)
    path = _interpreter_path(os.environ.get('PATH'))
    if rust_bin: path = str(rust_bin) + os.pathsep + path
    return {'PATH': path, 'HOME': str(home), 'CARGO_HOME': str(home / '.cargo'), 'LANG': 'en_US.UTF-8', 'LC_ALL': 'en_US.UTF-8',
            'TERM': 'dumb', 'NO_COLOR': '1', 'PYTHONUNBUFFERED': '1'}


def _sweep(copy):
    """Stop processes left running from the copy (for example a detached daemon)."""
    try: found = subprocess.run(['lsof', '-t', '+d', str(copy)], capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, subprocess.SubprocessError): return
    for pid in {int(x) for x in found if x.isdigit()} - {os.getpid()}:
        try: os.kill(pid, signal.SIGKILL)
        except OSError: pass


def _rust_toolchain():
    """Resolve rustup on the host; expose only its selected toolchain, never Cargo home."""
    rustup = shutil.which('rustup')
    if not rustup: return None
    try:
        paths = [Path(subprocess.run([rustup, 'which', name], capture_output=True, text=True,
                                     check=True, timeout=5).stdout.strip()).resolve()
                 for name in ('cargo', 'rustc')]
    except (OSError, subprocess.SubprocessError): return None
    if any(not p.is_file() or p.parent.name != 'bin' for p in paths) or paths[0].parent != paths[1].parent:
        return None
    root = paths[0].parent.parent
    # Never turn an unusual rustup response into access to a broad directory.
    if root.parent.name != 'toolchains': return None
    return root


def _toolchains(rust_root=None):
    """Interpreter installations the program may read (not write): the office's Python and Node prefixes,
    which may live under the home folder (pyenv, nvm) where the sandbox otherwise denies reads."""
    roots = {Path(os.path.realpath(sys.executable)).parents[1], Path(sys.prefix).resolve(), Path(sys.base_prefix).resolve()}
    node = shutil.which('node')
    if node: roots.add(Path(os.path.realpath(node)).parents[1])
    if rust_root: roots.add(rust_root)
    home = Path.home().resolve()
    return [{'path': str(r), 'mode': 'ro'} for r in sorted(roots) if r not in (home, *home.parents) and r.is_dir()]


def validate_environment_variables(values):
    """Validate small, per-run application configuration without accepting sandbox overrides."""
    if values is None: return {}
    if not isinstance(values,dict) or len(values)>64: raise ValueError('Environment variables must be an object with at most 64 entries.')
    protected={'PATH','HOME','SHELL','TMPDIR','TMP','TEMP','CARGO_HOME','RUSTUP_HOME','PYTHONPATH','PYTHONHOME','PYTHONSTARTUP','PYTHONUSERBASE','VIRTUAL_ENV','BASH_ENV','ENV','IFS','CDPATH','TERM','NO_COLOR','NODE_OPTIONS','NODE_PATH','RUBYOPT','RUBYLIB','PERL5OPT','PERL5LIB','GIT_CONFIG','GIT_CONFIG_GLOBAL','GIT_CONFIG_SYSTEM'}
    for name,value in values.items():
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',name) or not isinstance(value,str) or '\x00' in value:
            raise ValueError('Environment variable names and values must be valid strings.')
        upper=name.upper()
        if upper in protected or upper.startswith(('LD_','DYLD_','PYTHON','BASH','SANDBOX_')):
            raise ValueError('Environment variable name is reserved by the sandbox.')
    if len(json.dumps(values,ensure_ascii=True).encode())>2048: raise ValueError('Environment variables exceed the 2048-byte limit.')
    return dict(values)


def _redact_environment(value, variables):
    secrets=sorted((v for v in variables.values() if v),key=len,reverse=True)
    if isinstance(value,str):
        for secret in secrets: value=value.replace(secret,'[REDACTED]')
        return value
    if isinstance(value,list): return [_redact_environment(v,variables) for v in value]
    if isinstance(value,dict): return {k:_redact_environment(v,variables) for k,v in value.items()}
    return value


KEEP_BYTES = 8000000   # one file a run keeps for opening afterwards


def validate_observe_files(paths):
    """Select ordinary workspace paths without expanding directories or globs."""
    if paths is None: return []
    if not isinstance(paths, list) or len(paths) > 20:
        raise ValueError('observe_files must be a list of at most 20 relative paths.')
    for path in paths:
        try: encoded_size = len(path.encode()) if isinstance(path, str) else 0
        except UnicodeError as exc: raise ValueError('observe_files paths must be valid UTF-8.') from exc
        if (not isinstance(path, str) or not path or encoded_size > 512 or
                '\\' in path or any(ord(char) < 32 for char in path) or
                Path(path).is_absolute() or path != Path(path).as_posix() or
                any(part.startswith('.') for part in path.split('/'))):
            raise ValueError('observe_files paths must be normalized relative paths without hidden components or traversal.')
    if len(set(paths)) != len(paths): raise ValueError('observe_files paths must be unique.')
    return list(paths)


def capture_file_observations(workspace, paths):
    """Inspect exact post-run paths; never follow links or read special files.

    Directory descriptors keep every lookup rooted in the disposable workspace.
    Large files are not read or hashed; small bytes receive a complete hash even
    when they are binary. Missing text never masquerades as complete content.
    """
    paths = validate_observe_files(paths)
    rows = []
    for path in paths:
        row = dict(path=path, status='unavailable', exists=None, type=None, text_complete=False)
        directory = leaf = None
        try:
            if not hasattr(os, 'O_NOFOLLOW'): raise OSError('No safe no-follow observation support')
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
            directory = os.open(workspace, flags)
            parts = path.split('/')
            for part in parts[:-1]:
                entry = os.stat(part, dir_fd=directory, follow_symlinks=False)
                if not stat.S_ISDIR(entry.st_mode):
                    row.update(status='refused', reason='Ancestor is not a regular directory; links are not followed.')
                    break
                child = os.open(part, flags, dir_fd=directory)
                os.close(directory); directory = child
            else:
                entry = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
                kind = 'file' if stat.S_ISREG(entry.st_mode) else 'directory' if stat.S_ISDIR(entry.st_mode) else 'symlink' if stat.S_ISLNK(entry.st_mode) else 'special'
                row.update(exists=True, type=kind, bytes=entry.st_size)
                if kind != 'file':
                    row.update(status='observed' if kind == 'directory' else 'refused', reason='Only regular files are read.')
                elif entry.st_nlink != 1:
                    row.update(status='refused', reason='Hard-linked files are not read; their other paths may be outside the workspace.')
                else:
                    leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                    before = os.fstat(leaf)
                    if not stat.S_ISREG(before.st_mode):
                        row.update(status='refused', reason='File type changed before observation.')
                    elif before.st_nlink != 1:
                        row.update(status='refused', reason='Hard-linked files are not read; their other paths may be outside the workspace.')
                    else:
                        row.update(status='observed', bytes=before.st_size)
                        if before.st_size > OBSERVED_FILE_LIMIT:
                            row['text_omission'] = 'size_limit'
                        else:
                            chunks = []
                            remaining = OBSERVED_FILE_LIMIT + 1
                            while remaining:
                                chunk = os.read(leaf, remaining)
                                if not chunk: break
                                chunks.append(chunk); remaining -= len(chunk)
                            data = b''.join(chunks); after = os.fstat(leaf)
                            final_path = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
                            if (after.st_nlink != 1 or final_path.st_nlink != 1 or len(data) != before.st_size or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns) or
                                    (before.st_dev, before.st_ino) != (final_path.st_dev, final_path.st_ino)):
                                row.update(status='unavailable', reason='File changed during observation.')
                            else:
                                row['sha256'] = hashlib.sha256(data).hexdigest()
                                try:
                                    text = data.decode('utf-8')
                                    if '\x00' in text: raise UnicodeError('Binary NUL')
                                    row.update(text=text, text_complete=True)
                                except UnicodeError: row['text_omission'] = 'binary'
        except FileNotFoundError:
            row.update(status='missing', exists=False, type=None)
        except OSError as exc:
            row.update(status='refused' if exc.errno in (errno.ELOOP, errno.ENOTDIR) else 'unavailable', error_type=type(exc).__name__)
        finally:
            if leaf is not None: os.close(leaf)
            if directory is not None: os.close(directory)
        rows.append(row)
    return rows


def _terminal_module():
    """Keep ordinary program runs usable on hosts without PTY support."""
    try:
        import theoffice.terminal_script as terminal_script
        return terminal_script
    except ImportError as exc:
        raise ValueError('Scripted terminal checks require PTY support and pyte on this host.') from exc


def _execute(argv, cwd, stdin, timeout, network_enabled=False, protected_ports=(), refused=(), terminal_actions=None, terminal_rows=24, terminal_cols=80, environment_variables=None, redact_environment=True):
    environment_variables=validate_environment_variables(environment_variables)
    rust_root = _rust_toolchain()
    stamp = {'version': 1, 'private_workspace': str(cwd), 'posture': 'allowed_only', 'default_mode': 'rw', 'allowed': _toolchains(rust_root), 'refused': list(refused)}
    sandbox = sandbox_for_tool_call(stamp)
    if sandbox.refuses: return dict(exit_code=None, timed_out=False, duration_s=0.0, stdout='', stderr=sandbox.refusal(), sandbox=sandbox.label, error='Program runs need the OS sandbox, which is unavailable on this machine.')
    env = _environment(cwd, rust_root / 'bin' if rust_root else None)
    program = argv[0] if '/' in argv[0] else shutil.which(argv[0], path=env['PATH'])
    if not program or ('/' in program and not Path(program if os.path.isabs(program) else Path(cwd) / program).exists()): return dict(exit_code=None, timed_out=False, duration_s=0.0, stdout='', stderr='', sandbox=sandbox.label, error=f'{argv[0]} is not available on this machine.')
    # Set process limits in a fresh helper, never preexec_fn in this threaded server.
    launch_read, launch_write = os.pipe()
    env_read=-1
    if environment_variables:
        env_read,env_write=os.pipe()
        payload=json.dumps(environment_variables,ensure_ascii=True).encode()
        if len(payload)>os.fpathconf(env_write,'PC_PIPE_BUF'):
            os.close(env_write); os.close(env_read); os.close(launch_read); os.close(launch_write)
            raise ValueError('Environment variables exceed this host pipe limit.')
        try: os.write(env_write,payload)
        finally: os.close(env_write)
    limited = [os.path.realpath(sys.executable), '-I', '-S', '-c', _LAUNCH_CODE, str(launch_write), str(timeout), str(env_read), program, *argv[1:]]
    try:
        wrapped, env = sandbox.wrap(limited, cwd=str(cwd), env=env)
        if not network_enabled: wrapped = _isolate_network(sandbox, wrapped)
        elif protected_ports:
            if sandbox.kind != KIND_MACOS or wrapped[:2] != ['/usr/bin/sandbox-exec','-p']:
                raise ValueError('This OS sandbox cannot enforce Office network boundaries. Program networking is refused; web research remains available.')
            # Apply after the generated policy, including for every child process.
            # Match ports on all destinations: aliases cannot reopen the Office API.
            wrapped[2]+='\n'+'\n'.join(f'(deny network-outbound (remote tcp "*:{int(port)}"))' for port in sorted(set(protected_ports)))+'\n'
    except Exception as exc:
        os.close(launch_read); os.close(launch_write)
        if env_read>=0: os.close(env_read)
        if not isinstance(exc, ValueError): raise
        return dict(exit_code=None, timed_out=False, duration_s=0.0, stdout='', stderr='', sandbox=sandbox.label, error=str(exc))
    if terminal_actions is not None:
        try:
            try:
                result=_terminal_module().execute(wrapped,cwd,env,timeout,launch_write,terminal_actions,terminal_rows,terminal_cols,extra_fds=(env_read,) if env_read>=0 else ())
            except OSError as exc:
                result=dict(exit_code=None,timed_out=False,duration_s=0.0,stdout='',stderr=str(exc),error=f'{argv[0]} could not be started.')
        finally:
            os.close(launch_write)
            if env_read>=0: os.close(env_read)
            _sweep(cwd)
        try:
            os.set_blocking(launch_read,False)
            try: launch_error=os.read(launch_read,4096).decode('utf-8','replace')
            except BlockingIOError: launch_error=''
        finally: os.close(launch_read)
        result.update(sandbox=sandbox.label,launch_failed=bool(launch_error))
        if launch_error:
            try: launch=json.loads(launch_error)
            except (ValueError,TypeError): launch={}
            result.update(error=f'{argv[0]} could not be started.',stderr=launch.get('message','Launcher failed.'),launch_errno=launch.get('errno'),launch_stage=launch.get('stage'))
        return _redact_environment(result,environment_variables) if redact_environment else result
    started = time.monotonic()
    try:
        proc = subprocess.Popen(wrapped, cwd=str(cwd), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, pass_fds=(launch_write,)+((env_read,) if env_read>=0 else ()))
    except OSError as exc:
        os.close(launch_read)
        return dict(exit_code=None, timed_out=False, duration_s=0.0, stdout='', stderr=str(exc), sandbox=sandbox.label, error=f'{argv[0]} could not be started.')
    finally:
        os.close(launch_write)
        if env_read>=0: os.close(env_read)
    out, err = _Capped(), _Capped()
    def pump(stream, sink):
        try:
            for chunk in iter(lambda: stream.read1(65536), b''): sink.add(chunk)  # whatever is available, not a full block
        except (OSError, ValueError): pass
    def feed():
        try: proc.stdin.write((stdin or '').encode()); proc.stdin.close()
        except (OSError, ValueError): pass
    threads = [threading.Thread(target=pump, args=(proc.stdout, out), daemon=True), threading.Thread(target=pump, args=(proc.stderr, err), daemon=True), threading.Thread(target=feed, daemon=True)]
    for t in threads: t.start()
    cleanup_pending=False
    try: proc.wait(timeout=timeout); timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True
        try: os.killpg(proc.pid, signal.SIGKILL)
        except OSError: pass
        cleanup_pending = _bounded_reap(proc)
    # Stop what still runs from the copy, every time: a detached daemon outlives the run otherwise, even one
    # that closed its output. One that kept the output pipes open is stopped first so the readers reach end
    # of file; they get a bounded moment. A reader still blocked is abandoned (closing its pipe would wait on
    # its lock); it is a daemon thread and ends with that child.
    _sweep(cwd)
    for t in threads[:2]: t.join(timeout=5)
    for t, stream in zip(threads[:2], (proc.stdout, proc.stderr)):
        if not t.is_alive(): stream.close()
    try:
        os.set_blocking(launch_read,False)
        try: launch_error = os.read(launch_read, 4096).decode('utf-8', 'replace')
        except BlockingIOError: launch_error = ''
    finally: os.close(launch_read)
    result = dict(exit_code=proc.returncode, timed_out=timed_out, cleanup_pending=cleanup_pending, duration_s=round(time.monotonic() - started, 2),
                  stdout=out.text(), stderr=err.text(), sandbox=sandbox.label, launch_failed=bool(launch_error))
    if launch_error:
        try: launch = json.loads(launch_error)
        except (ValueError, TypeError): launch = {}
        result.update(error=f'{argv[0]} could not be started.', stderr=launch.get('message', 'Launcher failed.'),
                      launch_errno=launch.get('errno'), launch_stage=launch.get('stage'))
    return _redact_environment(result,environment_variables) if redact_environment else result


def environment_contract(value):
    """Validate optional reproducibility metadata without installing anything implicitly."""
    if value is None: return {}
    if not isinstance(value, dict) or set(value) - {'toolchain', 'setup_command', 'lock_files'}:
        raise ValueError('Environment accepts only toolchain, setup_command and lock_files.')
    result = {}
    for name in ('toolchain', 'setup_command'):
        item = value.get(name, '')
        if not isinstance(item, str): raise ValueError(f'Environment {name} must be a string.')
        if item.strip():
            parse_command(item)
            result[name] = item.strip()
    locks = value.get('lock_files', [])
    if not isinstance(locks, list) or any(not isinstance(p, str) or not p or p.startswith('/') or '..' in Path(p).parts for p in locks):
        raise ValueError('Environment lock_files must be relative file paths.')
    if locks: result['lock_files'] = sorted(set(locks))
    return result


def missing_lock_files(contract, copied_paths):
    """Return declared lock paths absent from the runner's copied-file set."""
    return [path for path in contract.get('lock_files', []) if path not in copied_paths]


def validate_published_lock_files(contract, site):
    """Check that declared pre-setup inputs can enter the disposable run copy."""
    if not contract.get('lock_files'): return
    paths = {rel for rel, _ in iter_working_files(site, skip=SNAPSHOT_DIRS)}
    missing = missing_lock_files(contract, paths)
    if missing:
        raise ValueError('Environment lock file missing from the project: ' + ', '.join(missing) +
                         '. run_check changes are disposable and are not retained in the project; save the actual file before declaring it, '
                         'or omit the lock only if intentionally using unlocked dependency resolution.')


def _which_exact(name, path):
    """shutil.which with the name's exact case. On macOS's case-insensitive disk `Python` found `python`, so the label
    "Python 3" was accepted as a toolchain and every run then failed its preflight (python3 trying to open a file "3")."""
    for folder in path.split(os.pathsep):
        try: names = os.listdir(folder)
        except OSError: continue
        if name in names and shutil.which(name, path=folder): return True
    return False


def validate_toolchain(contract, site):
    """Check a preflight executable when publishing, without running installation code."""
    command = contract.get('toolchain')
    if not command: return
    name = parse_command(command)[0]
    rust = _rust_toolchain()
    path = _interpreter_path(os.environ.get('PATH'))
    if rust: path = str(rust / 'bin') + os.pathsep + path
    if '/' in name:
        candidate = Path(name) if os.path.isabs(name) else Path(site) / name
        if not os.path.isabs(name):
            try: candidate.resolve().relative_to(Path(site).resolve())
            except ValueError: raise ValueError('Environment toolchain must resolve within the project when using a relative path.')
        executable = candidate.is_file() and os.access(candidate, os.X_OK)
        # A declared setup can create a project-local executable in the run copy.
        if not executable and contract.get('setup_command') and not os.path.isabs(name): return
    else:
        executable = _which_exact(name, path)
    if not executable:
        raise ValueError('Environment toolchain must be an executable preflight command available in the program environment, '
                         'for example "cargo --version" or "python3 --version". '
                         f'Executable {name!r} was not found or is not executable; use a project-relative executable created by setup_command if needed.')


def _environment_key(site, program, contract, hashes, network_enabled, protected_ports, invocation):
    # Include resolved executable metadata so a newly installed or replaced tool retries.
    commands = [contract.get('toolchain'), contract.get('setup_command'), program.get('build_command'), program.get('command')]
    executables = []
    for command in commands:
        if not command: continue
        name = parse_command(command)[0]
        path = shutil.which(name, path=_interpreter_path(os.environ.get('PATH'))) if '/' not in name else str(Path(name) if Path(name).is_absolute() else site / name)
        try:
            stat = os.stat(path)
            identity = (os.path.realpath(path), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_mode, stat.st_size, stat.st_ino)
        except (OSError, TypeError): identity = (path, None)
        executables.append((name, identity))
    data = [str(site.resolve()), program, contract, sorted(hashes.items()), executables, _toolchains(_rust_toolchain()), _interpreter_path(os.environ.get('PATH')), network_enabled, sorted(protected_ports), str(host_sandbox_kind()), invocation]
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def _launch_key(site, program, contract, hashes, network_enabled, protected_ports):
    """Key only stable inputs to an entry's sandboxed exec, not its arguments or source."""
    name = parse_command(program['command'])[0]
    path = shutil.which(name, path=_interpreter_path(os.environ.get('PATH'))) if '/' not in name else str(Path(name) if Path(name).is_absolute() else site / name)
    def metadata(p):
        try:
            st = os.stat(p)
            return [os.path.realpath(p), st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_gid, st.st_size, st.st_mtime_ns, st.st_ctime_ns]
        except (OSError, TypeError): return [p, None]
    # Directory modes and identities affect traversal; avoid directory timestamps,
    # which change for unrelated files in the project.
    parents = []
    if path:
        for p in Path(os.path.abspath(path)).parents:
            try:
                st = p.stat(); parents.append((str(p), st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_gid))
            except OSError: parents.append((str(p), None))
    preparation = [contract.get('setup_command', ''), contract.get('toolchain', ''), program.get('build_command', '')]
    # Preparation may read arbitrary project files, including indirect inputs.
    # Any source change must permit it to run again and potentially repair the entry.
    relevant = set(hashes) if contract.get('setup_command') or program.get('build_command') else set(contract.get('lock_files', []))
    for command in preparation:
        if command:
            relevant.update(token for token in parse_command(command)[1:] if token in hashes)
    preparation_tools = []
    for command in preparation:
        if command:
            tool = parse_command(command)[0]
            resolved = (shutil.which(tool, path=_interpreter_path(os.environ.get('PATH'))) if '/' not in tool
                        else str(Path(tool) if Path(tool).is_absolute() else site / tool))
            preparation_tools.append(metadata(resolved))
    data = [str(site.resolve()), name, metadata(path), parents, contract, preparation, preparation_tools,
            [(p, hashes.get(p), metadata(site / p)) for p in sorted(relevant)], _toolchains(_rust_toolchain()), _interpreter_path(os.environ.get('PATH')),
            network_enabled, sorted(protected_ports), str(host_sandbox_kind())]
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def _proven_exec_failure(result):
    return (result.get('launch_failed') and result.get('launch_stage') == 'exec' and
            result.get('launch_errno') in (errno.EACCES, errno.EPERM))


def _deterministic_start_failure(result, command):
    if result.get('launch_failed'): return _proven_exec_failure(result)
    error = result.get('error', '')
    if 'not available on this machine' in error: return True
    if 'could not be started' in error and 'Permission denied' in result.get('stderr', ''): return True
    # Exit codes alone are application results. Only a shell's own startup diagnostic
    # identifies its failure to launch a nested command.
    argv = parse_command(command)
    stderr = result.get('stderr', '').lower()
    return (Path(argv[0]).name in ('sh', 'bash', 'zsh', 'dash') and
            result.get('exit_code') in (126, 127) and
            any(marker in stderr for marker in ('command not found', ': not found', 'cannot execute', 'permission denied', 'operation not permitted')))


def _remember_infrastructure(key, stage, message):
    with _INFRA_LOCK:
        if len(_INFRA_FAILURES) >= 128: _INFRA_FAILURES.pop(next(iter(_INFRA_FAILURES)))
        _INFRA_FAILURES[key] = (stage, message)


def argument_list(args):
    """A program's extra arguments, as a list of text.

    A model sometimes sends the list as JSON text. Run as given, each character of that text became one
    argument: `python3 '[' '"' - c ...`. Any other single string is ambiguous (one argument, or a command line
    to split?) and is refused with the expected form."""
    expected = 'args must be a list of strings, for example ["-c", "print(1)"]'
    if args is None: return []
    if isinstance(args, str):
        if not args.strip(): return []
        try: decoded = json.loads(args)
        except ValueError:
            # The same list written with Python quoting ("\\'" inside a string) is not JSON, and is as unambiguous.
            try: decoded = ast.literal_eval(args)
            except (ValueError, SyntaxError, MemoryError, RecursionError): decoded = None
        if not isinstance(decoded, list): raise ValueError(expected + ', not one string.')
        args = decoded
    if not isinstance(args, (list, tuple)) or any(a is None or isinstance(a, (dict, list, tuple)) for a in args):
        raise ValueError(expected + '.')
    return [str(a) for a in args]


THEN_LIMIT = 10
THEN_KEYS = ('args', 'stdin', 'expect_output', 'expect_exit', 'terminal_actions')


def validate_then(then, terminal_rows=24, terminal_cols=80):
    """Further invocations of the entry in the same run copy: [{args, stdin, expect_output, expect_exit, terminal_actions}]."""
    if then is None or then == []: return []
    if not isinstance(then, list) or len(then) > THEN_LIMIT:
        raise ValueError(f'then must be a list of at most {THEN_LIMIT} invocations, for example [{{"args": ["list"], "expect_output": "milk"}}].')
    steps = []
    for i, item in enumerate(then, 1):
        if not isinstance(item, dict) or set(item) - set(THEN_KEYS):
            raise ValueError(f'then[{i}] must be an object with only {", ".join(THEN_KEYS)}, for example {{"args": ["list"], "expect_output": "milk"}}.')
        step = dict(args=argument_list(item.get('args')), stdin=item.get('stdin') or '', expect_output=item.get('expect_output') or '',
                    expect_exit=item.get('expect_exit', 0), terminal_actions=item.get('terminal_actions') or None)
        if not isinstance(step['stdin'], str) or not isinstance(step['expect_output'], str):
            raise ValueError(f'then[{i}]: stdin and expect_output are text.')
        if isinstance(step['expect_exit'], bool) or not isinstance(step['expect_exit'], int): raise ValueError(f'then[{i}]: expect_exit is a whole number.')
        if step['terminal_actions'] is not None:
            _terminal_module().validate(step['terminal_actions'], terminal_rows, terminal_cols)
            if step['stdin']: raise ValueError(f'then[{i}]: use terminal send actions instead of stdin in terminal mode.')
        steps.append(step)
    return steps


def _invocation_passed(result, expect_output, expect_exit, terminal_actions):
    output = result.get('stdout', '') + result.get('stderr', '')
    passed = not result.get('error') and result.get('exit_code') == int(expect_exit) and not result.get('timed_out') and (not expect_output or expect_output in output)
    if terminal_actions is not None:
        terminal = result.get('terminal') or {}
        observed = screen_observations(terminal)
        passed = passed and bool(observed) and all(x['passed'] for x in observed) and len(terminal.get('steps', [])) == len(terminal_actions) and all(x['passed'] for x in terminal.get('steps', []))
    return bool(passed)


def sandbox_refusals(report, copy):
    """Paths outside the run copy that the sandbox refused, as the program's output names them (a hard-coded /tmp, ~/...)."""
    text = ' '.join(str(x.get(k, '')) for x in [report] + list(report.get('then') or []) for k in ('stdout', 'stderr'))
    inside = (str(copy), os.path.realpath(copy))
    return list(dict.fromkeys(p for p in re.findall(r"Operation not permitted: '([^']+)'", text) if p.startswith('/') and not p.startswith(inside)))


WORKING_COPY_NOTE = ('This run used a disposable copy of the project, discarded afterwards: files it wrote are listed in files, not kept. '
                     'Separate run_program calls share no files; to test state kept between runs, list the next invocations in then.')


def run(site, program, args=(), stdin='', timeout=None, expect_output='', scratch=None, dossier=None, expect_exit=0, network_enabled=False, protected_ports=(), terminal_actions=None, terminal_rows=24, terminal_cols=80, environment_variables=None, observe_files=None, then=None, keep_files=None, keep_to=None):
    """Run a declared program from a disposable copy of `site`; return a report.

    `keep_files` are files the program writes (a report, an export) that are copied to `keep_to` before the copy is
    removed, so that they can be opened afterwards: report['kept_files'].

    Network is blocked by default; the host may opt this run in with network_enabled=True.
    `program` is the task's declaration: {'command', 'build_command'?}. `scratch` is the
    hidden folder that holds run copies (default: <site>/.runs). `dossier` adds the
    customer's attachments to a saved snapshot's copy (the live site already has them)."""
    observe_files=validate_observe_files(observe_files)
    keep_files=validate_observe_files(keep_files)
    environment_variables=validate_environment_variables(environment_variables)
    if type(network_enabled) is not bool: raise ValueError('Network access must be true or false.')
    then = validate_then(then, terminal_rows, terminal_cols)
    # An empty script asks for no interaction: an ordinary run, whose whole output is captured.
    if isinstance(terminal_actions,(list,tuple)) and not terminal_actions: terminal_actions=None
    if terminal_actions is not None:
        _terminal_module().validate(terminal_actions,terminal_rows,terminal_cols)
        if stdin: raise ValueError('Use terminal send actions instead of stdin in terminal mode.')
    argv = parse_command(program.get('command')) + argument_list(args)
    timeout = max(1, min(int(timeout or program.get('timeout_seconds') or DEFAULT_TIMEOUT), MAX_TIMEOUT))
    site = Path(site)
    base = Path(scratch) if scratch else site / '.runs'
    copy = base / uuid.uuid4().hex
    keep_copy = False
    try:
        copy.mkdir(parents=True)
        # What the copy holds before the program runs; files it adds or changes are reported back.
        before = _copy_tree(site, copy)
        before.update(_package_scope(site, copy))
        if dossier and Path(dossier).is_dir() and not (copy / 'dossier').exists():
            before.update({'dossier/' + rel: h for rel, h in _copy_tree(dossier, copy / 'dossier', skip=()).items()})
        contract = environment_contract(program.get('environment'))
        report = dict(command=shlex.join(argv), timeout_s=timeout, network_enabled=network_enabled,
                      environment=contract, environment_variable_names=sorted(environment_variables), infrastructure_cached=False)
        key = _environment_key(site, program, contract, before, network_enabled, protected_ports, [argv, stdin, expect_exit])
        launch_key = _launch_key(site, program, contract, before, network_enabled, protected_ports)
        # Preparation can depend on outside state and must run again on every request.
        has_preparation = bool(contract.get('setup_command') or program.get('build_command') or environment_variables)
        with _INFRA_LOCK:
            cached_launch = None if has_preparation else _LAUNCH_FAILURES.get(launch_key)
            cached = None if has_preparation else _INFRA_FAILURES.get(key)
        if cached_launch:
            report.update(passed=False, exit_code=None, timed_out=False, stdout='', stderr='', files=[],
                          error='The program could not start.', failure_class='infrastructure', failure_stage='run',
                          infrastructure_cached=True, infrastructure_retryable=False,
                          next_action='Repair the executable or sandbox access, then retry.')
            return report
        if cached:
            stage, message = cached
            report.update(passed=False, exit_code=None, timed_out=False, stdout='', stderr='', files=[],
                          error=message, failure_class='infrastructure', failure_stage=stage, infrastructure_cached=True, infrastructure_retryable=False)
            return report
        def infrastructure_failure(stage, message, deterministic=False):
            if deterministic and not has_preparation: _remember_infrastructure(key, stage, message)
            report.update(passed=False, exit_code=None, timed_out=False, stdout='', stderr='', files=[],
                          error=message, failure_class='infrastructure', failure_stage=stage, infrastructure_retryable=has_preparation or not deterministic)
            return report
        def pending_cleanup(stage, result):
            nonlocal keep_copy
            keep_copy = True
            # The child is sandboxed to the copy and cannot create this sibling.
            # Keep the marker across a server restart until an operator resolves it.
            marker_created = True
            try: (base / (copy.name + '.cleanup-pending')).touch(mode=0o600, exist_ok=True)
            except OSError: marker_created = False
            report.update(passed=False, exit_code=None, timed_out=bool(result.get('timed_out')),
                          stdout='', stderr='', files=[], cleanup_pending=True, scratch_retained=True,
                          scratch_path=str(copy), retention_marker_created=marker_created, failure_class='infrastructure', failure_stage=stage,
                          error='Process cleanup is still pending; the disposable workspace was retained.',
                          next_action=('Inspect and clean up the retained process and workspace after it exits.' if marker_created else
                                       'Retention marker could not be saved; move or protect the workspace before server restart.'))
            return _redact_environment(report,environment_variables)
        missing = missing_lock_files(contract, before)
        if missing: return infrastructure_failure('preflight', 'Environment lock file missing: ' + ', '.join(missing), deterministic=True)
        if contract.get('setup_command'):
            setup = _execute(parse_command(contract['setup_command']), copy, '', BUILD_TIMEOUT, network_enabled=network_enabled, protected_ports=protected_ports)
            report['setup'] = setup
            if setup.get('cleanup_pending'): return pending_cleanup('setup', setup)
            if setup.get('error') or setup['exit_code'] != 0 or setup['timed_out']:
                return infrastructure_failure('setup', 'The declared environment setup failed.', _deterministic_start_failure(setup, contract['setup_command']))
            before = manifest(copy, skip=())
        if contract.get('toolchain'):
            check = _execute(parse_command(contract['toolchain']), copy, '', BUILD_TIMEOUT, network_enabled=network_enabled, protected_ports=protected_ports)
            report['preflight'] = check
            if check.get('cleanup_pending'): return pending_cleanup('preflight', check)
            if check.get('error') or check['exit_code'] != 0 or check['timed_out']:
                return infrastructure_failure('preflight', 'The declared toolchain preflight failed.', _deterministic_start_failure(check, contract['toolchain']))
        if program.get('build_command'):
            build = _execute(parse_command(program['build_command']), copy, '', BUILD_TIMEOUT, network_enabled=network_enabled,protected_ports=protected_ports)
            report['build'] = dict(build, command=program['build_command'])
            if build.get('cleanup_pending'): return pending_cleanup('build', build)
            if build['exit_code'] != 0 or build['timed_out']:
                if build.get('error') or _deterministic_start_failure(build, program['build_command']): return infrastructure_failure('build', 'The program build could not start.', _deterministic_start_failure(build, program['build_command']))
                report.update(passed=False, exit_code=None, timed_out=False, stdout='', stderr='', files=[], error='The program could not be prepared: its build step failed.', failure_class='product', failure_stage='build')
                return report
            before = manifest(copy, skip=())   # build outputs are not what the program produced
        report.update(_execute(argv, copy, stdin, timeout, network_enabled=network_enabled,protected_ports=protected_ports,terminal_actions=terminal_actions,terminal_rows=terminal_rows,terminal_cols=terminal_cols,environment_variables=environment_variables,redact_environment=False))
        if report.get('cleanup_pending'): return pending_cleanup('run', report)
        if observe_files:
            report['file_observations'] = capture_file_observations(copy, observe_files)
            for observation in report['file_observations']:
                if 'text' in observation and _redact_environment(observation['text'], environment_variables) != observation['text']:
                    observation['text_redacted'] = True
        if report.get('error') or report.get('launch_failed') or (_deterministic_start_failure(report, program['command']) and report['exit_code'] != int(expect_exit)):
            detail = report.get('error') or 'The program could not start (exit %s).' % report['exit_code']
            execution = {k:report.get(k) for k in ('exit_code','timed_out','stdout','stderr','error','duration_s','sandbox')}
            if not has_preparation and _proven_exec_failure(report):
                with _INFRA_LOCK:
                    if len(_LAUNCH_FAILURES) >= 128: _LAUNCH_FAILURES.pop(next(iter(_LAUNCH_FAILURES)))
                    _LAUNCH_FAILURES[launch_key] = True
            result = infrastructure_failure('run', 'The program could not start.', _deterministic_start_failure(report, program['command']))
            result['next_action'] = 'Repair the executable or sandbox access, then retry.'
            result['execution'] = execution
            result['error'] = detail
            return _redact_environment(result,environment_variables)
        if then and _invocation_passed(report, expect_output, expect_exit, terminal_actions):
            # The same copy, a new process each time: what one invocation saved, the next one reads (a database, a file).
            command = parse_command(program.get('command'))
            report['then'] = []
            for number, step in enumerate(then, 2):
                result = _execute(command + step['args'], copy, step['stdin'], timeout, network_enabled=network_enabled, protected_ports=protected_ports,
                                  terminal_actions=step['terminal_actions'], terminal_rows=terminal_rows, terminal_cols=terminal_cols,
                                  environment_variables=environment_variables, redact_environment=False)
                if result.get('cleanup_pending'): return pending_cleanup('run', dict(result, timed_out=result.get('timed_out')))
                entry = dict(invocation=number, command=shlex.join(command + step['args']), exit_code=result.get('exit_code'), timed_out=result.get('timed_out', False),
                             duration_s=result.get('duration_s'), stdout=_clip(result.get('stdout', '')), stderr=_clip(result.get('stderr', '')),
                             expected_exit=int(step['expect_exit']), passed=_invocation_passed(result, step['expect_output'], step['expect_exit'], step['terminal_actions']))
                if step['expect_output']: entry['expected_output'] = step['expect_output']
                if result.get('error'): entry['error'] = result['error']
                if result.get('terminal'): entry['terminal'] = result['terminal']
                report['then'].append(entry)
                if not entry['passed']:
                    report['failed_invocation'] = number
                    break
            if observe_files: report['file_observations'] = capture_file_observations(copy, observe_files)
        after = manifest(copy, skip=())
        changed = sorted(p for p in after if before.get(p) != after[p])
        if keep_files and keep_to:
            report['kept_files'] = []
            for rel in keep_files:
                source = copy / rel
                if not source.is_file(): report['kept_files'].append(dict(path=rel, error='the program did not write this file')); continue
                if rel not in changed: report['kept_files'].append(dict(path=rel, unchanged=True, error='the program did not write or change this file: it was already in the project')); continue
                if source.stat().st_size > KEEP_BYTES: report['kept_files'].append(dict(path=rel, error=f'larger than {KEEP_BYTES // 1000000} MB')); continue
                target = Path(keep_to) / rel; target.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(source, target)
                report['kept_files'].append(dict(path=rel, bytes=source.stat().st_size))
        files = []
        for rel in changed[:50]:
            p = copy / rel
            entry = dict(path=rel, bytes=p.stat().st_size)
            if len(files) < 5 and p.stat().st_size <= 4000:
                try: entry['text'] = p.read_text()
                except UnicodeDecodeError: pass
            files.append(entry)
        report['files'] = files
        if len(changed) > 50: report['files_omitted'] = len(changed) - 50
        report['passed'] = _invocation_passed(report, expect_output, expect_exit, terminal_actions)
        if then and report['passed']:
            report['passed'] = len(report.get('then', [])) == len(then) and all(x['passed'] for x in report['then'])
            if not report['passed']:
                failed = report['then'][-1]
                report.update(failure_class='product', failure_stage='run',
                              next_action=f'Invocation {failed["invocation"]} ({failed["command"]}) failed after the earlier ones passed in the same copy: see then[{len(report["then"]) - 1}].')
            # One expected output checked across the invocations is output evidence for the whole check.
            checked = [x['expected_output'] for x in report.get('then', []) if x.get('expected_output') and x['passed']]
            if checked and not expect_output: report['expected_output'] = checked[-1]
        elif not report['passed']:
            report.update(failure_class='product', failure_stage='run')
            terminal=report.get('terminal') or {}
            failed=terminal.get('failed_action') or {}
            if terminal.get('literal_enter_escape') and not terminal.get('sent_enter'):
                report.update(failure_class='evaluation',failure_stage='terminal_input',next_action='Check the intended input. Use a press action with key Enter to submit; literal send text is never reinterpreted.')
            elif terminal.get('unsubmitted_input'):
                report.update(failure_class='evaluation',failure_stage='terminal_input',next_action='The last send typed text and nothing submitted it, so the program kept waiting for the line and was stopped. Add {"action":"press","key":"Enter"} after that send (send text is never reinterpreted), then end the session with its quit command and wait_exit.')
            elif failed.get('process_exited') and report['exit_code']==int(expect_exit) and not report['timed_out'] and all(x['passed'] for x in terminal.get('steps',[])[:-1]):
                report.update(failure_class='evaluation',failure_stage='terminal_input',next_action=f'The program exited by itself (exit code {report["exit_code"]}) before action {failed["index"]+1}, after every earlier step passed. Remove the input sent after its last output and end the script with wait_exit; this is not a product defect.')
            elif failed.get('action')=='wait_for' and failed.get('index')==0 and report.get('runner_terminated'):
                report.update(failure_class='evaluation',failure_stage='readiness',next_action='The expected ready screen was not observed. Inspect the captured screen and startup progress; use setup/build_command for preparation before timing interaction. This timeout alone does not locate a product defect.')
        report['expected_exit'] = int(expect_exit)
        if expect_output: report['expected_output'] = expect_output
        terminal=report.get('terminal') or {}
        script_done=terminal_actions is not None and not terminal.get('failed_action') and len(terminal.get('steps',[]))==len(terminal_actions)
        if report['timed_out'] and script_done:
            # Asking for a larger timeout here only made the next attempt wait longer for the same stop.
            report['note'] = (f'Stopped after {timeout} s: every terminal action passed, but the program was still running'
                              + (' after end-of-input (Ctrl+D) was sent' if terminal.get('end_of_input_sent') else '')
                              + '. End an interactive session with its quit command, then wait_exit; pass a larger timeout only if the program needs longer.')
        elif report['timed_out']: report['note'] = f'Stopped after {timeout} s; pass a larger timeout if the program needs longer.'
        elif terminal.get('end_of_input_sent'):
            report['note'] = ('The terminal script ended while the program was still running, so end-of-input (Ctrl+D) was sent, '
                              'as a closed stdin does in a run without a terminal. The exit code and any later output follow from it.')
        report['working_copy'] = WORKING_COPY_NOTE   # its own field: `note` stays for what needs acting on
        refused = sandbox_refusals(report, copy)
        if refused:
            report['sandbox_hint'] = (f'The sandbox refused {", ".join(refused[:3])}: a run may write only inside its copy of the project. '
                                      'Write temporary files under $TMPDIR (a private folder in the copy) or a relative path, not /tmp or a home folder.')
        return _redact_environment(report,environment_variables)
    finally:
        if not keep_copy: shutil.rmtree(copy, ignore_errors=True)


def clear_stale_runs(workspace):
    """Remove run copies left behind by an office that stopped mid-run."""
    base = Path(workspace) / '.runs'
    if base.is_symlink():
        try: base.unlink()
        except OSError: pass
        return
    if base.is_dir():
        for path in base.iterdir():
            if path.name.endswith('.cleanup-pending'): continue
            if (base / (path.name + '.cleanup-pending')).exists(): continue
            if path.is_dir() and not path.is_symlink(): shutil.rmtree(path, ignore_errors=True)
            else:
                try: path.unlink()
                except OSError: pass
        try: base.rmdir()
        except OSError: pass


def identity(program):
    """Bind execution evidence to the complete published declaration."""
    return hashlib.sha256(json.dumps(program,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def compact_report(report, run_id, trace_index):
    """Project a result for conversation and task evidence; full evidence stays in the run trace."""
    def compact(value, key='', terminal=False):
        if isinstance(value,str):
            if terminal and key in ('screen','text'): return value  # PTY geometry and action validation bound these.
            limit=2000
            if len(value)>limit:
                return value[:limit//2]+'\n… ['+str(len(value)-limit)+' characters omitted; full report in run trace] …\n'+value[-limit//2:]
            return value
        if isinstance(value,list): return [compact(v,terminal=terminal) for v in value]
        if isinstance(value,dict):
            return {k:compact(v,k,terminal or k=='terminal') for k,v in value.items()
                    if not (terminal and k=='transcript') and not (k=='stdout' and report.get('terminal') and value is report)}
        return value
    result=compact(report)
    for original, summary in zip(report.get('file_observations', []), result.get('file_observations', [])):
        if original.get('text') != summary.get('text'):
            summary.update(text_complete=False, text_omission='compact_report; retrieve full_report')
    if (report.get('terminal') or {}).get('input_only_assertions') or (report.get('terminal') or {}).get('input_only_observations'):
        result['evidence_warning']=report['terminal']['observation_note']
    result['full_report']=dict(run_id=run_id,trace_index=trace_index,
        access='project_info(run_id=ID, trace_index=N) reads the complete report; follow next_start_char for pages.')
    return result
