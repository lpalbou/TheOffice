import os
import sys
from pathlib import Path

import pytest

import theoffice.programs as programs
import theoffice.terminal_script as terminal_script


def test_terminal_action_limit_allows_64_and_rejects_65(tmp_path):
    (tmp_path/'app.py').write_text('import time\nprint("READY", flush=True)\ntime.sleep(.3)\n')
    actions=[{'action':'wait_for','text':'READY','timeout':2} for _ in range(63)]
    actions.append({'action':'wait_exit','timeout':2})
    result=programs.run(tmp_path,{'command':'python3 app.py'},timeout=3,terminal_actions=actions)
    assert result['passed'] and len(result['terminal']['steps'])==64
    with pytest.raises(ValueError,match='1–64'):
        terminal_script.validate(actions+[{'action':'wait_exit'}],24,80)


def test_terminal_observes_real_tty_input_and_copy_isolation(tmp_path):
    (tmp_path/'app.py').write_text('''import os, sys, termios
print("READY tty="+str(os.isatty(0))+" ctty="+str(os.tcgetpgrp(0)==os.getpgrp()), flush=True)
name=input()
open("produced.txt","w").write(name)
print("RESULT="+name.upper(), flush=True)
''')
    result=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=[
        {'action':'wait_for','text':'READY tty=True ctty=True','timeout':5},
        {'action':'send','text':'alpha\n'},
        {'action':'wait_for','text':'RESULT=ALPHA','timeout':5},
        {'action':'assert_screen','text':'RESULT=ALPHA'},
        {'action':'wait_exit','timeout':5},
    ])
    assert result['passed'], result
    assert result['terminal']['assertions'][0]['passed']
    assert not (tmp_path/'produced.txt').exists()
    assert not any((tmp_path/'.runs').iterdir())


def test_terminal_echo_does_not_satisfy_assertion_and_launch_is_not_qa(tmp_path):
    (tmp_path/'app.py').write_text('import time\ninput()\ntime.sleep(.2)\n')
    result=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=[
        {'action':'send','text':'unique-typed-text\n'},
        {'action':'assert_screen','text':'unique-typed-text'},
        {'action':'wait_exit','timeout':2},
    ])
    assert not result['passed'] and not result['terminal']['assertions'][0]['passed']
    assert not programs.run(tmp_path,{'command':'python3 -c pass'},terminal_actions=[{'action':'wait_exit','timeout':2}])['passed']


def test_terminal_validation_rejects_unbounded_scripts(tmp_path):
    with pytest.raises(ValueError):
        programs.run(tmp_path,{'command':'python3 -c pass'},terminal_actions=[{'action':'send','text':'x'*10000}])


def test_terminal_network_and_environment_remain_isolated(tmp_path, monkeypatch):
    import socket
    monkeypatch.setenv('OFFICE_TEST_SECRET','hidden')
    server=socket.socket();server.bind(('127.0.0.1',0));server.listen()
    port=server.getsockname()[1]
    (tmp_path/'probe.py').write_text('''import os, socket
print('secret='+str('OFFICE_TEST_SECRET' in os.environ),flush=True)
try:
 socket.create_connection(('127.0.0.1', %d), timeout=1)
 print('network=open',flush=True)
except OSError:
 print('network=blocked',flush=True)
''' % port)
    try:
        result=programs.run(tmp_path,{'command':'python3 probe.py'},terminal_actions=[
            {'action':'wait_for','text':'network=blocked','timeout':5},
            {'action':'assert_screen','text':'secret=False'}, {'action':'wait_exit','timeout':2}])
    finally: server.close()
    assert result['passed'],result


def test_terminal_timeout_stops_process_and_cleans_copy(tmp_path):
    (tmp_path/'hang.py').write_text('import time\nprint("ready",flush=True)\ntime.sleep(30)\n')
    result=programs.run(tmp_path,{'command':'python3 hang.py'},timeout=1,terminal_actions=[
        {'action':'wait_for','text':'ready','timeout':1}, {'action':'assert_screen','text':'ready'}])
    assert result['timed_out'] and not result['passed']
    assert not any((tmp_path/'.runs').iterdir())


def test_terminal_step_wait_uses_the_overall_deadline(tmp_path):
    (tmp_path/'hang.py').write_text('import time\ntime.sleep(30)\n')
    result=programs.run(tmp_path,{'command':'python3 hang.py'},timeout=1,terminal_actions=[
        {'action':'wait_for','text':'never','timeout':120}])
    assert not result['passed'] and result['timed_out'] and result['duration_s']<5
    assert not any((tmp_path/'.runs').iterdir())
    for invalid in (0,-1,float('inf'),float('nan')):
        with pytest.raises(ValueError):
            programs.run(tmp_path,{'command':'python3 hang.py'},terminal_actions=[{'action':'wait_for','text':'never','timeout':invalid}])


def test_engine_tool_schema_records_and_gates_terminal_qa(tmp_path):
    import json
    from theoffice.engine import Office
    office=Office(tmp_path,llm=object());office.new_project('Terminal QA')
    try:
        office.path('tty.py').write_text('print("READY",flush=True)\nvalue=input()\nprint("RESULT="+value.upper(),flush=True)\n')
        task=office.create_task('Interactive CLI',owner='Linus',state='backlog')
        owner=dict(id='owner',kind='task',task_id=task['id'],task_version=task['version'],agent='Linus',cancel=False,trace=[])
        office.tools_for(office.agents['Linus'],owner)['publish_program']('python3 tty.py','Type a value and inspect the result')
        review=dict(id='review',kind='review',task_id=task['id'],task_version=task['version'],agent='Riley',cancel=False,trace=[])
        tools=office.tools_for(office.agents['Riley'],review)
        schema=tools['run_program']._tool_definition.parameters['terminal_actions']
        assert schema['type']=='array' and schema['items']['type']=='object'
        assert schema['maxItems']==64
        assert tools['run_check']._tool_definition.parameters['terminal_actions']['maxItems']==64
        def actions(expected):
            return [dict(action='wait_for',text='READY',timeout=5),dict(action='send',text='hello\n'),
                    dict(action='wait_for',text='RESULT=HELLO',timeout=5),dict(action='assert_screen',text=expected),dict(action='wait_exit',timeout=5)]
        good=json.loads(tools['run_program'](terminal_actions=actions('RESULT=HELLO')))
        assert good['passed'] and good['terminal']['assertions'][0]['passed']
        assert review['program_checks'][-1]['terminal']['screen']==good['terminal']['screen']
        assert json.loads(task['evidence'][-1]['result'])['terminal']['assertions'][0]['passed']
        bad=json.loads(tools['run_program'](terminal_actions=actions('NOT ON SCREEN')))
        assert not bad['passed'] and not bad['terminal']['assertions'][0]['passed']
        with pytest.raises(ValueError,match='latest check must pass'):
            tools['finish_review']('pass','Check')
        assert json.loads(tools['run_program'](stdin='hello\n'))['passed']
        with pytest.raises(ValueError,match='expect_output'):
            tools['finish_review']('pass','An unasserted run cannot clear the failed screen check.')
        wait_only=[action for action in actions('RESULT=HELLO') if action['action']!='assert_screen']
        final=json.loads(tools['run_program'](terminal_actions=wait_only))
        assert final['passed'] and not final['terminal']['assertions']
        observations=review['program_checks'][-1]['terminal']['observations']
        review['program_checks'][-1]['terminal']['observations']=observations[:1]
        with pytest.raises(ValueError,match='readiness-only'):
            tools['finish_review']('pass','Startup alone cannot establish interactive QA.')
        review['program_checks'][-1]['terminal']['observations']=observations
        tools['finish_review']('pass','Checked the interactive screen')
        assert review['verdict']['verdict']=='pass'
    finally:
        office.pool.shutdown(wait=True);office.preview_sites.shutdown()


def test_wait_only_response_observations_pass_without_redundant_assertion(tmp_path):
    (tmp_path/'app.py').write_text('print("READY",flush=True)\ninput()\nprint("ANSWER=42",flush=True)\n')
    actions=[dict(action='wait_for',text='READY',timeout=3),dict(action='send',text='six times seven'),
             dict(action='press',key='Enter'),dict(action='wait_for',text='ANSWER=42',timeout=3),dict(action='wait_exit',timeout=3)]
    result=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=actions)
    assert result['passed'] and result['exit_code']==0 and not result['runner_terminated']
    assert not result['terminal']['assertions']
    ready,response=programs.screen_observations(result['terminal'])
    assert ready['action']=='wait_for' and ready['index']==0 and not ready['after_input']
    assert response['passed'] and response['after_input'] and not response['matches_prior_input']
    actions[3]['text']='NEVER PRODUCED'
    failed=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=actions)
    assert not failed['passed'] and not programs.screen_observations(failed['terminal'])[-1]['passed']


def test_wait_observations_keep_readiness_and_input_echo_qualified(tmp_path):
    (tmp_path/'app.py').write_text('print("READY",flush=True)\nprint(input(),flush=True)\n')
    result=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=[
        dict(action='wait_for',text='READY',timeout=3),dict(action='send',text='typed-only\n'),
        dict(action='wait_for',text='typed-only',timeout=3),dict(action='wait_exit',timeout=3)])
    assert result['passed']
    ready,echo=programs.screen_observations(result['terminal'])
    assert not ready['after_input'] and echo['matches_prior_input']
    assert result['terminal']['input_only_observations']
    assert 'not a response' in programs.compact_report(result,'r',0)['evidence_warning']


def test_screen_observations_use_legacy_assertions_only_when_field_absent():
    old={'assertions':[dict(text='RESULT',passed=True)]}
    assert programs.screen_observations(old)==old['assertions']
    assert programs.has_review_screen_evidence(old)
    assert programs.screen_observations(dict(old,observations=[]))==[]


def test_readiness_wait_is_successful_smoke_but_not_interaction_qa(tmp_path):
    (tmp_path/'app.py').write_text('print("READY",flush=True)\n')
    result=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=[
        dict(action='wait_for',text='READY',timeout=3),dict(action='wait_exit',timeout=3)])
    assert result['passed'] and 'failure_class' not in result
    assert not programs.has_review_screen_evidence(result['terminal'])
    explicit=dict(observations=[dict(action='assert_screen',text='STATIC',passed=True,after_input=False)])
    assert programs.has_review_screen_evidence(explicit)


def test_nonterminal_execution_does_not_require_terminal_module(tmp_path, monkeypatch):
    import builtins
    original=builtins.__import__
    def missing(name,*args,**kwargs):
        if name.endswith('terminal_script'): raise ImportError('no PTY on this host')
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',missing)
    result=programs.run(tmp_path,{'command':'python3 -c "print(123)"'},expect_output='123')
    assert result['passed']
    with pytest.raises(ValueError,match='require PTY support'):
        programs.run(tmp_path,{'command':'python3 -c pass'},terminal_actions=[{'action':'wait_exit'}])


def test_wait_exit_handles_terminal_eof_before_process_exit(tmp_path):
    (tmp_path/'delayed_exit.py').write_text('''import os, time
print('READY',flush=True)
for fd in (0,1,2): os.close(fd)
time.sleep(.3)
''')
    result=programs.run(tmp_path,{'command':'python3 delayed_exit.py'},timeout=3,terminal_actions=[
        {'action':'wait_for','text':'READY','timeout':2},
        {'action':'assert_screen','text':'READY'}, {'action':'wait_exit','timeout':2}])
    assert result['passed'] and result['exit_code']==0, result
    assert result['terminal']['steps'][-1]['passed']


def test_wait_exit_after_terminal_eof_honors_step_timeout(tmp_path):
    (tmp_path/'delayed_exit.py').write_text('''import os, time
print('READY',flush=True)
for fd in (0,1,2): os.close(fd)
time.sleep(3)
''')
    result=programs.run(tmp_path,{'command':'python3 delayed_exit.py'},timeout=5,terminal_actions=[
        {'action':'wait_for','text':'READY','timeout':2},
        {'action':'assert_screen','text':'READY'}, {'action':'wait_exit','timeout':.2}])
    assert not result['passed'] and not result['terminal']['steps'][-1]['passed']
    assert result['duration_s']<2


def test_compact_program_and_diagnostic_evidence_preserve_full_trace(tmp_path, monkeypatch):
    import copy
    import json
    from theoffice.engine import Office
    office=Office(tmp_path,llm=object());office.new_project('Compact reports')
    try:
        task=office.create_task('Interactive app',owner='Linus',state='backlog')
        run=dict(id='saved-run',kind='task',task_id=task['id'],task_version=task['version'],agent='Linus',cancel=False,trace=[])
        office.runs[run['id']]=run
        tools=office.tools_for(office.agents['Linus'],run)
        tools['publish_program']('python3 app.py','Run the app')
        raw='\u001b[0moutput'*4000
        full=dict(command='python3 app.py',passed=False,exit_code=-9,timed_out=False,failure_class='product',failure_stage='run',
                  stdout=raw,stderr='bad '+('e'*4000),build=dict(exit_code=1,stdout='build '*5000+'FINAL COMPILER ERROR'),files=[],
                  terminal=dict(screen='ACTUAL SCREEN',transcript=raw,steps=[dict(action='assert_screen',passed=False)],assertions=[dict(text='EXPECTED',passed=False)]))
        monkeypatch.setattr(programs,'run',lambda *args,**kwargs:copy.deepcopy(full))
        for name,kwargs in [('run_program',{}),('run_check',{'command':'python3 app.py'})]:
            result=json.loads(tools[name](**kwargs));ref=result['full_report'];index=ref['trace_index']
            assert result['passed'] is False and result['failure_stage']=='run'
            assert 'FINAL COMPILER ERROR' in result['build']['stdout'] and 'characters omitted' in result['build']['stdout']
            assert result['terminal']['screen']=='ACTUAL SCREEN' and not result['terminal']['assertions'][0]['passed']
            assert 'transcript' not in result['terminal'] and 'stdout' not in result
            assert len(json.dumps(result)) < 6000 and len(json.dumps(task['evidence'][-1]))<6500
            pieces=[];cursor=0
            while True:
                page=json.loads(tools['project_info'](run_id=run['id'],trace_index=index,start_char=cursor))
                if 'next_start_char' not in page:
                    record=page;break
                pieces.append(page['text'])
                if page['next_start_char'] is None:
                    record=json.loads(''.join(pieces));break
                cursor=page['next_start_char']
            assert record['record']['report']==(dict(full,program_identity=programs.identity(task['program'])) if name=='run_program' else dict(full,filesystem_changes_retained=False))
        assert run['program_checks'][-1]['terminal']['transcript']==raw
    finally:
        office.pool.shutdown(wait=True);office.preview_sites.shutdown()


def test_transient_environment_on_plain_and_pty_runs_is_sandboxed(tmp_path, monkeypatch):
    import json
    import subprocess
    import socket
    secret='private-configuration-value-7349'
    monkeypatch.setenv('AMBIENT_PRIVATE_TEST','hidden')
    server=socket.socket();server.bind(('127.0.0.1',0));server.listen()
    port=server.getsockname()[1]
    (tmp_path/'app.py').write_text('''import os,socket
assert os.environ.get('APP_TOKEN') == %r
assert 'AMBIENT_PRIVATE_TEST' not in os.environ
try:
 socket.create_connection(('127.0.0.1', %d), timeout=1)
 print('NETWORK-OPEN',flush=True)
except OSError: print('NETWORK-BLOCKED',flush=True)
print('GOT='+os.environ['APP_TOKEN'],flush=True)
''' % (secret,port))
    launches=[];original=subprocess.Popen
    def spy(*args,**kwargs):
        launches.append((args,kwargs));return original(*args,**kwargs)
    monkeypatch.setattr(subprocess,'Popen',spy)
    try:
        for actions in (None,[{'action':'wait_for','text':'NETWORK-BLOCKED','timeout':3},
                              {'action':'assert_screen','text':'NETWORK-BLOCKED'},{'action':'wait_exit','timeout':3}]):
            result=programs.run(tmp_path,{'command':'python3 app.py'},expect_output='' if actions else 'NETWORK-BLOCKED',
                                terminal_actions=actions,environment_variables={'APP_TOKEN':secret})
            assert result['passed'],result
            assert result['environment_variable_names']==['APP_TOKEN']
            assert secret not in json.dumps(result)
        assert all(secret not in str(args) and secret not in str(kwargs.get('env',{})) for args,kwargs in launches)
    finally: server.close()


def test_transient_environment_rejects_control_names_and_invalid_values(tmp_path):
    for variables in ({'PATH':'x'},{'LD_PRELOAD':'x'},{'NODE_OPTIONS':'x'},{'PYTHONPATH':'x'},
                      {'BAD-NAME':'x'},{'OK':'nul\x00bad'},{'OK':123},{'OK':'x'*5000}):
        with pytest.raises(ValueError): programs.run(tmp_path,{'command':'python3 -c pass'},environment_variables=variables)


def test_transient_environment_excluded_from_build_and_default_run(tmp_path):
    (tmp_path/'build.py').write_text('import os\nassert "APP_FLAG" not in os.environ\n')
    (tmp_path/'app.py').write_text('import os\nprint(os.environ.get("APP_FLAG","missing"))\n')
    program={'command':'python3 app.py','build_command':'python3 build.py'}
    assert programs.run(tmp_path,program,expect_output='enabled',environment_variables={'APP_FLAG':'enabled'})['passed']
    assert programs.run(tmp_path,program,expect_output='missing')['passed']


def test_run_program_environment_schema_and_actual_tool(tmp_path):
    import json
    from theoffice.engine import Office
    office=Office(tmp_path,llm=object());office.new_project('Configured app')
    try:
        office.path('app.py').write_text('import os\nassert os.environ.get("APP_CONFIG")=="value"\nprint("CONFIGURED")\n')
        task=office.create_task('App',owner='Linus',state='backlog')
        run=dict(id='r',kind='task',task_id=task['id'],task_version=task['version'],agent='Linus',cancel=False,trace=[])
        tools=office.tools_for(office.agents['Linus'],run)
        tools['publish_program']('python3 app.py','Run app')
        schema=tools['run_program']._tool_definition.parameters['environment_variables']
        assert schema['type']=='object' and schema['additionalProperties']=={'type':'string'}
        result=json.loads(tools['run_program'](expect_output='CONFIGURED',environment_variables={'APP_CONFIG':'value'}))
        assert result['passed'] and result['environment_variable_names']==['APP_CONFIG']
    finally: office.pool.shutdown(wait=True);office.preview_sites.shutdown()


def test_injected_environment_bypasses_startup_failure_cache(tmp_path, monkeypatch):
    attempts=[]
    def execute(argv,cwd,stdin,timeout,**kwargs):
        value=kwargs.get('environment_variables',{}).get('APP_MODE')
        attempts.append(value)
        if value=='first':
            return dict(exit_code=126,stdout='',stderr='denied',timed_out=False,launch_failed=True,launch_stage='exec',launch_errno=13,error='could not start',sandbox='test')
        return dict(exit_code=0,stdout='ok',stderr='',timed_out=False,launch_failed=False,sandbox='test')
    monkeypatch.setattr(programs,'_execute',execute)
    program={'command':'python3 app.py'}
    first=programs.run(tmp_path,program,environment_variables={'APP_MODE':'first'})
    second=programs.run(tmp_path,program,environment_variables={'APP_MODE':'second'},expect_output='ok')
    assert not first['passed'] and second['passed'] and attempts==['first','second']


def test_terminal_assertions_distinguish_input_display_from_response(tmp_path):
    (tmp_path/'app.py').write_text('''import sys
print('READY',flush=True)
line=input()
print('COMPOSER='+line,flush=True)
print('ANSWER=42',flush=True)
''')
    common=[{'action':'wait_for','text':'READY','timeout':3},
            {'action':'send','text':'user-'},{'action':'send','text':'message\n'},
            {'action':'wait_for','text':'COMPOSER=user-message','timeout':3}]
    input_check=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=common+[
        {'action':'assert_screen','text':'user-message'},{'action':'wait_exit','timeout':3}])
    assert input_check['passed']
    assert input_check['terminal']['assertions'][0]['matches_prior_input']
    assert input_check['terminal']['input_only_assertions']
    assert 'not a response' in input_check['terminal']['observation_note']
    assert 'not a response' in programs.compact_report(input_check,'run',0)['evidence_warning']
    response_check=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=common+[
        {'action':'wait_for','text':'ANSWER=42','timeout':3},
        {'action':'assert_screen','text':'ANSWER=42'},{'action':'wait_exit','timeout':3}])
    assert response_check['passed']
    assert not response_check['terminal']['assertions'][0]['matches_prior_input']
    assert not response_check['terminal']['input_only_assertions']
    assert not response_check['terminal']['observation_note']


def test_terminal_assertion_metadata_handles_prior_and_unicode_input(tmp_path):
    (tmp_path/'app.py').write_text('''print('READY',flush=True)
line=input()
print('COMPOSER='+line,flush=True)
print('STATIC',flush=True)
''')
    result=programs.run(tmp_path,{'command':'python3 app.py'},terminal_actions=[
        {'action':'wait_for','text':'READY','timeout':3}, {'action':'assert_screen','text':'READY'},
        {'action':'send','text':'café-'},{'action':'send','text':'message\n'},
        {'action':'wait_for','text':'COMPOSER=café-message','timeout':3},
        {'action':'assert_screen','text':'café-message'}, {'action':'assert_screen','text':'STATIC'},
        {'action':'wait_exit','timeout':3}])
    assert result['passed'],result
    first,typed,static=result['terminal']['assertions']
    assert not first['after_input'] and not first['matches_prior_input']
    assert typed['after_input'] and typed['matches_prior_input']
    assert static['after_input'] and not static['matches_prior_input']
    assert not result['terminal']['input_only_assertions']


def test_wait_exit_reports_runner_cleanup_without_implying_application_crash(tmp_path):
    (tmp_path/'interactive.py').write_text('''import time
print('RESPONSE=42',flush=True)
while True: time.sleep(1)
''')
    result=programs.run(tmp_path,{'command':'python3 interactive.py'},timeout=5,terminal_actions=[
        {'action':'wait_for','text':'RESPONSE=42','timeout':2},
        {'action':'assert_screen','text':'RESPONSE=42'}, {'action':'wait_exit','timeout':.2}])
    assert not result['passed'] and result['terminal']['assertions'][0]['passed']
    assert result['exit_code_before_cleanup'] is None and result['runner_terminated']
    assert result['termination_origin']=='runner_cleanup' and result['exit_code']==-9
    failure=result['terminal']['failed_action']
    assert (failure['index'],failure['action'])==(2,'wait_exit')
    assert 'only observes exit' in failure['reason'] and 'quit action' in failure['reason']


def test_natural_nonzero_terminal_exit_is_not_runner_termination(tmp_path):
    (tmp_path/'fails.py').write_text('print("FAILURE",flush=True)\nraise SystemExit(7)\n')
    result=programs.run(tmp_path,{'command':'python3 fails.py'},terminal_actions=[
        {'action':'wait_for','text':'FAILURE','timeout':2},
        {'action':'assert_screen','text':'FAILURE'},{'action':'wait_exit','timeout':2}])
    assert not result['passed'] and result['exit_code']==7
    assert result['exit_code_before_cleanup']==7 and not result['runner_terminated']
    assert result['termination_origin']=='process_exit' and result['terminal']['failed_action'] is None


def test_literal_newline_escape_is_observed_without_reinterpreting_input(tmp_path):
    (tmp_path/'echo.py').write_text('print("READY", flush=True)\nprint("ECHO:"+input(), flush=True)\n')
    result=programs.run(tmp_path,{'command':'python3 echo.py'},timeout=3,terminal_actions=[
        {'action':'wait_for','text':'READY','timeout':1},
        {'action':'send','text':r'probe\r'},
        {'action':'wait_for','text':'ECHO:probe','timeout':.2},
    ])
    assert not result['passed']
    assert result['terminal']['literal_enter_escape'] and not result['terminal']['sent_enter']
    assert 'does not press Enter' in result['terminal']['observation_note']
    assert 'ECHO:probe' not in result['terminal']['screen']


def test_named_enter_key_submits_real_terminal_input(tmp_path):
    (tmp_path/'echo.py').write_text('print("READY",flush=True)\nprint("ANSWER:"+input().upper(),flush=True)\n')
    result=programs.run(tmp_path,{'command':'python3 echo.py'},timeout=5,terminal_actions=[
        {'action':'wait_for','text':'READY'}, {'action':'send','text':'hello'},
        {'action':'press','key':'Enter'}, {'action':'wait_for','text':'ANSWER:HELLO'},
        {'action':'assert_screen','text':'ANSWER:HELLO'}, {'action':'wait_exit','timeout':1},
    ])
    assert result['passed'], result
    assert result['terminal']['sent_enter'] and not result['terminal']['literal_enter_escape']
    with pytest.raises(ValueError,match='Terminal press needs key'):
        programs.run(tmp_path,{'command':'python3 echo.py'},terminal_actions=[{'action':'press','key':'Wrong'}])


def test_readiness_timeout_does_not_claim_product_defect(tmp_path):
    (tmp_path/'waiting.py').write_text('import time\nprint("PREPARING",flush=True)\ntime.sleep(10)\n')
    result=programs.run(tmp_path,{'command':'python3 waiting.py'},timeout=2,terminal_actions=[
        {'action':'wait_for','text':'READY','timeout':.3},
    ])
    assert not result['passed'] and result['failure_class']=='evaluation'
    assert result['failure_stage']=='readiness' and 'startup' in result['next_action']


def test_all_ctrl_letters_are_valid_named_keys_and_use_ascii_controls():
    from theoffice.terminal_keys import KEYS
    import theoffice.terminal_script as terminal_script
    for code in range(ord('A'),ord('Z')+1):
        name='Ctrl+'+chr(code)
        assert KEYS[name] == chr(code-64)
        terminal_script.validate([{'action':'press','key':name}],24,80)
    assert KEYS['Ctrl+C']=='\x03' and KEYS['Ctrl+D']=='\x04'
    with pytest.raises(ValueError,match='Terminal press needs key'):
        terminal_script.validate([{'action':'press','key':'Ctrl+1'}],24,80)


def test_ctrl_q_named_press_reaches_raw_pty_and_exits(tmp_path):
    (tmp_path/'ctrl.py').write_text('''import os, sys, tty
assert os.isatty(0)
tty.setraw(0)
print("READY", flush=True)
key=os.read(0,1)
print("GOT_CTRL_Q="+str(key==b"\\x11"), flush=True)
''')
    result=programs.run(tmp_path,{'command':'python3 ctrl.py'},timeout=10,terminal_actions=[
        {'action':'wait_for','text':'READY','timeout':5},
        {'action':'press','key':'Ctrl+Q'},
        {'action':'wait_for','text':'GOT_CTRL_Q=True','timeout':5},
        {'action':'assert_screen','text':'GOT_CTRL_Q=True'},
        {'action':'wait_exit','timeout':5}])
    assert result['passed'] and result['exit_code']==0


def test_quoted_expected_answer_in_input_warns_but_does_not_reject(tmp_path):
    (tmp_path/'echo.py').write_text('print("READY",flush=True)\nprint("COMPOSER="+input(),flush=True)\n')
    result=programs.run(tmp_path,{'command':'python3 echo.py'},timeout=5,terminal_actions=[
        {'action':'wait_for','text':'READY','timeout':3},
        {'action':'send','text':'Reply exactly AGENT_REPLY_7F3A\n'},
        {'action':'wait_for','text':'COMPOSER=Reply exactly AGENT_REPLY_7F3A','timeout':3},
        {'action':'assert_screen','text':'AGENT_REPLY_7F3A'},
        {'action':'wait_exit','timeout':3}])
    assert result['passed'] and result['terminal']['input_only_assertions']
    note=result['terminal']['observation_note']
    assert 'substring' in note and 'quoted in the prompt' in note and 'not a response' in note
    assert 'input widgets' in note


def test_input_after_the_program_exited_by_itself_is_a_script_mistake_not_a_defect(tmp_path):
    # A real model ended a passing greeter session with Ctrl+D after the program had already printed and exited 0:
    # the check failed as a product failure, which QA may count as a demonstrated defect.
    import theoffice.programs as programs
    (tmp_path / 'greet.py').write_text('name = input("name? ")\nprint(f"hello {name}")\n')
    report = programs.run(tmp_path, {'command': 'python3 greet.py'}, timeout=10, terminal_actions=[
        {'action': 'wait_for', 'text': 'name?'}, {'action': 'send', 'text': 'Ada'}, {'action': 'press', 'key': 'Enter'},
        {'action': 'wait_for', 'text': 'hello Ada'}, {'action': 'wait_exit'}, {'action': 'press', 'key': 'Ctrl+D'}])   # after exit, deterministically
    assert not report['passed'] and report['exit_code'] == 0
    assert report['failure_class'] == 'evaluation' and 'not a product defect' in report['next_action']
    assert report['terminal']['failed_action']['process_exited'] and 'already exited' in report['terminal']['failed_action']['reason']
