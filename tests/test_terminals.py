"""Real host PTY behavior, project isolation, byte replay and sequenced input."""
import base64
import os
from pathlib import Path
import shlex
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.terminals import Terminals,launch_command
class TerminalsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve();self.broker=Terminals()
        with patch.dict(os.environ,{'HISTFILE':os.devnull}):self.meta=self.broker.create('alpha',self.root,shell='/bin/bash')
        self.session=self.broker.get(self.meta['id'],'alpha')
    def tearDown(self):self.broker.shutdown();self.tmp.cleanup()
    def send(self,text):return self.session.write(text,self.session.sequence+1)
    def output(self):
        cursor=0;out=b''
        while True:
            r=self.session.read(cursor,0);out+=base64.b64decode(r['data'])
            if cursor==r['next']:return out.decode(errors='replace')
            cursor=r['next']
    def until(self,text):
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            value=self.output()
            if text in value:return value
            time.sleep(.025)
        self.fail(f'Missing {text!r}: {value!r}')
    def test_interactive_tty_cwd_resize_unicode_and_ctrl_c(self):
        self.send("mkdir child; cd child; printf 'LOCATION:'; pwd\r");self.until('LOCATION:'+str(self.root/'child'))
        self.session.resize(111,37);self.send("printf 'SIZE:'; stty size\r");self.until('SIZE:37 111')
        self.send(f"{shlex.quote(sys.executable)} -c 'import sys; print(\"TTY:\",sys.stdin.isatty()); print(\"héllo 🌿\"); print(\"ANSWER:\"+input(\"Name? \"))'\r")
        self.until('TTY: True');self.send('Ada\r');self.until('ANSWER:Ada')
        self.send('sleep 30\r');time.sleep(.1);self.send('\x03');self.send("printf '\\nAFTER_INTERRUPT\\n'\r");self.until('\r\nAFTER_INTERRUPT\r\n')
    def test_input_retry_does_not_execute_twice_and_project_scope(self):
        raw="printf x >> counter; printf '\\nSAVED\\n'\r";seq=self.session.sequence+1
        self.session.write(raw,seq);self.session.write(raw,seq);self.until('\r\nSAVED\r\n')
        self.assertEqual((self.root/'counter').read_text(),'x')
        with self.assertRaises(ValueError):self.session.write('changed',seq)
        with self.assertRaises(ValueError):self.session.write('next',seq+2)
        with self.assertRaises(KeyError):self.broker.get(self.meta['id'],'beta')
    def test_retry_resumes_partial_write_at_byte_offset(self):
        # Simulate an OS write followed by a stalled transport, then retry the same packet.
        import theoffice.terminals as terminals
        original=os.write;calls=[];now=[0]
        def write(fd,data):
            calls.append(bytes(data));result=original(fd,data[:2]);now[0]=10;return result
        with patch.object(terminals.time,'monotonic',side_effect=lambda:now[0]),patch.object(terminals.os,'write',side_effect=write):
            with self.assertRaisesRegex(ValueError,'not accepting'):self.send('echo partial\r')
        self.assertEqual(self.session.pending_input[2],2)
        self.send('echo partial\r');self.until('\r\npartial\r\n')
        self.assertEqual(len(calls),1)
    def test_bounded_byte_replay_and_validation(self):
        with patch('theoffice.terminals.HISTORY_BYTES',200):
            self.send(f"{shlex.quote(sys.executable)} -c 'print(\"a\"*15000)'\r")
            deadline=time.monotonic()+4
            while self.session.end<15000 and time.monotonic()<deadline:time.sleep(.02)
            p=self.session.read(0,0);self.assertTrue(p['gap']);self.assertGreater(p['next'],0)
        for bad in [-1,True,'0']:
            with self.assertRaises(ValueError):self.session.read(bad,0)
        with self.assertRaises(ValueError):self.session.read(self.session.end+1,0)
        with self.assertRaises(ValueError):self.session.resize(True,40)
    def test_session_limit_and_shutdown_kills_jobs(self):
        self.broker.max_sessions=1
        with self.assertRaises(ValueError):self.broker.create('alpha',self.root)
        self.send("sleep 60 & echo $! > child.pid\r")
        deadline=time.monotonic()+3
        while not (self.root/'child.pid').exists() and time.monotonic()<deadline:time.sleep(.02)
        pid=int((self.root/'child.pid').read_text());self.broker.shutdown()
        self.assertIsNotNone(self.session.proc.poll())
        with self.assertRaises(ProcessLookupError):os.kill(pid,0)
    def test_disconnected_lease_reaps_session(self):
        other=Terminals(lease=.01);other.sessions[self.session.id]=self.session
        self.session.last_seen=time.monotonic()-10
        with patch.object(other.stop,'wait',side_effect=[False,True]):other._reap()
        self.assertFalse(self.session.running);self.assertEqual(other.sessions,{})
        other.shutdown()

    def test_launch_quotes_arguments_without_shell_expansion(self):
        cmd=launch_command(self.root,{'command':'python3 cli.py','build_command':'python3 build.py'},"'$(touch bad)' '; echo escaped'")
        self.assertIn(' && ',cmd);self.assertIn("'$(touch bad)'",cmd);self.assertIn("'; echo escaped'",cmd)
        self.assertFalse((self.root/'bad').exists())
if __name__=='__main__':unittest.main()
