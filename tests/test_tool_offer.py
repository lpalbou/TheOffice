"""A model knows only the tools a request gives it: no request may name a tool it does not send, the Tools panel says
which runs send each tool, and a call the model writes for a tool it lacks is fed back instead of ending the run."""
import json
import re
import tempfile
import time
import unittest
from types import SimpleNamespace

from theoffice.collaboration_policy import allowed_tools
from theoffice.engine import Office, TOOL_META
from theoffice.tool_offer import RUN_AGENTS, RUN_KINDS, TASK_SHAPES, offered_text, sent_tools, tool_access

# The exact reply that ended Theo's chat in the TheForge FlashNext room (2026-11-15, 12:19).
MARKUP = ('<tool_call>\n<function=run_check>\n<parameter=command>\npython3 -c "import abstractcore; print(abstractcore.__version__)"\n'
          '</parameter>\n</function>\n</tool_call>')


class Recorder:
    """Records every request; replies from a script (the last entry repeats)."""
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def generate(self, *args, **kwargs):
        tools = kwargs.get('tools') or []
        self.requests.append(dict(system=kwargs.get('system_prompt') or '', messages=json.loads(json.dumps(kwargs.get('messages') or [], default=str)),
                                  tools={t._tool_definition.name: json.dumps(t._tool_definition.to_dict()) for t in tools}))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return SimpleNamespace(content=reply.get('content', ''), tool_calls=reply.get('tool_calls', []), finish_reason='stop',
                               metadata=dict(reply.get('metadata', {})), usage=None, reasoning=None)


def mentioned(text, names):
    return set(re.findall(r'(?<![\w.])(' + '|'.join(sorted(map(re.escape, names), key=len, reverse=True)) + r')(?![\w])', text))


class ToolOffer(unittest.TestCase):
    def room(self, model):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        o = Office(self.tmp.name, llm=model); o.new_project('Harness')
        self.addCleanup(lambda: (o.pool.shutdown(wait=True), o.preview_sites.shutdown()))
        return o

    def finish(self, o, run_id):
        run = o.runs[run_id]; deadline = time.monotonic() + 10
        while time.monotonic() < deadline and run['status'] in ('queued', 'running'): time.sleep(.01)
        return run

    def test_every_chat_request_names_only_the_tools_it_sends(self):
        model = Recorder(dict(content='Noted.'))
        o = self.room(model); known = set(TOOL_META) | set(o.tools_for(o.agents['Theo'], dict(kind='chat', id='x')))
        with self.assertRaisesRegex(ValueError, 'Cleo is not active in this room: write to Theo.'): o.start_chat('Cleo', 'Check the environment.')   # this room has no delegate: her conversation has its own tests
        for name in o.team():
            before = len(model.requests)
            self.assertEqual(self.finish(o, o.start_chat(name, 'Check the environment.'))['status'], 'completed', name)
            for request in model.requests[before:]:
                policy = request['system'].split('\nContext: ')[0]   # Office's instructions; the Context records are evidence
                sent = set(request['tools'])
                self.assertFalse(mentioned(policy, known) - sent, (name, 'system prompt names unsent tools'))
                for tool, definition in request['tools'].items():
                    self.assertFalse(mentioned(definition, known) - sent - {tool}, (name, tool, 'definition names unsent tools'))
        theo = next(r for r in model.requests if r['system'].startswith('You are Theo'))
        self.assertNotIn('run_check', theo['system'])
        self.assertNotIn('run_check', theo['tools'])

    def test_static_policy_names_no_unsent_tool_in_any_run(self):
        o = self.room(Recorder(dict(content='ok')))
        from theoffice.context_packets import team_rules
        for name, a in o.agents.items():
            for kind in RUN_KINDS:
                for task in TASK_SHAPES:
                    run = dict(kind=kind, id='x', task_id=1 if task else None)
                    available = o.tools_for(a, run); known = set(available) | set(TOOL_META)
                    offered = sent_tools(a, run, task, available)
                    policy = offered_text(f'You are {name}, {a["role"]}. {a["personality"]}\n' + team_rules(name), offered, known)
                    self.assertFalse(mentioned(policy, known) - set(offered), (name, kind, task))

    def test_the_filter_keeps_what_the_run_can_use(self):
        text = 'Read the dashboard. Use run_check for probes. Use read_file for files.'
        self.assertEqual(offered_text(text, ['read_file'], {'run_check', 'read_file'}), 'Read the dashboard. Use read_file for files.')
        self.assertEqual(offered_text(text, ['read_file', 'run_check'], {'run_check', 'read_file'}), text)

    def test_a_call_to_an_unsent_tool_is_fed_back_and_never_shown(self):
        model = Recorder(dict(content=MARKUP, metadata=dict(tool_call_error=dict(code='unavailable_tool', available_tools=['read_file']))),
                         dict(content='AbstractCore is documented at abstractcore.ai; Linus can probe the environment.'))
        o = self.room(model)
        run = self.finish(o, o.start_chat('Theo', 'Investigate the framework.'))
        self.assertEqual(run['status'], 'completed')
        self.assertEqual(run['result'] if 'result' in run else run['trace'][-1]['text'], 'AbstractCore is documented at abstractcore.ai; Linus can probe the environment.')
        self.assertFalse(any('<tool_call>' in str(e.get('text', '')) for e in run['trace'] if e['kind'] == 'response'))
        self.assertFalse(any('<tool_call>' in str(h.get('text', '')) for h in o.agents['Theo']['history']))
        feedback = model.requests[1]['messages'][-1]['content']
        self.assertIn('Tools you can call now:', feedback); self.assertIn('read_file', feedback); self.assertNotIn('run_check', feedback)
        self.assertTrue(any(e['kind'] == 'rejected_tool_calls' for e in run['trace']))

    def test_a_model_that_keeps_calling_unsent_tools_fails_as_a_technical_problem(self):
        model = Recorder(dict(content=MARKUP, metadata=dict(tool_call_error=dict(code='unavailable_tool'))))
        o = self.room(model)
        run = self.finish(o, o.start_chat('Theo', 'Investigate the framework.'))
        self.assertNotEqual(run['status'], 'completed')
        self.assertIn('unparsed or incomplete tool call', run['error'])
        self.assertEqual(len(model.requests), 3)

    def test_the_tools_panel_reports_what_each_run_sends(self):
        o = self.room(Recorder(dict(content='ok')))
        state = o.snapshot()
        access = {n: tool_access(n, TOOL_META) for n in o.agents}
        self.assertEqual(access['Linus']['ask_customer']['runs'], [])            # Theo's: never sent to a specialist
        self.assertEqual(access['Linus']['manage_task']['runs'], [])
        self.assertEqual(access['Theo']['write_file']['runs'], [])
        self.assertEqual(access['Theo']['finish_review']['runs'], [])          # QA reviews are Riley's
        self.assertEqual(access['Riley']['finish_review']['runs'], ['review'])
        self.assertEqual(access['Theo']['resolve_stall'], dict(runs=['orchestration'], always=['orchestration']))
        self.assertEqual(access['Mara']['resolve_review']['runs'], ['peer_review'])
        self.assertIn('task', access['Linus']['run_program']['runs'])
        # In sync: a checked tool is sent exactly in the runs the panel lists (run_check rides on run_program).
        for name, a in o.agents.items():
            for kind in RUN_KINDS:
                if name not in RUN_AGENTS.get(kind, (name,)): continue   # the office never starts this run for them
                for task in TASK_SHAPES:
                    run = dict(kind=kind, id='x', task_id=1 if task else None)
                    sent = set(sent_tools(a, run, task, o.tools_for(a, run))) - {'run_check', 'create_replacement'}
                    expected = {t for t, x in access[name].items() if kind in x['runs'] and (t in a['tools'] or kind in x['always'])
                                and t in allowed_tools(a, run, task)}
                    self.assertEqual(sent, expected, (name, kind, task))
        self.assertEqual(state['tool_access']['Theo']['resolve_stall'], access['Theo']['resolve_stall'])
        self.assertEqual(state['run_labels']['orchestration'], 'stall recovery')


if __name__ == '__main__':
    unittest.main()
