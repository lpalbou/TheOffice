import json
from types import SimpleNamespace

import pytest

from theoffice.collaboration_policy import RunWatch, allowed_tools
from theoffice.engine import Office


@pytest.fixture
def room(tmp_path):
    o=Office(tmp_path,llm=object()); o.new_project('Diagnostics')
    t=o.create_task('Application',audience='internal')
    (o.workspace/'app.py').write_text('print("product")\n')
    yield o,t
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def tools(o,t,agent='Linus',kind='task'):
    r=dict(id=kind,kind=kind,task_id=t['id'],task_version=t['version'],agent=agent,cancel=False,trace=[])
    return r,o.tools_for(o.agents[agent],r)


def test_diagnostic_never_publishes_and_works_before_product(room):
    o,t=room; run,tool=tools(o,t)
    result=json.loads(tool['run_check']('python3 -c "print(123)"',expect_output='123'))
    assert result['passed'] and 'program' not in t
    assert t['evidence'][-1]['kind']=='diagnostic' and not run.get('program_checks')
    tool['publish_program']('python3 app.py','Print product.')
    original=dict(t['program'])
    result=json.loads(tool['run_check']('python3 -c "raise SystemExit(2)"'))
    assert not result['passed'] and t['program']==original and not t.get('environment_status')


def test_check_cannot_satisfy_product_qa(room):
    o,t=room; _,owner=tools(o,t)
    owner['publish_program']('python3 app.py','Print product.')
    review,qa=tools(o,t,'Riley','review')
    assert json.loads(qa['run_check']('python3 app.py',expect_output='product'))['passed']
    with pytest.raises(ValueError,match='run_program'): qa['finish_review']('pass','Diagnostic passed.')
    assert not review.get('program_checks')


def test_entitlement_follows_run_program_and_run_kind(room):
    o,t=room; agent=o.agents['Linus']
    for kind in ('task','review','peer_review','meeting','dm','consultation'):
        r=dict(kind=kind,task_id=t['id'])
        allowed=allowed_tools(agent,r,t)
        assert ('run_check' in allowed)==('run_program' in allowed)
    agent['tools'].remove('run_program')
    run,tool=tools(o,t)
    assert 'run_check' not in allowed_tools(agent,run,t)
    with pytest.raises(ValueError,match='not enabled'): tool['run_check']('python3 --version')


def test_check_is_copy_isolated_and_stale_run_cannot_record(room):
    o,t=room; run,tool=tools(o,t)
    result=json.loads(tool['run_check']('python3 -c "open(\'app.py\',\'w\').write(\'changed\')"'))
    assert result['passed'] and (o.workspace/'app.py').read_text()=='print("product")\n'
    run['task_version']+=1
    with pytest.raises(InterruptedError): tool['run_check']('python3 --version')
    assert len(t['evidence'])==1


def test_publication_requires_declared_lock_in_copied_workspace(room):
    o,t=room; _,tool=tools(o,t)
    tool['publish_program']('python3 app.py','Print product.')
    original=dict(t['program'])
    diagnostic=json.loads(tool['run_check']('python3 -c "open(\'dep.lock\',\'w\').write(\'locked\')"'))
    assert diagnostic['filesystem_changes_retained'] is False
    assert not (o.workspace/'dep.lock').exists()
    with pytest.raises(ValueError,match='dep.lock.*run_check changes are disposable'):
        tool['publish_program']('python3 app.py','Print product.',lock_files=['dep.lock'])
    assert t['program']==original
    (o.workspace/'dep.lock').write_text('locked')
    tool['publish_program']('python3 app.py','Print product.',lock_files=['dep.lock'])
    (o.workspace/'dep.lock').unlink()
    result=json.loads(tool['run_program']())
    assert result['failure_stage']=='preflight' and 'dep.lock' in result['error']


def test_publication_lock_must_be_copied_regular_visible_file(room):
    o,t=room; _,tool=tools(o,t)
    (o.workspace/'real.lock').write_text('locked')
    (o.workspace/'alias.lock').symlink_to(o.workspace/'real.lock')
    with pytest.raises(ValueError,match='alias.lock'):
        tool['publish_program']('python3 app.py','Print product.',lock_files=['alias.lock'])


def test_existing_room_inherits_permission_on_reload(room):
    o,t=room; o._save()
    restored=Office(o.root,llm=object())
    try:
        task=restored.task(t['id']); agent=restored.agents['Linus']
        assert 'run_check' not in agent['tools']
        assert 'run_check' in allowed_tools(agent,{'kind':'task'},task)
    finally: restored.pool.shutdown(wait=True); restored.preview_sites.shutdown()


def test_diagnostic_has_no_independent_permission_toggle(room):
    o,t=room
    assert 'run_check' not in o.snapshot()['tool_meta']
    assert 'diagnostic' in o.snapshot()['tool_meta']['run_program'][1].lower()
    previous=list(o.agents['Linus']['tools'])+['run_check']
    o.set_agent('Linus',tools=previous)
    assert 'run_check' not in o.agents['Linus']['tools']
    assert 'run_check' in allowed_tools(o.agents['Linus'],{'kind':'task'},t)


def test_existing_profile_receives_diagnostic_tool_in_model_request(room):
    o,t=room
    class Model:
        names=[]
        def generate(self,*args,**kwargs):
            self.names=[f.__name__ for f in kwargs['tools']]
            return SimpleNamespace(content='Checkpoint saved.',tool_calls=[],finish_reason='stop',metadata={})
    model=Model(); o.injected_llm=model
    agent=o.agents['Linus']; assert 'run_check' not in agent['tools'] and 'run_program' in agent['tools']
    t['state']='ongoing'; run=o._start(agent,'Work','task',t['id'],defer=True)
    o._run(agent,run,'Work')
    assert 'run_check' in model.names


def test_diagnostic_progress_requires_novel_execution_without_resetting_read_budget():
    w=RunWatch('task','application')
    for i in range(w.budget+2):
        w.tool('run_check',{'command':str(i)},'{"passed":false,"exit_code":1}',False); w.end_turn('')
        assert w.idle==0 and w.reading==i+1
    w.tool('run_check',{'command':str(i)},'{"passed":false,"exit_code":1}',False);w.end_turn('')
    assert w.idle==1
    w.tool('run_check',{'command':'missing'},'{"passed":false,"exit_code":null,"failure_class":"infrastructure"}',False);w.end_turn('')
    assert w.idle==2


def test_terminal_diagnostic_uses_real_pty_and_never_satisfies_product_qa(room):
    o,t=room; _,owner=tools(o,t)
    owner['publish_program']('python3 app.py','Print product.')
    review,qa=tools(o,t,'Riley','review')
    command='python3 -c "import sys; print(\'TTY\' if sys.stdin.isatty() else \'NOTTY\',flush=True); x=sys.stdin.readline().strip(); print(\'RECEIVED:\'+x,flush=True)"'
    actions=[{'action':'wait_for','text':'TTY','timeout':5}, {'action':'send','text':'hello\r'},
             {'action':'wait_for','text':'RECEIVED:hello','timeout':5}, {'action':'assert_screen','text':'RECEIVED:hello'},
             {'action':'wait_exit','timeout':5}]
    result=json.loads(qa['run_check'](command,timeout_seconds=20,terminal_actions=actions,terminal_rows=30,terminal_cols=100))
    assert result['passed'] and result['exit_code']==0
    assert all(x['passed'] for x in result['terminal']['steps'])
    assert t['evidence'][-1]['kind']=='diagnostic' and not review.get('program_checks')
    schema=qa['run_check']._tool_definition.parameters['terminal_actions']
    assert schema['type']=='array' and schema['items']['type']=='object'
    with pytest.raises(ValueError,match='run_program'): qa['finish_review']('pass','Diagnostic alone is not product QA.')
