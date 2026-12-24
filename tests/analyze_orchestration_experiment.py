"""Read-only, sanitized snapshot of saved orchestration rooms (no inference).

Usage: python tests/analyze_orchestration_experiment.py test-results/orchestration-...
Output is JSON on stdout. Tool results are classified only as execution evidence;
product functionality, quality, and real-provider use require independent checks.
"""
import argparse
import collections
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

COORDINATION = {'dm', 'meeting', 'consultation', 'review', 'audit'}
EXECUTION = {'run_program', 'run_command', 'execute_command'}
FETCH = {'fetch_url', 'skim_url', 'web_search', 'skim_websearch'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:16]


def stamp(value):
    try:
        d = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError): return None


def elapsed(start, end):
    a, b = stamp(start), stamp(end)
    return round((b-a).total_seconds(), 2) if a and b else None


def report(path):
    data = json.loads(path.read_text())
    project = data.get('project', {})
    kinds = collections.defaultdict(lambda: {'runs':0, 'input_tokens':0, 'output_tokens':0, 'turns':0})
    calls = collections.Counter()
    fetches = collections.defaultdict(list)
    events = []
    runs = []
    for run in data.get('runs', {}).values():
        kind = run.get('kind', 'unknown'); usage = run.get('usage') or {}
        row = dict(id=run.get('id'), agent=run.get('agent'), kind=kind, task_id=run.get('task_id'), status=run.get('status'),
                   input_tokens=usage.get('input_tokens', 0), output_tokens=usage.get('output_tokens', 0),
                   turns=usage.get('turns', 0), steps=run.get('steps', 0),
                   duration_seconds=elapsed(run.get('created'), run.get('finished')))
        runs.append(row)
        group = kinds[kind]; group['runs'] += 1
        for name in ('input_tokens', 'output_tokens', 'turns'): group[name] += row[name]
        trace = run.get('trace', [])
        results = {e.get('tool_call_id'):e for e in trace if e.get('kind') == 'tool_result' and e.get('tool_call_id')}
        for item in trace:
            if item.get('kind') != 'tool_call': continue
            name = item.get('name', 'unknown'); calls[name] += 1
            if name in FETCH:
                fetches[(name, digest(item.get('arguments', {})))].append(dict(run_id=run.get('id'), agent=run.get('agent'), time=item.get('time')))
            if name not in EXECUTION: continue
            result = results.get(item.get('tool_call_id'), {})
            try: payload = json.loads(result.get('text', ''))
            except (ValueError, TypeError): payload = {}
            if not isinstance(payload, dict): payload = {}
            preflight = payload.get('preflight') or {}
            out = payload.get('stdout') or ''
            arguments = item.get('arguments') or {}
            if not isinstance(arguments, dict): arguments = {}
            stdin = arguments.get('stdin', '')
            try: incoming = json.loads(stdin); incoming_text = incoming.get('text') if isinstance(incoming, dict) else None
            except (ValueError, TypeError): incoming_text = None
            echo_like = bool(incoming_text and isinstance(incoming_text, str) and incoming_text in out)
            command = str(payload.get('command', ''))
            events.append(dict(time=item.get('time'), seconds_since_room_created=elapsed(project.get('created'), item.get('time')),
                               run_id=run.get('id'), task_id=run.get('task_id'), agent=run.get('agent'), tool=name,
                               result_recorded=bool(result), program_result_structured=bool(payload),
                               preflight_passed=preflight.get('exit_code') == 0 if preflight else None,
                               exit_code=payload.get('exit_code'), timed_out=payload.get('timed_out'),
                               stdout_nonempty=bool(out), stdout_sha256_prefix=digest(out) if out else None,
                               stdin_text_appears_in_stdout=echo_like,
                               command_family=command.split()[0] if command and command.split()[0] in ('cargo', 'rustc', 'python', 'python3') else 'other_or_unavailable',
                               product_behavior='unverified', real_provider='unverified'))
    events.sort(key=lambda e: str(e.get('time') or ''))
    tasks = []
    for task in data.get('tasks', []):
        environment = task.get('environment_status') or {}
        tasks.append(dict(id=task.get('id'), owner=task.get('owner'), state=task.get('state'), dependencies=task.get('dependencies', []),
                          error_recorded=bool(task.get('error')), environment_status=environment.get('status'),
                          environment_stage=environment.get('stage'), environment_retryable=environment.get('retryable'),
                          evidence_kinds=sorted({e.get('kind','unknown') for e in task.get('evidence', [])})))
    duplicates = [dict(tool=k[0], argument_sha256_prefix=k[1], count=len(v), occurrences=v)
                  for k,v in fetches.items() if len(v)>1]
    duplicates.sort(key=lambda x:-x['count'])
    return dict(room_id=project.get('id'), snapshot_at=datetime.now(timezone.utc).isoformat(),
                project_usage=project.get('usage', {}), runs_by_input=sorted(runs, key=lambda r:-r['input_tokens']),
                kind_usage=dict(kinds), coordination_run_input_tokens=sum(v['input_tokens'] for k,v in kinds.items() if k in COORDINATION),
                coordination_note='Lower bound: check-ins and coordination inside task runs are not classified.',
                tool_call_counts=dict(calls), duplicate_fetches=duplicates, tasks=tasks,
                first_execution_event=events[0] if events else None,
                first_successful_execution=next((e for e in events if e['exit_code']==0), None),
                first_output_event=next((e for e in events if e['exit_code']==0 and e['stdout_nonempty']), None),
                first_rust_attempt=next((e for e in events if e['command_family'] in ('cargo', 'rustc')), None),
                first_successful_rust_process=next((e for e in events if e['command_family'] in ('cargo', 'rustc') and e['exit_code']==0), None),
                first_real_provider_behavior='unverified: proxy progress counters do not distinguish application calls',
                execution_events=events,
                note='Successful process or echoed input does not establish product behavior, compilation, real model inference, or correctness; inspect source and execute independent checks.')


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('experiment', type=Path); args=parser.parse_args()
    result={}
    for arm in ('baseline','team'):
        files=list((args.experiment/arm).glob('*/.office.json'))
        if len(files)!=1: raise SystemExit('Expected one saved room for arm ' + arm)
        result[arm]=report(files[0])
    print(json.dumps(result, indent=2))

if __name__ == '__main__': main()
