"""Who may write what: Ada designs, Riley tests; only an implementation task assigned to them lets them touch the product."""
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import write_allowed


class WriteScope(unittest.TestCase):
    def test_the_rules(self):
        design = dict(deliverable_type='design', owner='Ada'); build = dict(deliverable_type='application', owner='Ada')
        for name, task, path, ok in (('Ada', design, 'design/presentation.html', True), ('Ada', design, 'assets/hero/hero_sheet.svg', True), ('Ada', design, 'assets/palettes.json', True),
                                     ('Ada', design, 'docs/art-direction.md', True), ('Ada', design, 'index.html', False), ('Ada', design, 'js/game.js', False), ('Ada', design, 'css/style.css', True),
                                     ('Ada', build, 'index.html', True), ('Riley', None, 'tests/game.test.mjs', True), ('Riley', None, 'qa/notes.md', True), ('Riley', None, 'js/game.js', False),
                                     ('Linus', None, 'index.html', True), ('Mara', None, 'docs/architecture.md', True), ('Mara', None, 'js/scaffold.js', True)):
            with self.subTest(name=name, path=path): self.assertEqual(write_allowed(name, task, path)[0], ok)
        self.assertIn('assigned interface implementation ownership', write_allowed('Ada', design, 'index.html')[1]); self.assertIn('finish_review', write_allowed('Riley', None, 'js/game.js')[1])

    def test_the_tools_refuse_with_the_reason(self):
        with tempfile.TemporaryDirectory() as root:
            o = Office(root, llm=object()); o.new_project('Game')
            o.path('index.html').write_text('<h1>game</h1>')
            t = o.create_task('Dragon visual direction', owner='Ada', state='todo', deliverable_type='design'); t['state'] = 'ongoing'
            run = dict(id='r', kind='task', task_id=t['id'], task_version=t['version'], agent='Ada', cancel=False, trace=[])
            tools = o.tools_for(o.agents['Ada'], run)
            with self.assertRaisesRegex(ValueError, 'assigned interface implementation ownership'): tools['write_file']('index.html', '<h1>changed</h1>')
            with self.assertRaisesRegex(ValueError, 'assigned interface implementation ownership'): tools['edit_file']('index.html', pattern='game', replacement='dragon')
            self.assertEqual(o.path('index.html').read_text(), '<h1>game</h1>')
            tools['write_file']('design/specimen.html', '<h1>Specimen</h1>')
            self.assertTrue(o.path('design/specimen.html').is_file())
            o.pool.shutdown(wait=True); o.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()
