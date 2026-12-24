"""An explicitly failing exercise stays visible. Every offer names a usable saved copy."""
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import theoffice.content_plan as content_plan
import test_codex_rounds
import test_content_plan


@pytest.fixture
def check():
    case = test_codex_rounds.BuildRound()
    case.setUp()
    try:
        yield case
    finally:
        case.doCleanups()


@pytest.mark.parametrize('before', [True,False])
@pytest.mark.parametrize('short', [True,False])
@pytest.mark.parametrize('same', [True,False])
def test_keep_failures_even_after_enough_successes(check,before,short,same):
    run,finish = check.review(check.start_check())
    tests = test_codex_rounds.EXPERT[:]
    failure = dict(test=tests[0]['test'] if same else 'Reopen from a fresh profile',
                   observed='Text lost.' if short else 'Reopening the saved data returned an empty note.',status='fails')
    tests.insert(0 if before else len(tests),failure)
    finish(check.good(),expert=tests)
    check.end_review(run)
    check.o._round_tick()
    report = check.record['checks'][-1]
    assert not report['clean'] and not check.o.final_task()
    assert failure in report['expert']
    assert len(report['expert']) == (3 if same else 4)


def test_one_success_reported_twice_is_still_one_success(check):
    run,finish = check.review(check.start_check())
    expert = test_codex_rounds.EXPERT
    finish(check.good(),expert=expert + expert)
    assert len(run['build_report']['expert']) == 3


@pytest.mark.parametrize('malformed',[dict(test=''),dict(observed='')])
def test_do_not_silently_discard_incomplete_failure(check,malformed):
    run,finish = check.review(check.start_check())
    expert = test_codex_rounds.EXPERT
    with pytest.raises(ValueError):
        finish(check.good(),expert=expert+[dict(expert[0],status='fails',**malformed)])
    assert not run.get('build_report')


def checked(case,passing=True,last=False):
    run,finish = case.review(case.start_check(last=last))
    finish(case.good() if passing else [dict(asks=case.OPEN,ok=False,observed='Nothing opened on screen when the button was clicked.')])
    case.end_review(run)
    return case.record['checks'][-1]['frozen']


def damage(case,frozen,kind):
    path = case.o.workspace/frozen['preview']
    assert path.resolve().is_relative_to(case.o.workspace.resolve())
    if kind=='empty':
        frozen['files']={}
    elif kind=='missing':
        path.unlink()
    elif kind=='edited':
        path.write_text('Wrong bytes')
    elif kind=='entry':
        frozen['preview'] += '.missing'
    elif kind=='extra':
        (path.parent/'unmeasured.txt').write_text('not in the checked copy')


@pytest.mark.parametrize('kind',['empty','missing','edited','entry','extra'])
def test_newest_clean_copy_is_verified_before_handoff(check,kind):
    frozen = checked(check)
    damage(check,frozen,kind)
    for _ in range(3):
        check.o._round_tick()
    assert not check.o.final_task()
    assert check.o.build_check_task()
    assert len([t for t in check.o.tasks if t.get('build_check') and t['state']!='done'])==1


@pytest.mark.parametrize('kind',['empty','missing','edited','entry','extra'])
def test_a_copy_that_changed_since_it_was_measured_is_not_delivered_but_checked_again(check,kind):
    # The customer is not asked: after the rounds the measured copy is delivered as it stands; a copy that changed is checked again instead.
    frozen = checked(check,False,True)
    damage(check,frozen,kind)
    check.o._round_tick()
    assert not check.o.final_task(), 'bytes nobody measured are not delivered'
    assert check.o.build_check_task() and not check.record.get('candidate') and check.record.get('copy_checks')==1
    assert not [q for q in check.o.project.get('customer_questions',[]) if q.get('candidate') is not None]


@pytest.mark.parametrize('kind',['empty','missing','edited','entry','extra'])
def test_a_damaged_copy_is_checked_again_at_most_twice_then_nothing_is_delivered(check,kind):
    frozen = checked(check,False,True)
    damage(check,frozen,kind)
    check.record['copy_checks'] = 2
    with check.o.lock: check.o._deliver_after_rounds(check.record['checks'][-1])
    assert check.record['candidate'].get('stopped') and not check.o.final_task()
    assert any('No measured copy of the build could be kept' in e['text'] for e in check.o.events)


def test_nested_browser_entry_and_cli_both_work(check):
    check.o.path('ui').mkdir()
    check.o.path('ui/start.html').write_text('Hello')
    base = check.o.base_task()
    frozen = check.o.snapshot_build(dict(base,preview='ui/start.html'))
    assert check.o.frozen_intact(frozen)
    cli = check.o.snapshot_build(dict(base,preview='',program=dict(command='python demo.py')))
    assert check.o.frozen_intact(cli)
    cli['site']='accepted-builds/no-such-copy'
    assert not check.o.frozen_intact(cli)


def test_empty_prior_manifest_is_not_a_valid_fallback():
    case = test_content_plan.Room()
    case.setUp()
    try:
        case.clean_check_with([dict(what='Variety',measured='3 waves',expected='5 waves')])
        o = case.o
        record = o.project['content_plan']
        prior = record['checks'][0]
        prior['frozen']['files'] = {}
        record['checks'] += [dict(round=i,clean=False,covered=[],criteria=prior['criteria'],brief=[],items=[],
                                  defects=[],thin=[],frozen=None) for i in range(2,content_plan.MAX_ROUNDS+1)]
        record['rounds'] = content_plan.MAX_ROUNDS
        o._round_tick()
        assert not o.final_task() and o.build_check_task(), 'an empty manifest is no copy: the build is checked again'
    finally:
        case.tearDown()
