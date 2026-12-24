"""A wrong argument name costs a whole model turn. Names from other tools' vocabularies are read where they have one reading."""
import json
import tempfile
import time
import unittest
from types import SimpleNamespace

import theoffice.tool_arguments as tool_arguments
from theoffice.engine import Office


class Reading(unittest.TestCase):
    def test_other_file_tools_offset_and_limit_are_lines(self):
        args, said = tool_arguments.read('read_file', dict(path='src/a.js', offset=40, limit=20))
        self.assertEqual(args, dict(path='src/a.js', start_line=40, end_line=59)); self.assertEqual(said, ['offset=40 as start_line=40', 'limit=20 as end_line=59'])
        self.assertEqual(tool_arguments.read('read_file', dict(path='a', limit=30))[0], dict(path='a', end_line=30))
        self.assertEqual(tool_arguments.read('read_file', dict(path='a', offset=5, start_line=9)), (dict(path='a', offset=5, start_line=9), []), 'the tool\'s own name wins: the call fails as before')

    def test_one_file_to_check_is_a_list_of_paths(self):
        self.assertEqual(tool_arguments.read('validate_files', dict(path='src/a.js')), (dict(paths=['src/a.js']), ['path as paths']))
        self.assertEqual(tool_arguments.read('validate_files', dict(files=['a.js', 'b.js']))[0], dict(paths=['a.js', 'b.js']))

    def test_a_window_size_on_a_browser_test_is_its_first_action(self):
        actions = [dict(action='press', key='Enter')]
        args, said = tool_arguments.read('browser_test', dict(actions=actions, width=1280, height=720))
        self.assertEqual(args, dict(actions=[dict(action='viewport', width=1280, height=720), dict(action='press', key='Enter')])); self.assertEqual(len(said), 1)
        self.assertEqual(actions, [dict(action='press', key='Enter')], 'what the model sent is not changed')
        args, said = tool_arguments.read('browser_test', dict(actions=actions, width=1280))
        self.assertEqual(args, dict(actions=actions)); self.assertIn('without both width and height was left out', said[0])

    def test_the_environment_of_a_diagnostic(self):
        self.assertEqual(tool_arguments.read('run_check', dict(command='node', env=dict(SEED='7'))), (dict(command='node', environment_variables=dict(SEED='7')), ['env as environment_variables']))

    def test_a_name_with_no_single_reading_is_left_to_fail(self):
        for name, args in (('create_task', dict(title='Build', owner_note='soon')), ('write_file', dict(path='a', content='b', mode='append')), ('read_file', dict(path='a', offset='the end'))):
            self.assertEqual(tool_arguments.read(name, args), (args, []))
        self.assertEqual(tool_arguments.note('read_file', []), '')


class InARun(unittest.TestCase):
    def test_the_call_succeeds_and_the_model_is_told_the_tools_own_words(self):
        requests = []
        class Model:
            def generate(self, *args, **kwargs):
                requests.append(json.loads(json.dumps(kwargs['messages'], default=str)))
                if len(requests) == 1:
                    return SimpleNamespace(content='', tool_calls=[dict(name='read_file', arguments=dict(path='notes.txt', offset=2, limit=2), call_id='c1'),
                                                                   dict(name='validate_files', arguments=dict(path='data.json'), call_id='c2')], finish_reason='stop', metadata={}, usage=None, reasoning=None)
                return SimpleNamespace(content='Read.', tool_calls=[], finish_reason='stop', metadata={}, usage=None, reasoning=None)
        with tempfile.TemporaryDirectory() as tmp:
            office = Office(tmp, llm=Model()); office.new_project('Lenient')
            (office.workspace / 'notes.txt').write_text('one\ntwo\nthree\nfour\n'); (office.workspace / 'data.json').write_text('{"ok": true}'); (office.workspace / 'broken.json').write_text('{')
            rid = office.start_chat('Linus', 'Read lines two and three.'); deadline = time.monotonic() + 20
            while time.monotonic() < deadline and office.runs[rid]['status'] in ('queued', 'running'): time.sleep(.01)
            office.pool.shutdown(wait=True); office.preview_sites.shutdown()
            run = office.runs[rid]; results = {x['name']: x['text'] for x in run['trace'] if x.get('kind') == 'tool_result'}
        self.assertEqual(run['status'], 'completed', run.get('error'))
        self.assertIn('two', results['read_file']); self.assertIn('three', results['read_file']); self.assertNotIn('four', results['read_file'])
        self.assertIn('#FALLBACK read_file read its arguments leniently: offset=2 as start_line=2; limit=2 as end_line=3. Next time send them under the names in its signature.', results['read_file'])
        self.assertNotIn('broken.json', results['validate_files'], 'only the file that was named is checked'); self.assertIn('#FALLBACK validate_files read its arguments leniently: path as paths.', results['validate_files'])


if __name__ == '__main__':
    unittest.main()
