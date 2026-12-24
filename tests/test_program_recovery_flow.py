"""Program lifecycle regressions from Floor 3: no live rooms or models."""
import json
from unittest.mock import patch
import pytest
from theoffice.engine import Office
from theoffice.collaboration_policy import customer_issue

@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path,llm=object());o.new_project('Program lifecycle')
    o.path('cli.py').write_text('print("ready")\n')
    yield o
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()

def program(o,title='CLI',owner='Linus'):
    t=o.create_task(title,owner=owner,state='backlog',audience='internal')
    t.update(state='review',program={'command':'python3 cli.py'},review={'status':'blocked'},team_hold='Needs executable verification')
    return t

def reviewer(o,t):
    run=dict(id='qa',kind='review',task_id=t['id'],task_version=t['version'],agent='Riley',cancel=False,trace=[])
    return run,o.tools_for(o.agents['Riley'],run)

def test_program_recovery_three_attempts_and_honest_notice(office):
    t=program(office)
    for attempt in (1,2,3):
        office.recover_verification();m=office.meetings[0]
        assert t['verification_recovery']['attempts']==attempt
        assert m['a']=='Theo' and m['kind']=='verification_recovery'
        m['status']='first';office._complete(office.agents['Theo'],{'kind':'meeting','meeting':m},'Repair setup')
        m['status']='second';office._complete(office.agents['Linus'],{'kind':'meeting','meeting':m},'Use isolated toolchain')
        assert t['state']=='todo';assert t.get('recovery_epoch',0)==0
        office.meetings.clear();t.update(state='review',team_hold='Still blocked')
    office.recover_verification();assert not office.meetings
    assert t['verification_recovery']['status']=='exhausted'
    assert office.customer_status(t)['action']=='wait'
    assert 'No customer action' in customer_issue(t)['doing']
    assert not office.snapshot()['attention']

def test_identical_program_commands_do_not_shadow_tasks(office):
    a=program(office,'First');b=program(office,'Second',owner='Ada')
    office.recover_verification();assert office.meetings[0]['task_id']==a['id']
    a['state']='done';office.meetings.clear();office.recover_verification()
    assert office.meetings[0]['task_id']==b['id']

def test_program_recovery_obeys_pause_and_stop(office):
    t=program(office);office.project['paused_at']='2026-11-14T00:00:00+00:00'
    office.recover_verification();assert not office.meetings
    office.project.pop('paused_at');office.runs['stop']=dict(id='stop',task_id=t['id'],cancel=True,status='stopped')
    office.recover_verification();assert not office.meetings

def test_program_product_failure_supports_repair_but_environment_does_not(office):
    t=program(office);r,tools=reviewer(office,t)
    report=json.loads(tools['run_program'](expect_output='missing'))
    assert not report['passed']
    tools['finish_review']('changes_requested','Wrong output',defects=['Missing required greeting'])
    assert r['verdict']['verdict']=='changes_requested'
    r['program_checks'][0].update(failure_class='infrastructure',exit_code=126)
    result=tools['finish_review']('changes_requested','Cannot launch',defects=['Cargo blocked'])
    assert r['verdict']['verdict']=='blocked' and 'Changed from changes_requested' in result

def test_build_failure_is_product_evidence_and_republish_invalidates_checks(office):
    t=program(office);t['program']['build_command']='python3 -c "raise SystemExit(3)"'
    r,tools=reviewer(office,t);report=json.loads(tools['run_program']())
    assert report['failure_class']=='product'
    tools['finish_review']('changes_requested','Build fails',defects=['Build exits three'])
    assert r['verdict']['verdict']=='changes_requested'
    t['program']={'command':'python3 cli.py'};tools['run_program'](expect_output='ready')
    t['program']['command']='python3 missing.py'
    with pytest.raises(ValueError,match='run_program'):tools['finish_review']('pass','Old test passed')

def test_source_evidence_requires_a_successful_read(office):
    t=program(office);r,tools=reviewer(office,t)
    r['trace']=[dict(kind='tool_call',name='read_file',arguments={'path':'cli.py'},tool_call_id='read'),dict(kind='tool_result',name='read_file',text='ERROR: denied',tool_call_id='read')]
    with pytest.raises(ValueError,match='read in this review'):tools['finish_review']('changes_requested','Missing implementation',defects=['No tool loop'],source_evidence=['cli.py'])
    r['trace'][-1]['text']='print("ready")'
    tools['finish_review']('changes_requested','Missing implementation',defects=['No tool loop'],source_evidence=['cli.py'])
    assert r['verdict']['verdict']=='changes_requested'

def test_scheduler_uses_graph_hold_and_milestone_readiness(office):
    t=office.create_task('Held',owner='Linus',state='todo');t['team_hold']='Needs decision'
    calls=[]
    with patch.object(office,'_start',side_effect=lambda *a,**k:calls.append((a,k))),patch.object(office,'audit_board'),patch.object(office,'recover_orchestration'),patch.object(office,'rescue_stranded'):
        office.tick();assert not calls
        t.pop('team_hold');office.tick();assert any(a[2]=='task' for a,k in calls)

def test_changed_program_contract_rejects_recovery_handoff(office):
    t=program(office);office.recover_verification();m=office.meetings[0]
    m['status']='first';office._complete(office.agents['Theo'],{'kind':'meeting','meeting':m},'Repair setup')
    t['program']['command']='python3 cli.py changed'
    m['status']='second';office._complete(office.agents['Linus'],{'kind':'meeting','meeting':m},'Old plan')
    assert t['state']=='review' and t['verification_recovery']['status']=='failed'

def test_manager_cannot_bypass_exhausted_budget(office):
    t=program(office);t['verification_recovery']={'status':'exhausted','attempts':3,'epoch':0}
    with pytest.raises(ValueError,match='exhausted'):office.manage_delivery_task('Theo',t['id'],'resume','Try again')
    with pytest.raises(ValueError,match='exhausted'):office.request_changes(t['id'],'Try again',author='Theo')
    office.request_changes(t['id'],'I explicitly want a fresh attempt',author='You')
    assert t['state']=='todo' and t['recovery_epoch']==1
    assert office.customer_status(t)['action']!='inspect'
