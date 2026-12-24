import json
from types import SimpleNamespace
import pytest
from theoffice.engine import Office
from theoffice.collaboration_policy import allowed_tools


def test_feedback_manager_delegates_original_app_without_writing_or_bogus_qa(tmp_path):
    class Model:
        def __init__(self):self.calls=0;self.names=[]
        def generate(self,*args,**kwargs):
            self.calls+=1;self.names=[f.__name__ for f in kwargs['tools']]
            if self.calls==1:return SimpleNamespace(content='',finish_reason='stop',metadata={},tool_calls=[
                {'name':'write_file','arguments':{'path':'index.html','content':'unauthorized'},'call_id':'write'},
                {'name':'delegate_feedback','arguments':{'instructions':'Adjust the heading and verify it in QA.'},'call_id':'delegate'}])
            return SimpleNamespace(content='Handed to the owner for implementation and QA.',finish_reason='stop',metadata={},tool_calls=[])
    model=Model();office=Office(tmp_path,llm=model);office.new_project('Feedback')
    office.path('index.html').write_text('original')
    source=office.create_task('Application',owner='Linus',state='backlog',audience='internal');source['preview']='index.html'
    feedback=office.create_task('Customer feedback',owner='Theo',state='backlog',deliverable_type='document',audience='internal',context='Make the heading clearer.')
    feedback.update(state='ongoing',feedback_for=source['id'],feedback_target_version=source['version'])
    office.path('feedback/shot.png').parent.mkdir();office.path('feedback/shot.png').write_bytes(b'image')
    feedback['evidence'].append({'kind':'file','path':'feedback/shot.png'})
    with office.lock:run=office._start(office.agents['Theo'],'Coordinate this feedback','task',feedback['id'])
    office.pool.shutdown(wait=True)
    assert run['status']=='completed' and 'write_file' not in model.names and 'delegate_feedback' in model.names
    assert office.path('index.html').read_text()=='original'
    assert feedback['state']=='done' and feedback['accepted_by']=='team' and not feedback['review']
    assert source['state']=='todo' and source['owner']=='Linus' and source['review'] is None
    assert source['audience']=='customer'
    assert source['revisions'][-1]['feedback_task_id']==feedback['id'] and source['revisions'][-1]['status']=='queued'
    assert 'feedback/shot.png' in source['input_paths']
    assert any(e['kind']=='tool_result' and 'not authorized' in e['text'] for e in run['trace'])
    policy=allowed_tools(office.agents['Theo'],{'kind':'task'},feedback)
    assert not {'write_file','execute_command','publish_preview'} & policy
    assert {'delegate_feedback','consult_specialist','ask_customer','create_task'} <= policy
    assert 'write_file' in allowed_tools(office.agents['Linus'],{'kind':'task'},source)
    source['state']='review'
    office._complete(office.agents['Riley'],dict(kind='review',task_id=source['id'],source_files=office.source_manifest(),
                     verdict={'verdict':'pass','summary':'Repair checked.','defects':[]}), 'The repair passed independent QA.')
    assert source['state']=='review' and office.customer_status(source)['action']=='decide'
    assert office.snapshot()['attention'][0]['agent']=='Theo'


def test_feedback_without_handoff_stays_actionable_not_in_review(tmp_path):
    class Model:
        def generate(self,*args,**kwargs):return SimpleNamespace(content='I will coordinate.',finish_reason='stop',metadata={},tool_calls=[])
    office=Office(tmp_path,llm=Model());office.new_project('Feedback')
    source=office.create_task('App',state='backlog');feedback=office.create_task('Feedback',owner='Theo',state='backlog',deliverable_type='document')
    feedback.update(state='ongoing',feedback_for=source['id'],feedback_target_version=source['version'])
    with office.lock:office._start(office.agents['Theo'],'Coordinate','task',feedback['id'])
    office.pool.shutdown(wait=True)
    assert feedback['state']=='backlog' and feedback['resume_required'] and 'not been delegated' in feedback['error']
    assert source['state']=='backlog' and not feedback['review']


def test_feedback_handoff_preserves_accepted_snapshot_and_is_idempotent(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Feedback');office.path('index.html').write_text('approved')
    source=office.create_task('App',state='backlog');source.update(state='review',preview='index.html',review={'status':'complete','verdict':'pass','source_files':office.source_manifest()})
    office.update_task(source['id'],{'state':'done'});delivery=office.project['deliveries'][0];saved=office.path(delivery['preview'])
    feedback=office.create_task('Feedback',owner='Theo',state='backlog',deliverable_type='document',context='Change colors');feedback.update(state='ongoing',feedback_for=source['id'],feedback_target_version=source['version'])
    run={'id':'manager','agent':'Theo','kind':'task','task_id':feedback['id'],'task_version':feedback['version'],'cancel':False}
    office.delegate_feedback(run,'Change colors');office.delegate_feedback(run,'Change colors')
    assert source['state']=='todo' and len(source['revisions'])==1 and saved.read_text()=='approved'
    assert source['revisions'][0]['feedback_task_id']==feedback['id']
    office.pool.shutdown()


@pytest.mark.parametrize('case', ['ready', 'stale_files', 'stale_version', 'accepted', 'cancelled', 'blocked', 'unrelated'])
def test_completed_feedback_repair_restores_only_current_customer_review(tmp_path, case):
    office=Office(tmp_path,llm=object());office.new_project('Customer handoff')
    office.path('index.html').write_text('<h1>Repaired</h1>')
    target=office.create_task('Repaired application',state='backlog',audience='internal')
    target.update(state='done',accepted_by='team',preview='index.html',solution='The requested repair is complete.',
                  review={'status':'complete','verdict':'pass','source_files':office.source_manifest()})
    feedback=office.create_task('Coordinate feedback',owner='Theo',state='backlog',deliverable_type='document')
    feedback.update(state='done',accepted_by='team',feedback_for=target['id'],handoff_task=target['id'],handoff_version=target['version'])
    if case=='stale_files': office.path('index.html').write_text('Unreviewed changes')
    if case=='stale_version': feedback['handoff_version']=-1
    if case=='accepted': target['accepted_by']='customer'
    if case=='cancelled': target['state']='cancelled'
    if case=='blocked': target['review'].update(status='blocked',verdict='blocked')
    if case=='unrelated': feedback.pop('feedback_for')
    original_version=target['version'];original_review=dict(target['review'])
    office._save();office.open_project(office.project['id'])
    target=office.task(target['id']);snapshot=office.snapshot()
    if case=='ready':
        assert target['state']=='review' and target['audience']=='customer' and 'accepted_by' not in target
        assert target['version']==original_version and target['review']==original_review
        assert snapshot['attention']==[dict(id='task:'+str(target['id']),kind='result',agent='Theo',message=target['title'],task_id=target['id'])]
        event_count=len(office.events)
        office.restore_feedback_customer_reviews()
        assert len(office.events)==event_count
        office.update_task(target['id'],{'state':'done'})
        assert office.task(target['id'])['accepted_by']=='customer' and not office.snapshot()['attention']
    else:
        assert not snapshot['attention']
    assert office.task(feedback['id'])['audience']=='internal'
    office.pool.shutdown()


def test_legacy_feedback_requires_explicit_current_version_and_real_inspection(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Legacy');office.path('index.html').write_text('current')
    source=office.create_task('App',state='backlog');source['preview']='index.html'
    feedback=office.create_task('Feedback',owner='Theo',state='backlog',deliverable_type='document',context='Make the heading clearer');feedback.update(state='ongoing',feedback_for=source['id'])
    run={'id':'legacy','agent':'Theo','kind':'task','task_id':feedback['id'],'task_version':feedback['version'],'cancel':False,'trace':[]}
    with pytest.raises(ValueError,match='no captured task version'):office.delegate_feedback(run,'Improve heading')
    with pytest.raises(ValueError,match='project_info'):office.delegate_feedback(run,'Improve heading',source['version'])
    run['trace'].extend([{'kind':'tool_call','name':'project_info','arguments':{'task_id':source['id']},'tool_call_id':'info'}, {'kind':'tool_result','name':'project_info','text':'current task','tool_call_id':'info'}])
    with pytest.raises(ValueError,match='Read the current application preview'):office.delegate_feedback(run,'Improve heading',source['version'])
    run['trace'].extend([{'kind':'tool_call','name':'read_file','arguments':{'path':'index.html'},'tool_call_id':'read'}, {'kind':'tool_result','name':'read_file','text':'current','tool_call_id':'read'}])
    office.delegate_feedback(run,'Improve heading',source['version'])
    assert feedback['feedback_binding']=='manager_current_version' and source['revisions'][-1]['feedback_base_version']==0
    office.pool.shutdown()


def test_theo_cannot_enable_implementation_tools_or_own_new_application(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Roles')
    theo=office.agents['Theo']
    assert not {'write_file','execute_command','publish_preview'} & set(theo['tools'])
    for kind in ('chat','task','review','meeting','peer_review','orchestration'):
        simulated=dict(theo,tools=list(theo['tools'])+['write_file','execute_command','publish_preview'])
        assert not {'write_file','execute_command','publish_preview'} & allowed_tools(simulated,{'kind':kind})
    with pytest.raises(ValueError,match='implementation tools'):office.set_agent('Theo',tools=theo['tools']+['write_file'])
    with pytest.raises(ValueError,match='assign application'):office.create_task('Implement',owner='Theo',deliverable_type='application')
    assert office.create_task('Coordinate',owner='Theo',deliverable_type='document')['owner']=='Theo'
    office.pool.shutdown()
