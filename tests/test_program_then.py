"""run_program(then=[...]): several invocations of the published entry in ONE disposable copy.

A ledger that saves to a database could never pass QA: each run_program call runs in a fresh copy, so `add` then `list`
as two calls saw an empty database, and QA reported a persistence defect that did not exist (room pocket-ledger)."""
import json

import pytest

import theoffice.programs as programs
from theoffice.engine import Office

LEDGER = '''import json, os, sys
db = sys.argv[sys.argv.index('--db') + 1] if '--db' in sys.argv else 'ledger.json'
items = json.load(open(db)) if os.path.exists(db) else []
if 'add' in sys.argv: items.append(sys.argv[-1]); json.dump(items, open(db, 'w')); print('added', sys.argv[-1])
elif 'list' in sys.argv: print('items:', ', '.join(items) or '(none)')
'''


def test_invocations_share_one_copy_and_each_is_judged(tmp_path):
    (tmp_path / 'ledger.py').write_text(LEDGER)
    program = {'command': 'python3 ledger.py --db x.json'}
    separate = programs.run(tmp_path, program, ['list'], expect_output='milk')
    assert not separate['passed'] and '(none)' in separate['stdout'] and 'discarded' in separate['working_copy'] and 'then' in separate['working_copy']
    report = programs.run(tmp_path, program, ['add', 'milk'], expect_output='added milk',
                          then=[{'args': ['add', 'eggs']}, {'args': ['list'], 'expect_output': 'milk, eggs'}])
    assert report['passed'], report
    assert [x['invocation'] for x in report['then']] == [2, 3] and report['then'][1]['stdout'].strip() == 'items: milk, eggs'
    assert report['then'][1]['command'].endswith('ledger.py --db x.json list')
    assert [f['path'] for f in report['files']] == ['x.json'] and not (tmp_path / 'x.json').exists()   # the copy is discarded
    failed = programs.run(tmp_path, program, ['add', 'milk'], then=[{'args': ['list'], 'expect_output': 'bread'}, {'args': ['list']}])
    assert not failed['passed'] and failed['failed_invocation'] == 2 and len(failed['then']) == 1
    assert failed['failure_class'] == 'product' and 'Invocation 2' in failed['next_action']
    first_fails = programs.run(tmp_path, program, ['list'], expect_output='milk', then=[{'args': ['list']}])
    assert not first_fails['passed'] and 'then' not in first_fails   # later invocations only follow a passing first one
    for bad in ([{'argv': ['list']}], 'list', [{'args': ['x'], 'expect_exit': '0'}], [{}] * 11):
        with pytest.raises(ValueError, match='then'):
            programs.run(tmp_path, program, then=bad)


def test_review_passes_on_state_kept_between_invocations(tmp_path):
    office = Office(tmp_path / 'rooms'); office.new_project('Ledger')
    task = office.create_task('Persistent add and list', owner='Linus', state='backlog', output_paths=['ledger.py'])
    try:
        (office.workspace / 'ledger.py').write_text(LEDGER)
        build = dict(id='linus', agent='Linus', kind='task', task_id=task['id'], task_version=task['version'], cancel=False)
        office.tools_for(office.agents['Linus'], build)['publish_program']('python3 ledger.py --db x.json', 'add ITEM, then list.')
        task.update(state='review', review={'status': 'running'})
        with office.lock: review = office._start(office.agents['Riley'], 'QA', 'review', task['id'], defer=True)
        qa = office.tools_for(office.agents['Riley'], review)
        out = json.loads(qa['run_program'](args=['add', 'milk'], then=[{'args': ['list'], 'expect_output': 'milk'}]))
        assert out['passed'] and out['then'][0]['passed'], out
        assert review['program_checks'][-1]['expected_output'] == 'milk'
        assert 'Verdict recorded' in qa['finish_review']('pass', 'add then list in one copy shows milk.')
        assert review['verdict']['verdict'] == 'pass' and not (office.workspace / 'x.json').exists()
        definition = qa['run_program']._tool_definition
        assert 'share no files' in definition.description and definition.parameters['then']['items']['additionalProperties'] is False
    finally:
        office.pool.shutdown(); office.preview_sites.shutdown()


def test_a_refused_path_outside_the_copy_gets_a_usable_hint(tmp_path):
    (tmp_path / 'scratch.py').write_text('import os\nopen(os.path.join(os.environ["TMPDIR"], "ok"), "w").write("x")\nopen("/tmp/office-audit-x", "w")\n')
    report = programs.run(tmp_path, {'command': 'python3 scratch.py'})
    assert not report['passed'] and "'/tmp/office-audit-x'" in report['stderr']
    assert '/tmp/office-audit-x' in report['sandbox_hint'] and '$TMPDIR' in report['sandbox_hint']
    assert 'sandbox_hint' not in programs.run(tmp_path, {'command': 'python3 -c "print(1)"'})
