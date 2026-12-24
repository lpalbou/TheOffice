"""Offline evaluator contracts; no model calls or existing application execution."""
import copy
import importlib.util
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('campaign_acceptance', Path(__file__).parents[1]/'scripts/campaign_acceptance.py')
acceptance = importlib.util.module_from_spec(spec); spec.loader.exec_module(acceptance)


def room(tmp_path):
    root = tmp_path/'projects'; site = root/'experiment-room'; site.mkdir(parents=True)
    (site/'app.py').write_text('print("RESULT")\n')
    saved = dict(project=dict(id=site.name, paused_at='2026-11-14T00:00:00Z'), runs={},
                 tasks=[dict(id=1,version=7,program=dict(command='python3 app.py'))])
    (site/'.office.json').write_text(json.dumps(saved))
    return root, site, saved


def scenario(provider=False):
    return dict(kind='tui', readiness_text='READY', checks=[dict(name='response',text='EARTH' if provider else 'RESULT')],
                provider_check=provider, actions=[dict(action='wait_for',text='READY',timeout=5),
                    dict(action='send',text=acceptance.PROMPT if provider else 'question'),dict(action='press',key='Enter'),
                    dict(action='assert_screen',text='EARTH' if provider else 'RESULT'),dict(action='press',key='Ctrl+C'),
                    dict(action='wait_exit',timeout=5)])


def success(provider=False):
    return dict(exit_code=0, duration_s=.1, timed_out=False, runner_terminated=False,stdout='',stderr='',
                terminal=dict(sent_enter=True,literal_enter_escape=False,
                              steps=[dict(action=action['action'],passed=True) for action in scenario(provider)['actions']],
                              assertions=[dict(text='EARTH' if provider else 'RESULT',passed=True,matches_prior_input=False)]))


def phase():
    return dict(project_id='experiment-room',active=True,runner_pid=os.getpid(),
                expires_at=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat(),provider='AIRelays',model='gpt-6-luna',
                proxy_url='http://127.0.0.1:19001/v1',environment={'OPENAI_BASE_URL':'http://127.0.0.1:19001/v1','OPENAI_API_KEY':'secret'})


def test_default_inspection_does_not_run_and_records_version(tmp_path,monkeypatch):
    root, site, saved = room(tmp_path)
    monkeypatch.setattr(acceptance.programs,'run',lambda *a,**k: pytest.fail('Inspection executed program'))
    receipt=acceptance.evaluate(root,site.name,1,scenario(),{'project_ids':[site.name]},tmp_path/'receipt.json')
    assert receipt['mode']=='inspect' and not receipt['rubric']['product_accepted']
    assert receipt['task_version']==7 and receipt['artifact_hashes']['app.py']
    assert json.loads((site/'.office.json').read_text())==saved


def test_scope_and_pause_fail_closed(tmp_path):
    root,site,saved=room(tmp_path)
    with pytest.raises(ValueError,match='allowlisted'):
        acceptance.candidate(root,site.name,1,{'project_ids':[]})
    saved['project'].pop('paused_at'); (site/'.office.json').write_text(json.dumps(saved))
    with pytest.raises(ValueError,match='Pause and drain'):
        acceptance.candidate(root,site.name,1,{'project_ids':[site.name]})
    acceptance.candidate(root,site.name,1,{'rooms':{'arm':{'project_id':site.name}}},allow_active=True)


def test_scenario_requires_real_enter_and_distinct_provider_answer():
    valid=scenario(True);acceptance.validate_scenario(valid)
    invalid=copy.deepcopy(valid);invalid['actions'][1]['text']='EARTH '+acceptance.PROMPT
    with pytest.raises(ValueError,match='never type'):
        acceptance.validate_scenario(invalid)
    invalid=copy.deepcopy(valid);invalid['actions'][0]['text']='Guessed marker'
    with pytest.raises(ValueError,match='readiness'):
        acceptance.validate_scenario(invalid)


def test_input_echo_cleanup_and_missing_readiness_do_not_pass():
    result=success();result['terminal']['assertions'][0]['matches_prior_input']=True
    assert not acceptance.rubric(result,scenario())['scenario_passed']
    result=success();result['runner_terminated']=True
    assert not acceptance.rubric(result,scenario())['scenario_passed']
    result=success();result['terminal']['steps'][0]['passed']=False
    assert not acceptance.rubric(result,scenario())['scenario_passed']


def test_screen_alone_is_not_real_provider_proof():
    assert not acceptance.rubric(success(True),scenario(True))['scenario_passed']
    unrelated=[dict(request_prompt_matches=True,response_contains_expected=False),dict(request_prompt_matches=False,response_contains_expected=True)]
    assert not acceptance.rubric(success(True),scenario(True),unrelated)['scenario_passed']
    correlated=[dict(request_prompt_matches=True,response_contains_expected=True,usage_settled=True)]
    assert acceptance.rubric(success(True),scenario(True),correlated)['scenario_passed']


def test_wait_only_behavior_is_accepted_with_the_same_input_echo_limits():
    s=scenario(True);s['actions'][3]['action']='wait_for'
    acceptance.validate_scenario(s)
    result=success(True);result['terminal']['steps'][3]['action']='wait_for'
    result['terminal']['assertions']=[]
    result['terminal']['observations']=[dict(action='wait_for',index=0,text='READY',passed=True,after_input=False,matches_prior_input=False),
        dict(action='wait_for',index=3,text='EARTH',passed=True,after_input=True,matches_prior_input=False)]
    correlated=[dict(request_prompt_matches=True,response_contains_expected=True)]
    assert acceptance.rubric(result,s,correlated)['scenario_passed']
    result['terminal']['observations'][1]['matches_prior_input']=True
    assert not acceptance.rubric(result,s,correlated)['scenario_passed']
    result['terminal']['observations']=result['terminal']['observations'][:1]
    checks={c['name']:c['status'] for c in acceptance.rubric(result,s,correlated)['checks']}
    assert checks['response']=='unverified'


def test_expired_or_foreign_phase_is_rejected():
    p=phase();p['active']=False
    with pytest.raises(ValueError,match='live phase'):acceptance.phase_environment(p,'experiment-room')
    p=phase();p['expires_at']='2020-01-01T00:00:00Z'
    with pytest.raises(ValueError,match='expired'):acceptance.phase_environment(p,'experiment-room')
    p=phase();p['proxy_url']='https://external.test/v1'
    with pytest.raises(ValueError,match='local campaign'):acceptance.phase_environment(p,'experiment-room')


def test_private_saved_proxy_config_must_match_phase(tmp_path):
    _,site,_=room(tmp_path);p=phase();p.pop('environment')
    path=site/'endpoint.json';path.write_text(json.dumps(dict(base_url=p['proxy_url'],model='gpt-6-luna',api_key='private')));path.chmod(0o600)
    p['environment_file']=str(path)
    assert acceptance.phase_environment(p,site.name,site)['OPENAI_API_KEY']=='private'
    path.chmod(0o644)
    with pytest.raises(ValueError,match='private file'):acceptance.phase_environment(p,site.name,site)


def test_launch_uses_published_entry_and_only_new_proxy_observations(tmp_path,monkeypatch):
    root,site,_=room(tmp_path);observations=[dict(request_prompt_matches=True,response_contains_expected=True)]
    def run(workspace,program,**kwargs):
        assert workspace==site and program=={'command':'python3 app.py'}
        assert kwargs['scratch'].parent==tmp_path and kwargs['network_enabled']
        assert kwargs['environment_variables']['OPENAI_API_KEY']=='secret'
        return success(True)
    monkeypatch.setattr(acceptance.programs,'run',run)
    receipt=acceptance.evaluate(root,site.name,1,scenario(True),{'project_ids':[site.name]},tmp_path/'receipt.json',launch=True,phase=phase(),observer=lambda:observations)
    assert not receipt['rubric']['scenario_passed']  # only preexisting matching call
    assert receipt['proxy_attestations']==[] and 'secret' not in json.dumps(receipt)


@pytest.mark.parametrize('value', ['true', 1, 0, None, [], {}])
def test_network_enabled_requires_boolean(value):
    s=scenario();s['network_enabled']=value
    with pytest.raises(ValueError,match='network_enabled must be a boolean'):
        acceptance.validate_scenario(s)


@pytest.mark.parametrize('phase_state', ['missing', 'expired'])
def test_manual_network_execution_requires_valid_phase_before_launch(tmp_path,monkeypatch,phase_state):
    root,site,_=room(tmp_path);s=scenario();s['network_enabled']=True
    p=None if phase_state=='missing' else dict(phase(),expires_at='2020-01-01T00:00:00Z')
    monkeypatch.setattr(acceptance.programs,'run',lambda *a,**k:pytest.fail('Invalid phase executed application'))
    with pytest.raises(ValueError):
        acceptance.evaluate(root,site.name,1,s,{'project_ids':[site.name]},tmp_path/'receipt.json',launch=True,phase=p)


def test_manual_network_scenario_permits_declared_build_without_provider_claim(tmp_path,monkeypatch):
    root,site,saved=room(tmp_path);saved['tasks'][0]['program']['build_command']='cargo build'
    (site/'.office.json').write_text(json.dumps(saved))
    s=scenario();s['network_enabled']=True
    def run(workspace,program,**kwargs):
        assert program['build_command']=='cargo build' and kwargs['network_enabled']
        assert kwargs['environment_variables']['OPENAI_API_KEY']=='secret'
        result=success();result['build']={'exit_code':0}
        return result
    monkeypatch.setattr(acceptance.programs,'run',run)
    receipt=acceptance.evaluate(root,site.name,1,s,{'project_ids':[site.name]},tmp_path/'receipt.json',launch=True,phase=phase())
    assert receipt['rubric']['scenario_passed'] and receipt['network_enabled']
    assert 'real provider response' not in [c['name'] for c in receipt['rubric']['checks']]
    assert 'does not prove absence of inference' in receipt['network_note']
    assert 'secret' not in json.dumps(receipt)


def test_manual_scenario_network_defaults_off_even_when_phase_supplied(tmp_path,monkeypatch):
    root,site,_=room(tmp_path)
    def run(*args,**kwargs):
        assert not kwargs['network_enabled'] and kwargs['environment_variables']=={}
        return success()
    monkeypatch.setattr(acceptance.programs,'run',run)
    receipt=acceptance.evaluate(root,site.name,1,scenario(),{'project_ids':[site.name]},tmp_path/'receipt.json',launch=True,phase=phase())
    assert not receipt['network_enabled']


def test_changed_sources_invalidate_result(tmp_path,monkeypatch):
    root,site,_=room(tmp_path)
    def run(*a,**k):
        (site/'app.py').write_text('print("CHANGED")');return success()
    monkeypatch.setattr(acceptance.programs,'run',run)
    receipt=acceptance.evaluate(root,site.name,1,scenario(),{'project_ids':[site.name]},tmp_path/'receipt.json',launch=True)
    assert not receipt['source_unchanged'] and receipt['rubric']['stale'] and not receipt['rubric']['scenario_passed']


def test_credential_bearing_transcripts_are_withheld_but_qualifications_survive():
    result=success(True);result['terminal'].update(screen='se\ncret',observation_note='Input-only assertion',sent_enter=False)
    safe=acceptance.receipt_result(result,True)
    assert 'se\ncret' not in str(safe)
    assert safe['terminal']['observation_note']=='Input-only assertion' and safe['terminal']['sent_enter'] is False


def test_changed_task_declaration_invalidates_result_even_if_files_are_unchanged(tmp_path,monkeypatch):
    root,site,saved=room(tmp_path)
    def run(*a,**k):
        saved['tasks'][0]['version']=8
        (site/'.office.json').write_text(json.dumps(saved))
        return success()
    monkeypatch.setattr(acceptance.programs,'run',run)
    receipt=acceptance.evaluate(root,site.name,1,scenario(),{'project_ids':[site.name]},tmp_path/'receipt.json',launch=True)
    assert receipt['source_unchanged'] and not receipt['declaration_unchanged']
    assert receipt['rubric']['stale'] and not receipt['rubric']['scenario_passed']


def test_file_checks_observe_actual_changed_bytes_not_model_claims():
    s=scenario();s['file_checks']=[dict(name='written payload',path='out/result.txt',equals='exact payload\n')]
    acceptance.validate_scenario(s)
    result=success();result['stdout']='Written exact payload';result['files']=[]
    grade=acceptance.rubric(result,s)
    assert not grade['scenario_passed']
    assert next(c for c in grade['checks'] if c['name']=='written payload')['status']=='unverified'
    result['files']=[dict(path='out/result.txt',bytes=14,text='exact payload\n')]
    assert acceptance.rubric(result,s)['scenario_passed']
    result['files'][0]['text']='wrong payload\n'
    assert not acceptance.rubric(result,s)['scenario_passed']


@pytest.mark.parametrize('entries', [[],[dict(path='out.txt',bytes=5000)],
    [dict(path='out.txt',text='expected'),dict(path='out.txt',text='expected')]])
def test_missing_omitted_binary_and_ambiguous_file_reports_are_unverified(entries):
    s=scenario();s['file_checks']=[dict(name='file contents',path='out.txt',contains='expected')]
    result=success();result.update(files=entries,files_omitted=55)
    grade=acceptance.rubric(result,s)
    assert not grade['scenario_passed']
    assert next(c for c in grade['checks'] if c['name']=='file contents')['status']=='unverified'


def test_changed_file_contains_and_empty_file_equality_are_explicit():
    s=scenario();s['file_checks']=[dict(name='contains',path='out.txt',contains='middle'),dict(name='empty',path='empty.txt',equals='')]
    acceptance.validate_scenario(s)
    result=success();result['files']=[dict(path='out.txt',text='start middle end'),dict(path='empty.txt',text='')]
    assert acceptance.rubric(result,s)['scenario_passed']


@pytest.mark.parametrize('check', [dict(path='../outside',equals='x'),dict(path='/outside',equals='x'),
    dict(path='out',absent=False),dict(path='out',contains=''),dict(path='out',equals='x'*4001),
    dict(path='out',equals='x',contains='x')])
def test_file_check_scope_limits_and_absence_are_validated(check):
    s=scenario();s['file_checks']=[dict(name='file',**check)]
    with pytest.raises(ValueError):acceptance.validate_scenario(s)


def test_aborted_response_wait_leaves_later_approval_checks_unverified():
    s=scenario(True)
    s['checks'].append(dict(name='approval',text='APPROVAL REQUIRED'))
    s['actions'][3:3]=[dict(action='wait_for',text='EARTH',timeout=5)]
    s['actions'][5:5]=[dict(action='send',text='write a file'),dict(action='press',key='Enter'),
                      dict(action='wait_for',text='APPROVAL REQUIRED',timeout=5),dict(action='assert_screen',text='APPROVAL REQUIRED')]
    result=success(True)
    result['terminal']['steps']=[dict(action=a['action'],passed=i!=3) for i,a in enumerate(s['actions'][:4])]
    result['terminal']['assertions']=[]
    result['runner_terminated']=True
    grades={c['name']:c['status'] for c in acceptance.rubric(result,s)['checks']}
    assert grades['application ready']=='passed'
    assert grades['response']=='failed'
    assert grades['approval']=='unverified'


def test_failed_readiness_leaves_all_behavior_checks_unverified():
    s=scenario();s['file_checks']=[dict(name='written',path='out.txt',equals='result')]
    result=success();result['terminal']['steps']=[dict(action='wait_for',passed=False)]
    result['terminal']['assertions']=[]
    result['files']=[dict(path='out.txt',text='result')]
    grades={c['name']:c['status'] for c in acceptance.rubric(result,s)['checks']}
    assert grades['application ready']=='failed'
    assert grades['response']=='unverified' and grades['written']=='unverified'


def test_successful_wait_without_reached_assertion_is_not_a_behavior_pass():
    s=scenario();s['actions'].insert(3,dict(action='wait_for',text='RESULT',timeout=5))
    result=success();result['terminal']['steps']=[dict(action=a['action'],passed=True) for a in s['actions'][:4]]
    result['terminal']['assertions']=[]
    grades={c['name']:c['status'] for c in acceptance.rubric(result,s)['checks']}
    assert grades['response']=='unverified'


def test_direct_final_file_observations_grade_unchanged_and_absent_paths():
    s=scenario();s['file_checks']=[dict(name='existing',path='existing.txt',equals='unchanged'),dict(name='present',path='existing.txt',exists=True),dict(name='denied path',path='denied.txt',exists=False)]
    acceptance.validate_scenario(s)
    result=success();result['files']=[]
    result['file_observations']=[dict(path='existing.txt',status='observed',exists=True,type='file',text='unchanged',text_complete=True),dict(path='denied.txt',status='missing',exists=False,type=None,text_complete=False)]
    assert acceptance.rubric(result,s)['scenario_passed']
    result['file_observations'][0]=dict(path='existing.txt',status='missing',exists=False,type=None,text_complete=False)
    grades={c['name']:c['status'] for c in acceptance.rubric(result,s)['checks']}
    assert grades['existing']=='failed' and grades['present']=='failed' and grades['denied path']=='passed'


def test_legacy_absence_and_incomplete_observations_stay_unverified():
    s=scenario();s['file_checks']=[dict(name='absent',path='out.txt',exists=False)]
    assert not acceptance.rubric(success(),s)['scenario_passed']
    s['file_checks']=[dict(name='content',path='out.txt',equals='value')]
    for observation in [dict(status='unavailable',exists=None),dict(status='observed',exists=True,type='file',text_complete=False),dict(status='observed',exists=True,type='file',text='[REDACTED]',text_complete=True,text_redacted=True)]:
        result=success();result['file_observations']=[dict(path='out.txt',**observation)]
        grades={c['name']:c['status'] for c in acceptance.rubric(result,s)['checks']}
        assert grades['content']=='unverified'


@pytest.mark.parametrize('failed_step',[False,True])
def test_incomplete_or_failed_interaction_cannot_prove_file_denial(failed_step):
    s=scenario();s['file_checks']=[dict(name='denied file',path='denied.txt',exists=False),dict(name='content',path='out.txt',equals='expected')]
    result=success()
    if failed_step:
        result['terminal']['steps'][2]['passed']=False
    else:
        result['terminal']['steps']=result['terminal']['steps'][:2]
    result['file_observations']=[dict(path='denied.txt',status='missing',exists=False),dict(path='out.txt',status='observed',exists=True,type='file',text='wrong',text_complete=True)]
    grade=acceptance.rubric(result,s)
    checks={c['name']:c['status'] for c in grade['checks']}
    assert checks['application ready']=='passed' and checks['interaction script']=='failed'
    assert checks['denied file']=='unverified' and checks['content']=='unverified'
    assert not grade['scenario_passed']


def test_evaluator_requests_exact_paths_for_file_checks(tmp_path,monkeypatch):
    root,site,_=room(tmp_path);s=scenario();s['file_checks']=[dict(name='empty',path='empty.txt',equals='')]
    def run(*a,**kwargs):
        assert kwargs['observe_files']==['empty.txt']
        result=success();result['file_observations']=[dict(path='empty.txt',status='observed',exists=True,type='file',text='',text_complete=True)]
        return result
    monkeypatch.setattr(acceptance.programs,'run',run)
    receipt=acceptance.evaluate(root,site.name,1,s,{'project_ids':[site.name]},tmp_path/'receipt.json',launch=True)
    assert receipt['rubric']['scenario_passed']


def test_private_output_is_opt_in_private_and_receipt_remains_sanitized(tmp_path,monkeypatch):
    root,site,_=room(tmp_path)
    result=success(True);result['terminal']['screen']='sensitive terminal screen'
    monkeypatch.setattr(acceptance.programs,'run',lambda *a,**k:copy.deepcopy(result))
    args=(root,site.name,1,scenario(True),{'project_ids':[site.name]})
    receipt=acceptance.evaluate(*args,tmp_path/'normal.json',launch=True,phase=phase())
    assert not (tmp_path/'normal.private.json').exists() and 'private_output' not in receipt
    receipt=acceptance.evaluate(*args,tmp_path/'diagnostic.json',launch=True,phase=phase(),private_output=True)
    private=tmp_path/'diagnostic.private.json'
    assert private.stat().st_mode & 0o777 == 0o600
    assert json.loads(private.read_text())['terminal']['screen']=='sensitive terminal screen'
    assert receipt['raw_check']['terminal']['screen'].startswith('[withheld:')
    assert receipt['private_output']['sensitive'] and receipt['private_output']['public_sharing'] is False


def test_private_output_refuses_existing_symlink_and_workspace_target(tmp_path,monkeypatch):
    root,site,_=room(tmp_path)
    monkeypatch.setattr(acceptance.programs,'run',lambda *a,**k:success(True))
    target=tmp_path/'other';target.write_text('unchanged')
    (tmp_path/'diagnostic.private.json').symlink_to(target)
    with pytest.raises(FileExistsError):
        acceptance.evaluate(root,site.name,1,scenario(True),{'project_ids':[site.name]},tmp_path/'diagnostic.json',launch=True,phase=phase(),private_output=True)
    assert target.read_text()=='unchanged'
    with pytest.raises(ValueError,match='outside'):
        acceptance.evaluate(root,site.name,1,scenario(True),{'project_ids':[site.name]},site/'receipt.json',launch=True,phase=phase(),private_output=True)
    with pytest.raises(ValueError,match='executed'):
        acceptance.evaluate(root,site.name,1,scenario(),{'project_ids':[site.name]},tmp_path/'inspect.json',private_output=True)


def test_launched_evaluations_exclude_same_project_until_receipt_complete(tmp_path,monkeypatch):
    import threading
    root=tmp_path/'projects';root.mkdir();entered=threading.Event();release=threading.Event();finished=[]
    def fake(*args,**kwargs):
        if not kwargs['launch'] or args[1]=='room-b': return {'ok':True}
        entered.set();assert release.wait(3);finished.append(args[1]);return {'ok':True}
    monkeypatch.setattr(acceptance,'_evaluate',fake)
    args=(root,'room-a',1,{}, {},tmp_path/'one.json')
    thread=threading.Thread(target=lambda:acceptance.evaluate(*args,launch=True));thread.start()
    try:
        assert entered.wait(1)
        with pytest.raises(ValueError,match='already running'):
            acceptance.evaluate(*args,launch=True)
        assert acceptance.evaluate(*args,launch=False)=={'ok':True}
        assert acceptance.evaluate(root,'room-b',1,{}, {},tmp_path/'two.json',launch=True)=={'ok':True}
    finally:
        release.set();thread.join(timeout=3)
    assert not thread.is_alive() and finished==['room-a']
    assert acceptance.evaluate(*args,launch=True)=={'ok':True}


def test_evaluation_lock_releases_after_error_and_rejects_symlink(tmp_path):
    root=tmp_path/'projects';root.mkdir()
    with pytest.raises(RuntimeError):
        with acceptance.evaluation_lock(root,'room-a'): raise RuntimeError('evaluation failed')
    with acceptance.evaluation_lock(root,'room-a'): pass
    locks=root/'.campaign-evaluation-locks';lock=next(locks.iterdir());lock.unlink()
    target=tmp_path/'untouched';target.write_text('keep')
    lock.symlink_to(target)
    with pytest.raises(OSError):
        with acceptance.evaluation_lock(root,'room-a'): pass
    assert target.read_text()=='keep'


def test_evaluation_lock_blocks_other_process_and_preserves_existing_file(tmp_path):
    import subprocess
    import sys
    root=tmp_path/'projects';root.mkdir()
    with acceptance.evaluation_lock(root,'room-a'):
        lock=next((root/'.campaign-evaluation-locks').iterdir())
        lock.write_text('sentinel')
        command='from scripts.campaign_acceptance import evaluation_lock\nimport sys\nwith evaluation_lock(sys.argv[1], "room-a"): pass\n'
        process=subprocess.run([sys.executable,'-c',command,str(root)],capture_output=True,text=True,timeout=5)
        assert process.returncode != 0 and 'already running' in process.stderr
        assert lock.read_text()=='sentinel'
    with acceptance.evaluation_lock(root,'room-a'): pass
