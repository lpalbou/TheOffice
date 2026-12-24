"""Unverified checks go to independent QA; known gaps and final gates remain binding."""
import pytest
from theoffice.context_packets import task_packet
from theoffice.engine import Office


@pytest.fixture
def office(tmp_path):
    room=Office(tmp_path,llm=object());room.new_project('Verification handoff')
    yield room
    room.pool.shutdown(wait=True);room.preview_sites.shutdown()


def task_and_run(office, **kwargs):
    task=office.create_task('Implemented slice',owner='Linus',state='backlog',acceptance_criteria=['Actual entry responds'],**kwargs)
    task['state']='ongoing'
    run={'id':'owner-run','agent':'Linus','kind':'task','status':'running','task_id':task['id'],'task_version':task['version'],'cancel':False,'trace':[]}
    return task,run


def test_ready_with_pending_check_reaches_independent_qa_and_dashboard(office):
    task,run=task_and_run(office)
    result=office.record_progress('Linus',run,'Integrated entry is implemented','Independent QA checks it',status='ready',verification_pending=['Run actual entry against configured endpoint'])
    assert result['progress']['verification_pending']==['Run actual entry against configured endpoint']
    assert task_packet(task,brief=True)['progress']['verification_pending']==result['progress']['verification_pending']
    row=next(r for r in office.delivery_dashboard()['tasks'] if r['id']==task['id'])
    assert row['verification_pending']==result['progress']['verification_pending']
    assert office.submission_ready(task,run)
    run['submission_required']=True
    office._complete(office.agents['Linus'],run,'Handoff to QA')
    assert task['state']=='review' and task['review']['status']=='pending'
    assert office.next_review()['id']==task['id']
    tool=office.tools_for(office.agents['Linus'],run)['report_progress']
    assert 'verification_pending' in tool._tool_definition.parameters


def test_known_gap_still_blocks_ready_and_handoff_cannot_drop_qa(office):
    task,run=task_and_run(office)
    with pytest.raises(ValueError,match='Known acceptance gaps'):
        office.record_progress('Linus',run,'Partial','QA',status='ready',remaining_gaps=['Entry is broken'],verification_pending=['Test entry'])
    task.update(review_mode='handoff',audience='internal',created_by='Theo')
    with pytest.raises(ValueError,match='requires independent QA'):
        office.record_progress('Linus',run,'Implemented','QA',status='ready',verification_pending=['Test entry'])


def test_published_handoff_with_pending_checks_routes_to_qa(office):
    task,run=task_and_run(office,audience='internal',created_by='Theo',review_mode='handoff')
    task['program']={'command':'python3 app.py'}
    version=task['version']
    office.record_progress('Linus',run,'Entry implemented','QA checks it',status='ready',verification_pending=['Run actual entry'])
    assert task['version']==version and task['audience']=='internal' and task['created_by']=='Theo'
    assert task['review_mode']=='handoff' and task['progress']['effective_review_mode']=='independent'
    run['submission_required']=True
    office._complete(office.agents['Linus'],run,'Handoff to QA')
    assert task['state']=='review' and task['review']['status']=='pending'
    assert task['version']==version
    assert office.next_review()['id']==task['id']


def test_final_still_requires_runnable_entry_and_qa(office):
    task,run=task_and_run(office,delivery_scope='final',audience='customer')
    office.record_progress('Linus',run,'Implementation complete','Independent QA',status='ready',verification_pending=['Exercise actual entry'])
    assert office.submission_ready(task,run)
    assert 'No runnable integrated application is published.' in office.final_delivery_blockers(task)
    with pytest.raises(ValueError): office.prepare_presentation(task['id'])
    task['state']='review';task['program']={'command':'python3 app.py'}
    review={'id':'qa','agent':'Riley','kind':'review','status':'running','task_id':task['id'],'task_version':task['version'],'cancel':False,'trace':[]}
    finish=office.tools_for(office.agents['Riley'],review)['finish_review']
    with pytest.raises(ValueError): finish(verdict='pass',summary='Not yet tested')


def test_stale_pending_checks_not_advertised_for_new_version(office):
    task,run=task_and_run(office)
    office.record_progress('Linus',run,'Complete','QA',status='ready',verification_pending=['Old version check'])
    task['version']+=1
    assert office.delivery_dashboard()['tasks'][0]['verification_pending']==[]


def test_customer_or_final_never_effectively_handoff(office):
    from theoffice.delivery_process import effective_review_mode
    for task in (
        {'id':1,'review_mode':'handoff','audience':'customer','created_by':'Theo','delivery_scope':'task'},
        {'id':2,'review_mode':'handoff','audience':'internal','created_by':'Theo','delivery_scope':'final'},
        {'id':3,'review_mode':'handoff','audience':'internal','created_by':'customer','delivery_scope':'task'},
    ):
        assert effective_review_mode(office.project,task)=='independent'


def test_ready_independent_mode_cannot_downgrade_when_integration_pointer_moves(office):
    task,run=task_and_run(office)
    task.update(review_mode='handoff',audience='internal',created_by='Theo')
    office.project['delivery_plan']={'integration_task_id':task['id']}
    office.record_progress('Linus',run,'Source implemented','QA',status='ready',verification_pending=['Inspect source'])
    assert run['task_submission']['effective_review_mode']=='independent'
    office.project['delivery_plan']['integration_task_id']=None
    run['submission_required']=True
    office._complete(office.agents['Linus'],run,'Ready for QA')
    assert task['state']=='review' and task['review']['status']=='pending'
