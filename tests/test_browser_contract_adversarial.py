"""Reject ambiguous browser input without launching any browser process."""
import json
from unittest.mock import patch

import pytest

from theoffice.engine import Office


@pytest.mark.parametrize('actions', [
    ['frobnicate the page'], ['null'], ['[]'], ['42'], ['true'], ['"click"'],
    [{'action': None}], [{'action': 'invented'}], [{'action': 'wait'}] * 31,
])
def test_invalid_browser_arguments_are_not_browser_failures(tmp_path, actions):
    office = Office(tmp_path, llm=object())
    office.new_project('Invalid input')
    task = office.create_task('Preview', state='backlog')
    task['preview'] = 'index.html'
    office.path('index.html').write_text('<p>Preview</p>')
    run = {'id': 'isolated', 'kind': 'task', 'task_id': task['id'], 'task_version': task['version'], 'cancel': False}
    original = json.loads(json.dumps(actions))
    try:
        with patch('theoffice.engine.subprocess.run') as process:
            with pytest.raises(ValueError) as failure:
                office.tools_for(office.agents['Ada'], run)['browser_test'](actions)
            process.assert_not_called()
            assert 'Browser unavailable' not in str(failure.value)
            assert 'process failed' not in str(failure.value)
            assert actions == original
    finally:
        office.pool.shutdown(wait=True)
