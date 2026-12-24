"""Explicit owner handoffs must not bypass product or customer verification."""
import pytest
from theoffice.engine import Office


@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path,llm=object()); o.new_project('Handoff')
    yield o
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def make(o, **kwargs):
    return o.create_team_task({}, 'Theo', 'Research', 'Mara', deliverable_type='document',
                              audience='internal', review_mode='handoff', **kwargs)


def test_ready_handoff_unblocks_dependent_without_qa(office):
    o=office; t=make(o); consumer=o.create_task('Implement',dependencies=[t['id']])
    path=o.workspace/'findings.md'; path.write_text('Measured API behavior.')
    t['evidence'].append({'kind':'file','path':'findings.md'}); t['state']='ongoing'
    run=dict(id='r',kind='task',task_id=t['id'],task_version=t['version'],agent='Mara',submission_required=True)
    o.record_progress('Mara',run,'Evidence is in findings.md','Integrate the result',status='ready')
    o._complete(o.agents['Mara'],run,'Evidence recorded.')
    assert t['state']=='done' and t['accepted_by']=='Mara'
    assert t['review']['independently_verified'] is False and t['review']['artifacts']==['findings.md']
    assert o.dependency_ready(t) and o._dependencies_ready(consumer)
    assert o.next_review() is None


def test_missing_artifact_cannot_complete(office):
    o=office; t=make(o); t['state']='ongoing'
    run=dict(id='r',kind='task',task_id=t['id'],task_version=t['version'],agent='Mara',submission_required=True)
    o.record_progress('Mara',run,'Research done','Integrate',status='ready')
    o._complete(o.agents['Mara'],run,'No file was produced.')
    assert t['state']=='backlog' and not o.dependency_ready(t)


@pytest.mark.parametrize('override',[
    {'author':'Mara'}, {'audience':'customer'},
    {'delivery_scope':'final'}, {'architecture':True},
])
def test_handoff_cannot_bypass_review(office,override):
    args=dict(run={},author='Theo',title='Result',owner='Mara',deliverable_type='document',
              audience='internal',review_mode='handoff')
    args.update(override)
    with pytest.raises(ValueError): office.create_team_task(**args)


def test_existing_and_new_tasks_default_to_independent(office):
    t=office.create_task('Document',owner='Mara',deliverable_type='document',audience='internal')
    assert t['review_mode']=='independent'
    t.pop('review_mode')
    assert not office.complete_handoff(office.agents['Mara'],t,{'kind':'task'})


def test_internal_source_component_handoff_unblocks_integration_without_qa(office):
    o=office;t=o.create_team_task({},'Theo','UI component','Ada',deliverable_type='application',audience='internal',review_mode='handoff',output_paths=['ui'])
    consumer=o.create_task('Integrate',owner='Linus',dependencies=[t['id']])
    o.path('ui').mkdir();o.path('ui/view.rs').write_text('pub fn view() {}\n')
    t['evidence'].append(dict(kind='file',path='ui/view.rs'));t['state']='ongoing'
    run=dict(id='r',kind='task',task_id=t['id'],task_version=t['version'],agent='Ada',submission_required=True)
    o.record_progress('Ada',run,'UI source complete','Integrate',status='ready')
    o._complete(o.agents['Ada'],run,'Source handed off.')
    assert t['state']=='done' and t['review']['independently_verified'] is False
    assert t['review']['artifacts']==['ui/view.rs'] and not t.get('program')
    assert o.customer_status(t)['label']=='Internal handoff' and 'independent verification' in o.customer_status(t)['message']
    assert o._dependencies_ready(consumer) and o.next_review() is None
    final=o.create_task('Final',owner='Linus',delivery_scope='final',audience='customer',acceptance_criteria=['Integrated behavior works'])
    assert o.final_delivery_blockers(final)
    consumer.update(state='done',accepted_by='team')
    final.update(state='review',review={'status':'running'})
    review=dict(id='qa',kind='review',task_id=final['id'],task_version=final['version'],agent='Riley',cancel=False,trace=[])
    with pytest.raises(ValueError,match='runnable'):
        o.tools_for(o.agents['Riley'],review)['finish_review']('pass','Component handoff is not final QA.')


def test_source_component_requires_actual_artifact_and_current_submission(office):
    o=office;t=o.create_team_task({},'Theo','UI component','Ada',deliverable_type='application',audience='internal',review_mode='handoff')
    t['evidence'].append(dict(kind='file',path='missing.proto'));t['state']='ongoing'
    run=dict(id='r',kind='task',task_id=t['id'],task_version=t['version'],agent='Ada',submission_required=True)
    o.record_progress('Ada',run,'Artifact','Integrate',status='ready');o._complete(o.agents['Ada'],run,'Missing file.')
    assert t['state']=='backlog' and not o.dependency_ready(t)
    o.path('component.rs').write_text('pub fn view() {}\n');t['evidence'].append(dict(kind='file',path='component.rs'));t['state']='ongoing'
    o.record_progress('Ada',run,'Source','Integrate',status='ready')
    o.path('component.rs').write_text('pub fn changed() {}\n')
    o._complete(o.agents['Ada'],run,'Changed after ready.')
    assert t['state']=='backlog' and not o.dependency_ready(t)


@pytest.mark.parametrize('integrated',['program','preview','milestone'])
def test_runnable_or_integration_application_cannot_use_component_handoff(office,integrated):
    o=office;t=o.create_team_task({},'Theo','Component','Ada',deliverable_type='application',audience='internal',review_mode='handoff')
    o.path('component.rs').write_text('pub fn view() {}\n');t['evidence'].append(dict(kind='file',path='component.rs'));t['state']='ongoing'
    if integrated=='program':t['program']={'command':'python3 app.py'}
    elif integrated=='preview':t['preview']='index.html'
    else:o.project['delivery_plan']={'integration_task_id':t['id']}
    run=dict(id='r',kind='task',task_id=t['id'],task_version=t['version'],agent='Ada',submission_required=True)
    o.record_progress('Ada',run,'Source ready','Integrate',status='ready');o._complete(o.agents['Ada'],run,'Source.')
    assert t['state']=='review' and (t.get('review') or {}).get('status')=='pending'
    assert t['review_mode']=='handoff'  # the commissioned mode is preserved
    assert o.delivery_dashboard()['tasks'][0]['effective_review_mode']=='independent'


def test_component_handoff_accepts_unclassified_artifact(office):
    o=office;t=o.create_team_task({},'Theo','Protocol schema','Mara',deliverable_type='application',audience='internal',review_mode='handoff')
    o.path('wire.proto').write_text('message Packet {}\n');t['evidence'].append(dict(kind='file',path='wire.proto'));t['state']='ongoing'
    run=dict(id='r',kind='task',task_id=t['id'],task_version=t['version'],agent='Mara',submission_required=True)
    o.record_progress('Mara',run,'Protocol schema ready','Integrate',status='ready');o._complete(o.agents['Mara'],run,'Schema.')
    assert t['state']=='done' and t['review']['artifacts']==['wire.proto']
    assert t['review']['independently_verified'] is False
