"""Integration checks use isolated rooms and a local fake inference client only."""
from types import SimpleNamespace
import pytest
from theoffice.engine import Office
from theoffice.pause_control import RunParked
from theoffice.inference_spend import ProjectTokenBudget


class FakeClient:
    def __init__(self, usage=None, error=None): self.usage, self.error, self.calls = usage, error, []
    def generate(self, *args, **kwargs):
        self.calls.append(kwargs)
        if self.error: raise self.error
        return SimpleNamespace(usage=self.usage, content='fake')


@pytest.fixture
def room(tmp_path):
    fake=FakeClient({'input_tokens':100,'output_tokens':10})
    office=Office(tmp_path, llm=fake)
    office.config['endpoints']=[{'id':'fake','name':'Fake','base_url':'https://example.invalid/v1','models':[]}]
    office.configure({'endpoint_id':'fake','model':'fake','reasoning':'off'})
    office.new_project('isolated',defer_kickoff=True)
    yield office,fake
    office.pool.shutdown(wait=True);office.preview_sites.shutdown()


def cfg(): return {'input_context_tokens':1000,'endpoint_id':'fake','model':'fake','reasoning':'off'}


def test_client_obtained_before_enabling_is_metered_dynamically(room):
    office,fake=room
    client=office.client(cfg())
    client.generate('before')
    assert 'max_output_tokens' not in fake.calls[-1]
    office.set_project_budget(3000,50000)
    client.generate('after')
    assert fake.calls[-1]['max_output_tokens']==16384
    assert office.spending_snapshot()['charged']=={'input_tokens':100,'output_tokens':10}
    assert office.snapshot()['project']['spending_budget']['limits']['input_tokens']==3000


def test_exhaustion_holds_without_pausing_and_budget_change_releases(room):
    office,fake=room;office.set_project_budget(500,50000)
    with pytest.raises(RunParked): office.client(cfg()).generate('request')
    assert not fake.calls and office.held() and not office.paused()
    assert office.project['spend_hold']['reason']=='budget_exhausted'
    office.set_project_budget(3000,50000)
    assert not office.held()
    office.client(cfg()).generate('request')
    assert len(fake.calls)==1


def test_unknown_usage_holds_and_requires_explicit_acknowledgement(room):
    office,fake=room;fake.usage=None;office.set_project_budget(3000,50000)
    office.client(cfg()).generate('request')
    state=office.spending_snapshot();assert state['hold_reason']=='unknown_usage'
    assert state['charged']['input_tokens']>=2048 and state['charged']['output_tokens']==16384
    office.set_project_budget(4000,60000)
    assert office.held()
    office.acknowledge_project_budget_usage()
    assert not office.held()


def test_failure_is_charged_and_parks_without_retry(room):
    office,fake=room;fake.error=RuntimeError('provider failure');office.set_project_budget(3000,50000)
    with pytest.raises(RunParked): office.client(cfg()).generate('request')
    assert len(fake.calls)==1 and office.held()
    assert office.spending_snapshot()['hold_reason']=='unknown_usage'


def test_ledger_authoritative_after_crash_and_missing_ledger_fails_closed(room):
    office,fake=room;gate=ProjectTokenBudget.for_project(office.workspace)
    gate.set_limit(input_tokens=0,output_tokens=50000)
    assert not office.project.get('spending_budget_configured')
    assert office.held()
    with pytest.raises(RunParked): office.client(cfg()).generate('request')
    office.set_project_budget(5000,50000)
    gate.ledger.unlink()
    assert office.spending_snapshot()['hold_reason']=='ledger_error' and office.held()
    with pytest.raises(RunParked): office.client(cfg()).generate('request')


def test_enabling_waits_for_unmetered_request_to_finish(room):
    import threading
    office,fake=room;entered=threading.Event();release=threading.Event()
    def blocking(*args, **kwargs):
        entered.set();assert release.wait(5);return SimpleNamespace(usage={'input_tokens':1,'output_tokens':1})
    fake.generate=blocking
    thread=threading.Thread(target=lambda:office.client(cfg()).generate('unmetered'));thread.start()
    assert entered.wait(5)
    try:
        with pytest.raises(ValueError,match='unmetered'): office.set_project_budget(10000,50000)
    finally: release.set();thread.join(5)
    assert not thread.is_alive()
    office.set_project_budget(10000,50000)


def test_provider_overrun_persists_hold_even_with_room_budget_remaining(room):
    office,fake=room;fake.usage={'input_tokens':9000,'output_tokens':5};office.set_project_budget(20000,50000)
    office.client(cfg()).generate('request')
    assert office.spending_snapshot()['hold_reason']=='provider_exceeded_reservation'
    assert ProjectTokenBudget.for_project(office.workspace).snapshot()['hold_reason']=='provider_exceeded_reservation'
    office.project.pop('spend_hold')  # simulate a crash before project snapshot persistence
    assert office.held()


def test_inaccessible_media_is_not_silently_unmetered(room):
    office,fake=room;office.set_project_budget(50000,50000)
    with pytest.raises(RunParked): office.client(cfg()).generate('request',media=['example.png'])
    assert not fake.calls and office.spending_snapshot()['hold_reason']=='input_bound_unavailable'


def test_check_connection_is_metered_in_project(room):
    office,fake=room;office.set_project_budget(1000000,50000)
    assert office.check_connection()=='fake'
    assert len(fake.calls)==1 and fake.calls[0]['max_output_tokens']==16384
    assert office.spending_snapshot()['charged']=={'input_tokens':100,'output_tokens':10}


def test_media_reserves_whole_known_context(room):
    office,fake=room;office.set_project_budget(100000,50000)
    from PIL import Image
    path=office.workspace/'example.png'; Image.new('RGB',(20,20)).save(path)
    values=dict(cfg(),context_tokens=50000)
    office.client(values).generate('request',media=[str(path)])
    import json
    records=[json.loads(x) for x in ProjectTokenBudget.for_project(office.workspace).ledger.read_text().splitlines()]
    assert next(x for x in records if x['kind']=='reserve')['input_tokens']>=50000


def test_local_png_without_advertised_window_is_counted(room):
    from PIL import Image
    import json
    office,fake=room;office.set_project_budget(2_000_000,50000)
    path=office.workspace/'render.png';Image.new('RGB',(1100,620)).save(path)
    office.client(cfg()).generate('request',media=[str(path)])
    records=[json.loads(x) for x in ProjectTokenBudget.for_project(office.workspace).ledger.read_text().splitlines()]
    reserved=next(x for x in records if x['kind']=='reserve')['input_tokens']
    assert reserved >= path.stat().st_size*4+4096 and reserved < 1100*620 and len(fake.calls)==1
