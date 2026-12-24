"""Targeted reads and edits so the team can work in small modules, not whole-file rewrites."""
import json
import sys
import tempfile
import unittest
import pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.engine as engine
from theoffice.engine import Office
from theoffice.research_tools import RESEARCH_TOOLS
from theoffice.collaboration_policy import allowed_tools, WRITE_TOOLS


class EngineeringTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name); self.o.new_project('Modules')
        self.task = self.o.create_task('Build', owner='Linus', state='backlog')
        self.run = dict(id='r1', kind='task', task_id=self.task['id'], agent='Linus')
        self.tools = self.o.tools_for(self.o.agents['Linus'], self.run)
        self.o.path('src').mkdir()
        self.o.path('src/game.js').write_text('const speed = 1;\nfunction tick() {\n  return speed;\n}\n')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def text(self): return self.o.path('src/game.js').read_text()

    def test_find_replace_edits_only_the_match_and_records_evidence(self):
        self.tools['edit_file']('src/game.js', pattern='const speed = 1;', replacement='const speed = 2;')
        self.assertEqual(self.text(), 'const speed = 2;\nfunction tick() {\n  return speed;\n}\n')
        self.assertEqual(self.task['evidence'][-1]['path'], 'src/game.js')

    def test_unified_diff_applies(self):
        diff = '--- a/src/game.js\n+++ b/src/game.js\n@@ -1,4 +1,4 @@\n const speed = 1;\n function tick() {\n-  return speed;\n+  return speed * 2;\n }\n'
        self.tools['edit_file']('src/game.js', diff=diff)
        self.assertIn('return speed * 2;', self.text())

    def test_line_range_replacement(self):
        self.tools['edit_file']('src/game.js', start_line=2, end_line=4, replacement='const tick = () => speed;')
        self.assertEqual(self.text(), 'const speed = 1;\nconst tick = () => speed;\n')

    def test_failed_edit_raises_and_changes_nothing(self):
        before = self.text()
        with self.assertRaises(ValueError):
            self.tools['edit_file']('src/game.js', pattern='not in file', replacement='x')
        with self.assertRaises(ValueError):
            self.tools['edit_file']('src/game.js')
        with self.assertRaises(ValueError):
            self.tools['edit_file']('src/game.js', pattern='speed', replacement='v', diff='--- a\n+++ b\n')
        self.assertEqual(self.text(), before)
        self.assertEqual(self.task['evidence'], [])

    def test_edits_stay_inside_the_working_project(self):
        snap = self.o.path('accepted-builds/1-v1-aa'); snap.mkdir(parents=True); (snap / 'a.js').write_text('x')
        for path in ('accepted-builds/1-v1-aa/a.js', '../outside.js', '.office.json', 'missing.js'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.tools['edit_file'](path, pattern='x', replacement='y')
        self.assertEqual((snap / 'a.js').read_text(), 'x')

    def test_noop_edit_is_an_error_with_advice_in_this_tools_terms(self):
        diff = '--- a/src/game.js\n+++ b/src/game.js\n@@ -1,1 +1,1 @@\n-const speed = 1;\n+const speed = 1;\n'
        with self.assertRaises(ValueError) as err:
            self.tools['edit_file']('src/game.js', diff=diff)
        self.assertIn('Nothing was edited', str(err.exception))
        self.assertEqual(self.task['evidence'], [])
        with self.assertRaises(ValueError) as err:
            self.tools['edit_file']('src/game.js', pattern='speed', replacement='v')  # ambiguous: two matches
        self.assertNotIn('file_path', str(err.exception)); self.assertNotIn(str(self.o.path('src/game.js')), str(err.exception))

    def test_large_files_are_edited_not_regenerated(self):
        big = 'x' * (engine.LARGE_REWRITE_BYTES + 1)
        self.tools['write_file']('src/level.js', big)  # creating a file of any size up to the cap is fine
        with self.assertRaises(ValueError) as err:
            self.tools['write_file']('src/level.js', big + 'y')
        self.assertIn('edit_file', str(err.exception))
        self.tools['write_file']('src/level.js', 'export * from "./level-data.js";')  # shrinking a monolith into a shell is allowed
        self.tools['write_file']('src/game.js', 'const speed = 3;')  # small files are rewritten freely

    def test_truncated_reads_continue_with_this_tools_arguments(self):
        self.o.path('src/big.js').write_text(('// a long enough line of code' + ' ' * 70 + '\n') * 1500)  # >120K chars, <2000 lines
        first = self.tools['read_file']('src/big.js')
        self.assertIn('read_file(path="src/big.js", start_char=', first)
        offset = int(first.split('start_char=')[1].split(')')[0])
        self.assertIn('a long enough line', self.tools['read_file']('src/big.js', start_char=offset))

    def test_ranged_read_returns_only_requested_lines(self):
        part = self.tools['read_file']('src/game.js', start_line=2, end_line=3)
        self.assertIn('function tick()', part); self.assertIn('return speed;', part)
        self.assertNotIn('const speed = 1;', part)
        self.assertIn('const speed = 1;', self.tools['read_file']('src/game.js'))

    def test_search_finds_lines_and_skips_snapshots(self):
        snap = self.o.path('accepted-builds/1-v1-aa'); snap.mkdir(parents=True); (snap / 'old.js').write_text('function tick() {}\n')
        found = self.tools['search_files']('function tick')
        self.assertIn('game.js', found); self.assertNotIn('old.js', found)
        with self.assertRaises(ValueError):
            self.tools['search_files']('x', path='../')


class EngineeringPolicy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name); self.o.new_project('Policy')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_edit_is_a_write_tool_everywhere(self):
        self.assertIn('edit_file', WRITE_TOOLS)
        self.assertNotIn('edit_file', self.o.agents['Theo']['tools'])
        with self.assertRaises(ValueError):
            self.o.set_agent('Theo', tools=self.o.agents['Theo']['tools'] + ['edit_file'])
        linus = self.o.agents['Linus']
        for kind in ('task', 'chat', 'dm', 'review', 'meeting', 'peer_review', 'orchestration'):
            allowed = allowed_tools(linus, dict(kind=kind))
            self.assertEqual('edit_file' in allowed, 'write_file' in allowed, kind)
        for kind in ('review', 'meeting', 'peer_review'):
            self.assertNotIn('edit_file', allowed_tools(linus, dict(kind=kind)), kind)
        self.assertEqual(allowed_tools(linus, dict(kind='consultation')),
                         ({'project_info', 'task_experiments', 'read_file', 'list_files', 'search_files', 'render_file'} | RESEARCH_TOOLS))   # every consultation may look things up (0330)
        self.assertIn('edit_file', allowed_tools(linus, dict(kind='task')))

    def test_saved_projects_gain_tools_and_untouched_default_profiles(self):
        path = self.o.workspace / '.office.json'
        data = json.loads(path.read_text())
        data.pop('engineering_tools_version')
        for name in ('Linus', 'Ada', 'Riley'):
            data['agents'][name]['tools'] = [t for t in data['agents'][name]['tools'] if t not in ('edit_file', 'search_files')]
        data['agents']['Linus']['personality'] = engine.PREVIOUS_PERSONALITIES['Linus'][0]
        data['agents']['Theo']['personality'] = engine.PREVIOUS_PERSONALITIES['Theo'][-1]
        data['agents']['Ada']['personality'] = 'A customised designer profile.'
        data['agents']['Riley']['tools'].remove('write_file') if 'write_file' in data['agents']['Riley']['tools'] else None
        path.write_text(json.dumps(data))
        reopened = Office(self.tmp.name); reopened.open_project(self.o.project['id'])
        linus, ada, riley = (reopened.agents[n] for n in ('Linus', 'Ada', 'Riley'))
        self.assertIn('edit_file', linus['tools']); self.assertIn('search_files', linus['tools'])
        self.assertNotIn('edit_file', riley['tools']); self.assertIn('search_files', riley['tools'])
        self.assertIn('cohesive modules', linus['personality'])
        self.assertEqual(ada['personality'], 'A customised designer profile.')
        self.assertNotIn('edit_file', reopened.agents['Theo']['tools'])
        self.assertIn('shared delivery dashboard', reopened.agents['Theo']['personality'])
        reopened.pool.shutdown(wait=True)

    def test_guidance_asks_for_modular_work_and_never_for_single_files(self):
        source = Path(engine.__file__).read_text() + Path(engine.__file__).with_name('context_packets.py').read_text()   # the team rules live there (0330)
        self.assertNotIn('self-contained', source)
        for phrase in ('cohesive modules', 'edit_file', 'never compromise structure to suit the preview', 'working integrated application'):
            self.assertIn(phrase, source)


if __name__ == '__main__':
    unittest.main()


def test_invalid_hunk_explains_valid_recovery_without_changing_file(tmp_path):
    from theoffice.engine import Office
    from theoffice.tool_feedback import tool_error_feedback
    office=Office(tmp_path);office.new_project('Diff guidance')
    try:
        task=office.create_task('Implement',owner='Linus',state='backlog')
        run={'id':'r','kind':'task','task_id':task['id'],'agent':'Linus'}
        tool=office.tools_for(office.agents['Linus'],run)['edit_file']
        path=office.workspace/'file.txt';path.write_text('before\n')
        bad='--- a/file.txt\n+++ b/file.txt\n@@\n-before\n+after\n'
        with pytest.raises(ValueError) as error:tool('file.txt',diff=bad)
        result=tool_error_feedback('edit_file',tool,{'path':'file.txt','diff':bad},error.value)
        assert 'Invalid hunk header: @@' in result
        assert '@@ -10,2 +10,3 @@' in result and '--- a/path' in result and '+++ b/path' in result
        assert '*** Begin Patch' in result and 'pattern plus replacement' in result and 'reread' in result
        assert path.read_text()=='before\n'
        tool('file.txt',pattern='before',replacement='after')
        assert path.read_text()=='after\n'
    finally:office.pool.shutdown(wait=True);office.preview_sites.shutdown()
