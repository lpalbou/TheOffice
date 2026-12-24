"""The customer's delegate (customer_delegate.py).

Two rooms built complete and mediocre products: nobody in the room judged the product as the customer would. So a room
has a sixth teammate who is not on the team. She records what the customer wants before anyone plans, looks at the first
design, and uses every checked build; her runs hold the customer's words and nothing of the team's; what she says
reaches the team through the manager's plan; and a run of hers that fails or says nothing never holds the room."""
import json, sys, tempfile, time, unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.content_plan as content_plan
import theoffice.customer_delegate as customer_delegate
from theoffice.collaboration_policy import allowed_tools
from theoffice.context_packets import RULES_BROWSER
from theoffice.engine import Office, KICKOFF_PLANNED, now
from theoffice.tool_offer import role_tools, tool_access

BRIEF = 'An original shooter with three stages, each ending with a boss. It must feel fast.\nNever show a loading screen. No ads.'
BUILD = 'A drone that flies left on a 40 px sine and fires one aimed shot every 1.5 s; 3 hit points, 100 points. Check: it appears in stage 1 and its shot can hit the ship.'
UNITS = {'enemy': ['drone'], 'boss': ['warden']}
EXPERT = [dict(test='The game can be won by playing, without a test switch', status='works', observed='The play action reached the ending in 148 s with 1 life left'),
          dict(test='The second boss attacks where the player is', status='works', observed='With the ship at y=400 its 6 shots crossed y=380..420'),
          dict(test='A hit costs exactly one life and is not repeated while the ship blinks', status='works', observed='3 hits in 2 s cost 1 life; lives went 3, 2, 2, 2')]
WORDS = [dict(quote='three stages, each ending with a boss', source='brief'), dict(quote='Never show a loading screen', source='brief', prohibition=True),
         dict(quote='It must feel fast', source='brief'), dict(quote='No ads', source='brief', prohibition=True)]
INTENT = dict(words=WORDS, first_minutes='They open the page and are flying within five seconds. They clear the first stage, meet its boss and want to try the second at once.',
              conditions=['A first-time player reaches the first boss within three minutes', 'The game starts in under five seconds and never shows a loading screen'],
              disappoint=['A slow start', 'Three stages that play the same'], open_points=['Whether there is sound'],
              questions=[dict(question='Which games feel fast to you? A link or a picture helps.'), dict(question='Should a run be short or long?', choices=['About 5 minutes', 'About 20 minutes'])])
SAW = 'Opened the entry, started a run with the keyboard and played stage one to its boss in about two minutes; the ship answers at once.'
CUSTOMER = [('the brief', BRIEF)]


def call(name, cid, **arguments):
    return dict(name=name, arguments=arguments, call_id=cid)


class Scripted:
    """A model that records every request and answers from a script, one entry per call (the last one repeats)."""
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def generate(self, *args, **kwargs):
        self.requests.append(dict(system=kwargs.get('system_prompt') or '', messages=json.loads(json.dumps(kwargs.get('messages') or [], default=str)),
                                  tools=[t._tool_definition.name for t in kwargs.get('tools') or []], media=list(kwargs.get('media') or [])))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return SimpleNamespace(content=reply.get('content', ''), tool_calls=reply.get('calls', []), finish_reason='stop', metadata={}, usage=None, reasoning=None)


class Rules(unittest.TestCase):
    def test_a_quote_is_the_customers_own_words_or_it_is_refused_by_name(self):
        found = customer_delegate.check_intent(**INTENT, customer=CUSTOMER)
        self.assertEqual([w['quote'] for w in found['words']], ['Never show a loading screen', 'No ads', 'three stages, each ending with a boss', 'It must feel fast'], 'what must not be done comes first')
        self.assertEqual([w.get('prohibition') for w in found['words']], [True, True, None, None]); self.assertEqual({w['source'] for w in found['words']}, {'the brief'})
        across = customer_delegate.check_intent(**dict(INTENT, words=[dict(quote='It must feel fast. Never show a loading screen.')]), customer=CUSTOMER)
        self.assertEqual(across['words'][0]['quote'], 'It must feel fast. Never show a loading screen.', 'a quote may run over a line break of the brief')
        for bad in ('It must feel very fast', 'three stages, each ending with a big boss', 'it must feel fast'):
            with self.assertRaisesRegex(ValueError, 'This is not in the customer\'s words: “' + bad + '”'):
                customer_delegate.check_intent(**dict(INTENT, words=WORDS + [dict(quote=bad, source='brief')]), customer=CUSTOMER)
        with self.assertRaisesRegex(ValueError, 'is too short'): customer_delegate.check_intent(**dict(INTENT, words=[dict(quote='It')]), customer=CUSTOMER)
        self.assertEqual(customer_delegate.said_in('About 20 minutes', CUSTOMER + [('an answer', 'About 20 minutes')]), 'an answer')

    def test_the_record_is_short_and_its_open_points_stay_provisional(self):
        with self.assertRaisesRegex(ValueError, 'conditions takes at most 3'): customer_delegate.check_intent(**dict(INTENT, conditions=[f'The player can do thing number {n} in the game' for n in range(4)]), customer=CUSTOMER)
        with self.assertRaisesRegex(ValueError, 'questions takes at most 4'): customer_delegate.check_intent(**dict(INTENT, questions=[dict(question=f'Is option {n} what you want?') for n in range(5)]), customer=CUSTOMER)
        with self.assertRaisesRegex(ValueError, 'first_minutes says what a delighted customer sees'): customer_delegate.check_intent(**dict(INTENT, first_minutes='Fun.'), customer=CUSTOMER)
        intent = customer_delegate.new_intent(customer_delegate.check_intent(**INTENT, customer=CUSTOMER), '2026-12-13T10:00:00+00:00')
        self.assertEqual(set(intent), {'revision', 'time', 'words', 'first_minutes', 'conditions', 'disappoint', 'open_points', 'answers', 'verdicts'}); self.assertEqual(intent['revision'], 1)
        team = customer_delegate.for_team(intent)
        for part in ('WHAT THE CUSTOMER WANTS, as recorded by Cleo, who speaks for the customer in this room (revision 1). She is not on the team: nobody writes to her.',
                     '- (forbids: what this sentence says no, never or not to) “Never show a loading screen”', '- “It must feel fast”', 'Their first ten minutes, if they are delighted: They open the page',
                     '1. A first-time player reaches the first boss within three minutes', 'What would disappoint them:\n- A slow start',
                     'Left open by their words (provisional: not a requirement, and never a reason to hold a delivery):\n- Whether there is sound'):
            self.assertIn(part, team)
        item = customer_delegate.for_item(intent)
        self.assertEqual(len(item.splitlines()), 3, 'three lines for a builder'); self.assertIn('“Never show a loading screen”', item); self.assertIn('It succeeds for them when:', item)
        self.assertEqual((customer_delegate.for_team(None), customer_delegate.for_item(None), customer_delegate.note(None)), ('', '', ''), 'a room without a record adds nothing')

    def test_a_verdict_is_taken_against_the_customers_words_and_taste_is_never_a_blocker(self):
        verdict = lambda **over: customer_delegate.check_verdict(**dict(dict(stage='verdict', course='on course', enough='not yet', observed=SAW, quotes=['It must feel fast'], changes=['Start the first run from the title with one key'],
                                                                             keep=['The speed of the ship'], unknown=['Stage three'], blocker=None, customer=CUSTOMER), **over))
        self.assertEqual(verdict(), dict(course='on course', enough='not yet', observed=SAW, quotes=['It must feel fast'], changes=['Start the first run from the title with one key'], keep=['The speed of the ship'], unknown=['Stage three']))
        self.assertEqual(verdict(stage='design', enough='enough')['enough'], 'unknown', 'nothing is built when she looks at the design')
        for bad, why in ((dict(course='fine'), 'course is "on course" or "off course"'), (dict(enough='almost'), 'enough is "enough", "not yet" or "unknown"'), (dict(observed='Looks good.'), 'observed says what you did and what you saw'),
                         (dict(changes=['a', 'b', 'c', 'd']), 'changes takes at most 3'), (dict(quotes=['It must be beautiful']), 'This is not in the customer\'s words: “It must be beautiful”'),
                         (dict(course='off course', quotes=[]), '"off course" is said only against the customer\'s own words'), (dict(blocker=dict(what='I do not like the colours')), 'A blocker is'),
                         (dict(blocker=dict(what='The ship is too slow to feel right', quote='It should be pretty', evidence='Crossing the screen took four seconds in my run')), 'This is not in the customer\'s words'),
                         (dict(stage='design', blocker=dict(what='The first screen is a loading bar', quote='Never show a loading screen', evidence='design/presentation.html shows a loading bar')), 'A blocker is about a build you used')):
            with self.assertRaisesRegex(ValueError, why, msg=bad): verdict(**bad)
        held = verdict(course='off course', enough='not yet', blocker=dict(what='A loading screen stays for 20 seconds before the title', quote='Never show a loading screen', evidence='Opened the entry three times: a loading bar for 19 to 22 s each time'))
        self.assertEqual(held['blocker']['quote'], 'Never show a loading screen')
        said = customer_delegate.note(dict(held, stage='verdict', round=2))
        self.assertIn('used the build of round 2: she finds it off course and says it is not enough yet.', said); self.assertIn('She could not get past this: A loading screen stays for 20 seconds before the title.', said)
        self.assertEqual(said.count('. '), 2, 'three sentences for the customer, two without a blocker')

    def test_a_use_with_a_switch_in_the_address_is_not_the_customers_path(self):
        use = lambda cid, **arguments: [dict(kind='tool_call', name='browser_test', tool_call_id=cid, arguments=arguments), dict(kind='tool_result', name='browser_test', tool_call_id=cid, text='{"passed": true}')]
        entry = dict(preview='index.html', program_id='', task_id=1)
        self.assertEqual(content_plan.real_uses(customer_delegate.ordinary(use('a', page='index.html?god=1')), **entry), 0)
        self.assertEqual(content_plan.real_uses(customer_delegate.ordinary(use('a', page='index.html?god=1') + use('b', actions=[])), **entry), 1)
        self.assertEqual(customer_delegate.looked([dict(kind='tool_call', name='render_file', tool_call_id='r'), dict(kind='tool_result', name='render_file', tool_call_id='r', text='ERROR: File not found')]), 0)

    def test_her_runs_are_hers_alone_and_carry_her_tools_only(self):
        cleo = dict(name='Cleo', tools=['read_file', 'list_files', 'render_file', 'browser_test', 'run_program', 'write_file', 'send_dm', 'project_info'])
        self.assertEqual(allowed_tools(cleo, dict(kind='delegate', stage='intake')), {'read_file', 'list_files', 'render_file', 'browser_test', 'run_program', 'record_intent'})
        for stage in ('design', 'verdict'):
            self.assertEqual(allowed_tools(cleo, dict(kind='delegate', stage=stage)), {'read_file', 'list_files', 'render_file', 'browser_test', 'run_program', 'delegate_verdict'})
        for kind in ('chat', 'task', 'review', 'dm', 'meeting', 'consultation', 'audit'):
            self.assertEqual(allowed_tools(cleo, dict(kind=kind)), set(), kind)
        riley = dict(name='Riley', tools=['read_file', 'browser_test', 'run_program', 'record_intent', 'delegate_verdict'])
        for kind in ('review', 'task', 'delegate'):
            self.assertFalse(allowed_tools(riley, dict(kind=kind, stage='verdict')) & {'record_intent', 'delegate_verdict'}, kind)


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=object()); self.o.new_project('Comet Run', brief=BRIEF)
        self.o.project['content_plan'] = dict(rounds=0)            # what kickoff sets on a new project
        self.o.project['intake_wait'] = 0                          # the wait for the customer's answers has its own test
        self.write('docs/architecture.md', '# Architecture'); self.write('index.html', '<script src="src/engine.js"></script>\n<!-- content -->\n'); self.write('src/engine.js', 'const Game = {enemies: {}};\n')
        self.theo = dict(id='plan', kind='audit', cancel=False, trace=[], findings_pushed=True)
        self.started = []
        self.o._start = self.start; self.o._capacity_waited = lambda quiet: False

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def start(self, agent, prompt, kind, task_id=None, extra=None, defer=False):
        """In place of Office._start: records what would run. A run of the delegate is kept in the room, as the office reads where it stands."""
        run = dict(id=f'run-{len(self.started)}', agent=agent['name'], kind=kind, status='running', task_id=task_id, task_version=self.o.task(task_id)['version'] if task_id else None,
                   cancel=False, created=now(), trace=[dict(kind='request', text=prompt)], prompt=prompt, **(extra or {}))
        if kind == customer_delegate.RUN_KIND or (extra or {}).get('design_redraw'): self.o.runs[run['id']] = run
        self.started.append(run)
        return run

    def write(self, rel, text):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)

    def hers(self):
        return [r for r in self.started if r['kind'] == customer_delegate.RUN_KIND]

    def theirs(self):
        return [r for r in self.started if r['kind'] != customer_delegate.RUN_KIND]

    def tools(self, run):
        return self.o.tools_for(self.o.agents['Cleo'], run)

    def recorded(self, **over):
        """Her intake, done: the room has its intent record."""
        run = dict(id='intake', agent='Cleo', kind='delegate', stage='intake', status='running', cancel=False, trace=[]); self.o.runs['intake'] = run
        self.tools(run)['record_intent'](**dict(INTENT, **over)); run['status'] = 'completed'
        return self.o.project['intent']

    def uses(self, run, *pages):
        """She used the product in this run: three looks on the ordinary path, unless pages are named."""
        for n, page in enumerate(pages or ('', '', '')):
            run['trace'] += [dict(kind='tool_call', name='browser_test', tool_call_id=f'u{n}', arguments=dict(actions=[dict(action='wait', ms=100 + n)], **(dict(page=page) if page else {}))),
                             dict(kind='tool_result', name='browser_test', tool_call_id=f'u{n}', text='{"passed": true}')]

    def judge(self, used=True, **said):
        """Her run on the last checked build: started by the office, she uses the build and gives her verdict; the office then closes it."""
        before = len(self.hers()); self.o._delegate_tick(); run = self.hers()[-1]
        self.assertEqual(len(self.hers()), before + 1, 'one run of hers per check')
        if used: self.uses(run)
        answer = self.tools(run)['delegate_verdict'](**dict(dict(course='on course', enough='unknown', observed=SAW, quotes=['It must feel fast']), **said))
        run['status'] = 'completed'; self.o._delegate_tick()
        return run, answer

    def base(self, state='done'):
        t = self.o.create_team_task(self.theo, 'Theo', 'Base: Comet Run', 'Linus', acceptance_criteria=['The title screen starts the game'], independence_reason='the base')
        t.update(state=state, preview='index.html', evidence=[dict(kind='file', path='src/engine.js', time=now()), dict(kind='file', path='index.html', time=now())])
        return t

    def plan(self, *items, run=None):
        return self.o.plan_items('Theo', run or self.theo, [dict(dict(title='Drone', kind='enemy', owner='Linus', file='src/content/drone.js', build=BUILD), **item) for item in items])

    def round_done(self, *extra):
        if not self.o.base_task(): self.base()
        self.plan(*(extra or ({},)))
        for t in self.o.tasks:
            if t.get('item'): t.update(state='done')
        self.o._round_tick()
        return self.o.build_check_task()

    def check(self, t, thin=(), status='works'):
        """Riley's check of the whole build, reported and closed."""
        trace = []
        for n in range(content_plan.CHECK_USES):
            trace += [dict(kind='tool_call', name='browser_test', tool_call_id=f'c{n}', arguments=dict(page=f'index.html?stage={n}')), dict(kind='tool_result', name='browser_test', tool_call_id=f'c{n}', text='{"passed": true}')]
        run = dict(id=f'check-{t["id"]}', agent='Riley', kind='review', status='done', task_id=t['id'], cancel=False, created=now(), trace=trace); self.o.runs[run['id']] = run
        tools = self.o.tools_for(self.o.agents['Riley'], run)
        report = lambda: tools['finish_check']([dict(n=1, status=status, observed='Three stages finished with ?god=1 in 95 s')], [dict(id=i, status='as written', observed='Seen working in the default run for 30 s') for i in t['build_check']['items']], [], list(thin), EXPERT)
        try: report()
        except ValueError as refused:   # a line not observed is tried once more before the report is taken (the office asks for the attempt); the second report is accepted
            if 'not taken yet' not in str(refused): raise
            report()
        self.o._complete(self.o.agents['Riley'], run, 'Checked.')
        return self.o.project['content_plan']['checks'][-1]

    def audit(self):
        """Theo's board review, when the office would start one: its prompt, or None."""
        before = len(self.theirs()); self.o.project['delivery_audit_signature'] = 'before'; self.o.audit_board()
        return self.theirs()[-1]['prompt'] if len(self.theirs()) > before else None

    # ---- the room -------------------------------------------------------------------------------------------------
    def test_a_room_saved_with_its_five_teammates_is_unchanged(self):
        self.assertEqual(list(self.o.agents), ['Theo', 'Ada', 'Linus', 'Mara', 'Riley', 'Cleo']); self.assertTrue(self.o.delegate_on())
        self.assertEqual(self.o.agents['Cleo']['role'], "Customer's delegate"); self.assertEqual(set(self.o.agents['Cleo']['tools']), customer_delegate.tools())
        self.o._save(force=True); saved = self.o.workspace / '.office.json'
        data = json.loads(saved.read_text()); del data['agents']['Cleo']; saved.write_text(json.dumps(data))           # as a room saved before she existed
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
        self.o = Office(self.tmp.name, llm=object()); self.o._start = self.start
        self.assertEqual(list(self.o.agents), ['Theo', 'Ada', 'Linus', 'Mara', 'Riley']); self.assertFalse(self.o.delegate_on()); self.assertIsNone(self.o.intent())
        self.assertEqual(self.o.team(), self.o.agents)
        self.o.kickoff()
        [theo] = self.started
        self.assertEqual((theo['agent'], theo['kind']), ('Theo', 'chat'), 'no intake: Theo starts at once')
        self.assertEqual(theo['prompt'], content_plan.KICKOFF_LEVEL.format(line=self.o.level_line()) + KICKOFF_PLANNED + BRIEF, 'the kickoff prompt as it always was')
        self.assertEqual(self.o.project['kickoff_run_id'], theo['id']); self.assertNotIn('delegate_runs', self.o.project); self.assertNotIn('intent', self.o.project)
        self.o.project['initialization'].update(gate_opened=now(), signoff=dict(status='done'))                        # the first plans are signed
        self.base(); check = self.round_done(); self.check(check)
        self.assertNotIn('delegate_runs', self.o.project); self.assertFalse(self.o.delegate_waiting('check'))
        self.o._round_tick(); self.assertEqual(self.o.final_task()['checked_build']['round'], 1, 'a clean check goes to the customer as before')
        self.assertNotIn('Cleo', self.o.final_task()['context'])
        self.assertEqual(list(self.o.project_summary(self.o._room_records(self.o.workspace / '.office.json'), self.o.workspace)['usage']['agents']), ['Theo', 'Ada', 'Linus', 'Mara', 'Riley'])
        self.o._save(force=True); self.assertNotIn('Cleo', json.loads((self.o.workspace / '.office.json').read_text())['agents'], 'and it stays a room of five')

    def test_the_room_can_turn_her_off(self):
        self.o.project['delegate'] = False
        self.assertFalse(self.o.delegate_on()); self.o.kickoff()
        self.assertEqual([(r['agent'], r['kind']) for r in self.started], [('Theo', 'chat')])

    def test_her_intake_runs_before_theos_kickoff_and_his_prompt_carries_the_record(self):
        run_id = self.o.kickoff()
        [intake] = self.started
        self.assertEqual((intake['agent'], intake['kind'], intake['stage'], intake['id']), ('Cleo', 'delegate', 'intake', run_id))
        self.assertIn('INTAKE. A customer has just given the team this brief.', intake['prompt']); self.assertIn('THE BRIEF, word for word:\n' + BRIEF, intake['prompt'])
        self.assertIn('THE LEVEL THE CUSTOMER ASKED FOR: a STANDARD product', intake['prompt'])
        self.assertIsNone(self.o.project.get('kickoff_run_id'), 'Theo has not started'); self.assertEqual(self.o.kickoff(), run_id, 'asked again: the same intake, nothing new')
        self.o._delegate_tick(); self.assertEqual(len(self.started), 1, 'the room waits for her intake to end')
        said = self.tools(intake)['record_intent'](**INTENT)
        self.assertIn('Recorded (revision 1). 2 question(s) are shown to the customer', said)
        self.assertEqual(intake['delegate_record']['stage'], 'intake')
        intake['status'] = 'completed'; self.o._delegate_tick()
        theo = self.started[1]
        self.assertEqual((theo['agent'], theo['kind'], self.o.project['kickoff_run_id']), ('Theo', 'chat', theo['id']))
        self.assertTrue(theo['prompt'].startswith('WHAT THE CUSTOMER WANTS, as recorded by Cleo'), 'her record heads his kickoff')
        for part in ('- (forbids: what this sentence says no, never or not to) “Never show a loading screen”', 'Their first ten minutes, if they are delighted: They open the page', '2. The game starts in under five seconds',
                     'Left open by their words (provisional', KICKOFF_PLANNED + BRIEF):
            self.assertIn(part, theo['prompt'])
        self.assertEqual(self.o.project['delegate_runs']['intake']['status'], 'done')
        self.o._delegate_tick(); self.assertEqual(len(self.started), 2)

    def test_the_customers_pictures_reach_her_intake(self):
        png = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=='
        picture = self.o.add_attachment('mood.png', png); notes = self.o.add_attachment('notes.md', 'data:text/markdown;base64,VGhlIGJvc3NlcyBtdXN0IGJlIGh1Z2Uu')
        self.o.kickoff(); [intake] = self.started
        self.assertEqual(intake['attachment_ids'], [picture['id']]); self.assertIn('Their pictures and PDF files are attached to this message: mood.png.', intake['prompt'])
        self.assertIn(f'Their other files open with read_file: {notes["path"]} (notes.md).', intake['prompt'])
        self.tools(intake)['record_intent'](**dict(INTENT, words=WORDS + [dict(quote='The bosses must be huge', source='notes.md')]))
        self.assertEqual(self.o.project['intent']['words'][-1], dict(quote='The bosses must be huge', source='an attachment'), 'what they wrote in a file they attached is their words too')

    def test_a_quote_that_is_not_in_the_customers_words_is_refused(self):
        self.o.kickoff(); [intake] = self.started; record = self.tools(intake)['record_intent']
        with self.assertRaisesRegex(ValueError, 'This is not in the customer\'s words: “The game must have five stages”'):
            record(**dict(INTENT, words=WORDS + [dict(quote='The game must have five stages', source='brief')]))
        self.assertNotIn('intent', self.o.project); self.assertEqual(self.o.project.get('customer_questions', []), [], 'a refused record leaves nothing behind')
        record(**INTENT)
        intent = self.o.project['intent']
        self.assertEqual([w['quote'] for w in intent['words'][:2]], ['Never show a loading screen', 'No ads']); self.assertEqual((intent['answers'], intent['verdicts']), ([], []))
        riley = dict(id='review', agent='Riley', kind='review', status='running', cancel=False, trace=[])
        with self.assertRaisesRegex(ValueError, 'Only the customer\'s delegate records'): self.o.tools_for(self.o.agents['Riley'], riley)['record_intent'](**INTENT)

    def test_her_questions_do_not_hold_the_room_and_an_answer_joins_the_record(self):
        self.recorded()
        first, second = self.o.project['customer_questions']
        self.assertEqual((first['question'], first['delegate'], first['advisory'], second['choices']), ('Which games feel fast to you? A link or a picture helps.', True, True, ['About 5 minutes', 'About 20 minutes']))
        self.assertFalse(self.o.waiting_for_customer()); self.assertFalse(self.o.held(), 'nothing waits for an advisory question')
        state = self.o.snapshot()
        self.assertEqual([(i['agent'], i['kind'], i.get('advisory'), i['question_id']) for i in state['attention']], [('Cleo', 'question', True, first['id']), ('Cleo', 'question', True, second['id'])], 'shown, and answerable')
        summary = self.o.project_summary(self.o._room_records(self.o.workspace / '.office.json'), self.o.workspace)
        self.assertEqual((summary['status'], summary['attention']), ('new', 0))
        self.base(); self.assertTrue(self.o.planning_due(), 'the plan does not wait for her questions either')
        status = self.o._request_context(self.o.agents['Linus'], dict(kind='task', task_id=None))['project_status']
        self.assertNotIn('Open customer question', status); self.assertNotIn('Which games feel fast', self.o.item_context())
        said = self.o.answer_question(second['id'], 'About 20 minutes')
        self.assertEqual(said, dict(id=second['id'], answer='About 20 minutes', delivered=True, waiting=None))
        intent = self.o.project['intent']
        self.assertEqual(intent['revision'], 2)
        self.assertEqual(intent['answers'], [dict(question='Should a run be short or long?', answer='About 20 minutes', time=second['answered'], question_id=second['id'], revision=2)], 'their words, as they wrote them')
        self.assertEqual([(r['agent'], r.get('stage')) for r in self.started], [('Cleo', 'talk')], 'she reads it, and tells Theo what it changes; no run of Theo\'s for it'); self.assertNotIn('followup', second)
        self.assertEqual(len(intent['answers']), 1, 'in the record once, not again as a message to her')
        self.assertTrue(any('Your answer to Cleo is in the record of what you want (revision 2)' in e['text'] for e in self.o.events))
        self.assertIn('What the customer answered her since:\n- Should a run be short or long? → “About 20 minutes”', customer_delegate.for_team(self.o.intent()))
        with self.assertRaisesRegex(ValueError, 'already been answered'): self.o.answer_question(second['id'], 'Shorter')
        theos = dict(id='chat', agent='Theo', kind='chat', status='running', cancel=False, trace=[])
        self.o.tools_for(self.o.agents['Theo'], theos)['ask_customer']('Keyboard or gamepad?', ['Keyboard', 'Gamepad'])
        self.assertFalse(self.o.waiting_for_customer(), 'a question of Theo\'s is advice in a room with a delegate (the ruling of 20 December): the room goes on')
        self.assertTrue(self.o.project['customer_questions'][-1]['advisory'])
        self.assertIn('Theo', [i['agent'] for i in self.o.snapshot()['attention']], 'shown to the customer all the same')
        self.assertEqual(customer_delegate.said_in('About 20 minutes', self.o.customer_words()), 'an answer', 'and she may quote it from now on')

    def test_the_team_reads_what_the_customer_wants_where_it_plans_and_builds(self):
        self.assertEqual(self.o.item_request(dict(id=9, title='Drone', context=BUILD, item=dict(kind='enemy', file='src/content/drone.js', core=False, unit='drone'))).count('FOR THE CUSTOMER'), 0, 'no record: nothing is added')
        self.recorded()
        architecture = self.o.create_task('Architecture: Comet Run', owner='Mara', deliverable_type='document'); design = self.o.create_task('Design: Comet Run', owner='Ada', deliverable_type='design', audience='internal')
        self.o.project['initialization'] = dict(started=now(), architecture_task_id=architecture['id'], design_task_id=design['id'], gate_opened=now(), signoff=dict(status='done'))
        base = self.base(state='todo'); other = self.o.create_task('Sound notes', owner='Riley', deliverable_type='document')
        self.o.tick(0)
        requests = {r['task_id']: r['prompt'] for r in self.started if r['kind'] == 'task'}
        # Cleo speaks to Theo, Theo instructs the team: the record heads his kickoff and his plans, and nothing of it is written into a builder's request.
        for t in (base, architecture, design, other): self.assertNotIn('WHAT THE CUSTOMER WANTS', requests[t['id']], t['title'])
        self.assertIn('THE DESIGN SETS THE CEILING', requests[design['id']]); self.assertNotIn('THE DESIGN SETS THE CEILING', requests[base['id']])
        base.update(state='done'); self.o.project['content_plan']['checks'] = [dict(round=0, clean=True, level='standard', task_id=None, brief=[], items=[], defects=[], thin=[])]
        self.o._delegate_runs()['design_gate_over'] = True          # (the first design is still being drawn here; that no round is planned meanwhile has its own tests)
        self.plan({}); [drone] = self.o.open_items()
        request = self.o.item_request(drone)
        self.assertNotIn('FOR THE CUSTOMER', request); self.assertNotIn('recorded by their delegate', request)
        self.assertTrue(self.o._plan_steps([], []).startswith('WHAT THE CUSTOMER WANTS, as recorded by Cleo'), 'the record is the manager\'s')

    def test_she_looks_at_the_first_design_and_her_verdict_reaches_the_sign_off(self):
        self.recorded(); self.write('design/presentation.html', '<h1>Comet Run</h1>')
        architecture = self.o.create_task('Architecture: Comet Run', owner='Mara', deliverable_type='document'); architecture.update(state='done')
        design = self.o.create_task('Design: Comet Run', owner='Ada', deliverable_type='design', audience='internal')
        design.update(first_design=True, state='review', review=dict(status='round'), evidence=[dict(kind='file', path='design/presentation.html', time=now())])
        record = self.o.project['initialization'] = dict(started=now(), architecture_task_id=architecture['id'], design_task_id=design['id'])
        self.o._delegate_tick()
        [look] = self.hers()
        self.assertEqual((look['stage'], look['task_id']), ('design', design['id'])); self.assertIn('THE FIRST DESIGN.', look['prompt']); self.assertIn('The design files: design/presentation.html.', look['prompt'])
        self.o._open_gate('The team reviewed the first plans.'); self.o._signoff_tick(record)
        self.assertEqual(self.theirs(), [], 'the sign-off waits for her look at the design')
        verdict = self.tools(look)['delegate_verdict']; said = dict(course='off course', enough='unknown', observed='Looked at design/presentation.html: the first screen is a loading bar that fills before the title appears.',
                                                                    quotes=['Never show a loading screen'], changes=['Open on the title, ready to play'], keep=['The stark palette'])
        with self.assertRaisesRegex(ValueError, 'you have not looked at the design in this run'): verdict(**said)
        look['trace'] += [dict(kind='tool_call', name='render_file', tool_call_id='l', arguments=dict(path='design/presentation.html')), dict(kind='tool_result', name='render_file', tool_call_id='l', text='{"path": "design/presentation.html"}')]
        with self.assertRaisesRegex(ValueError, '"off course" is said only against the customer\'s own words'): verdict(**dict(said, quotes=[]))
        self.assertIn('Verdict recorded: off course.', verdict(**said))
        [kept] = self.o.project['intent']['verdicts']
        self.assertEqual((kept['stage'], kept['task_id'], kept['task_version'], kept['revision'], kept['enough']), ('design', design['id'], design['version'], 1, 'unknown'))
        look['status'] = 'completed'; self.o._delegate_tick(); self.o._delegate_tick(); self.o._signoff_tick(record)
        [ask] = self.theirs()
        self.assertEqual((ask['agent'], ask['kind'], ask['design_redraw'], ask['redraw_round']), ('Theo', 'audit', design['id'], 2), 'Cleo speaks to Theo: he orders the redraw')
        for part in ('THE DESIGN IS OFF COURSE.', 'round 2 of 3', '1. Open on the title, ready to play', '“Never show a loading screen”', 'create ONE design task for Ada', 'Ada reads your task, not Cleo\'s verdict'): self.assertIn(part, ask['prompt'])
        self.assertNotIn('THIS REDRAW IS NARROW', ask['prompt'], 'the first redraw is the whole design')
        self.assertTrue(self.o.design_gate()); self.assertEqual(len(self.theirs()), 1, 'no sign-off, so no base, while he orders it')
        again = _theo_redraws(self)
        self.assertEqual((again['owner'], again['deliverable_type'], again['created_by']), ('Ada', 'design', 'Theo')); self.assertTrue(any('Nothing is built until Cleo finds it on course' in e['text'] for e in self.o.events))
        self.o._signoff_tick(record); self.assertEqual(len(self.theirs()), 1, 'nor while it is drawn')
        self.o._delegate_tick(); self.assertEqual((design['state'], design['accepted_by']), ('done', 'superseded'), 'the first drawing is not also sent round its own review')
        self.o._delegate_tick(); self.assertEqual(len(self.hers()), 1, 'she looks again when the redraw is delivered, not before')
        again.update(resume_required=True, submission_hold=True); self.o._delegate_tick()             # its turns ran out before it was delivered
        self.assertEqual((again['state'], again['resume_required'], again['submission_hold']), ('todo', False, False), 'the office takes it up again, once: nobody else can before the sign-off')
        self.assertIn('Your redraw stopped before it was delivered', again['restart_note']); self.assertEqual(len(self.hers()), 1)
        again.update(resume_required=True); self.o._delegate_tick(); stopped = self.hers()[-1]
        self.assertEqual((len(self.hers()), stopped['task_id']), (2, again['id']), 'stopped a second time: she looks at the design as it stands')
        del self.started[-1]; self.o.runs.pop(stopped['id'], None); self.o.project['delegate_runs'].pop('design', None); again.update(resume_required=False)   # (for the rest of this test the redraw is delivered instead)
        again.update(state='review', evidence=[dict(kind='file', path='design/presentation.html', time=now())]); self.o._signoff_tick(record); self.assertEqual(len(self.theirs()), 1)
        self.o._delegate_tick(); second = self.hers()[-1]
        self.assertEqual((len(self.hers()), second['stage'], second['task_id']), (2, 'design', again['id']))
        second['trace'] += [dict(kind='tool_call', name='render_file', tool_call_id='l2', arguments=dict(path='design/presentation.html')), dict(kind='tool_result', name='render_file', tool_call_id='l2', text='{"path": "design/presentation.html"}')]
        self.tools(second)['delegate_verdict'](course='on course', enough='unknown', observed='Looked at design/presentation.html again: it opens on the title, ready to play.', quotes=['Never show a loading screen'])
        second['status'] = 'completed'; self.o._delegate_tick(); self.o._signoff_tick(record)
        signoff = self.theirs()[-1]; self.assertEqual(len(self.theirs()), 2)
        self.assertEqual((signoff['agent'], signoff['kind'], signoff['initialization_signoff']), ('Theo', 'audit', True)); self.assertIn('ON COURSE', signoff['prompt'])
        self.assertEqual(len([t for t in self.o.tasks if t['title'].startswith('Design, round')]), 1, 'on course: no further redraw')

    def test_the_team_re_aligns_when_the_customer_says_or_shows_something_new(self):
        self.recorded(); self.write('design/presentation.html', '<h1>Comet Run</h1>')
        architecture = self.o.create_task('Architecture: Comet Run', owner='Mara', deliverable_type='document'); architecture.update(state='done')
        design = self.o.create_task('Design: Comet Run', owner='Ada', deliverable_type='design', audience='internal')
        design.update(first_design=True, state='review', review=dict(status='round'), evidence=[dict(kind='file', path='design/presentation.html', time=now())])
        record = self.o.project['initialization'] = dict(started=now(), architecture_task_id=architecture['id'], design_task_id=design['id'])
        looked = lambda run, n: run['trace'].extend([dict(kind='tool_call', name='render_file', tool_call_id=f'l{n}', arguments=dict(path='design/presentation.html')), dict(kind='tool_result', name='render_file', tool_call_id=f'l{n}', text='{"path": "design/presentation.html"}')])
        self.o._delegate_tick(); first = self.hers()[-1]; looked(first, 1)
        self.tools(first)['delegate_verdict'](course='on course', enough='unknown', observed='Looked at design/presentation.html: it opens on the title, ready to play.', quotes=['Never show a loading screen'])
        first['status'] = 'completed'; self.o._delegate_tick()
        self.o._open_gate('The team reviewed the first plans.'); self.o._signoff_tick(record); record['signoff'] = dict(status='done')      # the team builds on it
        self.o._delegate_tick(); self.assertEqual(len(self.hers()), 1, 'nothing new: she does not look twice')
        question = next(q for q in self.o.project['customer_questions'] if q.get('delegate'))
        self.o.project['intent']['verdicts'][-1]['time'] = '2026-01-01T00:00:00+00:00'      # her look was a while ago (times are kept to the second)
        self.o.answer_question(question['id'], 'Like the arcade pictures I attached: detailed sprites, dense backgrounds.')
        self.o._delegate_tick(); talk = self.hers()[-1]; self.assertEqual((len(self.hers()), talk['stage']), (2, 'talk'), 'she reads their answer first'); _answer(self, talk, reply='Noted: detailed sprites.')
        self.o._delegate_tick(); second = self.hers()[-1]
        self.assertEqual((len(self.hers()), second['stage'], second['task_id']), (3, 'design', design['id']), 'the customer added something: she looks at what exists again')
        self.assertTrue(second['prompt'].startswith('NEW FROM THE CUSTOMER since you last looked:')); self.assertIn('“Like the arcade pictures I attached: detailed sprites, dense backgrounds.”', second['prompt'])
        looked(second, 2)
        self.tools(second)['delegate_verdict'](course='off course', enough='unknown', observed='Looked again at design/presentation.html: flat shapes, where their pictures are detailed sprites.',
                                               quotes=['Like the arcade pictures I attached: detailed sprites, dense backgrounds.'], changes=['Draw the ship and enemies as detailed sprites'])
        second['status'] = 'completed'; self.o._delegate_tick()
        redraw = _theo_redraws(self, check=lambda ask: self.assertIn('Draw the ship and enemies as detailed sprites', ask['prompt']))
        self.assertEqual((redraw['owner'], redraw['deliverable_type']), ('Ada', 'design'), 'off course against what they showed: Theo has it drawn again, although the team had started')
        self.o.project['content_plan']['planned_at'] = '2026-01-01T00:00:00+00:00'; self.base(); steps = self.o._plan_steps([], [])
        self.assertTrue(steps.startswith('NEW FROM THE CUSTOMER SINCE YOUR LAST PLAN:')); self.assertIn('made again from the current design, as new units or whole files, not patched', steps)

    def test_a_design_still_off_course_after_three_looks_is_carried_and_the_team_builds(self):
        # The owner, 14 December: work that needs the design waits until it is agreed; otherwise the room loops on a design nobody agreed.
        self.recorded(); self.write('design/presentation.html', '<h1>Comet Run</h1>')
        architecture = self.o.create_task('Architecture: Comet Run', owner='Mara', deliverable_type='document'); architecture.update(state='done')
        design = self.o.create_task('Design: Comet Run', owner='Ada', deliverable_type='design', audience='internal')
        design.update(first_design=True, state='review', review=dict(status='round'), evidence=[dict(kind='file', path='design/presentation.html', time=now())])
        record = self.o.project['initialization'] = dict(started=now(), architecture_task_id=architecture['id'], design_task_id=design['id'])
        self.o._open_gate('The team reviewed the first plans.')
        def look_off_course(n):
            self.o._delegate_tick(); look = self.hers()[-1]; self.assertEqual(len(self.hers()), n + 1)
            look['trace'] += [dict(kind='tool_call', name='render_file', tool_call_id=f'l{n}', arguments=dict(path='design/presentation.html')), dict(kind='tool_result', name='render_file', tool_call_id=f'l{n}', text='{"path": "design/presentation.html"}')]
            self.tools(look)['delegate_verdict'](course='off course', enough='unknown', observed=f'Look {n}: the first screen of design/presentation.html is still a loading bar.', quotes=['Never show a loading screen'], changes=['Open on the title'])
            look['status'] = 'completed'; self.o._delegate_tick(); self.o._signoff_tick(record)
        for n in range(customer_delegate.DESIGN_ROUNDS):
            look_off_course(n)
            if n < customer_delegate.DESIGN_ROUNDS - 1:
                if n + 2 >= customer_delegate.REDRAW_NARROW_FROM:
                    # The narrow redraw is the office's own: one named thing, the first change, no manager run (The Hollow Crown, 22 December: asked for the cast sheets, he had the guardians drawn).
                    redraw = _office_redraws(self, n + 2, design); self.assertEqual(redraw['title'], f'Design, round {n + 2}: Open on the title'); self.assertIn('THIS REDRAW IS NARROW', redraw['context']); self.assertNotIn('\n2. ', redraw['context'])
                else:
                    redraw = _theo_redraws(self, n + 2, check=lambda ask: self.assertNotIn('THIS REDRAW IS NARROW', ask['prompt']))
                redraw.update(state='review', evidence=[dict(kind='file', path='design/presentation.html', time=now())])
        asks = [r for r in self.theirs() if r.get('design_redraw')]; self.assertEqual(len(asks), 1, 'three looks: one redraw asked of Theo, the narrow one made by the office')
        # The customer is not asked (their ruling): the design is carried, her changes head the sign-off, and she judges the build.
        self.assertEqual([q for q in self.o.project['customer_questions'] if q.get('design_decision')], [])
        self.assertFalse(self.o.design_gate()); self.assertTrue(self.o.project['delegate_runs']['design_gate_over']); self.assertFalse(self.o.waiting_for_customer())
        self.assertTrue(any('After 3 rounds the design is still off course on: she would change first: Open on the title' in e['text'] and 'The customer is not asked' in e['text'] for e in self.o.events))
        self.o._signoff_tick(record); signoff = self.theirs()[-1]
        self.assertTrue(signoff.get('initialization_signoff')); self.assertIn('OFF COURSE', signoff['prompt']); self.assertIn('it is carried as it stands: the customer is not asked', signoff['prompt'])

    def test_the_team_starts_on_what_the_customer_answered_and_showed(self):
        self.o.project['intake_wait'] = 900
        self.o.kickoff(); [intake] = self.started
        self.tools(intake)['record_intent'](**INTENT); intake['status'] = 'completed'; self.o._delegate_tick()
        self.assertIsNone(self.o.project.get('kickoff_run_id'), 'no design and no plan before the customer has answered her')
        self.assertTrue(any('The team starts when they are answered, or in 15 minutes' in e['text'] for e in self.o.events)); self.assertTrue(self.o.intake_open())
        self.assertEqual(customer_delegate.INTAKE_WAIT, 0, 'by default a room does not wait: it starts, and re-aligns when the customer adds something')
        for q in [q for q in self.o.project['customer_questions'] if q.get('delegate')]: self.o.answer_question(q['id'], 'Like the pictures I attached.')
        self.assertFalse(self.o.intake_open()); self.o._delegate_tick()
        theo = self.started[-1]; self.assertEqual((theo['agent'], self.o.project['kickoff_run_id']), ('Theo', theo['id'])); self.assertIn('“Like the pictures I attached.”', theo['prompt'])

    def test_a_customer_who_does_not_answer_does_not_stop_the_room(self):
        self.o.project['intake_wait'] = 900
        self.o.kickoff(); [intake] = self.started
        self.tools(intake)['record_intent'](**INTENT); intake['status'] = 'completed'; self.o._delegate_tick()
        self.assertIsNone(self.o.project.get('kickoff_run_id'))
        self.o.project['intent']['time'] = '2026-12-13T00:00:00+00:00'; self.o._delegate_tick()      # the time given for it has run out
        self.assertEqual(self.started[-1]['agent'], 'Theo')

    def test_a_design_that_is_on_course_is_not_sent_back(self):
        self.recorded(); design = self.o.create_task('Design: Comet Run', owner='Ada', deliverable_type='design', audience='internal'); design.update(first_design=True, state='done')
        record = self.o.project['initialization'] = dict(started=now(), design_task_id=design['id'])
        self.o._delegate_tick(); [look] = self.hers()
        look['trace'] += [dict(kind='tool_call', name='render_file', tool_call_id='l', arguments=dict(path='design/presentation.html')), dict(kind='tool_result', name='render_file', tool_call_id='l', text='{"path": "design/presentation.html"}')]
        self.tools(look)['delegate_verdict'](course='on course', enough='unknown', observed='Looked at the title, the first stage and the boss screen: each opens at once and reads as fast.', changes=['Make the boss larger (taste)'])
        look['status'] = 'completed'; self.o._delegate_tick(); self.o._open_gate('The team reviewed the first plans.'); self.o._signoff_tick(record)
        prompt = self.theirs()[0]['prompt']
        self.assertIn('Course: ON COURSE.', prompt); self.assertIn('1. Make the boss larger (taste)', prompt); self.assertNotIn('Have Ada revise it once', prompt)

    def test_a_change_about_play_does_not_send_the_design_back(self):
        # Aurora · art 2, 21 December: two design rounds spent on "make the quality of action and feedback tangible beyond still pictures".
        self.recorded(); design = self.o.create_task('Design: Comet Run', owner='Ada', deliverable_type='design', audience='internal'); design.update(first_design=True, state='done')
        record = self.o.project['initialization'] = dict(started=now(), design_task_id=design['id'])
        self.o._delegate_tick(); [look] = self.hers()
        look['trace'] += [dict(kind='tool_call', name='render_file', tool_call_id='l', arguments=dict(path='design/presentation.html')), dict(kind='tool_result', name='render_file', tool_call_id='l', text='{"path": "design/presentation.html"}')]
        self.tools(look)['delegate_verdict'](course='off course', enough='unknown', observed='Looked at the title, the combat frame and the five worlds.', quotes=['It must feel fast'],
                                             changes=['Make the competitive quality of action and feedback tangible beyond still pictures.', 'Show the variety and pacing of encounters across the complete journey.'])
        look['status'] = 'completed'; self.o._delegate_tick()
        self.assertIsNone(self.o.project['delegate_runs'].get('redraw'), 'nothing a drawing can answer: the design stands')
        self.assertTrue(any('about play' in e['text'] and 'do not send the design back' in e['text'] for e in self.o.events))
        self.o._open_gate('The team reviewed the first plans.'); self.o._signoff_tick(record); prompt = self.theirs()[0]['prompt']
        self.assertIn('Course: OFF COURSE.', prompt); self.assertIn('1. Make the competitive quality of action', prompt, 'her changes reach the plan with her verdict')

    def test_a_redraw_lists_only_the_changes_a_drawing_can_answer(self):
        from theoffice.customer_delegate import redraw_request
        verdict = dict(course='off course', observed='Looked.', changes=['Draw the enemy roster at the finish of the combat frame, not as silhouettes.', 'Show the pacing of the encounters in play.'], keep=[])
        prompt = redraw_request(verdict, 5, 2, 3)
        self.assertIn('1. Draw the enemy roster', prompt); self.assertNotIn('pacing of the encounters', prompt)

    def test_a_verdict_on_a_build_she_did_not_use_in_this_run_is_refused(self):
        self.recorded(); check = self.round_done(); self.check(check)
        self.assertEqual(self.o.project['delegate_runs']['check'], dict(status='due', attempts=0, task_id=check['id'], round=1))
        self.assertTrue(any('Cleo, who speaks for the customer, uses this build next' in e['text'] for e in self.o.events))
        self.o._delegate_tick(); [run] = self.hers()
        self.assertEqual((run['stage'], run['task_id']), ('verdict', check['id']), 'on the check task: browser_test opens the entry the check used')
        for part in ('THE BUILD, round 1.', 'Open it with browser_test(actions=[...]): with no page given it opens the product\'s entry, index.html.', 'No test switch, no shortcut'):
            self.assertIn(part, run['prompt'])
        verdict = self.tools(run)['delegate_verdict']; said = dict(course='on course', enough='enough', observed=SAW, quotes=['It must feel fast'])
        with self.assertRaisesRegex(ValueError, r'you have used the product 0 time\(s\) in this run on the ordinary path, and three looks at different moments are needed. Open it with browser_test'): verdict(**said)
        self.uses(run, 'index.html?god=1&stage=3')
        with self.assertRaisesRegex(ValueError, r'you have used the product 0 time\(s\) in this run on the ordinary path'): verdict(**said)      # a test switch is not the customer's path
        self.assertEqual(self.o.project['intent']['verdicts'], [])
        for n in range(customer_delegate.VERDICT_LOOKS):
            run['trace'] += [dict(kind='tool_call', name='browser_test', tool_call_id=f'real{n}', arguments=dict(actions=[dict(action='press', key='Enter'), dict(action='wait', ms=100 + n)])), dict(kind='tool_result', name='browser_test', tool_call_id=f'real{n}', text='{"passed": true}')]
        self.assertIn('Verdict recorded: on course, enough.', verdict(**said))
        [kept] = self.o.project['intent']['verdicts']; measured = self.o.project['content_plan']['checks'][-1]
        self.assertEqual((kept['stage'], kept['round'], kept['task_id'], kept['build'], kept['revision']), ('verdict', 1, check['id'], measured['frozen']['id'], 1), 'bound to the check, its frozen build and the record')
        self.assertEqual(self.o.verdict_on(measured), kept); self.assertNotIn('attempts', check, 'her run is not an attempt on the check task')

    def test_theos_plan_waits_for_her_verdict_and_shows_it_in_place_of_the_three_consultations(self):
        self.recorded(); check = self.round_done()
        self.check(check, thin=[dict(what='Stage length', measured='30 s per stage', expected='60 to 75 s of authored waves')])
        self.assertTrue(self.o.delegate_waiting('check'))
        self.assertIsNone(self.audit(), 'Theo plans from her verdict'); self.o._round_tick(); self.assertIsNone(self.o.final_task())
        run, said = self.judge(enough='not yet', changes=['Start the first run from the title with one key', 'Make the first boss fill a third of the screen'], keep=['The speed of the ship'], unknown=['Stage three'])
        self.assertFalse(self.o.delegate_waiting('check'))
        prompt = self.audit()
        self.assertTrue(prompt.endswith('you plan the next round or commission the final.')); steps = prompt[prompt.index('WHAT THE CUSTOMER WANTS'):]
        self.assertTrue(steps.startswith('WHAT THE CUSTOMER WANTS, as recorded by Cleo'), 'the record heads every plan')
        for part in ('THE CUSTOMER\'S DELEGATE ON THIS BUILD. Cleo used the build of round 1 as the customer would. Her verdict comes first in your plan.\nCourse: ON COURSE. Enough for the customer: NOT YET.',
                     'What she did and saw: ' + SAW, 'Changes she asks for, the most important first:\n1. Start the first run from the title with one key\n2. Make the first boss fill a third of the screen',
                     'Keep: The speed of the ship', 'She did not observe: Stage three', 'She says the build is not enough for the customer yet: plan the round that makes it enough.',
                     'ask ONE specialist ONE question with consult_specialist', 'THE CHECK OF THE WHOLE BUILD WAS CLEAN (Riley, round 1)', '- Thin: Stage length'):
            self.assertIn(part, steps)
        self.assertLess(steps.index('THE CUSTOMER\'S DELEGATE ON THIS BUILD'), steps.index('THE CHECK OF THE WHOLE BUILD WAS CLEAN'), 'her verdict comes before what the check found')
        self.assertNotIn('hear the specialists', steps, 'in place of the three consultations'); self.assertNotIn('Ada on how it looks', steps)
        fresh = dict(id='plan-2', kind='audit', cancel=False, trace=[])
        self.assertIn('Planned 1 content item', self.plan(dict(title='One-key start', kind='core', file='src/engine.js', build='Start the first run from the title with one key, and the first boss fills a third of the screen'), run=fresh), 'her verdict was heard: no reminder to hear the specialists')

    def test_without_her_verdict_the_three_consultations_are_asked_as_before(self):
        self.recorded(); check = self.round_done()
        self.check(check, thin=[dict(what='Stage length', measured='30 s per stage', expected='60 to 75 s of authored waves')])
        self.o._delegate_tick(); [run] = self.hers(); run.update(status='completed')          # she ended without a verdict
        self.o._delegate_tick()
        self.assertEqual((self.o.project['delegate_runs']['check']['status'], len(self.hers())), ('skipped', 1), 'a run that said nothing is not tried again')
        self.assertTrue(any('Cleo gave no verdict on the build of round 1 (it ended without one): the team goes on without it.' in e['text'] for e in self.o.events))
        prompt = self.audit()
        self.assertIn('hear the specialists on this build, each once, with consult_specialist', prompt); self.assertNotIn('THE CUSTOMER\'S DELEGATE ON THIS BUILD', prompt)
        with self.assertRaisesRegex(ValueError, 'No specialist has been heard since the check of round 1'): self.plan(dict(title='Longer stage one', kind='core', file='src/engine.js'), run=dict(id='plan-2', kind='audit', cancel=False, trace=[]))

    def test_enough_sends_a_passed_build_to_the_customer_now(self):
        self.recorded(); check = self.round_done()
        self.check(check, thin=[dict(what='Music', measured='one tune', expected='a tune per stage')])
        self.o._round_tick(); self.assertIsNone(self.o.final_task(), 'not before she has used it')
        self.judge(enough='enough', changes=['A tune for the last stage'])
        self.assertFalse(self.o.improve_first(self.o.project['content_plan']['checks'][-1]), 'without her, a thin point would have asked for a round of improvement')
        self.o._round_tick(); final = self.o.final_task()
        self.assertEqual((final['checked_build']['round'], final['review']['verdict']), (1, 'pass')); self.assertIsNone(self.audit(), 'nothing left to plan')
        note = ' Cleo, who speaks for the customer in the room, used the build of round 1: she finds it on course and says it is enough. She would change first: A tune for the last stage.'
        self.assertTrue(final['context'].endswith(note)); self.assertIn(note, final['review']['summary'])
        self.assertEqual(final['state'], 'review', 'only the customer accepts'); self.assertNotIn('accepted_by', final)

    def test_enough_does_not_cut_short_the_rounds_a_full_room_promises(self):
        self.recorded(); self.o.project['level'] = 'full'
        global EXPERT; standard = EXPERT; self.addCleanup(lambda: globals().__setitem__('EXPERT', standard))
        EXPERT = standard + [dict(test='The charged shot does more damage than three normal shots', status='works', observed='Charged 8 against 3 x 1 on the same drone'),
                             dict(test='Score is kept across stages', status='works', observed='6200 at the end of stage 1 and still 6200 at the start of stage 2')]
        check = self.round_done(); self.check(check); self.judge(enough='enough')
        self.o._round_tick(); self.assertIsNone(self.o.final_task(), 'one checked round of the three a full room promises')
        self.assertTrue(self.o.planning_due())

    def test_not_yet_plans_another_round_while_one_is_left(self):
        self.recorded(); check = self.round_done(); measured = self.check(check)
        self.assertEqual(content_plan.findings_lines(measured, for_plan=True), [], 'a clean check with nothing to improve')
        self.judge(enough='not yet', changes=['Make the three stages differ: each plays the same now'])
        self.o._round_tick(); self.assertIsNone(self.o.final_task(), 'without her it would have gone to the customer'); self.assertTrue(self.o.planning_due())
        steps = self.o._plan_steps([], [])
        self.assertIn('THE CHECK OF THE WHOLE BUILD WAS CLEAN (Riley, round 1) and found nothing thin or wrong. Plan this round from what the customer\'s delegate says above.', steps)
        self.assertNotIn('First decide with the specialists', steps)
        record = self.o.project['content_plan']; record['extra_rounds'] = 1 - content_plan.MAX_ROUNDS       # no round left: it goes out, with her note
        self.o._round_tick()
        self.assertIn('she finds it on course and says it is not enough yet.', self.o.final_task()['context'])

    def test_unknown_changes_nothing(self):
        self.recorded(); check = self.round_done(); self.check(check); self.judge(enough='unknown')
        self.o._round_tick(); self.assertEqual(self.o.final_task()['checked_build']['round'], 1)

    def test_a_question_of_the_managers_never_holds_a_room_with_a_delegate(self):
        # The harness room, 20 December: Theo asked the customer about a contradiction he saw during the kickoff, and the room waited for an answer that was never coming.
        self.recorded()
        run = dict(id='run-theo-chat', agent='Theo', kind='chat', task_id=None, cancel=False)
        said = self.o.tools_for(self.o.agents['Theo'], run)['ask_customer']('Which token counter defines the benchmark?', ['The provider\'s', 'A fixed estimate'])
        self.assertIn('the team does not wait', said)
        q = self.o.project['customer_questions'][-1]; self.assertTrue(q['advisory']); self.assertTrue(q['team'])
        self.assertFalse(self.o.waiting_for_customer(), 'advisory: the room goes on')
        self.o.project['customer_questions'].append(dict(id='old', question='Saved as holding before the ruling', choices=[], created=now()))
        self.assertTrue(self.o.waiting_for_customer()); self.o._save(force=True); self.o.open_project(self.o.project['id'])
        self.assertFalse(self.o.waiting_for_customer(), 'freed when the room is opened'); self.assertTrue(self.o.project['customer_questions'][-1]['advisory'])

    def test_a_readme_that_calls_the_product_a_slice_is_a_defect_of_the_check(self):
        # Lunar · art 2 and Aurora · art went out with "walking skeleton in progress" as the README's title (21 December).
        (self.o.workspace / 'README.md').write_text('# Lunar Rivals — walking skeleton in progress\n\nOpen index.html.\n', encoding='utf-8'); self.o.project['level'] = 'standard'
        self.recorded(); check = self.round_done(); last = self.check(check)
        self.assertTrue(any('README' in d['title'] for d in last['defects']), last['defects']); self.assertEqual(last['defects'][-1]['severity'], 'medium', 'work for a round, not a blocker')
        self.assertIn('walking skeleton', last['defects'][-1]['steps'])
        from theoffice.quality_path import stale_readme
        (self.o.workspace / 'README.md').write_text('# Lunar Rivals\n\nOpen index.html.\n' + 'A line of use.\n' * 60 + '## Current limitations\n\nThis is a work in progress, not a verified release.\n', encoding='utf-8')
        self.assertEqual(stale_readme(self.o.workspace), 'work in progress', 'the strongest phrases count anywhere in the README')
        (self.o.workspace / 'README.md').write_text('# Lunar Rivals\n\nOpen index.html.\n\n## Known limits\n\nThe rival plays one strategy.\n', encoding='utf-8')
        self.assertEqual(stale_readme(self.o.workspace), '', 'an honest limits section is not a stale README')

    def test_a_build_she_asks_nothing_of_twice_with_nothing_wrong_is_settled(self):
        # The Carrow Light, 21 December: no defect, eight of ten lines working, two that nobody could observe in a headless browser, and two verdicts asking nothing; the book stayed in rounds.
        self.o.project['content_plan']['extra_rounds'] = 5
        self.recorded(); check = self.round_done(); self.check(check, status='not observed')
        self.judge(course='on course', enough='unknown', changes=[])
        self.assertFalse(self.o.settled(self.o.project['content_plan']['checks'][-1]), 'once is not settled')
        for t in self.o.open_items(): t.update(state='done')
        fresh = dict(id='plan-s', kind='audit', cancel=False, trace=[], findings_pushed=True, critique_pushed=True)
        self.plan(dict(title='Unit s', file='src/content/s.js'), run=fresh)
        for t in self.o.open_items(): t.update(state='done')
        self.o._round_tick(); second = self.o.build_check_task(); self.check(second, status='not observed')
        self.judge(course='on course', enough='unknown', changes=[])
        last = self.o.project['content_plan']['checks'][-1]
        self.assertTrue(self.o.settled(last)); self.o._round_tick()
        finals = [t for t in self.o.tasks if t.get('delivery_scope') == 'final']
        self.assertEqual(len(finals), 1, 'delivered as the final'); self.assertTrue(self.o.project['content_plan']['candidate'].get('settled'))
        self.assertTrue(any('is settled' in e['text'] for e in self.o.events))

    def test_a_build_mostly_missing_is_breadth_work_and_the_skeleton_s_verdict_does_not_count(self):
        # Lunar · art 3, 21 December: her "not yet" on the skeleton and on round 1 made round 2 a focus round of five items with one line of seventeen working.
        self.o.project['content_plan']['extra_rounds'] = 5
        self.recorded(); check = self.round_done(); self.check(check, status='fails')
        self.judge(enough='not yet', changes=['The opening headquarters offered only mission planning'])
        last = self.o.project['content_plan']['checks'][-1]
        base_said = dict(stage='verdict', round=0, course='off course', enough='not yet', changes=['The flight is text and numbers'])
        self.o.intent()['verdicts'].insert(0, base_said)
        self.assertEqual(customer_delegate.repeated(self.o.intent()), 1, 'the verdict on the skeleton does not count')
        self.o.intent()['verdicts'].insert(0, dict(base_said, round=0)); self.assertEqual(customer_delegate.repeated(self.o.intent()), 1)
        self.o.intent()['verdicts'].insert(1, dict(base_said, round=1)); self.assertEqual(customer_delegate.repeated(self.o.intent()), 2, 'two builds found wanting')
        self.assertFalse(self.o.focus_round(last), 'one line failing of one: the product is missing, not nearly there')
        prompt = self.audit() or ''
        self.assertNotIn('BUILD IN A ROW SHE FINDS NOT ENOUGH', prompt, 'the plan is told to stay wide'); self.assertNotIn('THIS REDRAW IS NARROW', prompt)
        for l in last['brief']: l.update(status='works', ok=True)
        self.assertTrue(self.o.focus_round(last), 'the lines work and she still asks: focus')

    def test_a_full_room_s_wide_round_must_name_an_item_for_each_failing_line(self):
        # Lunar · art 3, 22 December: three and seven items planned at rounds 4 and 5 while thirteen lines of seventeen failed.
        self.o.project['content_plan']['extra_rounds'] = 5
        self.recorded(); check = self.round_done(); self.check(check, status='fails')
        self.judge(enough='not yet', changes=['The first boss is a flat polygon: draw it at the finish of the title illustration'])
        for t in self.o.open_items(): t.update(state='done')
        self.o.project['level'] = 'full'   # the rule is a full room's: the level is raised after the check so the standard check's three expert tests suffice here
        fresh = dict(id='plan-e', kind='audit', cancel=False, trace=[], critique_pushed=True)
        with self.assertRaisesRegex(ValueError, r'line 1 fails, An original shooter with three stages'): self.plan(dict(title='First boss drawn at the finish of the title illustration', file='src/content/boss.js'), run=fresh)
        self.plan(dict(title='First boss drawn at the finish of the title illustration', file='src/content/boss.js'), dict(title='Three stages each ending with a boss', file='src/content/stages.js', build='an original shooter with three stages, each ending with a boss'), run=dict(id='plan-f', kind='audit', cancel=False, trace=[], critique_pushed=True))
        self.assertTrue(any(t['title'] == 'Three stages each ending with a boss' for t in self.o.open_items()))

    def test_a_wide_round_must_name_an_item_for_each_of_her_changes(self):
        # Three Lunar rooms, 20–22 December: "the rocket stays at the pad with zero altitude while a log dominates" at every verdict, never an item.
        self.o.project['content_plan']['extra_rounds'] = 5
        self.recorded(); check = self.round_done(); self.check(check, status='fails')
        self.judge(enough='not yet', changes=['At launch the rocket remained at the pad with zero altitude while a log dominated the screen; show an animated launch with telemetry'])
        for t in self.o.open_items(): t.update(state='done')
        fresh = dict(id='plan-c', kind='audit', cancel=False, trace=[], critique_pushed=True)
        with self.assertRaisesRegex(ValueError, r'her change, At launch the rocket remained at the pad'): self.plan(dict(title='Unit s', file='src/content/s.js'), run=fresh)
        self.assertTrue(fresh.get('findings_pushed'), 'asked once')
        self.plan(dict(title='Animated launch with telemetry', file='src/content/launch.js', build='the rocket leaves the pad with altitude and speed on the telemetry'), run=dict(id='plan-d', kind='audit', cancel=False, trace=[], critique_pushed=True))
        self.assertTrue(any(t['title'] == 'Animated launch with telemetry' for t in self.o.open_items()))

    def test_a_change_about_breadth_keeps_the_round_wide(self):
        # Lunar Rivals · art, 20 December: five narrow rounds on the first flight while her changes said the campaign was missing.
        self.o.project['content_plan']['extra_rounds'] = 5
        self.recorded(); check = self.round_done(); self.check(check)
        self.judge(enough='not yet', changes=['The first flight stops at the countdown'])
        for t in self.o.open_items(): t.update(state='done')
        fresh = dict(id='plan-b', kind='audit', cancel=False, trace=[], findings_pushed=True, critique_pushed=True)
        self.plan(*[dict(title=f'Unit {i}', file=f'src/content/u{i}.js') for i in range(3)], run=fresh)
        for t in self.o.open_items(): t.update(state='done')
        self.o._round_tick(); second = self.o.build_check_task(); self.check(second)
        self.judge(enough='not yet', changes=['The crewed Earth orbit, lunar orbit and landing are marked as future and not playable: the complete mission ladder is missing'])
        last = self.o.project['content_plan']['checks'][-1]
        self.assertEqual(customer_delegate.repeated(self.o.intent()), 2); self.assertTrue(customer_delegate.breadth(self.o.verdict_on(last)))
        for text in ('The novel stops after three chapters without resolution', 'Only three chapters exist; the remaining chapters of the outline are missing', 'The rest of the book is not there'):
            self.assertTrue(customer_delegate.breadth(dict(changes=[text])), text)
        self.assertFalse(customer_delegate.breadth(dict(changes=['The page counter reports unread pages as read'])))
        self.assertFalse(self.o.focus_round(last), 'breadth is not focus work')
        steps = self.audit(); self.assertIn('HER CHANGES ARE ABOUT BREADTH', steps); self.assertNotIn('FOCUS ROUND', steps)

    def test_two_builds_she_finds_not_enough_make_the_next_round_a_focus_round_and_the_team_keeps_focusing(self):
        # Nine rounds of two dozen items each drew the same verdict nine times (a schematic first scene): the loop the customer pays for.
        self.o.project['content_plan']['extra_rounds'] = 5   # rounds to spare: the question comes long before they are used up
        self.recorded(); check = self.round_done(); self.check(check)
        self.judge(enough='not yet', changes=['The first scene is a plain triangle in an outlined corridor; bring it to the detail of the reference'])
        self.assertFalse(self.o.focus_round(self.o.project['content_plan']['checks'][-1]), 'one verdict: an ordinary round')
        steps = self.audit(); self.assertNotIn('FOCUS ROUND', steps); self.assertNotIn('hear the specialists', steps, 'a standard room has no critique')
        self.o.project['level'] = 'full'; self.assertIn('hear the specialists on this build', self.o._plan_steps([], []), 'in a full room her verdict comes first and the specialists are still heard'); self.o.project.pop('level')
        fresh = dict(id='plan-2', kind='audit', cancel=False, trace=[], findings_pushed=True, critique_pushed=True)
        self.plan(*[dict(title=f'Unit {i}', file=f'src/content/u{i}.js') for i in range(12)], run=fresh)
        self.assertEqual(len(self.o.open_items()), 12, 'the level\'s size')
        for t in self.o.open_items(): t.update(state='done')
        self.o._round_tick(); second = self.o.build_check_task(); self.check(second)
        self.judge(enough='not yet', changes=['The first scene is still a plain triangle in an outlined corridor'])
        last = self.o.project['content_plan']['checks'][-1]
        self.assertEqual(customer_delegate.repeated(self.o.intent()), 2); self.assertTrue(self.o.focus_round(last))
        steps = self.audit(); self.assertIn('THIS IS THE 2ND BUILD IN A ROW SHE FINDS NOT ENOUGH', steps); self.assertIn('at most 8 items', steps)
        fresh = dict(id='plan-3', kind='audit', cancel=False, trace=[], critique_pushed=True)   # the check's findings need not all be covered in a focus round
        last['defects'] = [dict(title='Options menu ignores the volume key', where='Options', steps='Press plus', severity='medium')]
        said = self.plan(*[dict(title=f'Scene {i}', file=f'src/content/s{i}.js') for i in range(12)], run=fresh)
        self.assertEqual(len(self.o.open_items()), customer_delegate.FOCUS_MOST, 'a focus round is short'); self.assertIn('a focus round takes at most 8 items', said)
        for t in self.o.open_items(): t.update(state='done')
        self.o._round_tick(); third = self.o.build_check_task()
        self.assertIn('THIS ROUND WAS A FOCUS ROUND for the changes the customer\'s delegate asked for: The first scene is still a plain triangle in an outlined corridor. Judge each item of it by sight', self.o.check_request(third))
        self.check(third)
        self.judge(enough='not yet', changes=['The first scene is still a plain triangle in an outlined corridor'])
        self.o._round_tick()
        self.assertEqual([q for q in self.o.project['customer_questions'] if q.get('candidate')], [], 'the customer is not asked: the team keeps focusing')
        self.assertTrue(self.o.rounds_left()); steps = self.audit() or ''; self.assertIn('THIS IS THE 3RD BUILD IN A ROW SHE FINDS NOT ENOUGH', steps); self.assertIn('THIS FOCUS ROUND IS NARROW: at most 3 items, ONE per change of hers', steps)
        fresh = dict(id='plan-4', kind='audit', cancel=False, trace=[], critique_pushed=True)
        said = self.plan(*[dict(title=f'Thing {i}', file=f'src/content/t{i}.js') for i in range(6)], run=fresh)
        self.assertEqual(len(self.o.open_items()), customer_delegate.NARROW_MOST, 'narrow from the third verdict in a row'); self.assertIn('a focus round takes at most 3 items', said)

    def test_her_blocker_holds_a_build_for_one_round_and_only_once(self):
        self.recorded(); check = self.round_done(); self.check(check)
        blocker = dict(what='A loading screen stays for 20 seconds before the title', quote='Never show a loading screen', evidence='Opened the entry three times: a loading bar for 19 to 22 s each time')
        self.judge(enough='enough', blocker=blocker)
        record = self.o.project['content_plan']; first = record['checks'][-1]
        self.o._round_tick(); self.assertIsNone(self.o.final_task(), 'a build that would have gone out is held')
        self.assertEqual((record['delegate_hold']['task_id'], record['delegate_hold']['round']), (check['id'], 1)); self.assertTrue(self.o.improve_first(first)); self.assertTrue(self.o.planning_due())
        self.assertTrue(any('Cleo could not let the build of round 1 go to the customer as it is: A loading screen stays for 20 seconds before the title. The team gets one more round for it.' in e['text'] for e in self.o.events))
        steps = self.audit()
        for part in ('BLOCKER: A loading screen stays for 20 seconds before the title The customer said “Never show a loading screen”. She observed: Opened the entry three times',
                     'HER BLOCKER HOLDS THIS BUILD FOR ONE ROUND: its fix is the first item of this round'):
            self.assertIn(part, steps)
        fresh = dict(id='plan-2', kind='audit', cancel=False, trace=[])
        with self.assertRaisesRegex(ValueError, 'The customer\'s delegate could not let this build go out: A loading screen stays for 20 seconds before the title. One round is given to it.'): self.o.plan_items('Theo', fresh, [])
        self.plan(dict(title='Start without a loading screen', kind='fix', file='src/engine.js'), run=fresh)
        [fix] = self.o.open_items(); fix.update(state='done'); self.o._round_tick()
        second = self.o.build_check_task(); self.assertEqual(second['build_check']['round'], 2)
        self.check(second); self.judge(enough='enough', blocker=dict(blocker, evidence='Opened the entry twice: the loading bar still shows for 6 s'))
        self.o._round_tick(); final = self.o.final_task()
        self.assertEqual(final['checked_build']['round'], 2, 'the one hold of the room is used: this build goes to the customer')
        self.assertEqual(record['delegate_hold']['round'], 1); self.assertIn('She could not get past this: A loading screen stays for 20 seconds before the title.', final['context'])

    def test_a_blocker_on_a_build_that_is_not_going_out_does_not_use_the_hold(self):
        self.recorded(); check = self.round_done(); self.check(check, status='fails')
        self.judge(enough='not yet', blocker=dict(what='The game cannot be started from the title', quote='It must feel fast', evidence='Pressed every key on the title for a minute: nothing started'))
        self.o._round_tick(); self.assertIsNone(self.o.final_task()); self.assertNotIn('delegate_hold', self.o.project['content_plan'], 'the round is planned anyway')
        self.assertIn('BLOCKER: The game cannot be started from the title', self.o._plan_steps([], []))

    def test_an_empty_plan_is_not_an_answer_to_her_blocker_once(self):
        self.recorded(); check = self.round_done(); self.check(check)
        self.judge(enough='enough', blocker=dict(what='A loading screen stays for 20 seconds before the title', quote='Never show a loading screen', evidence='Opened the entry three times: a loading bar each time'))
        self.o._round_tick(); fresh = dict(id='plan-2', kind='audit', cancel=False, trace=[])
        with self.assertRaisesRegex(ValueError, 'could not let this build go out'): self.o.plan_items('Theo', fresh, [])
        self.assertIn('goes to the customer as the final', self.o.plan_items('Theo', fresh, []), 'asked once: Theo decides')
        self.o._round_tick(); self.assertEqual(self.o.final_task()['checked_build']['round'], 1)

    def test_after_the_rounds_the_build_is_delivered_with_her_note_and_the_customer_is_not_asked(self):
        self.recorded(); record = self.o.project['content_plan']; record['extra_rounds'] = 1 - content_plan.MAX_ROUNDS      # one round in this room
        check = self.round_done(); self.check(check, status='fails')
        self.o._round_tick(); self.assertEqual([q for q in self.o.project['customer_questions'] if q.get('candidate') is not None], [], 'the delivery waits for her verdict')
        self.judge(course='off course', enough='not yet', quotes=['three stages, each ending with a boss'], changes=['Give stage two and three their boss'])
        self.o._round_tick()
        self.assertEqual([q for q in self.o.project['customer_questions'] if q.get('candidate') is not None], [], 'the customer is not asked how to go on')
        self.assertFalse(self.o.waiting_for_customer())
        final = self.o.final_task()
        if final is None: self.assertEqual(record.get('copy_checks'), 1, 'no measured copy: checked again')
        else: self.assertIn('used the build of round 1: she finds it off course and says it is not enough yet. She would change first: Give stage two and three their boss.', final['context']); self.assertIn('delivered as it stands', final['context'])

    def test_an_intake_that_fails_twice_is_left_out_and_the_room_goes_on_as_a_room_without_her(self):
        self.o.kickoff(); [first] = self.started
        first.update(status='failed', error='The model service did not answer'); self.o._delegate_tick()
        second = self.started[1]
        self.assertEqual((second['agent'], second['stage'], self.o.project['delegate_runs']['intake']['attempts']), ('Cleo', 'intake', 2), 'tried once more')
        self.assertIsNone(self.o.project.get('kickoff_run_id'))
        second.update(status='completed'); self.o._delegate_tick()                                    # ended without a record
        theo = self.started[2]
        self.assertEqual((theo['agent'], theo['kind'], self.o.project['delegate_runs']['intake']['status']), ('Theo', 'chat', 'skipped'))
        self.assertEqual(theo['prompt'], content_plan.KICKOFF_LEVEL.format(line=self.o.level_line()) + KICKOFF_PLANNED + BRIEF, 'his kickoff as in a room without her')
        self.assertTrue(any('ended twice without a record (it ended without one): the team goes on without it.' in e['text'] for e in self.o.events))
        self.assertIsNone(self.o.intent())
        self.o.project['initialization'].update(gate_opened=now(), signoff=dict(status='done'))                        # the first plans are signed
        check = self.round_done(); self.check(check)
        self.assertNotIn('check', self.o.project['delegate_runs'], 'no record: no run of hers on a build'); self.o._delegate_tick(); self.assertEqual(len(self.started), 3)
        self.o._round_tick(); self.assertEqual(self.o.final_task()['checked_build']['round'], 1); self.assertNotIn('Cleo', self.o.final_task()['context'])

    def test_the_customer_starting_the_room_again_lets_her_read_the_brief_again(self):
        self.o.kickoff(); self.started[0].update(status='failed', error='No endpoint'); self.o._delegate_tick()
        self.started[1].update(status='failed', error='No endpoint'); self.o._delegate_tick()
        theo = self.started[2]; self.o.runs[theo['id']] = dict(theo, status='failed', error='No endpoint')          # his kickoff failed too: the customer fixes the setting and starts again
        again = self.o.kickoff()
        self.assertEqual((self.started[3]['agent'], self.started[3]['stage'], self.started[3]['id']), ('Cleo', 'intake', again))
        self.o.runs.pop(again); self.o.project['delegate_runs']['intake'].update(status='skipped')
        self.assertNotEqual(self.o.kickoff(automatic=True), again, 'the office\'s own retry does not ask her again'); self.assertEqual(self.started[4]['agent'], 'Theo')

    def test_a_verdict_run_that_fails_is_tried_once_more_and_then_planning_goes_on(self):
        self.recorded(); check = self.round_done()
        self.check(check, thin=[dict(what='Stage length', measured='30 s per stage', expected='60 to 75 s of authored waves')])
        self.o._delegate_tick(); first = self.hers()[-1]; first.update(status='failed', error='The model service did not answer')
        self.o._delegate_tick(); second = self.hers()[-1]
        self.assertIsNot(second, first); self.assertEqual((second['stage'], second['task_id'], self.o.project['delegate_runs']['check']['attempts']), ('verdict', check['id'], 2))
        self.assertIsNone(self.audit(), 'still waiting: her second run is under way')
        second.update(status='interrupted', error='Server stopped.'); self.o._delegate_tick()
        self.assertEqual(self.o.project['delegate_runs']['check']['status'], 'skipped'); self.assertEqual(len(self.hers()), 2, 'twice, not more')
        self.assertFalse(self.o.delegate_waiting('check')); self.assertIn('CONTENT PLAN, round 2', self.audit())
        self.assertEqual(check['state'], 'done'); self.assertFalse(check.get('error'), 'her failed runs change nothing on the check task')

    def test_a_failed_look_at_the_design_does_not_hold_the_sign_off(self):
        self.recorded(); design = self.o.create_task('Design: Comet Run', owner='Ada', deliverable_type='design', audience='internal'); design.update(first_design=True, state='review', review=dict(status='round'))
        record = self.o.project['initialization'] = dict(started=now(), design_task_id=design['id'])
        self.o._delegate_tick(); [look] = self.hers(); self.o._open_gate('The team reviewed the first plans.')
        self.o._signoff_tick(record); self.assertEqual(self.theirs(), [])
        before = json.dumps(design, sort_keys=True)
        look.update(status='failed', error='The model service did not answer'); self.o._delegate_tick(); self.o._signoff_tick(record)
        [signoff] = self.theirs()
        self.assertEqual(self.o.project['delegate_runs']['design']['status'], 'skipped'); self.assertNotIn('THE CUSTOMER\'S DELEGATE ON THE FIRST DESIGN', signoff['prompt'])
        self.assertEqual(json.dumps(design, sort_keys=True), before, 'and the design task is as it was')

    def test_nobody_on_the_team_can_write_to_her_or_read_her(self):
        intent = self.recorded(); base = self.base()
        theo = dict(id='audit', agent='Theo', kind='audit', status='running', cancel=False, trace=[]); tools = self.o.tools_for(self.o.agents['Theo'], theo)
        for write in (lambda: self.o.send_dm('Theo', 'Cleo', 'What do you think of the base?', run=theo, task_id=base['id']), lambda: tools['send_dm']('Cleo', 'A question', base['id'], 'question'),
                      lambda: tools['consult_specialist']('Cleo', 'Is the base enough?'), lambda: self.o._queue_talk('Theo', 'Cleo', dict(base, state='todo'), 'The base'),
                      lambda: self.o.create_task('Judge the base', owner='Cleo'), lambda: self.o.update_task(base['id'], dict(owner='Cleo'))):
            with self.assertRaisesRegex(ValueError, 'Cleo speaks for the customer and is not on the team: nobody writes to her, consults her or gives her work.'): write()
        self.assertEqual(self.o.dms, []); self.assertEqual(self.o.meetings, [])
        self.assertEqual(self.hers(), [], 'nobody on the team reached her; the customer can (see the tests of the conversation)')
        with self.assertRaisesRegex(ValueError, 'Choose reviewers from the team'): self.o.request_peer_review('intake', ['Cleo'])
        with self.assertRaisesRegex(ValueError, 'is not on the team'): self.o.request_peer_review('intake', ['Riley'])           # nor is a run of hers given to the team to review
        self.assertEqual(tools['create_task']._tool_definition.parameters['owner']['enum'], ['Theo', 'Ada', 'Linus', 'Mara', 'Riley'])
        board = json.loads(tools['project_info']())
        self.assertEqual([m['name'] for m in board['team']], ['Theo', 'Ada', 'Linus', 'Mara', 'Riley'], 'she is not in the roster the team reads')
        self.assertEqual(board['project']['customer_questions'], [], 'her questions are hers'); self.assertNotIn('intent', board['project']['indexed_fields']); self.assertNotIn('delegate_runs', board['project']['indexed_fields'])
        for read in (dict(agent_name='Cleo'), dict(project_field='intent'), dict(run_id='intake'), dict(run_id='intake', include_trace=True)):
            with self.assertRaisesRegex(ValueError, 'not found'): tools['project_info'](**read)
        self.assertEqual(json.loads(tools['project_info'](project_field='customer_questions')), [])
        status = self.o._request_context(self.o.agents['Linus'], dict(kind='task', task_id=None))['project_status']
        self.assertIn('Team now: free: Theo, Ada, Mara, Riley.', status); self.assertNotIn('Cleo', status)
        self.assertEqual(role_tools('Cleo', self.o.snapshot()['tool_meta']), customer_delegate.tools()); self.assertEqual(tool_access('Linus', tuple(self.o.snapshot()['tool_meta']))['delegate_verdict']['runs'], [])
        prompt = self.audit()
        self.assertNotIn('Cleo (', prompt.split('WHAT THE CUSTOMER WANTS')[0], 'not among the teammates Theo gives work to')

    def test_her_uses_of_the_product_are_not_the_teams_record_of_the_task(self):
        self.recorded(); check = self.round_done(); self.check(check)
        run, _ = self.judge(enough='enough')
        self.o._save(force=True)
        self.assertFalse([a for a in check.get('attempts', []) if a.get('run_id') == run['id']]); self.assertFalse([e for e in check.get('experiments', []) if e.get('run_id') == run['id']])
        theo = dict(id='audit', agent='Theo', kind='audit', status='running', cancel=False, trace=[])
        listed = json.loads(self.o.tools_for(self.o.agents['Theo'], theo)['project_info'](task_id=check['id'], field='runs'))['runs']
        self.assertNotIn(run['id'], [r['id'] for r in listed])
        self.assertEqual(self.o.task_for_me('Linus'), [], 'and the board is settled without a receipt of hers')


class Runs(unittest.TestCase):
    """Her runs as the model receives them."""
    def room(self, *replies):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.model = Scripted(*replies)
        o = Office(self.tmp.name, llm=self.model); o.new_project('Comet Run', brief=BRIEF)
        o.project['intake_wait'] = 0                              # the wait for the customer's answers has its own test
        self.addCleanup(lambda: (o.pool.shutdown(wait=True), o.preview_sites.shutdown()))
        return o

    def finish(self, o, run_id):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and o.runs[run_id]['status'] in ('queued', 'running'): time.sleep(.01)
        return o.runs[run_id]

    def test_her_system_prompt_is_her_rules_and_the_record_and_has_no_board(self):
        o = self.room(dict(calls=[call('record_intent', 'i1', **INTENT)]), dict(content='Recorded.'))
        intake = self.finish(o, o.kickoff())
        self.assertEqual((intake['status'], intake['agent'], intake['kind'], intake['stage']), ('completed', 'Cleo', 'delegate', 'intake'), intake.get('error'))
        self.assertEqual(len(self.model.requests), 1, 'her record ends her run')
        request = self.model.requests[0]; system = request['system']
        self.assertEqual(system, "You are Cleo, the customer's delegate.\n" + customer_delegate.RULES + RULES_BROWSER + '\nContext:\n' + customer_delegate.NO_RECORD)
        for absent in ('Team now', 'Only Theo asks the customer', 'Consult the teammate', 'PROJECT STATUS', '"dashboard"', '"tasks"', 'Linus', 'Riley', 'report_progress', 'send_dm'):
            self.assertNotIn(absent, system, absent)
        self.assertEqual(set(request['tools']), customer_delegate.tools('intake'))
        [message] = request['messages']
        self.assertTrue(message['content'].startswith('INTAKE. A customer has just given the team this brief.')); self.assertNotIn('PROJECT STATUS', message['content'])
        self.assertEqual(intake['configuration']['turn_limit'], customer_delegate.TURNS['intake'])
        self.assertEqual(intake['result'], 'Cleo recorded what the customer wants and has 2 question(s) for them, which hold nothing up. Theo starts from it.')
        deadline = time.monotonic() + 20                                                              # the office's own tick starts Theo's kickoff when her intake has ended
        while time.monotonic() < deadline and not o.project.get('kickoff_run_id'): o.tick(.1); time.sleep(.01)
        kickoff = self.finish(o, o.project['kickoff_run_id'])
        self.assertEqual((kickoff['agent'], kickoff['kind'], kickoff['status']), ('Theo', 'chat', 'completed'))
        theo = self.model.requests[1]
        self.assertTrue(theo['system'].startswith('You are Theo, Product manager.')); self.assertTrue(theo['messages'][-1]['content'].startswith('WHAT THE CUSTOMER WANTS, as recorded by Cleo'))
        self.assertNotIn('record_intent', theo['tools']); self.assertNotIn('delegate_verdict', theo['tools'])
        self.assertNotIn('Cleo', json.dumps(json.loads(theo['system'].split('\nContext: ', 1)[1]).get('team', [])), 'the roster in his context is the team')

    def test_a_run_that_only_writes_is_asked_once_for_its_record(self):
        o = self.room(dict(content='The customer wants a fast shooter.'))
        intake = self.finish(o, o.kickoff())
        self.assertEqual(intake['status'], 'completed'); self.assertEqual(len(self.model.requests), 2)
        self.assertEqual(self.model.requests[1]['messages'][-1]['content'], customer_delegate.REMIND_INTENT)
        self.assertNotIn('intent', o.project)

    def test_what_she_opens_and_the_record_reach_her_next_turn(self):
        o = self.room(dict(content='I am looking.'))
        o.project['content_plan'] = dict(rounds=0); o.project['intent'] = customer_delegate.new_intent(customer_delegate.check_intent(**INTENT, customer=CUSTOMER), now())
        check = o.create_task('Check of the whole build, round 1', owner='Linus'); check.update(state='done', preview='index.html', build_check=dict(round=1, items=[]), input_paths=['design/mood.png'])
        (o.workspace / '.qa').mkdir(); (o.workspace / '.qa' / 'frame.png').write_bytes(b'\x89PNG\r\n\x1a\n'); (o.workspace / 'design').mkdir(); (o.workspace / 'design' / 'mood.png').write_bytes(b'\x89PNG\r\n\x1a\n')
        with o.lock: run = o._start_delegate('verdict', 'THE BUILD, round 1.', task_id=check['id']); run['browser_view'] = dict(image='frame.png', status='captured')
        run = self.finish(o, run['id'])
        request = self.model.requests[0]
        self.assertEqual(request['media'], [str(o.workspace / '.qa' / 'frame.png')], 'the picture of what she opened, and none of the task\'s declared inputs')
        self.assertEqual(set(request['tools']), customer_delegate.tools('verdict'))
        context = request['system'].split('\nContext:\n', 1)[1]
        self.assertTrue(context.startswith('WHAT THE CUSTOMER WANTS, as you recorded it (revision 1).')); self.assertIn('- (forbids: what this sentence says no, never or not to) “No ads”', context)
        self.assertEqual(self.model.requests[1]['messages'][-1]['content'], customer_delegate.REMIND_VERDICT)
        self.assertEqual(run['status'], 'completed'); self.assertFalse(check.get('attempts')); self.assertEqual(check['state'], 'done')


if __name__ == '__main__':
    unittest.main()


def test_the_team_is_told_what_was_already_put_to_the_customer():
    intent = dict(revision=2, words=[dict(quote='amazing graphics', source='brief')], first_minutes='They start a game.', conditions=[], disappoint=[], open_points=[], answers=[], verdicts=[])
    text = customer_delegate.for_team(intent, [dict(question='Do you prefer an illustrated or a realistic look?', delegate=True)])
    assert 'Already put to the customer and not answered yet' in text and '- Do you prefer an illustrated or a realistic look?' in text
    assert 'Already put to the customer' not in customer_delegate.for_team(intent)


def test_the_customers_reference_pictures_are_to_be_opened_and_never_copied():
    text = customer_delegate.pictures([dict(path='dossier/a.png', type='image/png'), dict(path='dossier/notes.md', type='text/markdown')])
    assert 'REFERENCE PICTURES FROM THE CUSTOMER: dossier/a.png.' in text and 'nothing in them is copied' in text and 'notes.md' not in text
    assert customer_delegate.pictures([]) == ''


def test_a_base_is_judged_on_its_direction_not_on_how_much_there_is():
    assert 'do not judge how much there is' in customer_delegate.VERDICT_BASE and 'never make that a blocker' in customer_delegate.VERDICT_BASE


def _what_the_customer_writes_to_the_team_joins_her_record(self):
    self.o.project['intent'] = dict(revision=1, words=[], first_minutes='', conditions=[], disappoint=[], open_points=[], answers=[], verdicts=[])
    self.o._start = lambda agent, prompt, kind, *a, **k: dict(id='chat-run')
    self.o.start_chat('Theo', 'the moon race is more a dashboard than a game')
    record = self.o.project['intent']
    self.assertEqual((record['revision'], record['answers'][-1]['answer'], record['answers'][-1]['source']), (2, 'the moon race is more a dashboard than a game', 'message to Theo'))
    self.assertIn('“the moon race is more a dashboard than a game”', customer_delegate.for_team(record))


Room.test_what_the_customer_writes_to_the_team_joins_her_record = _what_the_customer_writes_to_the_team_joins_her_record


def _a_provider_without_quota_puts_the_room_to_sleep_and_counts_against_nobody(self):
    from theoffice.engine import out_of_quota, quota_wait
    error = RuntimeError('OpenAI-compatible server API error (429): All 2 OpenAI accounts are at their limits (earliest retry in 600s). Last error: The usage limit has been reached')
    self.assertTrue(out_of_quota(error)); self.assertEqual(quota_wait(error), 630); self.assertFalse(out_of_quota('429 Too Many Requests'))
    base = self.base(state='ongoing'); run = dict(id='r', agent='Linus', kind='task', status='running', task_id=base['id'], trace=[]); self.o.runs['r'] = run
    self.o._quota_incident(self.o.agents['Linus'], run, error)
    self.assertEqual((run['status'], run['quota'], base['state']), ('stopped', True, 'todo'), 'not a failed attempt: the task is where it was')
    self.assertTrue(self.o.held()); self.assertEqual(self.o.task_for_me('Linus'), [], 'nothing starts while the provider has no quota')
    self.assertFalse(base.get('unsubmitted_stops')); self.assertTrue(any('no quota left' in e['text'] for e in self.o.events))
    self.o.project['quota_hold']['until'] = 0; self.assertFalse(self.o.held()); self.assertEqual([t['id'] for t in self.o.task_for_me('Linus')], [base['id']])


Room.test_a_provider_without_quota_puts_the_room_to_sleep_and_counts_against_nobody = _a_provider_without_quota_puts_the_room_to_sleep_and_counts_against_nobody


def _design(self, state='review'):
    """A room with its record, its architecture done and Ada's first design in `state`; returns (initialization record, design task)."""
    self.recorded(); self.write('design/presentation.html', '<h1>Comet Run</h1>')
    architecture = self.o.create_task('Architecture: Comet Run', owner='Mara', deliverable_type='document'); architecture.update(state='done')
    design = self.o.create_task('Design: Comet Run', owner='Ada', deliverable_type='design', audience='internal')
    design.update(first_design=True, state=state, **(dict(review=dict(status='round'), evidence=[dict(kind='file', path='design/presentation.html', time=now())]) if state == 'review' else {}))
    record = self.o.project['initialization'] = dict(started=now(), architecture_task_id=architecture['id'], design_task_id=design['id'])
    return record, design


def _look(self, run, n, **said):
    """She opened the design in this run and gives her verdict; the office closes the run."""
    run['trace'] += [dict(kind='tool_call', name='render_file', tool_call_id=f'd{n}', arguments=dict(path='design/presentation.html')), dict(kind='tool_result', name='render_file', tool_call_id=f'd{n}', text='{"path": "design/presentation.html"}')]
    self.tools(run)['delegate_verdict'](**dict(dict(course='on course', enough='unknown', observed=f'Look {n} at design/presentation.html: it opens on the title, ready to play.', quotes=['Never show a loading screen']), **said))
    run['status'] = 'completed'; self.o._delegate_tick()


def _office_redraws(self, n, design):
    """The office's part: the narrow redraw is its own task for Ada, one named thing, and no manager run is started for it (The Hollow Crown, 22 December)."""
    before = [r['id'] for r in self.theirs()]; self.o._delegate_tick()
    t = next(t for t in self.o.tasks if t.get('deliverable_type') == 'design' and t['owner'] == 'Ada' and t['state'] not in ('done', 'cancelled') and t['id'] != design['id'] and t.get('created_by') == 'office')
    self.assertTrue(t['title'].startswith(f'Design, round {n}: ')); self.assertFalse([r for r in self.theirs() if r['id'] not in before and r.get('design_redraw')], 'no manager run for the narrow redraw')
    self.assertEqual(self.o.project['delegate_runs'].get('design_task_id'), t['id']); self.assertTrue(any('The narrow redraw is the office' in e['text'] for e in self.o.events))
    return t


def _theo_redraws(self, n=2, check=None):
    """The manager's part: his run on her verdict (started by the office) creates the design task for Ada; the office takes it. Returns the task."""
    self.o._delegate_tick()
    ask = next(r for r in reversed(self.theirs()) if r.get('design_redraw') and r['status'] == 'running')
    self.assertEqual((ask['agent'], ask['kind']), ('Theo', 'audit')); self.assertTrue(ask['prompt'].startswith(('THE DESIGN IS OFF COURSE.', 'THE ONE THING IS RIGHT.')))
    if check: check(ask)
    t = self.o.create_task(customer_delegate.DESIGN_AGAIN_TITLE.format(n=n), 'Ada', 'Draw it again, as Cleo asks.', deliverable_type='design', audience='internal',
                           acceptance_criteria=[customer_delegate.DESIGN_AGAIN_CRITERION], created_by='Theo')
    ask.setdefault('created_task_ids', []).append(t['id']); ask['status'] = 'completed'; self.o._delegate_tick()
    self.assertEqual(self.o.project['delegate_runs'].get('design_task_id'), t['id'])
    return t


def _nothing_is_built_before_the_first_design_is_delivered_and_she_has_seen_it(self):
    # On a slow model the first design arrives hours after the architecture: the sign-off started without it, and the base was built before any design existed.
    record, design = _design(self, state='ongoing'); drawing = dict(id='draw', agent='Ada', kind='task', status='running', task_id=design['id'], trace=[]); self.o.runs['draw'] = drawing
    self.o._open_gate('The team reviewed the architecture.'); self.o._delegate_tick(); self.o._signoff_tick(record)
    self.assertEqual((self.theirs(), self.hers()), ([], []), 'the design is still being drawn: no sign-off, so no base')
    self.assertTrue(self.o.design_gate())
    drawing['status'] = 'completed'; design.update(state='review', review=dict(status='round'), evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.o._signoff_tick(record); self.assertEqual(self.theirs(), [], 'delivered, and she has not seen it yet')
    self.o._delegate_tick(); [look] = self.hers(); self.assertEqual((look['stage'], look['task_id']), ('design', design['id']))
    _look(self, look, 1); self.o._signoff_tick(record)
    [signoff] = self.theirs(); self.assertIn('ON COURSE', signoff['prompt'])


def _a_first_design_that_stopped_for_good_holds_nothing(self):
    record, design = _design(self, state='backlog'); self.o._open_gate('The team reviewed the architecture.'); self.o._delegate_tick(); self.o._signoff_tick(record)
    self.assertFalse(self.o.design_gate()); [signoff] = self.theirs(); self.assertTrue(signoff['initialization_signoff'])


def _the_gate_does_not_expire_and_the_office_assigns_the_redraw_when_the_manager_does_not(self):
    # The hour the gate allowed ran out during a six-hour redraw and the base started on a rejected design. Now the gate holds until the design is agreed.
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    self.o._delegate_tick(); first = self.theirs()[-1]; self.assertTrue(first.get('design_redraw')); self.assertTrue(self.o.design_gate())
    first['status'] = 'completed'; self.o._delegate_tick()                                                    # his run made no design task
    self.assertTrue(any('he is asked once more' in e['text'] for e in self.o.events)); self.o._delegate_tick(); second = self.theirs()[-1]
    self.assertEqual((len([r for r in self.theirs() if r.get('design_redraw')]), second['status']), (2, 'running')); self.assertTrue(self.o.design_gate())
    second['status'] = 'failed'; second['error'] = 'The model service did not answer'; self.o._delegate_tick()
    redraw = self.o.tasks[-1]
    self.assertEqual((redraw['owner'], redraw['deliverable_type'], redraw['created_by'], redraw['title']), ('Ada', 'design', 'office', 'Design, round 2: what the customer asked for'))
    self.assertTrue(any('Theo did not create the redraw task in 2 runs: the office assigns it to Ada' in e['text'] for e in self.o.events))
    self.assertIn('1. Open on the title', redraw['context']); self.assertTrue(self.o.design_gate(), 'and the gate holds while it is drawn, however long')
    self.assertEqual(self.o.project['delegate_runs'].get('design_task_id'), redraw['id'])

def _a_first_design_delivered_after_the_sign_off_is_still_looked_at(self):
    record, design = _design(self, state='ongoing'); record['signoff'] = dict(status='done'); record['gate_opened'] = now()
    self.o._delegate_tick(); self.assertEqual(self.hers(), [])
    design.update(state='done', evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.o._delegate_tick(); [look] = self.hers(); self.assertEqual((look['stage'], look['task_id']), ('design', design['id']), 'the team had started: she judges the design all the same')
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    redraw = _theo_redraws(self); self.assertEqual((redraw['title'], redraw['owner']), ('Design, round 2: what the customer asked for', 'Ada'))


def _a_plan_made_after_the_design_was_drawn_again_brings_the_build_to_it(self):
    record, design = _design(self); self.o._delegate_tick(); first = self.hers()[-1]
    _look(self, first, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    redraw = _theo_redraws(self); self.o._open_gate('The team reviewed the first plans.'); record['signoff'] = dict(status='done')
    base = self.base(); base['created'] = '2026-01-01T00:00:00+00:00'          # the team went on meanwhile: the base follows the first drawing
    self.assertNotIn('THE DESIGN WAS DRAWN AGAIN', self.o._plan_steps([], []), 'not delivered and not seen yet')
    redraw.update(state='review', evidence=[dict(kind='file', path='design/presentation.html', time=now())]); self.o._delegate_tick(); second = self.hers()[-1]
    self.assertTrue(self.o.delegate_waiting('design')); self.assertIsNone(self.audit(), 'no round is planned while the redrawn design is with her')
    _look(self, second, 2, changes=['Make the title larger'], keep=['The stark palette'])
    steps = self.o._plan_steps([], [])
    self.assertTrue(steps.startswith(f'THE DESIGN WAS DRAWN AGAIN since the base was started: #{redraw["id"]} “Design, round 2: what the customer asked for” (design/presentation.html).'))
    for part in ('what is built follows that earlier drawing', 'Course: ON COURSE.', '1. Make the title larger', 'Keep: The stark palette', 'made again from the current design, as new units or whole files, not patched', 'WHAT THE CUSTOMER WANTS'): self.assertIn(part, steps)
    self.o.project['content_plan']['planned_at'] = '2027-01-01T00:00:00+00:00'
    self.assertNotIn('THE DESIGN WAS DRAWN AGAIN', self.o._plan_steps([], []), 'said once: the next plan has it behind it')


Room.test_nothing_is_built_before_the_first_design_is_delivered_and_she_has_seen_it = _nothing_is_built_before_the_first_design_is_delivered_and_she_has_seen_it
Room.test_a_first_design_that_stopped_for_good_holds_nothing = _a_first_design_that_stopped_for_good_holds_nothing
Room.test_the_gate_does_not_expire_and_the_office_assigns_the_redraw_when_the_manager_does_not = _the_gate_does_not_expire_and_the_office_assigns_the_redraw_when_the_manager_does_not
Room.test_a_first_design_delivered_after_the_sign_off_is_still_looked_at = _a_first_design_delivered_after_the_sign_off_is_still_looked_at
Room.test_a_plan_made_after_the_design_was_drawn_again_brings_the_build_to_it = _a_plan_made_after_the_design_was_drawn_again_brings_the_build_to_it


class Flaky(Scripted):
    """A model whose server answers with nothing a given number of times before it answers."""
    def __init__(self, empty, *replies):
        super().__init__(*replies); self.empty = empty; self.calls = 0

    def generate(self, *args, **kwargs):
        self.calls += 1
        if self.calls <= self.empty: raise RuntimeError("OpenAI-compatible server returned an empty completion (no choices in the response body; model='local') [empty completion persisted across 1 attempt]")
        return super().generate(*args, **kwargs)


def _a_server_that_answers_with_nothing_is_asked_again_before_the_run_is_lost(self):
    # A local server short of memory answered one turn with nothing: after one immediate retry the run failed, 25 turns into a design.
    import theoffice.engine as engine
    pause = engine.TRANSIENT_PAUSE; engine.TRANSIENT_PAUSE = 0; self.addCleanup(lambda: setattr(engine, 'TRANSIENT_PAUSE', pause))
    def room(model, **project):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        o = Office(tmp.name, llm=model); o.new_project('Comet Run', brief=BRIEF); o.project.update(intake_wait=0, **project)
        self.addCleanup(lambda: (o.pool.shutdown(wait=True), o.preview_sites.shutdown()))
        return o
    model = Flaky(engine.TRANSIENT_RETRIES, dict(calls=[call('record_intent', 'i1', **INTENT)]), dict(content='Recorded.'))
    o = room(model); intake = self.finish(o, o.kickoff())
    self.assertEqual((intake['status'], model.calls), ('completed', engine.TRANSIENT_RETRIES + 1), intake.get('error'))
    self.assertEqual(len([x for x in intake['trace'] if x.get('kind') == 'retry']), engine.TRANSIENT_RETRIES)
    never = Flaky(engine.TRANSIENT_RETRIES + 1, dict(content='Planned.'))
    lost = room(never, delegate=False); run = self.finish(lost, lost.kickoff())
    self.assertEqual((run['status'], never.calls), ('failed', engine.TRANSIENT_RETRIES + 1)); self.assertIn('empty completion', run['error'])


Runs.test_a_server_that_answers_with_nothing_is_asked_again_before_the_run_is_lost = _a_server_that_answers_with_nothing_is_asked_again_before_the_run_is_lost


def _what_the_customer_adds_while_she_is_looking_earns_another_look(self):
    # On a slow model her look takes most of an hour. An answer given meanwhile was stored under her verdict although no request of hers had it, and nobody looked again.
    record, design = _design(self); self.o._delegate_tick(); first = self.hers()[-1]
    first['intent_revision'] = self.o.intent()['revision']                      # what her last request carried
    question = next(q for q in self.o.project['customer_questions'] if q.get('delegate'))
    self.o.answer_question(question['id'], 'Like the arcade pictures I attached: detailed sprites.')          # the customer answers while she is looking
    _look(self, first, 1)
    [kept] = self.o.intent()['verdicts']; self.assertEqual((kept['revision'], self.o.intent()['revision']), (1, 2), 'bound to the record she read')
    self.o._delegate_tick(); talk = self.hers()[-1]; self.assertEqual((len(self.hers()), talk['stage']), (2, 'talk'), 'she reads their answer first, and tells the manager what it changes')
    self.assertIn('Answer to your question “Which games feel fast to you? A link or a picture helps.”: Like the arcade pictures I attached: detailed sprites.', talk['prompt'])
    self.assertEqual(len(self.o.intent()['answers']), 1, 'their answer is in the record once')
    _answer(self, talk, reply='Noted: detailed sprites.')
    self.o._delegate_tick(); second = self.hers()[-1]
    self.assertEqual((len(self.hers()), second['stage'], second['task_id']), (3, 'design', design['id']))
    self.assertTrue(second['prompt'].startswith('NEW FROM THE CUSTOMER since you last looked:'), 'told apart by revision, although it was said in the same second')
    self.assertIn('“Like the arcade pictures I attached: detailed sprites.”', second['prompt'])


def _a_look_that_failed_is_made_after_all_when_the_customer_adds_something(self):
    record, design = _design(self); self.o._delegate_tick(); [look] = self.hers()
    look.update(status='failed', error='The model service did not answer'); self.o._delegate_tick()
    self.assertEqual(self.o.project['delegate_runs']['design']['status'], 'skipped'); self.o._delegate_tick(); self.assertEqual(len(self.hers()), 1)
    question = next(q for q in self.o.project['customer_questions'] if q.get('delegate')); self.o.answer_question(question['id'], 'Fast like the old arcade shooters.')
    self.o._delegate_tick(); talk = self.hers()[-1]; self.assertEqual((len(self.hers()), talk['stage']), (2, 'talk')); _answer(self, talk, reply='Noted.')
    self.o._delegate_tick(); self.assertEqual((len(self.hers()), self.hers()[-1]['stage']), (3, 'design'))


def _a_redraw_closes_only_the_drawing_it_replaces(self):
    record, design = _design(self)
    other = self.o.create_task('Icon set', owner='Ada', deliverable_type='design', audience='internal'); other.update(state='review')
    held = self.o.create_task('Poster', owner='Ada', deliverable_type='design', audience='internal'); held.update(state='backlog', team_hold='Theo holds this until the logo is chosen.')
    waiting = self.o.create_task('Title screen notes', owner='Mara', deliverable_type='document', dependencies=[design['id']])
    self.o._delegate_tick(); look = self.hers()[-1]
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    redraw = _theo_redraws(self)
    self.assertEqual((design['state'], design['accepted_by'], design['superseded_by']), ('done', 'superseded', redraw['id']))
    self.assertEqual((other['state'], held['state'], held['team_hold']), ('review', 'backlog', 'Theo holds this until the logo is chosen.'), 'other design work is not the drawing she rejected')
    self.assertFalse(self.o.dependency_ready(design), 'what waited for the drawing waits for the new one')
    redraw.update(state='done'); self.assertTrue(self.o.dependency_ready(design))


def _a_chat_during_her_intake_is_not_theos_kickoff(self):
    self.o.project['initialization'] = dict(started=now()); self.o.project['delegate_runs'] = dict(intake=dict(status='running', run_id='intake'))
    self.o.runs['chat'] = dict(id='chat', agent='Theo', kind='chat', status='completed', trace=[])          # the customer asked him how it is going
    self.o.injected_llm = True; self.o._initialization_tick()
    self.assertEqual(self.o.tasks, [], 'the office does not assign the first plans from the brief while her intake runs')
    self.o.project['delegate_runs']['intake'] = dict(status='done'); self.o._initialization_tick()
    self.assertEqual(sorted(t['owner'] for t in self.o.tasks), ['Ada', 'Mara'])


Room.test_what_the_customer_adds_while_she_is_looking_earns_another_look = _what_the_customer_adds_while_she_is_looking_earns_another_look
Room.test_a_look_that_failed_is_made_after_all_when_the_customer_adds_something = _a_look_that_failed_is_made_after_all_when_the_customer_adds_something
Room.test_a_redraw_closes_only_the_drawing_it_replaces = _a_redraw_closes_only_the_drawing_it_replaces


def _a_redraw_the_manager_made_dependent_on_the_rejected_drawing_starts(self):
    # Theo created the narrow redraw with dependencies=[the drawing she rejected]; what waits for that drawing waits for the new one, so the new one waited for itself and a room stood still for nine hours.
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    self.o._delegate_tick(); ask = next(r for r in reversed(self.theirs()) if r.get('design_redraw') and r['status'] == 'running')
    redraw = self.o.create_task(customer_delegate.DESIGN_AGAIN_TITLE.format(n=2), 'Ada', 'Draw it again, as Cleo asks.', deliverable_type='design', audience='internal', dependencies=[design['id']],
                                acceptance_criteria=[customer_delegate.DESIGN_AGAIN_CRITERION], created_by='Theo')
    ask.setdefault('created_task_ids', []).append(redraw['id']); ask['status'] = 'completed'; self.o._delegate_tick()
    self.assertEqual((design['state'], design['superseded_by'], redraw['dependencies']), ('done', redraw['id'], []), 'the redraw never waits for the drawing it replaces')
    self.assertEqual([t['id'] for t in self.o.task_for_me('Ada')], [redraw['id']], 'Ada can take it')
    # A room saved with that wait is freed when it is opened again.
    redraw['dependencies'] = [design['id']]; self.o._save(force=True); self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown()
    self.o = Office(self.tmp.name, llm=object()); self.o._start = self.start
    self.assertEqual(self.o.task(redraw['id'])['dependencies'], [])


Room.test_a_redraw_the_manager_made_dependent_on_the_rejected_drawing_starts = _a_redraw_the_manager_made_dependent_on_the_rejected_drawing_starts


def _a_look_stopped_because_the_drawing_was_taken_back_is_not_a_look(self):
    # The team's review sent the first design back to Ada while Cleo was looking at it; the stop counted as her one look, the sign-off went on without her,
    # and nine rounds were built on a design nobody had judged for the customer.
    record, design = _design(self); self.o._open_gate('The team reviewed the architecture.'); self.o._delegate_tick(); [look] = self.hers()
    look.update(status='stopped', cancel=True, error='Run stopped. Completed tool actions remain saved.'); design.update(state='ongoing', review=None)
    self.o._delegate_tick()
    self.assertNotIn('design', self.o.project['delegate_runs'], 'not a look, not skipped: due again when the drawing comes back')
    self.assertFalse(any('gave no verdict on the first design' in e['text'] for e in self.o.events)); self.assertTrue(any('taken back' in e['text'] for e in self.o.events))
    self.o._signoff_tick(record); self.assertEqual(self.theirs(), [], 'no sign-off on a design she has not seen'); self.assertTrue(self.o.design_gate())
    design.update(state='review', review=dict(status='round'), evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.o._delegate_tick(); self.assertEqual(len(self.hers()), 2); self.assertEqual(self.hers()[-1]['task_id'], design['id'])
    _look(self, self.hers()[-1], 1); self.o._signoff_tick(record); [signoff] = self.theirs(); self.assertIn('ON COURSE', signoff['prompt'])


Room.test_a_look_stopped_because_the_drawing_was_taken_back_is_not_a_look = _a_look_stopped_because_the_drawing_was_taken_back_is_not_a_look


def _a_room_saved_with_its_design_question_open_carries_the_design_when_it_ticks(self):
    # Two rooms were waiting on the customer when the ruling came: the question holds the room, so it is withdrawn before the hold is read.
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    work = self.o.project['delegate_runs']; qid = 'q-old'
    self.o.project.setdefault('customer_questions', []).append(dict(id=qid, question='The design is still off course after 3 rounds...', choices=list(customer_delegate.DESIGN_CHOICES), created=now(), office=True, design_decision=design['id']))
    work['design_question'] = qid; work.pop('redraw', None); self.assertTrue(self.o.held(), 'as saved: the question holds the room')
    self.o.tick(0.1)
    self.assertNotIn('design_question', work); self.assertTrue(work.get('design_gate_over')); self.assertFalse(self.o.held())
    self.assertEqual([q for q in self.o.project['customer_questions'] if q.get('id') == qid], []); self.assertTrue(any('The customer is not asked' in e['text'] for e in self.o.events))


Room.test_a_room_saved_with_its_design_question_open_carries_the_design_when_it_ticks = _a_room_saved_with_its_design_question_open_carries_the_design_when_it_ticks
Room.test_a_chat_during_her_intake_is_not_theos_kickoff = _a_chat_during_her_intake_is_not_theos_kickoff


def _an_empty_answer_from_a_limited_server_is_retried_with_the_server_to_itself(self):
    import theoffice.engine as engine
    pause = engine.TRANSIENT_PAUSE; engine.TRANSIENT_PAUSE = 0; self.addCleanup(lambda: setattr(engine, 'TRANSIENT_PAUSE', pause))
    tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
    model = Flaky(1, dict(calls=[call('record_intent', 'i1', **INTENT)]), dict(content='Recorded.'))
    o = Office(tmp.name, llm=model); o.new_project('Comet Run', brief=BRIEF); o.project['intake_wait'] = 0
    self.addCleanup(lambda: (o.pool.shutdown(wait=True), o.preview_sites.shutdown()))
    import theoffice.inference_pool as inference_pool
    asked = []; reserve = inference_pool.SharedContext.reserve
    def spy(pool, tokens, *a, **k):
        asked.append(bool(k.get('alone'))); return reserve(pool, tokens, *a, **k)
    inference_pool.SharedContext.reserve = spy; self.addCleanup(lambda: setattr(inference_pool.SharedContext, 'reserve', reserve))
    profile = o.inference_config
    o.inference_config = lambda cfg: dict(profile(cfg), server_slots=2)          # a local server: two calls at a time
    intake = self.finish(o, o.kickoff())
    self.assertEqual(intake['status'], 'completed', intake.get('error'))
    self.assertEqual(asked[:2], [False, True], 'the first call takes a slot; after the empty answer the retry asks for the server alone')
    self.assertNotIn('alone', intake, 'once answered, its next turns share the server again')


Runs.test_an_empty_answer_from_a_limited_server_is_retried_with_the_server_to_itself = _an_empty_answer_from_a_limited_server_is_retried_with_the_server_to_itself


def _work_that_writes_waits_while_the_whole_build_is_checked(self):
    # A redraw that had stopped was taken up again while Riley checked the base: every file is what a check measures, so the check is thrown away.
    self.recorded(); check = self.round_done(); self.assertIsNotNone(self.o.build_check_task())
    redraw = self.o.create_task('Design, round 2: what the customer asked for', owner='Ada', deliverable_type='design', audience='internal', created_by='office')
    self.assertEqual(self.o.task_for_me('Ada'), [], 'nothing that writes starts beside the check')
    why = next(row['why'] for row in self.o.stalled_board() if row['id'] == redraw['id'])
    self.assertIn(f'the whole build is being checked (#{check["id"]}): work that writes files waits until that check is recorded', why)
    self.check(check)
    self.assertEqual([t['id'] for t in self.o.task_for_me('Ada')], [redraw['id']], 'the check is recorded: the work starts')


Room.test_work_that_writes_waits_while_the_whole_build_is_checked = _work_that_writes_waits_while_the_whole_build_is_checked


def _a_check_whose_files_moved_under_it_is_made_again_when_nobody_is_writing(self):
    # A redraw was taken up again while Riley checked the base: her report was thrown away and her one retry used, twice over a six-hour redraw.
    self.recorded(); check = self.round_done(); writer = dict(id='draw', agent='Ada', kind='task', status='running', task_id=None, trace=[]); self.o.runs['draw'] = writer
    self.write('design/theme.js', 'const THEME = {dense: true};\n')                    # the run beside it writes a working file
    self.o._round_tick(); self.assertIsNone(self.o.next_review(), 'the check does not start while a run is writing')
    with self.assertRaises(IndexError): self.check(check)                               # a check that was already running reports all the same; no check is recorded (the helper returns the last one)
    self.assertEqual(self.o.project['content_plan'].get('checks') or [], [], 'what she measured is not the build as it stands')
    self.assertEqual((check['build_check'].get('moved'), check['build_check'].get('retried'), check['review']), (1, None, {'status': 'pending'}), 'not her failure: her retry stays hers')
    self.assertTrue(any('The files changed while Riley checked round 1' in e['text'] for e in self.o.events))
    self.assertIsNone(self.o.next_review(), 'made again only when nobody is writing')
    writer['status'] = 'completed'; self.assertEqual(self.o.next_review()['id'], check['id'])
    self.assertEqual(self.check(check)['round'], 1)


Room.test_a_check_whose_files_moved_under_it_is_made_again_when_nobody_is_writing = _a_check_whose_files_moved_under_it_is_made_again_when_nobody_is_writing


def _a_look_that_cannot_start_or_failed_never_holds_the_sign_off_for_good(self):
    # Codex: a failed second look was marked skipped and the gate still waited; after the gate's time a look that was only due still held the sign-off.
    record, design = _design(self); self.o._delegate_tick(); first = self.hers()[-1]
    _look(self, first, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    redraw = _theo_redraws(self); redraw.update(state='review', evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.o._open_gate('The team reviewed the first plans.'); self.o._delegate_tick(); second = self.hers()[-1]
    self.assertTrue(self.o.delegate_waiting('design'))
    second.update(status='failed', error='The model service did not answer'); self.o._delegate_tick()
    self.assertEqual(self.o.project['delegate_runs']['design']['status'], 'skipped')
    self.assertFalse(self.o.delegate_waiting('design'), 'her look at the redraw failed: the sign-off does not wait an hour for a look that will not come')
    self.o._signoff_tick(record); signoff = self.theirs()[-1]; self.assertTrue(signoff['initialization_signoff'])
    work = self.o.project['delegate_runs']; work['design'] = dict(status='due', task_id=redraw['id']); work['design_gate_over'] = True
    self.assertFalse(self.o.delegate_waiting('design'), 'the gate is over and her look cannot start: nothing waits')
    work['design']['status'] = 'running'; self.assertTrue(self.o.delegate_waiting('design'), 'a look under way is waited for: it ends')


Room.test_a_look_that_cannot_start_or_failed_never_holds_the_sign_off_for_good = _a_look_that_cannot_start_or_failed_never_holds_the_sign_off_for_good


def _plans_made_before_one_check_are_one_round_however_many_calls_they_took(self):
    # One planning sitting of six calls counted four rounds, labelled its 51 items round 1 to 4, and the next plan would have been called round 5 of 8.
    self.recorded(); self.base(); self.plan(dict(title='Drone'))
    self.plan(dict(title='Warden', kind='boss', file='src/content/warden.js')); self.plan(dict(title='Scoring', kind='core', file='src/engine.js'))
    record = self.o.project['content_plan']
    self.assertEqual((record['rounds'], sorted({t['item']['round'] for t in self.o.tasks if t.get('item')})), (1, [1]))
    for t in self.o.tasks:
        if t.get('item'): t.update(state='done')
    self.o._round_tick(); self.check(self.o.build_check_task())
    self.plan(dict(title='Second boss', kind='boss', file='src/content/second.js'), run=dict(id='plan-2', kind='audit', cancel=False, trace=[], findings_pushed=True, critique_pushed=True))
    self.assertEqual((record['rounds'], self.o.tasks[-1]['item']['round']), (2, 2), 'after the check of round 1, the next plan is round 2')
    import theoffice.engine as engine
    record['rounds'] = 5; self.o.tasks[-1]['item']['round'] = 4; engine._settle_rounds(self.o.project, self.o.tasks)      # a room counted the old way, when it opens
    self.assertEqual((record['rounds'], self.o.tasks[-1]['item']['round']), (2, 2))


Room.test_plans_made_before_one_check_are_one_round_however_many_calls_they_took = _plans_made_before_one_check_are_one_round_however_many_calls_they_took


def _the_review_of_a_rejected_drawing_is_stopped_when_it_is_drawn_again(self):
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]
    review = dict(id='review', agent='Riley', kind='review', status='running', task_id=design['id'], cancel=False, trace=[]); self.o.runs['review'] = review
    other = dict(id='other', agent='Riley', kind='review', status='running', task_id=None, cancel=False, trace=[]); self.o.runs['other'] = other
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    redraw = _theo_redraws(self)
    self.assertTrue(review['cancel']); self.assertFalse(other['cancel']); self.assertEqual(design['state'], 'review', 'closed once its review has stopped')
    self.assertTrue(any(f'The review of #{design["id"]} is stopped' in e['text'] for e in self.o.events))
    review['status'] = 'stopped'; self.o._delegate_tick()
    self.assertEqual((design['state'], design['accepted_by'], design['superseded_by']), ('done', 'superseded', redraw['id']))


Room.test_the_review_of_a_rejected_drawing_is_stopped_when_it_is_drawn_again = _the_review_of_a_rejected_drawing_is_stopped_when_it_is_drawn_again


def _a_redrawn_design_is_looked_at_by_her_before_riley_reviews_it(self):
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    redraw = _theo_redraws(self); redraw.update(state='review', review=dict(status='pending'), evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.assertIsNone(self.o.next_review(), 'delivered: her look comes first')
    self.o._delegate_tick(); second = self.hers()[-1]; self.assertEqual(second['task_id'], redraw['id']); self.assertIsNone(self.o.next_review(), 'she is looking')
    _look(self, second, 2)
    self.assertEqual(self.o.next_review()['id'], redraw['id'], 'on course: Riley reviews it')


def _a_look_that_will_not_come_does_not_keep_riley_from_the_redraw(self):
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    redraw = _theo_redraws(self); redraw.update(state='review', review=dict(status='pending'), evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.o._delegate_tick(); second = self.hers()[-1]; second.update(status='failed', error='The model service did not answer'); self.o._delegate_tick()
    self.assertEqual(self.o.next_review()['id'], redraw['id'])


Room.test_a_redrawn_design_is_looked_at_by_her_before_riley_reviews_it = _a_redrawn_design_is_looked_at_by_her_before_riley_reviews_it
Room.test_a_look_that_will_not_come_does_not_keep_riley_from_the_redraw = _a_look_that_will_not_come_does_not_keep_riley_from_the_redraw


# ---- The customer writes to their delegate ----------------------------------------------------------------------
# The owner, 14 December: "a user/customer should always be able to write directly to its assistant... the manager is here to manage
# the team and ensure what we want is built. the assistant is my representant here to uphold my requirements and my intents. so i
# should be able to talk with it to correct visions and/or add precisions". Until then a message to her was refused ("write to Theo").
WROTE = 'I have 2 problems with the game: (a) there aren\'t enough enemies (b) I don\'t see any power up anywhere?'


def _answer(self, run, **said):
    """Her run on what the customer wrote ends with her answer; the office then closes it."""
    out = self.tools(run)['answer_customer'](**dict(dict(reply='Understood: too few enemies on screen, and no power-up to pick up. I hold the next build to both.'), **said))
    run.update(status='completed', result=run['delegate_record']['summary']); self.o._delegate_tick()
    return out


def _the_customer_writes_to_her_and_their_words_join_the_record_at_once(self):
    record = self.recorded(); before = record['revision']
    run_id = self.o.start_chat('Cleo', WROTE)
    [talk] = self.hers(); self.assertEqual((talk['id'], talk['stage'], talk['kind']), (run_id, 'talk', 'delegate'))
    self.assertEqual((record['revision'], record['answers'][-1]['answer'], record['answers'][-1]['source']), (before + 1, WROTE, 'message to Cleo'))
    self.assertTrue(talk['prompt'].startswith('THE CUSTOMER WROTE TO YOU.')); self.assertIn(f'WHAT THEY WROTE NOW:\n“{WROTE}”', talk['prompt'])
    self.assertIn('open it and look before you answer', talk['prompt']); self.assertNotIn('THE CONVERSATION SO FAR', talk['prompt'])
    self.assertEqual(self.theirs(), [], 'the manager is told when her answer says it changes what is built')
    self.assertEqual(self.o.agents['Cleo']['history'][-1]['text'], WROTE)
    self.assertTrue(any('What you wrote to Cleo is in your record (revision 2). She is reading it.' in e['text'] for e in self.o.events))
    self.assertEqual(allowed_tools(self.o.agents['Cleo'], talk) & customer_delegate.OWN_TOOLS, {'answer_customer'})
    self.assertEqual(customer_delegate.material(record), before, 'in the record, and not yet a reason to look at the design again')


def _her_answer_amends_the_record_and_the_manager_is_told_what_changes(self):
    record = self.recorded(); self.o.start_chat('Cleo', WROTE); [talk] = self.hers()
    with self.assertRaisesRegex(ValueError, 'This is not in the customer\'s words: “The game needs twice as many enemies”'):
        self.tools(talk)['answer_customer'](reply='Noted.', words=[dict(quote='The game needs twice as many enemies')])
    out = _answer(self, talk, words=[dict(quote='there aren\'t enough enemies'), dict(quote='I don\'t see any power up anywhere')],
                  disappoint=['A slow start', 'A screen with few enemies', 'No power-up to pick up'],
                  questions=[dict(question='How many enemies should be on screen at the busiest moment?', choices=['About 10', 'About 25'])],
                  for_team='The customer wants more enemies on screen at once and visible power-ups in play. In stage 1 I counted six objects and saw no pickup.')
    self.assertIn('The record is now revision 3 (2 statement(s) added, what would disappoint them). The manager gets your note with their words now.', out)
    self.assertEqual([w['quote'] for w in record['words']][-2:], ['there aren\'t enough enemies', 'I don\'t see any power up anywhere'])
    self.assertEqual((record['revision'], customer_delegate.material(record), record['disappoint'][-1]), (3, 3, 'No power-up to pick up'))
    hers = self.o.agents['Cleo']['history'][-1]; self.assertEqual((hers['kind'], hers['talk'], hers['text'][:11]), ('agent', True, 'Understood:'))
    self.assertTrue(any(q.get('delegate') and q['question'].startswith('How many enemies') and q.get('advisory') for q in self.o.project['customer_questions']))
    [told] = self.theirs(); self.assertEqual((told['agent'], told['kind'], told['from_delegate']), ('Theo', 'chat', True))
    self.assertTrue(told['prompt'].startswith(f'THE CUSTOMER WROTE TO CLEO, who speaks for them in this room. Their words, exactly:\n“{WROTE}”'))
    for part in ('What Cleo says it changes, after looking: The customer wants more enemies on screen at once', 'as if they had written it to you', 'Do not wait for the next check.'): self.assertIn(part, told['prompt'])
    shown = self.o.agents['Theo']['history'][-1]; self.assertTrue(shown['relay'] and shown['text'].startswith('Customer to Cleo: “I have 2 problems'))
    self.assertEqual(sum(1 for _, text in self.o.customer_words() if WROTE in text), 1, 'their words count once: what the office shows the manager is not a second statement')
    self.assertNotIn('talk', self.o.project['delegate_runs'])
    self.assertIn(f'“{WROTE}”', customer_delegate.for_team(record), 'and every plan is headed with it')


def _a_question_to_her_is_answered_and_changes_nothing_for_the_team(self):
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]; _look(self, look, 1)
    self.o.start_chat('Cleo', 'What did you think of the first design?'); talk = self.hers()[-1]; self.assertEqual(talk['stage'], 'talk')
    out = _answer(self, talk, reply='I found it on course: it opens on the title, ready to play.')
    self.assertIn('Nothing goes to the manager', out); self.assertEqual(self.theirs(), [])
    self.o._delegate_tick(); self.assertEqual(len(self.hers()), 2, 'a question is not a reason to look at the design again')
    self.o.start_chat('Cleo', 'Make the title screen dark red, not blue.'); second = self.hers()[-1]
    self.assertIn('THE CONVERSATION SO FAR, oldest first:\n- The customer: What did you think of the first design?\n- Cleo: I found it on course', second['prompt'])
    _answer(self, second, reply='Noted: dark red.', words=[dict(quote='Make the title screen dark red, not blue.')], for_team='The title screen is to be dark red, not blue.')
    self.o._delegate_tick(); again = self.hers()[-1]
    self.assertEqual((len(self.hers()), again['stage'], again['task_id']), (4, 'design', design['id']), 'this one changes what is built: she looks at the design again')
    self.assertTrue(again['prompt'].startswith('NEW FROM THE CUSTOMER since you last looked:'))


def _a_message_waits_while_she_is_busy_and_one_written_while_she_answers_gets_its_own_run(self):
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]              # she is looking at the design
    self.assertIsNone(self.o.start_chat('Cleo', WROTE)); self.assertEqual(len(self.hers()), 1)
    self.assertTrue(any('She reads it as soon as she is free.' in e['text'] for e in self.o.events)); self.assertEqual(self.o.intent()['answers'][-1]['answer'], WROTE, 'in the record at once all the same')
    _look(self, look, 1); self.o._delegate_tick(); talk = self.hers()[-1]; self.assertEqual(talk['stage'], 'talk', 'their message comes before her next look')
    self.o.start_chat('Cleo', 'And the music should be louder.')                                  # they write again while she answers
    _answer(self, talk); self.o._delegate_tick(); second = self.hers()[-1]
    self.assertEqual(second['stage'], 'talk'); self.assertIn('WHAT THEY WROTE NOW:\n“And the music should be louder.”', second['prompt']); self.assertNotIn(f'NOW:\n“{WROTE}”', second['prompt'])


def _a_run_on_their_message_that_fails_twice_sends_it_to_the_manager_as_written(self):
    record = self.recorded(); self.o.start_chat('Cleo', WROTE); first = self.hers()[-1]
    first.update(status='failed', error='The model service did not answer'); self.o._delegate_tick()
    self.assertTrue(any('she reads it once more' in e['text'] for e in self.o.events)); self.o._delegate_tick(); second = self.hers()[-1]; self.assertEqual((len(self.hers()), second['stage']), (2, 'talk'))
    second.update(status='failed', error='The model service did not answer'); self.o._delegate_tick()
    [told] = self.theirs(); self.assertIn(f'“{WROTE}”', told['prompt']); self.assertIn('Cleo could not read it (The model service did not answer); it reaches you as they wrote it.', told['prompt'])
    self.assertTrue(any('Cleo could not answer your message' in e['text'] for e in self.o.events)); self.assertEqual(customer_delegate.material(record), record['revision'])


def _what_the_customer_wrote_to_her_reaches_the_team_only_through_theo(self):
    from theoffice.context_packets import customer_messages
    record = self.recorded(); self.o.start_chat('Cleo', WROTE); talk = self.hers()[-1]; _answer(self, talk, for_team='More enemies and visible power-ups.')
    for who in ('Linus', 'Ada', 'Riley', 'Mara'): self.assertEqual([text for _, _, text in customer_messages(self.o.project, self.o.agents, who) if WROTE in text], [], who)
    [told] = self.theirs(); self.assertEqual(told['agent'], 'Theo'); self.assertIn(f'“{WROTE}”', told['prompt'])

def _a_room_without_her_sends_the_customer_to_the_manager(self):
    self.o.project['delegate'] = False
    with self.assertRaisesRegex(ValueError, 'Cleo is not active in this room: write to Theo.'): self.o.start_chat('Cleo', 'Hello')


for _name, _test in list(globals().items()):
    if _name.startswith('_') and callable(_test) and _name in ('_the_customer_writes_to_her_and_their_words_join_the_record_at_once', '_her_answer_amends_the_record_and_the_manager_is_told_what_changes',
                                                               '_a_question_to_her_is_answered_and_changes_nothing_for_the_team', '_a_message_waits_while_she_is_busy_and_one_written_while_she_answers_gets_its_own_run',
                                                               '_a_run_on_their_message_that_fails_twice_sends_it_to_the_manager_as_written', '_what_the_customer_wrote_to_her_reaches_the_team_only_through_theo',
                                                               '_a_room_without_her_sends_the_customer_to_the_manager'):
        setattr(Room, 'test' + _name, _test)


def _a_conversation_with_her_as_the_model_receives_it(self):
    said = dict(reply='Understood: too few enemies and no power-up. I hold the next build to both.', words=[dict(quote='there aren\'t enough enemies')],
                for_team='The customer wants more enemies on screen and visible power-ups.')
    o = self.room(dict(content='They want more enemies.'), dict(calls=[call('answer_customer', 'a1', **said)]), dict(content='Two items added to the round: more enemies in stage 1, and pickups.'))
    o.project['content_plan'] = dict(rounds=0); o.project['intent'] = customer_delegate.new_intent(customer_delegate.check_intent(**INTENT, customer=CUSTOMER), now())
    talk = self.finish(o, o.start_chat('Cleo', WROTE))
    self.assertEqual((talk['status'], talk['stage'], talk['result']), ('completed', 'talk', said['reply']), talk.get('error'))
    first, second = self.model.requests[:2]
    self.assertTrue(first['system'].startswith("You are Cleo, the customer's delegate.\n" + customer_delegate.RULES)); self.assertIn('WHAT THE CUSTOMER WANTS, as you recorded it (revision 2).', first['system'])
    for absent in ('PROJECT STATUS', '"tasks"', 'Linus', 'report_progress', 'send_dm', 'plan_items'): self.assertNotIn(absent, first['system'], absent)
    self.assertEqual(set(first['tools']), customer_delegate.tools('talk')); self.assertTrue(first['messages'][-1]['content'].startswith('THE CUSTOMER WROTE TO YOU.'))
    self.assertEqual(second['messages'][-1]['content'], customer_delegate.REMIND_TALK, 'words alone are not her answer: she is asked once for the call')
    self.assertEqual(talk['configuration']['turn_limit'], customer_delegate.TURNS['talk'])
    self.assertEqual([h['text'] for h in o.agents['Cleo']['history'] if h.get('talk')], [said['reply']])
    deadline = time.monotonic() + 20                                                              # the office's tick closes her run and tells the manager
    while time.monotonic() < deadline and not any(r['agent'] == 'Theo' for r in o.runs.values()): o.tick(.1); time.sleep(.01)
    theo = self.finish(o, next(r['id'] for r in o.runs.values() if r['agent'] == 'Theo'))
    self.assertEqual((theo['kind'], theo['status']), ('chat', 'completed'), theo.get('error'))
    request = self.model.requests[2]
    self.assertTrue(request['system'].startswith('You are Theo, Product manager.')); self.assertTrue(request['messages'][-1]['content'].startswith('THE CUSTOMER WROTE TO CLEO, who speaks for them in this room.'))
    self.assertIn('plan_items', request['tools']); self.assertNotIn('answer_customer', request['tools'])
    self.assertEqual(o.agents['Theo']['history'][-1]['text'], 'Two items added to the round: more enemies in stage 1, and pickups.', 'and the manager answers the customer for what changes')


Runs.test_a_conversation_with_her_as_the_model_receives_it = _a_conversation_with_her_as_the_model_receives_it


def _no_round_is_planned_in_any_run_while_the_design_is_with_her(self):
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    self.o._open_gate('The team reviewed the first plans.'); record['signoff'] = dict(status='done'); base = self.base(); self.check(self.o.build_check_task() or self.o.open_build_check(content_plan.BASE_ROUND) or self.o.build_check_task())
    with self.assertRaisesRegex(ValueError, 'The design is with the customer\'s delegate'): self.plan(dict(title='More enemies in stage one', kind='core', file='src/engine.js'))
    redraw = _theo_redraws(self); redraw.update(state='review', evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    for r in self.hers():
        if r.get('stage') == 'verdict' and r['status'] == 'running': r['status'] = 'completed'          # her use of the checked base ends without a verdict
    self.o._delegate_tick(); self.o._delegate_tick(); second = self.hers()[-1]; self.assertEqual((second['stage'], second['task_id']), ('design', redraw['id'])); _look(self, second, 2)
    self.assertIn('Planned 1 content item', self.plan(dict(title='More enemies in stage one', kind='core', file='src/engine.js'), run=dict(id='plan-2', kind='chat', cancel=False, trace=[], findings_pushed=True)))


Room.test_no_round_is_planned_in_any_run_while_the_design_is_with_her = _no_round_is_planned_in_any_run_while_the_design_is_with_her


def _a_round_takes_at_most_what_the_level_says(self):
    # One planning sitting of six calls planned 51 items as round 1 of a Full room: 75 hours of building before any check.
    self.recorded(); self.base()
    most = content_plan.level(self.o.project.get('level'))['most']
    said = self.plan(*[dict(title=f'Enemy {i}', file=f'src/content/e{i}.js') for i in range(most + 3)])
    self.assertEqual(len(self.o.open_items()), most); self.assertIn(f'this round is full: {most} items are planned', said); self.assertIn('3 more were not planned', said)
    said = self.plan(dict(title='One more', file='src/content/more.js'), run=dict(id='plan-2', kind='audit', cancel=False, trace=[], findings_pushed=True))
    self.assertIn('this round is full', said); self.assertEqual(len(self.o.open_items()), most, 'a second call in the same round adds nothing')


Room.test_a_round_takes_at_most_what_the_level_says = _a_round_takes_at_most_what_the_level_says


def _three_turns_before_her_limit_she_is_told_to_make_her_call(self):
    # Her first run on a customer's message spent all 14 turns playing the product and never called answer_customer: the office retried, and the customer waited.
    seen = []
    class Looking:
        def generate(self, *args, **kwargs):
            seen.append(kwargs['messages'][-1]['content'])
            if len(seen) <= customer_delegate.TURNS['talk'] - 2:
                return SimpleNamespace(content='', tool_calls=[dict(name='list_files', arguments={}, call_id=f'c{len(seen)}')], finish_reason='stop', metadata={}, usage=None, reasoning=None)
            return SimpleNamespace(content='', tool_calls=[dict(name='answer_customer', arguments=dict(reply='I could not launch a rocket either: the pad button does nothing after planning.', for_team='The launch from the pad does nothing after planning.'), call_id='a1')], finish_reason='stop', metadata={}, usage=None, reasoning=None)
    tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
    o = Office(tmp.name, llm=Looking()); o.new_project('Comet Run', brief=BRIEF); self.addCleanup(lambda: (o.pool.shutdown(wait=True), o.preview_sites.shutdown()))
    o.project['content_plan'] = dict(rounds=0); o.project['intent'] = customer_delegate.new_intent(customer_delegate.check_intent(**INTENT, customer=CUSTOMER), now())
    talk = self.finish(o, o.start_chat('Cleo', WROTE))
    self.assertEqual((talk['status'], talk['stage']), ('completed', 'talk'), talk.get('error'))
    self.assertTrue(seen[customer_delegate.TURNS['talk'] - 3].startswith('THREE TURNS REMAIN in this run. Stop looking and make your call now: answer_customer'), 'told three turns before the limit')
    self.assertEqual(sum(1 for m in seen if m.startswith('THREE TURNS REMAIN')), 1)
    self.assertEqual(talk['delegate_record']['for_team'], 'The launch from the pad does nothing after planning.')


Runs.test_three_turns_before_her_limit_she_is_told_to_make_her_call = _three_turns_before_her_limit_she_is_told_to_make_her_call


def _a_narrow_redraw_is_judged_on_its_one_thing_and_the_rest_is_then_drawn_in_its_language(self):
    # The first narrow redraw on the local model came back off course because she judged the whole design again; nothing then ordered the rest.
    record, design = _design(self); self.o._delegate_tick(); look = self.hers()[-1]
    _look(self, look, 1, course='off course', changes=['Open on the title'], observed='Look 1 at design/presentation.html: the first screen is a loading bar.')
    second = _theo_redraws(self, 2); second.update(state='review', evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.o._delegate_tick(); look2 = self.hers()[-1]; self.assertNotIn('THIS REDRAW WAS NARROW', look2['prompt'], 'the first redraw is the whole design')
    _look(self, look2, 2, course='off course', changes=['Draw the ship as a detailed sprite beside their picture'], observed='Look 2 at design/presentation.html: the ship is still a flat triangle.')
    third = _office_redraws(self, 3, design); self.assertEqual(third['title'], 'Design, round 3: Draw the ship as a detailed sprite beside their picture'); self.assertIn('THIS REDRAW IS NARROW', third['context'])
    third.update(state='review', evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.assertEqual((self.o.project['delegate_runs']['redraw_kind'], self.o.project['delegate_runs']['narrow_what']), ('narrow', 'Draw the ship as a detailed sprite beside their picture'))
    self.o._delegate_tick(); look3 = self.hers()[-1]
    self.assertTrue(look3['prompt'].startswith('THIS REDRAW WAS NARROW. Ada was asked to draw ONE thing only: Draw the ship as a detailed sprite beside their picture'), 'she judges that one thing')
    _look(self, look3, 3, keep=['The ship, now a detailed sprite at the density of their picture'])
    self.assertTrue(self.o.design_gate(), 'the one thing is right: the rest is drawn before anything is built')
    rest = _theo_redraws(self, 4, check=lambda ask: (self.assertTrue(ask['prompt'].startswith('THE ONE THING IS RIGHT.')), self.assertIn('THE REST OF THE DESIGN in that language', ask['prompt']), self.assertIn('The ship, now a detailed sprite', ask['prompt'])))
    self.assertEqual(self.o.project['delegate_runs']['redraw_kind'], 'rest'); rest.update(state='review', evidence=[dict(kind='file', path='design/presentation.html', time=now())])
    self.o._delegate_tick(); look4 = self.hers()[-1]; self.assertNotIn('THIS REDRAW WAS NARROW', look4['prompt'], 'the whole is judged again')
    _look(self, look4, 4)
    self.assertFalse(self.o.design_gate(), 'the whole is on course: the gate opens'); self.o._open_gate('The team reviewed the first plans.'); self.o._signoff_tick(record)
    self.assertTrue(self.theirs()[-1].get('initialization_signoff'))


Room.test_a_narrow_redraw_is_judged_on_its_one_thing_and_the_rest_is_then_drawn_in_its_language = _a_narrow_redraw_is_judged_on_its_one_thing_and_the_rest_is_then_drawn_in_its_language
