import pytest
import theoffice.content_plan as plan


def old(*criteria):
    return {'criteria':list(criteria),'brief':[dict(n=i,asks=c,status='works',observed=f'Measured value number {i}.') for i,c in enumerate(criteria,1)]}


@pytest.mark.parametrize('first,second', [
    ('Score ≥ 20','Score ≤ 20'),
    ('100 ms response','10.0 ms response'),
    ('Show badge A','Show badge a'),
    ('Read +1 or -1','Read -1 or +1'),
    ('选择游戏难度','显示游戏历史'),
    ('Défilement vertical','Dfilement vertical'),
])
def test_reordered_requirements_keep_distinct_observations(first,second):
    previous=old(first,second)
    picked=plan.previous_observations(previous,[second,first])
    assert picked[second]['n']==2
    assert picked[first]['n']==1
    assert not plan.previous_observations(old(first),[second])
    with pytest.raises(ValueError,match='wording for line'):
        plan.check_report([dict(previous['brief'][0], n=2)],[],[],[],[],criteria=[first,second],need=0)


def test_duplicate_criteria_do_not_overwrite_evidence_and_other_lines_still_recover():
    a='Take the first action'
    b='Check the result'
    prior=old(a,a,b)
    assert list(plan.previous_observations(prior,[a,b]))==[b]
    assert list(plan.previous_observations(old(a,b),[a,a,b]))==[b]
    del prior['criteria']
    assert list(plan.previous_observations(prior,[a,b]))==[b]


def test_use_the_customers_recorded_wording_before_a_reviewer_abbreviation():
    p=old('The player can finish all five stages.')
    p['brief'][0]['asks']='All five stages.'
    query='The player can finish all five stages.'
    assert plan.previous_observations(p,[query])[query]['n']==1
    assert not plan.previous_observations(p,['All five stages.'])
    p['brief'][0]['n']=None
    assert not plan.previous_observations(p,[query])


def test_a_substring_cannot_turn_a_changed_measurement_into_a_pass():
    line='Return a score of 100'
    claimed='Return a score of 10'
    with pytest.raises(ValueError):
        plan.check_report([dict(asks=claimed, status='works', observed='The display showed 10.')],[],[],[],[],criteria=[line],need=0)
