"""Isolated reception with a deterministic tool-using model; no external inference."""
import json
import sys
import tempfile
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import OfficeRooms
from theoffice.server import Handler, HERE, OfficeHTTPServer


class Model:
    def generate(self, *args, **kwargs):
        time.sleep(1.5 if any(m.get('role') == 'user' and 'Stop test' in m.get('content', '') for m in kwargs['messages']) else .15)
        history = kwargs['messages']
        results = [m for m in history if m['role'] == 'tool']
        if not results:
            calls = [dict(name='search_projects', arguments={'query': 'orbital'}, call_id='search')]
            text = ''
        elif len(results) == 1:
            pid = json.loads(results[0]['content'])['items'][0]['id']
            calls = [dict(name='inspect_room', arguments={'project_id': pid, 'section': 'tasks'}, call_id='inspect')]
            text = ''
        else:
            calls = []
            followup = any(m['role'] == 'assistant' and 'navigation blocker' in (m.get('content') or '') for m in history)
            text = 'The same project has a navigation blocker.' if followup else '**Orbital archive**, Floor 1, Room 101, has a navigation blocker recorded by Mara. It is closed; you can consult its history.'
        return SimpleNamespace(content=text, tool_calls=calls, finish_reason='stop')


with tempfile.TemporaryDirectory() as tmp:
    manager = OfficeRooms(tmp, llm=Model())
    manager.base.config['endpoints'][0]['models'] = [manager.base.config['model']]
    first = manager.create('Orbital archive', 'An orbital navigation project.')['id']
    room = manager.room(first)
    room.create_task('Navigation blocker', owner='Mara', state='backlog')['error'] = 'Navigation blocked'
    room.close_project()
    manager.create('Current room', 'Keep the selected room unchanged.')
    Handler.manager = manager
    server = OfficeHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(HERE)))
    print(server.server_port, flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        manager.shutdown()
