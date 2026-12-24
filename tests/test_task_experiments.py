"""Independent checks for durable experiment history, without inference or live rooms."""
import copy
import json

import pytest

from theoffice.task_experiments import reconcile_experiments, query_experiments


def setup():
    task = dict(id=1, version=2, state='ongoing', owner='Linus')
    run = dict(id='run-a', task_id=1, task_version=2, agent='Linus', kind='task',
               status='running', created='2026-11-14T12:00:00Z', trace=[])
    return task, run, {'run-a': run}


def entry(kind, **data):
    return dict(kind=kind, time='2026-11-14T12:01:00Z', **data)


def test_active_experiment_persists_before_run_completion_without_changing_authority():
    task, run, runs = setup()
    run['trace'] = [entry('diagnostic_report', report=dict(passed=False, exit_code=1,
        failure_class='product', failure_stage='run', stderr='Failed to connect to provider'))]
    original = copy.deepcopy(task)
    assert reconcile_experiments([task], runs) == 1
    assert run['status'] == 'running'
    assert {k:v for k,v in task.items() if k != 'experiments'} == original
    row = task['experiments'][0]
    assert row['id'] == 'run-a:0' and row['outcome'] == 'failed'
    assert row['diagnostics']['failure_stage'] == 'run'
    assert row['diagnostics']['stderr'] == 'Failed to connect to provider'
    assert query_experiments(task, runs, experiment_id=row['id'])['record'] == run['trace'][0]


def test_terminal_input_diagnostics_preserve_the_actual_enter_mistake():
    task, run, runs = setup()
    note = 'Input contained literal backslash-r characters, but no carriage return. This does not press Enter.'
    run['trace'] = [entry('program_report', report=dict(passed=False, exit_code=-15, timed_out=True,
        terminal=dict(sent_enter=False, literal_enter_escape=True, input_only_assertions=True,
                      observation_note=note, screen='SECRET SCREEN', transcript='PRIVATE TRANSCRIPT',
                      assertions=[dict(text='secret input',passed=True)])))]
    reconcile_experiments([task], runs)
    terminal = task['experiments'][0]['diagnostics']['terminal']
    assert terminal['sent_enter'] is False and terminal['literal_enter_escape'] is True
    assert terminal['observation_note'] == note
    assert 'PRIVATE TRANSCRIPT' not in json.dumps(task) and 'SECRET SCREEN' not in json.dumps(task)
    assert 'secret input' not in json.dumps(task)


def test_wait_observation_counts_preserve_qualifications_without_text():
    task,run,runs=setup()
    run['trace']=[entry('program_report',report=dict(passed=True,terminal=dict(
        input_only_observations=False,assertions=[],observations=[
            dict(action='wait_for',text='SECRET READY',passed=True,after_input=False,matches_prior_input=False),
            dict(action='wait_for',text='PRIVATE INPUT',passed=True,after_input=True,matches_prior_input=True),
            dict(action='wait_for',text='PRIVATE RESULT',passed=True,after_input=True,matches_prior_input=False),
            dict(action='wait_for',text='PRIVATE FAILURE',passed=False,after_input=True,matches_prior_input=False)])))]
    reconcile_experiments([task],runs)
    diagnostic=task['experiments'][0]['diagnostics']['terminal']
    assert diagnostic['assertions_passed']==0 and diagnostic['assertions_failed']==0
    assert diagnostic['observations_passed']==3 and diagnostic['observations_failed']==1
    assert diagnostic['before_input_passed']==1 and diagnostic['after_input_passed']==2
    assert diagnostic['matches_prior_input_passed']==1 and diagnostic['input_only_observations'] is False
    assert all(value not in json.dumps(task) for value in ('SECRET READY','PRIVATE INPUT','PRIVATE RESULT','PRIVATE FAILURE'))


def test_file_observations_keep_missing_and_content_qualifiers_but_no_contents():
    task,run,runs=setup()
    run['trace']=[entry('tool_call',name='run_check',tool_call_id='c',arguments={
        'observe_files':['out.txt','missing.txt'],'environment_variables':{'API_KEY':'sensitive-key-123'}}),
        entry('diagnostic_report',report=dict(passed=True,file_observations=[
            dict(path='out.txt',status='observed',exists=True,type='file',bytes=11,sha256='a'*64,text_complete=True,text='PRIVATE CONTENT'),
            dict(path='missing.txt',status='missing',exists=False,type=None,text_complete=False),
            dict(path='sensitive-key-123.txt',status='observed',exists=True,type='file',bytes=10,text_complete=True,text_redacted=True,text='[REDACTED]'),
            dict(path='binary.dat',status='observed',exists=True,type='file',bytes=20,text_complete=False,text_omission='binary'),
            dict(path='large.txt',status='observed',exists=True,type='file',bytes=9000,text_complete=False,text_omission='size_limit')]))]
    reconcile_experiments([task],runs)
    row=task['experiments'][0];files=row['diagnostics']['file_observations']
    assert files[0]['path']=='out.txt' and files[0]['sha256']=='a'*64 and files[0]['text_complete']
    assert files[1]['path']=='missing.txt' and files[1]['status']=='missing' and files[1]['exists'] is False
    assert files[2]['text_redacted'] and '[redacted]' in files[2]['path']
    assert files[3]['text_omission']=='binary' and files[4]['text_omission']=='size_limit'
    assert 'PRIVATE CONTENT' not in json.dumps(task) and 'sensitive-key-123' not in json.dumps(task)
    assert query_experiments(task,runs,experiment_id=row['id'])['record']==run['trace'][1]


def test_diagnostic_upgrade_refreshes_rows_once_without_changing_raw_or_task_state():
    task,run,runs=setup()
    report=dict(passed=True,terminal=dict(assertions=[dict(text='legacy',passed=True,after_input=True,matches_prior_input=False)]),
                file_observations=[dict(path='missing.txt',status='missing',exists=False)])
    run['trace']=[entry('program_report',report=report)]
    reconcile_experiments([task],runs)
    task['experiments'][0]['diagnostics'].pop('file_observations')
    run['experiment_index']['version']=1
    original=copy.deepcopy(run['trace']);authority={k:v for k,v in task.items() if k!='experiments'}
    assert reconcile_experiments([task],runs)==0
    assert len(task['experiments'])==1 and run['trace']==original
    assert {k:v for k,v in task.items() if k!='experiments'}==authority
    diagnostic=task['experiments'][0]['diagnostics']
    assert diagnostic['file_observations'][0]['exists'] is False
    assert diagnostic['terminal']['observations_passed']==diagnostic['terminal']['assertions_passed']==1
    saved=copy.deepcopy((task,run))
    assert reconcile_experiments([task],runs)==0 and (task,run)==saved


def test_report_and_tool_result_are_one_experiment_across_restart():
    task, run, runs = setup()
    run['trace'] = [entry('tool_call', name='run_check', tool_call_id='call', arguments={'command':'python3 app.py'}),
                    entry('diagnostic_report', report={'passed':True, 'exit_code':0})]
    assert reconcile_experiments([task], runs) == 1
    task, runs = json.loads(json.dumps([task, runs]))
    run = runs['run-a']
    run['trace'].append(entry('tool_result', name='run_check', tool_call_id='call',
        text=json.dumps({'passed':True, 'full_report': {'run_id':'run-a','trace_index':1}})))
    assert reconcile_experiments([task], runs) == 0
    assert len(task['experiments']) == 1
    # A cursor migration rescans evidence without duplicating it.
    run.pop('experiment_index')
    assert reconcile_experiments([task], runs) == 0
    assert len(task['experiments']) == 1


@pytest.mark.parametrize('tool', ['run_check','run_program','browser_test','render_file'])
def test_tool_errors_are_observations_and_do_not_repeat_sensitive_arguments(tool):
    task, run, runs = setup()
    run['trace'] = [entry('tool_call', name=tool, tool_call_id='c',
                          arguments={'command':'python3 private_probe.py','environment_variables':{'API_KEY':'very-secret-key'}}),
                    entry('tool_result', name=tool, tool_call_id='c',
                          text='ERROR: Access denied with key very-secret-key\nValid signature: test()')]
    reconcile_experiments([task], runs)
    row=task['experiments'][0]
    assert row['outcome']=='error' and row['kind']==tool
    assert 'Access denied' in row['diagnostics']['error']
    assert 'very-secret-key' not in json.dumps(task)
    assert 'private_probe.py' not in json.dumps(task)


def test_old_browser_and_render_tool_results_and_new_dedicated_records():
    task, run, runs = setup()
    run['trace'] = [entry('tool_result', name='browser_test', text=json.dumps({'passed':False,'errors':['Missing canvas']})),
                    entry('tool_result', name='render_file', text=json.dumps({'rendered':'.qa/image.png','not_loaded':['font.woff']})),
                    entry('tool_call', name='render_file', tool_call_id='render', arguments={'path':'page.html'}),
                    entry('render_report', report={'rendered':'.qa/render.png'}),
                    entry('tool_result', name='render_file', tool_call_id='render', text=json.dumps({'rendered':'.qa/render.png'}))]
    assert reconcile_experiments([task], runs)==3
    assert [row['outcome'] for row in task['experiments']]==['failed','failed','passed']


def test_invocation_without_result_is_not_claimed_to_have_executed():
    task, run, runs = setup()
    run['trace']=[entry('tool_call',name='run_check',tool_call_id='c',arguments={'command':'app'})]
    assert reconcile_experiments([task],runs)==0
    assert not task.get('experiments')
    run['status']='interrupted'
    assert reconcile_experiments([task],runs)==0


def test_query_is_newest_first_paginated_filtered_and_task_scoped():
    task, run, runs = setup()
    run['trace']=[entry('diagnostic_report',report={'passed':i%2==0,'exit_code':i%2}) for i in range(5)]
    other=dict(id=2,version=1,state='ongoing')
    runs['other']=dict(id='other',task_id=2,agent='Ada',task_version=1,status='running',trace=[entry('program_report',report={'passed':True})])
    reconcile_experiments([task,other],runs)
    page=query_experiments(task,runs)
    assert [r['trace_index'] for r in page['experiments']]==[4,3,2]
    assert page['next_offset']==3 and page['total']==5
    assert len(query_experiments(task,runs,offset=3)['experiments'])==2
    assert query_experiments(task,runs,outcome='failed')['total']==2
    assert query_experiments(task,runs,query='exit=1')['total']==2
    with pytest.raises(ValueError): query_experiments(task,runs,experiment_id='other:0')
    assert len(other['experiments'])==1


def test_unchanged_trace_is_not_rescanned_and_append_reads_only_new_entries():
    class Indexed(list):
        reads=[]
        def __getitem__(self,index):
            self.reads.append(index)
            return super().__getitem__(index)
        def __iter__(self):
            raise AssertionError('Never rescan whole traces')
    task,run,runs=setup()
    trace=Indexed([entry('diagnostic_report',report={'passed':True})])
    run['trace']=trace
    reconcile_experiments([task],runs)
    trace.reads.clear()
    assert reconcile_experiments([task],runs)==0 and not trace.reads
    trace.append(entry('program_report',report={'passed':False}))
    assert reconcile_experiments([task],runs)==1 and trace.reads==[1]


def test_historical_version_and_advisory_staleness_survive_current_task_revision():
    task,run,runs=setup()
    run['kind']='consultation'
    run['trace']=[entry('program_report',report={'passed':True,'stale':True,'advisory':True})]
    task['version']=8
    reconcile_experiments([task],runs)
    row=task['experiments'][0]
    assert row['task_version']==2 and row['advisory'] and row['stale']
    assert task['state']=='ongoing' and not task.get('accepted_by')


def test_legacy_terminal_input_note_describes_request_not_execution_and_detail_has_stimulus():
    task,run,runs=setup()
    call=entry('tool_call',name='run_check',tool_call_id='c',arguments={
        'command':'app','terminal_actions':[{'action':'send','text':'hello\\r'}]})
    run['trace']=[call,entry('diagnostic_report',report={'passed':False,'terminal':{'steps':[]}})]
    reconcile_experiments([task],runs)
    row=task['experiments'][0]
    note=row['diagnostics']['request_input_note']
    assert 'no actual Enter' in note and 'not proof' in note
    assert 'sent_enter' not in row['diagnostics'].get('terminal',{})
    assert 'hello' not in json.dumps(row)
    detail=query_experiments(task,runs,experiment_id=row['id'])
    assert detail['call']==call and detail['call_reference']['trace_index']==0
    detail['call']['arguments']['command']='modified copy'
    assert call['arguments']['command']=='app'


def test_office_save_and_restart_keep_active_experiments_and_scoped_tool_access(tmp_path):
    from theoffice.engine import Office
    office=Office(tmp_path,llm=object())
    restored=None
    try:
        office.new_project('Experiment persistence')
        task=office.create_task('Exercise the application',owner='Linus',state='backlog',audience='internal')
        task['state']='ongoing'
        run=dict(id='persisted',task_id=task['id'],task_version=task['version'],agent='Linus',kind='task',status='running',
                 trace=[entry('diagnostic_report',report={'passed':False,'exit_code':1,'failure_stage':'run'})])
        office.runs[run['id']]=run
        office._save()
        assert len(task['experiments'])==1
        tool=office.tools_for(office.agents['Linus'],run)['task_experiments']
        value=json.loads(tool(task_id=task['id']))
        assert value['experiments'][0]['id']=='persisted:0'
        restored=Office(tmp_path,llm=object())
        saved=restored.task(task['id'])
        assert len(saved['experiments'])==1
        assert restored.runs['persisted']['status']=='interrupted'
        restored._save()
        assert len(saved['experiments'])==1
        assert query_experiments(saved,restored.runs,experiment_id='persisted:0')['record']==run['trace'][0]
    finally:
        for room in (restored,office):
            if room:
                room.pool.shutdown(wait=True)
                room.preview_sites.shutdown()
