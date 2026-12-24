"""A task can be blocked once per valid owner run. A note cannot reopen it."""
from pathlib import Path
import hashlib
import json
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_content_plan
from theoffice.engine import now, DELIVERY_CHOICES


@pytest.fixture(params=['base','item'])
def assignment(request):
    case=test_content_plan.Room()
    case.setUp()
    try:
        if request.param=='base':
            task=case.base('todo')
        else:
            case.base()
            case.plan({})
            [task]=case.o.open_items()
        yield case,task
    finally:
        case.tearDown()


def owner(case,t,n):
    run,tools=case.tools(t,'attempt-'+str(n))
    run.update(created=now(),agent=t['owner'],status='running',submission_required=True)
    return run,tools['report_progress']


def report(fn,reason='No parser available'):
    return fn('Cannot read the sample.','Install the offline parser.',blocker=reason,status='blocked')


def two_runs(case,t):
    o=case.o
    for n in (1,2):
        run,fn=owner(case,t,n)
        if n>1:
            with pytest.raises(ValueError,match='already reported blocked'):report(fn)
        report(fn)
        o._complete(o.agents[t['owner']],run,'Blocked on the parser.')
        run.update(status='completed',finished=now())
        assert t['state']=='backlog' and t['resume_required']
        if n==1:o.manage_delivery_task('Theo',t['id'],'resume','A different approach.')
    assert o.blocked_twice(t)


@pytest.mark.parametrize('bad',['empty','stale','conflict'])
def test_rejected_reports_cost_no_attempts(assignment,bad):
    case,t=assignment
    run,fn=owner(case,t,1)
    if bad=='stale': run['task_version']-=1
    for _ in range(3):
        with pytest.raises(ValueError):
            if bad=='conflict':
                fn('Read sample','All done',blocker='Missing parser',status='ready')
            else:report(fn,'' if bad=='empty' else 'Missing parser')
    assert not t.get('blocked_reports')
    assert not run.get('blocked_pushed')
    assert not run.get('task_submission')


def test_same_run_does_not_spend_a_second_attempt(assignment):
    case,t=assignment
    run,fn=owner(case,t,1)
    report(fn);report(fn)
    assert t['blocked_reports']['count']==1 and not case.o.blocked_twice(t)


def test_manager_and_direct_message_both_respect_the_hold(assignment):
    case,t=assignment
    o=case.o
    two_runs(case,t)
    with pytest.raises(ValueError,match='blocked 2 times'):
        o.manage_delivery_task('Theo',t['id'],'resume','Please try again.')
    o._resume_from_dm(dict(id='note',sender='Theo',task_id=t['id'],text=f"Please resume #{t['id']} now."),o.agents[t['owner']])
    assert t['state']=='backlog'
    assert not o.task_for_me(t['owner'])
    o._update_task(t['id'],dict(state='todo'),actor='You')
    assert not o.blocked_twice(t)


@pytest.mark.parametrize('retry',[False,True])
def test_customer_retry_is_explicit(assignment,retry):
    case,t=assignment
    o=case.o
    two_runs(case,t)
    q=dict(id='effort',choices=list(DELIVERY_CHOICES),office=True,task_id=t['id'],task_version=t['version'])
    o.apply_effort_choice(q,DELIVERY_CHOICES[0] if retry else 'Please wait')
    assert o.blocked_twice(t) is (not retry)
    assert bool(o.customer_stopped(t)) is (not retry)


def test_cosmetic_change_does_not_release_the_hold_but_a_new_approach_can(assignment):
    case,t=assignment
    o=case.o
    two_runs(case,t)
    def revise(text):
        o.revise_delivery_task('Theo',t['id'],text,t['acceptance_criteria'],t['dependencies'],t['owner'],t['version'])
    revise(t['context']+'.')
    assert o.blocked_twice(t)
    revise(t['context']+' Use the parser supplied with the sample.')
    assert not o.blocked_twice(t)
    o.manage_delivery_task('Theo',t['id'],'resume','The local parser is available now.')
    assert t['state']=='todo'


def test_preserve_old_counter_across_upgrade(assignment):
    case,t=assignment
    old=str(t.get('context'))+'|'+'|'.join(t.get('acceptance_criteria') or [])
    t['blocked_reports']=dict(brief=hashlib.sha256(old.encode()).hexdigest()[:16],count=2)
    assert case.o.blocked_twice(t)


def test_repeated_valid_after_bad_input_counts_once(assignment):
    case,t=assignment
    first,fn=owner(case,t,1)
    report(fn)
    case.o._complete(case.o.agents[t['owner']],first,'Blocked on the parser.')
    first.update(status='completed',finished=now())
    case.o.manage_delivery_task('Theo',t['id'],'resume','A different approach.')
    second,fn=owner(case,t,2)
    with pytest.raises(ValueError,match='concrete missing'):report(fn,'')
    assert not second.get('blocked_pushed')
    with pytest.raises(ValueError,match='already reported blocked'):report(fn)
    report(fn)
    report(fn)
    assert t['blocked_reports']['count']==2


def test_a_successful_change_preserves_the_budget(assignment):
    case,t=assignment
    run,fn=owner(case,t,1)
    run['changed_files']=['sample/records.json']
    report(fn)
    assert not t.get('blocked_reports')


def test_same_run_withdrawn_block_is_not_counted(assignment):
    case,t=assignment
    run,fn=owner(case,t,1)
    report(fn)
    case.o.record_progress(t['owner'],run,'Available now','Let QA check.',status='ready')
    assert not (t.get('blocked_reports') or {}).get('count')
    assert run['task_submission']['status']=='ready'


def test_revision_reports_that_backlog_needs_a_decision(assignment):
    case,t=assignment
    o=case.o
    two_runs(case,t)
    f=o.tools_for(o.agents['Theo'],case.theo)['revise_task']
    def revise(text):
        return json.loads(f(t['id'],text,t['acceptance_criteria'],t['dependencies'],t['owner'],t['version']))
    held=revise(t['context']+' ')
    assert 'resume_note' not in held
    normal=revise(t['context']+' Use the parser supplied with the sample.')
    assert t['state']=='backlog'
    assert 'manage_task' in normal['resume_note'] and 'action=resume' in normal['resume_note']
    assert not o.task_for_me(t['owner'])
    o.manage_delivery_task('Theo',t['id'],'resume','Parser now supplied.')
    assert t['state']=='todo'


def test_a_rejected_report_from_the_wrong_owner_is_free(assignment):
    case,t=assignment
    run,fn=owner(case,t,1)
    t['owner']='Ada' if t['owner']!='Ada' else 'Mara'
    with pytest.raises(ValueError,match='assigned owner'):report(fn)
    assert 'blocked_reports' not in t
