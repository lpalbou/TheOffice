"""No-network contract checks for the opt-in oracle."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('oracle', Path(__file__).with_name('independent_tui_oracle.py'))
oracle = importlib.util.module_from_spec(spec); spec.loader.exec_module(oracle)


def test_two_calls_max_and_fail_closed():
    gate=oracle.OracleGate()
    assert gate.begin(); gate.finish({'input_tokens':10,'output_tokens':5},source='application')
    assert gate.begin(); gate.finish({'input_tokens':12,'output_tokens':6},source='application')
    try: gate.begin()
    except oracle.RunParked: pass
    else: raise AssertionError('third call must be refused')
    assert gate.started == 2 and gate.used_input == 22


def test_report_scrubs_keys_and_never_records_command():
    report=oracle.safe_report({'command':'OPENAI_API_KEY=private-key','terminal':{'screen':'private-\nkey EARTH unrelated-private-content',
                              'assertions':[{'text':'EARTH','passed':True}]}},['private-key'])
    assert 'private-key' not in str(report) and 'private-' not in str(report) and 'unrelated-private-content' not in str(report)
    assert 'command' not in report and 'screen' not in report and 'screen_sha256' not in report
    assert report['expected_screen_assertion_passed'] and report['screen_contains_expected']


def test_two_focus_sequences_prompt_is_not_expected_output():
    a,b=oracle.actions(False),oracle.actions(True)
    assert len(b)==len(a)+1 and oracle.EXPECTED not in oracle.PROMPT
    assert a[-2]['text']=='\x03' and a[-1]['action']=='wait_exit'


def test_request_response_are_bound_to_same_call_and_secrets_not_retained():
    import json
    observer=oracle.RequestObserver()
    def payload(prompt, answer):
        return {'messages':[{'role':'user','content':prompt}]},json.dumps({'choices':[{'message':{'content':answer}}]}).encode()
    request,response=payload('unrelated','EARTH secret-response'); observer(request,response,False)
    request,response=payload(oracle.PROMPT,'MARS secret-response'); observer(request,response,False)
    attempt={'usage_settled':True,'application_calls_before':0,'application_calls_after':2,'observations_before':0,'observations_after':2}
    assert not oracle.provenance_matches(attempt,observer.snapshot())
    request,response=payload(oracle.PROMPT,'EARTH secret-response'); observer(request,response,False)
    attempt['application_calls_after']=3; attempt['observations_after']=3
    assert oracle.provenance_matches(attempt,observer.snapshot())
    assert 'secret-response' not in str(observer.snapshot()) and oracle.PROMPT not in str(observer.snapshot())


def test_streamed_response_fragments_are_bound():
    import json
    observer=oracle.RequestObserver(); request={'messages':[{'role':'user','content':oracle.PROMPT}]}
    events=[{'choices':[{'delta':{'content':'EA'}}]},{'choices':[{'delta':{'content':'RTH'}}]}]
    data=b''.join(b'data: '+json.dumps(x).encode()+b'\n\n' for x in events)+b'data: [DONE]\n\n'
    observer(request,data,True)
    assert observer.snapshot()[0]['request_prompt_matches'] and observer.snapshot()[0]['response_contains_expected']


def test_preparation_retains_published_command_and_discloses_build():
    published={'command':'cargo run --manifest-path tui/Cargo.toml','build_command':''}
    prepared=oracle.prepare_program(published)
    assert prepared['command']==published['command']
    assert prepared['build_command']=='cargo build --manifest-path tui/Cargo.toml'
    assert published['build_command']==''
