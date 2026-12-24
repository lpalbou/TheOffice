import tempfile
import unittest
from theoffice.engine import Office

class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.office=Office(self.tmp.name,llm=object());self.office.new_project('Delivery')
        self.office.path('index.html').write_text('<h1>Approved sprites</h1>')

    def task(self,title='Game',**fields):
        t=self.office.create_task(title,state='backlog');t.update(state='review',preview='index.html');t.update(review={'status':'complete','verdict':'pass','source_files':self.office.source_manifest()},**{k:v for k,v in fields.items() if k!='review'});t.update({'review':fields['review']} if 'review' in fields else {});return t

    def test_acceptance_freezes_files_and_only_closes_related_obsolete_work(self):
        old=self.task('Old game',team_hold='Old gap',review={'status':'blocked'})
        unrelated=self.task('Separate app',team_hold='Still needs work');unrelated['preview']='other.html'
        game=self.task(design_contract={'task_id':88})
        followup=self.task('Architect followup',escalation_for=game['id']);followup['state']='backlog'
        other_followup=self.task('Other followup',escalation_for=unrelated['id'])
        self.office.update_task(game['id'],{'state':'done'})
        delivery=self.office.project['deliveries'][0]
        self.assertEqual(game['accepted_by'],'customer')
        self.assertEqual(old['state'],'cancelled');self.assertEqual(old['superseded_by'],game['id'])
        self.assertEqual(old['review']['status'],'blocked') # Historical evidence, not a fabricated QA pass.
        self.assertEqual(followup['state'],'cancelled')
        self.assertEqual(unrelated['state'],'review');self.assertEqual(other_followup['state'],'review')
        self.office.path('index.html').write_text('Later edits')
        self.assertEqual(self.office.path(delivery['preview']).read_text(),'<h1>Approved sprites</h1>')
        self.office.open_project(self.office.project['id'])
        self.assertEqual(len(self.office.project['deliveries']),1)
        self.assertEqual(self.office.path(delivery['preview']).read_text(),'<h1>Approved sprites</h1>')

    def test_legacy_approval_reconciles_before_escalation_is_scheduled(self):
        old=self.task('Legacy',team_hold='Stale',review={'status':'blocked'})
        game=self.task(design_contract={'task_id':88});game['state']='done'
        followup=self.task(escalation_for=game['id']);followup['state']='backlog'
        self.office._save();self.office.open_project(self.office.project['id'])
        self.assertEqual(self.office.task(old['id'])['state'],'cancelled')
        self.assertEqual(self.office.task(followup['id'])['state'],'cancelled')
        self.assertTrue(self.office.project['deliveries'][0]['recovered'])
        self.assertEqual(len(self.office.tasks),3)

    def test_missing_preview_does_not_accept(self):
        game=self.task();game['preview']='missing.html'
        with self.assertRaises(ValueError):self.office.update_task(game['id'],{'state':'done'})
        self.assertEqual(game['state'],'review');self.assertEqual(game['version'],0)

    def test_acceptance_is_bound_to_the_presented_files(self):
        game=self.task()
        shown=self.office.prepare_presentation(game['id'])
        self.assertEqual(self.office.prepare_presentation(game['id'])['id'],shown['id'])
        self.office.path('index.html').write_text('An updated result')
        with self.assertRaises(ValueError):
            self.office.update_task(game['id'],{'state':'done','presentation_id':shown['id']})
        self.assertEqual(game['state'],'review')
        game['review']={'status':'complete','verdict':'pass','source_files':self.office.source_manifest()}
        latest=self.office.prepare_presentation(game['id'])
        with self.assertRaisesRegex(ValueError,'updated this result'):
            self.office.update_task(game['id'],{'state':'done','presentation_id':shown['id']})
        self.office.update_task(game['id'],{'state':'done','presentation_id':latest['id']})
        delivery=self.office.project['deliveries'][0]
        self.assertEqual(delivery['preview'],latest['preview'])
        self.assertEqual(self.office.path(delivery['preview']).read_text(),'An updated result')
        self.assertFalse(delivery['recovered'])

    def test_internal_document_never_becomes_product_delivery(self):
        document=self.task(deliverable_type='document')
        self.office.update_task(document['id'],{'state':'done'})
        self.assertFalse(self.office.project.get('deliveries'))
