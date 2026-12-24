"""A teammate's role is their persona AND their tools: the two must describe the same role.

- every tool a persona or the role's rules name is a tool that role receives;
- every duty a default persona states has its tool in the runs where that work is done;
- a role's tool list holds only tools some run of theirs sends (Theo's ask_customer is Theo's alone);
- a room saved with another role's tools loads without them, and the customer cannot add them back.
"""
import json
import re
import tempfile
import unittest
from pathlib import Path

import theoffice.customer_delegate as customer_delegate
from theoffice.context_packets import RULES_BROWSER, team_rules
from theoffice.engine import Office, ROLES, TOOL_META
from theoffice.tool_offer import RUN_AGENTS, RUN_KINDS, TASK_SHAPES, role_tools, sent_tools

PERSONA = {n: p for n, r, p, c, s in ROLES}
WORK = {'Theo': ('chat', 'task', 'audit'), 'Ada': ('task',), 'Linus': ('task',), 'Mara': ('task',), 'Riley': ('review',)}
# Each default persona's duties: (its wording, tools that perform it (any one), runs that do that work or None for WORK).
DUTIES = {
    'Theo': [('Maintain the shared delivery dashboard', ['update_dashboard'], None),
             ('you plan the content with plan_items', ['plan_items'], ('chat', 'audit')),
             ('you sign off by creating the base', ['create_task'], None),
             ('Reconcile obsolete tasks with manage_task', ['manage_task'], None),
             ('Read owner reports and QA outcomes', ['project_info'], None),
             ('Ask the customer only about genuine product choices', ['ask_customer'], ('chat', 'task')),
             ('Delegate implementation to its specialist owner', ['create_task', 'send_dm'], None),
             ('explicitly commission the final integrated solution', ['create_task'], None)],
    'Ada': [('deliver real usable assets and interfaces in the files assigned', ['write_file', 'edit_file'], None),
            ('verify its capabilities before designing around it', ['web_search', 'fetch_url', 'run_program', 'browser_test'], None),
            ('Work with Linus on the content interface', ['consult_specialist', 'send_dm'], None),
            ('Keep design studies under design/', ['write_file'], None),
            ('Render changed visuals and inspect them', ['render_file'], None),
            ('before publication', ['publish_preview'], None),
            ('Report gaps and the next step', ['report_progress'], None)],
    'Linus': [('You build the base first', ['publish_program', 'publish_preview'], None),
              ('Verify real library languages and APIs with executable probes', ['run_check'], None),
              ('Consult on material interface changes', ['consult_specialist'], None),
              ('Use cohesive modules and targeted edits', ['edit_file'], None),
              ('Test real production behavior', ['run_program', 'browser_test'], None),
              ('publish the actual solution entry', ['publish_program', 'publish_preview'], None),
              ('Report verified progress', ['report_progress'], None)],
    'Mara': [('Inspect real dependencies and test load-bearing assumptions', ['run_check', 'run_program'], None),
             ('research', ['web_search', 'fetch_url'], None),
             ('Every project starts from your architecture in docs/architecture.md', ['write_file', 'edit_file'], None),
             ('the diagrams that show them, each verified to render', ['render_file'], None),
             ('Resolve escalations with a concrete executable next step', ['resolve_review'], ('peer_review',)),
             ('Deliver reusable research or implementation in your assigned files', ['write_file', 'edit_file'], None),
             ('report its product impact through report_progress', ['report_progress'], None)],
    'Riley': [('Read the delivery dashboard and task criteria', ['project_info'], None),
              ('execute actual behavior with browser_test or run_program', ['browser_test', 'run_program'], None),
              ('inspect real artifacts', ['read_file', 'render_file'], None),
              ('Report reproducible defects', ['finish_review'], None),
              ('Inspect visuals in the delivered page', ['browser_test'], None)],
}


class RoleAlignment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.o = Office(self.tmp.name); self.o.new_project('Roles')
        self.addCleanup(lambda: (self.o.pool.shutdown(wait=True), self.o.preview_sites.shutdown()))

    def sends(self, a, kind):
        if a['name'] not in RUN_AGENTS.get(kind, (a['name'],)): return set()
        out = set()
        for task in TASK_SHAPES:
            run = dict(kind=kind, id='x', task_id=1 if task else None)
            out |= set(sent_tools(a, run, task, self.o.tools_for(a, run)))
        return out

    def test_every_tool_a_role_text_names_is_a_tool_the_role_receives(self):
        known = set(self.o.tools_for(self.o.agents['Theo'], dict(kind='chat', id='x'))) | set(TOOL_META)
        pattern = re.compile(r'(?<![\w.])(' + '|'.join(sorted(known, key=len, reverse=True)) + r')(?![\w])')
        for name, a in self.o.agents.items():
            receivable = set().union(*(self.sends(a, k) for k in RUN_KINDS))
            rules = customer_delegate.RULES + RULES_BROWSER if name == customer_delegate.NAME else team_rules(name)   # the delegate is not on the team: her runs carry her own rules
            for where, text in (('persona', a['personality']), ('rules', rules)):
                self.assertEqual(set(pattern.findall(text)) - receivable, set(), (name, where))
        self.assertNotIn('run_check', team_rules('Theo'))
        self.assertIn('assign the focused probe to the specialist', team_rules('Theo'))

    def test_every_duty_of_a_default_persona_has_its_tool_where_the_work_is_done(self):
        for name, duties in DUTIES.items():
            a = self.o.agents[name]
            self.assertEqual(a['personality'], PERSONA[name])
            for phrase, tools, runs in duties:
                self.assertIn(phrase, a['personality'], (name, 'duty wording changed: update DUTIES'))
                for kind in runs or WORK[name]:
                    self.assertTrue(set(tools) & self.sends(a, kind), (name, phrase, kind))

    def test_tool_lists_hold_only_the_roles_own_tools(self):
        for name, a in self.o.agents.items():
            self.assertEqual({t for t in a['tools'] if not self.sends_any(a, t)}, set(), name)
        theo_only = {'ask_customer', 'manage_task', 'revise_task', 'update_dashboard', 'delegate_feedback', 'resolve_stall'}
        for name in ('Ada', 'Linus', 'Mara', 'Riley'): self.assertFalse(theo_only & set(self.o.agents[name]['tools']), name)
        self.assertTrue(theo_only <= set(self.o.agents['Theo']['tools']))
        self.assertEqual([n for n, a in self.o.agents.items() if 'resolve_review' in a['tools']], ['Mara'])
        self.assertEqual([n for n, a in self.o.agents.items() if 'finish_review' in a['tools']], ['Riley'])

    def sends_any(self, a, tool):
        return any(tool in self.sends(a, k) or (tool == 'run_program' and 'run_check' in self.sends(a, k)) for k in RUN_KINDS)

    def test_a_saved_room_with_another_roles_tools_loads_without_them(self):
        pid = self.o.project['id']
        state = Path(self.tmp.name) / pid / '.office.json'
        data = json.loads(state.read_text())
        data['agents']['Linus']['tools'] += ['ask_customer', 'manage_task', 'resolve_stall', 'finish_review']
        data['agents']['Theo']['tools'] += ['resolve_review']
        state.write_text(json.dumps(data))
        again = Office(self.tmp.name); again.open_project(pid)
        try:
            self.assertFalse({'ask_customer', 'manage_task', 'resolve_stall', 'finish_review'} & set(again.agents['Linus']['tools']))
            self.assertNotIn('resolve_review', again.agents['Theo']['tools'])
            self.assertIn('write_file', again.agents['Linus']['tools'])   # the role's own tools stay
        finally: again.pool.shutdown(wait=True); again.preview_sites.shutdown()

    def test_the_customer_cannot_give_a_role_another_roles_tool(self):
        with self.assertRaisesRegex(ValueError, 'Not part of Linus’s role'):
            self.o.set_agent('Linus', tools=self.o.agents['Linus']['tools'] + ['ask_customer'])
        self.assertNotIn('ask_customer', self.o.agents['Linus']['tools'])
        self.o.set_agent('Linus', tools=[t for t in self.o.agents['Linus']['tools'] if t != 'whiteboard_write'])   # unchecking stays free
        self.assertNotIn('whiteboard_write', self.o.agents['Linus']['tools'])
        self.assertEqual(role_tools('Riley', TOOL_META) & {'ask_customer', 'resolve_review'}, set())


if __name__ == '__main__':
    unittest.main()
