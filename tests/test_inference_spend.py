"""Offline tests of persistent, concurrent project spend reservations."""
import concurrent.futures
import json
import multiprocessing
from pathlib import Path

import pytest

from theoffice.inference_spend import BudgetExhausted, BudgetLedgerError, BudgetUsageUnknown, ProjectTokenBudget


def test_settle_provider_usage_and_cached_input_is_not_discounted(tmp_path):
    gate = ProjectTokenBudget.for_project(tmp_path)
    gate.set_limit(input_tokens=100, output_tokens=30)
    with gate.reserve(input_tokens=80, output_tokens=20) as ticket:
        ticket.settle({'prompt_tokens':40, 'completion_tokens':7, 'prompt_tokens_details':{'cached_tokens':32}, 'cache_creation_input_tokens':4})
    snap=gate.snapshot()
    assert snap['charged']=={'input_tokens':40,'output_tokens':7}
    assert snap['cached_input_tokens']==32 and snap['cache_write_input_tokens']==4 and snap['outstanding_calls']==0
    with gate.reserve(input_tokens=60,output_tokens=23) as ticket:
        ticket.settle({'input_tokens':0,'output_tokens':0})
    assert gate.snapshot()['charged']=={'input_tokens':40,'output_tokens':7}


def test_unknown_and_partial_usage_charge_reservation(tmp_path):
    gate=ProjectTokenBudget.for_project(tmp_path);gate.set_limit(input_tokens=100,output_tokens=40)
    with gate.reserve(input_tokens=30,output_tokens=10): pass
    assert gate.snapshot()['hold_reason']=='unknown_usage'
    with pytest.raises(BudgetUsageUnknown): gate.reserve(input_tokens=1,output_tokens=1)
    gate.acknowledge_unknown_usage()
    with gate.reserve(input_tokens=30,output_tokens=10) as ticket: ticket.settle({'input_tokens':3})
    snap=gate.snapshot()
    assert snap['charged']=={'input_tokens':33,'output_tokens':20}
    assert snap['missing_usage_calls']==2 and snap['hold_reason']=='unknown_usage'
    gate.set_limit(input_tokens=200,output_tokens=100)
    assert gate.snapshot()['hold_reason']=='unknown_usage'


def test_concurrent_reservations_do_not_oversubscribe(tmp_path):
    gate=ProjectTokenBudget.for_project(tmp_path);gate.set_limit(input_tokens=100,output_tokens=100)
    def attempt(_):
        try: return gate.reserve(input_tokens=30,output_tokens=30)
        except BudgetExhausted: return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool: tickets=list(pool.map(attempt,range(16)))
    accepted=[t for t in tickets if t]
    assert len(accepted)==3 and gate.snapshot()['outstanding']=={'input_tokens':90,'output_tokens':90}
    for t in accepted: t.settle(None)


def _child_reserve(path):
    ProjectTokenBudget.for_project(path).reserve(input_tokens=60,output_tokens=10)


def test_abandoned_reservation_survives_restart(tmp_path):
    gate=ProjectTokenBudget.for_project(tmp_path);gate.set_limit(input_tokens=100,output_tokens=20)
    process=multiprocessing.Process(target=_child_reserve,args=(str(tmp_path),));process.start();process.join(10)
    assert process.exitcode==0
    fresh=ProjectTokenBudget(tmp_path)
    assert fresh.snapshot()['outstanding']=={'input_tokens':60,'output_tokens':10}
    with pytest.raises(BudgetExhausted): fresh.reserve(input_tokens=50,output_tokens=1)


def test_actual_over_reservation_is_charged_and_blocks(tmp_path):
    gate=ProjectTokenBudget.for_project(tmp_path);gate.set_limit(input_tokens=100,output_tokens=20)
    with gate.reserve(input_tokens=50,output_tokens=10) as ticket: ticket.settle({'input_tokens':101,'output_tokens':5})
    assert gate.snapshot()['charged']['input_tokens']==101
    with pytest.raises(BudgetExhausted): gate.reserve(input_tokens=1,output_tokens=1)


def test_torn_record_fails_closed(tmp_path):
    gate=ProjectTokenBudget.for_project(tmp_path);gate.set_limit(input_tokens=100,output_tokens=100)
    with gate.ledger.open('ab') as f: f.write(b'{"kind":"reserve"')
    with pytest.raises(BudgetLedgerError): gate.reserve(input_tokens=1,output_tokens=1)


def test_ledger_only_contains_structured_numeric_data(tmp_path):
    gate=ProjectTokenBudget.for_project(tmp_path);gate.set_limit(input_tokens=100,output_tokens=100)
    with gate.reserve(input_tokens=10,output_tokens=10) as ticket:
        ticket.settle({'input_tokens':5,'output_tokens':2,'response':'secret prompt and API key'})
    ledger=gate.ledger.read_text(); assert 'secret' not in ledger
    assert [json.loads(line)['kind'] for line in ledger.splitlines()]==['limit','reserve','settle']


def _cross_process_attempt(path, start, results):
    start.wait()
    try:
        ProjectTokenBudget.for_project(path).reserve(input_tokens=30,output_tokens=30)
        results.put(True)
    except BudgetExhausted: results.put(False)


def test_cross_process_reservations_are_atomic(tmp_path):
    gate=ProjectTokenBudget.for_project(tmp_path);gate.set_limit(input_tokens=100,output_tokens=100)
    ctx=multiprocessing.get_context('spawn'); start=ctx.Event(); results=ctx.Queue()
    children=[ctx.Process(target=_cross_process_attempt,args=(str(tmp_path),start,results)) for _ in range(6)]
    for child in children: child.start()
    start.set()
    outcomes=[results.get(timeout=20) for _ in children]
    for child in children: child.join(20); assert child.exitcode==0
    assert sum(outcomes)==3
    assert gate.snapshot()['outstanding']=={'input_tokens':90,'output_tokens':90}


def test_metadata_and_ui_snapshot(tmp_path):
    gate=ProjectTokenBudget.for_project(tmp_path);gate.set_limit(input_tokens=20,output_tokens=10)
    with gate.reserve(input_tokens=10,output_tokens=8,metadata={'run_id':'run1','endpoint_id':'relay','model':'gpt-6-luna','purpose':'task','task_id':3}) as ticket:
        snap=gate.snapshot()
        assert snap['reserved']=={'input_tokens':10,'output_tokens':8}
        assert snap['remaining']=={'input_tokens':10,'output_tokens':2} and snap['hold_reason'] is None
        ticket.settle({'input_tokens':5,'output_tokens':2})
    assert 'run1' in gate.ledger.read_text()
    with pytest.raises(ValueError): gate.reserve(input_tokens=1,output_tokens=1,metadata={'prompt':'secret'})
    with pytest.raises(ValueError): gate.reserve(input_tokens=1,output_tokens=1,metadata={'endpoint':'https://secret.example'})
    gate.set_limit(input_tokens=0,output_tokens=None)
    assert gate.snapshot()['hold_reason']=='budget_exhausted'
