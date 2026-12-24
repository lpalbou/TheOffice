"""Regression cases reproduced by the independent adversarial state review."""
import copy
import tempfile
import unittest
import json
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from theoffice.engine import Office
from theoffice.workfiles import iter_working_files

class TransitionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.o=Office(self.tmp.name,llm=object());self.addCleanup(self.o.pool.shutdown)
        self.o.new_project('Transitions');self.o.path('index.html').write_text('<h1>Build one</h1>')

    def task(self,title='Game',**values):
        t=self.o.create_task(title,state='backlog');t.update(state='review',preview='index.html');t.update(values)
        self.pass_review(t);return t

    def pass_review(self,t):
        self.o._complete(self.o.agents['Riley'],{'kind':'review','task_id':t['id'],'verdict':{'verdict':'pass','summary':'Verified','defects':[]}},'Verified')

    def test_all_unready_review_states_reject_acceptance_and_presentation(self):
        t=self.task()
        for status in ('pending','running','failed','blocked','changes_requested','source review only'):
            with self.subTest(status=status):
                t['review']={'status':status}
                with self.assertRaises(ValueError):self.o.update_task(t['id'],{'state':'done'})
                with self.assertRaises(ValueError):self.o.prepare_presentation(t['id'])
                self.assertEqual(t['state'],'review')
        self.pass_review(t);t['team_hold']='Open issue'
        self.assertEqual(self.o.customer_status(t)['action'],'none')
        with self.assertRaises(ValueError):self.o.update_task(t['id'],{'state':'done'})

    def test_architect_retest_clears_hold_and_its_own_terminal_run_remains_valid(self):
        t=self.task();t.update(review={'status':'blocked'},team_hold='Missing coverage')
        self.o.escalate_review(t,'Need checks');e=self.o.task(t['escalation_task'])
        run={'kind':'peer_review','task_id':e['id'],'task_version':e['version'],'cancel':False}
        self.o.tools_for(self.o.agents['Mara'],run)['resolve_review']('retest','Use assertions','Check score changes')
        self.o._guard(self.o.agents['Mara'],run)
        self.o._complete(self.o.agents['Mara'],run,'Retest planned')
        self.assertEqual(e['state'],'done');self.assertNotIn('team_hold',t)
        self.assertEqual(t['review']['status'],'pending')
        self.pass_review(t);self.assertEqual(self.o.customer_status(t)['action'],'decide')
        self.assertNotIn('team_hold',t)

    def test_stale_architect_cannot_override_revised_parent(self):
        t=self.task();t['review']={'status':'blocked'};self.o.escalate_review(t,'First gap')
        e=self.o.task(t['escalation_task']);self.o.request_changes(t['id'],'New direction')
        self.o.update_task(t['id'],{'state':'review'});self.pass_review(t)
        with self.assertRaises(ValueError):self.o.tools_for(self.o.agents['Mara'],{'kind':'peer_review','task_id':e['id']})['resolve_review']('hold','Old finding','Old instructions')
        self.assertEqual(t['review']['verdict'],'pass');self.assertEqual(e['state'],'cancelled')

    def test_brief_edits_invalidate_pending_run_and_qa(self):
        t=self.task();run={'cancel':False,'task_id':t['id'],'task_version':t['version']}
        self.o.update_task(t['id'],{'context':'A different acceptance criterion'})
        with self.assertRaises(InterruptedError):self.o._guard(self.o.agents['Riley'],run)
        self.assertEqual(t['review']['status'],'pending')

    def test_file_change_invalidates_pass_and_frozen_presentation(self):
        t=self.task();shown=self.o.prepare_presentation(t['id']);self.o.path('index.html').write_text('<h1>Untested build</h1>')
        with self.assertRaises(ValueError):self.o.prepare_presentation(t['id'])
        with self.assertRaises(ValueError):self.o.update_task(t['id'],{'state':'done','presentation_id':shown['id']})
        self.assertEqual(t['review']['status'],'pending');self.assertNotIn('presentation',t)
        self.pass_review(t);latest=self.o.prepare_presentation(t['id']);self.o.update_task(t['id'],{'state':'done','presentation_id':latest['id']})
        self.assertEqual(self.o.project['deliveries'][-1]['preview'],latest['preview'])

    def test_files_changed_during_qa_cannot_pass(self):
        t=self.task();run={'kind':'review','task_id':t['id'],'source_files':self.o.source_manifest()}
        self.o.path('index.html').write_text('Replacement during QA')
        with self.assertRaises(InterruptedError):self.o.tools_for(self.o.agents['Riley'],run)['finish_review']('pass','Verified')
        self.assertNotIn('verdict',run)

    def test_concurrent_external_write_during_acceptance_copy_is_not_accepted(self):
        t=self.task()
        def concurrent_write(root,**kwargs):
            # The file changes after it was listed for the snapshot and before its bytes are copied.
            for rel,p in iter_working_files(root,**kwargs):
                if rel=='index.html' and any(self.o.workspace.glob('.delivery-*')):p.write_text('External write during snapshot')
                yield rel,p
        with patch('theoffice.engine.iter_working_files',side_effect=concurrent_write):
            with self.assertRaisesRegex(ValueError,'Files changed while saving'):self.o.update_task(t['id'],{'state':'done'})
        self.assertEqual(t['state'],'review');self.assertNotIn('delivery_id',t)
        self.o.refresh_review_sources();self.assertEqual(t['review']['status'],'pending')

    def test_superseded_dependency_tracks_replacement_and_its_reopening(self):
        old=self.task('Old');old.update(review={'status':'blocked'},team_hold='Old gap')
        dependent=self.o.create_task('Needs game',state='backlog',dependencies=[old['id']])
        new=self.task('New',design_contract={'task_id':99});self.o.update_task(new['id'],{'state':'done'})
        self.assertTrue(self.o.dependency_ready(self.o.task(dependent['dependencies'][0])))
        self.o.update_task(new['id'],{'state':'backlog'})
        self.assertFalse(self.o.dependency_ready(old))

    def test_failed_design_handoff_is_transactional_on_disk_and_in_memory(self):
        game=self.task();design=self.task('Design',owner='Ada',deliverable_type='document',audience='customer')
        design['preview']='missing.html';self.pass_review(design)
        before=copy.deepcopy(self.o.tasks);self.o._save()
        with self.assertRaises(ValueError):self.o.update_task(design['id'],{'state':'done'})
        self.assertEqual(before,self.o.tasks)
        self.o.open_project(self.o.project['id']);self.assertEqual(self.o.task(game['id'])['state'],'review');self.assertEqual(self.o.task(design['id'])['state'],'review')

    def test_missing_design_after_nested_mutation_rolls_back_graph(self):
        game=self.task();design=self.task('Design',owner='Ada',deliverable_type='document',audience='customer')
        before=copy.deepcopy(self.o.tasks)
        with patch.object(self.o,'attach_design_contract',side_effect=OSError('Disk failure')):
            with self.assertRaises(OSError):self.o.update_task(design['id'],{'state':'done'})
        self.assertEqual(before,self.o.tasks)

    def test_failed_design_copy_can_be_retried(self):
        self.o.path('design').mkdir();self.o.path('design/proposal.html').write_text('Design')
        design=self.task('Design',owner='Ada',deliverable_type='document',audience='customer',preview='design/proposal.html')
        with patch('theoffice.engine.shutil.copystat',side_effect=OSError('Disk full')):  # fails mid-copy, after bytes were written
            with self.assertRaises(OSError):self.o.update_task(design['id'],{'state':'done'})
        self.assertEqual(design['state'],'review')
        self.assertFalse(list(self.o.workspace.glob('.design-*')))
        self.o.update_task(design['id'],{'state':'done'})
        target=self.o.task(design['implementation_task'])
        self.assertEqual(self.o.path(target['design_contract']['preview']).read_text(),'Design')

    def test_latest_acceptance_order_survives_restart_and_revocation(self):
        a=self.task('A');b=self.task('B');self.o.update_task(b['id'],{'state':'done'});second=b['delivery_id']
        self.o.update_task(a['id'],{'state':'done'});latest=a['delivery_id']
        self.o.open_project(self.o.project['id']);self.assertEqual(self.o.project['delivery_id'],latest)
        self.o.update_task(a['id'],{'state':'cancelled','cancellation_reason':'Withdraw this acceptance'})
        self.assertEqual(self.o.project['delivery_id'],second);self.assertNotIn('delivery_id',self.o.task(a['id']))
        self.assertEqual(len(self.o.project['deliveries']),2)

    def test_reapproval_creates_new_immutable_delivery(self):
        t=self.task();self.o.update_task(t['id'],{'state':'done'});old=self.o.project['deliveries'][-1]
        self.o.update_task(t['id'],{'state':'backlog'});self.assertIsNone(self.o.project['delivery_id'])
        self.o.path('index.html').write_text('Build two');self.o.update_task(t['id'],{'state':'review'});self.pass_review(t)
        self.o.update_task(t['id'],{'state':'done'});new=self.o.project['deliveries'][-1]
        self.assertNotEqual(old['id'],new['id']);self.assertEqual(self.o.path(old['preview']).read_text(),'<h1>Build one</h1>')

    def test_interrupted_qa_runs_again_after_a_restart_without_architect_dispatch(self):
        t=self.task();t['review']={'status':'running'};self.o.runs['qa']={'status':'running','task_id':t['id'],'kind':'review','agent':'Riley'};self.o._save()
        self.o.open_project(self.o.project['id']);self.assertEqual(len(self.o.tasks),1)
        self.assertEqual(self.o.task(t['id'])['review']['status'],'pending');self.assertFalse(self.o.task(t['id']).get('resume_required'))   # a restart is not a failure: QA simply runs again
        self.assertNotIn('orchestration_recovery',self.o.task(t['id']))

    def test_customer_design_waits_for_acceptance_but_internal_inputs_can_proceed(self):
        design=self.task('Design',owner='Ada',deliverable_type='document',audience='customer')
        self.assertFalse(self.o.dependency_ready(design))
        internal=self.task('Research',owner='Mara',deliverable_type='document',audience='internal')
        self.assertTrue(self.o.dependency_ready(internal))

    def test_idempotent_metadata_save_and_no_ownerless_ongoing_state(self):
        t=self.task();self.o.update_task(t['id'],{'state':'done'});key=t['delivery_id']
        self.o.update_task(t['id'],{'state':'done','title':t['title']});self.assertEqual(t['delivery_id'],key)
        queued=self.o.create_task('Queued',state='backlog')
        with self.assertRaises(ValueError):self.o.update_task(queued['id'],{'state':'ongoing'})

    def test_new_customer_revision_has_fresh_bounded_repair_budget(self):
        t=self.task();t['revisions']=[{'author':'Riley','epoch':0,'status':'stopped'},{'author':'Riley','epoch':0,'status':'stopped'}]
        self.o.request_changes(t['id'],'A new requested feature');t['state']='review'
        self.o._complete(self.o.agents['Riley'],{'kind':'review','task_id':t['id'],'verdict':{'verdict':'changes_requested','summary':'New failure','defects':['Reproducible new failure']}},'Reproduced')
        self.assertEqual(t['state'],'todo');self.assertEqual(t['revisions'][-1]['epoch'],1)

    def test_failed_commit_rolls_back_memory_and_disk(self):
        t=self.task();self.o._save();before=(self.o.workspace/'.office.json').read_text()
        with patch('theoffice.engine.atomic_json',side_effect=OSError('Disk full')):
            with self.assertRaises(OSError):self.o.update_task(t['id'],{'state':'done'})
        self.assertEqual(t['state'],'review');self.assertNotIn('delivery_id',t)
        self.assertEqual((self.o.workspace/'.office.json').read_text(),before)

    def test_archived_preview_is_rejected_before_a_broken_snapshot_is_created(self):
        t=self.task();self.o.update_task(t['id'],{'state':'done'})
        saved=self.o.project['deliveries'][-1]['preview'];next_task=self.task('Next')
        with self.assertRaises(ValueError):self.o.tools_for(self.o.agents['Linus'],{'kind':'task','task_id':next_task['id']})['publish_preview'](saved,'Test saved copy')
        next_task['preview']=saved
        with self.assertRaises(ValueError):self.o.snapshot_build(next_task)

    def test_contract_migration_keeps_interrupted_qa_pending_with_the_design_attached(self):
        self.o.path('design').mkdir();self.o.path('design/mock.html').write_text('Visual reference')
        game=self.task();design=self.task('Design',owner='Ada',deliverable_type='document',audience='customer',preview='design/mock.html')
        design.update(state='done',implementation_task=game['id']);game['review']={'status':'running'};self.o._save()
        self.o.open_project(self.o.project['id']);game=self.o.task(game['id'])
        self.assertFalse(game.get('resume_required'));self.assertEqual(game['review']['status'],'pending')   # QA runs again, now against the attached design
        self.assertIn('design_contract',game)

    def test_concurrent_source_change_queues_fresh_qa_but_user_stop_does_not(self):
        for explicit_stop in (False,True):
            with self.subTest(explicit_stop=explicit_stop):
                entered=threading.Event();release=threading.Event()
                class Model:
                    def generate(self,*args,**kwargs):
                        entered.set();release.wait(3)
                        return SimpleNamespace(content='',tool_calls=[{'name':'finish_review','arguments':{'verdict':'pass','summary':'Passed'},'call_id':'finish'}],finish_reason='stop',metadata={})
                self.o.injected_llm=Model();t=self.task();t['review']={'status':'running'}
                run=self.o._start(self.o.agents['Riley'],'Review','review',t['id']);self.assertTrue(entered.wait(2))
                if explicit_stop:self.o.stop(run['id'])
                else:self.o.path('index.html').write_text('Updated while reviewer was waiting')
                release.set();deadline=time.monotonic()+3
                while self.o.agents['Riley']['busy'] and time.monotonic()<deadline:time.sleep(.005)
                self.assertFalse(self.o.agents['Riley']['busy'])
                self.assertEqual(t['review']['status'],'failed' if explicit_stop else 'pending')

    def test_source_change_retries_are_bounded_and_assign_actual_recovery(self):
        t=self.task()
        for _ in range(3):self.o.retry_changed_review(t)
        self.assertEqual(t['review']['status'],'blocked')
        escalation=self.o.task(t['escalation_task']);self.assertEqual(escalation['state'],'todo');self.assertEqual(escalation['owner'],'Mara')

    def test_cross_project_api_actions_and_downloads_are_rejected(self):
        from functools import partial
        from http.server import ThreadingHTTPServer
        from urllib.request import Request,urlopen
        from urllib.error import HTTPError
        from theoffice.server import Handler
        original=self.o.project['id'];self.o.new_project('Other');t=self.task()
        class TestHandler(Handler):
            office=self.o
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(TestHandler,directory=str(self.o.root)))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base=f'http://127.0.0.1:{server.server_port}'
            request=Request(base+'/api/task',data=json.dumps({'project_id':original,'id':t['id'],'state':'done'}).encode(),headers={'Content-Type':'application/json'})
            with self.assertRaises(HTTPError):urlopen(request)
            self.assertEqual(t['state'],'review')
            with self.assertRaises(HTTPError):urlopen(base+'/api/archive?project_id='+original)
        finally:server.shutdown();server.server_close();thread.join()
