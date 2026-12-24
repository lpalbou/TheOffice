"""A task acceptance is not final project acceptance; final scope is explicit and guarded."""
import tempfile
import unittest
from theoffice.engine import Office
class DeliveryScope(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.o=Office(self.tmp.name,llm=object());self.o.new_project('Scope')
        self.o.path('index.html').write_text('<h1>Application</h1>')
    def tearDown(self):self.o.preview_sites.shutdown();self.o.pool.shutdown();self.tmp.cleanup()
    def result(self,scope='task'):
        t=self.o.create_task('Integrated application' if scope=='final' else 'A smoke repair',delivery_scope=scope,created_by='Theo',acceptance_criteria=['The complete user workflow works.'] if scope=='final' else [])
        t.update(state='review',preview='index.html',review=dict(status='complete',verdict='pass',source_files=self.o.source_manifest()))
        return t
    def test_intermediate_acceptance_saves_task_scope_and_no_final_celebration(self):
        t=self.result();self.o.update_task(t['id'],{'state':'done'});d=self.o.project['deliveries'][0]
        self.assertEqual(d['delivery_scope'],'task');self.assertEqual(d['task_title'],t['title']);self.assertNotIn('celebration',self.o.project)
        self.assertNotEqual(self.o.projects()[0]['status'],'delivered')
    def test_final_proposal_requires_criteria(self):
        with self.assertRaisesRegex(ValueError,'product acceptance criteria'):self.o.create_task('Final',delivery_scope='final')
        with self.assertRaisesRegex(ValueError,'customer application'):self.o.create_task('Final',delivery_scope='final',deliverable_type='document',acceptance_criteria=['Done'])
    def test_final_blocks_on_open_work_and_qa_gaps_then_accepts(self):
        t=self.result('final');other=self.o.create_task('Still missing the TUI',audience='internal')
        with self.assertRaisesRegex(ValueError,'Open project work'):self.o.prepare_presentation(t['id'])
        with self.assertRaisesRegex(ValueError,'Open project work'):self.o.update_task(t['id'],{'state':'done'})
        self.assertEqual(t['state'],'review');self.assertEqual(self.o.customer_status(t)['action'],'none')
        other['state']='done';t['review']['coverage_gaps']=['Real model untested.']
        with self.assertRaisesRegex(ValueError,'verification gaps'):self.o.prepare_presentation(t['id'])
        t['review']['coverage_gaps']=[];shown=self.o.prepare_presentation(t['id']);self.assertEqual(shown['delivery_scope'],'final')
        self.o.update_task(t['id'],{'state':'done','presentation_id':shown['id']})
        self.assertEqual(self.o.project['deliveries'][0]['delivery_scope'],'final');self.assertIn('celebration',self.o.project)
    def test_a_mock_smoke_or_probe_cannot_be_the_final_solution(self):
        t=self.result('final');t['preview']=''
        for command,instructions in [('python3 -m unittest discover',''),('python3 probes/provider_source_evidence.py',''),('python3 -m coreharness --mock',''),('python3 -m coreharness --print "Reply with exactly: PONG"','Mock-fallback proof')]:
            t['program']=dict(command=command,instructions=instructions)
            with self.assertRaisesRegex(ValueError,'test, probe or mock demonstration'):self.o.require_final_delivery_ready(t)

    def test_only_manager_can_create_a_team_final_proposal(self):
        with self.assertRaisesRegex(ValueError,'Theo explicitly proposes'):self.o.create_team_task(dict(kind='task'),'Linus','Final','Linus',delivery_scope='final',acceptance_criteria=['Works'])
        t=self.o.create_team_task(dict(kind='task'),'Theo','Final','Linus',delivery_scope='final',acceptance_criteria=['Works'])
        self.assertEqual(t['delivery_scope'],'final')
        from theoffice.context_packets import task_packet
        self.assertEqual(task_packet(t,brief=True)['delivery_scope'],'final')
    def test_meeting_actions_are_proposals_not_customer_deliverables(self):
        t=self.o.create_task('Plan',owner='Theo',deliverable_type='document')
        self.o._talk_outcome(dict(a='Theo',b='Mara',task_id=t['id'],discussion=[dict(text='ACTION: Linus: repair the mock smoke check')]))
        self.assertEqual(len(self.o.tasks),1)
        proposal=self.o.delivery_dashboard()['pending_actions'][0]
        self.assertEqual((proposal['owner'],proposal['task_id'],proposal['status']),('Linus',t['id'],'pending'))
if __name__=='__main__':unittest.main()
