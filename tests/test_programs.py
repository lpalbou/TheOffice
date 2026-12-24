"""Non-web deliverables: a declared program, run by QA and the customer in the OS sandbox."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.programs as programs
from theoffice.engine import Office
from theoffice.collaboration_policy import allowed_tools

CLI = '''import sys
name = sys.argv[1] if len(sys.argv) > 1 else "world"
data = sys.stdin.read().strip()
print(f"hello {name}")
if data: print("input:" + data)
open("report.txt", "w").write("report for " + name)
'''


class Runner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.site = Path(self.tmp.name) / 'site'; self.site.mkdir()
        (self.site / 'cli.py').write_text(CLI)

    def tearDown(self): self.tmp.cleanup()

    def test_runs_with_arguments_input_and_reports_produced_files(self):
        r = programs.run(self.site, {'command': 'python3 cli.py'}, ['Ada'], 'level 2', expect_output='hello Ada')
        self.assertTrue(r['passed'], r)
        self.assertEqual(r['exit_code'], 0)
        self.assertIn('input:level 2', r['stdout'])
        self.assertEqual(r['files'], [dict(path='report.txt', bytes=14, text='report for Ada')])
        self.assertFalse((self.site / 'report.txt').exists(), 'a run must never change the project')
        self.assertFalse((self.site / '.runs').exists() and any((self.site / '.runs').iterdir()))

    def test_expectation_mismatch_and_errors_fail(self):
        self.assertFalse(programs.run(self.site, {'command': 'python3 cli.py'}, expect_output='goodbye')['passed'])
        bad = programs.run(self.site, {'command': 'python3 missing.py'})
        self.assertFalse(bad['passed']); self.assertNotEqual(bad['exit_code'], 0)

    def test_timeouts_are_loud(self):
        (self.site / 'slow.py').write_text('import time\ntime.sleep(30)\n')
        r = programs.run(self.site, {'command': 'python3 slow.py'}, timeout=1)
        self.assertTrue(r['timed_out']); self.assertFalse(r['passed']); self.assertIn('Stopped after 1 s', r['note'])

    def test_failed_build_stops_the_run(self):
        r = programs.run(self.site, {'command': 'python3 cli.py', 'build_command': 'python3 -c "raise SystemExit(3)"'})
        self.assertFalse(r['passed']); self.assertEqual(r['build']['exit_code'], 3); self.assertEqual(r['stdout'], '')

    def test_the_program_is_confined_to_its_copy(self):
        target = self.site / 'cli.py'
        (self.site / 'escape.py').write_text(f'open({str(target)!r}, "w").write("tampered")\n')
        r = programs.run(self.site, {'command': 'python3 escape.py'})
        self.assertFalse(r['passed'], r)
        self.assertEqual(target.read_text(), CLI)

    def test_programs_get_no_office_secrets_and_no_network(self):
        import os, socket, threading
        os.environ['OFFICE_TEST_SECRET'] = 'do-not-leak'
        server = socket.socket(); server.bind(('127.0.0.1', 0)); server.listen(1)
        port = server.getsockname()[1]
        threading.Thread(target=lambda: server.accept(), daemon=True).start()
        (self.site / 'probe.py').write_text(
            'import os, socket, pathlib\n'
            'print("secret" if "OFFICE_TEST_SECRET" in os.environ else "clean")\n'
            f'try:\n    socket.create_connection(("127.0.0.1", {port}), timeout=3); print("network open")\n'
            'except OSError: print("network blocked")\n'
            'p = pathlib.Path.home() / ".cache" / "x"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text("ok"); print("home ok")\n')
        try:
            r = programs.run(self.site, {'command': 'python3 probe.py'})
        finally:
            os.environ.pop('OFFICE_TEST_SECRET'); server.close()
        self.assertEqual(r['stdout'].split(), ['clean', 'network', 'blocked', 'home', 'ok'], r)

    def test_network_opt_in_reaches_local_service_and_keeps_file_sandbox(self):
        import socket
        server=socket.socket();server.bind(('127.0.0.1',0));server.listen()
        port=server.getsockname()[1]
        (self.site/'probe.py').write_text(
            'import socket, pathlib\n'
            f'socket.create_connection(("127.0.0.1", {port}), timeout=3).close()\n'
            'print("connected")\n'
            f'try:\n    pathlib.Path({str(self.site/"cli.py")!r}).write_text("tampered")\n'
            'except PermissionError: print("files confined")\n')
        try:
            program={'command':'python3 probe.py','build_command':'python3 probe.py'}
            r=programs.run(self.site,program,network_enabled=True,expect_output='files confined')
            self.assertTrue(r['passed'],r)
            self.assertIn('connected',r['build']['stdout'])
            self.assertIn('files confined',r['build']['stdout'])
            self.assertTrue(r['network_enabled'])
            self.assertEqual((self.site/'cli.py').read_text(),CLI)
            blocked=programs.run(self.site,program)
            self.assertFalse(blocked['passed'],blocked)
        finally: server.close()

    def test_a_detached_child_cannot_hang_the_run(self):
        (self.site / 'detach.py').write_text('import subprocess, sys\nsubprocess.Popen(["sleep", "40"], start_new_session=True, stdout=sys.stdout)\nprint("started")\n')
        import time
        started = time.monotonic()
        r = programs.run(self.site, {'command': 'python3 detach.py'}, timeout=5)
        self.assertLess(time.monotonic() - started, 20, 'returned while the child still held the output')
        self.assertIn('started', r['stdout'])

    def test_output_survives_a_child_that_left_the_run_folder(self):
        (self.site / 'escapee.py').write_text('import subprocess, sys\nsubprocess.Popen(["sleep", "8"], cwd="/", start_new_session=True, stdout=sys.stdout)\nprint("parent output")\n')
        r = programs.run(self.site, {'command': 'python3 escapee.py'}, timeout=5)
        self.assertIn('parent output', r['stdout'])

    def test_a_detached_daemon_that_closed_its_output_is_stopped_with_the_run(self):
        import subprocess, time, uuid
        marker = f'30.{uuid.uuid4().int % 10**9}'   # a unique `sleep` argument to find the daemon by
        (self.site / 'daemon.py').write_text('import subprocess\n'
            f'subprocess.Popen(["sleep", "{marker}"], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n'
            'print("started")\n')
        try:
            r = programs.run(self.site, {'command': 'python3 daemon.py'}, timeout=5)
            self.assertIn('started', r['stdout'], r)
            deadline = time.monotonic() + 5
            while subprocess.run(['pgrep', '-f', 'sleep ' + marker], capture_output=True).returncode == 0 and time.monotonic() < deadline: time.sleep(0.1)
            self.assertNotEqual(subprocess.run(['pgrep', '-f', 'sleep ' + marker], capture_output=True).returncode, 0, 'the daemon outlived its run')
        finally:
            subprocess.run(['pkill', '-f', 'sleep ' + marker], capture_output=True)

    def test_build_outputs_are_not_reported_as_what_the_program_produced(self):
        (self.site / 'build.py').write_text('open("built.txt", "w").write("built")\n')
        r = programs.run(self.site, {'command': 'python3 cli.py', 'build_command': 'python3 build.py'}, ['Ada'])
        self.assertTrue(r['passed'], r); self.assertEqual(r['build']['exit_code'], 0)
        self.assertEqual([f['path'] for f in r['files']], ['report.txt'])

    def test_linux_bubblewrap_isolates_the_network(self):
        from types import SimpleNamespace
        from abstractcore.tools.sandbox import KIND_BWRAP
        argv = programs._isolate_network(SimpleNamespace(kind=KIND_BWRAP, label='bwrap'), ['/usr/bin/bwrap', '--ro-bind', '/', '/', '--', 'python3'])
        self.assertEqual(argv[:2], ['/usr/bin/bwrap', '--unshare-net'])
        with self.assertRaises(ValueError):
            programs._isolate_network(SimpleNamespace(kind='landlock', label='landlock'), ['python3'])

    def test_huge_output_is_capped(self):
        (self.site / 'loud.py').write_text('import sys\nsys.stdout.write("x" * 30_000_000)\n')
        r = programs.run(self.site, {'command': 'python3 loud.py'})
        self.assertLess(len(r['stdout']), programs.OUTPUT_LIMIT + 200); self.assertIn('#TRUNCATION', r['stdout'])

    def test_expected_exit_codes_allow_negative_tests(self):
        (self.site / 'strict.py').write_text('import sys\nprint("usage: strict.py NAME", file=sys.stderr)\nsys.exit(2)\n')
        self.assertTrue(programs.run(self.site, {'command': 'python3 strict.py'}, expect_exit=2, expect_output='usage')['passed'])
        self.assertFalse(programs.run(self.site, {'command': 'python3 strict.py'})['passed'])

    def test_the_declared_time_limit_applies(self):
        (self.site / 'slow.py').write_text('import time\ntime.sleep(3)\nprint("done")\n')
        self.assertTrue(programs.run(self.site, {'command': 'python3 slow.py', 'timeout_seconds': 10})['passed'])
        self.assertTrue(programs.run(self.site, {'command': 'python3 slow.py', 'timeout_seconds': 1})['timed_out'])

    def test_missing_interpreter_is_a_plain_error(self):
        r = programs.run(self.site, {'command': 'no-such-tool --help'})
        self.assertFalse(r['passed']); self.assertIn('not available', r['error'])

    def test_commands_are_argument_vectors(self):
        for bad in ('', '   ', 'python3 "unterminated'):
            with self.subTest(command=bad), self.assertRaises(ValueError):
                programs.parse_command(bad)
        r = programs.run(self.site, {'command': 'python3 cli.py'}, ['a; touch pwned'])
        self.assertIn('hello a; touch pwned', r['stdout']); self.assertFalse(any(f['path'] == 'pwned' for f in r['files']))


class OfficePrograms(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Tools')
        self.o.path('cli.py').write_text(CLI)
        self.t = self.o.create_task('Greeting CLI', owner='Linus', state='backlog')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def tools(self, agent, kind):
        run = dict(id=kind + '1', kind=kind, task_id=self.t['id'], task_version=self.t['version'], agent=agent, cancel=False, trace=[])
        return run, self.o.tools_for(self.o.agents[agent], run)

    def test_tools_expose_direct_final_file_observations(self):
        run, linus = self.tools('Linus', 'task')
        linus['publish_program']('python3 cli.py', 'Write a greeting report.')
        result=json.loads(linus['run_program'](observe_files=['cli.py','report.txt','missing.txt']))
        observed={row['path']:row for row in result['file_observations']}
        self.assertEqual(observed['report.txt']['text'],'report for world')
        self.assertTrue(observed['cli.py']['exists'])
        self.assertFalse(observed['missing.txt']['exists'])
        diagnostic=json.loads(linus['run_check']('python3 cli.py',observe_files=['report.txt']))
        self.assertEqual(diagnostic['file_observations'][0]['text'],'report for world')
        stored=run['trace'][diagnostic['full_report']['trace_index']]['report']
        self.assertTrue(stored['file_observations'][0]['text_complete'])

    def test_publish_then_qa_run_records_evidence_and_gates_the_verdict(self):
        _, linus = self.tools('Linus', 'task')
        linus['publish_program']('python3 cli.py', 'Pass a name; it greets that name and writes report.txt.')
        self.assertEqual(self.t['program']['command'], 'python3 cli.py')
        review, riley = self.tools('Riley', 'review')
        with self.assertRaisesRegex(ValueError, 'run_program'):
            riley['finish_review']('pass', 'Looks fine.')
        report = json.loads(riley['run_program'](['Mara'], '', 'hello Mara'))
        self.assertTrue(report['passed'])
        self.assertEqual(review['program_checks'][-1]['passed'], report['passed'])
        self.assertEqual(review['trace'][report['full_report']['trace_index']]['report'], review['program_checks'][-1])
        self.assertEqual(self.t['evidence'][-1]['kind'], 'program')
        riley['finish_review']('pass', 'Ran it with a name and checked the greeting.')
        self.assertEqual(review['verdict']['verdict'], 'pass')

    def test_room_network_setting_applies_to_qa_and_customer_runs(self):
        import socket
        server=socket.socket();server.bind(('127.0.0.1',0));server.listen()
        port=server.getsockname()[1]
        self.o.path('probe.py').write_text(
            'import socket\n'
            f'socket.create_connection(("127.0.0.1",{port}),timeout=2).close()\n'
            'print("connected")\n')
        try:
            _,linus=self.tools('Linus','task')
            linus['publish_program']('python3 probe.py','Check connectivity.')
            _,riley=self.tools('Riley','review')
            for enabled in (False,True,False):
                self.o.configure({'program_network_enabled':enabled})
                qa=json.loads(riley['run_program']([], '', 'connected'))
                customer=self.o.run_customer_program(self.t['id'])
                self.assertEqual(qa['passed'],enabled,qa)
                self.assertEqual(customer['passed'],enabled,customer)
                self.assertEqual(customer['network_enabled'],enabled)
        finally: server.close()

    def test_customer_runs_the_presented_snapshot_not_later_edits(self):
        _, linus = self.tools('Linus', 'task')
        linus['publish_program']('python3 cli.py', 'Pass a name.')
        self.t.update(state='review', review={'status': 'complete', 'verdict': 'pass', 'source_files': self.o.source_manifest()})
        shown = self.o.prepare_presentation(self.t['id'])
        self.assertNotIn('preview', shown); self.assertEqual(shown['program']['command'], 'python3 cli.py')
        self.o.path('cli.py').write_text('print("changed later")\n')
        frozen = self.o.run_customer_program(self.t['id'], 'Theo', '', shown['id'])
        live = self.o.run_customer_program(self.t['id'], 'Theo')
        self.assertIn('hello Theo', frozen['stdout']); self.assertIn('changed later', live['stdout'])
        self.assertEqual(set(self.o.workspace.joinpath('.runs').iterdir()) if self.o.workspace.joinpath('.runs').exists() else set(), set())

    def test_qa_pass_needs_an_assertion_and_customer_errors_stay_plain(self):
        _, linus = self.tools('Linus', 'task')
        linus['publish_program']('python3 cli.py', 'Pass a name.', timeout_seconds=30)
        self.assertEqual(self.t['program']['timeout_seconds'], 30)
        review, riley = self.tools('Riley', 'review')
        riley['run_program'](['Ada'])  # passes, but asserts nothing
        with self.assertRaisesRegex(ValueError, 'expect_output'):
            riley['finish_review']('pass', 'It ran.')
        self.assertLess(len(self.t['evidence'][-1]['result']), 4000)
        self.t['program']['command'] = 'no-such-tool'
        report = self.o.run_customer_program(self.t['id'], 'Ada')
        self.assertIn('not available', report['error'])
        self.assertTrue(any('could not complete' in e['text'] for e in self.o.events if e.get('kind') == 'error'))

    def test_theo_never_runs_programs(self):
        self.assertNotIn('run_program', allowed_tools(self.o.agents['Theo'], dict(kind='task')))

    def test_program_deliverables_can_be_accepted(self):
        self.t['program'] = dict(command='python3 cli.py', build_command='', instructions='Pass a name.')
        self.t.update(state='review', review={'status': 'complete', 'verdict': 'pass', 'source_files': self.o.source_manifest()})
        self.o.update_task(self.t['id'], {'state': 'done'})
        delivery = self.o.project['deliveries'][0]
        self.assertEqual(delivery['program']['command'], 'python3 cli.py')
        self.assertIn('hello Ana', self.o.run_customer_program(self.t['id'], 'Ana', '', delivery['id'])['stdout'])

    def test_program_tools_follow_the_web_tools_policy(self):
        theo = self.o.agents['Theo']
        self.assertNotIn('publish_program', allowed_tools(theo, dict(kind='task')))
        self.assertIn('run_program', allowed_tools(self.o.agents['Riley'], dict(kind='review')))
        self.assertNotIn('run_program', allowed_tools(self.o.agents['Riley'], dict(kind='meeting')))
        with self.assertRaises(ValueError):
            self.o.set_agent('Theo', tools=theo['tools'] + ['publish_program'])

    def test_saved_projects_gain_program_tools(self):
        path = self.o.workspace / '.office.json'
        data = json.loads(path.read_text()); data.pop('program_tools_version')
        for agent in data['agents'].values(): agent['tools'] = [t for t in agent['tools'] if t not in ('run_program', 'publish_program')]
        path.write_text(json.dumps(data))
        reopened = Office(self.tmp.name); reopened.open_project(self.o.project['id'])
        self.assertIn('run_program', reopened.agents['Riley']['tools'])
        self.assertIn('publish_program', reopened.agents['Linus']['tools'])
        self.assertNotIn('publish_program', reopened.agents['Theo']['tools'])
        reopened.pool.shutdown(wait=True); reopened.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()
