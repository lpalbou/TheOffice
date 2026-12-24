import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office


def response(text='',calls=None,finish='stop',metadata=None):
    return SimpleNamespace(content=text,tool_calls=calls,finish_reason=finish,metadata=metadata)

def call(name,**args): return dict(name=name,arguments=args,call_id='call_'+name)

class Fake:
    def __init__(self,*responses): self.responses=list(responses); self.messages=[]
    def generate(self,*args,**kwargs):
        self.messages.append(kwargs.get('messages'))
        return self.responses.pop(0) if self.responses else response('Reviewed the files. Human interaction remains to be checked.')

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.fake=Fake();self.o=Office(self.tmp.name,llm=self.fake);self.o.new_project('Example')
    def tearDown(self): self.o.pool.shutdown(wait=True);self.tmp.cleanup()
    def wait(self,rid):
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            if self.o.runs[rid]['status'] not in ('running','queued') and not self.o.agents[self.o.runs[rid]['agent']]['busy']:return self.o.runs[rid]
            time.sleep(.005)
        self.fail('Run did not settle')
    def test_architect_routes_internal_escalation(self):
        t=self.o.create_task('Game',state='backlog');t['state']='review';t['review']={'status':'blocked'}
        self.o.escalate_review(t,'Coverage needs a feasible test plan')
        e=self.o.task(t['escalation_task']);run={'kind':'peer_review','task_id':e['id']}
        with self.assertRaises(ValueError):
            self.o.tools_for(self.o.agents['Linus'],run)['resolve_review']('retest','Plan','Check actual behavior')
        self.o.tools_for(self.o.agents['Mara'],run)['resolve_review']('retest','Use observable score','Exercise scoring and assert the HUD changes')
        self.assertEqual(t['review']['status'],'pending')
        self.assertIn('HUD',t['qa_guidance'])
        self.assertEqual(run['resolution'],'retest')
        self.assertEqual(self.o.customer_status(t)['action'],'none')

    def test_phase_tools_and_customer_attention(self):
        from theoffice.collaboration_policy import allowed_tools, customer_attention
        mara=self.o.agents['Mara'];riley=self.o.agents['Riley']
        self.assertNotIn('finish_review',allowed_tools(mara,{'kind':'task'}))
        self.assertNotIn('resolve_review',allowed_tools(mara,{'kind':'task'}))
        self.assertNotIn('resolve_review',allowed_tools(mara,{'kind':'peer_review'},{}))
        self.assertIn('resolve_review',allowed_tools(mara,{'kind':'peer_review'},{'escalation_for':3}))
        self.assertIn('finish_review',allowed_tools(riley,{'kind':'review'}))
        t=self.o.create_task('Customer result',state='backlog');t.update(state='review',review={'status':'complete','verdict':'pass','source_files':self.o.source_manifest()})
        attention=customer_attention([t],[{'id':'q1','question':'Which style?'}],self.o.customer_status)
        self.assertEqual(len(attention),2);self.assertTrue(all(x['agent']=='Theo' for x in attention))

    def test_design_approval_handoff(self):
        game=self.o.create_task('Game',state='backlog');game.update(state='review',review={'status':'blocked'},team_hold='Verify input behavior')
        design=self.o.create_task('Design',owner='Ada',state='backlog',deliverable_type='document',audience='customer');design.update(state='review',review={'status':'complete','verdict':'pass','source_files':self.o.source_manifest()},preview='design/mock.html')
        (self.o.workspace/'design').mkdir(exist_ok=True)
        (self.o.workspace/'design/mock.html').write_text('<h1>Approved design</h1>')
        design['review']['source_files']=self.o.source_manifest()
        self.o.update_task(design['id'],{'state':'done'})
        self.assertEqual(design['implementation_task'],game['id']);self.assertEqual(game['state'],'todo');self.assertNotIn('team_hold',game)
        count=len(game['revisions']);self.o.handoff_approved_design(design);self.assertEqual(len(game['revisions']),count)
        self.assertIn('accepted',game['revisions'][-1]['feedback'])

    def test_missing_verdict_is_blocked(self):
        t=self.o.create_task('Check',state='backlog');t['state']='review'
        r=self.o._start(self.o.agents['Riley'],'Review','review',t['id'])
        self.wait(r['id']);self.assertEqual(t['review']['status'],'blocked')
    def test_browser_pass_requires_behavior(self):
        t=self.o.create_task('Web',state='backlog');t['preview']='index.html'
        run=dict(kind='review',task_id=t['id'])
        finish=self.o.tools_for(self.o.agents['Riley'],run)['finish_review']
        with self.assertRaises(ValueError):finish('pass','Looks good')
        run['browser_checks']=[dict(passed=True,steps=[dict(action='visible')])]
        with self.assertRaises(ValueError):finish('pass','Page loads')
        run['browser_checks']=[dict(passed=True,steps=[dict(action='click'),dict(action='text')])]
        finish('pass','Start works');self.assertEqual(run['verdict']['verdict'],'pass')
    def test_qa_defects_route_to_owner_with_bounded_repairs(self):
        t=self.o.create_task('Repair',state='backlog')
        run=dict(kind='review',task_id=t['id'],verdict=dict(verdict='changes_requested',summary='Start broken',defects=['Click Start; expected Running; actual Ready.']))
        for _ in range(3):
            t['state']='review';self.o._complete(self.o.agents['Riley'],run,'Observed defect')
        self.assertEqual(len(t['revisions']),2)
        self.assertEqual(t['revisions'][0]['author'],'Riley')
        self.assertEqual(t['review']['status'],'blocked')
        self.assertEqual(self.o.dms[0]['recipient'],'Linus')
    def test_per_agent_configuration_and_trace(self):
        e=self.o.save_endpoint(dict(name='Local provider',base_url='http://127.0.0.1:9999/v1',api_key='private-test-token'))
        self.o.set_agent('Ada',endpoint_id=e['id'],model='model-b',reasoning='high')
        self.assertEqual(self.o.run_config(self.o.agents['Ada'])['model'],'model-b')
        self.fake.responses=[response(calls=[call('list_files')]),response('Listed files')]
        r=self.wait(self.o.start_chat('Ada','Inspect'))
        self.assertEqual(r['configuration']['reasoning'],'high')
        self.assertEqual([e['kind'] for e in r['trace']],['request','context_selection','tool_call','tool_result','response'])
        self.assertNotIn('private-test-token',json.dumps(self.o.snapshot()))
        self.assertNotIn('private-test-token',(self.o.workspace/'.office.json').read_text())
        other=Office(self.tmp.name,llm=Fake())
        self.assertEqual(other.agents['Ada']['model'],'model-b');other.pool.shutdown()
    def test_document_review_does_not_require_fake_interaction(self):
        t=self.o.create_task('UX spec',state='backlog',deliverable_type='document');t.update(preview='spec.html',state='review')
        run=dict(kind='review',task_id=t['id'],browser_checks=[dict(passed=True,steps=[dict(action='text')])])
        self.o.tools_for(self.o.agents['Riley'],run)['finish_review']('pass','Required document sections verified')
        self.o._complete(self.o.agents['Riley'],run,'Content assertions passed')
        self.assertTrue(self.o.dependency_ready(t));self.assertEqual(t['state'],'done');self.assertEqual(t['accepted_by'],'team');t['state']='review'
        t['review']['status']='blocked';self.assertFalse(self.o.dependency_ready(t))
        t['review']['status']='complete';t['state']='todo';self.assertFalse(self.o.dependency_ready(t))
    def test_cancellation_requires_persistent_reason(self):
        t=self.o.create_task('Obsolete',state='backlog')
        with self.assertRaises(ValueError):self.o.update_task(t['id'],{'state':'cancelled'})
        self.assertEqual(t['state'],'backlog')
        self.o.update_task(t['id'],{'state':'cancelled','cancellation_reason':'Replaced by another deliverable.'})
        self.assertEqual(t['cancellation']['actor'],'You')
        self.assertEqual(t['cancellation']['reason'],'Replaced by another deliverable.')
    def test_requested_peer_reviews_are_read_only_and_independent(self):
        source=self.o._start(self.o.agents['Linus'],'Explain the work','chat');self.wait(source['id'])
        ids=self.o.request_peer_review(source['id'],['Ada','Mara'],'Usability')
        self.fake.responses=[response(calls=[call('write_file',path='forbidden.txt',content='bad')]),response('Read-only findings'),response('Research findings')]
        for _ in range(100):
            self.o.tick(.2);time.sleep(.005)
            if all(self.o.task(i)['state']=='review' for i in ids):break
        self.assertFalse((self.o.workspace/'forbidden.txt').exists())
        self.assertTrue(all(self.o.task(i)['review']['status']=='peer feedback' for i in ids))
    def test_unverified_application_is_qa_gap_not_repair(self):
        t=self.o.create_task('Game',state='backlog');t['state']='review';t['preview']='index.html'
        run=dict(kind='review',task_id=t['id'],trace=[],browser_checks=[dict(passed=True,steps=[dict(action='click'),dict(action='text')])])
        # The increment ran and its check passes: an unreproduced claim is kept as a coverage gap of a pass, never a repair request.
        self.o.tools_for(self.o.agents['Riley'],run)['finish_review']('changes_requested','Coverage missing',['Scoring was not demonstrated'])
        self.assertEqual(run['verdict']['verdict'],'pass');self.assertEqual(run['verdict']['defects'],[])
        self.assertIn('Scoring was not demonstrated',run['verdict']['coverage_gaps'])
        self.assertFalse(t['revisions']);self.assertFalse(t.get('escalation_task'))
        # It could not be exercised at all: the claim is a QA gap that Mara resolves, still not a repair request.
        run=dict(kind='review',task_id=t['id'],trace=[],browser_checks=[])
        self.o.tools_for(self.o.agents['Riley'],run)['finish_review']('changes_requested','Coverage missing',['Scoring was not demonstrated'])
        self.assertEqual(run['verdict']['verdict'],'blocked');self.assertEqual(run['verdict']['defects'],[])
        self.o._complete(self.o.agents['Riley'],run,'Need coverage')
        self.assertFalse(t['revisions']);self.assertEqual(self.o.task(t['escalation_task'])['owner'],'Mara')
        self.assertEqual(self.o.customer_status(t)['action'],'none')
    def test_plain_document_review_accepts_read_evidence(self):
        t=self.o.create_task('Audit',deliverable_type='document',state='backlog');t['state']='review'
        run=dict(kind='review',task_id=t['id'],trace=[dict(kind='tool_result',name='read_file',text='Actual report')])
        self.o.tools_for(self.o.agents['Riley'],run)['finish_review']('pass','Report verified')
        self.o._complete(self.o.agents['Riley'],run,'Report checked')
        self.assertEqual(t['state'],'done');self.assertEqual(self.o.customer_status(t)['action'],'none')
    def test_customer_result_waits_for_human_decision(self):
        t=self.o.create_task('Visual options',deliverable_type='document',audience='customer',state='backlog');t['state']='review'
        run=dict(kind='review',task_id=t['id'],verdict=dict(verdict='pass',summary='Checked',defects=[]))
        self.o._complete(self.o.agents['Riley'],run,'Ready')
        self.assertEqual(t['state'],'review');self.assertEqual(self.o.customer_status(t)['action'],'decide')
    def test_quiet_start(self):
        for _ in range(100):self.o.tick()
        self.assertEqual(self.o.tasks,[]);self.assertEqual(self.o.events,[]);self.assertEqual(self.fake.messages,[])
    def test_real_file_tool_roundtrip_and_native_history(self):
        self.fake.responses=[response(calls=[call('write_file',path='index.html',content='<h1>Hello</h1>')]),response('Saved.')]
        rid=self.o.start_chat('Linus','Write the file');self.assertEqual(self.wait(rid)['status'],'completed')
        self.assertEqual((self.o.workspace/'index.html').read_text(),'<h1>Hello</h1>')
        tc=self.fake.messages[1][-2]['tool_calls'][0]
        self.assertEqual(tc['type'],'function');self.assertEqual(tc['id'],'call_write_file')
        self.assertEqual(self.fake.messages[1][-1]['tool_call_id'],tc['id'])
    def test_cutoff_executes_nothing(self):
        cut=lambda: response(calls=[call('write_file',path='bad.txt',content='bad')],finish='length')
        self.fake.responses=[cut(),cut()]
        rid=self.o.start_chat('Linus','write');self.assertEqual(self.wait(rid)['status'],'failed');self.assertFalse((self.o.workspace/'bad.txt').exists())
        self.assertEqual(len(self.fake.messages),2,'one steered retry, then the run ends: the same request is never sent twice')
        self.assertIn('NOTHING in it was executed',self.fake.messages[1][-1]['content'])
    def test_a_cut_answer_followed_by_a_whole_one_goes_on_and_still_executes_nothing_of_the_cut_one(self):
        self.fake.responses=[response(calls=[call('write_file',path='bad.txt',content='bad')],finish='length'),response('Written in parts instead.')]
        rid=self.o.start_chat('Linus','write');self.assertEqual(self.wait(rid)['status'],'completed');self.assertFalse((self.o.workspace/'bad.txt').exists())
    def test_unparsed_executes_nothing(self):
        self.fake.responses=[response(calls=[call('write_file',path='bad.txt',content='bad')],metadata={'unparsed_tool_call':True})]
        self.wait(self.o.start_chat('Linus','write'));self.assertFalse((self.o.workspace/'bad.txt').exists())
    def test_permission_denied(self):
        self.o.set_agent('Linus',tools=['read_file'])
        self.fake.responses=[response(calls=[call('write_file',path='bad.txt',content='bad')]),response('Cannot write.')]
        self.wait(self.o.start_chat('Linus','write'));self.assertFalse((self.o.workspace/'bad.txt').exists())
        self.assertTrue(any('not authorized' in h['text'] for h in self.o.agents['Linus']['history']))
    def test_paths_cannot_escape(self):
        for p in ['../oops','/tmp/oops','.office.json','folder/../oops']:
            with self.assertRaises(ValueError):self.o.path(p)
        (self.o.workspace/'link').symlink_to(Path(self.tmp.name).parent,target_is_directory=True)
        with self.assertRaises(ValueError):self.o.path('link/oops')
        (self.o.workspace/'state-link').symlink_to(self.o.workspace/'.office.json')
        with self.assertRaises(ValueError):self.o.path('state-link')
    def test_completion_queues_review_before_board_arrival_and_preserves_approval(self):
        self.fake.responses=[response(calls=[call('report_progress',status='ready',summary='Report complete.',next_step='Review the report.')])]
        t=self.o.create_task('Write report');self.o.tick();rid=next(iter(self.o.runs));self.wait(rid)
        self.assertEqual(t['state'],'review');self.assertEqual(self.o.bell,0)
        self.assertIs(self.o.next_review(),t)
        with self.assertRaises(ValueError):self.o.update_task(t['id'],{'state':'done'})
        for r in list(self.o.runs.values()):self.wait(r['id'])
        self.o._complete(self.o.agents['Riley'],{'kind':'review','task_id':t['id'],'verdict':{'verdict':'pass','summary':'Checked report','defects':[]}},'Verified')
        self.o.update_task(t['id'],{'state':'done'});self.assertEqual(t['state'],'done')
    def test_cancellation_does_not_get_overwritten(self):
        entered=threading.Event();release=threading.Event()
        def generate(*a,**k):entered.set();release.wait(2);return response(calls=[call('write_file',path='late.txt',content='late')])
        self.fake.generate=generate;t=self.o.create_task('Build');self.o.tick();self.assertTrue(entered.wait(1))
        self.o.update_task(t['id'],{'state':'cancelled','cancellation_reason':'Cancelled for regression test'});release.set();self.wait(next(iter(self.o.runs)))
        self.assertEqual(t['state'],'cancelled');self.assertFalse((self.o.workspace/'late.txt').exists())
    def test_dependencies_and_cycle(self):
        a=self.o.create_task('First');b=self.o.create_task('Second',dependencies=[a['id']]);
        with self.assertRaises(ValueError):self.o.update_task(a['id'],{'dependencies':[b['id']]})
        self.o.update_task(a['id'],{'state':'backlog'});self.o.tick();self.assertFalse(self.o.runs)
    def test_project_folders_and_restore(self):
        p=self.o.project.copy();self.o.create_task('Keep me');self.o.set_agent('Ada',role='Artist');self.o.new_project('Example')
        self.assertNotEqual(p['folder'],self.o.project['folder']);self.assertEqual(self.o.tasks,[])
        self.o.open_project(p['id']);self.assertEqual(self.o.tasks[0]['title'],'Keep me');self.assertEqual(self.o.agents['Ada']['role'],'Artist')
        self.assertNotIn('api_key',(self.o.workspace/'.office.json').read_text())
    def test_one_dm_reply_no_loop(self):
        t=self.o.create_task('Design',owner='Ada',state='backlog')
        self.o.send_dm('Theo','Ada','What do you think?',task_id=t['id']);self.o.tick();self.assertEqual(self.o.dms[0]['status'],'visiting');self.assertFalse(self.o.runs)
        for _ in range(100):
            self.o.tick(.2)
            if self.o.runs:break
        self.wait(next(iter(self.o.runs)))
        for _ in range(30):self.o.tick()
        self.assertEqual(len(self.o.dms),2);self.assertEqual(len(self.o.runs),1);self.assertEqual(self.o.tasks,[t])
    def test_restart_marks_interrupted(self):
        t=self.o.create_task('Incomplete');t['state']='ongoing';self.o.runs['r']={'status':'running'};self.o._save()
        other=Office(self.tmp.name,llm=Fake());self.assertEqual(other.tasks[0]['state'],'todo');self.assertIn('office restart',other.tasks[0]['restart_note']);self.assertEqual(other.runs['r']['status'],'interrupted');other.pool.shutdown()

    def test_inline_script_syntax(self):
        (self.o.workspace/'bad.html').write_text('<script>const = ;</script>')
        result=self.o.tools_for(self.o.agents['Linus'],{'kind':'chat'})['validate_files']()
        self.assertIn('FAIL bad.html',result)
    def test_note_is_posted_when_written_and_the_walk_adds_nothing(self):
        a=self.o.agents['Ada']; self.o.tools_for(a,{'kind':'chat'})['whiteboard_write']('Shared context')
        self.assertEqual([n['text'] for n in self.o.notes],['Shared context'])   # at once: it used to wait for the walk, which waits for an idle author
        for _ in range(100):self.o.tick(.1)
        self.assertEqual([n['text'] for n in self.o.notes],['Shared context'])   # the avatar still walks to the board; the note is not written twice
        self.assertEqual(a['state'],'idle'); self.assertEqual(a['pending_notes'],[])
    def test_meeting_is_two_real_turns(self):
        t=self.o.create_task('Design',owner='Ada',state='backlog')
        a=self.o.agents['Theo'];self.o.tools_for(a,{'kind':'chat'})['go_talk_to']('Ada','Discuss the design',task_id=t['id'])
        deadline=time.monotonic()+3
        while time.monotonic()<deadline and self.o.meetings:
            self.o.tick(.3);time.sleep(.005)
        self.assertEqual(self.o.meetings,[])
        self.assertEqual({r['agent'] for r in self.o.runs.values()},{'Theo','Ada'})
        self.assertEqual(len(self.fake.messages),2)
    def test_sandbox_stamp_and_command(self):
        result=json.loads(self.o.tools_for(self.o.agents['Linus'],{'kind':'chat'})['execute_command']('printf office-sandbox'))
        # The host either enforces a sandbox or refuses; it must never silently run unsandboxed.
        if result.get('success'):
            self.assertIn('office-sandbox',json.dumps(result));self.assertIn('sandbox',result)
            self.assertNotEqual(result['sandbox'].get('kind'),'unsandboxed')
        else:self.assertTrue(result.get('error') or result.get('output') or result.get('message'))

    def test_written_revision_feedback_starts_implementation_without_required_meeting(self):
        self.fake.responses=[response(calls=[call('report_progress',status='ready',summary='Revision implemented.',next_step='Review the revision.')]),response(calls=[call('finish_review',verdict='pass',summary='Documentation checked')]),response('Reviewed')]
        t=self.o.create_task('Revise the game',state='backlog');t['state']='review'
        self.o.request_changes(t['id'],'Add pickup particles')
        self.assertEqual(t['revisions'][0]['feedback'],'Add pickup particles')
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            self.o.tick(.3);time.sleep(.005)
            if t['revisions'][0]['status']=='ready':break
        self.assertEqual(t['revisions'][0]['status'],'ready')
        self.assertEqual(len(t['revisions'][0]['discussion']),0)
        kinds=[r['kind'] for r in self.o.runs.values()]
        self.assertEqual(kinds[:2],['task','review'])
        # Theo may react to the completed revision with a delivery audit before
        # the test thread observes ready; it does not change the required order.
        self.assertTrue(all(kind=='audit' for kind in kinds[2:]))
        stages=[x['stage'] for x in t['revisions'][0]['timeline']]
        self.assertIn('implementing',stages);self.assertIn('reviewing',stages)
        implementation=next(m for m in self.fake.messages if m and m[-1]['role']=='user' and '\n\nTASK:' in m[-1]['content'])   # after the PROJECT STATUS (0330)
        self.assertIn('Add pickup particles',str(implementation));self.assertIn('discussion',str(implementation))
    def test_blank_feedback_rejected(self):
        t=self.o.create_task('Task',state='backlog');t['state']='review'
        with self.assertRaises(ValueError):self.o.request_changes(t['id'],'  ')
        self.assertEqual(t['state'],'review')
    def test_feedback_restores(self):
        t=self.o.create_task('Task',state='backlog');t['state']='review';self.o.request_changes(t['id'],'Actual request')
        other=Office(self.tmp.name,llm=Fake());self.assertEqual(other.tasks[0]['revisions'][0]['feedback'],'Actual request');other.pool.shutdown()

if __name__=='__main__':unittest.main()

class OrchestrationModelTests(unittest.TestCase):
    def test_legacy_manager_receives_tool_and_executes_replan(self):
        with tempfile.TemporaryDirectory() as root:
            class Model:
                def __init__(self): self.names=[]
                def generate(self,*args,**kwargs):
                    self.names=[f.__name__ for f in kwargs['tools']]
                    return response(calls=[call('resolve_stall',action='replan',rationale='Dependency cancelled',replacement='Produce equivalent input',replacement_ids=[2])])
            model=Model(); office=Office(root,llm=model);office.new_project('Stall')
            old=office.create_task('Old',state='backlog');old['state']='cancelled'
            office.create_task('Replacement',state='backlog')
            task=office.create_task('Build',state='todo');task['dependencies']=[old['id']]
            office.agents['Theo']['tools']=['project_info']
            office.recover_orchestration();office.pool.shutdown(wait=True)
            run=next(r for r in office.runs.values() if r['kind']=='orchestration')
            self.assertIn('resolve_stall',model.names)
            self.assertEqual(run['status'],'completed');self.assertEqual(task['dependencies'],[2])
            self.assertEqual(task['orchestration_recovery']['status'],'dispatched')

class TracePairTests(unittest.TestCase):
    def test_tool_request_and_result_share_call_id(self):
        with tempfile.TemporaryDirectory() as root:
            fake=Fake(response(calls=[{'name':'project_info','arguments':{},'call_id':'wire-id-42'}]),response('Done'))
            office=Office(root,llm=fake);office.new_project('Trace')
            rid=office.start_chat('Theo','Inspect');office.pool.shutdown(wait=True)
            trace=office.runs[rid]['trace']
            request=next(x for x in trace if x['kind']=='tool_call');result=next(x for x in trace if x['kind']=='tool_result')
            self.assertEqual(request['tool_call_id'],'wire-id-42');self.assertEqual(result['tool_call_id'],'wire-id-42')

class StructuredToolHistoryTests(unittest.TestCase):
    def test_tool_history_pairs_success_invalid_and_unauthorized_calls(self):
        with tempfile.TemporaryDirectory() as root:
            calls=[{'name':'project_info','arguments':{},'call_id':'success'},
                   {'name':'execute_command','arguments':{'command':'echo denied'},'call_id':'denied'},
                   {'name':'project_info','arguments':'{bad json','call_id':'invalid'}]
            fake=Fake(response(calls=calls),response('Done'))
            office=Office(root,llm=fake);office.new_project('Trace')
            rid=office.start_chat('Theo','Inspect');office.pool.shutdown(wait=True)
            history=[h for h in office.agents['Theo']['history'] if h['kind']=='tool']
            self.assertEqual(len(history),6)
            for i,cid in enumerate(('success','denied','invalid')):
                request,result=history[2*i:2*i+2]
                self.assertEqual((request['run_id'],request['tool_call_id'],request['tool_kind']),(rid,cid,'tool_call'))
                self.assertEqual((result['run_id'],result['tool_call_id'],result['tool_kind']),(rid,cid,'tool_result'))
                self.assertEqual(request['name'],result['name'])
                self.assertIn('arguments',request);self.assertIn('result',result)
            self.assertTrue(history[3]['result'].startswith('ERROR:'))
            self.assertTrue(history[5]['result'].startswith('ERROR:'))
            self.assertEqual(history[4]['arguments'],'{bad json')
            saved=json.loads((office.workspace/'.office.json').read_text())
            self.assertEqual([h['tool_call_id'] for h in saved['agents']['Theo']['history'] if h['kind']=='tool'],['success','success','denied','denied','invalid','invalid'])
            self.assertEqual(len([e for e in office.events if e['kind']=='tool']),6)
