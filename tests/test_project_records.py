import json

import pytest

from theoffice.project_records import task_field_value


def test_alias_and_existing_values_are_unmodified():
    review = {'status': 'complete', 'verdict': 'pass'}
    task = {'id': 4, 'review': review, 'last_report': {'text': 'done'}, 'evidence': []}
    assert task_field_value(task, 'qa') is review
    assert task_field_value(task, 'review') is review
    assert task_field_value(task, 'last_report') == task['last_report']
    assert task_field_value(task, 'evidence') is task['evidence']


def test_missing_optional_fields_are_null_without_claiming_evidence():
    task = {'id': 1, 'title': 'Example'}
    for field in ('qa', 'review', 'last_report'):
        assert json.dumps(task_field_value(task, field)) == 'null'
    assert task == {'id': 1, 'title': 'Example'}


def test_unknown_field_gives_actionable_names():
    with pytest.raises(ValueError) as error:
        task_field_value({'id': 1, 'title': 'Example'}, 'statuss')
    message = str(error.value)
    assert 'Task field not found.' in message
    assert all(name in message for name in ('id', 'title', 'review', 'last_report', 'qa = review'))
