"""browser_test(origin="file"): the published entry opened from disk as file://, as a double-clicked file.

A brief that says "playable by opening index.html, with no build step" could never pass QA: browser_test saw only the
hosted preview. The file origin runs the same actions; what differs from disk (module scripts, fetch) is reported as
page errors, never papered over, and the page still loads nothing on disk outside the project's non-hidden files."""
import json
import os

from theoffice.engine import Office

PAGE = '''<!doctype html><html><body><p id="count">0</p><button id="inc">+1</button>
<script src="app.js"></script>
<script src="../outside.js"></script><script src="link.js"></script><script src=".hidden.js"></script>
<script>window.PROTOCOL = location.protocol;</script></body></html>'''
APP = "document.getElementById('inc').onclick = () => { const c = document.getElementById('count'); c.textContent = String(+c.textContent + 1); };"
MODULE_PAGE = '<!doctype html><html><body><p id="x">module</p><script type="module" src="main.js"></script></body></html>'


def setup(tmp_path):
    office = Office(tmp_path / 'rooms'); office.new_project('File origin')
    task = office.create_task('Counter', owner='Linus', state='backlog')
    ws = office.workspace
    (ws / 'index.html').write_text(PAGE); (ws / 'app.js').write_text(APP)
    (ws / '.hidden.js').write_text('window.HIDDEN = 1;')
    outside = ws.parent / 'outside.js'; outside.write_text('window.OUTSIDE = 1;')
    (ws / 'link.js').symlink_to(outside)
    (ws / 'module.html').write_text(MODULE_PAGE); (ws / 'main.js').write_text('window.MODULE = 1;')
    run = dict(id='linus', agent='Linus', kind='task', task_id=task['id'], task_version=task['version'], cancel=False)
    tools = office.tools_for(office.agents['Linus'], run)
    tools['publish_preview']('index.html', 'Click +1.')
    return office, task, tools


def test_file_origin_runs_the_actions_on_disk_and_stays_in_the_project(tmp_path):
    office, task, tools = setup(tmp_path)
    try:
        report = json.loads(tools['browser_test']([
            {'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '1'},
            {'action': 'assert', 'expression': '[window.PROTOCOL, !!window.OUTSIDE, !!window.HIDDEN]', 'expected': ['file:', False, False]}], origin='file'))
        assert report['steps'][-1]['passed'], report
        assert report['origin'] == 'file' and report['steps'][0]['passed'] and report['steps'][1]['passed']
        # The refused files are reported, as a missing resource is under the hosted preview.
        assert any('outside.js' in e for e in report['errors']) and any('link.js' in e for e in report['errors'])
        assert task['evidence'][-1]['kind'] == 'browser' and json.loads(task['evidence'][-1]['result'])['origin'] == 'file'
        site = json.loads(tools['browser_test']([{'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '1'},
                                                 {'action': 'assert', 'expression': 'window.PROTOCOL', 'expected': 'http:'}]))
        assert site['origin'] == 'site' and all(s['passed'] for s in site['steps']), site
    finally:
        office.pool.shutdown(); office.preview_sites.shutdown()


def test_file_origin_reports_what_breaks_from_disk_and_counts_for_qa(tmp_path):
    office, task, tools = setup(tmp_path)
    try:
        tools['publish_preview']('module.html', 'Open it from disk.')
        broken = json.loads(tools['browser_test']([{'action': 'visible', 'selector': '#x'}, {'action': 'assert', 'expression': '!!window.MODULE', 'expected': True}], origin='file'))
        assert not broken['passed'] and broken['origin'] == 'file'
        assert any('CORS' in e or 'main.js' in e for e in broken['errors']), broken['errors']
        try:
            tools['browser_test']([{'action': 'visible', 'selector': 'body'}], origin='disk'); raise AssertionError('accepted origin=disk')
        except ValueError as exc: assert 'file' in str(exc)
        # A QA pass on file-origin evidence counts like a hosted one.
        (office.workspace / 'module.html').unlink(); (office.workspace / 'main.js').unlink()
        tools['publish_preview']('index.html', 'Open index.html from disk.')
        (office.workspace / 'index.html').write_text(PAGE.replace('<script src="../outside.js"></script><script src="link.js"></script><script src=".hidden.js"></script>', ''))
        task.update(state='review', review={'status': 'running'})
        with office.lock: review = office._start(office.agents['Riley'], 'QA', 'review', task['id'], defer=True)
        qa = office.tools_for(office.agents['Riley'], review)
        check = json.loads(qa['browser_test']([{'action': 'click', 'selector': '#inc'}, {'action': 'text', 'selector': '#count', 'value': '1'}], origin='file'))
        assert check['passed'] and check['origin'] == 'file', check
        assert 'Verdict recorded' in qa['finish_review']('pass', 'Opened index.html from disk; +1 works.')
        assert review['verdict']['verdict'] == 'pass'
        definition = qa['browser_test']._tool_definition
        assert definition.parameters['origin']['enum'] == ['site', 'file'] and 'double-clicked' in definition.when_to_use
    finally:
        office.pool.shutdown(); office.preview_sites.shutdown()
