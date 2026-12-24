"""A task run that ends without report_progress leaves the office's account on the board, so the next run starts from it."""
import json
from types import SimpleNamespace

from theoffice.board_memory import office_progress, TURN_LIMIT_REMINDER
from theoffice.context_packets import task_packet
from theoffice.engine import Office


def trace(*steps):
    out = []
    for i, (name, arguments, text) in enumerate(steps):
        out.append(dict(kind='tool_call', name=name, arguments=arguments, tool_call_id=f'c{i}'))
        out.append(dict(kind='tool_result', name=name, text=text, tool_call_id=f'c{i}'))
    return out


def test_the_office_record_names_files_changed_last_checks_and_where_to_resume():
    run = dict(id='r1', task_id=3, task_version=2, trace=trace(
        ('write_file', {'path': 'js/app.js'}, 'Successfully written'),
        ('edit_file', {'path': 'styles.css'}, 'ERROR: pattern not found'),
        ('run_check', {'command': 'node'}, json.dumps({'passed': True})),
        ('browser_test', {'target': 'implementation'}, json.dumps({'passed': False, 'error': 'no #start'}))))
    progress = office_progress(run, dict(id=3, version=2), RuntimeError('50-turn budget reached.'), 'now')
    assert progress['written_by'] == 'office' and progress['agent'] == 'Office' and progress['status'] == 'working'
    assert progress['files_changed'] == ['js/app.js']                       # a failed edit changed nothing
    assert '50-turn budget' in progress['summary'] and 'js/app.js' in progress['summary']
    assert progress['last_checks'][-1].startswith('browser_test implementation: failed')
    assert progress['next_step'].startswith('Resume from the last failing check (browser_test implementation')
    assert progress['task_version'] == 2
    reported = dict(run, trace=run['trace'] + trace(('report_progress', {}, json.dumps(dict(task_id=3, progress=dict(status='working', task_version=2))))))
    assert office_progress(reported, dict(id=3, version=2), 'x', 'now') is None   # the owner reported: nothing to add


def test_a_run_at_its_turn_limit_is_reminded_then_leaves_the_office_record(tmp_path):
    class Model:
        def __init__(self): self.messages = []
        def generate(self, *args, **kwargs):
            self.messages.append(json.dumps(kwargs.get('messages') or args, default=str))
            n = len(self.messages)
            call = ('write_file', {'path': 'a.py', 'content': 'x=1\n'}) if n == 1 else ('run_check', {'command': 'python3', 'args': ['-c', 'print(%d)' % n], 'expect_output': str(n)})
            return SimpleNamespace(content='', tool_calls=[dict(name=call[0], arguments=call[1], call_id='call%d' % n)], finish_reason='stop', metadata={})
    model = Model(); o = Office(tmp_path, llm=model); o.new_project('Turn limit')
    try:
        o.agents['Linus']['turn_limit'] = 5
        t = o.create_task('Application', owner='Linus', audience='internal')
        with o.lock: run = o._start(o.agents['Linus'], 'TASK: ' + json.dumps(task_packet(t, brief=True)) + '. Produce the deliverable now.', 'task', t['id'])
        o.pool.shutdown(wait=True)
        assert run['status'] == 'failed' and 'turn budget' in run['error']
        assert [e['kind'] for e in run['trace']].count('turn_limit_reminder') == 1
        assert any(TURN_LIMIT_REMINDER[:30] in m for m in model.messages[2:]) and not any(TURN_LIMIT_REMINDER[:30] in m for m in model.messages[:2])
        progress = o.task(t['id'])['progress']
        assert progress['written_by'] == 'office' and progress['files_changed'] == ['a.py'] and progress['run_id'] == run['id']
        assert any(e['kind'] == 'office_progress' for e in run['trace'])
    finally: o.pool.shutdown(); o.preview_sites.shutdown()
