"""Closing a room: the team stops, nothing restarts, the room leaves the overview; reopening continues the work."""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office, OfficeRooms


class Slow:
    def generate(self, *args, **kwargs):
        time.sleep(.2); return SimpleNamespace(content='Done.', tool_calls=[], finish_reason='stop', metadata={})


class CloseRoom(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rooms = OfficeRooms(self.tmp.name, llm=Slow())
        self.a = self.rooms.create('Alpha'); self.b = self.rooms.create('Beta')
        self.room = self.rooms.room(self.a['id'])
        self.t = self.room.create_task('Build it', owner='Linus', state='backlog')

    def tearDown(self):
        self.rooms.base.pool.shutdown(wait=True); self.rooms.base.preview_sites.shutdown(); self.tmp.cleanup()

    def test_closing_stops_live_runs_hides_the_room_and_refuses_new_work_until_reopened(self):
        self.t['state'] = 'ongoing'
        with self.room.lock: run = self.room._start(self.room.agents['Linus'], 'TASK: build it', 'task', self.t['id'])
        state = self.room.close_project()
        self.assertEqual((state['closed'], run['cancel']), (True, True))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.01)
        self.assertNotEqual(run['status'], 'completed')
        with self.assertRaisesRegex(ValueError, 'closed'):
            with self.room.lock: self.room._start(self.room.agents['Linus'], 'TASK: again', 'task', self.t['id'])
        snapshot = self.rooms.snapshot(self.b['id'])
        self.assertEqual([r['id'] for r in snapshot['room_scenes']], [self.b['id']])            # the overview hides it
        summary = next(p for p in snapshot['projects'] if p['id'] == self.a['id'])
        self.assertEqual((summary['closed'], summary['status']), (True, 'closed'))             # the list still knows it
        self.assertIsNone(self.room.tick(.1))                                                 # and it does nothing
        self.assertTrue(any('Room closed' in e['text'] for e in self.room.events))
        self.room.reopen_project()
        self.assertFalse(self.room.closed())
        self.assertIn(self.a['id'], [r['id'] for r in self.rooms.snapshot(self.b['id'])['room_scenes']])
        self.assertEqual(next(p for p in self.rooms.snapshot()['projects'] if p['id'] == self.a['id'])['status'], 'planning')

    def test_a_closed_room_survives_a_reload_closed(self):
        self.room.close_project()
        again = OfficeRooms(self.tmp.name, llm=Slow())
        try:
            self.assertTrue(again.room(self.a['id']).closed())
            self.assertEqual(next(p for p in again.snapshot(self.b['id'])['projects'] if p['id'] == self.a['id'])['status'], 'closed')
        finally: again.base.pool.shutdown(wait=True); again.base.preview_sites.shutdown()


class PauseRoom(unittest.TestCase):
    """Pausing a room: the work under way finishes, nothing new starts, the team takes time off until the resume."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rooms = OfficeRooms(self.tmp.name, llm=Slow())
        self.a = self.rooms.create('Alpha'); self.room = self.rooms.room(self.a['id'])
        self.t = self.room.create_task('Build it', owner='Linus', state='backlog')

    def tearDown(self):
        self.rooms.base.pool.shutdown(wait=True); self.rooms.base.preview_sites.shutdown(); self.tmp.cleanup()

    def summary(self):
        return next(p for p in self.rooms.snapshot(self.a['id'])['projects'] if p['id'] == self.a['id'])

    def test_a_paused_room_parks_before_the_next_call_starts_nothing_and_resumes(self):
        self.t['state'] = 'ongoing'
        with self.room.lock: run = self.room._start(self.room.agents['Linus'], 'TASK: build it', 'task', self.t['id'])
        state = self.room.pause_project()
        self.assertEqual((state['paused'], run['cancel']), (True, False))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.01)
        self.assertIn(run['status'],('parked','completed'))  # a completed one-call response may finish; no next call starts
        with self.assertRaisesRegex(ValueError, 'paused'):
            with self.room.lock: self.room._start(self.room.agents['Linus'], 'TASK: again', 'task', self.t['id'])
        waiting = self.room.create_task('Next one', owner='Mara', state='todo')
        for _ in range(5): self.room.tick(.1)
        self.assertEqual(waiting['state'], 'todo')                                              # nothing is dispatched
        self.assertEqual((self.summary()['paused'], self.summary()['status']), (True, 'paused'))
        self.assertIn(self.a['id'], [r['id'] for r in self.rooms.snapshot(self.a['id'])['room_scenes']])   # the room stays in the overview
        self.assertTrue(any('Room paused' in e['text'] for e in self.room.events))
        self.room.resume_project()
        self.assertFalse(self.room.paused())
        self.room.tick(.1)
        self.assertEqual(waiting['state'], 'ongoing')                                           # the team picks the work up
        self.assertEqual(self.summary()['paused'], False)

    def test_a_dm_delivered_during_the_pause_waits_for_the_resume(self):
        self.room.pause_project()
        linus, mara = self.room.agents['Linus'], self.room.agents['Mara']
        dm = dict(id='dm1', sender='Mara', recipient='Linus', text='Ready?', status='queued', time='now')
        self.room.dms.append(dm); mara['visit'] = 'dm1'
        linus['target'] = [linus['x'], linus['z']]; linus['after'] = {'kind': 'dm', 'dm': 'dm1'}
        self.room.tick(.1)
        self.assertEqual((dm['status'], mara['visit']), ('queued', None))
        self.assertFalse(any(r['kind'] == 'dm' for r in self.room.runs.values()))

    def test_pause_survives_a_reload_and_a_closed_room_cannot_be_paused(self):
        self.room.pause_project()
        again = OfficeRooms(self.tmp.name, llm=Slow())
        try: self.assertTrue(again.room(self.a['id']).paused())
        finally: again.base.pool.shutdown(wait=True); again.base.preview_sites.shutdown()
        self.room.close_project()
        with self.assertRaisesRegex(ValueError, 'closed'): self.room.pause_project()
        self.assertEqual(self.summary()['status'], 'closed')


class EveryOpenRoomWorks(unittest.TestCase):
    """The office loads every open room at start: a team works whether or not the customer looks at its room."""
    def test_open_rooms_tick_from_the_start_and_closed_rooms_wait(self):
        with tempfile.TemporaryDirectory() as root:
            rooms = OfficeRooms(root, llm=Slow()); a = rooms.create('Alpha'); b = rooms.create('Beta'); c = rooms.create('Gamma')
            rooms.room(b['id']).create_task('Build it', owner='Linus', state='todo'); rooms.room(c['id']).close_project()
            rooms.select(a['id']); rooms.base.pool.shutdown(wait=True); rooms.base.preview_sites.shutdown()
            again = OfficeRooms(root, llm=Slow())
            try:
                self.assertEqual(set(again.rooms), {a['id'], b['id']})
                again.tick(.1)
                self.assertEqual(again.room(b['id']).tasks[0]['state'], 'ongoing')
                self.assertTrue(again.room(c['id']).closed())
            finally: again.base.pool.shutdown(wait=True); again.base.preview_sites.shutdown()


class Celebration(unittest.TestCase):
    """A customer acceptance starts a ten-minute party in the room; the state carries it only while it lasts."""
    def test_acceptance_records_the_celebration_for_ten_minutes(self):
        from datetime import datetime, timedelta, timezone
        with tempfile.TemporaryDirectory() as root:
            o = Office(root, llm=Slow()); o.new_project('Game')
            o.path('index.html').write_text('<h1>game</h1>')
            t = o.create_task('Ship the game', owner='Linus', state='backlog',delivery_scope='final',acceptance_criteria=['The game works'])
            t.update(state='review', audience='customer', preview='index.html', review=dict(status='complete', verdict='pass', source_files=o.source_manifest()))
            o.accept_delivery(t); t['state'] = 'done'; o._save()
            project = o.snapshot()['project']
            self.assertEqual((project['celebration']['task_id'], project['celebration']['title'], project['celebration']['delivery_id']), (t['id'], 'Ship the game', t['delivery_id']))
            o.project['celebration']['at'] = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat(timespec='seconds')
            self.assertNotIn('celebration', o.snapshot()['project'])
            o.pool.shutdown(wait=True); o.preview_sites.shutdown()


class OverviewSummary(unittest.TestCase):
    """The office overview labels say who is working and whether the manager waits for the customer."""
    def test_working_and_attention_counts(self):
        with tempfile.TemporaryDirectory() as root:
            rooms = OfficeRooms(root, llm=Slow()); a = rooms.create('Alpha'); room = rooms.room(a['id'])
            t = room.create_task('Build it', owner='Linus', state='backlog'); t['state'] = 'ongoing'
            with room.lock: run = room._start(room.agents['Linus'], 'TASK: build it', 'task', t['id'])
            summary = next(p for p in rooms.snapshot(a['id'])['projects'] if p['id'] == a['id'])
            self.assertEqual((summary['working'], summary['attention']), (['Linus'], 0))
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.01)
            room.project['customer_questions'] = [dict(id='q1', question='Blue or red?', choices=[], created='now')]
            t.update(state='review', audience='customer', review=dict(status='complete', verdict='pass', source_files=room.source_manifest())); room._save()
            summary = next(p for p in rooms.snapshot(a['id'])['projects'] if p['id'] == a['id'])
            self.assertEqual((summary['working'], summary['attention']), ([], 2))
            rooms.base.pool.shutdown(wait=True); rooms.base.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()
