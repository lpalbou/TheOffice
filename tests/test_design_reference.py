"""The first design reaches the implementation and its review: a light design_reference on application tasks built from it."""
import hashlib

import pytest

from theoffice.context_packets import status_digest, task_packet
from theoffice.engine import Office


@pytest.fixture
def room(tmp_path):
    o = Office(tmp_path, llm=object()); o.new_project('Design reference')
    o.path('design').mkdir(parents=True, exist_ok=True)
    o.path('design/presentation.html').write_text('<style>:root{--pink:#ff68b5}</style><h1>Lumen</h1>')
    design = o.create_task('Design: Lumen', owner='Ada', deliverable_type='design', audience='internal', state='backlog')
    o.project['initialization'] = dict(design_task_id=design['id'])
    built = o.create_task('Title screen', owner='Linus', audience='internal', input_paths=['docs/architecture.md', 'design/presentation.html', 'design/missing.svg'])
    plain = o.create_task('Score storage', owner='Linus', audience='internal', input_paths=['docs/architecture.md'])
    yield o, design, built, plain
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def review(o, task, *calls):
    trace = [dict(kind='tool_call', name=name, arguments=dict(path=path), tool_call_id=str(i)) for i, (name, path) in enumerate(calls)]
    return dict(id='review-run', kind='review', task_id=task['id'], agent='Riley', trace=trace, read_paths=[])


def test_tasks_built_from_the_first_design_get_a_reference_once_it_is_done(room):
    o, design, built, plain = room
    with o.lock: o._attach_design_references()
    assert 'design_reference' not in built                                  # the design is not done yet
    design['state'] = 'done'
    with o.lock: o._attach_design_references()
    reference = built['design_reference']
    assert (reference['task_id'], reference['files']) == (design['id'], ['design/presentation.html'])
    assert reference['sha256']['design/presentation.html'] == hashlib.sha256(o.path('design/presentation.html').read_bytes()).hexdigest()
    assert 'design_reference' not in plain                                   # no design input, no reference
    assert task_packet(built, brief=True)['design_reference'] == reference
    line = status_digest(o.project, o.tasks, o.agents, [], o.workspace, agent='Riley', task_id=built['id'])
    assert f'Its design (#{design["id"]}): design/presentation.html' in line


def test_a_stated_design_comparison_needs_a_look_at_the_design(room):
    o, design, built, plain = room
    design['state'] = 'done'
    with o.lock: o._attach_design_references()
    claim = 'Aligned in hierarchy and palette with the proposal: dark navy, cyan accents, centred title.'
    with pytest.raises(ValueError, match='without looking at the design'):
        o.require_design_comparison(built, review(o, built, ('read_file', 'index.html')), claim)
    o.require_design_comparison(built, review(o, built, ('read_file', 'index.html')), '')                      # no comparison stated: not required
    o.require_design_comparison(built, review(o, built, ('render_file', 'design/presentation.html')), claim)  # looked at it
    o.require_design_comparison(plain, review(o, plain), claim)                                               # no design input: unchanged
