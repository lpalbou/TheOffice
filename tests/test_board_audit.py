"""Theo keeps the board true to the work: a bounded audit while an idle teammate has work the audit can act on,
the model server is not saturated and something finished since the previous audit (0090, 0170)."""
import sys
import tempfile
import time
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.collaboration_policy import allowed_tools, BOARD_AUDIT_EVERY, WRITE_TOOLS, AUDIT_CAPACITY_QUIET, AUDIT_NUDGES


class Model:
    def generate(self, *args, **kwargs):
        return SimpleNamespace(content='Board in order.', tool_calls=[], finish_reason='stop', metadata={})


class BoardAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Model()); self.o.new_project('Game')
        self.t = self.o.create_task('Build the loader', owner='Linus', state='todo')
        self.o.audit_board()   # the first call only arms the interval

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def due(self):
        self.o.project['board_audit_at'] = time.time() - BOARD_AUDIT_EVERY - 1

    @staticmethod
    def stamp(seconds_ago=0):
        return (datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)).isoformat(timespec='seconds')

    def finished(self, seconds_ago=0, kind='task', **fields):
        """A run of the team that finished: something changed since the previous audit."""
        run = dict(id=uuid.uuid4().hex, agent='Ada', kind=kind, status='completed', finished=self.stamp(seconds_ago), trace=[], **fields)
        self.o.runs[run['id']] = run
        return run

    def audits(self):
        return [r for r in self.o.runs.values() if r['kind'] == 'audit']

    def settle(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and any(r['status'] in ('queued', 'running') for r in self.audits()): time.sleep(.005)

    def test_delivery_outcomes_wake_the_manager_once_per_change(self):
        self.t['state']='done';self.due();self.o.audit_board();self.settle()
        self.assertEqual(len(self.audits()),1)
        request=self.audits()[0]['trace'][0]['text']
        self.assertIn('DELIVERY DASHBOARD REVIEW',request)
        self.assertIn('final integrated application',request)
        self.due();self.o.audit_board();self.assertEqual(len(self.audits()),1)
        self.t['version']+=1;self.due();self.o.audit_board();self.settle();self.assertEqual(len(self.audits()),2)

    def test_working_or_waiting_specialists_do_not_trigger_coordination(self):
        self.due();self.o.audit_board();self.assertEqual(self.audits(),[])
        self.t.update(state='review',review={'status':'running'});self.o.audit_board();self.assertEqual(self.audits(),[])
        self.t['review']={'status':'blocked'};self.o.agents['Theo']['busy']=True
        self.o.audit_board();self.assertEqual(self.audits(),[])
        self.o.agents['Theo']['busy']=False;self.o.audit_board();self.settle();self.assertEqual(len(self.audits()),1)

    def test_no_audit_while_the_model_server_is_saturated(self):
        self.t['state']='done'
        recent=self.finished(kind='review');recent['trace'].append(dict(kind='capacity_wait',time=self.stamp(10),text='Waiting'))
        self.due();self.o.audit_board();self.assertEqual(self.audits(),[])
        recent['trace'][-1]['time']=self.stamp(AUDIT_CAPACITY_QUIET+30)
        self.o.audit_board();self.settle();self.assertEqual(len(self.audits()),1)

    def test_a_parked_task_is_reviewed_although_the_model_server_is_saturated(self):
        # Two rooms kept a local server busy and every turn waited for a place: the review of a stopped fix that 45 items waited for started only when
        # five minutes happened to pass without a wait (16 minutes later). A parked task does not depend on such a lull.
        recent=self.finished(kind='review');recent['trace'].append(dict(kind='capacity_wait',time=self.stamp(10),text='Waiting'))
        self.t.update(state='backlog',resume_required=True,error='Implementation stopped before ready submission: 50-turn budget reached.')
        self.due();self.o.audit_board();self.settle();self.assertEqual(len(self.audits()),1)

    def test_completed_final_product_does_not_generate_more_work(self):
        self.t.update(state='done',delivery_scope='final');self.due();self.o.audit_board()
        self.assertEqual(self.audits(),[])

    def test_the_audit_fixes_the_board_but_never_does_the_work_or_asks_the_customer(self):
        run = dict(kind='audit')
        theo = allowed_tools(self.o.agents['Theo'], run)
        self.assertTrue({'create_task', 'send_dm', 'consult_specialist', 'project_info', 'read_file'} <= theo, theo)
        self.assertFalse(theo & (WRITE_TOOLS | {'ask_customer', 'resolve_stall', 'publish_preview'}))
        self.assertEqual(allowed_tools(self.o.agents['Linus'], run), set())


if __name__ == '__main__':
    unittest.main()


def test_audit_closes_repeated_polling_without_extra_checker_and_preserves_new_outcome(tmp_path):
    from theoffice.collaboration_policy import NO_PROGRESS_TURNS
    class Poller:
        def __init__(self): self.count=0;self.office=None;self.task=None
        def generate(self,*args,**kwargs):
            self.count+=1
            if self.count==NO_PROGRESS_TURNS+1:
                # This worker outcome arrives after the audit's input snapshot.
                self.task.update(state='done',last_report={'run_id':'worker-result'})
            return SimpleNamespace(content='',tool_calls=[dict(name='project_info',arguments={'project_field':'dashboard'},call_id=str(self.count))],finish_reason='stop',metadata={})
    model=Poller();office=Office(tmp_path,llm=model);office.new_project('Audit')
    try:
        task=office.create_task('Worker',state='backlog');model.task=task
        run=office._start(office.agents['Theo'],'Review board','audit')
        deadline=time.monotonic()+10
        while time.monotonic()<deadline and run['status'] in ('queued','running'): time.sleep(.005)
        assert run['status']=='completed' and model.count==NO_PROGRESS_TURNS+1
        assert run['trace'][-1]['kind']=='audit_watch_stop'
        assert 'unresolved work remain' in run['result']
        assert office.project['delivery_audit_signature'] != __import__('theoffice.delivery_process').delivery_process.board_signature(office.project,office.tasks)
        office.project['board_audit_at']=0
        # A new worker result still schedules a new audit.
        office.audit_board()
        assert len([r for r in office.runs.values() if r['kind']=='audit'])==2
    finally:
        office.pool.shutdown(wait=True);office.preview_sites.shutdown()


def test_audit_watch_distinct_reads_and_actions_continue_without_read_budget():
    import json
    from theoffice.collaboration_policy import RunWatch, READ_BUDGET_TURNS, NO_PROGRESS_TURNS
    watch=RunWatch('audit')
    for i in range(READ_BUDGET_TURNS+3):
        watch.tool('project_info',{'task_id':i+1},json.dumps({'id':i+1}),False)
        assert watch.end_turn('') is None
    watch.tool('manage_task',{'task_id':1,'action':'resume'},'{}',False)
    assert watch.end_turn('') is None
    for _ in range(NO_PROGRESS_TURNS-1):
        watch.tool('project_info',{'task_id':1},'{}',False)
        assert watch.end_turn('') is None
    watch.tool('project_info',{'task_id':1},'{}',False)
    assert watch.end_turn('')['signal']=='no_progress'


def test_audit_watch_state_survives_pause_and_restart(tmp_path):
    from theoffice.collaboration_policy import NO_PROGRESS_TURNS
    class Poller:
        def __init__(self): self.count=0;self.office=None
        def generate(self,*args,**kwargs):
            self.count+=1
            if self.count==2: self.office.pause_project()
            return SimpleNamespace(content='',tool_calls=[dict(name='project_info',arguments={'project_field':'dashboard'},call_id=str(self.count))],finish_reason='stop',metadata={})
    model=Poller();office=Office(tmp_path,llm=model);model.office=office;office.new_project('Paused audit')
    office.create_task('Worker',state='backlog')
    run=office._start(office.agents['Theo'],'Review board','audit')
    deadline=time.monotonic()+10
    while time.monotonic()<deadline and run['status'] in ('queued','running'): time.sleep(.005)
    assert run['status']=='parked' and run['continuation']['watch']['idle']==1
    rid=run['id'];office.pool.shutdown(wait=True);office.preview_sites.shutdown()
    restored=Office(tmp_path,llm=model);model.office=restored
    try:
        restored.resume_project();restored.resume_parked_runs()
        deadline=time.monotonic()+10
        while time.monotonic()<deadline and restored.runs[rid]['status'] not in ('completed','failed','stopped'): time.sleep(.005)
        saved=restored.runs[rid]
        assert saved['status']=='completed' and model.count==NO_PROGRESS_TURNS+1
        assert any(e.get('kind')=='audit_watch_stop' for e in saved['trace'])
    finally:
        restored.pool.shutdown(wait=True);restored.preview_sites.shutdown()


def test_mechanical_dispatch_does_not_reaudit_an_old_completed_task(tmp_path):
    from theoffice.delivery_process import board_signature
    o=Office(tmp_path,llm=Model());o.new_project('Event audit')
    try:
        done=o.create_task('Earlier result',owner='Mara',state='backlog');done['state']='done'
        queued=o.create_task('Planned work',owner='Linus',state='todo')
        o.project['delivery_audit_signature']=board_signature(o.project,o.tasks)
        queued['state']='ongoing';o.audit_board()
        assert not [r for r in o.runs.values() if r['kind']=='audit']
        assert o.project['delivery_audit_signature']==board_signature(o.project,o.tasks)
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def test_qa_dispatch_needs_no_manager_but_its_outcome_wakes_once(tmp_path):
    from theoffice.delivery_process import board_signature
    o=Office(tmp_path,llm=Model());o.new_project('Event audit')
    try:
        t=o.create_task('Working increment',owner='Linus',state='backlog');t['state']='ongoing'
        o.project['delivery_audit_signature']=board_signature(o.project,o.tasks)
        t.update(state='review',review={'status':'pending'},progress={'summary':'Completed increment'})
        o.audit_board()
        assert not [r for r in o.runs.values() if r['kind']=='audit']
        t.update(review={'status':'complete','verdict':'pass'})
        o.audit_board();o.pool.shutdown(wait=True)
        audits=[r for r in o.runs.values() if r['kind']=='audit'];assert len(audits)==1
        assert 'Completed increment' in audits[0]['trace'][0]['text']
        assert o.project['delivery_audit_signature']==board_signature(o.project,o.tasks)
    finally:o.pool.shutdown(wait=True);o.preview_sites.shutdown()
