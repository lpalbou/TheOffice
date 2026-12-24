"""A network grant must not become access to Office's owner control plane."""
import json
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

import pytest
from abstractcore.tools.sandbox import KIND_MACOS,host_sandbox_kind
from theoffice.engine import OfficeRooms
from theoffice.server import Handler,HERE,OfficeHTTPServer
import theoffice.programs as programs


@pytest.fixture
def setup_boundary(tmp_path):
    app=OfficeRooms(tmp_path,llm=object())
    a=app.room(app.create('A')['id']);b=app.room(app.create('B')['id'])
    b.path('private.txt').write_text('OTHER_ROOM_PRIVATE_FIXTURE')
    handler=type('BoundaryHandler',(Handler,),{'manager':app})
    owner=OfficeHTTPServer(('127.0.0.1',0),partial(handler,directory=str(HERE)))
    app.base.preview_sites.office_origins[:]=[f'http://127.0.0.1:{owner.server_port}']
    class LAN(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200);self.end_headers();self.wfile.write(b'LAN_AVAILABLE')
        def log_message(self,*args):pass
    lan=ThreadingHTTPServer(('127.0.0.1',0),LAN)
    threads=[threading.Thread(target=s.serve_forever,daemon=True) for s in (owner,lan)]
    for thread in threads:thread.start()
    private=f'http://127.0.0.1:{owner.server_port}/api/artifact-text?project_id={b.project["id"]}&path=private.txt'
    preview=b.preview_url('private.txt')
    a.path('probe.py').write_text(
        'import urllib.request\n'
        f'for url in {repr([private,preview])}:\n'
        ' try:\n'
        '  urllib.request.urlopen(url,timeout=2).read()\n'
        '  raise RuntimeError("Office boundary escaped")\n'
        ' except (OSError,urllib.error.URLError): print("OFFICE_BLOCKED")\n'
        f'print(urllib.request.urlopen("http://127.0.0.1:{lan.server_port}/",timeout=2).read().decode())\n')
    yield app,a,b,owner
    for server in (owner,lan):server.shutdown();server.server_close()
    for thread in threads:thread.join(2)
    app.shutdown()


@pytest.mark.skipif(host_sandbox_kind()!=KIND_MACOS,reason='Port-specific network enforcement currently uses macOS sandbox-exec')
def test_actual_program_build_and_agent_command_cannot_reach_office_but_can_reach_lan(setup_boundary):
    app,a,b,owner=setup_boundary
    ports=a.protected_office_ports()
    assert owner.server_port in ports
    report=programs.run(a.workspace,dict(command='python3 probe.py',build_command='python3 probe.py'),network_enabled=True,protected_ports=ports)
    for result in (report,report['build']):
        assert result['exit_code']==0,result
        assert result['stdout'].count('OFFICE_BLOCKED')==2,result
        assert 'LAN_AVAILABLE' in result['stdout'],result
        assert 'OTHER_ROOM_PRIVATE_FIXTURE' not in json.dumps(result)
    a.project['program_network_enabled']=True
    run=dict(kind='task',agent='Linus',id='shell',cancel=False)
    shell=json.loads(a.tools_for(a.agents['Linus'],run)['execute_command']('python3 probe.py'))
    assert shell['exit_code']==0 and shell['stdout'].count('OFFICE_BLOCKED')==2 and 'LAN_AVAILABLE' in shell['stdout'],shell


def test_port_policy_fails_closed_on_sandbox_without_port_filters(tmp_path):
    from unittest.mock import patch
    from types import SimpleNamespace
    fake=SimpleNamespace(refuses=False,label='test sandbox',kind='unsupported',wrap=lambda *a,**k:(['wrapped-command'],{}))
    with patch('theoffice.programs.sandbox_for_tool_call',return_value=fake):
        result=programs._execute(['/bin/sh','-c','true'],tmp_path,'',1,network_enabled=True,protected_ports=[8780])
    assert result['exit_code'] is None and 'cannot enforce Office network boundaries' in result['error']
