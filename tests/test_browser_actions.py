"""browser_test reads what a model meant when it has one reading, says what it read, and rejects only the unreadable."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.browser_actions import normalize_actions, parse_command, to_runner, judge


class Commands(unittest.TestCase):
    def test_command_strings_have_one_reading(self):
        cases = {
            'viewport 1280x900': dict(action='viewport', width=1280, height=900),
            'count svg == 5': dict(action='count', selector='svg', value=5),
            'count .cloud 3': dict(action='count', selector='.cloud', value=3),
            "text body 'closed palette'": dict(action='text', selector='body', value='closed palette'),
            'click #start': dict(action='click', selector='#start'),
            'press Enter': dict(action='press', key='Enter'),
            "fill #name 'Ada Lovelace'": dict(action='fill', selector='#name', value='Ada Lovelace'),
            'wait 300': dict(action='wait', ms=300),
            'evaluate: document.title': dict(action='evaluate', expression='document.title'),
            'assert: __RT.state() == "TITLE"': dict(action='assert', expression='__RT.state()', expected='TITLE'),
            'assert document.hidden == false': dict(action='assert', expression='document.hidden', expected=False),
            'reload': dict(action='reload'),
            'visible .hud': dict(action='visible', selector='.hud'),
        }
        for text, expected in cases.items():
            with self.subTest(text=text): self.assertEqual(parse_command(text), expected)

    def test_unreadable_strings_are_rejected_with_the_shape_to_send(self):
        for text in ('frobnicate the page', 'count svg', 'viewport big', 'assert document.title'):
            with self.subTest(text=text):
                self.assertIsNone(parse_command(text))
                with self.assertRaisesRegex(ValueError, 'must be an object, not the string'): normalize_actions([text])


class Healing(unittest.TestCase):
    def test_json_encoded_objects_and_whole_string_arrays_are_decoded(self):
        actions, warnings = normalize_actions(['{"action":"count","selector":"svg","value":5}'])
        self.assertEqual(actions, [dict(action='count', selector='svg', value=5)]); self.assertIn('decoded a JSON-encoded object', warnings[0])
        actions, warnings = normalize_actions('[{"action":"press","key":"Enter"}]')
        self.assertEqual(actions, [dict(action='press', key='Enter')]); self.assertEqual(warnings, ['decoded actions from a string'])

    def test_an_invented_expected_key_is_read_as_expected(self):
        actions, warnings = normalize_actions([{'action': 'assert', 'expression': 'document.title', 'expected_value_is': 'Game'}])
        self.assertEqual(actions[0]['expected'], 'Game'); self.assertNotIn('expected_value_is', actions[0]); self.assertIn('read expected_value_is as expected', warnings[0])

    def test_one_slot_per_json_type_resolves_to_the_value_the_model_meant(self):
        family = dict(expected_value_true=True, expected_value_false=False, expected_value_null=None, expected_value_undefined='undefined',
                      expected_value_number=0, expected_value_object=None, expected_value_array=None)
        actions, warnings = normalize_actions([dict(family, action='assert', expression='__RT.state()', expected_value_string='PLAYING', expected_value_boolean=False)])
        self.assertEqual(actions[0]['expected'], 'PLAYING'); self.assertIn('read expected_value_string as expected', warnings[0])
        # Only slot echoes and fillers: the model asserts the expression holds.
        actions, warnings = normalize_actions([dict(family, action='assert', expression='typeof __RT === "object"', expected_value_string='n/a', expected_value_boolean=True)])
        self.assertEqual(actions[0]['expected'], True)
        # Two real candidates: the assertion is judged against either after the run.
        actions, warnings = normalize_actions([dict(family, action='assert', expression='__RT.state()', expected_value_string='PLAYING', expected_value_number=3)])
        self.assertEqual(sorted(map(str, actions[0]['expected_any'])), ['3', 'PLAYING']); self.assertNotIn('expected', actions[0])
        self.assertEqual(to_runner(actions), [dict(action='evaluate', expression='__RT.state()')])
        report = judge(dict(steps=[dict(action='evaluate', expression='__RT.state()', actual='PLAYING', passed=True)], errors=[], passed=True, coverage=dict(assertion=False)), actions)
        self.assertEqual((report['steps'][0]['action'], report['steps'][0]['passed'], report['passed'], report['coverage']['assertion']), ('assert', True, True, True))
        report = judge(dict(steps=[dict(action='evaluate', expression='__RT.state()', actual='TITLE', passed=True)], errors=[], passed=True), actions)
        self.assertFalse(report['passed']); self.assertIn('expected one of', report['errors'][0])

    def test_aliases_for_actions_and_keys(self):
        actions, warnings = normalize_actions([dict(type='type', target='#name', value='Ada'), dict(action='count', selector='svg', expected=5), dict(action='viewport', value='960x600'), dict(action='eval', script='1+1')])
        self.assertEqual(actions, [dict(action='fill', selector='#name', value='Ada'), dict(action='count', selector='svg', value=5), dict(action='viewport', width=960, height=600), dict(action='evaluate', expression='1+1')])
        self.assertEqual(len(warnings), 7)   # type→action, type→fill, target→selector, expected→value, value→width×height, eval→evaluate, script→expression

    def test_the_unreadable_is_still_rejected(self):
        with self.assertRaisesRegex(ValueError, 'assert needs expression'): normalize_actions([dict(action='assert', reducedMotion='reduce')])
        # An assert with no expected value at all has a reading (0320): look at the value. It runs as evaluate, unasserted.
        looked, _ = normalize_actions([dict(action='assert', expression='document.title')])
        self.assertEqual(to_runner(looked), [dict(action='evaluate', expression='document.title')])
        with self.assertRaisesRegex(ValueError, 'Unknown browser_test action'): normalize_actions([dict(action='teleport')])
        with self.assertRaisesRegex(ValueError, 'conflict'): normalize_actions([dict(action='assert', expression='0', expected=0, expected_value=False)])
        with self.assertRaisesRegex(ValueError, '1 to 30'): normalize_actions([])
        clean, warnings = normalize_actions([dict(action='assert', expression='document.title', expected='Game')])
        self.assertEqual(warnings, [])


if __name__ == '__main__':
    unittest.main()


class WhatTheModelReads(unittest.TestCase):
    """The schema alone lists every key of every action in one flat object; the model also gets a reference that says
    which keys belong to which action, so it never sends reducedMotion inside an assert or an assert without expected."""
    def test_every_action_and_key_is_documented_where_the_model_reads_it(self):
        import tempfile
        from theoffice.browser_actions import ACTIONS, ACTION_KEYS, KEY_USES, actions_reference
        from theoffice.engine import Office
        self.assertEqual(set(ACTIONS), set(ACTION_KEYS))
        reference = actions_reference()
        for name, (keys, what) in ACTION_KEYS.items(): self.assertIn(f'{name}{{{keys}}}' if keys else name + ':', reference)
        self.assertIn('assert{expression, expected}', reference); self.assertIn('media{reducedMotion}', reference)
        self.assertIn('print:', reference, 'a book or report is observed printed through the print step')
        self.assertIn('listen{ms?}', reference, 'music and effects are observed through the listen step')
        with tempfile.TemporaryDirectory() as root:
            o = Office(root, llm=object()); o.new_project('Game')
            tool = o.tools_for(o.agents['Riley'], dict(kind='review', task_id=None))['browser_test']
            schema = tool._tool_definition.parameters['actions']
            self.assertIn(reference, schema['description'])
            self.assertIn('each action takes ONLY the keys listed for it', schema['description'])
            props = schema['items']['properties']
            self.assertEqual(set(props) - {'action'}, set(KEY_USES))
            for key, use in KEY_USES.items(): self.assertEqual(props[key]['description'], use)
            self.assertEqual(props['reducedMotion']['enum'], ['reduce', 'no-preference'])
            self.assertIn('only its own keys', tool._tool_definition.description)
            o.pool.shutdown(wait=True); o.preview_sites.shutdown()
