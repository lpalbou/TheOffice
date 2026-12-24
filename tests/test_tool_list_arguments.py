"""List arguments a model sends in another shape are read when they have one reading, otherwise refused with the expected
form, never a Python error ("invalid literal for int() with base 10: '#1'") or a value stored wrong (choices 'A or B')."""
import json

import pytest

from theoffice.engine import Office


@pytest.fixture
def room(tmp_path):
    office = Office(tmp_path); office.new_project('Lists')
    office.create_task('Spec', owner='Mara', state='todo', deliverable_type='document', output_paths=['spec.md'])
    yield office, office.tools_for(office.agents['Theo'], dict(id='c', kind='chat', agent='Theo', cancel=False))
    office.pool.shutdown(); office.preview_sites.shutdown()


def test_task_numbers_accept_board_references_and_refuse_objects(room):
    office, theo = room
    made = json.loads(theo['create_task'](title='Glossary', owner='Mara', deliverable_type='document', dependencies=['#1'], output_paths=['glossary.md']))
    assert made['dependencies'] == [1]
    for bad in ([{'id': 1}], 'one', ['spec']):
        with pytest.raises(ValueError, match=r'list of task numbers, for example \[3, 5\]'):
            theo['create_task'](title='Index page', owner='Mara', deliverable_type='document', dependencies=bad)
    task = office.task(made['id'])
    revised = json.loads(theo['revise_task'](task_id=task['id'], context='Terms.', acceptance_criteria=['Lists terms'], dependencies=['1'], owner='Mara', expected_version=task['version']))
    assert revised['dependencies'] == [1]


def test_customer_choices_are_answers_not_characters_or_objects(room):
    office, theo = room
    for bad in ('Yes or no', [{'label': 'Yes'}], ['Yes', '']):
        with pytest.raises(ValueError, match=r'list of short answers'):
            theo['ask_customer'](question='Keep the dark theme?', choices=bad)
    assert not office.project.get('customer_questions')
    theo['ask_customer'](question='Keep the dark theme?', choices=[' Yes ', 'No'])
    assert office.project['customer_questions'][-1]['choices'] == ['Yes', 'No']
