"""A read-only scheduling projection over the task board.

Readiness delegates to the office's existing dependency rules; this module does not
persist status or decide whether an agent, office, or customer may run work.
"""


def recovery_exhausted(task):
    recovery = task.get('verification_recovery') or {}
    return recovery.get('status') == 'exhausted' and recovery.get('epoch') == task.get('recovery_epoch', 0)


def recovery_plan(task):
    """Executable task brief, excluding titles, status and incidental version changes."""
    return dict(context=str(task.get('context') or '').strip(), owner=task.get('owner'),
                acceptance_criteria=list(task.get('acceptance_criteria') or []),
                dependencies=sorted(task.get('dependencies') or []),
                output_paths=sorted(task.get('output_paths') or []))


def build_graph(tasks, integration_task_id, dependency_ready, dependencies_ready):
    by_id = {t['id']: t for t in tasks}
    ancestors, cycles = set(), set()

    visited = set()

    def walk(tid, path):
        if tid in path:
            cycles.update(path[path.index(tid):])
            return
        if tid not in by_id or tid in visited:
            return
        visited.add(tid)
        if tid != integration_task_id:
            ancestors.add(tid)
        for parent in by_id[tid].get('dependencies') or []:
            walk(parent, path + [tid])

    if integration_task_id in by_id:
        walk(integration_task_id, [])
    # Detect cycles outside the milestone too.
    def detect(tid, path, finished):
        if tid in path:
            cycles.update(path[path.index(tid):]); return
        if tid in finished or tid not in by_id: return
        for dep in by_id[tid].get('dependencies') or []:
            detect(dep, path + [tid], finished)
        finished.add(tid)
    finished = set()
    for tid in by_id: detect(tid, [], finished)

    nodes = []
    for task in tasks:
        reasons = []
        deps = task.get('dependencies') or []
        for dep_id in deps:
            dep = by_id.get(dep_id)
            if not dep:
                reasons.append(f'Missing prerequisite #{dep_id}')
                continue
            overlap = dep['state'] != 'done' and any(
                a == b or a.startswith(b + '/') or b.startswith(a + '/')
                for a in task.get('output_paths', []) for b in dep.get('output_paths', []))
            if overlap:
                reasons.append(f'Waiting for prerequisite #{dep_id} to finish shared output')
                continue
            try:
                ready = str(dep_id) in (task.get('started_on_delivery') or {}) or dependency_ready(dep)
            except (KeyError, ValueError, RecursionError):
                ready = False
            if not ready:
                reasons.append(f'Waiting for prerequisite #{dep_id} ({dep["state"]})')
        if task['id'] in cycles:
            reasons.append('Dependency cycle requires a plan change')
        if recovery_exhausted(task): reasons.append('Retry limit reached; Theo must revise the repair plan and resume this task')
        if task.get('team_hold'): reasons.append('Team hold: ' + str(task['team_hold']))
        if task.get('resume_required'): reasons.append('Explicit resume required')
        revisions = task.get('revisions') or []
        if revisions and revisions[-1].get('status') in ('queued', 'discussing'):
            reasons.append('Revision discussion pending')
        if task['state'] != 'todo': reasons.append('Task is ' + task['state'])
        try:
            dependency_gate = dependencies_ready(task)
        except (KeyError, ValueError, RecursionError):
            dependency_gate = False
        if not dependency_gate and not any('prerequisite' in r for r in reasons):
            reasons.append('Dependency gate is closed')
        nodes.append(dict(id=task['id'], dependencies=list(deps), milestone_prerequisite=task['id'] in ancestors,
                          ready=task['state']=='todo' and not reasons and dependency_gate,
                          wait_reasons=reasons))
    return dict(integration_task_id=integration_task_id, milestone_ancestors=sorted(ancestors),
                cycles=sorted(cycles), nodes=nodes)
