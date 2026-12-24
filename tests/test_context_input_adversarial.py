"""Adversarial cold-start coverage for declared inputs and shifted source facts."""
from theoffice.team_context import build_context


def snapshot(tmp_path):
    member = dict(name='Linus', role='Technical lead & engineer')
    task = dict(id=1, title='Implement the terminal product', owner='Linus', state='todo',
                version=2, dependencies=[], input_paths=['requirements.txt'],
                acceptance_criteria=['Meet the supplied product requirements'])
    return dict(project=dict(id='room-a', title='Terminal product', brief='Use supplied requirements'),
                tasks=[task], agents={'Linus':member}, runs={}, workspace=tmp_path), member


def test_declared_customer_input_retains_requirements_without_a_producer_task(tmp_path):
    state, member = snapshot(tmp_path)
    (tmp_path/'requirements.txt').write_text('CUSTOMER_REQUIRED: Keyboard shortcuts must be configurable without restarting.\n')
    result = build_context(state, member, task_id=1)
    assert 'CUSTOMER_REQUIRED' in result['text']
    assert 'configurable without restarting' in result['text']


def test_line_shift_does_not_erase_unchanged_library_fact(tmp_path):
    state, member = snapshot(tmp_path)
    (tmp_path/'requirements.txt').write_text('Build terminal input behavior.\n')
    (tmp_path/'api.py').write_text('# Added license header\ndef on_submit(callback):\n    """Enter submits through callback."""\n')
    state['runs']['source'] = dict(id='source', project_id='room-a', task_id=1, task_version=1, trace=[
        dict(kind='tool_call', name='read_file', tool_call_id='r', arguments=dict(path='api.py')),
        dict(kind='tool_result', name='read_file', tool_call_id='r',
             text='File: api.py (2 lines)\n\n 1: def on_submit(callback):\n 2:     """Enter submits through callback."""\n')])
    result = build_context(state, member, task_id=1)
    # A location change is not evidence that the API knowledge became false.
    assert 'Enter submits through callback' in result['text']
    assert 'source' in result['text']
