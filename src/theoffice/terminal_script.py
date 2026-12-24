"""Bounded scripted PTY for programs already wrapped by the Office sandbox."""
import errno
import math
import fcntl
import os
import pty
import select
import signal
import struct
import subprocess
import sys
import termios
import time

import pyte

MAX_INPUT = 4096
MAX_TRANSCRIPT = 20000
from theoffice.terminal_keys import KEYS, MAX_ACTIONS
REAP_TIMEOUT = 1
# A finished script types nothing more. After this long without output, a program that is still running is told
# so with end-of-input, as a closed stdin tells it in a run without a terminal.
END_OF_INPUT_QUIET = .5
# Text typed by the last send and never submitted: a program still silent this long after end-of-input waits
# for a line that will not come, so the rest of the timeout would be spent on nothing.
UNSUBMITTED_GRACE = 3


def _bounded_reap(proc):
    try:
        proc.wait(timeout=REAP_TIMEOUT)
        return False
    except subprocess.TimeoutExpired:
        return True

# This fresh process acquires the terminal before execing the sandbox wrapper.
# Never run a preexec_fn in the threaded Office server.
_LAUNCH = '''import fcntl, os, sys, termios
os.setsid()
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
os.execvpe(sys.argv[1], sys.argv[1:], os.environ)
'''


class _ControlStringFilter:
    """Hide unsupported control-string payloads, never ordinary terminal text.

    pyte handles CSI/OSC but treats APC (including Kitty graphics probes),
    DCS, PM and SOS payloads as printable text. Keep framing across reads.
    Raw C1 controls are recognized only outside UTF-8 continuation bytes;
    Unicode decoded from UTF-8 must not be reinterpreted as terminal controls.
    See https://invisible-island.net/xterm/ctlseqs/ctlseqs.html .
    """
    def __init__(self):
        self.mode = None
        self.escape = False
        self.utf8_remaining = 0

    def feed(self, data):
        out = bytearray()
        for byte in data:
            continuation = self.utf8_remaining and 0x80 <= byte <= 0xbf
            if continuation:
                self.utf8_remaining -= 1
            else:
                self.utf8_remaining = (1 if 0xc2 <= byte <= 0xdf else
                                       2 if 0xe0 <= byte <= 0xef else
                                       3 if 0xf0 <= byte <= 0xf4 else 0)
            if self.mode:
                # OSC is passed intact to pyte; the other strings are ignored.
                if self.mode == 'osc': out.append(byte)
                if byte in (0x18, 0x1a) or (byte == 0x9c and not continuation) or (self.escape and byte == 0x5c) or (self.mode == 'osc' and byte == 7):
                    self.mode = None
                    self.escape = False
                else:
                    self.escape = byte == 0x1b
                continue
            if self.escape:
                self.escape = False
                if byte == 0x1b:
                    self.escape = True
                    continue
                if byte in b'PX^_':
                    self.mode = 'ignore'
                    continue
                out.append(0x1b)
                if byte == 0x5d:
                    self.mode = 'osc'
            elif byte == 0x1b:
                self.escape = True
                continue
            elif not continuation and byte in (0x90, 0x98, 0x9e, 0x9f):
                self.mode = 'ignore'
                continue
            out.append(byte)
        return bytes(out)


def validate(actions, rows, cols):
    if not isinstance(actions,list) or not 1 <= len(actions) <= MAX_ACTIONS: raise ValueError(f'Terminal script must have 1–{MAX_ACTIONS} actions.')
    if type(rows) is not int or type(cols) is not int or not (5 <= rows <= 100 and 20 <= cols <= 240): raise ValueError('Terminal size must be 5–100 rows by 20–240 columns.')
    for item in actions:
        if not isinstance(item,dict) or item.get('action') not in ('send','press','wait_for','assert_screen','wait_exit'): raise ValueError('Unknown terminal action.')
        action=item['action']
        if action=='press' and item.get('key') not in KEYS: raise ValueError('Terminal press needs key: '+', '.join(KEYS))
        if action in ('send','wait_for','assert_screen') and (not isinstance(item.get('text'),str) or not item['text'] or len(item['text'].encode())>MAX_INPUT): raise ValueError('Terminal text must be nonempty and at most 4096 bytes.')
        if action in ('wait_for','wait_exit') and (type(item.get('timeout',5)) not in (int,float) or not math.isfinite(item.get('timeout',5)) or item.get('timeout',5)<=0): raise ValueError('Terminal waits must be positive finite seconds; the program timeout bounds the entire script.')


def execute(wrapped, cwd, env, timeout, launch_write, actions, rows, cols, extra_fds=()):
    master, slave=pty.openpty()
    proc=None; start=time.monotonic(); deadline=start+timeout
    assertions=[]; observations=[]; steps=[]; transcript=bytearray(); sent_input=bytearray(); timed_out=False
    exit_code_before_cleanup=None;runner_terminated=False;failed_action=None;cleanup_pending=False
    screen=pyte.Screen(cols,rows); stream=pyte.ByteStream(screen)
    control_strings=_ControlStringFilter()
    end_of_input=b'\x04'; end_of_input_sent=False; unsubmitted=False; unsubmitted_input=False
    # Output read from the PTY but not drawn yet. It is drawn at most one screenful at a time and the awaited
    # condition is checked in between, so text is seen while it is on the screen: a burst longer than the
    # screen used to scroll past it between two checks.
    pending=bytearray()
    def snapshot(): return '\n'.join(screen.display).rstrip()
    def on_screen(text):
        # A row is as wide as the terminal, so a line the terminal wrapped is whole when rows are joined bare.
        return text in snapshot() or text in ''.join(screen.display)
    def draw(condition):
        while pending:
            cut=used=0
            while cut<len(pending):
                end=pending.find(b'\n',cut); end=len(pending) if end<0 else end+1
                need=max(1,-(-(end-cut)//cols))
                if cut and used+need>rows-1: break
                used+=need; cut=end
            piece=bytes(pending[:cut]); del pending[:cut]
            stream.feed(piece)
            if condition(): return True
        return False
    def take():
        """Move available output into `pending`. False when the terminal has closed."""
        try: chunk=os.read(master,65536)
        except BlockingIOError: return True
        except OSError as exc:
            if exc.errno==errno.EIO: return False
            raise
        if not chunk: return False
        pending.extend(control_strings.feed(chunk))
        transcript.extend(chunk)
        if len(transcript)>MAX_TRANSCRIPT: del transcript[:-MAX_TRANSCRIPT]
        return True
    def read_until(end, condition, wait_for_exit=False):
        def on_eof():
            if wait_for_exit and proc.poll() is None:
                remaining=min(end,deadline)-time.monotonic()
                if remaining > 0:
                    try: proc.wait(timeout=remaining)
                    except subprocess.TimeoutExpired: pass
            return condition()
        while not (condition() or draw(condition)):
            left=min(end,deadline)-time.monotonic()
            if left <= 0: return False
            ready,_,_=select.select([master],[],[],min(left,.1))
            if not ready:
                if proc.poll() is not None: return condition()
                continue
            if not take(): return draw(condition) or on_eof()
        return True
    try:
        fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',rows,cols,0,0))
        attrs=termios.tcgetattr(slave);attrs[3] &= ~termios.ECHO;termios.tcsetattr(slave,termios.TCSANOW,attrs)
        if isinstance(attrs[6][termios.VEOF],bytes) and attrs[6][termios.VEOF] not in (b'',b'\x00',b'\xff'): end_of_input=attrs[6][termios.VEOF]
        env=dict(env,TERM='xterm-256color');env.pop('NO_COLOR',None)
        proc=subprocess.Popen([sys.executable,'-I','-S','-c',_LAUNCH,*wrapped],cwd=str(cwd),env=env,stdin=slave,stdout=slave,stderr=slave,pass_fds=(launch_write,)+tuple(extra_fds))
        os.close(slave);slave=None
        os.set_blocking(master,False)
        for index,item in enumerate(actions):
            action=item['action']; text=item.get('text',''); ok=True
            if action in ('send','press'):
                data=(KEYS[item['key']] if action=='press' else text).encode(); sent=0
                while sent<len(data):
                    left=deadline-time.monotonic()
                    if left<=0: ok=False;timed_out=True;break
                    # Read while writing. A program whose output nobody reads fills the PTY, stops reading its
                    # input, and a run of sends then stalled here until the deadline.
                    readable,ready,_=select.select([master],[master],[],min(left,.1))
                    if readable and not take(): ok=False;break
                    if not ready:
                        if proc.poll() is not None: ok=False;break
                        continue
                    try:
                        count=os.write(master,data[sent:]);sent_input.extend(data[sent:sent+count]);sent+=count
                    except BlockingIOError: continue
                    except OSError: ok=False;break
                # Only as the script's last word: text followed by further passing steps was evidently taken.
                if ok: unsubmitted=action=='send' and index==len(actions)-1 and not data.endswith((b'\r',b'\n'))
            elif action=='wait_for': ok=read_until(time.monotonic()+item.get('timeout',5),lambda:on_screen(text))
            elif action=='assert_screen':
                read_until(time.monotonic()+.05,lambda:False)
                ok=on_screen(text)
            elif action=='wait_exit': ok=read_until(time.monotonic()+item.get('timeout',5),lambda:proc.poll() is not None,wait_for_exit=True)
            if action in ('wait_for','assert_screen'):
                observation=dict(action=action,index=index,text=text,passed=ok,after_input=bool(sent_input),matches_prior_input=text in sent_input.decode('utf-8','replace'))
                observations.append(observation)
                if action=='assert_screen': assertions.append(dict(observation))
            steps.append(dict(action=action,passed=ok,**({'key':item['key']} if action=='press' else {})))
            if not ok:
                reasons={'wait_exit':'Process did not exit during the wait. wait_exit only observes exit; interactive applications may require a quit action first.',
                         'wait_for':'Expected screen text was not observed before the wait ended.',
                         'assert_screen':'Expected text was not present on the observed screen.',
                         'send':'Terminal input could not be fully sent before the process exited or the deadline.',
                         'press':'Terminal key could not be sent before the process exited or the deadline.'}
                failed_action=dict(index=index,action=action,reason=reasons[action])
                if action in ('send','press') and proc.poll() is not None:
                    # Input after the program ended by itself: the script's mistake, not the program's.
                    failed_action.update(process_exited=True,exit_code=proc.returncode,
                                         reason=f'The program had already exited (exit code {proc.returncode}) before this input, so there was nothing to type into.')
                timed_out = timed_out or time.monotonic()>=deadline
                break
        if proc.poll() is None and all(step['passed'] for step in steps):
            # The script is over and the program is not. Keep reading: a program with output still to write
            # blocks on a full PTY and never exits. Waiting without reading stopped it at the timeout and lost
            # everything after the last awaited text.
            quiet_since=time.monotonic(); open_terminal=True
            while proc.poll() is None:
                left=deadline-time.monotonic()
                if left<=0: timed_out=True;break
                if not open_terminal:
                    try: proc.wait(timeout=left)
                    except subprocess.TimeoutExpired: timed_out=True
                    break
                ready,_,_=select.select([master],[],[],min(left,.1))
                if ready:
                    open_terminal=take(); draw(lambda:False); quiet_since=time.monotonic()
                elif not end_of_input_sent and time.monotonic()-quiet_since>=END_OF_INPUT_QUIET:
                    # An interactive prompt left open used to run out the whole timeout and fail the check.
                    end_of_input_sent=True; quiet_since=time.monotonic()
                    try: os.write(master,end_of_input)
                    except OSError: pass
                elif end_of_input_sent and unsubmitted and time.monotonic()-quiet_since>=UNSUBMITTED_GRACE:
                    unsubmitted_input=True;break
        if proc.poll() is not None:
            # What the program wrote just before exiting is still in the PTY.
            drained=time.monotonic()+.5
            while time.monotonic()<drained and select.select([master],[],[],.02)[0] and take(): pass
        draw(lambda:False)
    finally:
        if proc:
            exit_code_before_cleanup=proc.poll()
            try:
                os.killpg(proc.pid,signal.SIGKILL)
                runner_terminated=exit_code_before_cleanup is None
            except OSError:pass
            if proc.poll() is None: cleanup_pending=_bounded_reap(proc)
        if slave is not None:os.close(slave)
        os.close(master)
    passing=[item for item in assertions if item['passed']]
    input_only=bool(passing) and all(item['matches_prior_input'] for item in passing)
    after_input=[item for item in observations if item['passed'] and item['after_input']]
    input_only_observations=bool(after_input) and all(item['matches_prior_input'] for item in after_input)
    note=('All passing screen assertions match a substring of text sent as input, including any answer quoted in the prompt; they may only establish input display, not a response. To test a response, ask a question or transformation without putting the expected answer in the input, then assert the result. Input assertions can still test input widgets.' if input_only else '')
    if input_only_observations and not note:
        note='All passing screen observations after input match text sent as input; they establish input display, not a response. Use wait_for or assert_screen for a result absent from the input. Readiness and static text alone do not establish a response.'
    # Report bytes actually sent; do not reinterpret deliberate literal text.
    literal_enter_escape=any(value in sent_input for value in (b'\\r', b'\\n'))
    sent_enter=b'\r' in sent_input or b'\n' in sent_input
    if literal_enter_escape and not sent_enter:
        note += (' Input contained literal backslash-r or backslash-n characters, but no carriage return or newline. '
                 'This does not press Enter. If submission was intended, send an actual carriage return or newline '
                 'in the decoded text and rerun the check before concluding that terminal input is broken.')
    return dict(exit_code=proc.returncode,exit_code_before_cleanup=exit_code_before_cleanup,runner_terminated=runner_terminated,cleanup_pending=cleanup_pending,
                termination_origin='runner_cleanup' if runner_terminated else 'process_exit',
                timed_out=timed_out,duration_s=round(time.monotonic()-start,2),
                stdout=transcript.decode('utf-8','replace'),stderr='',terminal=dict(rows=rows,cols=cols,screen=snapshot(),
                transcript=transcript.decode('utf-8','replace'),assertions=assertions,observations=observations,steps=steps,failed_action=failed_action,end_of_input_sent=end_of_input_sent,unsubmitted_input=unsubmitted_input,input_only_assertions=input_only,input_only_observations=input_only_observations,sent_enter=sent_enter,literal_enter_escape=literal_enter_escape,observation_note=note))
