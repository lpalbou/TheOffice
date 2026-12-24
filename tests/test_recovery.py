import tempfile
import unittest
from theoffice.engine import Office
try:
    from tests.test_project_info_paging import collect
except ModuleNotFoundError:
    from test_project_info_paging import collect

class RecoveryTests(unittest.TestCase):
    def test_latest_delivery_recovers_once_without_customer(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object())
            office.new_project('Recovery','Test')
            old=office.create_task('Old',owner='Linus',state='backlog')
            new=office.create_task('Current',owner='Linus',state='backlog')
            for task in (old,new):task.update(state='review',preview='index.html',team_hold='Missing test coverage')
            office.recover_verification()
            self.assertEqual(old['state'],'review')
            self.assertEqual(new['state'],'review')
            self.assertEqual(new['verification_recovery']['status'],'meeting')
            meeting=office.meetings[0]; self.assertEqual(meeting['kind'],'verification_recovery')
            meeting['status']='first'; office._complete(office.agents['Theo'],{'kind':'meeting','meeting':meeting},'Implement reproducible checks')
            meeting['status']='second'; office._complete(office.agents['Linus'],{'kind':'meeting','meeting':meeting},'Independently verify')
            self.assertEqual(new['state'],'todo')
            self.assertEqual(new['verification_recovery']['status'],'dispatched')
            self.assertEqual(new['revisions'][-1]['status'],'queued_implementation')
            new.update(state='review',team_hold='Still unresolved')
            office.recover_verification()
            self.assertEqual(len(new['revisions']),1)
            self.assertEqual(len(office.meetings),1)

    def test_turn_limit_persists_and_is_snapshotted(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object())
            self.assertEqual(office.run_config()['turn_limit'],50)
            office.configure({'turn_limit':75})
            captured=office.run_config()
            office.configure({'turn_limit':20})
            self.assertEqual(captured['turn_limit'],75)
            self.assertEqual(Office(root,llm=object()).public_config()['turn_limit'],20)
            for invalid in (0,1001,True,2.5,'50'):
                with self.assertRaises(ValueError):office.configure({'turn_limit':invalid})

    def test_design_contract_preserves_reference_and_blocks_gameplay_only_pass(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Design','Test')
            folder=office.workspace/'design';folder.mkdir();(folder/'mock.html').write_text('<h1>Approved</h1>')
            design=office.create_task('Design',owner='Ada',state='backlog',deliverable_type='document');design.update(preview='design/mock.html',solution='Shaped invaders, trails, impact bursts')
            game=office.create_task('Game',state='backlog');office.attach_design_contract(design,game)
            (folder/'mock.html').write_text('Changed later')
            self.assertEqual(office.path(game['design_contract']['preview']).read_text(),'<h1>Approved</h1>')
            run={'browser_checks':[{'target':'implementation','passed':True,'screenshot':'game.png'}]}
            with self.assertRaises(ValueError):office.require_design_comparison(game,run,'Gameplay passes')
            run['browser_checks'].append({'target':'approved_design','passed':True,'screenshot':'design.png'})
            with self.assertRaises(ValueError):office.require_design_comparison(game,run,'')
            office.require_design_comparison(game,run,'Compared layout, invader silhouettes, typography, color palette, trails and impacts against the accepted reference; no remaining deviations.')

    def test_recovery_never_dispatches_stale_meeting_or_stopped_work(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object()); office.new_project('Recovery')
            office.path('index.html').write_text('v1')
            task=office.create_task('Game',state='backlog');task.update(state='review',preview='index.html',team_hold='QA gap',resume_required=True)
            office.runs['stopped']={'id':'stopped','task_id':task['id'],'status':'stopped','cancel':True}
            office.recover_verification();self.assertFalse(office.meetings)
            office.runs.clear();office.recover_verification(); meeting=office.meetings[0]
            meeting['status']='first'; office._complete(office.agents['Linus'],{'kind':'meeting','meeting':meeting},'First')
            office.path('index.html').write_text('v2')
            meeting['status']='second'; office._complete(office.agents['Riley'],{'kind':'meeting','meeting':meeting},'Second')
            self.assertEqual(task['state'],'review');self.assertEqual(task['verification_recovery']['status'],'failed')
            office.recover_verification();self.assertEqual(len(office.meetings),1)
            office.pool.shutdown()

    def test_route_around_table_and_reciprocal_dm(self):
        import math
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Room')
            a=office.agents['Linus'];a.update(x=-2,z=.3)
            office._walk(a,(2,.3)); points=[(-2,.3),a['target']]+a['waypoints']
            for p,q in zip(points,points[1:]):
                dx=q[0]-p[0];dz=q[1]-p[1];u=max(0,min(1,-(p[0]*dx+(p[1]-.3)*dz)/(dx*dx+dz*dz)))
                self.assertGreaterEqual(math.hypot(p[0]+u*dx,p[1]-.3+u*dz),1.4)
            office.dms.append(dict(id='d',sender='Theo',recipient='Ada',status='reading'))
            agents={a['name']:a for a in office.snapshot()['agents']}
            self.assertEqual(agents['Theo']['partner'],'Ada');self.assertEqual(agents['Ada']['partner'],'Theo')
            office.pool.shutdown()

    def test_escalation_does_not_shadow_held_application(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Recovery')
            task=office.create_task('Application',state='backlog');task.update(state='review',preview='index.html',team_hold='QA gap')
            follow=office.create_task('Escalation',owner='Mara',state='backlog');follow.update(preview='index.html',peer_review=True,escalation_for=task['id'])
            office.recover_verification()
            self.assertEqual(task['verification_recovery']['status'],'meeting')
            self.assertEqual(office.meetings[0]['task_id'],task['id'])
            office.pool.shutdown()

    def test_stale_board_arrival_and_meeting_exclusivity(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Room')
            task=office.create_task('Game',state='backlog');a=office.agents['Linus']
            a.update(x=0,z=-5.7,target=[0,-5.7],after={'kind':'board','task_id':task['id'],'version':task['version']},bubble='')
            office.tick(.1);self.assertNotIn('Review',a['bubble']);self.assertNotEqual(a.get('pause_remaining'),1.8)
            office.meetings=[dict(a='Theo',b='Ada',status='arriving',topic='one'),dict(a='Mara',b='Riley',status='waiting',topic='two')]
            office.agents['Theo']['target']=[-1.6,.3]
            office.tick(.1);self.assertEqual(office.meetings[1]['status'],'waiting')
            office.pool.shutdown()

    def test_legacy_position_exits_table_radially(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Room')
            a=office.agents['Linus'];a.update(x=0,z=.3);office._walk(a,(3,.3))
            self.assertAlmostEqual(a['target'][0],1.45);self.assertAlmostEqual(a['target'][1],.3)
            office.pool.shutdown()

    def test_manager_recovers_failed_owner_and_qa_once(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Stall')
            task=office.create_task('Build',state='backlog')
            office.runs['failed']={'id':'failed','task_id':task['id'],'kind':'task','status':'failed','error':'provider timeout','cancel':False}
            starts=[]
            def start(a,prompt,kind,task_id=None,extra=None):
                run={'id':'manager','kind':kind,'task_id':task_id,'task_version':task['version'],'cancel':False};starts.append(run);return run
            office._start=start;office.recover_orchestration();self.assertEqual(len(starts),1)
            office.resolve_stall(starts[-1],'retry','Transient provider failure')
            self.assertEqual(task['state'],'todo');self.assertEqual(task['orchestration_recovery']['status'],'dispatched')
            task.update(state='backlog');office.recover_orchestration();self.assertEqual(len(starts),1)
            task.update(state='review',review={'status':'failed'});task['version']+=1
            office.runs['qa']={'id':'qa','task_id':task['id'],'kind':'review','status':'failed','error':'browser unavailable','cancel':False}
            office.recover_orchestration();self.assertEqual(len(starts),2)
            office.resolve_stall(starts[-1],'retest','Recheck after browser recovery')
            self.assertEqual(task['review']['status'],'pending')
            office.pool.shutdown()

    def test_manager_replans_only_missing_or_cancelled_dependencies(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Dependencies')
            cancelled=office.create_task('Cancelled',state='backlog');cancelled['state']='cancelled'
            replacement=office.create_task('Replacement',state='backlog')
            waiting=office.create_task('Waiting',state='todo');waiting['dependencies']=[cancelled['id']]
            starts=[]
            office._start=lambda a,prompt,kind,task_id=None,extra=None: starts.append({'kind':kind,'task_id':task_id,'task_version':waiting['version'],'cancel':False})
            office.recover_orchestration();self.assertEqual(waiting['orchestration_recovery']['reason'],'dependency')
            with self.assertRaises(ValueError): office.resolve_stall(starts[-1],'replan','Need a plan')
            office.resolve_stall(starts[-1],'replan','Dependency unavailable','Produce equivalent inputs with the assigned owner.',[replacement['id']])
            self.assertEqual(waiting['dependencies'],[replacement['id']]);self.assertIn('equivalent inputs',waiting['context'])
            self.assertEqual(cancelled['state'],'cancelled');office.pool.shutdown()

    def test_manager_guards_stops_sources_and_kickoff_duplicates(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Kickoff','Brief')
            task=office.create_task('Already created',state='backlog')
            office.runs['kick']={'id':'kick','kind':'chat','status':'failed','cancel':False,'error':'timeout'};office.project['kickoff_run_id']='kick'
            starts=[]
            office._start=lambda a,prompt,kind,task_id=None,extra=None: starts.append({'kind':kind,'task_id':task_id,'cancel':False})
            office.recover_orchestration();self.assertEqual(len(starts),1)
            with self.assertRaises(ValueError):office.resolve_stall(starts[-1],'retry','retry')
            office.resolve_stall(starts[-1],'hold','Existing work requires inspection.')
            self.assertEqual(office.project['orchestration_recovery']['status'],'held')
            office.project.pop('orchestration_recovery');office.runs['kick']['cancel']=True
            office.recover_orchestration();self.assertEqual(len(starts),1)
            office.pool.shutdown()

    def test_replan_requires_equivalent_customer_design_approval(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Design')
            original=office.create_task('Design',owner='Ada',state='backlog',deliverable_type='document',audience='customer');original['state']='cancelled'
            wrong=office.create_task('Internal research',owner='Mara',state='backlog',deliverable_type='document',audience='internal')
            design=office.create_task('Replacement design',owner='Ada',state='backlog',deliverable_type='document',audience='customer')
            task=office.create_task('Build',state='todo');task['dependencies']=[original['id']]
            calls=[];office._start=lambda a,prompt,kind,task_id=None,extra=None: calls.append({'kind':kind,'task_id':task_id,'task_version':task['version'],'cancel':False})
            office.recover_orchestration()
            with self.assertRaises(ValueError):office.resolve_stall(calls[0],'replan','Replace','New input',[wrong['id']])
            office.resolve_stall(calls[0],'replan','Replace','New design',[design['id']])
            self.assertEqual(task['dependencies'],[design['id']]);self.assertFalse(office.dependency_ready(design))
            office.pool.shutdown()

    def test_manager_creates_idempotent_customer_design_replacement(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Recovery')
            old=office.create_task('Design',owner='Ada',state='backlog',deliverable_type='document',audience='customer');old['state']='cancelled'
            task=office.create_task('Build',state='todo');task['dependencies']=[old['id']]
            runs=[];office._start=lambda a,prompt,kind,task_id=None,extra=None: runs.append({'kind':kind,'task_id':task_id,'task_version':task['version'],'cancel':False})
            office.recover_orchestration();run=runs[0];create=office.tools_for(office.agents['Theo'],run)['create_replacement']
            result=create(old['id'],'Develop equivalent customer design options.')
            self.assertEqual(result,'Replacement task #3')
            self.assertEqual(create(old['id'],'Develop equivalent customer design options.'),'Existing replacement task #3')
            office.resolve_stall(run,'replan','Replaced design','Seek approval',[3])
            self.assertEqual(task['dependencies'],[3]);self.assertFalse(office.dependency_ready(office.task(3)))
            office.pool.shutdown()

    def test_replacement_preserves_upstream_and_replan_rejects_cycle(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Recovery')
            upstream=office.create_task('Approval',owner='Ada',state='backlog',deliverable_type='document',audience='customer')
            old=office.create_task('Old',state='backlog',dependencies=[upstream['id']]);old['state']='cancelled'
            task=office.create_task('Build',state='todo');task['dependencies']=[old['id']]
            runs=[];office._start=lambda a,prompt,kind,task_id=None,extra=None: runs.append({'kind':kind,'task_id':task_id,'task_version':task['version'],'cancel':False})
            office.recover_orchestration();run=runs[0]
            office.tools_for(office.agents['Theo'],run)['create_replacement'](old['id'],'Restore required input')
            replacement=office.task(4);self.assertEqual(replacement['dependencies'],[upstream['id']])
            replacement['dependencies'].append(task['id'])
            with self.assertRaisesRegex(ValueError,'cycle'): office.resolve_stall(run,'replan','Replace','Restore input',[replacement['id']])
            self.assertEqual(task['dependencies'],[old['id']]);office.pool.shutdown()

    def test_context_failed_manager_resumes_once_with_referenced_full_trace(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Room')
            task=office.create_task('Build',state='backlog');large='untouched complete argument '+('x'*200_000)
            office.runs['owner']={'id':'owner','agent':'Linus','kind':'task','task_id':task['id'],'task_version':task['version'],'status':'failed','error':'Context size has been exceeded.','trace':[{'kind':'tool_call','name':'write_file','arguments':{'content':large}}]}
            office.runs['manager']={'id':'manager','agent':'Theo','kind':'orchestration','task_id':task['id'],'task_version':task['version'],'status':'failed','cancel':False,'error':'request exceeds available context size'}
            task['orchestration_recovery']={'status':'failed','reason':'owner','task_version':task['version'],'error':'request exceeds available context size','attempts':1,'context_recovery_version':1}
            calls=[];office._start=lambda a,prompt,kind,task_id=None,extra=None:calls.append((prompt,kind,task_id))
            office.recover_orchestration()
            assert len(calls)==1 and large not in calls[0][0]
            assert 'project_info(run_id=' in calls[0][0] and 'owner' in calls[0][0]
            info=office.tools_for(office.agents['Theo'],{})['project_info']
            import json
            assert collect(info,run_id='owner',trace_index=0)['record']['arguments']['content']==large
            recovery=task['orchestration_recovery'];assert recovery['context_recovery_version']==2
            recovery.update(status='failed',error='request exceeds available context size',retryable=False)
            office.recover_orchestration();assert len(calls)==1
            office.pool.shutdown()

    def test_context_failed_manager_does_not_resume_user_stop(self):
        with tempfile.TemporaryDirectory() as root:
            office=Office(root,llm=object());office.new_project('Room')
            task=office.create_task('Build',state='backlog')
            office.runs['owner']={'id':'owner','kind':'task','task_id':task['id'],'task_version':0,'status':'failed','cancel':False,'error':'context size exceeded'}
            office.runs['manager']={'id':'manager','kind':'orchestration','task_id':task['id'],'task_version':0,'status':'stopped','cancel':True}
            task['orchestration_recovery']={'status':'failed','task_version':0,'error':'context size exceeded'}
            calls=[];office._start=lambda *args,**kwargs:calls.append(args)
            office.recover_orchestration();assert not calls
            office.pool.shutdown()

    def test_run_index_is_discoverable_without_embedding_large_records(self):
        with tempfile.TemporaryDirectory() as root:
            import json
            office=Office(root,llm=object());office.new_project('Room')
            large='complete record '+('x'*200_000)
            office.runs['old']={'id':'old','agent':'Linus','kind':'task','status':'failed','error':'context size','trace':[{'kind':'tool_call','name':'write_file','tool_call_id':'abc','arguments':{'content':large}},{'kind':'tool_result','name':'write_file','tool_call_id':'abc','text':'done'}]}
            info=office.tools_for(office.agents['Theo'],{})['project_info']
            listing=json.loads(info('old'))
            assert listing['trace_index']==[{'index':0,'kind':'tool_call','name':'write_file','tool_call_id':'abc'},{'index':1,'kind':'tool_result','name':'write_file','tool_call_id':'abc'}]
            assert large not in json.dumps(listing) and listing['full_run_available'] and 'trace' in listing['omitted_fields']
            assert collect(info,run_id='old',trace_index=0)['record']['arguments']['content']==large
            assert collect(info,run_id='old',include_trace=True)['trace'][0]['arguments']['content']==large
            with self.assertRaises(ValueError):info('old',True)
            office.pool.shutdown()
