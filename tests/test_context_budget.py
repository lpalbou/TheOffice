import copy
import json
import time
from types import SimpleNamespace
from theoffice.context_budget import Budgets, select_history
from theoffice.engine import Office, OfficeRooms
from theoffice.context_packets import request_metrics


def test_lossless_selection_keeps_whole_tool_turns_and_pages(tmp_path):
    history=[{'role':'user','content':'Build the task'}]
    for i in range(8):
        history += [{'role':'assistant','content':'inspect','tool_calls':[{'id':str(i),'type':'function','function':{'name':'read_file','arguments':'{}'}}]},
                    {'role':'tool','name':'read_file','tool_call_id':str(i),'content':str(i)*20000}]
    original=copy.deepcopy(history);run={'id':'r'}
    selected,index=select_history(history,'Build the task',run,lambda h:len(json.dumps(h))<26000)
    assert history==original and run['context_records']==original
    assert selected[-1]['role']=='tool' and selected[-2]['tool_calls'][0]['id']==selected[-1]['tool_call_id']
    assert len(json.dumps(selected))<26000 and len(index)==17


def test_rejected_capacity_is_remembered_per_host_model_and_restart(tmp_path):
    budgets=Budgets(tmp_path);cfg=dict(base_url='http://local:8100/v1',model='a',input_context_tokens=32768)
    adjusted=budgets.reject(cfg,'oMLX prefill memory guard rejected this prompt',30000)
    assert adjusted['input_context_tokens']==15000
    assert Budgets(tmp_path).apply(cfg)['input_context_tokens']==15000
    assert budgets.apply(dict(cfg,model='b'))['input_context_tokens']==32768
    assert budgets.reject(cfg,'API key required',10000) is None


def test_large_tool_result_continues_without_resending_it(tmp_path):
    class Model:
        calls=[]
        def generate(self,*args,**kwargs):
            self.calls.append(copy.deepcopy(kwargs))
            return SimpleNamespace(content='Reading' if len(self.calls)==1 else 'Completed.',tool_calls=[dict(name='read_file',arguments={'path':'large.txt'},call_id='read')] if len(self.calls)==1 else [],finish_reason='stop',metadata={})
    model=Model();o=Office(tmp_path,llm=model);o.new_project('Budget')
    # Deliberately fill the 100k conversation used by this regression, independent of provider defaults.
    o.config['endpoints'][0]['model_contexts'] = {o.run_config()['model']: 100000}
    payload='Exact file evidence\n'*30000;o.path('large.txt').write_text(payload)
    try:
        from unittest.mock import patch
        with patch('theoffice.engine.common_tools.read_file',return_value=payload):
            with o.lock:run=o._start(o.agents['Linus'],'Inspect large.txt using focused line ranges.','chat')
            o.pool.shutdown(wait=True)
        assert run['status']=='completed',run.get('error')
        assert len(model.calls)==2
        assert 'Budget continuation' in json.dumps(model.calls[-1]['messages'])
        assert request_metrics(model.calls[-1]['messages'],model.calls[-1]['system_prompt'],model.calls[-1]['tools'])['estimated_input_tokens']<=run['configuration']['input_context_tokens']
        assert any('Exact file evidence' in str(m) for m in run['context_records'])
        assert all('context_records' not in r for r in o.snapshot()['runs'])
        info=o.tools_for(o.agents['Linus'],{})['project_info']
        index=next(i for i,m in enumerate(run['context_records']) if m.get('role')=='tool')
        first=json.loads(info(run_id=run['id'],context_index=index))
        assert first['characters']>12000 and first['next_start_char']==12000
        second=json.loads(info(run_id=run['id'],context_index=index,start_char=12000))
        assert second['text']!=first['text']
    finally:o.pool.shutdown();o.preview_sites.shutdown()


def test_floor_pause_resume_membership_persists_and_manual_override_is_respected(tmp_path):
    manager=OfficeRooms(tmp_path,llm=object())
    try:
        ids=[manager.create('Room '+str(i),defer_kickoff=True)['id'] for i in range(4)]
        manager.room(ids[0]).pause_project()
        manager.floor_control('floor-1','pause')
        assert all(manager.room(pid).paused() for pid in ids)
        # Duplicate pause must retain the original membership.
        manager.floor_control('floor-1','pause')
        manager.room(ids[1]).pause_project() # explicit manual pause opts out of bulk resume
        manager.shutdown()
        manager=OfficeRooms(tmp_path,llm=object())
        result=manager.floor_control('floor-1','resume')
        assert set(result['changed'])==set(ids[2:])
        assert manager.room(ids[0]).paused() and manager.room(ids[1]).paused()
        assert not manager.room(ids[2]).paused()
        manager.floor_control('floor-1','activate')
        assert all(not manager.room(pid).paused() for pid in ids)
        manager.room(ids[3]).close_project()
        manager.floor_control('floor-1','pause')
        manager.floor_control('floor-1','activate')
        assert manager.room(ids[3]).closed()
        with __import__('pytest').raises(ValueError):manager.floor_control('floor-missing','pause')
    finally:manager.shutdown()


def test_memory_rejection_retries_with_a_smaller_prompt_and_keeps_power_on(tmp_path):
    class Model:
        def __init__(self):self.calls=[]
        def generate(self,*args,**kwargs):
            self.calls.append(copy.deepcopy(kwargs))
            if len(self.calls)==2:raise RuntimeError('OpenAI-compatible server API error (400): oMLX prefill memory guard rejected this prompt')
            return SimpleNamespace(content='Evidence note. '*7000 if len(self.calls)==1 else 'Finished after budget continuation.',tool_calls=[dict(name='read_file',arguments={'path':'small.txt'},call_id='read')] if len(self.calls)==1 else [],finish_reason='stop',metadata={})
    model=Model();o=Office(tmp_path,llm=model);o.new_project('Adaptive budget');o.path('small.txt').write_text('Small evidence')
    try:
        with o.lock:run=o._start(o.agents['Linus'],'Complete this focused task.','chat')
        o.pool.shutdown(wait=True)
        assert run['status']=='completed',run.get('error')
        assert len(model.calls)==3
        sizes=[request_metrics(c['messages'],c['system_prompt'],c['tools'])['estimated_input_tokens'] for c in model.calls]
        assert sizes[2]<sizes[1]*.8
        assert run['configuration']['input_context_tokens']<32768 and run['budget_retries']==1
        assert not o.power_status()['dark']
        assert Budgets(tmp_path).apply(run['configuration'])['input_context_tokens']==run['configuration']['input_context_tokens']
        assert any(t['kind']=='budget_adjustment' for t in run['trace'])
    finally:o.pool.shutdown();o.preview_sites.shutdown()


def test_server_context_count_caps_the_learned_window_and_can_be_reset(tmp_path):
    b=Budgets(tmp_path);cfg=dict(base_url='u',model='m',input_context_tokens=245760,response_headroom_tokens=16384,context_tokens=262144)
    adjusted=b.reject(cfg,'request exceeds the context window: prompt (155034 tokens) leaves no room to answer in the context (131072)',150000)
    assert adjusted['context_tokens']==131072 and adjusted['input_context_tokens']==75000
    b.reset(cfg);assert b.apply(cfg)['input_context_tokens']==245760
    assert b.reject(cfg,'oMLX prefill memory guard rejected this prompt',2000) is None # cannot reduce a tiny prompt by dropping history


def test_endpoint_concurrency_setting_persists_and_rejects_invalid_values(tmp_path):
    import pytest
    o=Office(tmp_path,llm=object())
    try:
        e=o.config['endpoints'][0]
        saved=o.save_endpoint(dict(id=e['id'],max_concurrent_requests=3))
        assert saved['max_concurrent_requests']==3
        assert o.run_config()['server_slots']==3
        for value in (0,-1,True,'2',2.5):
            with pytest.raises(ValueError):o.save_endpoint(dict(id=e['id'],max_concurrent_requests=value))
        assert o.config['endpoints'][0]['max_concurrent_requests']==3
        restored=Office(tmp_path,llm=object())
        try:assert restored.config['endpoints'][0]['max_concurrent_requests']==3
        finally:restored.pool.shutdown();restored.preview_sites.shutdown()
    finally:o.pool.shutdown();o.preview_sites.shutdown()
