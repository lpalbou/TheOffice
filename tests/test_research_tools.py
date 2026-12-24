"""Internet research is usable in existing rooms, read-only phases and paused continuations."""
import copy
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from abstractcore.tools import common_tools
from theoffice.collaboration_policy import allowed_tools
from theoffice.context_packets import team_rules
from theoffice.engine import Office, SLOW_TOOLS
from theoffice.research_tools import PAGE_CHARS, RESEARCH_TOOLS


class Model:
    def __init__(self): self.calls=[]
    def generate(self, *args, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        return SimpleNamespace(content='Research complete', tool_calls=[], finish_reason='stop', metadata={})


@pytest.fixture
def room(tmp_path):
    office=Office(tmp_path, llm=Model()); office.new_project('Research')
    yield office
    office.pool.shutdown(wait=True); office.preview_sites.shutdown()


@pytest.mark.parametrize('name', ['Theo','Mara','Ada','Linus','Riley'])
@pytest.mark.parametrize('kind', ['task','chat','consultation','dm','meeting','review','peer_review','architecture_review'])
def test_research_in_every_work_and_read_only_phase(room, name, kind):
    assert RESEARCH_TOOLS <= allowed_tools(room.agents[name], dict(kind=kind))
    assert RESEARCH_TOOLS <= room.tools_for(room.agents[name], {}).keys()
    assert RESEARCH_TOOLS <= SLOW_TOOLS
    assert 'program_network_enabled' in team_rules(name)


@pytest.mark.parametrize('kind', ['audit','orchestration'])
def test_manager_coordination_can_check_primary_sources(room,kind):
    assert RESEARCH_TOOLS <= allowed_tools(room.agents['Theo'],dict(kind=kind))


def test_legacy_custom_profiles_are_upgraded_without_resuming(room):
    room.pause_project(); pid=room.project['id']
    room.agents['Mara']['personality']='Custom research preferences'
    room._save()
    path=room.workspace / '.office.json'; saved=json.loads(path.read_text())
    saved.pop('research_tools_version'); saved['agents'].pop('Cleo')   # a room saved before the research tools has its five teammates
    for agent in saved['agents'].values(): agent['tools']=['project_info']
    path.write_text(json.dumps(saved))
    room.open_project(pid)
    assert room.paused() and not room.injected_llm.calls
    assert room.agents['Mara']['personality']=='Custom research preferences'
    assert list(room.agents)==['Theo','Ada','Linus','Mara','Riley']
    for agent in room.agents.values():
        assert set(agent['tools']) == {'project_info'} | RESEARCH_TOOLS
    assert json.loads(path.read_text())['research_tools_version']==1


def test_fetch_full_source_once_and_page_immutable_content_without_program_network(room):
    tools=room.tools_for(room.agents['Mara'], {})
    text='Reference information\n' * 3000
    room.project['program_network_enabled']=False
    with patch.object(common_tools,'fetch_url',return_value=dict(success=True,content=text,url='https://example.org/docs',status_code=200)) as fetch:
        first=json.loads(tools['fetch_url'](url='https://example.org/docs'))
        parts=[first['content']]; page=first
        while page['next_start_char'] is not None:
            page=json.loads(tools['fetch_url'](source_id=first['source_id'],start_char=page['next_start_char']))
            parts.append(page['content'])
        assert ''.join(parts)==text
        assert len(first['content'])==PAGE_CHARS
        fetch.assert_called_once_with(url='https://example.org/docs',method='GET',timeout=30,render_js='auto',include_full_content=True)
    assert room.project['program_network_enabled'] is False
    assert json.loads((room.workspace / first['complete_response_path']).read_text())['response']['content']==text
    with pytest.raises(ValueError): tools['fetch_url'](source_id='../outside')
    with pytest.raises(ValueError): tools['fetch_url'](source_id=first['source_id'],url='https://another.org')


@pytest.mark.parametrize('name', ['web_search','skim_websearch','skim_url','fetch_url'])
def test_actual_tool_dispatch_reports_source_failure_without_claiming_no_internet(room,name):
    tools=room.tools_for(room.agents['Ada'],{})
    args=dict(query='interface references') if 'search' in name else dict(url='https://example.org')
    with patch.object(common_tools,name,return_value=dict(success=False,error='HTTP 403 from this site')):
        result=json.loads(tools[name](**args))
    assert result['success'] is False and '403' in result['error']


@pytest.mark.parametrize('url',['file:///etc/passwd','ftp://example.org','https://user:password@example.org'])
def test_fetch_is_public_http_get_only(room,url):
    with pytest.raises(ValueError): room.tools_for(room.agents['Mara'],{})['fetch_url'](url=url)


def test_real_http_reader_and_skim_on_repository_manifest(room):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            data=b'[package]\nname = "real-repository"\nversion = "1.0.0"\n'
            self.send_response(200); self.send_header('Content-Type','text/plain')
            self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        def log_message(self,*args): pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    tools=room.tools_for(room.agents['Mara'],{})
    url=f'http://127.0.0.1:{server.server_port}/Cargo.toml'
    try:
        # The production reader intentionally blocks private destinations. Only
        # this in-process fixture is exempted so HTTP parsing stays deterministic.
        with patch.object(common_tools,'fetch_url_guard_destination',return_value=None), patch('abstractcore.tools.fetch_url_ssrf.fetch_url_guard_destination',return_value=None):
            fetched=json.loads(tools['fetch_url'](url=url,render_js='never'))
            assert fetched['success'] and 'real-repository' in fetched['content']
            skimmed=json.loads(tools['skim_url'](url=url))
            assert skimmed['success'] and 'real-repository' in json.dumps(skimmed)
    finally: server.shutdown();server.server_close();thread.join(2)


def test_slow_research_does_not_block_pause_or_start_another_inference(room):
    entered=threading.Event(); release=threading.Event()
    def fetch(**kwargs):
        entered.set(); assert release.wait(5)
        return dict(success=True,content='Verified primary source')
    def generate(*args,**kwargs):
        room.injected_llm.calls.append(kwargs)
        return SimpleNamespace(content='',tool_calls=[dict(name='fetch_url',arguments=dict(url='https://example.org/docs'),call_id='research-1')],finish_reason='tool_calls',metadata={})
    room.injected_llm.generate=generate
    with patch.object(common_tools,'fetch_url',side_effect=fetch):
        rid=room.start_chat('Mara','Verify the repository source')
        try:
            assert entered.wait(3)
            with room.lock: room.pause_project()
        finally: release.set()
        deadline=time.monotonic()+5
        while time.monotonic()<deadline and room.runs[rid]['status']!='parked': time.sleep(.01)
        assert room.runs[rid]['status']=='parked'
        assert len(room.injected_llm.calls)==1
        history=room.runs[rid]['continuation']['history']
        assert history[-1]['role']=='tool' and 'Verified primary source' in history[-1]['content']


def test_search_results_without_a_followable_url_are_dropped_and_counted(room, monkeypatch):
    """DuckDuckGo sometimes returns an opaque relative redirect (/go/v1/...) that nothing resolves. AbstractCore's
    web_search leaves such results out and counts them since 2.43.1 (the office filtered them itself until then):
    the office's tool passes that answer on unchanged."""
    import sys, types
    from theoffice.research_tools import build_research_tools

    class FakeDDGS:
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def text(self, query, **kwargs):
            return [{'title': 'Flowcharts', 'href': '/go/v1/AQaTCmIwRkj4axtD', 'body': 'redirect'},
                    {'title': 'Docs', 'href': 'https://mermaid.js.org/', 'body': 'Mermaid documentation'}]

    monkeypatch.setitem(sys.modules, 'ddgs', types.SimpleNamespace(DDGS=FakeDDGS))
    out = json.loads(build_research_tools(room)['web_search']('mermaid flowchart', num_results=2))
    assert [r['url'] for r in out['results']] == ['https://mermaid.js.org/'] and out['dropped_results'] == 1
    assert any('no usable URL' in w for w in out['warnings'])
