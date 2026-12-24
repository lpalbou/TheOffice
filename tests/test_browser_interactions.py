"""browser_test drag, upload and download: product features QA could not observe (room sprint-board: "drag and drop of
cards between and within columns", "export and import of the board as a JSON file"; eight reviews without a pass).

drag moves the real mouse in steps, so HTML5 drag and drop (dragstart/dragover/drop) and pointer-event drags both respond;
upload gives a file input or a file picker a project file or the last download; download captures the file a click starts
(never into the project) so later steps can check it and upload it back. Both origins, the hosted site and file://."""
import json

import pytest

from theoffice.engine import Office

BOARD = '''<!doctype html><html><body>
<ul id="todo" class="col"><li draggable="true" id="c1">Write</li><li draggable="true" id="c2">Test</li></ul>
<ul id="done" class="col"><li draggable="true" id="c3">Plan</li></ul>
<div id="knob" style="width:60px;height:30px;background:#ccc;touch-action:none">knob</div>
<div id="bin" style="width:160px;height:60px;background:#eee">bin</div>
<button id="export">Export</button><input type="file" id="import"><button id="pick">Import…</button>
<a id="leak" href="http://127.0.0.1:9/secret.json" download>leak</a>
<script>
let dragged = null;
const ids = col => [...document.getElementById(col).children].map(li => li.id);
window.board = () => ({todo: ids('todo'), done: ids('done')});
function wire(li) {
  li.addEventListener('dragstart', e => { dragged = li; e.dataTransfer.setData('text/plain', li.id); });
  li.addEventListener('dragover', e => e.preventDefault());
  li.addEventListener('drop', e => { e.preventDefault(); e.stopPropagation();
    const r = li.getBoundingClientRect(); li.parentNode.insertBefore(dragged, e.clientY > r.top + r.height / 2 ? li.nextSibling : li); });
}
document.querySelectorAll('li').forEach(wire);
document.querySelectorAll('.col').forEach(col => { col.addEventListener('dragover', e => e.preventDefault());
  col.addEventListener('drop', e => { e.preventDefault(); col.appendChild(dragged); }); });
const knob = document.getElementById('knob'); let held = false;
knob.addEventListener('pointerdown', e => { held = true; knob.setPointerCapture(e.pointerId); });
knob.addEventListener('pointerup', e => { if (!held) return; held = false; const z = document.getElementById('bin').getBoundingClientRect();
  if (e.clientX >= z.left && e.clientX <= z.right && e.clientY >= z.top && e.clientY <= z.bottom) document.getElementById('bin').textContent = 'dropped'; });
document.getElementById('export').onclick = () => { const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(board())], {type: 'application/json'})); a.download = 'board.json'; a.click(); };
function load(file) { file.text().then(t => { const b = JSON.parse(t);
  for (const col of ['todo', 'done']) { const ul = document.getElementById(col);
    ul.replaceChildren(...b[col].map(id => { const li = document.createElement('li'); li.id = id; li.draggable = true; li.textContent = id; wire(li); return li; })); }
  document.title = 'imported ' + file.name; }); }
document.getElementById('import').onchange = e => load(e.target.files[0]);
document.getElementById('pick').onclick = () => { const i = document.createElement('input'); i.type = 'file'; i.onchange = () => load(i.files[0]); i.click(); };
</script></body></html>'''
SCRIPT = [
    {'action': 'drag', 'selector': '#c1', 'to': '#c3', 'position': 'after'},             # between columns
    {'action': 'drag', 'selector': '#c3', 'to': '#c1', 'position': 'after'},             # within a column
    {'action': 'drag', 'selector': '#knob', 'to': '#bin'},                               # pointer events
    {'action': 'text', 'selector': '#bin', 'value': 'dropped'},
    {'action': 'assert', 'expression': 'board()', 'expected': {'todo': ['c2'], 'done': ['c1', 'c3']}},
    {'action': 'download', 'selector': '#export', 'value': '"done"'},
    {'action': 'assert', 'expression': 'officeDownload().then(d => [d.name, JSON.parse(d.text).done])', 'expected': ['board.json', ['c1', 'c3']]},
    {'action': 'reload'},
    {'action': 'assert', 'expression': 'board().done', 'expected': ['c3']},
    {'action': 'upload', 'selector': '#import', 'path': '@download'},                    # export -> import round trip
    {'action': 'assert', 'expression': 'new Promise(r => setTimeout(() => r(board()), 100))', 'expected': {'todo': ['c2'], 'done': ['c1', 'c3']}},
    {'action': 'upload', 'selector': '#pick', 'path': 'data/seed.json'},                 # a project file, through the file picker
    {'action': 'assert', 'expression': 'new Promise(r => setTimeout(() => r([document.title, board().todo]), 100))', 'expected': ['imported seed.json', ['s1', 's2']]},
]


@pytest.fixture
def room(tmp_path):
    office = Office(tmp_path / 'rooms'); office.new_project('Sprint board')
    task = office.create_task('Board', owner='Linus', state='backlog')
    ws = office.workspace
    (ws / 'index.html').write_text(BOARD)
    (ws / 'data').mkdir(); (ws / 'data' / 'seed.json').write_text(json.dumps({'todo': ['s1', 's2'], 'done': []}))
    (ws / '.secret.json').write_text('{}'); (ws.parent / 'outside.json').write_text('{}')
    run = dict(id='linus', agent='Linus', kind='task', task_id=task['id'], task_version=task['version'], cancel=False)
    tools = office.tools_for(office.agents['Linus'], run)
    tools['publish_preview']('index.html', 'Drag cards, export and import.')
    yield office, task, tools
    office.pool.shutdown(); office.preview_sites.shutdown()


@pytest.mark.parametrize('origin', ['site', 'file'])
def test_drag_download_and_upload_round_trip(room, origin):
    office, task, tools = room
    report = json.loads(tools['browser_test'](SCRIPT, origin=origin))
    assert report['passed'] and report['origin'] == origin, json.dumps([s for s in report['steps'] if not s['passed']] or report['errors'])
    download = report['steps'][5]['download']
    assert download['name'] == 'board.json' and json.loads(download['text'])['done'] == ['c1', 'c3']
    assert report['steps'][9]['uploaded'] == 'board.json' and report['steps'][11]['uploaded'] == 'data/seed.json'
    assert all('file' not in s for s in report['steps'])                               # no host path in the evidence
    assert report['coverage'] == {'browser_interaction': True, 'assertion': True}
    assert not (office.workspace / 'board.json').exists()                               # nothing written into the project


def test_uploads_stay_in_the_project_and_downloads_in_scope(room):
    office, task, tools = room
    for path in ('../outside.json', '.secret.json', 'data/missing.json', '/etc/hosts'):
        with pytest.raises(ValueError, match='upload path'):
            tools['browser_test']([{'action': 'upload', 'selector': '#import', 'path': path}])
    smuggled = json.loads(tools['browser_test']([{'action': 'upload', 'selector': '#import', 'path': '@download', 'file': '/etc/hosts'}]))
    assert not smuggled['passed'] and 'No file has been downloaded' in smuggled['steps'][0]['error']
    # A link download bypasses request routing; another origin (the office API, any local server) is refused.
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    class Secret(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"token": "office secret"}'
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Disposition', 'attachment; filename="secret.json"')
            self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        def log_message(self, *args): pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Secret); threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        page = office.workspace / 'index.html'
        page.write_text(page.read_text().replace('http://127.0.0.1:9/', f'http://127.0.0.1:{server.server_port}/'))
        leak = json.loads(tools['browser_test']([{'action': 'download', 'selector': '#leak'}]))
    finally: server.shutdown(); server.server_close()
    assert not leak['passed'] and 'outside the project' in leak['steps'][0]['error'] and 'office secret' not in json.dumps(leak)
    healed = json.loads(tools['browser_test']([{'action': 'drag_and_drop', 'source': '#c1', 'target': '#c3', 'position': 'after'},
                                               {'action': 'assert', 'expression': 'board().done', 'expected': ['c3', 'c1']}]))
    assert healed['passed'], healed
    onto_itself = json.loads(tools['browser_test']([{'action': 'drag', 'selector': '#c2', 'to': '#todo li:last-child'}]))
    assert not onto_itself['passed'] and 'dragged element itself' in onto_itself['steps'][0]['error']


def test_a_drag_is_the_interaction_a_qa_pass_needs(room):
    office, task, tools = room
    task.update(state='review', review={'status': 'running'})
    with office.lock: review = office._start(office.agents['Riley'], 'QA', 'review', task['id'], defer=True)
    qa = office.tools_for(office.agents['Riley'], review)
    check = json.loads(qa['browser_test']([{'action': 'drag', 'selector': '#c1', 'to': '#c3', 'position': 'after'},
                                           {'action': 'assert', 'expression': 'board().done', 'expected': ['c3', 'c1']}]))
    assert check['passed'], check
    assert office.review_exercised(task, review)
    assert 'Verdict recorded' in qa['finish_review']('pass', 'Dragged a card between columns; the board shows it in Done.')


SHOOTER = '''<!doctype html><html><body><canvas id="screen" tabindex="0" width="200" height="100"></canvas><script>
const held = new Set(); window.both = 0; window.fired = 0; window.moved = 0;
addEventListener('keydown', e => { held.add(e.key); });
addEventListener('keyup', e => { held.delete(e.key); });
setInterval(() => { const fire = held.has(' '), move = held.has('ArrowUp');
  if (fire) window.fired++; if (move) window.moved++; if (fire && move) window.both++; }, 20);
</script></body></html>'''


def test_several_keys_can_be_held_at_once(tmp_path):
    """A shooter is played by moving while firing. With one key held at a time the reviewer of a final lost to the first
    boss and could not verify the stages after it."""
    office = Office(tmp_path / 'rooms'); office.new_project('Shooter')
    try:
        task = office.create_task('Game', owner='Linus', state='backlog')
        (office.workspace / 'index.html').write_text(SHOOTER)
        run = dict(id='linus', agent='Linus', kind='task', task_id=task['id'], task_version=task['version'], cancel=False)
        tools = office.tools_for(office.agents['Linus'], run)
        tools['publish_preview']('index.html', 'Move and fire.')
        report = json.loads(tools['browser_test']([
            dict(action='hold', key='ArrowUp', ms=300), dict(action='assert', expression='window.moved > 5 && window.both === 0', expected=True),
            dict(action='hold', key='ArrowUp+Space', ms=400), dict(action='assert', expression='window.both > 8', expected=True),
            dict(action='wait', ms=200), dict(action='evaluate', expression='[window.fired, window.moved, window.both]'),
            dict(action='assert', expression='(()=>{const a=window.fired,b=window.moved;return new Promise(r=>setTimeout(()=>r(window.fired===a&&window.moved===b),150));})()', expected=True)]))
        assert report['passed'], json.dumps([s for s in report['steps'] if not s['passed']] or report['errors'])
    finally:
        office.pool.shutdown(); office.preview_sites.shutdown()


BOSS = '''<!doctype html><html><body><output id="hp">60</output><script>
const held = new Set(); window.hp = 60;
addEventListener('keydown', e => held.add(e.key)); addEventListener('keyup', e => held.delete(e.key));
setInterval(() => { if (held.has(' ') && held.has('ArrowUp') && window.hp > 0) { window.hp--; document.getElementById('hp').textContent = window.hp; } }, 20);
</script></body></html>'''


def test_steps_can_be_repeated_until_the_page_says_so(tmp_path):
    """Each browser_test starts on a fresh page, so a reviewer cannot look and then act across calls. One who could only
    send a blind sequence lost to the first boss every time and the final solution went on hold."""
    office = Office(tmp_path / 'rooms'); office.new_project('Shooter')
    try:
        task = office.create_task('Game', owner='Linus', state='backlog')
        (office.workspace / 'index.html').write_text(BOSS)
        run = dict(id='linus', agent='Linus', kind='task', task_id=task['id'], task_version=task['version'], cancel=False)
        tools = office.tools_for(office.agents['Linus'], run)
        tools['publish_preview']('index.html', 'Hold up and fire until the boss is beaten.')
        play = [dict(action='hold', key='ArrowUp+Space', ms=250), dict(action='wait', ms=30)]
        won = json.loads(tools['browser_test'](play + [dict(action='repeat', last=2, times=40, until='window.hp<=0'), dict(action='text', selector='#hp', value='0')]))
        assert won['passed'], json.dumps([s for s in won['steps'] if not s['passed']] or won['errors'])
        repeat = won['steps'][2]
        assert repeat['reached'] is True and 3 <= repeat['rounds'] < 40, 'it stopped when the boss was beaten, not after every round: %s' % repeat
        short = json.loads(tools['browser_test'](play + [dict(action='repeat', last=2, times=2, until='window.hp<=0')]))
        assert not short['passed'] and 'still false after 2 more round' in short['steps'][2]['error'] and short['steps'][2]['rounds'] == 2
        wrong = json.loads(tools['browser_test']([dict(action='assert', expression='window.hp', expected=60), dict(action='repeat', last=1, times=3, until='window.hp<=0')]))
        assert not wrong['passed'] and 'press, hold, wait or click' in wrong['steps'][1]['error']
    finally:
        office.pool.shutdown(); office.preview_sites.shutdown()


def test_an_expression_that_never_returns_ends_the_test_with_the_reason_and_keeps_what_was_measured(room, monkeypatch):
    # A tester's mistyped loop ("while(w.t<2405)___try:0;") blocked the page; the test stood still for two hours, the office's
    # only limit, and with it the check of the whole build and everything that waited for the check.
    import time
    office, task, tools = room
    monkeypatch.setenv('OFFICE_EXPRESSION_MS', '2500')
    started = time.monotonic()
    report = json.loads(tools['browser_test']([
        {'action': 'assert', 'expression': 'board().done', 'expected': ['c3']},
        {'action': 'evaluate', 'expression': '(()=>{const w={t:0};while(w.t<2405)___try:0;return 0})()'},
        {'action': 'assert', 'expression': 'board().done', 'expected': ['c3']},
    ], origin='file'))
    assert time.monotonic() - started < 30
    assert report['passed'] is False
    first, stuck = report['steps'][:2]
    assert first['passed'] is True and stuck['passed'] is False and len(report['steps']) == 2, 'the step before it is kept; nothing after it ran'
    assert 'did not return within 2.5 s' in stuck['error'] and 'loops without end' in stuck['error'] and 'play action with step' in stuck['error']
