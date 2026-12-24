"""Endpoint capacities are independent, editable, persistent, and have no arbitrary ceiling."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

import pytest
from theoffice.engine import Office
from theoffice.inference_pool import Pools


def test_endpoints_and_routes_on_one_host_have_independent_queues():
    pools=Pools()
    cloud=dict(endpoint_id='cloud',base_url='http://host/v1',server_slots=20)
    local=dict(endpoint_id='local',base_url='http://host/v1',server_slots=3)
    a=pools.server_for_config(cloud);b=pools.server_for_config(local)
    assert a is not b
    assert a is pools.server_for_config(dict(cloud,model='other-model'))
    with ExitStack() as held:
        for _ in range(3):held.enter_context(b.reserve(0))
        assert not b._fits(0)
        with a.reserve(0): assert a._fits(0)
        assert pools.endpoint_state(cloud)==dict(active=0,queued=0,limit=20)
        assert pools.endpoint_state(local)==dict(active=3,queued=0,limit=3)
    assert pools.server_for_config(dict(base_url='http://host/a')) is not pools.server_for_config(dict(base_url='http://host/b'))


def test_twenty_actual_simultaneous_reservations_and_no_hidden_eight_limit():
    pools=Pools();cfg=dict(endpoint_id='relay',server_slots=20)
    pool=pools.server_for_config(cfg);release=threading.Event();all_entered=threading.Event();lock=threading.Lock();count=0
    def request():
        nonlocal count
        with pool.reserve(0):
            with lock:
                count+=1
                if count==20:all_entered.set()
            assert release.wait(5)
    with ThreadPoolExecutor(max_workers=20) as workers:
        jobs=[workers.submit(request) for _ in range(20)]
        try:
            assert all_entered.wait(3)
            assert pools.endpoint_state(cfg)==dict(active=20,queued=0,limit=20)
        finally:release.set()
        for job in jobs:job.result(3)


def test_raising_limit_wakes_existing_waiter_without_releasing_held_request_or_deadlock():
    pools=Pools();cfg=dict(endpoint_id='local',server_slots=1);pools.configure_endpoint(cfg)
    pool=pools.server_for_config(cfg);owner_lock=threading.Lock();waiting=threading.Event();admitted=threading.Event()
    def on_wait(holders):
        waiting.set()
        with owner_lock:pass
    def request():
        with pool.reserve(0,on_wait=on_wait,poll=.01):admitted.set()
    with pool.reserve(0):
        with owner_lock:
            worker=threading.Thread(target=request,daemon=True);worker.start();assert waiting.wait(2)
            pools.configure_endpoint(dict(cfg,server_slots=3))
            # A stale run's old captured capacity cannot undo the owner's edit.
            assert pools.server_for_config(cfg).slots==3
        assert admitted.wait(2)
        worker.join(2);assert not worker.is_alive()


def test_reducing_limit_keeps_current_calls_and_holds_new_work():
    pools=Pools();cfg=dict(endpoint_id='local',server_slots=3);pool=pools.server_for_config(cfg)
    with ExitStack() as held:
        for _ in range(3):held.enter_context(pool.reserve(0))
        pools.configure_endpoint(dict(cfg,server_slots=1))
        assert len(pool.holders())==3 and not pool._fits(0)
    with pool.reserve(0):assert not pool._fits(0)


@pytest.mark.parametrize('limit',[None,1,2,3,20,360,1000])
def test_capacity_is_user_defined_persisted_and_does_not_reset_models_keys_or_room_state(tmp_path,limit):
    office=Office(tmp_path,llm=object());office.new_project('Capacity')
    endpoint=office.config['endpoints'][0];endpoint['models']=['kept-model'];office._set_endpoint_key(endpoint['id'],endpoint['base_url'],'fixture-key')
    office.agents['Theo']['busy']=True
    try:
        office.save_endpoint(dict(id=endpoint['id'],max_concurrent_requests=limit))
        assert not office.paused() and office.agents['Theo']['busy']
        assert endpoint['models']==['kept-model']
        assert office.credential(dict(endpoint_id=endpoint['id'],base_url=endpoint['base_url']))=='fixture-key'
        saved=json.loads((tmp_path/'.settings.json').read_text())
        assert saved['endpoints'][0]['max_concurrent_requests']==limit
        profile=office.inference_config(dict(endpoint_id=endpoint['id'],base_url=endpoint['base_url'],server_slots=1))
        assert office.inference.server_for_config(profile).slots==limit
    finally:office.agents['Theo']['busy']=False;office.pool.shutdown();office.preview_sites.shutdown();office.concierge.shutdown()
    restored=Office(tmp_path,llm=object())
    try:assert restored.config['endpoints'][0]['max_concurrent_requests']==limit
    finally:restored.pool.shutdown();restored.preview_sites.shutdown();restored.concierge.shutdown()


@pytest.mark.parametrize('limit',[0,-1,True,False,1.5,'20'])
def test_invalid_limit_is_rejected_without_mutation(tmp_path,limit):
    office=Office(tmp_path,llm=object());endpoint=office.config['endpoints'][0]
    before=json.dumps(endpoint,sort_keys=True)
    try:
        with pytest.raises(ValueError):office.save_endpoint(dict(id=endpoint['id'],max_concurrent_requests=limit))
        assert json.dumps(endpoint,sort_keys=True)==before
    finally:office.pool.shutdown();office.preview_sites.shutdown();office.concierge.shutdown()
