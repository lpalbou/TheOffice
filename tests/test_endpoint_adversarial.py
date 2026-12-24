"""Independent endpoint migration and credential-boundary regressions."""
import tempfile
import unittest
from unittest.mock import patch

from theoffice.engine import Office


class EndpointAdversarialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.offices = []

    def tearDown(self):
        for office in self.offices:
            office.pool.shutdown()
        self.tmp.cleanup()

    def load(self):
        office = Office(self.tmp.name, llm=object())
        self.offices.append(office)
        return office

    def test_migration_keeps_selected_shared_endpoint_after_url_edit(self):
        office = self.load()
        office.new_project('Keep my connection')
        endpoint_id = office.project['model_config']['endpoint_id']
        office.save_endpoint(dict(id=endpoint_id, name='Moved provider',
                                  base_url='http://moved-provider.invalid/v1'))
        office._save()
        restored = self.load()
        self.assertEqual(restored.project['model_config']['endpoint_id'], endpoint_id)
        self.assertEqual(restored.run_config()['base_url'], 'http://moved-provider.invalid/v1')

    def test_installation_default_change_does_not_rebind_environment_secret(self):
        with patch.dict('os.environ', {'OFFICE_API_KEY': 'original-host-secret'}):
            office = self.load()
        original = office.run_config()
        self.assertEqual(office.credential(original), 'original-host-secret')
        endpoint = office.save_endpoint(dict(name='Another provider',
                                            base_url='http://another-provider.invalid/v1'))
        office.configure(dict(endpoint_id=endpoint['id'], model='another-model', reasoning='off'))
        self.assertEqual(office.credential(office.run_config()), '')
        with patch.dict('os.environ', {'OFFICE_API_KEY': 'original-host-secret'}):
            restored = self.load()
        self.assertEqual(restored.credential(restored.run_config()), '')

    def test_unavailable_selected_model_does_not_break_settings_snapshot(self):
        office = self.load()
        office.new_project('Repair a changed catalog')
        endpoint = next(e for e in office.config['endpoints']
                        if e['id'] == office.project['model_config']['endpoint_id'])
        endpoint['models'] = ['replacement-model']
        config = office.public_config()
        self.assertEqual(config['endpoints'][0]['models'], ['replacement-model'])
        self.assertEqual(office.snapshot()['project']['title'], 'Repair a changed catalog')
        with self.assertRaises(ValueError):
            office.run_config()

    def test_unavailable_model_cannot_leave_phantom_running_review(self):
        office = self.load()
        office.new_project('Keep review state honest')
        task = office.create_task('Check result', state='backlog')
        task.update(state='review', review={'status': 'pending'})
        endpoint = next(e for e in office.config['endpoints']
                        if e['id'] == office.project['model_config']['endpoint_id'])
        endpoint['models'] = ['replacement-model']
        try:
            office.tick(.1)
        except ValueError:
            pass
        office.pool.shutdown(wait=True)
        live = [r for r in office.runs.values() if r.get('task_id') == task['id']
                and r.get('status') in ('queued', 'running')]
        self.assertFalse(task['review']['status'] == 'running' and not live,
                         'Review claims running with no dispatchable run')
        self.assertEqual(task['review']['status'], 'failed')
        self.assertFalse(office.agents['Riley']['busy'])
        self.assertTrue(any(r.get('task_id') == task['id'] and r['status'] == 'failed'
                            for r in office.runs.values()))

