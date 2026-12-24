"""An internal self-check stays internal when a room is restored."""
import copy
from functools import partial
import http.client
import json
import threading
from unittest.mock import patch
import pytest
import test_content_plan
from theoffice.engine import customer_delivery, _restore_self_checks


@pytest.fixture
def case():
    c=test_content_plan.Room()
    c.setUp()
    try:
        yield c
    finally:
        c.tearDown()


def finish(c):
    o=c.o
    t=c.base(state='todo')
    run,tools=c.tools(t)
    run.update(agent='Linus',created=t['created'],steps=1,finished=t['modified'])
    c.checked()
    tools['report_progress']('The base runs end to end','the plan',status='ready')
    o._complete(o.agents['Linus'],run,'Done.')
    o._save()
    return t


def old_recovery(o,t):
    # Recreate the saved state produced by the former reconcile-on-open path.
    delivery=o.snapshot_build(t)
    delivery.update(version=t['version'],accepted_at=t['modified'],recovered=True)
    o.project.setdefault('deliveries',[]).append(delivery)
    o.project['delivery_id']=delivery['id']
    t.update(accepted_by='customer',delivery_id=delivery['id'])
    o._save()
    return delivery


def test_reopen_before_first_review_still_dispatches_the_base_check(case):
    o=case.o
    base=finish(case)
    with patch.object(o,'snapshot_build',side_effect=AssertionError('unexpected freeze')):
        for _ in range(2):
            o.open_project(o.project['id'])
            t=o.task(base['id'])
            assert t['accepted_by']==t['review']['accepted_by']=='self-check'
            assert not o.project.get('deliveries') and not o.project.get('delivery_id')
            assert not o.accept_delivery(t,recovered=True)
    with patch.object(o,'_start',side_effect=AssertionError('unexpected inference')):
        o._round_tick()
        assert o.build_check_task()['build_check']==dict(round=0,items=[])
        o._round_tick()
        assert len([x for x in o.tasks if x.get('build_check')])==1


def test_an_item_ending_with_no_owner_decision_stays_internal(case):
    o=case.o
    case.base().update(accepted_by='team')
    case.plan({})
    t=next(t for t in o.tasks if t.get('item'))
    run,tools=case.tools(t,'item-next')
    case.write('src/content/drone.js','x')
    case.checked()
    tools['report_progress']('Built','none',status='ready')
    o._complete(o.agents['Linus'],run,'The drone is in.')
    o._save()
    o.open_project(o.project['id'])
    assert o.task(t['id'])['accepted_by']=='self-check'
    assert not o.project.get('deliveries')
    assert not (o.workspace/'accepted-builds').exists() or not list((o.workspace/'accepted-builds').iterdir())


def test_prior_wrong_snapshot_is_preserved_once_and_has_no_customer_status(case):
    o=case.o
    base=finish(case)
    d=old_recovery(o,base)
    original=copy.deepcopy(d)
    frozen=o.path(d['preview'])
    content=frozen.read_bytes()
    source=json.loads((o.workspace/'.office.json').read_text())
    summary=o.project_summary(source,o.workspace)
    assert not summary.get('delivery_id') and not summary.get('deliveries')
    assert source['project']['deliveries']==[original]
    assert not customer_delivery(base,d)
    o.path('index.html').write_text('Work changed later.')
    for _ in range(2):
        o.open_project(o.project['id'])
        t=o.task(base['id'])
        assert t['accepted_by']=='self-check' and not t.get('delivery_id')
        assert not o.project.get('deliveries') and not o.project.get('delivery_id')
        assert o.project['recovered_internal_builds']==[original]
        assert 'recovered_internal_builds' not in o.snapshot()['project']
        assert 'recovered_internal_builds' not in o.projects()[0]
        o.project['checkpoints_replaced']=[d['id']]
        o.drop_replaced_checkpoints()
        assert frozen.read_bytes()==content
        assert o.path('index.html').read_text()=='Work changed later.'
        o._save()


def test_explicit_customer_delivery_survives_next_to_the_misclassified_one(case):
    o=case.o
    base=finish(case)
    t=o.create_task('My application',state='backlog')
    t.update(state='review',preview='index.html',audience='customer',review=dict(status='complete',verdict='pass',source_files=o.source_manifest()))
    o.update_task(t['id'],{'state':'done'})
    confirmed=copy.deepcopy(o.project['deliveries'][0])
    assert not confirmed['recovered']
    old_recovery(o,base)
    o.open_project(o.project['id'])
    assert o.project['deliveries']==[confirmed]
    assert o.project['delivery_id']==confirmed['id']
    assert customer_delivery(o.task(t['id']),confirmed)
    assert o.task(base['id'])['accepted_by']=='self-check'


@pytest.mark.parametrize('modified', [dict(recovered=False),dict(version=99),dict(task_id=9),dict(delivery_scope='final'),dict(id='other')])
def test_ambiguous_evidence_is_never_reclassified(modified):
    t=dict(id=5,version=2,accepted_by='customer',state='done',delivery_id='present',audience='internal',
           review=dict(status='self-check',accepted_by='self-check'),base=True)
    d=dict(id='present',task_id=5,version=2,recovered=True,delivery_scope='task')
    d.update(modified)
    p=dict(deliveries=[d])
    before=copy.deepcopy((p,t))
    _restore_self_checks(p,[t])
    assert (p,t)==before


@pytest.mark.parametrize('actor',['team','Ada','Linus','self-check'])
def test_staff_completion_cannot_trigger_legacy_recovery(case,actor):
    o=case.o
    t=case.base()
    t.update(accepted_by=actor,review=dict(status='handoff',accepted_by=actor))
    o._save()
    o.open_project(o.project['id'])
    assert o.task(t['id'])['accepted_by']==actor
    assert not o.project.get('delivery_id') and not o.project.get('deliveries')


def test_archive_refuses_previously_misclassified_copy_even_for_unopened_room(case):
    from theoffice.server import Handler,HERE,OfficeHTTPServer
    o=case.o
    task=finish(case)
    d=old_recovery(o,task)
    pid=o.project['id']
    o.new_project('Another room')
    class Isolated(Handler):
        office=o
        def log_message(self,*a):pass
    server=OfficeHTTPServer(('127.0.0.1',0),partial(Isolated,directory=str(HERE)))
    worker=threading.Thread(target=server.serve_forever,daemon=True)
    worker.start()
    try:
        con=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=4)
        con.request('GET',f'/api/archive?project_id={pid}&delivery='+d['id'])
        resp=con.getresponse()
        assert resp.status==404
        assert 'Accepted build not found' in resp.read().decode()
        con.close()
    finally:
        server.shutdown()
        server.server_close()
        worker.join(3)
