"""Human-owned POSIX terminal sessions. Agent and QA execution never uses this API."""
import atexit
import base64
from collections import deque
import hashlib
import os
from pathlib import Path
import secrets
import select
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time

HISTORY_BYTES = 2 * 1024 * 1024
PACKET_BYTES = 64 * 1024


def _size(cols, rows):
    if type(cols) is not int or type(rows) is not int or not 2 <= cols <= 500 or not 2 <= rows <= 200:
        raise ValueError('Terminal dimensions must be 2–500 columns and 2–200 rows.')
    return cols, rows


def _session_processes(session_id):
    """Job control puts foreground and background jobs in separate groups of one session."""
    try:
        result = subprocess.run(['ps', '-axo', 'pid='], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    for value in result.stdout.split():
        try:
            pid = int(value)
            if pid != os.getpid() and os.getsid(pid) == session_id: found.append(pid)
        except (ValueError, OSError): pass
    return found


class Session:
    def __init__(self, project_id, cwd, cols=100, rows=28, command='', shell=None):
        if os.name != 'posix': raise ValueError('Interactive terminals currently require macOS or Linux.')
        import fcntl
        import termios
        cols, rows = _size(cols, rows)
        self.id = secrets.token_hex(24)
        self.project_id, self.cwd, self.command = project_id, str(Path(cwd).resolve()), command
        self.shell = shell or os.environ.get('SHELL') or ('/bin/zsh' if Path('/bin/zsh').exists() else '/bin/bash')
        if not Path(self.shell).is_file(): raise ValueError('The configured user shell is unavailable.')
        self.cols, self.rows = cols, rows
        self.cond, self.input_lock = threading.Condition(), threading.Lock()
        self.chunks, self.start, self.end = deque(), 0, 0
        self.last_seen = time.monotonic()
        self.sequence, self.inputs, self.pending_input = 0, {}, None
        self.closed, self.finished = False, False
        self.master, slave = os.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))
        env = os.environ.copy()
        project_bin = Path(cwd) / '.venv' / 'bin'
        paths = ([str(project_bin)] if project_bin.is_dir() else []) + [str(Path(sys.executable).parent), env.get('PATH', '')]
        # Do not impersonate the Terminal/iTerm session that launched Office.
        env.pop('TERM_SESSION_ID',None); env.pop('ITERM_SESSION_ID',None)
        env.update(PATH=os.pathsep.join(paths), TERM='xterm-256color', TERM_PROGRAM='Atelier', COLORTERM='truecolor', COLUMNS=str(cols), LINES=str(rows))
        if project_bin.is_dir(): env['VIRTUAL_ENV'] = str(project_bin.parent)
        try:
            # setsid is done by Popen; a fresh helper acquires the controlling TTY before exec.
            # No Python preexec_fn or fork of this threaded server.
            self.proc = subprocess.Popen([sys.executable, '-I', str(Path(__file__).resolve()), '--child', self.shell],
                cwd=cwd, env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, close_fds=True)
        except Exception:
            os.close(self.master); raise
        finally: os.close(slave)
        os.set_blocking(self.master, False)
        self.reader = threading.Thread(target=self._read, daemon=True, name='terminal-'+self.id[:8]); self.reader.start()
        if command:
            try: self.write(command+'\r', 1)
            except Exception: self.close(); raise

    @property
    def running(self):
        return not self.closed and self.proc.poll() is None

    def metadata(self):
        with self.cond:
            return dict(id=self.id, project_id=self.project_id, cwd=self.cwd, shell=self.shell, command=self.command,
                        cols=self.cols, rows=self.rows, running=self.running, exit_code=self.proc.poll(),
                        sequence=self.sequence, start=self.start, next=self.end)

    def _read(self):
        try:
            while not self.closed:
                if not select.select([self.master], [], [], .2)[0]:
                    if self.proc.poll() is not None: break
                    continue
                try: data = os.read(self.master, PACKET_BYTES)
                except BlockingIOError: continue
                except OSError: break  # PTYs report EIO when their slave closes.
                if not data: break
                with self.cond:
                    self.chunks.append((self.end, data)); self.end += len(data)
                    while self.chunks and self.end-self.chunks[0][0] > HISTORY_BYTES:
                        start, chunk = self.chunks.popleft(); self.start = start+len(chunk)
                    self.cond.notify_all()
        finally:
            with self.cond: self.finished = True; self.cond.notify_all()

    def read(self, after, wait=1):
        if type(after) is not int or after < 0: raise ValueError('Invalid terminal output cursor.')
        with self.cond:
            self.last_seen = time.monotonic()
            if after > self.end: raise ValueError('Terminal output cursor is ahead of this session.')
            if after == self.end and self.running and not self.finished: self.cond.wait(wait)
            gap = after < self.start; cursor = max(after, self.start)
            data = bytearray()
            for start, chunk in self.chunks:
                if start+len(chunk) <= cursor: continue
                piece = chunk[max(0,cursor-start):max(0,cursor-start)+PACKET_BYTES-len(data)]
                data.extend(piece); cursor += len(piece)
                if len(data) >= PACKET_BYTES: break
            return dict(data=base64.b64encode(data).decode('ascii'), next=cursor, gap=gap,
                        running=self.running or not self.finished, exit_code=self.proc.poll())

    def write(self, data, sequence):
        if not isinstance(data, str) or len(data.encode('utf-8')) > PACKET_BYTES:
            raise ValueError('Send at most 64 KB of terminal input at a time.')
        if type(sequence) is not int or sequence < 1: raise ValueError('Terminal input needs a positive sequence number.')
        raw = data.encode('utf-8'); digest = hashlib.sha256(raw).hexdigest()
        with self.input_lock:
            if sequence <= self.sequence:
                if self.inputs.get(sequence) == digest: return dict(sequence=self.sequence)
                raise ValueError('Terminal input sequence changed or is too old. Reconnect before typing again.')
            if sequence != self.sequence+1: raise ValueError('Terminal input arrived out of order. Reconnect before typing again.')
            if not self.running: raise ValueError('This shell has ended. Start a new session.')
            # A partially delivered paste resumes at its byte offset on a retry. Never replay it.
            if self.pending_input and self.pending_input[:2] != (sequence, digest):
                raise ValueError('Retry the pending terminal input before sending more.')
            offset = self.pending_input[2] if self.pending_input else 0
            self.pending_input = (sequence, digest, offset)
            deadline = time.monotonic()+5
            while offset < len(raw):
                if not self.running: raise ValueError('The terminal closed while receiving input.')
                if time.monotonic() > deadline: raise ValueError('The terminal is not accepting input.')
                if not select.select([], [self.master], [], .2)[1]: continue
                try:
                    offset += os.write(self.master, raw[offset:offset+4096])
                    self.pending_input = (sequence, digest, offset)
                except BlockingIOError: continue
                except OSError as exc: raise ValueError('The terminal closed while receiving input.') from exc
            self.pending_input = None
            self.sequence = sequence; self.inputs[sequence] = digest
            if len(self.inputs) > 64: self.inputs.pop(min(self.inputs))
            self.last_seen = time.monotonic()
            return dict(sequence=sequence)

    def resize(self, cols, rows):
        import fcntl
        import termios
        cols, rows = _size(cols, rows)
        with self.cond:
            if self.closed: return self.metadata()
            fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))
            self.cols, self.rows = cols, rows; self.last_seen = time.monotonic()
        return self.metadata()

    def close(self):
        with self.cond:
            if self.closed: return
            self.closed = True; self.cond.notify_all()
        # Wait for an in-flight writer before closing its fd; never let fd reuse redirect input.
        with self.input_lock:
            # Include separate job-control groups, not just the interactive shell's group.
            processes = set(_session_processes(self.proc.pid)) | {self.proc.pid}
            for sig in (signal.SIGTERM, signal.SIGKILL):
                for pid in processes:
                    try:
                        if os.getsid(pid) == self.proc.pid: os.kill(pid, sig)
                    except OSError: pass
                try: self.proc.wait(timeout=.25)
                except subprocess.TimeoutExpired: pass
            self.reader.join(timeout=1)
            try: os.close(self.master)
            except OSError: pass



class Terminals:
    def __init__(self, lease=120, max_sessions=32):
        self.lock = threading.RLock(); self.sessions = {}; self.lease = lease; self.max_sessions = max_sessions
        self.stop = threading.Event(); self.watcher = None
        atexit.register(self.shutdown)

    def create(self, project_id, cwd, cols=100, rows=28, command='', shell=None):
        with self.lock:
            if self.stop.is_set(): raise ValueError('The office terminal service is stopping.')
            if sum(s.running for s in self.sessions.values()) >= self.max_sessions:
                raise ValueError('End another terminal session before starting a new one (32 live sessions).')
            session = Session(project_id,cwd,cols,rows,command,shell);self.sessions[session.id] = session
            if self.watcher is None:
                self.watcher = threading.Thread(target=self._reap, daemon=True, name='terminal-leases');self.watcher.start()
            return session.metadata()

    def get(self, session_id, project_id):
        with self.lock: session = self.sessions.get(session_id)
        if session is None or session.project_id != project_id: raise KeyError('Terminal session not found in this project.')
        return session

    def _reap(self):
        while not self.stop.wait(10):
            with self.lock: sessions = list(self.sessions.values())
            for session in sessions:
                if time.monotonic()-session.last_seen > self.lease:
                    session.close()
                    with self.lock: self.sessions.pop(session.id, None)

    def shutdown(self):
        self.stop.set()
        with self.lock: sessions = list(self.sessions.values()); self.sessions.clear()
        for session in sessions: session.close()


def launch_command(workspace, program, arguments=''):
    """Published programs remain argv-based; only the owner shell composes build && launch."""
    from theoffice.programs import parse_command
    if len(arguments) > PACKET_BYTES: raise ValueError('Program arguments are too long.')
    try: args = shlex.split(arguments)
    except ValueError as exc: raise ValueError('Check the program arguments: '+str(exc)) from exc
    local_bin = Path(workspace)/'.venv'/'bin'
    path = os.pathsep.join(([str(local_bin)] if local_bin.is_dir() else [])+[str(Path(sys.executable).parent),os.environ.get('PATH','')])
    def command(text, extra=()):
        argv = parse_command(text)+list(extra)
        if '/' not in argv[0]: argv[0] = shutil.which(argv[0],path=path) or argv[0]
        return shlex.join(argv)
    start = command(program['command'], args)
    return command(program['build_command'])+' && '+start if program.get('build_command') else start


if __name__ == '__main__' and sys.argv[1:2] == ['--child']:
    import fcntl
    import termios
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    os.tcsetpgrp(0, os.getpgrp())
    os.execv(sys.argv[2], [sys.argv[2], '-i'])
