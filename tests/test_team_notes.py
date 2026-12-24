"""Team notes on the whiteboard reach every teammate: the latest three in PROJECT STATUS, all through project_info."""
import json

import pytest

from theoffice.context_packets import NOTE_TEXT, STATUS_LIMIT, status_digest
from theoffice.engine import Office


@pytest.fixture
def room(tmp_path):
    o = Office(tmp_path, llm=object()); o.new_project('Notes')
    yield o
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def notes():
    return [dict(agent='Theo', text='Assigned #1: Architecture to Mara.', time='2026-12-11T00:01:00+00:00'),
            dict(agent='Mara', text='All modules are ES modules under js/; no bundler.', time='2026-12-11T00:02:00+00:00'),
            dict(agent='Ada', text='Palette lives in js/theme.js only: ' + 'x' * 400, time='2026-12-11T00:03:00+00:00'),
            dict(agent='Linus', text='#4 is ready for independent verification.', time='2026-12-11T00:04:00+00:00'),
            dict(agent='Linus', text='High scores use localStorage key lumen:v1:scores.', time='2026-12-11T00:05:00+00:00'),
            dict(agent='Riley', text='QA hook: window.__lumen.snapshot() is read-only.', time='2026-12-11T00:06:00+00:00')]


def test_the_latest_three_team_notes_are_a_block_of_project_status(room):
    o = room
    plain = status_digest(o.project, o.tasks, o.agents, [], o.workspace)
    assert 'Team notes' not in plain and len(plain) <= STATUS_LIMIT
    text = status_digest(o.project, o.tasks, o.agents, [], o.workspace, notes=notes())
    assert text.startswith(plain)
    block = text[len(plain):].strip().splitlines()
    assert block[0].startswith('Team notes (whiteboard, latest 3 of 4')
    assert [line.split(',')[0] for line in block[1:]] == ['- Ada', '- Linus', '- Riley']   # office echoes of the board are left out
    assert block[1].startswith('- Ada, 2026-12-11 00:03: Palette lives in js/theme.js only:') and block[1].endswith('…')
    assert len(block[1].split(': ', 1)[1]) <= NOTE_TEXT
    assert 'Assigned #1' not in text and 'ready for independent verification' not in text


def test_notes_are_readable_through_project_info_and_the_tool_says_what_a_note_is_for(room):
    o = room; o.notes.extend(notes())
    t = o.create_task('Application', owner='Linus', audience='internal')
    run = dict(id='r', kind='task', task_id=t['id'], task_version=t['version'], agent='Linus', cancel=False, trace=[], status='running')
    tools = o.tools_for(o.agents['Linus'], run)
    read = json.loads(tools['project_info'](project_field='notes'))
    assert [n['agent'] for n in read['notes']] == [n['agent'] for n in notes()]
    definition = tools['whiteboard_write']._tool_definition.to_dict()
    assert 'decision or convention' in json.dumps(definition)


def test_a_note_is_on_the_board_when_it_is_written_not_when_its_author_is_idle(tmp_path):
    """The note used to be stored when the avatar reached the board, which waits for its author to be idle: a
    customer's instruction once reached the team 31 minutes after the manager wrote it down."""
    import copy, time
    from types import SimpleNamespace
    reply = lambda text='', calls=None: SimpleNamespace(content=text, tool_calls=calls or [], finish_reason='stop', metadata={})
    seen = []
    class Model:
        calls = 0
        def generate(self, *args, **kwargs):
            Model.calls += 1
            if Model.calls == 1: return reply(calls=[dict(name='whiteboard_write', arguments={'text': 'Do not contact anyone outside the project.'}, call_id='n')])
            seen.append((o.agents['Theo']['busy'], copy.deepcopy(o.notes)))          # the run is still going
            return reply('Noted.')
    o = Office(tmp_path, llm=Model()); o.new_project('Notes')
    try:
        with o.lock: run = o._start(o.agents['Theo'], 'The customer forbids outside contact. Record it for the team.', 'chat')
        deadline = time.monotonic() + 5
        while o.agents['Theo']['busy'] and time.monotonic() < deadline: time.sleep(.005)
        assert run['status'] == 'completed', run.get('error')
        busy, during = seen[0]
        assert busy and [n['text'] for n in during] == ['Do not contact anyone outside the project.'] and during[0]['agent'] == 'Theo'
        assert 'Do not contact anyone outside' in status_digest(o.project, o.tasks, o.agents, [], o.workspace, notes=during)
        assert any(e['text'] == 'Posted a team note.' for e in o.events)
        assert o.agents['Theo']['pending_notes'] == ['Do not contact anyone outside the project.'], 'the walk to the board is still shown'
        with o.lock:   # the avatar arrives later: the note is not written a second time
            a = o.agents['Theo']
            if not any(n.get('agent') == a['name'] and n.get('text') == a['pending_notes'][0] for n in o.notes[-30:]): o.notes.append({'agent': a['name'], 'text': a['pending_notes'][0]})
        assert len(o.notes) == 1
    finally:
        o.pool.shutdown(wait=True); o.preview_sites.shutdown()
