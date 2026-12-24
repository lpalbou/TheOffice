"""The checkpoint: the product as QA last passed it, frozen.

When QA passes the task that carries the product's page, the office saves that build on its own address. The
Prototype screen opens it by default, and it stays as it is when the working files move on. It is not a delivery."""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office, now


class Checkpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Comet Run', brief='An original shooter.')
        self.write('index.html', '<h1>Title screen</h1><script src="src/main.js"></script>'); self.write('src/main.js', 'export const stage = 1;')
        self.write('docs/architecture.md', '# Architecture')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def write(self, rel, text):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)

    def passed(self, title='Runnable skeleton', preview='index.html', gaps=(), **fields):
        t = self.o.create_task(title, owner='Linus', state='backlog', audience='internal', acceptance_criteria=['It starts'], **fields)
        t.update(state='done', accepted_by='team', preview=preview, review=dict(status='complete', verdict='pass', coverage_gaps=list(gaps)))
        return t

    def review(self, bound=('index.html', 'src/main.js')): return dict(id='review-run', kind='review', created=now(), source_files={p: 'hash' for p in bound})

    def events(self, text): return [e for e in self.o.events if text in e['text']]

    def test_the_named_integration_task_is_frozen_when_it_passes(self):
        t = self.passed(gaps=['FOLLOW-UP: pause is not built yet.', 'Sound was not heard in this review.'])
        self.o.update_delivery_plan('Theo', 'An original shooter', ['Three stages'], 'First playable', integration_task_id=t['id'])
        self.assertTrue(t['was_integration'])
        record = self.o.freeze_checkpoint(t, self.review())
        self.assertEqual((record['task_id'], record['entry'], record['unverified_count'], record['version']), (t['id'], 'index.html', 2, t['version']))
        self.assertEqual(record, self.o.project['checkpoint']); self.assertNotIn('files', record, 'the manifest is not sent with every state request')
        frozen = self.o.workspace / record['preview']
        self.assertTrue(frozen.is_file() and frozen.parts[-3] == 'accepted-builds')
        self.assertEqual((frozen.parent / 'src/main.js').read_text(), 'export const stage = 1;')
        self.assertIn('accepted-builds/' + record['id'], self.o.preview_site_map(), 'the frozen build has its own address')
        [event] = self.events('A playable build is ready in the Prototype screen')
        self.assertIn('checkpoint, not a delivery; 2 point(s) are not verified yet', event['text'])
        self.assertEqual(self.o.project.get('deliveries', []), [], 'a checkpoint is not an acceptance')
        self.write('src/main.js', 'export const stage = ;   // broken while the next increment is written')
        self.assertEqual((frozen.parent / 'src/main.js').read_text(), 'export const stage = 1;', 'the working files moving on leaves the checkpoint as it was')

    def test_a_later_pass_on_the_same_page_replaces_it_and_the_old_copy_goes_at_the_next_load(self):
        first = self.passed(); self.o.update_delivery_plan('Theo', 'A shooter', ['Three stages'], 'First playable', integration_task_id=first['id'])
        old = self.o.freeze_checkpoint(first, self.review())
        later = self.passed('Integrate the first encounter')                 # not named on the dashboard: the same page is enough
        self.write('src/main.js', 'export const stage = 2;')
        new = self.o.freeze_checkpoint(later, self.review())
        self.assertEqual((new['task_id'], self.o.project['checkpoint']['id']), (later['id'], new['id'])); self.assertNotEqual(new['id'], old['id'])
        self.assertTrue((self.o.workspace / 'accepted-builds' / old['id']).is_dir(), 'not removed during the session: a page may be open on it')
        self.o.project.setdefault('deliveries', []).append(dict(id='kept-build'))
        (self.o.workspace / 'accepted-builds' / 'kept-build').mkdir(); self.o.project['checkpoints_replaced'].append('kept-build')
        self.o.drop_replaced_checkpoints()
        self.assertFalse((self.o.workspace / 'accepted-builds' / old['id']).exists())
        self.assertTrue((self.o.workspace / 'accepted-builds' / new['id']).is_dir() and (self.o.workspace / 'accepted-builds' / 'kept-build').is_dir(), 'the current one and a delivery are kept')

    def test_what_is_not_the_product_page_is_not_frozen(self):
        product = self.passed(); self.o.update_delivery_plan('Theo', 'A shooter', ['Three stages'], 'First playable', integration_task_id=product['id'])
        self.write('src/ui/preview.html', '<p>component</p>'); self.write('docs/plan.md', '# Plan')
        component = self.passed('UI component preview', preview='src/ui/preview.html')
        document = self.passed('Verification plan', preview='index.html', deliverable_type='document')
        program = self.passed('Content registry', preview=''); program['program'] = dict(command='node src/content/check.mjs')
        for t in (component, document, program): self.assertIsNone(self.o.freeze_checkpoint(t, self.review()))
        self.assertNotIn('checkpoint', self.o.project); self.assertFalse((self.o.workspace / 'accepted-builds').exists())

    def test_nothing_is_frozen_while_another_task_is_writing_a_file_the_review_read(self):
        t = self.passed(); self.o.update_delivery_plan('Theo', 'A shooter', ['Three stages'], 'First playable', integration_task_id=t['id'])
        review = self.review()
        other = self.o.create_task('Stage two content', owner='Mara', state='backlog', audience='internal'); other['state'] = 'ongoing'
        other.setdefault('evidence', []).append(dict(kind='file', path='src/main.js', time=now()))
        self.o.runs['writer'] = dict(id='writer', agent='Mara', kind='task', task_id=other['id'], status='running', trace=[])
        self.assertIsNone(self.o.freeze_checkpoint(t, review))
        self.assertNotIn('checkpoint', self.o.project); self.assertTrue(self.events('is being changed by another task right now'))
        self.o.runs['writer']['status'] = 'completed'
        self.assertIsNotNone(self.o.freeze_checkpoint(t, review), 'once nobody is writing, the pass is frozen')

    def test_a_failure_to_freeze_never_fails_the_pass(self):
        t = self.passed(); self.o.update_delivery_plan('Theo', 'A shooter', ['Three stages'], 'First playable', integration_task_id=t['id'])
        def broken(task): raise OSError('disk full')
        self.o.snapshot_build = broken
        self.assertIsNone(self.o.freeze_checkpoint(t, self.review()))
        self.assertTrue(self.events('could not be frozen as the checkpoint (disk full)')); self.assertEqual(t['state'], 'done')

    def test_a_frozen_build_is_not_reported_as_a_file_to_fix(self):
        t = self.passed(); self.o.update_delivery_plan('Theo', 'A shooter', ['Three stages'], 'First playable', integration_task_id=t['id'])
        self.o.freeze_checkpoint(t, self.review())
        tools = self.o.tools_for(self.o.agents['Linus'], {'kind': 'chat'})
        self.write('accepted-builds/' + self.o.project['checkpoint']['id'] + '/src/broken.js', 'const = ;'); self.write('src/also-broken.js', 'const = ;')
        report = tools['validate_files']()
        self.assertIn('also-broken.js', report); self.assertNotIn('FAIL src/broken.js', report); self.assertNotIn('accepted-builds', report)


if __name__ == '__main__': unittest.main()
