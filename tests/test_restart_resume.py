"""An office restart is not a failure: interrupted work resumes by itself, without a diagnosis or a customer action."""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office


class Slow:
    def generate(self, *args, **kwargs):
        time.sleep(.2); return SimpleNamespace(content='Continuing.', tool_calls=[], finish_reason='stop', metadata={})


class RestartResume(unittest.TestCase):
    def test_an_interrupted_task_goes_back_to_todo_and_its_owner_continues_from_the_saved_files(self):
        with tempfile.TemporaryDirectory() as root:
            o = Office(root, llm=Slow()); o.new_project('Game')
            t = o.create_task('Build the loader', owner='Linus', state='backlog'); t['state'] = 'ongoing'
            o.runs['r'] = dict(id='r', agent='Linus', kind='task', status='running', task_id=t['id'], trace=[])
            o._save(); o.pool.shutdown(wait=True); o.preview_sites.shutdown()
            again = Office(root, llm=Slow())
            try:
                saved = again.task(t['id'])
                self.assertEqual((saved['state'], saved.get('resume_required'), saved['error']), ('todo', False, ''))
                self.assertNotIn('orchestration_recovery', saved)                        # no diagnosis for a restart
                again.tick(.1)
                run = next(r for r in again.runs.values() if r['status'] in ('queued', 'running', 'completed') and r['agent'] == 'Linus')
                self.assertIn('follows an office restart', run['trace'][0]['text'])
                self.assertIn('continue from them', run['trace'][0]['text'])
                self.assertNotIn('restart_note', saved)                                   # said once
            finally: again.pool.shutdown(wait=True); again.preview_sites.shutdown()

    def test_a_task_parked_by_an_older_restart_and_an_interrupted_review_resume_too(self):
        with tempfile.TemporaryDirectory() as root:
            o = Office(root, llm=Slow()); o.new_project('Game')
            parked = o.create_task('Parked', owner='Ada', state='backlog'); parked.update(resume_required=True, error='Interrupted by restart. Move to To do to resume.')
            held = o.create_task('Held', owner='Ada', state='backlog'); held.update(resume_required=True, error='Interrupted by restart. Move to To do to resume.', team_hold='Architect follow-up required.')
            reviewed = o.create_task('Reviewed', owner='Linus', state='backlog'); reviewed.update(state='review', review=dict(status='running'))
            old = o.create_task('Old review', owner='Linus', state='backlog'); old.update(state='review', review=dict(status='failed', text='Review interrupted by restart. Run QA again.'), resume_required=True)
            o._save(); o.pool.shutdown(wait=True); o.preview_sites.shutdown()
            again = Office(root, llm=Slow())
            try:
                self.assertEqual(again.task(parked['id'])['state'], 'todo')
                self.assertEqual(again.task(held['id'])['state'], 'backlog')              # a team hold is a real reason to wait
                self.assertEqual(again.task(reviewed['id'])['review']['status'], 'pending')
                self.assertEqual((again.task(old['id'])['review']['status'], again.task(old['id']).get('resume_required')), ('pending', False))
            finally: again.pool.shutdown(wait=True); again.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()
