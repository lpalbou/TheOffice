"""Throughput (0340): a restart is harmless (a revision it cut continues by itself, tasks an older build parked resume, a
customer message it cut off is read again, and the office stops gracefully: runs under way finish, nothing new starts);
Riley reviews the longest-waiting work first, a customer's correction before the rest; an internal deliverable on disk
under QA is an input for the work built on it, and a failed verdict afterwards is reported, not re-blocking."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from theoffice.engine import Office, OfficeRooms
from theoffice.collaboration_policy import RESTART_PARKED, DRAIN_REFUSAL, customer_correction, interrupted_revision_stage
from theoffice.context_packets import status_digest
import theoffice.server as server


def response(content='Done.'):
    return SimpleNamespace(content=content, tool_calls=[], finish_reason='stop', metadata={})


class Slow:
    """Every turn takes `seconds` and ends the run."""
    def __init__(self, seconds=.2): self.seconds, self.calls = seconds, []

    def generate(self, *args, **kwargs):
        self.calls.append(kwargs['messages'][0]['content']); time.sleep(self.seconds); return response()


class ReadySlow(Slow):
    def generate(self, *args, **kwargs):
        self.calls.append(kwargs['messages'][0]['content']); time.sleep(self.seconds)
        return SimpleNamespace(content='', tool_calls=[dict(name='report_progress', arguments=dict(status='ready', summary='Loader complete.', next_step='Review the loader.'), call_id='ready')], finish_reason='stop', metadata={})


def revision(*stages, status=None, author='Riley', detail=''):
    """A revision whose timeline went through `stages`; `status` (default: the last stage) with `detail` on the last entry."""
    timeline = [dict(time='2026-11-10T22:00:00+00:00', stage=s, agent='Office') for s in stages]
    if detail: timeline[-1]['detail'] = detail
    return dict(id='r1', number=1, feedback='Fix the frame normalizer.', author=author, owner='Linus', status=status or stages[-1],
                epoch=0, timeline=timeline, implementation='', review='', discussion=[])


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.offices = []
        self.o = self.office(); self.o.new_project('Game')

    def office(self, llm=None):
        o = Office(self.tmp.name, llm=llm or object()); self.offices.append(o); return o

    def tearDown(self):
        for o in self.offices: o.pool.shutdown(wait=True); o.preview_sites.shutdown()
        self.tmp.cleanup()

    def reopen(self, llm=None):
        """The office restarts: what was saved is opened by a new office."""
        self.o._save(); again = self.office(llm); again.open_project(self.o.project['id'], select=False); return again

    def record(self, o):
        started = []
        o._start = lambda a, prompt, kind, task_id=None, extra=None, defer=False: started.append((a['name'], kind, task_id, prompt)) or {'id': f'run{len(started)}'}
        return started


class RestartsAreHarmless(Room):
    def test_a_revision_cut_by_restart_uses_saved_feedback_without_mandatory_meeting(self):
        t = self.o.create_task('Input module', owner='Linus', state='todo'); t['revisions'] = [revision('queued', 'discussing')]
        again = self.reopen(); saved = again.task(t['id'])
        self.assertEqual((saved['state'], saved['error'], saved['revisions'][-1]['status']), ('todo', '', 'queued'))
        started=self.record(again); again.tick(.1)
        self.assertEqual(again.meetings, [])
        self.assertTrue(any(name=='Linus' and kind=='task' and tid==t['id'] for name,kind,tid,_ in started))
        self.assertEqual(saved['revisions'][-1]['status'], 'queued_implementation')

    def test_an_implementation_cut_by_a_restart_stays_in_todo_and_its_owner_continues_with_the_note(self):
        t = self.o.create_task('Input module', owner='Linus', state='todo'); t.update(state='ongoing', revisions=[revision('queued', 'discussing', 'queued_implementation', 'implementing')])
        self.o.runs['r'] = dict(id='r', agent='Linus', kind='task', status='running', task_id=t['id'], task_version=t['version'], trace=[])
        waiting = self.o.create_task('Collision module', owner='Linus', state='todo'); waiting['revisions'] = [revision('queued', 'discussing', 'queued_implementation')]
        again = self.reopen(); saved = again.task(t['id'])
        self.assertEqual((saved['state'], saved['revisions'][-1]['status'], saved['error']), ('todo', 'queued_implementation', ''))
        self.assertEqual((again.task(waiting['id'])['state'], again.task(waiting['id'])['revisions'][-1]['status']), ('todo', 'queued_implementation'))
        started = self.record(again); again.tick(.1)
        self.assertEqual(started[0][:3], ('Linus', 'task', t['id']))
        self.assertIn('follows an office restart', started[0][3])

    def test_qa_cut_by_a_restart_runs_again(self):
        t = self.o.create_task('Input module', owner='Linus', state='todo'); t.update(state='review', review={'status': 'running'}, revisions=[revision('bringing_to_board', 'reviewing')])
        saved = self.reopen().task(t['id'])
        self.assertEqual((saved['state'], saved['review']['status'], saved['revisions'][-1]['status']), ('review', 'pending', 'reviewing'))

    def test_tasks_an_earlier_build_parked_at_a_restart_resume_on_load(self):
        # GPT #4 and #18 (a meeting cut), #11 and #13 (an implementation queued) at the audit; a team hold keeps its task parked.
        stop = 'Interrupted by restart; resume explicitly.'
        meeting = self.o.create_task('Deterministic simulation', owner='Linus', state='backlog')
        meeting.update(error=RESTART_PARKED, revisions=[revision('queued', 'discussing', 'stopped', detail=stop)])
        queued = self.o.create_task('Architecture re-review', owner='Riley', state='backlog')
        queued.update(error=RESTART_PARKED, revisions=[revision('queued', 'discussing', 'queued_implementation', 'stopped', detail=stop)])
        cut = self.o.create_task('Entities module', owner='Linus', state='backlog')   # an implementation cut, then parked
        cut.update(error=RESTART_PARKED, revisions=[revision('queued', 'discussing', 'queued_implementation', 'implementing', 'stopped', detail=stop)])
        held = self.o.create_task('Combat module', owner='Linus', state='backlog')
        held.update(error=RESTART_PARKED, team_hold='Mara decides the module boundary first.', revisions=[revision('queued', 'discussing', 'stopped', detail=stop)])
        other = self.o.create_task('Stopped by the customer', owner='Linus', state='backlog')
        other.update(error='Stopped by user.', revisions=[revision('queued', 'implementing', 'stopped', detail='Stopped by user.')])
        again = self.reopen()
        self.assertEqual((again.task(meeting['id'])['state'], again.task(meeting['id'])['error'], again.task(meeting['id'])['revisions'][-1]['status']), ('todo', '', 'queued'))
        self.assertEqual((again.task(queued['id'])['state'], again.task(queued['id'])['revisions'][-1]['status']), ('todo', 'queued_implementation'))
        self.assertEqual((again.task(cut['id'])['state'], again.task(cut['id'])['revisions'][-1]['status']), ('todo', 'queued_implementation'))
        self.assertIn('follows an office restart', again.task(cut['id'])['restart_note'])                  # continue from the saved files
        self.assertNotIn('restart_note', again.task(queued['id']))                                          # nothing of it was under way
        self.assertEqual((again.task(held['id'])['state'], again.task(held['id'])['revisions'][-1]['status']), ('backlog', 'stopped'))
        self.assertEqual((again.task(other['id'])['state'], again.task(other['id'])['revisions'][-1]['status']), ('backlog', 'stopped'))
        said = [e['task_id'] for e in again.events if 'parked in Backlog by an earlier office restart' in e['text']]
        self.assertEqual(said, [meeting['id'], queued['id'], cut['id']])
        self.assertEqual(interrupted_revision_stage(again.task(meeting['id'])['revisions'][-1]), None)   # resumed once; the next load leaves it

    def test_a_customer_message_cut_off_by_a_restart_is_read_again_once(self):
        self.o.dms.append(dict(id='d1', time='2026-11-10T22:40:00+00:00', sender='Ada', recipient='Theo', text='The sprites are in.', status='delivered', task_id=None))
        with self.o.lock:
            self.o.say(self.o.agents['Theo'], "I don't think the development is moving forward.", 'user')
            run = self.o._start(self.o.agents['Theo'], "I don't think the development is moving forward.", 'chat', defer=True)
            self.o.runs[run['id']]['trace'][0]['text'] = self.o._read_messages(self.o.agents['Theo'], run, run['trace'][0]['text'])   # what the run read
            run['status'] = 'running'
        self.assertEqual(self.o.dms[0]['status'], 'read')
        again = self.reopen(Slow())
        theo = again.agents['Theo']
        [queued] = theo['queued_messages']
        self.assertEqual((queued['prompt'], queued['replay_of']), ("I don't think the development is moving forward.", run['id']))   # without the appended messages
        self.assertTrue(next(h for h in theo['history'] if h['kind'] == 'user').get('queued'))           # the conversation shows it queued
        self.assertEqual((again.runs[run['id']]['status'], bool(again.runs[run['id']].get('replayed'))), ('interrupted', True))
        self.assertEqual(again.dms[0]['status'], 'delivered')                                            # the cut run never acted on it
        self.assertTrue([e for e in again.events if 'cut off by an office restart' in e['text']])
        again.tick(.1)
        replay = next(r for r in again.runs.values() if r.get('replay_of') == run['id'])
        self.assertTrue(replay['trace'][0]['text'].startswith("I don't think the development is moving forward."))
        self.assertIn('The sprites are in.', replay['trace'][0]['text'])
        self.assertFalse(theo['history'][-1].get('queued'))
        deadline = time.monotonic() + 5
        while replay['status'] in ('queued', 'running') and time.monotonic() < deadline: time.sleep(.01)
        again._save(); third = self.office(); third.open_project(again.project['id'], select=False)
        self.assertEqual(third.agents['Theo']['queued_messages'], [])                                    # once

    def test_no_replay_when_the_conversation_went_on_or_for_the_kickoff(self):
        o = self.o
        o.runs['old'] = dict(id='old', agent='Theo', kind='chat', status='interrupted', error='Server stopped. Resume explicitly from the task card.',
                             created='2026-11-10T22:00:00+00:00', trace=[dict(kind='request', time='2026-11-10T22:00:00+00:00', text='First question')])
        o.runs['later'] = dict(id='later', agent='Theo', kind='chat', status='completed', created='2026-11-10T22:05:00+00:00', trace=[dict(kind='request', text='Second')])
        o.runs['kick'] = dict(id='kick', agent='Mara', kind='chat', status='running', created='2026-11-10T22:10:00+00:00', trace=[dict(kind='request', text='Start the project')])
        o.project['kickoff_run_id'] = 'kick'
        again = self.reopen()
        self.assertEqual([again.agents[n].get('queued_messages') for n in ('Theo', 'Mara')], [[], []])


class GracefulStop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def rooms(self, seconds):
        app = OfficeRooms(self.tmp.name, llm=ReadySlow(seconds)); app.create('Game')
        room = app.room(); room.create_task('Build the loader', owner='Linus', state='todo')
        return app, room

    def until(self, app, condition, limit=10):
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            app.tick(.1); time.sleep(.01)
            if condition(): return
        self.fail('The room did not get there')

    def test_the_run_under_way_finishes_nothing_new_starts_and_a_message_waits_for_the_restart(self):
        app, room = self.rooms(.6)
        try:
            self.until(app, lambda: any(r['status'] == 'running' for r in room.runs.values()))
            ticking = threading.Event()
            def ticker():
                while not ticking.wait(.01): app.tick(.1)
            threading.Thread(target=ticker, daemon=True).start()
            cut = []; drained = threading.Thread(target=lambda: cut.extend(server.drain(app, 10, poll=.02))); drained.start()
            deadline = time.monotonic() + 2
            while not room.draining() and time.monotonic() < deadline: time.sleep(.005)
            later = room.create_task('Draw the title screen', owner='Ada', state='todo')
            self.assertIsNone(room.start_chat('Mara', 'Add the music credits to the notes.'))      # queued for after the restart
            with room.lock, self.assertRaisesRegex(ValueError, 'The office is stopping'): room._start(room.agents['Mara'], 'TASK', 'task')
            drained.join(15); ticking.set()
            self.assertFalse(drained.is_alive())
            self.assertEqual(cut, [])                                                              # every run finished
            [run] = room.runs.values()
            self.assertEqual(run['status'], 'completed')
            self.assertEqual(room.task(1)['state'], 'review')                                      # Linus reached the board
            self.assertEqual(later['state'], 'todo')                                               # nothing new started
            saved = json.loads((room.workspace / '.office.json').read_text())
            self.assertEqual([m['prompt'] for m in saved['agents']['Mara']['queued_messages']], ['Add the music credits to the notes.'])
            self.assertTrue([e for e in room.events if e['text'].startswith('The office is stopping')])
        finally: app.base.pool.shutdown(wait=True); app.base.preview_sites.shutdown()

    def test_a_run_still_under_way_when_the_drain_ends_continues_after_the_restart(self):
        app, room = self.rooms(2.5)
        try:
            self.until(app, lambda: any(r['status'] == 'running' for r in room.runs.values()))
            started = time.monotonic(); cut = server.drain(app, .3, poll=.02)
            self.assertLess(time.monotonic() - started, 1.5)
            [run] = room.runs.values()
            self.assertEqual(cut, [(room.project['id'], run['id'])])
            saved = json.loads((room.workspace / '.office.json').read_text())
            self.assertEqual(saved['runs'][run['id']]['status'], 'running')
            self.assertEqual(saved['runs'][run['id']]['trace'][-1]['kind'], 'drain_cut')
            again = Office(self.tmp.name, llm=object()); again.open_project(room.project['id'], select=False)
            try:
                self.assertEqual(again.runs[run['id']]['status'], 'interrupted')
                self.assertEqual((again.task(1)['state'], bool(again.task(1).get('restart_note'))), ('todo', True))
            finally: again.pool.shutdown(wait=True); again.preview_sites.shutdown()
        finally: app.base.pool.shutdown(wait=True); app.base.preview_sites.shutdown()

    def test_sigterm_stops_the_office_server_gracefully(self):
        o = Office(self.tmp.name, llm=object()); o.new_project('Game'); pid = o.project['id']
        o.create_task('Build the loader', owner='Linus', state='todo'); o._save(); o.pool.shutdown(wait=True); o.preview_sites.shutdown()
        (Path(self.tmp.name) / '.active.json').unlink(missing_ok=True)
        launcher = Path(self.tmp.name) / 'launch.py'
        launcher.write_text(
            'import sys, time\nfrom types import SimpleNamespace\n'
            f'sys.path.insert(0, {str(HERE)!r})\n'
            'import theoffice.engine as engine, theoffice.server as server\n'
            'engine.OfficeRooms.watch_power = lambda self, **k: None\nengine.Office.refresh_capacities = lambda self: None\n'
            'class Slow:\n'
            '    def generate(self, *a, **k):\n'
            '        time.sleep(2); return SimpleNamespace(content="", tool_calls=[dict(name="report_progress", arguments=dict(status="ready", summary="Loader complete.", next_step="Review the loader."), call_id="ready")], finish_reason="stop", metadata={})\n'
            f'server.main(["--projects", {self.tmp.name!r}, "--port", "0", "--drain-seconds", "30"], llm=Slow())\n')
        proc = subprocess.Popen([sys.executable, str(launcher)], cwd=str(HERE), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        saved = Path(self.tmp.name) / pid / '.office.json'
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                runs = json.loads(saved.read_text()).get('runs', {})
                if any(r['status'] == 'running' for r in runs.values()): break
                time.sleep(.05)
            else: self.fail('The run did not start')
            proc.send_signal(signal.SIGTERM); stopped = time.monotonic()
            out, _ = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, 0, out)
            self.assertLess(time.monotonic() - stopped, 25)
            self.assertIn('Office stopping', out); self.assertIn('every run finished', out)
            room = json.loads(saved.read_text())
            self.assertEqual([r['status'] for r in room['runs'].values()], ['completed'])
            self.assertEqual(room['tasks'][0]['state'], 'review')
        finally:
            if proc.poll() is None: proc.kill(); proc.communicate()


class ReviewOrder(Room):
    def review(self, title, requested, owner='Linus', **values):
        t = self.o.create_task(title, owner=owner, state='backlog'); t.update(state='review', review={'status': 'pending'}, review_requested_at=requested, **values)
        return t

    def test_riley_takes_the_longest_waiting_review_first_not_the_lowest_id(self):
        # GPT at the audit: the lowest id first left #30 waiting 81 min, #29 78 min.
        recent = self.review('Input module', '2026-11-10T23:22:45+00:00')
        oldest = self.review('Visual reference intake', '2026-11-10T22:40:32+00:00', owner='Mara')
        middle = self.review('Persistence module', '2026-11-10T22:50:59+00:00')
        self.assertEqual(self.o.next_review(), oldest)
        started = self.record(self.o); self.o.tick(.1)
        self.assertEqual([(s[0], s[1], s[2]) for s in started if s[0] == 'Riley'], [('Riley', 'review', oldest['id'])])
        self.assertEqual(self.o.next_review(), middle)

    def test_a_customers_correction_goes_before_the_rest(self):
        older = self.review('Input module', '2026-11-10T22:00:00+00:00')
        fix = self.o.create_task('Title screen', owner='Ada', state='backlog'); fix.update(state='review', review={'status': 'complete', 'verdict': 'pass'})
        self.o.request_changes(fix['id'], 'The title must be readable on the dark sky.')
        self.assertTrue(customer_correction(fix)); self.assertFalse(customer_correction(older))
        fix.update(state='review', review={'status': 'pending'}, review_requested_at='2026-11-10T23:50:00+00:00')
        self.assertEqual(self.o.next_review(), fix)
        riley = self.o.create_task('Riley follow-up', owner='Ada', state='backlog')   # Riley's own change request is not the customer's
        riley.update(state='review', review={'status': 'complete', 'verdict': 'pass'}); self.o.request_changes(riley['id'], 'QA found defects', author='Riley')
        self.assertFalse(customer_correction(riley))

    def test_the_request_time_is_recorded_kept_while_queued_or_running_and_cleared_after(self):
        t = self.o.create_task('Input module', owner='Linus', state='backlog'); t.update(state='review', review={'status': 'pending'})
        self.o._stamp_review_requests(); self.assertTrue(t['review_requested_at'])
        stamp = t['review_requested_at'] = '2026-11-10T22:00:00+00:00'                 # it has waited since then
        t['review'] = {'status': 'running'}; self.o._stamp_review_requests(); t['review'] = {'status': 'pending'}; self.o._stamp_review_requests()
        self.assertEqual(t['review_requested_at'], stamp)                       # queued again after a stop: it keeps its place
        t['review'] = {'status': 'complete', 'verdict': 'pass'}; self.o._stamp_review_requests()
        self.assertNotIn('review_requested_at', t)

    def test_a_room_saved_before_this_rule_orders_its_queue_by_when_each_task_entered_review(self):
        late = self.o.create_task('B', state='backlog'); late.update(state='review', review={'status': 'pending'}, modified='2026-11-10T23:00:00+00:00')
        early = self.o.create_task('C', state='backlog'); early.update(state='review', review={'status': 'running'}, modified='2026-11-10T22:00:00+00:00')
        again = self.reopen()
        self.assertEqual(again.task(early['id'])['review_requested_at'], '2026-11-10T22:00:00+00:00')
        self.assertEqual(again.next_review()['id'], early['id'])


class DeliveredWorkIsAnInput(Room):
    def delivered(self, title='Input module', **values):
        self.o.path('src/input.js').parent.mkdir(parents=True, exist_ok=True); self.o.path('src/input.js').write_text('export const input = 1;')
        t = self.o.create_task(title, owner='Linus', state='backlog', audience='internal')
        t.update(state='review', review={'status': 'pending'}, evidence=[dict(kind='file', path='src/input.js')], **values)
        return t

    def test_an_internal_deliverable_on_disk_under_qa_is_ready_for_its_dependents(self):
        t = self.delivered()
        self.assertTrue(self.o.dependency_ready(t))
        t['review'] = {'status': 'running'}; self.assertTrue(self.o.dependency_ready(t))
        for change, why in ((dict(audience='customer'), 'the customer decides'), (dict(deliverable_type='design'), 'a design'),
                            (dict(architecture_document=True), 'the architecture is agreed first'), (dict(evidence=[]), 'nothing on disk'),
                            (dict(review={'status': 'failed'}), 'QA stopped'), (dict(preview='src/input.js'), 'the published application is what its dependents edit: they wait for its review')):
            with self.subTest(why):
                saved = {k: t.get(k) for k in change}; t.update(change)
                self.assertFalse(self.o.dependency_ready(t))
                t.update(saved)
        doc = self.o.create_task('Research note', owner='Mara', state='backlog', deliverable_type='document', audience='internal')
        self.o.path('docs/research.md').parent.mkdir(parents=True, exist_ok=True); self.o.path('docs/research.md').write_text('# Notes')
        doc.update(state='review', review={'status': 'pending'}, evidence=[dict(kind='file', path='docs/research.md')])
        self.assertTrue(self.o.dependency_ready(doc))

    def test_a_dependent_starts_on_the_delivery_and_a_failed_verdict_is_reported_not_re_blocking(self):
        dep = self.delivered()
        work = self.o.create_task('Bootstrap and loop', owner='Linus', state='todo', dependencies=[dep['id']])
        started = self.record(self.o); self.o.tick(.1)
        self.assertEqual([(s[0], s[2]) for s in started], [('Linus', work['id']), ('Riley', dep['id'])])   # Riley tests the delivery meanwhile
        self.assertEqual(list(work['started_on_delivery']), [str(dep['id'])])
        # Riley's verdict fails afterwards: the dependency goes back to its owner, the dependent is not re-blocked.
        self.o._complete(self.o.agents['Riley'], {'kind': 'review', 'task_id': dep['id'], 'verdict': {'verdict': 'changes_requested', 'summary': 'Focus loss keeps keys held.', 'defects': ['Keys stay held after blur.']}}, 'Reproduced')
        self.assertEqual(dep['state'], 'todo')
        fresh = self.o.create_task('QA surface', owner='Mara', state='todo', dependencies=[dep['id']], deliverable_type='document')
        self.assertFalse(self.o._dependencies_ready(fresh))                     # not started: it waits
        work.update(state='todo')                                               # e.g. stopped and sent back
        self.assertTrue(self.o._dependencies_ready(work))                       # started: not re-blocked
        digest = status_digest(self.o.project, self.o.tasks, self.o.agents, {}, self.o.workspace, agent='Linus', task_id=work['id'])
        self.assertIn(f'It depends on #{dep["id"]} whose QA failed: Focus loss keeps keys held.', digest)


class Notices(Room):
    def test_theo_reads_a_notice_once_at_the_start_of_his_next_run(self):
        self.o.notice('Theo', 'Customer feedback on #3 went straight to Linus.')
        with self.o.lock:
            run = self.o._start(self.o.agents['Theo'], 'Board audit.', 'audit', defer=True)
        self.assertIn('NOTICES FOR YOUR PLANNING', self.o._read_messages(self.o.agents['Theo'], run, 'Board audit.'))
        self.assertNotIn('NOTICES', self.o._read_messages(self.o.agents['Theo'], dict(run, id='next'), 'Board audit.'))
        self.assertNotIn('NOTICES', self.o._read_messages(self.o.agents['Ada'], dict(run, id='ada'), 'Task.'))


if __name__ == '__main__':
    unittest.main()
