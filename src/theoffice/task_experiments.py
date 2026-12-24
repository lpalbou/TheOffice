"""Incremental, task-scoped index of observed tool experiments.

The trace remains the exact evidence. An experiment pass is never task or product
acceptance, and a tool invocation without a result is never execution evidence.
"""
import copy
import json
import re

from theoffice.tool_feedback import _redact

TOOLS = frozenset(('run_check', 'run_program', 'browser_test', 'render_file'))
REPORTS = {'diagnostic_report': 'run_check', 'program_report': 'run_program',
           'browser_report': 'browser_test', 'render_report': 'render_file'}
VERSION = 3


def _json(value):
    if isinstance(value, dict):
        return value
    try:
        result = json.loads(value)
        return result if isinstance(result, dict) else {}
    except (TypeError, ValueError):
        return {}


def _text(value, args, limit=1000):
    text = _redact(str(value), args)
    return text if len(text) <= limit else text[:limit] + ' … [full diagnostic in trace]'


def _row(run, index, entry, tool, report, args, call_index=None):
    diagnostics = {}
    actions = args.get('terminal_actions') or []
    sends = [a.get('text', '') for a in actions if isinstance(a, dict) and a.get('action') == 'send' and isinstance(a.get('text', ''), str)]
    if sends and any('\\r' in text or '\\n' in text for text in sends):
        has_enter = any('\r' in text or '\n' in text for text in sends)
        diagnostics['request_input_note'] = ('The requested send text contains literal backslash-r or backslash-n characters'
            + (' and also actual Enter/newline characters.' if has_enter else ', with no actual Enter/newline characters.')
            + ' This describes the requested input, not proof that these bytes were sent; inspect terminal steps and runtime diagnostics.')
    for key in ('passed', 'exit_code', 'expected_exit', 'exit_code_before_cleanup',
                'timed_out', 'runner_terminated', 'duration_s', 'launch_failed', 'launch_errno'):
        if key in report and isinstance(report[key], (bool, int, float, type(None))):
            diagnostics[key] = report[key]
    for key in ('failure_class', 'failure_stage', 'launch_stage', 'termination_origin', 'error', 'note', 'stderr', 'next_action'):
        if report.get(key):
            diagnostics[key] = _text(report[key], args)
    # Keep failure messages, not commands, browser action payloads, screenshots,
    # terminal input, transcripts or stdout. Those remain at the exact trace ref.
    for key in ('errors', 'not_loaded'):
        if report.get(key):
            values = report[key] if isinstance(report[key], list) else [report[key]]
            diagnostics[key] = [_text(v, args, 300) for v in values[:4]]
            if len(values) > 4:
                diagnostics[key + '_omitted'] = len(values) - 4
    execution = report.get('execution') or {}
    if isinstance(execution, dict):
        detail = {k: _text(execution[k], args) for k in ('error', 'stderr') if execution.get(k)}
        if detail:
            diagnostics['execution'] = detail
    terminal = report.get('terminal') or {}
    if isinstance(terminal, dict):
        observation = {key: terminal[key] for key in
                       ('sent_enter', 'literal_enter_escape', 'input_only_assertions', 'input_only_observations')
                       if isinstance(terminal.get(key), bool)}
        if terminal.get('observation_note'):
            observation['observation_note'] = _text(terminal['observation_note'], args, 1800)
        if terminal.get('failed_action') is not None:
            failed = terminal['failed_action']
            # Action bodies can contain stdin or credentials; retain only position.
            if isinstance(failed, int):
                observation['failed_action'] = failed
            elif isinstance(failed, dict):
                observation['failed_action'] = {k: failed[k] for k in ('index', 'action')
                                                if k in failed and (isinstance(failed[k], int) or failed[k] in ('send', 'press', 'wait_for', 'assert_screen', 'wait_exit'))}
                if failed.get('reason'):
                    observation['failed_action']['reason'] = _text(failed['reason'], args)
        assertions = terminal.get('assertions') or []
        observation['assertions_passed'] = sum(a.get('passed') is True for a in assertions if isinstance(a, dict))
        observation['assertions_failed'] = sum(a.get('passed') is False for a in assertions if isinstance(a, dict))
        observed = terminal.get('observations', assertions) or []
        observed = [item for item in observed if isinstance(item, dict)]
        observation['observations_passed'] = sum(item.get('passed') is True for item in observed)
        observation['observations_failed'] = sum(item.get('passed') is False for item in observed)
        # Before-input includes readiness/static checks; after-input alone does
        # not prove a response. Never copy the screen predicate or typed input.
        for label, key, value in (('before_input_passed','after_input',False),
                                  ('after_input_passed','after_input',True),
                                  ('matches_prior_input_passed','matches_prior_input',True)):
            observation[label] = sum(item.get('passed') is True and item.get(key) is value for item in observed)
        if observation and (terminal or any(observation.values())):
            diagnostics['terminal'] = observation
    files = report.get('file_observations')
    if isinstance(files, list):
        summaries = []
        # Paths are useful evidence references, not arbitrary tool arguments.
        # Keep their names while still redacting credentials and typed payloads.
        path_args = {key:value for key,value in args.items() if key != 'observe_files'}
        for item in files[:20]:
            if not isinstance(item, dict) or not isinstance(item.get('path'), str): continue
            summary = {'path': _text(item['path'], path_args, 512)}
            for key, choices in (('status', ('observed','missing','refused','unavailable')),
                                 ('type', ('file','directory','symlink','special',None))):
                if key in item and item[key] in choices: summary[key] = item[key]
            if 'exists' in item and (type(item['exists']) is bool or item['exists'] is None): summary['exists'] = item['exists']
            if type(item.get('bytes')) is int and item['bytes'] >= 0: summary['bytes'] = item['bytes']
            if isinstance(item.get('sha256'), str) and re.fullmatch(r'[0-9a-fA-F]{64}', item['sha256']):
                summary['sha256'] = _text(item['sha256'], path_args, 64)
            for key in ('text_complete','text_redacted'):
                if type(item.get(key)) is bool: summary[key] = item[key]
            if item.get('text_omission') in ('binary','size_limit','compact_report; retrieve full_report'):
                summary['text_omission'] = item['text_omission']
            summaries.append(summary)
        diagnostics['file_observations'] = summaries
        if len(files) > 20: diagnostics['file_observations_omitted'] = len(files)-20
    failed_steps = []
    for step_index, step in enumerate(report.get('steps') or []):
        if isinstance(step, dict) and step.get('passed') is False:
            item = dict(index=step_index)
            if step.get('error'):
                item['error'] = _text(step['error'], args)
            failed_steps.append(item)
    if failed_steps:
        diagnostics['failed_steps'] = failed_steps[:3]
        if len(failed_steps) > 3:
            diagnostics['failed_steps_omitted'] = len(failed_steps) - 3
    if report.get('_tool_error'):
        outcome = 'error'
    elif report.get('passed') is False or report.get('errors') or report.get('not_loaded'):
        outcome = 'failed'
    elif report.get('passed') is True:
        outcome = 'passed'
    elif report.get('error'):
        outcome = 'error'
    elif tool == 'render_file' and report.get('rendered'):
        outcome = 'passed'
    else:
        outcome = 'unknown'
    for key in ('executing_task_id', 'source_task_id', 'source_task_version'):
        if type(report.get(key)) is int:
            diagnostics[key] = report[key]
    if report.get('diagnostic') is True:
        diagnostics['diagnostic'] = True
    if report.get('program_identity'):
        diagnostics['program_identity'] = _text(report['program_identity'], args, 64)
    parts = [tool + ': ' + outcome]
    if report.get('diagnostic') and report.get('source_task_id') is not None:
        parts.append(f'Observed task #{report["source_task_id"]} v{report.get("source_task_version", "unknown")} for task #{run.get("task_id")}; diagnostic only, not QA approval')
    if diagnostics.get('failure_class') or diagnostics.get('failure_stage'):
        parts.append('/'.join(str(diagnostics[k]) for k in ('failure_class', 'failure_stage') if diagnostics.get(k)))
    if 'exit_code' in diagnostics:
        parts.append('exit=' + str(diagnostics['exit_code']))
    if diagnostics.get('timed_out'):
        parts.append('timed out')
    if diagnostics.get('error'):
        parts.append(diagnostics['error'])
    if (diagnostics.get('terminal') or {}).get('literal_enter_escape'):
        parts.append('literal Enter escape; sent_enter=' + str(diagnostics['terminal'].get('sent_enter', 'unknown')))
    return dict(id=f'{run["id"]}:{index}', run_id=run['id'], trace_index=index, call_trace_index=call_index,
                time=entry.get('time') or run.get('finished') or run.get('created'),
                agent=run.get('agent'), task_version=run.get('task_version'), kind=tool,
                outcome=outcome, summary='; '.join(parts), diagnostics=diagnostics,
                advisory=bool(report.get('advisory') or run.get('kind') == 'consultation'),
                stale=bool(report.get('stale')))


def reconcile_experiments(tasks, runs):
    """Append compact evidence once, including while runs are still active.

    Cursor and pending call references are persisted with the run. A restart
    continues from that cursor; upgrading the index can rescan without duplicate
    rows because identity is the immutable run/trace position. Caller holds lock.
    """
    by_id = {task['id']: task for task in tasks}
    row_ids = {}  # Build only for tasks with new trace entries.
    row_positions = {}
    added = 0
    for run in runs.values():
        task = by_id.get(run.get('task_id'))
        if task is None or run.get('kind') == 'delegate':   # the customer's delegate looks at the result: her uses are not the team's experiments on the task
            continue
        trace = run.get('trace') or []
        cursor = run.get('experiment_index') or {}
        refresh = cursor.get('version') != VERSION
        if cursor.get('version') != VERSION or cursor.get('next', 0) > len(trace):
            cursor = dict(version=VERSION, next=0, pending={}, reported={})
        if cursor.get('next', 0) == len(trace):
            continue
        run['experiment_index'] = cursor
        pending = cursor.setdefault('pending', {})
        reported = cursor.setdefault('reported', {})
        if task['id'] not in row_ids:
            row_ids[task['id']] = {row['id'] for row in task.get('experiments', [])}
            row_positions[task['id']] = {row['id']:i for i,row in enumerate(task.get('experiments', []))}
        for index in range(cursor.get('next', 0), len(trace)):
            entry = trace[index]
            kind = entry.get('kind')
            tool = entry.get('name')
            cid = entry.get('tool_call_id') or entry.get('call_id')
            if kind == 'tool_call' and tool in TOOLS:
                pending[cid or f'index:{index}'] = index
            if kind in REPORTS:
                tool = REPORTS[kind]
                matches = [(call, position) for call, position in pending.items()
                           if trace[position].get('name') == tool]
                call, position = max(matches, key=lambda item: item[1]) if matches else (None, None)
                args = _json(trace[position].get('arguments')) if position is not None else {}
                report = _json(entry.get('report'))
                row = _row(run, index, entry, tool, report, args, position)
                if call is not None:
                    reported[call] = row['id']
            elif kind == 'tool_result' and tool in TOOLS:
                position = pending.pop(cid, None)
                args = _json(trace[position].get('arguments')) if position is not None else {}
                report = _json(entry.get('text'))
                text = str(entry.get('text', ''))
                error = text.lstrip().upper().startswith(('ERROR:', 'ERROR '))
                # Structured report was already indexed before this response.
                # A later tool-layer error is separate and remains visible.
                previous = reported.pop(cid, None)
                ref = report.get('full_report') or {}
                has_full = ref.get('run_id') == run['id'] and f'{run["id"]}:{ref.get("trace_index")}' in row_ids[task['id']]
                if (previous or has_full) and not error:
                    cursor['next'] = index + 1
                    continue
                if error:
                    report = dict(_tool_error=True, error=text.split('\nValid signature:', 1)[0])
                row = _row(run, index, entry, tool, report, args, position)
            else:
                cursor['next'] = index + 1
                continue
            if row['id'] not in row_ids[task['id']]:
                row_positions[task['id']][row['id']] = len(task.get('experiments', []))
                task.setdefault('experiments', []).append(row)
                row_ids[task['id']].add(row['id'])
                added += 1
            elif refresh:
                task['experiments'][row_positions[task['id']][row['id']]] = row
            cursor['next'] = index + 1
    return added


def query_experiments(task, runs, offset=0, limit=3, outcome='', query='', experiment_id=''):
    """Task-scoped newest-first index, or exact unabridged trace evidence."""
    rows = task.get('experiments', [])
    if experiment_id:
        row = next((item for item in rows if item['id'] == experiment_id), None)
        if row is None and (runs.get(experiment_id) or {}).get('task_id') == task['id']:
            matches = [item for item in rows if item['run_id'] == experiment_id]
            if len(matches) > 1:
                return dict(experiments=[dict(id=x['id'], run_id=x['run_id'], kind=x.get('kind'), outcome=x.get('outcome'))
                                         for x in reversed(matches[-10:])], total=len(matches),
                            access='That run has multiple checks. Copy one full id into experiment_id for the exact record.')
            if matches:
                row = matches[0]
        if row is None:
            raise ValueError('Experiment not found on this task. Omit experiment_id to list the exact ids.')
        run = runs.get(row['run_id'])
        if run is None or run.get('task_id') != task['id']:
            raise ValueError('Experiment source is unavailable for this task.')
        index = row['trace_index']
        if not 0 <= index < len(run.get('trace', [])):
            raise ValueError('Experiment trace record is unavailable.')
        result = dict(experiment=copy.deepcopy(row), record=copy.deepcopy(run['trace'][index]))
        call_index = row.get('call_trace_index')
        if isinstance(call_index, int) and 0 <= call_index < index:
            call = run['trace'][call_index]
            if call.get('kind') == 'tool_call':
                result['call'] = copy.deepcopy(call)
                result['call_reference'] = dict(run_id=run['id'], trace_index=call_index)
        return result
    try:
        offset, limit = int(offset), int(limit)
    except (ValueError, TypeError):
        raise ValueError('Offset and limit must be integers.') from None
    if offset < 0 or not 1 <= limit <= 50:
        raise ValueError('Offset must be nonnegative; limit must be between 1 and 50.')
    if outcome and outcome not in ('passed', 'failed', 'error', 'unknown'):
        raise ValueError('Choose passed, failed, error or unknown.')
    selected = [row for row in rows if (not outcome or row['outcome'] == outcome)
                and (not query or str(query).casefold() in json.dumps(row, ensure_ascii=False).casefold())]
    selected.sort(key=lambda row: (str(row.get('time') or ''), row['run_id'], row['trace_index']), reverse=True)
    end = offset + limit
    return dict(experiments=copy.deepcopy(selected[offset:end]), total=len(selected), offset=offset,
                next_offset=end if end < len(selected) else None,
                meaning='Observed checks; not task or product acceptance. Read exact records for full evidence.')
