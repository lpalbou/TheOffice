"""A diagnostic must fail for what the program did, never for how the terminal runner read it.

Each case is a failure observed in live rooms on 2026-11-15: output after the last wait left unread until
the timeout, an interactive session left open until the timeout, an empty terminal script rejected, an
argument list sent as JSON text and run one character at a time, and text missed because a burst of output
scrolled it off the screen before it was checked.
"""
import json

import pytest

import theoffice.programs as programs
from theoffice.engine import Office


@pytest.fixture
def room(tmp_path):
    o=Office(tmp_path,llm=object()); o.new_project('Probe reliability')
    t=o.create_task('Application',audience='internal')
    yield o,t
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def tools(o,t,agent='Linus',kind='task'):
    r=dict(id=kind,kind=kind,task_id=t['id'],task_version=t['version'],agent=agent,cancel=False,trace=[])
    return r,o.tools_for(o.agents[agent],r)


def test_output_after_the_last_wait_is_read_until_the_program_exits(tmp_path):
    # Far more trailing output than a PTY buffer holds: left unread, the writer blocks until the timeout.
    (tmp_path/'chatty.py').write_text('print("MARK",flush=True)\nfor i in range(4000): print("line",i)\nprint("LAST-LINE",flush=True)\n')
    result=programs.run(tmp_path,{'command':'python3 chatty.py'},timeout=20,terminal_actions=[{'action':'wait_for','text':'MARK','timeout':5}])
    assert result['passed'],result
    assert result['exit_code']==0 and not result['timed_out'] and not result['runner_terminated']
    assert result['duration_s']<10 and 'LAST-LINE' in result['stdout'] and 'LAST-LINE' in result['terminal']['screen']
    assert not result['terminal']['end_of_input_sent'] and 'note' not in result


def test_output_written_just_before_exit_is_kept_after_wait_exit(tmp_path):
    (tmp_path/'tail.py').write_text('import sys\nprint("MARK",flush=True)\nsys.stdout.write("".join("row %d\\n"%i for i in range(300))+"FINAL-ROW\\n");sys.stdout.flush()\n')
    result=programs.run(tmp_path,{'command':'python3 tail.py'},timeout=20,terminal_actions=[
        {'action':'wait_for','text':'MARK','timeout':5},{'action':'wait_exit','timeout':5}])
    assert result['passed'],result
    assert 'FINAL-ROW' in result['stdout'] and 'FINAL-ROW' in result['terminal']['screen']


def test_finished_script_ends_input_so_a_waiting_program_exits(tmp_path):
    (tmp_path/'ask.py').write_text('print("READY",flush=True)\ntry: input()\nexcept EOFError: print("INPUT-ENDED",flush=True)\n')
    result=programs.run(tmp_path,{'command':'python3 ask.py'},timeout=20,terminal_actions=[{'action':'wait_for','text':'READY','timeout':5}])
    assert result['passed'],result
    assert result['exit_code']==0 and not result['timed_out'] and not result['runner_terminated']
    assert result['terminal']['end_of_input_sent'] and 'INPUT-ENDED' in result['stdout'] and result['duration_s']<10
    assert 'end-of-input' in result['note']


def test_python_prompt_left_open_exits_instead_of_running_out_the_timeout(tmp_path):
    result=programs.run(tmp_path,{'command':'python3'},timeout=30,terminal_actions=[
        {'action':'wait_for','text':'>>>','timeout':10},{'action':'send','text':'print(6*7)'},{'action':'press','key':'Enter'},
        {'action':'wait_for','text':'42','timeout':10}])
    assert result['passed'],result
    assert result['exit_code']==0 and not result['timed_out'] and not result['runner_terminated']
    assert result['terminal']['end_of_input_sent'] and result['duration_s']<15


def test_program_that_outlives_the_script_is_reported_as_still_running(tmp_path):
    (tmp_path/'busy.py').write_text('import time\nprint("READY",flush=True)\ntime.sleep(30)\n')
    result=programs.run(tmp_path,{'command':'python3 busy.py'},timeout=2,terminal_actions=[{'action':'wait_for','text':'READY','timeout':1}])
    assert result['timed_out'] and not result['passed'] and result['runner_terminated'] and result['terminal']['end_of_input_sent']
    assert 'Stopped after 2 s' in result['note'] and 'still running' in result['note'] and 'wait_exit' in result['note']


def test_failed_step_still_stops_at_once_without_ending_input(tmp_path):
    (tmp_path/'ask.py').write_text('print("READY",flush=True)\ninput()\n')
    result=programs.run(tmp_path,{'command':'python3 ask.py'},timeout=20,terminal_actions=[{'action':'wait_for','text':'NEVER','timeout':.3}])
    assert not result['passed'] and result['runner_terminated'] and not result['terminal']['end_of_input_sent']
    assert result['duration_s']<5 and result['terminal']['failed_action']['action']=='wait_for'


def test_empty_terminal_script_is_an_ordinary_captured_run(tmp_path):
    result=programs.run(tmp_path,{'command':'python3 -c "print(123)"'},expect_output='123',terminal_actions=[])
    assert result['passed'] and 'terminal' not in result and result['stdout'].strip()=='123'
    assert programs.run(tmp_path,{'command':'python3 -c "print(input())"'},stdin='typed\n',expect_output='typed',terminal_actions=[])['passed']


def test_wait_for_observes_text_that_a_burst_scrolls_off_the_screen(tmp_path):
    (tmp_path/'burst.py').write_text('import sys\nsys.stdout.write("FIRST-MARK\\n"+"".join("row %d\\n"%i for i in range(200)));sys.stdout.flush()\n')
    result=programs.run(tmp_path,{'command':'python3 burst.py'},timeout=20,terminal_actions=[
        {'action':'wait_for','text':'FIRST-MARK','timeout':5},{'action':'wait_for','text':'row 100','timeout':5},{'action':'wait_exit','timeout':5}])
    assert result['passed'],result
    assert 'FIRST-MARK' not in result['terminal']['screen'] and 'row 199' in result['terminal']['screen']
    late=programs.run(tmp_path,{'command':'python3 burst.py'},timeout=20,terminal_actions=[
        {'action':'wait_for','text':'row 150','timeout':5},{'action':'assert_screen','text':'FIRST-MARK'}])
    assert not late['passed'] and late['terminal']['steps'][0]['passed'] and not late['terminal']['assertions'][0]['passed']


def test_screen_text_is_found_across_a_soft_wrap(tmp_path):
    (tmp_path/'wide.py').write_text('import time\nprint("x"*70+"WRAPPED-NEEDLE-0123456789",flush=True)\ntime.sleep(.3)\n')
    result=programs.run(tmp_path,{'command':'python3 wide.py'},timeout=20,terminal_actions=[
        {'action':'wait_for','text':'WRAPPED-NEEDLE-0123456789','timeout':5},{'action':'assert_screen','text':'WRAPPED-NEEDLE-0123456789'},
        {'action':'wait_exit','timeout':5}])
    assert result['passed'],result
    absent=programs.run(tmp_path,{'command':'python3 wide.py'},timeout=20,terminal_actions=[
        {'action':'wait_for','text':'x'*70,'timeout':5},{'action':'assert_screen','text':'NEEDLE-ABSENT'},{'action':'wait_exit','timeout':5}])
    assert not absent['passed']


def test_run_check_takes_an_empty_script_and_a_json_encoded_argument_list(room):
    o,t=room; run,tool=tools(o,t)
    plain=json.loads(tool['run_check']('python3',args=['-c','print(7*6)'],expect_output='42',terminal_actions=[]))
    assert plain['passed'] and 'terminal' not in plain
    encoded=json.loads(tool['run_check']('python3',args='["-c", "print(7*6)"]',expect_output='42'))
    assert encoded['passed'] and encoded['command'].startswith('python3 -c')
    for unusable in ('-c print(1)','{"flag": 1}','"-c"'):
        with pytest.raises(ValueError,match='list of strings'): tool['run_check']('python3',args=unusable)


def test_run_program_takes_a_json_encoded_argument_list(room):
    o,t=room; run,tool=tools(o,t)
    (o.workspace/'echo.py').write_text('import sys\nprint("ARGS="+"|".join(sys.argv[1:]))\n')
    tool['publish_program']('python3 echo.py','Print the arguments.')
    result=json.loads(tool['run_program'](args='["one", "two words"]',expect_output='ARGS=one|two words',terminal_actions=[]))
    assert result['passed'],result
    with pytest.raises(ValueError,match='list of strings'): tool['run_program'](args='one two')


def test_tool_contract_says_when_a_terminal_script_is_needed(room):
    o,t=room; run,tool=tools(o,t)
    for name in ('run_check','run_program'):
        description=tool[name]._tool_definition.parameters['terminal_actions']['description']
        assert 'Omit' in description and 'literal' in description and 'end-of-input' in description


def test_many_sends_in_a_row_do_not_stall_on_output_nobody_reads(tmp_path):
    # The program answers every line at length. Unread, those answers fill the PTY, the program stops reading
    # its input, and the next send waited out the whole timeout.
    (tmp_path/'answers.py').write_text('import sys\nprint("READY",flush=True)\nfor line in sys.stdin:\n'
                                       '    word=line.split()[0] if line.split() else ""\n    print("GOT "+word+" "+"y"*900,flush=True)\n    if word=="quit": break\n')
    actions=[{'action':'wait_for','text':'READY','timeout':5}]
    actions+=[{'action':'send','text':'line%d %s\n'%(i,'z'*400)} for i in range(60)]
    actions+=[{'action':'send','text':'quit\n'},{'action':'wait_for','text':'GOT quit','timeout':10},{'action':'wait_exit','timeout':10}]
    result=programs.run(tmp_path,{'command':'python3 answers.py'},timeout=30,terminal_actions=actions)
    assert result['passed'],(result['terminal']['failed_action'],result['duration_s'])
    assert result['exit_code']==0 and not result['timed_out'] and result['duration_s']<15


def test_text_typed_but_never_submitted_is_named_and_does_not_run_out_the_timeout(tmp_path):
    result=programs.run(tmp_path,{'command':'python3'},timeout=40,terminal_actions=[
        {'action':'wait_for','text':'>>>','timeout':10},{'action':'send','text':'print(6*7)'},{'action':'press','key':'Enter'},
        {'action':'wait_for','text':'42','timeout':10},{'action':'send','text':'quit()'}])
    assert not result['passed'] and not result['timed_out'] and result['runner_terminated']
    assert result['terminal']['unsubmitted_input'] and result['duration_s']<20
    assert result['failure_class']=='evaluation' and result['failure_stage']=='terminal_input' and '"Enter"' in result['next_action']
    submitted=programs.run(tmp_path,{'command':'python3'},timeout=40,terminal_actions=[
        {'action':'wait_for','text':'>>>','timeout':10},{'action':'send','text':'print(6*7)'},{'action':'press','key':'Enter'},
        {'action':'wait_for','text':'42','timeout':10},{'action':'send','text':'quit()'},{'action':'press','key':'Enter'}])
    assert submitted['passed'] and submitted['exit_code']==0 and not submitted['terminal']['unsubmitted_input']


def test_argument_list_written_with_python_quoting_is_understood():
    assert programs.argument_list('["-c", "print(\\\'x\\\')"]')==['-c',"print('x')"]
    assert programs.argument_list(["--port",8080])==['--port','8080'] and programs.argument_list('  ')==[] and programs.argument_list(None)==[]
    for unusable in ('__import__("os").system("true")','[1, [2]]','{"a": 1}'):
        with pytest.raises(ValueError,match='list of strings'): programs.argument_list(unusable)
