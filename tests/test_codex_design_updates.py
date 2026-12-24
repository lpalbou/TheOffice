"""What reaches the designer in a real model request, including the native tool schema."""
import json
from types import SimpleNamespace
import re
import pytest

from abstractcore.tools.handler import UniversalToolHandler
from theoffice.engine import Office
import test_customer_delegate as delegate


@pytest.fixture
def room():
    f = delegate.Room()
    f.setUp()
    try:
        f.recorded()
        yield f
    finally:
        f.tearDown()
        f.doCleanups()


def exercise(f, *, enabled=True, kind='design', completion=False):
    o = f.o
    o.project['delegate'] = enabled
    t = o.create_task('Design review sample', owner='Ada', deliverable_type=kind, audience='internal')
    path = 'design/presentation.html'
    for i in range(8):
        f.write('design/note%d.md' % i, 'Part %s' % i)
    f.write(path, '<h1>Comet Run</h1>')
    t.update(state='ongoing', preview=path)
    out = []

    class Model:
        def generate(self, *args, **kw):
            n = len(out) + 1
            by_name = {v.__name__: v for v in kw['tools']}
            report = by_name.get('report_progress')
            schema = None
            if report:
                native, = UniversalToolHandler('gpt-4o').prepare_tools_for_native([report])
                schema = native['function']['parameters']
            out.append((kw['system_prompt'], json.dumps(kw['messages'], default=str), schema))
            call = delegate.call('read_file', str(n), path='design/note%d.md' % n)
            if completion and n == 1:
                call = delegate.call('write_file', 'w', path=path, content='<h1>Comet Run</h1><p>Start now</p>')
            if completion and n == 2:
                call = delegate.call('read_file', 'f', path=path)
            if completion and n == 3:
                call = delegate.call('report_progress', 'r', status='ready',
                    summary='Wrote the presentation and checked the title.', next_step='Review the layout.')
            return SimpleNamespace(content='Delivery ready.' if completion and n > 3 else '',
                tool_calls=[] if completion and n > 3 else [call], finish_reason='stop', metadata={}, usage=None, reasoning=None)

    o.injected_llm = Model()
    o._start = Office._start.__get__(o)
    o.agents['Ada']['turn_limit'] = 3
    with o.lock:
        run = o._start(o.agents['Ada'], 'TASK: Prepare the presentation.', 'task', t['id'])
    o.pool.shutdown(wait=True)
    return o, t, run, out


def test_designer_sees_one_contract_and_a_real_limit_reminder(room):
    o, t, run, out = exercise(room)
    assert len(out) >= 4, run.get('error')
    for system, messages, schema in out:
        if schema is None:
            continue
        assert 'working' not in schema['properties']['status'].get('enum', [])
        assert set(schema['properties']['status']['enum']) == {'ready', 'blocked'}
        assert 'default' not in schema['properties']['status']
        assert 'status' in schema['required']
        for field in (system, messages):
            assert not re.search(r"""status\s*=\s*['"]?working\b""", field.replace(chr(92), ''))
    assert 'report_progress(status=' in out[0][1]
    assert sum(h['kind'] == 'turn_limit_reminder' for h in run['trace']) == 1
    assert 'Three turns remain' in out[-3][1]


def test_member_can_still_send_a_genuine_blocker(room):
    o = room.o
    t = o.create_task('Design review sample', owner='Ada', deliverable_type='design', audience='internal')
    t.update(state='ongoing')
    run = dict(agent='Ada', id='draw', task_id=t['id'], task_version=t['version'], kind='task', trace=[],
               status='running', cancel=False, submission_required=True)
    o.runs[run['id']] = run
    report = o.tools_for(o.agents['Ada'], run)['report_progress']
    with pytest.raises(ValueError, match='No progress reports'):
        report(summary='Working on it', next_step='Continue')
    result = report(status='blocked', summary='Waiting for the local data file.', blocker='Missing data file from Theo.',
                    next_step='Ask Theo for the file.')
    assert 'blocked' in result


@pytest.mark.parametrize('kind,enabled', [('design', False), ('document', True)])
def test_other_assignments_retain_progress_notes(room, kind, enabled):
    o, t, run, out = exercise(room, kind=kind, enabled=enabled)
    schema = out[0][2]
    assert 'status' not in schema['required']
    assert 'working' in out[0][1]


def test_real_submission_reaches_review_without_extra_progress_notes(room):
    o, t, run, out = exercise(room, completion=True)
    assert run.get('task_submission'), [(h.get('name'), h.get('text','')[:97]) for h in run['trace'] if h['kind']=='tool_result']
    assert run['status'] == 'completed'
    assert t['state'] in ('review','done')
