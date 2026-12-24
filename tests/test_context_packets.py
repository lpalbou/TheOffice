import copy
import json
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from theoffice.engine import Office
from theoffice.context_packets import task_packet, RULES_THEO
try:
    from tests.test_project_info_paging import collect
except ModuleNotFoundError:
    from test_project_info_paging import collect


class Model:
    def __init__(self): self.calls=[]
    def generate(self,*args,**kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        return SimpleNamespace(content='Recorded.',tool_calls=[],finish_reason='stop',metadata={},usage={'prompt_tokens':200})


def test_manager_scopes_increment_criteria_separately_from_final_product():
    assert 'independently reviewable journey or risk' in RULES_THEO
    assert 'Keep future product criteria on the dashboard' in RULES_THEO
    assert 'Only the final integrated solution must satisfy every product criterion' in RULES_THEO
    assert 'Riley reviews that increment now' in RULES_THEO
    assert 'customer design approval remains with the customer' in RULES_THEO.lower()
    assert 'observable intervention is required' in RULES_THEO
def test_endpoint_model_capacity_is_shared_persistent_and_frozen_per_run(tmp_path):
    office=Office(tmp_path,llm=Model());office.new_project('A')
    endpoint=office.config['endpoints'][0];endpoint['models']=[office.config['model'],'model-a','model-b']
    office.configure({'model':'model-a','reasoning':'off'})
    before=copy.deepcopy(endpoint)
    office.save_endpoint({'id':endpoint['id'],'model_limits':{'model-a':118016,'model-b':32000}})
    for key in ('name','base_url','models'): assert endpoint[key]==before[key]
    with office.lock: run=office._start(office.agents['Theo'],'A','chat',defer=True)
    assert run['configuration']['context_tokens']==118016
    office.save_endpoint({'id':endpoint['id'],'model_limits':{'model-a':115000}})
    assert run['configuration']['context_tokens']==118016
    assert office.run_config()['context_tokens']==115000
    office.agents['Theo']['busy']=False
    office.new_project('B');office.configure({'model':'model-b','reasoning':'off'})
    assert office.run_config()['context_tokens']==32000
    office.save_endpoint({'id':endpoint['id'],'model_limits':{'model-b':None}})
    assert 'context_tokens' not in office.run_config()
    assert endpoint['model_limits']=={'model-a':115000}
    office.pool.shutdown()
    restored=Office(tmp_path,llm=Model())
    assert restored.config['endpoints'][0]['model_limits']=={'model-a':115000}
    restored.pool.shutdown()


@pytest.mark.parametrize('value',[True,0,-1,1.5,'115000'])
def test_invalid_capacities_do_not_mutate_endpoint(tmp_path,value):
    office=Office(tmp_path,llm=Model());endpoint=office.config['endpoints'][0]
    endpoint['models']=['known'];original=copy.deepcopy(endpoint)
    with pytest.raises(ValueError):office.save_endpoint({'id':endpoint['id'],'model_limits':{'known':value}})
    assert endpoint==original
    office.pool.shutdown()


def test_prompt_indexes_nested_evidence_and_retrieves_verbatim(tmp_path):
    model=Model();office=Office(tmp_path,llm=model);office.new_project('Evidence')
    record='Exact evidence, including the final line.\n'*10000
    task=office.create_task('Previously reviewed',state='backlog');task['review_history']=[{'text':record}]
    task['revisions']=[{'feedback':'Keep the keyboard controls','discussion':['Owner agrees','Reviewer agrees']}]
    original=copy.deepcopy(task)
    rid=office.start_chat('Theo','Check the current board.');office.pool.shutdown(wait=True)
    assert record not in model.calls[0]['system_prompt']
    assert 'review_history' in model.calls[0]['system_prompt']
    info=office.tools_for(office.agents['Theo'],{})['project_info']
    assert collect(info,task_id=task['id'],field='review_history')==[{'text':record}]
    assert collect(info,task_id=task['id'],field='full')==original
    assert office.task(task['id'])==original
    assert task_packet(task,brief=True)['current_revision']==task['revisions'][-1]
    assert office.runs[rid]['provider_usage']['prompt_tokens']==200


def test_capacity_preflight_preserves_all_text_and_does_not_send_output_cap(tmp_path):
    model=Model();office=Office(tmp_path,llm=model);office.new_project('Capacity')
    endpoint=office.config['endpoints'][0];endpoint['models']=[office.run_config()['model']]
    office.save_endpoint({'id':endpoint['id'],'model_limits':{endpoint['models'][0]:100}})
    text='Full source remains accessible. '*100
    rid=office.start_chat('Theo',text);office.pool.shutdown(wait=True)
    run=office.runs[rid]
    assert not model.calls and run['status']=='failed' and '0-token input budget' in run['error']
    assert run['trace'][0]['text']==text
    assert office.agents['Theo']['history'][0]['text']==text
    with patch('theoffice.engine.create_llm') as create:
        office.injected_llm=None;office.client(run['configuration'])
        assert 'max_tokens' not in create.call_args.kwargs
        assert 'max_output_tokens' not in create.call_args.kwargs


def test_worker_sees_shared_dashboard_but_only_own_task_details_and_dependencies(tmp_path):
    model=Model();office=Office(tmp_path,llm=model);office.new_project('Scoped work')
    dependency=office.create_task('Required interface',state='backlog')
    task=office.create_task('Implement controls',state='backlog',context='Use the recorded interface.',
                           acceptance_criteria=['Keyboard movement works'],input_paths=['interface.md'],
                           dependencies=[dependency['id']])
    unrelated=office.create_task('Unrelated marketing task',state='backlog',context='Unrelated background')
    office.say(office.agents['Linus'],'Unrelated old conversation','agent')
    with office.lock:run=office._start(office.agents['Linus'],'TASK: '+json.dumps(task_packet(task,brief=True)),'task',task['id'])
    office.pool.shutdown(wait=True)
    request=model.calls[0]
    assert 'Unrelated marketing task' in request['system_prompt']  # live board overview shared by all
    assert 'Unrelated background' not in request['system_prompt']  # full unrelated briefs remain indexed
    assert 'Required interface' in request['system_prompt']
    assert 'Unrelated old conversation' not in str(request['messages'])
    assert 'Keyboard movement works' in str(request['messages'])
    info=office.tools_for(office.agents['Linus'],run)['project_info']
    assert json.loads(info(task_id=unrelated['id'],field='context'))=='Unrelated background'
    assert json.loads(info(agent_name='Linus',history_index=0))['text']=='Unrelated old conversation'


def test_media_is_selected_by_task_inputs_and_explicit_reads(tmp_path):
    class MediaModel(Model):
        def generate(self,*args,**kwargs):
            self.calls.append(copy.deepcopy(kwargs))
            calls=[{'name':'read_file','arguments':{'path':'extra.png'},'call_id':'image'}] if len(self.calls)==1 else []
            return SimpleNamespace(content='' if calls else 'Inspected.',tool_calls=calls,finish_reason='stop',metadata={})
    model=MediaModel();office=Office(tmp_path,llm=model);office.new_project('Images')
    for name in ('input.png','unrelated.png','extra.png'):office.path(name).write_bytes(b'full-image-bytes')
    office.project['attachments']=[{'id':'u','path':'unrelated.png','name':'Unrelated','type':'image/png'}]
    task=office.create_task('Inspect input',state='backlog',input_paths=['input.png'])
    with office.lock:run=office._start(office.agents['Linus'],'Inspect declared input, then read extra.png','task',task['id'])
    office.pool.shutdown(wait=True)
    assert model.calls[0]['media']==[str(office.path('input.png'))]
    assert set(model.calls[1]['media'])=={str(office.path('input.png')),str(office.path('extra.png'))}
    assert 'unrelated.png' in model.calls[0]['system_prompt']  # index remains discoverable
