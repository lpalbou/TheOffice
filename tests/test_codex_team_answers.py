"""What the customer answers their delegate reaches the team through the manager, not in every teammate's context.

Codex's version of this file (13 December) checked the opposite: that an answer to one of Cleo's questions appeared in
every refreshed context. The owner ruled on 14 December that Cleo speaks to Theo and Theo instructs the team; her
reading of the answer, and his run on what it changes, are tested in test_customer_delegate.py."""
import pytest
import test_customer_delegate as delegate
from theoffice.context_packets import customer_messages


@pytest.fixture
def case():
    obj = delegate.Room()
    obj.setUp()
    try:
        obj.recorded()
        yield obj
    finally:
        obj.tearDown()


def directions(case, value='Use only offline data. Never send invitations.'):
    office = case.o
    first, second = office.project['customer_questions'][:2]
    office.answer_question(second['id'], value)
    return first, second, value


@pytest.mark.parametrize('person,kind', [('Ada', 'consultation'), ('Riley', 'review'), ('Linus', 'task'), ('Mara', 'task')])
def test_an_answer_to_her_question_is_not_written_into_a_teammates_context(case, person, kind):
    o = case.o
    first, second, answer = directions(case)
    view = o.build_context(o.agents[person], run_kind=kind)['text']
    assert answer not in view and second['question'] not in view and first['question'] not in view
    assert not customer_messages(o.project, o.agents, person)
    assert o.intent()['revision'] == 2, 'it is in the record'
    assert [(r['agent'], r.get('stage')) for r in case.started] == [('Cleo', 'talk')], 'she reads it, and tells the manager what it changes'


def test_the_record_holds_it_and_the_manager_reads_it_when_she_says_it_changes_something(case):
    o = case.o
    first, second, answer = directions(case)
    assert answer in delegate.customer_delegate.context(o.intent())
    assert answer in o._plan_steps([], []) if o.base_task() else True
    talk = case.hers()[-1]
    delegate._answer(case, talk, reply='Noted: offline only, no invitations.', for_team='The product works offline only and sends no invitation.')
    [told] = case.theirs()
    assert told['agent'] == 'Theo' and answer in told['prompt'] and 'What Cleo says it changes' in told['prompt']
