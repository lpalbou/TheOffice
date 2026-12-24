"""Task path errors must identify the rejected field and an actionable correction."""
import pytest
from theoffice.engine import Office
from theoffice.tool_feedback import tool_error_feedback


@pytest.fixture
def office(tmp_path):
    o=Office(tmp_path);o.new_project('Task path validation')
    yield o
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def test_output_root_error_identifies_output_field_and_named_paths(office):
    with pytest.raises(ValueError) as exc:
        office.create_task('Build',output_paths=['.'])
    text=str(exc.value)
    assert 'Output paths (output_paths)' in text and "rejected '.'" in text
    assert 'src/app.py' in text and 'src' in text and '[]' in text
    feedback=tool_error_feedback('create_task',None,{'output_paths':['.']},exc.value)
    assert 'Output paths (output_paths)' in feedback and "rejected '.'" in feedback
    assert not office.tasks


def test_input_errors_and_path_boundaries_preserved(office):
    with pytest.raises(ValueError,match=r'Input paths \(input_paths\)'):
        office.create_task('Build',input_paths=['.'])
    for path in ('../outside', '/tmp/outside', '.hidden', r'foo\\bar'):
        with pytest.raises(ValueError,match=r'Output paths \(output_paths\)'):
            office.create_task('Build',output_paths=[path])
    task=office.create_task('Build',output_paths=['src/app.py'])
    assert task['output_paths']==['src/app.py']
