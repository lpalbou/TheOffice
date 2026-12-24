from theoffice.task_graph import build_graph


def task(id, state='todo', dependencies=(), **extra):
    return dict(id=id, state=state, dependencies=list(dependencies), output_paths=[], **extra)


def graph(tasks, milestone=None):
    by_id = {t['id']: t for t in tasks}
    def dep_ready(t):
        if t.get('superseded_by') and t['state'] == 'cancelled':
            return dep_ready(by_id[t['superseded_by']])
        return t['state'] == 'done' or t.get('delivered', False)
    def deps_ready(t):
        for d in t['dependencies']:
            if d not in by_id: return False
            dep = by_id[d]
            if dep['state'] != 'done' and any(a == b for a in t['output_paths'] for b in dep['output_paths']): return False
            if str(d) not in t.get('started_on_delivery', {}) and not dep_ready(dep): return False
        return True
    result = build_graph(tasks, milestone, dep_ready, deps_ready)
    return result, {n['id']: n for n in result['nodes']}


def test_milestone_parallel_work_and_waits():
    tasks = [task(1), task(2), task(3, dependencies=[1, 2]), task(4, dependencies=[3]), task(5)]
    result, nodes = graph(tasks, 4)
    assert result['milestone_ancestors'] == [1, 2, 3]
    assert [n['id'] for n in nodes.values() if n['ready']] == [1, 2, 5]
    assert nodes[3]['wait_reasons'] == ['Waiting for prerequisite #1 (todo)', 'Waiting for prerequisite #2 (todo)']


def test_missing_cancelled_cycle_and_explicit_hold():
    tasks = [task(1, dependencies=[99]), task(2, 'cancelled'), task(3, dependencies=[2]),
             task(4, dependencies=[5]), task(5, dependencies=[4]), task(6, team_hold='Investigate'),
             task(7, resume_required=True)]
    result, nodes = graph(tasks, 5)
    assert result['cycles'] == [4, 5]
    assert all(not nodes[i]['ready'] for i in (1, 2, 3, 4, 5, 6, 7))
    assert 'Missing prerequisite #99' in nodes[1]['wait_reasons']
    assert 'Team hold: Investigate' in nodes[6]['wait_reasons']


def test_delivered_superseded_started_and_shared_outputs():
    tasks = [task(1, 'review', delivered=True), task(2, dependencies=[1]),
             task(3, 'cancelled', superseded_by=4), task(4, 'done'), task(5, dependencies=[3]),
             task(6, 'review'), task(7, dependencies=[6], started_on_delivery={'6': True}),
             task(8, dependencies=[1])]
    tasks[0]['output_paths'] = ['src']; tasks[7]['output_paths'] = ['src']
    _, nodes = graph(tasks)
    assert all(nodes[i]['ready'] for i in (2, 5, 7))
    assert not nodes[8]['ready'] and 'shared output' in nodes[8]['wait_reasons'][0]


def test_office_projection_uses_real_dependency_gate(tmp_path):
    from theoffice.engine import Office
    office = Office(tmp_path, llm=object())
    try:
        office.new_project('Product', 'Build the product')
        first = office.create_task('First', owner='Linus', audience='internal')
        dependent = office.create_task('Dependent', owner='Mara', dependencies=[first['id']], audience='internal')
        first['state'] = dependent['state'] = 'todo'
        nodes = {n['id']: n for n in office.delivery_dashboard()['graph']['nodes']}
        assert nodes[first['id']]['ready']
        assert not nodes[dependent['id']]['ready']
        first['state'] = 'done'
        nodes = {n['id']: n for n in office.delivery_dashboard()['graph']['nodes']}
        assert nodes[dependent['id']]['ready'] == office._dependencies_ready(dependent)
        dependent['resume_required'] = True
        assert not {n['id']: n for n in office.delivery_dashboard()['graph']['nodes']}[dependent['id']]['ready']
    finally:
        office.pool.shutdown(wait=True)
        office.preview_sites.shutdown()
