import json
import threading
from functools import partial
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from theoffice.engine import OfficeRooms
from theoffice.server import Handler, HERE, OfficeHTTPServer


def test_budget_updates_require_explicit_limits_and_project_scope(tmp_path):
    office = OfficeRooms(tmp_path, llm=object())
    a = office.create('Budget target', defer_kickoff=True)
    b = office.create('Selected room', defer_kickoff=True)
    handler = type('BudgetHandler', (Handler,), {'manager':office})
    server = OfficeHTTPServer(('127.0.0.1', 0), partial(handler, directory=str(HERE)))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    def post(data, route='project-budget'):
        req = Request(f'http://127.0.0.1:{server.server_port}/api/{route}',
                      data=json.dumps(data).encode(), headers={'Content-Type':'application/json'})
        try:
            with urlopen(req, timeout=5) as r: return r.status, json.load(r)
        except HTTPError as e: return e.code, json.load(e)
    try:
        assert post({'input_tokens':10, 'output_tokens':20})[0] == 400
        assert post({'project_id':a['id'], 'input_tokens':10})[0] == 400
        assert post({'project_id':a['id'], 'input_tokens':10, 'output_tokens':20})[0] == 200
        assert office.room(a['id']).spending_snapshot()['limits'] == dict(input_tokens=10, output_tokens=20)
        assert office.room(b['id']).spending_snapshot()['limits'] == dict(input_tokens=None, output_tokens=None)
        assert post({'project_id':a['id']})[0] == 400
        assert office.room(a['id']).spending_snapshot()['limits']['input_tokens'] == 10
        assert post({'project_id':a['id'], 'input_tokens':None, 'output_tokens':0})[0] == 200
        assert office.room(a['id']).spending_snapshot()['hold_reason'] == 'budget_exhausted'
        post({'project_id':a['id'], 'input_tokens':100, 'output_tokens':100})
        gate=office.room(a['id'])._spending_gate()
        with gate.reserve(input_tokens=10,output_tokens=10): pass
        assert post({'project_id':a['id']},'project-budget-ack')[0] == 400
        assert post({'project_id':a['id'],'reason':'provider_exceeded_reservation'},'project-budget-ack')[0] == 400
        assert post({'project_id':a['id'],'reason':'unknown_usage'},'project-budget-ack')[0] == 200
        assert office.room(a['id']).spending_snapshot()['charged'] == dict(input_tokens=10,output_tokens=10)
        assert office.selected == b['id']
    finally:
        server.shutdown(); server.server_close(); worker.join(2); office.shutdown()
