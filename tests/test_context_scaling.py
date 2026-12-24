"""The required context does not grow with the number of completed tasks: a board run carries the full brief of what
is open and of the three tasks completed last, a task run its own task and its direct dependencies. At about twenty
tasks the manager's context once stopped fitting its budget and every one of his runs failed."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.team_context import build_context, token_estimate, encode


class Scaling(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Big product', brief='Many increments.')
        long = 'The owner revised this increment after review. ' * 120          # a brief that went through many revisions
        self.done = []
        for n in range(30):
            t = self.o.create_task(f'Increment {n}', owner='Linus', state='backlog', audience='internal', acceptance_criteria=[f'Criterion {n}'], context=long)
            t.update(state='done', accepted_by='team', modified=f'2026-12-11T01:{n:02d}:00+00:00', solution=long); self.done.append(t)
        self.open = self.o.create_task('Next increment', owner='Linus', state='todo', audience='internal', acceptance_criteria=['Next'], dependencies=[self.done[-1]['id'], self.done[5]['id']])
        self.snapshot = dict(project=self.o.project, tasks=self.o.tasks, agents=self.o.agents, runs=self.o.runs, workspace=str(self.o.workspace))

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_a_board_run_carries_open_and_recent_tasks_and_names_the_rest(self):
        context = build_context(self.snapshot, self.o.agents['Theo'], task_id=None, run_kind='audit', max_tokens=40000)
        sections = context['sections']
        self.assertEqual([b['id'] for b in sections['assignments']], [t['id'] for t in self.done[-3:]] + [self.open['id']])
        self.assertEqual(sections['settled_tasks']['ids'], [t['id'] for t in self.done[:-3]])
        self.assertIn('project_info(task_id=N)', sections['settled_tasks']['access'])
        self.assertLess(token_estimate(encode(sections['assignments'])), 12000)
        self.assertEqual(len(sections['board']['tasks']), 31)                   # every task is still on the board index

    def test_a_task_run_carries_its_task_and_direct_dependencies(self):
        context = build_context(self.snapshot, self.o.agents['Linus'], task_id=self.open['id'], run_kind='task', max_tokens=40000)
        self.assertEqual([b['id'] for b in context['sections']['assignments']], [self.open['id'], self.done[5]['id'], self.done[-1]['id']])

    def test_briefs_are_cut_before_a_run_is_refused(self):
        for t in self.done[:8]: t['state'] = 'todo'                               # many open tasks with long briefs
        context = build_context(self.snapshot, self.o.agents['Theo'], task_id=None, run_kind='audit', max_tokens=25000)
        cut = [b for b in context['sections']['assignments'] if b.get('cut')]
        self.assertTrue(cut); self.assertIn('project_info(task_id=', cut[0]['cut']); self.assertIn('acceptance_criteria', cut[0])
        with self.assertRaises(ValueError): build_context(self.snapshot, self.o.agents['Theo'], task_id=None, run_kind='audit', max_tokens=500)


if __name__ == '__main__':
    unittest.main()
