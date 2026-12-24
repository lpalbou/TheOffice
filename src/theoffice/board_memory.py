"""Durable attempt receipts on the task board; no inferred QA success."""
import copy
import json

TERMINAL = frozenset(('completed', 'failed', 'stopped', 'interrupted'))
# A run of the customer's delegate looks at a task's result and is not an attempt on it: it leaves no receipt there,
# so what she wrote never joins what the team reads about its own work (customer_delegate.py).
OUTSIDE = frozenset(('delegate',))
_RECEIPT_VERSION = 1


def _current(receipt, run):
    """The board receipt is authoritative; a cached run flag is not proof."""
    return bool(receipt and receipt.get('receipt_version') == _RECEIPT_VERSION
                and receipt.get('run_id') == run.get('id')
                and receipt.get('trace_count') == len(run.get('trace', []))
                and all(receipt.get(key) == run.get(key) for key in
                        ('agent', 'kind', 'task_version', 'status', 'finished'))
                and receipt.get('result', '') == run.get('result', '')
                and receipt.get('error', '') == run.get('error', ''))


def _validated_progress(entry, run):
    # The tool's successful result contains its validated, normalized board
    # update. A tool call merely expresses intent and may have been rejected.
    if entry.get('kind') != 'tool_result' or entry.get('name') != 'report_progress':
        return None
    try:
        result = json.loads(entry.get('text', ''))
    except (ValueError, TypeError):
        return None
    if not isinstance(result, dict) or result.get('task_id') != run.get('task_id'):
        return None
    progress = result.get('progress')
    if not isinstance(progress, dict) or progress.get('status') not in ('working', 'ready', 'blocked'):
        return None
    if run.get('task_version') is not None and progress.get('task_version') != run['task_version']:
        return None
    return copy.deepcopy(progress)


def latest_progress(run):
    """Latest report attempt must be validated; do not revive superseded intent."""
    for entry in reversed(run.get('trace', [])):
        if entry.get('name')=='report_progress' and entry.get('kind') in ('tool_call','tool_result'):
            return _validated_progress(entry, run)
    return None


def _reconcile(task, run, index):
    attempts = task.setdefault('attempts', [])
    if index is not None and _current(attempts[index], run):
        return attempts[index], False
    progress = None
    evidence = []
    for trace_index, entry in enumerate(run.get('trace', [])):
        accepted = _validated_progress(entry, run)
        if accepted is not None:
            progress = accepted
        if entry.get('kind') in ('diagnostic_report', 'program_report', 'tool_result'):
            evidence.append(dict(run_id=run['id'], trace_index=trace_index,
                                 kind=entry['kind'], tool=entry.get('name')))
    receipt = dict(run_id=run['id'], agent=run.get('agent'), kind=run.get('kind'),
                   task_version=run.get('task_version'), status=run['status'],
                   result=run.get('result', ''), error=run.get('error', ''),
                   finished=run.get('finished'), progress=progress, evidence_refs=evidence,
                   receipt_version=_RECEIPT_VERSION, trace_count=len(run.get('trace', [])),
                   meaning='Run outcome; task acceptance is determined by the board and QA.')
    if index is None:
        attempts.append(receipt)
    else:
        attempts[index] = receipt
    # Compatibility hint only. Readiness always checks the actual receipt.
    run['board_reconciled'] = True
    return receipt, True


def record_attempt(task, run):
    """Reconcile one terminal attempt, without changing task or QA authority.

    Caller holds the room lock. Parked runs keep their continuation and are not
    completed attempts. An updated terminal outcome replaces its own receipt.
    """
    if run.get('status') not in TERMINAL or run.get('task_id') != task.get('id'):
        return None
    index = next((i for i, row in enumerate(task.get('attempts', []))
                  if row.get('run_id') == run.get('id')), None)
    return _reconcile(task, run, index)[0]


def reconcile_attempts(tasks, runs):
    """Reconcile before persistence/dispatch; unchanged traces are never scanned.

    Returns the number of new or updated receipts. It is safe at load, save and
    scheduling boundaries and does not turn an interrupted run into accepted work.
    """
    by_id = {task['id']: task for task in tasks}
    indices = {tid: {row.get('run_id'): i for i, row in enumerate(task.get('attempts', []))}
               for tid, task in by_id.items()}
    changed = 0
    for run_id, run in runs.items():
        run.setdefault('id', run_id)  # legacy snapshots may store identity only as the map key
        task = by_id.get(run.get('task_id'))
        if task is None or run.get('status') not in TERMINAL or run.get('kind') in OUTSIDE:
            continue
        index = indices[task['id']].get(run.get('id'))
        _, updated = _reconcile(task, run, index)
        changed += updated
        if index is None:
            indices[task['id']][run['id']] = len(task['attempts']) - 1
    return changed


def attempts_settled(task_id, tasks, runs, include_dependencies=True):
    """An assignment cannot outrun its own or its prerequisites' receipts."""
    by_id = {task['id']: task for task in tasks}
    ids = set()
    def visit(tid):
        if tid in ids:
            return
        ids.add(tid)
        if include_dependencies:
            for dep in by_id.get(tid, {}).get('dependencies', []):
                visit(dep)
    visit(task_id)
    receipts = {tid: {row.get('run_id'): row for row in by_id.get(tid, {}).get('attempts', [])}
                for tid in ids}
    for run in runs.values():
        if run.get('task_id') not in ids or run.get('status') not in TERMINAL or run.get('kind') in OUTSIDE:
            continue
        if not _current(receipts[run['task_id']].get(run.get('id')), run):
            return False
    return True


TURN_LIMIT_REMINDER = ('Three turns remain in this run. Save where the task stands now with report_progress: status="working" with summary '
                       '(what works, files changed, last check results), next_step (where the next run resumes) and remaining_gaps; '
                       'or status="ready" if the task is done. Then continue.')
CHECK_TOOLS = ('run_program', 'run_check', 'browser_test', 'validate_files')
WRITE_TOOL_NAMES = ('write_file', 'edit_file')


def _failed(text):
    text = str(text or '').lstrip()
    return text.startswith(('ERROR', '❌')) or '"passed": false' in text[:4000] or '"ok": false' in text[:4000]


def office_progress(run, task, reason, time):
    """The progress record the office writes when an owner's task run ended without report_progress (a turn limit, a
    technical stop, a stall stop): the files the run changed, the outcome of its last checks and where to resume, built
    from the run's trace only. Marked written_by='office': it is the office's account, not the owner's claim, and the
    next run on the task starts from it instead of rediscovering. None when the run reported progress itself."""
    if latest_progress(run) is not None:
        return None
    calls, files, checks = {}, [], []
    for entry in run.get('trace', []):
        if entry.get('kind') == 'tool_call':
            calls[entry.get('tool_call_id')] = entry
        elif entry.get('kind') == 'tool_result':
            call = calls.get(entry.get('tool_call_id')) or {}
            arguments = call.get('arguments') if isinstance(call.get('arguments'), dict) else {}
            name = entry.get('name') or call.get('name')
            if name in WRITE_TOOL_NAMES and arguments.get('path') and not _failed(entry.get('text')):
                path = str(arguments['path'])
                if path in files: files.remove(path)
                files.append(path)
            elif name in CHECK_TOOLS:
                what = str(arguments.get('command') or arguments.get('path') or arguments.get('target') or '').strip()
                outcome = 'failed' if _failed(entry.get('text')) else 'passed'
                first = ' '.join(str(entry.get('text') or '').split())[:140]
                checks.append(f'{name}{" " + what[:60] if what else ""}: {outcome} ({first})')
    last_checks = checks[-3:]
    failing = next((c for c in reversed(last_checks) if ': failed (' in c), None)
    summary = (f'Office record: the run ended without a progress report ({str(reason)[:160]}). '
               + (f'Files changed in that run: {", ".join(files[-8:])}' + (f' and {len(files) - 8} more' if len(files) > 8 else '') + '. ' if files else 'No file was changed in that run. ')
               + ('Last checks: ' + '; '.join(last_checks) + '.' if last_checks else 'No check ran in that run.'))
    resume = (f'Resume from the last failing check ({failing.split(" (", 1)[0]})' if failing
              else f'Resume from {files[-1]}: verify it with a check' if files else 'Resume from the task brief: nothing was saved by the run')
    return dict(summary=summary, next_step=resume + '; read the files above only where the next step needs them.', blocker='',
                agent='Office', written_by='office', status='working', remaining_gaps=[], verification_pending=[],
                files_changed=files, last_checks=last_checks, run_id=run.get('id'), ended=str(reason)[:300],
                task_version=run.get('task_version', task.get('version')), time=time)
