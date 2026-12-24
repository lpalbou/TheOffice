"""DMs are conversations, not work (0170): every message is about a task and has a purpose (a question gets one
answer, recorded on the task; a handoff becomes the brief of the recipient's open task, otherwise a message for their
next run; Theo assigns new work explicitly, and never a task for routine Riley QA (0340); an invite queues a meeting that ends
with an outcome);
a reply is delivered, never answered again; one answer per sender and task in ten minutes; dm runs only look things
up; the office resumes a task a DM asks its owner to resume; board-audit nudges are capped and deduplicated; a
gateway's refused tool call is retried with the other tools."""
import copy
import json
import re
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import (allowed_tools, failure_kind, DM_PROMPT, DM_TURN_LIMIT, DM_ANSWER_EVERY, DM_RESUMES,
                                  AUDIT_NUDGES, AUDIT_NUDGE_EVERY, REFUSED_TOOL_RETRIES, MEETING_ACTIONS)
from theoffice.context_packets import task_packet
from theoffice.research_tools import RESEARCH_TOOLS

DM_READ_TOOLS = {'project_info', 'task_experiments', 'read_file', 'search_files', 'list_files', 'render_file'} | RESEARCH_TOOLS
REFUSAL = ('OpenAI-compatible server API error (502): Claude called a tool AIRelays did not define (`edit_file`); '
           'the request was stopped. [http://127.0.0.1:8317/v1/chat/completions]')


def response(content='', calls=None):
    return SimpleNamespace(content=content, tool_calls=calls or [], finish_reason='stop', metadata={})


class Model:
    """Answers as the agent the system prompt names; `script` may answer instead (a response, an exception, or None)."""
    def __init__(self, script=None):
        self.script, self.calls = script, []

    def generate(self, *args, **kwargs):
        agent = re.match(r'You are (\w+)', kwargs.get('system_prompt', '')).group(1)
        call = dict(agent=agent, messages=copy.deepcopy(kwargs['messages']), tools={t.__name__ for t in kwargs.get('tools') or []})
        self.calls.append(call)
        answer = self.script(call, len(self.calls)) if self.script else None
        if isinstance(answer, Exception): raise answer
        return answer or response(f'{agent}: noted, I will handle it in my task.')


def ago(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat(timespec='seconds')


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.model = Model()
        self.o = Office(self.tmp.name, llm=self.model); self.o.new_project('Game')
        self.topic = self.o.create_task('Build the loader', owner='Linus', state='backlog')   # what the messages are about

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def runs(self, kind=None, agent=None):
        return [r for r in self.o.runs.values() if (kind is None or r['kind'] == kind) and (agent is None or r['agent'] == agent)]

    def wait(self, run):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if run['status'] not in ('queued', 'running') and not self.o.agents[run['agent']]['busy']: return run
            time.sleep(.005)
        self.fail('Run did not settle')

    def converse(self, ticks=400):
        """Tick the room until no message is waiting for an answer and nobody is busy or walking."""
        for _ in range(ticks):
            self.o.tick(1.0); time.sleep(.005)
            with self.o.lock:
                active = any(d['status'] in ('queued', 'visiting', 'reading') for d in self.o.dms) or any(
                    a['busy'] or a['target'] for a in self.o.agents.values())
            if not active: return
        self.fail('The conversation did not settle')

    def dm(self, sender, recipient, text, task=None, purpose=''):
        return self.o.send_dm(sender, recipient, text, task_id=(task or self.topic)['id'], purpose=purpose)

    def answer(self, dm):
        """What the room does when the recipient reaches the sender's desk: the DM's one answer run."""
        with self.o.lock:
            dm['status'] = 'reading'
            topic = self.o.task(dm['task_id'])
            run = self.o._start(self.o.agents[dm['recipient']], f'DM from {dm["sender"]} about #{topic["id"]} “{topic["title"]}”: {dm["text"]}\n\n{DM_PROMPT}', 'dm', extra={'dm': dm['id']})
        return self.wait(run)


class Replies(Room):
    def test_a_reply_is_delivered_never_answered_and_the_sender_reads_it_in_the_next_run(self):
        self.dm('Theo', 'Linus', 'Can the loader read level files from data/levels?')
        self.converse()
        [question, reply] = self.o.dms
        self.assertEqual((question['status'], reply['sender'], reply['recipient'], reply['status'], reply['reply_to']),
                         ('answered', 'Linus', 'Theo', 'delivered', question['id']))
        for _ in range(40): self.o.tick(1.0)
        self.assertEqual([(r['agent'], r['kind']) for r in self.o.runs.values()], [('Linus', 'dm')])   # the reply spawned no run
        self.assertEqual(reply['status'], 'delivered')
        # Theo's next run (the customer's chat here) reads it: the request shows the exchange with Linus.
        run = self.wait(self.o.runs[self.o.start_chat('Theo', 'How is the team doing?')])
        self.assertEqual((reply['status'], reply['read_run'], run['delivered_dms']), ('read', run['id'], [reply['id']]))
        request = self.model.calls[-1]['messages'][-1]['content']
        self.assertIn('MESSAGES WITH TEAMMATES', request); self.assertIn('With Linus:', request)
        self.assertIn('Theo → Linus: Can the loader read level files from data/levels?', request)
        self.assertIn('Linus → Theo (new): Linus: noted, I will handle it in my task.', request)
        # Read once: the following run has nothing new from Linus.
        run = self.wait(self.o.runs[self.o.start_chat('Theo', 'Anything else?')])
        self.assertNotIn('delivered_dms', run)
        self.assertNotIn('(new)', self.model.calls[-1]['messages'][-1]['content'])

    def test_a_fresh_teammate_dm_and_a_customer_chat_each_get_exactly_one_answer(self):
        self.dm('Mara', 'Linus', 'Which module owns the collision grid?')
        self.converse()
        self.assertEqual([(r['agent'], r['kind'], r['status']) for r in self.o.runs.values()], [('Linus', 'dm', 'completed')])
        self.wait(self.o.runs[self.o.start_chat('Linus', 'Is the collision grid done?')])
        for _ in range(40): self.o.tick(1.0)
        self.assertEqual(sorted((r['agent'], r['kind']) for r in self.o.runs.values()), [('Linus', 'chat'), ('Linus', 'dm')])
        self.assertEqual((self.o.dms[1]['sender'], self.o.dms[1]['recipient'], self.o.dms[1]['status']), ('Linus', 'Mara', 'delivered'))   # Mara's to read

    def test_one_answer_per_sender_and_task_in_ten_minutes(self):
        loader, sprites = self.topic, self.o.create_task('Draw the sprites', owner='Ada', state='backlog')
        self.assertTrue(self.dm('Theo', 'Linus', 'The loader needs the level format first.').startswith('Message queued for Linus'))
        result = self.dm('Theo', 'Linus', 'Reminder: the level format.')
        self.assertIn('without a new conversation', result); self.assertIn(f'about #{loader["id"]}', result)
        first, second = self.o.dms
        self.assertEqual((first['status'], first['task_id']), ('queued', loader['id']))
        self.assertEqual((second['status'], second['held'], second['answered_dm'], second['task_id']), ('delivered', 'answered_recently', first['id'], loader['id']))
        [event] = [e for e in self.o.events if e['kind'] == 'info' and e.get('dm_id') == second['id']]
        self.assertIn('Linus already answered Theo about #%d in the last %d minutes' % (loader['id'], DM_ANSWER_EVERY // 60), event['text'])
        # Another task, or another sender, is another conversation.
        self.assertTrue(self.dm('Theo', 'Linus', 'Check the sprite sizes.', sprites).startswith('Message queued for Linus'))
        self.assertTrue(self.dm('Mara', 'Linus', 'The format is in docs/architecture.md.').startswith('Message queued for Linus'))
        self.converse()
        self.assertEqual(len(self.runs('dm', 'Linus')), 3)            # the held DM spawned no run
        self.assertEqual(second['status'], 'read')                     # it was read by Linus's next run instead
        self.assertIn('Theo → Linus (new): Reminder: the level format.', self.runs('dm', 'Linus')[0]['trace'][0]['text'])
        # Ten minutes later the same sender and task get an answer again.
        for d in self.o.dms: d['time'] = ago(DM_ANSWER_EVERY // 60 + 1)
        self.assertTrue(self.dm('Theo', 'Linus', 'Is it done?').startswith('Message queued for Linus'))


class SavedRooms(Room):
    def test_answers_delivered_before_this_version_are_history_not_news(self):
        path = self.o.workspace / '.office.json'
        data = json.loads(path.read_text()); data.pop('dm_scope_version')
        data['dms'] = [dict(id=f'old{i}', time=ago(300 - i), sender='Mara', recipient='Theo', text=f'Old answer {i}', status='delivered') for i in range(30)]
        path.write_text(json.dumps(data))
        self.o.open_project(self.o.project['id'])
        self.assertEqual({(d['status'], d['read_before']) for d in self.o.dms}, {('read', '0170')})
        run = self.wait(self.o.runs[self.o.start_chat('Theo', 'Status?')])
        self.assertNotIn('delivered_dms', run); self.assertNotIn('(new)', run['trace'][0]['text'])
        self.assertEqual(json.loads(path.read_text())['dm_scope_version'], 1)


class WhoTalksAndWhy(Room):
    """Communication leads to action: every message is about a task and has a purpose; meetings end with an outcome."""
    def test_a_message_about_no_task_is_refused_with_what_to_do_instead(self):
        run = dict(id='chat', agent='Theo', kind='chat', status='running', cancel=False)
        send = self.o.tools_for(self.o.agents['Theo'], run)['send_dm']
        with self.assertRaises(ValueError) as refused: send('Linus', 'How is it going?')
        self.assertIn('give task_id', str(refused.exception)); self.assertIn('create_task', str(refused.exception)); self.assertIn('consult_specialist', str(refused.exception))
        with self.assertRaises(ValueError) as unknown: send('Linus', 'How is it going?', task_id=99)
        self.assertIn('There is no task #99 on the board', str(unknown.exception))
        with self.assertRaises(ValueError) as purpose: send('Linus', 'How is it going?', task_id=self.topic['id'], purpose='chat')
        self.assertIn('purpose is question', str(purpose.exception))
        self.assertEqual((self.o.dms, [e for e in self.o.events if e['agent'] == 'Theo' and e['kind'] == 'agent']), ([], []))
        # The old shape with a task: purpose defaults to question; "#N" names the task too.
        self.assertTrue(send('Linus', 'Is the format settled?', task_id=self.topic['id']).startswith('Message queued for Linus'))
        self.assertTrue(send('Ada', 'Is the format settled?', task_id='#%d' % self.topic['id']).startswith('Message queued for Ada'))
        self.assertEqual([(d['purpose'], d['task_id']) for d in self.o.dms], [('question', self.topic['id'])] * 2)

    def test_an_answer_is_recorded_on_the_task_and_its_next_run_carries_it(self):
        self.dm('Theo', 'Mara', 'Which file format do the levels use?')
        self.converse()
        [answer] = self.topic['answers']
        self.assertEqual((answer['asked_by'], answer['answered_by'], answer['question'], answer['answer'], answer['dm']),
                         ('Theo', 'Mara', 'Which file format do the levels use?', 'Mara: noted, I will handle it in my task.', self.o.dms[0]['id']))
        self.assertEqual(task_packet(self.topic, brief=True)['latest_answers'], [answer])
        # Linus's next run on the task carries it in its brief: that is how the team "receives" the answer.
        self.topic['state'] = 'todo'; self.converse()
        task_call = next(c for c in self.model.calls if c['agent'] == 'Linus')
        self.assertIn('"latest_answers"', task_call['messages'][-1]['content']); self.assertIn('Which file format do the levels use?', task_call['messages'][-1]['content'])
        self.assertEqual([(r['agent'], r['kind']) for r in self.o.runs.values()][:2], [('Mara', 'dm'), ('Linus', 'task')])
        self.assertEqual(self.runs('dm', 'Theo'), [])                                                    # no reply run for the asker

    def test_a_handoff_to_the_owner_becomes_the_task_brief_without_a_conversation(self):
        result = self.dm('Mara', 'Linus', 'Levels are JSON files in data/levels; load them with fetch.', purpose='handoff')
        self.assertEqual(result, f'Handed off to Linus: added to the brief of #{self.topic["id"]}. They read it in their next run on it.')
        self.assertIn('Handoff from Mara', self.topic['context']); self.assertIn('Levels are JSON files in data/levels; load them with fetch.', self.topic['context'])
        [dm] = self.o.dms
        self.assertEqual((dm['status'], dm['purpose'], dm['handoff'], dm['handoff_task']), ('delivered', 'handoff', 'brief', self.topic['id']))
        self.converse(); self.assertEqual(self.o.runs, {})                       # a notification, not a conversation
        self.assertTrue([e for e in self.o.events if e['kind'] == 'task' and 'it is added to the task\'s brief' in e['text']])

    def test_a_handoff_to_a_teammate_without_the_task_is_a_message_they_read_at_their_next_run(self):
        # 0340: GPT's 21 handoff tasks. Work for someone else is a task Theo creates; anyone else's handoff is a message.
        tasks = len(self.o.tasks)
        result = self.dm('Mara', 'Ada', 'Draw the level-select thumbnails, one per level, 160x90 SVG.', purpose='handoff')
        self.assertIn('Ada does not own an open task for this', result)
        self.assertIn('Pending dashboard action', result)
        self.assertIn('No work was scheduled', result)
        self.assertEqual(len(self.o.tasks), tasks)                                                       # no task
        [dm] = self.o.dms
        self.assertEqual((dm['status'], dm['purpose'], dm['handoff'], dm.get('handoff_task')), ('delivered', 'handoff', 'message', None))
        self.assertTrue([e for e in self.o.events if 'is delivered as a message' in e['text'] and e.get('task_id') == self.topic['id']])
        self.converse()
        self.assertTrue(self.o.runs)
        self.assertTrue(all(r['agent']=='Theo' and r['kind']=='audit' for r in self.o.runs.values()))  # planning decision, no DM or implementation
        own = self.o.create_task('Level-select screen art', owner='Ada', state='todo', deliverable_type='design')
        self.o.tick(.1); run = self.wait(self.runs('task', 'Ada')[0])
        self.assertIn('MESSAGES WITH TEAMMATES', run['trace'][0]['text']); self.assertIn('Draw the level-select thumbnails', run['trace'][0]['text'])
        self.assertEqual(dm['status'], 'read')
        # The owner of reviewed work: a message too (a task in review is not open to a brief).
        self.topic.update(state='review', review={'status': 'complete', 'verdict': 'pass'})
        self.dm('Mara', 'Linus', 'Add a version field to the level format.', purpose='handoff')
        self.assertEqual((len(self.o.tasks), self.o.dms[-1]['handoff']), (tasks + 1, 'message'))

    def test_theos_unmatched_handoff_requires_explicit_assignment(self):
        count=len(self.o.tasks)
        with self.assertRaisesRegex(ValueError,'Use create_task'):
            self.dm('Theo', 'Ada', 'Draw the level-select thumbnails, one per level, 160x90 SVG.', purpose='handoff')
        self.topic.update(state='review', review={'status': 'complete', 'verdict': 'pass'})
        with self.assertRaisesRegex(ValueError,'Use create_task'):
            self.dm('Theo', 'Linus', 'Add a version field to the level format.', purpose='handoff')
        self.assertEqual(len(self.o.tasks),count);self.assertEqual(self.o.dms,[])

    def test_a_handoff_to_riley_for_review_is_never_a_task_qa_is_automatic(self):
        tasks = len(self.o.tasks)
        self.topic.update(state='review', review={'status': 'pending'})
        for sender in ('Linus', 'Theo'):                                                                 # Theo's too: QA is not planned work
            result = self.dm(sender, 'Riley', '#1 is ready for re-review: the loader now validates the level schema.', purpose='handoff')
            self.assertIn('Not a task: QA is automatic', result); self.assertIn('its review is queued', result)
            self.assertEqual((self.o.dms[-1]['status'], self.o.dms[-1]['handoff']), ('delivered', 'qa'))
        self.topic.update(state='ongoing', review=None)
        self.assertIn('Riley tests it when it moves to Review (it is ongoing now)', self.dm('Ada', 'Riley', 'Handoff for QA: the sprites are in.', purpose='handoff'))
        self.assertEqual(len(self.o.tasks), tasks)
        self.assertTrue([e for e in self.o.events if 'is not a task: QA is automatic' in e['text']])
        # Riley's own open task still takes a handoff into its brief.
        plan = self.o.create_task('Acceptance test plan', owner='Riley', state='todo', deliverable_type='document')
        self.assertIn('added to the brief', self.dm('Mara', 'Riley', 'Cover the level loader.', task=plan, purpose='handoff'))

    def test_a_handoff_to_the_owner_of_a_stopped_task_resumes_it(self):
        self.topic.update(state='review', review={'status': 'failed', 'text': 'QA run stopped.'})
        result = self.dm('Theo', 'Linus', 'Close the conformance deltas in section 7.', purpose='handoff')
        self.assertIn('and the office resumed it', result)
        self.assertEqual(self.topic['state'], 'todo'); self.assertIn('Close the conformance deltas in section 7.', self.topic['context'])

    def test_an_invite_adds_the_teammate_and_queues_a_meeting_about_the_task(self):
        result = self.dm('Theo', 'Mara', 'Settle the level format with me before Linus builds the loader.', purpose='invite')
        self.assertIn('Mara joins #%d' % self.topic['id'], result)
        self.assertIn('Mara', self.topic['people'])
        [meeting] = self.o.meetings
        self.assertEqual((meeting['a'], meeting['b'], meeting['kind'], meeting['task_id'], meeting['status']), ('Theo', 'Mara', 'talk', self.topic['id'], 'waiting'))
        self.assertEqual((self.o.dms[0]['status'], self.o.dms[0]['purpose']), ('delivered', 'invite'))
        with self.assertRaises(ValueError): self.dm('Theo', 'Ada', 'Join us too.', purpose='invite')
        self.assertEqual(len(self.o.dms), 1)

    def test_go_talk_to_needs_a_task(self):
        talk = self.o.tools_for(self.o.agents['Theo'], dict(kind='chat'))['go_talk_to']
        with self.assertRaises(ValueError) as refused: talk('Ada', 'Discuss the design')
        self.assertIn('A meeting is about a task: give task_id', str(refused.exception))
        self.assertEqual(self.o.meetings, [])
        talk('Ada', 'Discuss the design', task_id=self.topic['id'])
        self.assertEqual([(m['kind'], m['task_id'], m['invited']) for m in self.o.meetings], [('talk', self.topic['id'], False)])

    def meet(self, first, second):
        answers = {'Theo': first, 'Mara': second}
        self.model.script = lambda call, n: (answers[call['agent']] if isinstance(answers[call['agent']], Exception) else response(answers[call['agent']])) if call['agent'] in answers else None
        self.o.tools_for(self.o.agents['Theo'], dict(kind='chat'))['go_talk_to']('Mara', 'The level format', task_id=self.topic['id'])
        for _ in range(400):
            if not self.o.meetings and not any(a['busy'] or a['target'] for a in self.o.agents.values()): break
            self.o.tick(1.0); time.sleep(.005)
        self.assertEqual(self.o.meetings, [])
        return self.topic['meetings'][-1]

    def meeting_events(self):
        return [e['text'] for e in self.o.events if e['kind'] == 'meeting' and e['agent'] == 'Office']

    def test_a_meeting_records_proposals_without_creating_or_revising_tasks(self):
        before=len(self.o.tasks);context=self.topic['context']
        record=self.meet('Discuss storage.','DECISION: levels are JSON files in data/levels\nACTION: Linus: integrate the storage\nACTION: Ada: draw thumbnails')
        self.assertEqual(len(self.o.tasks),before)
        self.assertEqual(self.topic['context'],context)
        self.assertEqual(record['outcome'],'proposed')
        self.assertEqual(record['decisions'],['levels are JSON files in data/levels'])
        self.assertEqual([a['owner'] for a in self.o.delivery_dashboard()['pending_actions']],['Linus','Ada'])
        self.assertTrue(all(a['added_to']=='proposal' for a in record['actions']))
        self.assertIn('no tasks or permissions changed',self.meeting_events()[-1])

    def test_a_meeting_without_an_outcome_is_reported_as_such(self):
        record=self.meet('Look at the format.','Let us think about it.')
        self.assertEqual(record['outcome'],'none')
        self.assertFalse(self.o.delivery_dashboard()['pending_actions'])
        record=self.meet('Look at the format.',RuntimeError('Model unavailable'))
        self.assertEqual(record['stopped'],'Model unavailable')
        self.assertEqual(record['outcome'],'none')

    def test_one_meeting_records_at_most_three_proposals_idempotently(self):
        meeting=dict(a='Theo',b='Mara',task_id=self.topic['id'],discussion=[dict(text='\n'.join(f'ACTION: {name}: part {i}' for i,name in enumerate(['Ada','Riley','Mara','Ada','Nobody'])))])
        before=len(self.o.tasks)
        self.o._talk_outcome(meeting);self.o._talk_outcome(meeting)
        self.assertEqual(len(self.o.tasks),before)
        self.assertEqual(len(self.o.delivery_dashboard()['pending_actions']),MEETING_ACTIONS)


class Conversations(Room):
    def test_dm_runs_only_look_things_up_in_at_most_six_turns_with_the_conversation_prompt(self):
        for name in ('Theo', 'Ada', 'Linus', 'Mara', 'Riley'):
            self.assertEqual(allowed_tools(self.o.agents[name], dict(kind='dm')), DM_READ_TOOLS, name)
        self.dm('Theo', 'Linus', 'Please resume the loader, close the format gaps and publish it.')
        self.converse()
        [call] = [c for c in self.model.calls if c['agent'] == 'Linus']
        self.assertEqual(call['tools'], DM_READ_TOOLS)
        # The PROJECT STATUS, the brief of the task the DM is about, then the DM itself (0330).
        request = call['messages'][-1]['content']
        self.assertTrue(request.startswith('PROJECT STATUS'), request[:80])
        brief = json.loads(request.split('\n\nTHE TASK THIS IS ABOUT (its brief): ', 1)[1].split('\n\n', 1)[0])
        self.assertEqual((brief['id'], brief['title'], brief['owner']), (self.topic['id'], 'Build the loader', 'Linus'))
        self.assertIn('acceptance_criteria', brief)   # the brief, not the index
        self.assertTrue(request.endswith('\n\nDM from Theo about #%d “Build the loader”: Please resume the loader, close the format gaps and publish it.\n\n' % self.topic['id'] + DM_PROMPT))
        self.assertIn('Answer in under 120 words. Do not do the work here.', DM_PROMPT)
        self.assertIn('Theo must assign it explicitly; do not promise unscheduled work.', DM_PROMPT)
        [run] = self.runs('dm')
        self.assertEqual(run['configuration']['turn_limit'], DM_TURN_LIMIT)

    def test_a_dm_run_that_keeps_reading_stops_at_six_turns(self):
        self.model.script = lambda call, n: response(calls=[dict(name='read_file', arguments={'path': 'index.html'}, call_id=f'r{n}')]) if call['agent'] == 'Linus' else None
        self.o.path('index.html').write_text('<h1>Game</h1>\n' * 800)
        self.dm('Theo', 'Linus', 'Why is the boss not killable?')
        self.converse()
        [run] = self.runs('dm')
        self.assertEqual((run['status'], run['steps']), ('failed', DM_TURN_LIMIT))
        self.assertIn('%d-turn budget reached' % DM_TURN_LIMIT, run['error'])
        self.assertEqual(self.o.dms[0]['status'], 'failed')
        self.assertEqual(len([c for c in self.model.calls if c['agent'] == 'Linus']), DM_TURN_LIMIT)

    def test_a_write_in_a_dm_run_is_refused(self):
        script = [response(calls=[dict(name='edit_file', arguments={'path': 'index.html', 'pattern': 'a', 'replacement': 'b'}, call_id='e1')]), response('I will fix it in #1.')]
        self.model.script = lambda call, n: script.pop(0) if call['agent'] == 'Linus' and script else None
        self.o.path('index.html').write_text('a')
        self.dm('Theo', 'Linus', 'Fix the typo in index.html.')
        self.converse()
        [result] = [e for e in self.runs('dm')[0]['trace'] if e['kind'] == 'tool_result']
        self.assertIn('Tool is not authorized in this work phase: edit_file', result['text'])
        self.assertEqual(self.o.path('index.html').read_text(), 'a')


class ResumeFromDm(Room):
    def stopped(self, **fields):
        t = self.o.create_task('Feature-complete gameplay', owner='Linus', state='backlog')
        t.update(fields); return t

    def ask(self, text, task, recipient='Linus'):
        self.dm('Theo', recipient, text, task)
        return self.answer(self.o.dms[-1])

    def resumed(self):
        return [e for e in self.o.events if e['kind'] == 'task' and e['agent'] == 'Office' and e['text'].startswith('Resumed #')]

    def test_a_dm_asking_the_owner_to_resume_a_task_whose_qa_stopped_puts_it_back_to_do(self):
        # R-Type #6: QA stopped after check-ins; Theo's DM asked Linus to "resume it" and the DM run started the work itself.
        t = self.stopped(state='review', review={'status': 'failed', 'text': 'Stopped after repeated check-ins without progress.'})
        version = t['version']
        self.ask(f'#{t["id"]}\'s run stalled (review failed) — resume it. Close the C1–C8 conformance deltas.', t)
        self.assertEqual((t['state'], t['review'], t['error'], t['version']), ('todo', None, '', version + 1))
        self.assertEqual(t['review_history'][-1]['status'], 'failed')
        [event] = self.resumed()
        self.assertEqual((event['task_id'], event['dm_id']), (t['id'], self.o.dms[0]['id']))
        self.assertIn(f'Resumed #{t["id"]} “Feature-complete gameplay” for Linus at the request of Theo (its QA run stopped)', event['text'])
        self.assertIn('the office moved it back to To do', event['text'])
        self.assertEqual([(r['sender'], r['from_state']) for r in t['dm_resumes']], [('Theo', 'review')])
        self.assertEqual(self.o.dms[1]['reply_to'], self.o.dms[0]['id'])     # the conversation still answered

    def test_an_interrupted_task_and_a_failed_recovery_are_resumed_too(self):
        interrupted = self.stopped(resume_required=True, error='Interrupted by restart. Move to To do to resume.')
        self.ask('Please pick it up again.', interrupted)                    # the DM's task alone names it
        self.assertEqual((interrupted['state'], interrupted.get('resume_required')), ('todo', None))
        recovering = self.stopped(error='Provider failed.', orchestration_recovery=dict(status='failed', reason='owner', attempts=3, error='Provider failed.'))
        self.ask(f'#{recovering["id"]} is parked: resume it when you can.', self.topic)   # named in the text
        self.assertEqual(recovering['state'], 'todo'); self.assertNotIn('orchestration_recovery', recovering)
        self.assertEqual(recovering['orchestration_recovery_history'][-1]['status'], 'failed')
        self.assertEqual([e['task_id'] for e in self.resumed()], [interrupted['id'], recovering['id']])

    def test_only_a_named_stopped_task_of_the_recipient_is_resumed(self):
        mine = self.stopped(state='review', review={'status': 'failed', 'text': 'QA run failed.'})
        theirs = self.o.create_task('Sprites', owner='Ada', state='backlog'); theirs['resume_required'] = True
        running = self.o.create_task('Input module', owner='Linus', state='todo')
        self.ask('Please resume your stopped work.', running)                 # names only a task that is not stopped
        self.ask(f'Resume #{theirs["id"]}.', theirs)                         # not Linus's
        self.assertEqual((mine['state'], theirs['state'], running['state']), ('review', 'backlog', 'todo'))
        self.assertEqual(self.resumed(), [])

    def test_resuming_from_messages_is_bounded(self):
        t = self.stopped(resume_required=True)
        linus = self.o.agents['Linus']
        for i in range(DM_RESUMES + 1):
            t.update(state='backlog', resume_required=True)
            with self.o.lock: self.o._resume_from_dm(dict(id=f'dm{i}', sender='Theo', text='Resume it.', task_id=t['id']), linus)
        self.assertEqual((t['state'], len(t['dm_resumes'])), ('backlog', DM_RESUMES))
        self.assertIn(f'#{t["id"]} was already resumed from messages {DM_RESUMES} times', self.o.events[-1]['text'])


class AuditNudges(Room):
    def audit(self, run_id):
        run = dict(id=run_id, agent='Theo', kind='audit', status='running', cancel=False, trace=[])
        self.o.runs[run_id] = run
        send = self.o.tools_for(self.o.agents['Theo'], run)['send_dm']
        return run, lambda recipient, text, task: send(recipient, text, task_id=task['id'])

    def suppressed(self):
        return [e for e in self.o.events if e.get('suppressed') == 'audit_nudge']

    def queued(self, result, name):
        return result.startswith('Message queued for ' + name)

    def test_an_audit_sends_at_most_two_nudges_and_the_tool_says_why_the_third_was_not_sent(self):
        loader, sprites = self.topic, self.o.create_task('Draw the sprites', owner='Ada', state='todo')
        architecture = self.o.create_task('Architecture', owner='Mara', state='todo', deliverable_type='document')
        run, send = self.audit('audit-1')
        self.assertTrue(self.queued(send('Linus', 'The loader is ready for you: start it.', loader), 'Linus'))
        self.assertTrue(self.queued(send('Ada', 'The sprites are ready for you.', sprites), 'Ada'))
        third = send('Mara', 'Please look at the architecture again.', architecture)
        self.assertTrue(third.startswith('Not sent to Mara: this audit already sent %d messages' % AUDIT_NUDGES), third)
        self.assertIn('create a task for it with create_task instead of a message', third)
        self.assertEqual([(d['recipient'], d['audit_run']) for d in self.o.dms], [('Linus', 'audit-1'), ('Ada', 'audit-1')])
        [event] = self.suppressed()
        self.assertEqual((event['kind'], event['recipient'], event['task_id'], event['run_id']), ('info', 'Mara', architecture['id'], 'audit-1'))
        self.assertIn('Theo’s board-audit message to Mara was not sent', event['text'])
        self.assertEqual(run['suppressed_nudges'], 1)

    def test_the_next_audit_does_not_repeat_a_nudge_within_the_hour(self):
        loader, sprites = self.topic, self.o.create_task('Draw the sprites', owner='Ada', state='todo')
        icons = self.o.create_task('Draw the icons', owner='Ada', state='todo')
        _, send = self.audit('audit-1')
        send('Linus', 'The loader is ready for you: start it.', loader); send('Ada', 'Please check the board for open design work.', sprites)
        _, again = self.audit('audit-2')
        same_task = again('Linus', 'Reminder: it is still waiting.', loader)
        self.assertIn(f'Linus already had a board-audit message about #{loader["id"]}', same_task)
        same_text = again('Ada', 'Please check the board for open design work!', icons)      # another task, the same nudge
        self.assertIn('Ada already had this message from a board audit', same_text)
        self.assertTrue(self.queued(again('Mara', 'Please check the board for open design work.', sprites), 'Mara'))   # another teammate
        self.assertEqual(len(self.suppressed()), 2); self.assertEqual(len(self.o.dms), 3)
        # An hour later the nudge may go again.
        for d in self.o.dms: d['time'] = ago(AUDIT_NUDGE_EVERY // 60 + 1)
        _, later = self.audit('audit-3')
        self.assertTrue(self.queued(later('Linus', 'Reminder: it is still waiting.', loader), 'Linus'))

    def test_other_runs_are_not_held_to_the_audit_rules(self):
        run = dict(id='chat', agent='Theo', kind='chat', status='running', cancel=False)
        send = self.o.tools_for(self.o.agents['Theo'], run)['send_dm']
        for name in ('Linus', 'Ada', 'Mara'): self.assertTrue(self.queued(send(name, 'Stand-up at the table about the loader.', task_id=self.topic['id']), name))
        self.assertEqual(self.suppressed(), [])


class RefusedTool(Room):
    def run_owner(self):
        t = self.o.create_task('Build the game', owner='Linus', state='backlog'); t['state'] = 'ongoing'
        return self.wait(self.o._start(self.o.agents['Linus'], 'TASK: build it', 'task', t['id'])), t

    def test_a_refused_tool_call_is_retried_with_the_other_tools(self):
        self.model.script = lambda call, n: RuntimeError(REFUSAL) if n <= REFUSED_TOOL_RETRIES else response('Rewrote the module with write_file.')
        run, _ = self.run_owner()
        self.assertEqual(run['status'], 'completed')
        retries = [e for e in run['trace'] if e['kind'] == 'retry']
        self.assertEqual([(e['tool'], e['error']) for e in retries], [('edit_file', REFUSAL)] * REFUSED_TOOL_RETRIES)
        note = ('The provider refused your call to edit_file; it is not accepted in this phase. '
                'Continue with the other listed tools (for example write_file instead of edit_file).')
        self.assertEqual([m['content'] for m in self.model.calls[-1]['messages'] if m['content'] == note], [note] * REFUSED_TOOL_RETRIES)
        self.assertNotIn(note, [m['content'] for m in self.model.calls[0]['messages']])
        events = [e for e in self.o.events if e['kind'] == 'info' and 'refused the call to edit_file' in e['text']]
        self.assertEqual([e['run_id'] for e in events], [run['id']] * REFUSED_TOOL_RETRIES)

    def test_after_two_retries_the_usual_provider_failure_applies(self):
        self.model.script = lambda call, n: RuntimeError(REFUSAL)
        run, t = self.run_owner()
        self.assertEqual((run['status'], run['error']), ('failed', REFUSAL))
        self.assertEqual(failure_kind(run['error']), 'provider')
        self.assertEqual(len([e for e in run['trace'] if e['kind'] == 'retry']), REFUSED_TOOL_RETRIES)
        self.assertEqual(len(self.model.calls), REFUSED_TOOL_RETRIES + 1)
        self.assertEqual((t['state'], t['error']), ('backlog', REFUSAL))

    def test_other_provider_errors_are_not_retried_this_way(self):
        self.model.script = lambda call, n: RuntimeError('OpenAI-compatible server API error (500): internal error')
        run, _ = self.run_owner()
        self.assertEqual(run['status'], 'failed')
        self.assertEqual(len(self.model.calls), 1); self.assertFalse([e for e in run['trace'] if e['kind'] == 'retry'])


if __name__ == '__main__':
    unittest.main()
