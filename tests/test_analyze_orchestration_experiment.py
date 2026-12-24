"""Analysis is offline and must not copy saved room secrets or model text."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('analysis', Path(__file__).with_name('analyze_orchestration_experiment.py'))
analysis = importlib.util.module_from_spec(spec); spec.loader.exec_module(analysis)


def test_report_counts_without_leaking_saved_text(tmp_path):
    secret = 'secret-credential-xyz'
    doc = {'project': {'id':'room','created':'2026-01-01T00:00:00+00:00'}, 'tasks': [],
           'runs': {'r': {'id':'r','agent':'Mara','kind':'consultation','status':'completed',
                          'created':'2026-01-01T00:00:00+00:00','finished':'2026-01-01T00:01:00+00:00',
                          'usage':{'input_tokens':100,'output_tokens':4,'turns':2},
                          'trace':[{'kind':'tool_call','name':'fetch_url','arguments':{'url':secret}},
                                   {'kind':'tool_call','name':'fetch_url','arguments':{'url':secret}}]}}}
    path = tmp_path / '.office.json'; path.write_text(json.dumps(doc))
    result = analysis.report(path)
    assert result['coordination_run_input_tokens'] == 100
    assert result['duplicate_fetches'][0]['count'] == 2
    assert result['runs_by_input'][0]['duration_seconds'] == 60
    assert secret not in json.dumps(result)


def test_process_echo_is_evidence_not_product_verdict(tmp_path):
    result = json.dumps({'exit_code':0,'stdout':'Received: hi','preflight':{'exit_code':0}, 'command':'python3 app.py'})
    doc = {'project':{'id':'room','created':'2026-01-01T00:00:00+00:00'},'tasks':[], 'runs':{'r':{'id':'r','trace':[
        {'kind':'tool_call','name':'run_program','tool_call_id':'c','time':'2026-01-01T00:01:00+00:00','arguments':{'stdin':'{"text":"hi"}'}},
        {'kind':'tool_result','tool_call_id':'c','text':result}]}}}
    path=tmp_path/'.office.json'; path.write_text(json.dumps(doc)); event=analysis.report(path)['first_output_event']
    assert event['seconds_since_room_created'] == 60 and event['stdin_text_appears_in_stdout']
    assert event['product_behavior'] == 'unverified' and event['real_provider'] == 'unverified'
