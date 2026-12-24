import copy
import pytest
from theoffice.engine import Office
from theoffice.model_context import context_config, native_capacities
from theoffice.context_packets import request_metrics, check_context


def test_loaded_capacity_and_instance_name():
    data={'models':[{'type':'llm','key':'qwen','max_context_length':262144,
                     'loaded_instances':[{'id':'served-name','config':{'context_length':118016}}]}]}
    caps=native_capacities(data,{'served-name','qwen','other'})
    assert caps['served-name']['tokens']==118016 and 'other' not in caps
    cfg=context_config({'model_context_capacities':caps},'served-name')
    assert cfg['input_context_tokens']==101632
    assert context_config({'model_context_capacities':caps,'model_contexts':{'qwen':'max'}},'qwen')['input_context_tokens']==101632
    assert cfg['response_headroom_tokens']==16384
    assert context_config({'model_context_capacities':caps,'model_contexts':{'qwen':4096}},'qwen')['input_context_tokens']==4096
    assert context_config({'model_context_capacities':caps,'model_contexts':{'qwen':262144}},'qwen')['input_context_tokens']==101632
    assert context_config({},'unknown')['input_context_tokens']==120000
    assert context_config({'model_contexts':{'unknown':'max'}},'unknown')['input_context_tokens']==120000
    assert context_config({'model_context_capacities':caps,'model_limits':{'qwen':64000}},'qwen')['context_tokens']==64000


def test_pair_settings_persist_and_active_snapshot_does_not_change(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Presets')
    first=office.config['endpoints'][0];first['models']=['same'];office.configure({'model':'same','reasoning':'off'})
    second=office.save_endpoint({'name':'Second','base_url':'http://second.local/v1'})
    office.config['endpoints'][-1]['models']=['same']
    try:
        office.save_endpoint({'id':first['id'],'model_contexts':{'same':8192}})
        office.save_endpoint({'id':second['id'],'model_contexts':{'same':65536}})
        office.set_agent('Linus',endpoint_id=second['id'],model='same')
        assert office.run_config()['input_context_tokens']==8192
        assert office.run_config(office.agents['Linus'])['input_context_tokens']==65536
        snapshot=copy.deepcopy(office.run_config())
        office.save_endpoint({'id':first['id'],'model_contexts':{'same':'max'}})
        assert snapshot['input_context_tokens']==8192
        assert office.run_config()['context_policy']=='max'
        for invalid in (True,0,12345,'32k',None):
            with pytest.raises(ValueError):office.save_endpoint({'id':first['id'],'model_contexts':{'same':invalid}})
    finally:office.pool.shutdown()
    restored=Office(tmp_path,llm=object())
    try:assert restored.config['endpoints'][-1]['model_contexts']['same']==65536
    finally:restored.pool.shutdown()


def test_explicit_input_budget_and_no_truncation():
    messages=[{'role':'user','content':'distinct words in a long request. '*3000}];original=copy.deepcopy(messages)
    metrics=request_metrics(messages,'',[],118016,4096,16384)
    with pytest.raises(ValueError,match='input budget'):check_context(metrics)
    assert messages==original
