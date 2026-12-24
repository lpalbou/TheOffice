"""Combined build check should be legible from a small board and a task lookup."""
import copy
import json

import pytest

import theoffice.content_plan as content_plan
from theoffice.team_context import build_context
import test_codex_review_parts as scenarios
import test_codex_bounded_overview as overview


@pytest.fixture
def split():
    sample = scenarios.SplitChecks()
    sample.setUp()
    try:
        yield sample
    finally:
        sample.doCleanups()


def reader(sample):
    return sample.o.tools_for(sample.o.agents['Theo'], dict(kind='audit'))['project_info']


def test_final_expert_footer_does_not_replace_combined_result(split):
    for _ in range(4):
        split.submit()
        assert split.t['review']['status'] == 'pending'
        assert not split.t.get('last_report')
        with pytest.raises(ValueError, match='no completed report'):
            reader(split)(task_id=split.t['id'], field='check')
    split.submit()
    check = split.o.project['content_plan']['checks'][-1]
    result = split.t['solution']
    assert f"{len(check['brief'])} requirements" in result and len(check['brief']) == 17
    assert f"{check['uses']} product uses" in result and '0 of 0' not in result
    assert result == split.t['review']['text'] == split.t['review']['summary']
    report = split.t['last_report']
    assert report['text'] == result and report['version'] == split.t['version']
    assert report['kind'] == 'review' and report['agent'] == 'Riley'
    assert report['run_id'] == check['run_id'] and report['time'] == check['time']
    assert json.loads(reader(split)(task_id=split.t['id'], field='last_report')) == report
    assert split.t['review']['verdict'] == 'pass'


def test_unverified_retry_never_invents_a_positive_report(split):
    for _ in range(10):
        split.submit(silent=True)
    t = split.t
    assert t['review']['verdict'] == 'unverified' and 'unverified' in t['solution']
    assert '0 of 0' not in t['solution']
    assert not t.get('last_report')
    page = json.loads(reader(split)(task_id=t['id'], field='check'))
    assert page['check']['unreported'] and not page['check']['clean']


def test_missing_part_lines_are_unobserved_and_other_results_remain_available(split):
    missing = len(split.t['build_check']['parts'][0]['lines'])
    split.submit(silent=True)
    split.submit(silent=True)
    for _ in range(4):
        split.submit()
    result = split.t['solution']
    assert f'{missing} unobserved' in result and '17 requirements' in result
    assert '0 failing' in result


def test_all_observations_and_payloads_exact_even_across_pages(split):
    original = dict(title='Wrong owner on the desk', where='Desk', steps='Swap player', severity='low')
    split.submit(defects=[original])
    split.submit(defects=[dict(original, severity='high', steps='Pass keyboard')])
    for _ in range(3):
        split.submit()
    t = split.t
    check = split.o.project['content_plan']['checks'][-1]
    check['frozen']['manifest_extra'] = 'trial ♧ ' * 8500
    check['future_metadata'] = 'NOT LOST'
    # One defect a title across the parts, at its worst severity and with that part's evidence (21 December: a check listed one title five times).
    assert len(check['defects']) == 1 and '1 defect reports' in t['solution']
    assert (check['defects'][0]['severity'], check['defects'][0]['steps']) == ('high', 'Pass keyboard')
    assert t['solution'].count('Wrong owner on the desk') == 1
    assert t['review']['verdict'] == 'incomplete'
    first = json.loads(reader(split)(task_id=t['id'], field='check'))
    assert first['text'].startswith('{"combined_summary":') and 'Wrong owner on the desk' in first['text']
    combined = overview.read_pages(reader(split), task_id=t['id'], field='check')
    assert combined['check'] == check and combined['combined_summary'] == t['solution']
    assert not combined['check']['clean']


def test_legacy_task_brief_and_context_use_stored_check_without_mutating_the_task(split):
    for _ in range(5): split.submit()
    t = split.t
    historic = '0 of 0 things the brief asks for work'
    t['review'].update(summary=historic,text=historic)
    t['solution'] = historic
    t.pop('last_report',None)
    t['evidence'] = ['sample ' * 7000]
    prior=copy.deepcopy(t)
    check = split.o.project['content_plan']['checks'][-1]
    small = json.loads(reader(split)(task_id=t['id']))
    if 'next_start_char' in small: small = overview.read_pages(reader(split), task_id=t['id'])
    assert '17 requirements' in small['solution'] and 'field="check"' in small['record_access']
    assert json.loads(reader(split)(task_id=t['id'], field='last_report')) is None
    assert json.loads(reader(split)(task_id=t['id'], field='solution')) == historic
    assert overview.read_pages(reader(split), task_id=t['id'], field='full') == prior
    snap = overview.archive(2500,opened=40)
    snap['tasks'][t['id']-1] = t
    snap['project']['content_plan'] = dict(checks=[check])
    for task_id in (None, t['id']):
        ctx = build_context(snap,dict(name='Mara',role='Architect'),task_id=task_id,run_kind='consultation')
        board = ctx['sections']['board']
        assert board['latest_check']['task_id'] == t['id']
        assert board['latest_check']['summary'] == small['solution']
        assert ctx['manifest']['board_tokens'] <= 6500
        if task_id is None:
            assert ctx['manifest']['estimated_tokens'] <= 10000
        else:
            assert ctx['sections']['assignments'][0]['review']['summary'] == small['solution']
    assert t == prior


def test_newer_round_does_not_replace_earlier_lookup_or_count_unobserved_as_failed(split):
    for _ in range(5): split.submit()
    old = split.o.project['content_plan']['checks'][-1]
    new = dict(old,task_id=old['task_id']+100,round=3,clean=False,
               brief=[dict(status='not observed',ok=False),dict(ok=True),dict(ok=False)],
               defects=[dict(severity='low',title='small'),dict(severity='low',title='minor'),
                        dict(severity='high',title='Frozen on next visit')])
    split.o.project['content_plan']['checks'].append(new)
    assert content_plan.saved_check(split.o.project) is new
    assert content_plan.saved_check(split.o.project,old['task_id']) is old
    assert '17 requirements' in content_plan.check_page(old)['combined_summary']
    summary = content_plan.check_headline(new)
    assert '1 working, 1 failing, 1 unobserved' in summary and 'Frozen on next visit' in summary
    assert 'minor' not in summary
    with pytest.raises(ValueError,match='field'):
        reader(split)(task_id=split.base['id'], field='check')
