"""Exercise the same tool definitions exposed to the room on an isolated project."""
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_content_plan
import test_task_experiments
from theoffice.engine import RENDER_VIEWPORT
from theoffice.task_experiments import query_experiments, reconcile_experiments


@pytest.fixture
def planning():
    case = test_content_plan.Room()
    case.setUp()
    try:
        yield case, case.o.tools_for(case.o.agents['Theo'],case.theo)
    finally:
        case.tearDown()


def test_assign_architecture_using_only_arguments_the_office_needs(planning):
    case, tools = planning
    result = json.loads(tools['create_task'](owner='Mara',architecture=True,context='Plan the runtime and content interfaces.'))
    assert result['title'] == 'Architecture: Comet Run'
    assert len(case.o.tasks) == case.theo['children'] == 1
    assert case.o.tasks[0]['owner'] == 'Mara'


def test_metadata_preserves_required_owner_and_explains_exception(planning):
    _, tools = planning
    d = tools['create_task']._tool_definition.parameters
    assert 'default' not in d['owner']
    assert d['title']['default'] == '' and 'architecture' in d['title']['description'].lower()
    assert 'Mara' in d['owner']['enum']


@pytest.mark.parametrize('bad,field',[
    ({'owner':'Mara'},'title'),
    ({'title':'  ','owner':'Mara','architecture':'false'},'title'),
    ({'architecture':True},'owner'),
    ({'owner':'   ','title':'Sketch icons'},'owner'),
])
def test_bad_calls_create_no_task_or_child(planning,bad,field):
    case, tools = planning
    with pytest.raises(ValueError,match=field):
        tools['create_task'](**bad)
    assert not case.o.tasks and not case.theo.get('children')


def test_render_describes_actual_limits(planning):
    _, tools = planning
    spec = tools['render_file']._tool_definition.parameters
    for name,bounds in zip(('width','height'),RENDER_VIEWPORT):
        assert (spec[name]['minimum'],spec[name]['maximum']) == bounds
        assert 'visible' in spec[name]['description']
        assert all(str(t) in spec[name]['description'] for t in bounds)


def traces(n=1):
    task,run,runs = test_task_experiments.setup()
    run['trace'] = [test_task_experiments.entry('diagnostic_report',report=dict(
        passed=False,exit_code=1,stderr=f'private stderr for {i}')) for i in range(n)]
    reconcile_experiments([task],runs)
    return task,runs


def test_unique_local_run_is_identical_to_exact_lookup():
    task,runs = traces()
    assert query_experiments(task,runs,experiment_id='run-a') == query_experiments(task,runs,experiment_id='run-a:0')


@pytest.mark.parametrize('n',[2,3,14])
def test_ambiguous_runs_offer_only_bounded_choices(n):
    task,runs = traces(n)
    out = query_experiments(task,runs,experiment_id='run-a')
    assert out['total'] == n
    assert 'private stderr' not in json.dumps(out) and 'record' not in out
    assert [r['id'] for r in out['experiments']] == [f'run-a:{i}' for i in reversed(range(n))][:10]
    for row in out['experiments']:
        exact = query_experiments(task,runs,experiment_id=row['id'])
        assert exact['record'] == runs['run-a']['trace'][exact['experiment']['trace_index']]


@pytest.mark.parametrize('scenario',['foreign','unknown','missing','typo'])
def test_bad_lookup_cannot_guess_or_cross_tasks(scenario):
    task,runs = traces()
    if scenario == 'foreign':
        runs['run-a']['task_id'] += 1
    if scenario == 'missing':
        runs.clear()
    identifier = dict(unknown='run-b',typo='run-a:3').get(scenario,'run-a')
    with pytest.raises(ValueError,match='Experiment not found'):
        query_experiments(task,runs,experiment_id=identifier)
