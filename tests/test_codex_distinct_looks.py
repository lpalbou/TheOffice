"""A change in wait length is not a second view of an unchanged screen."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
import theoffice.content_plan as content_plan
import theoffice.customer_delegate as customer_delegate
import test_customer_delegate as delegate


@pytest.fixture
def check(monkeypatch):
    room = delegate.Room()
    room.setUp()
    try:
        room.recorded()
        task = room.round_done()
        room.check(task)
        room.o._delegate_tick()
        run = room.hers()[0]
        tools = room.tools(run)

        def look(delay, pixels=b'home', press='', page='', passed=True):
            def capture(command, **kw):
                request = json.loads(kw['input'])
                if pixels is not None:
                    Path(request['capture_path']).write_bytes(pixels)
                return SimpleNamespace(returncode=0, stdout=json.dumps(dict(passed=passed, steps=[])))

            monkeypatch.setattr('theoffice.engine.subprocess.run', capture)
            actions = [dict(action='wait', ms=delay)]
            if press:
                actions.insert(0, dict(action='press', key=press))
            args = dict(actions=actions, origin='file', page=page)
            identity = str(len(run['trace']))
            run['trace'].append(dict(kind='tool_call', name='browser_test', arguments=args, tool_call_id=identity))
            result = tools['browser_test'](**args)
            run['trace'].append(dict(kind='tool_result', name='browser_test', text=result, tool_call_id=identity))
            return json.loads(result)

        def count():
            before = copy.deepcopy(run['trace'])
            n = content_plan.real_uses(customer_delegate.ordinary(run['trace']), preview='index.html', program_id='', task_id=task['id'])
            assert before == run['trace']
            return n

        def verdict():
            return tools['delegate_verdict'](course='on course', enough='enough', observed=delegate.SAW, quotes=['It must feel fast'])

        yield look, count, verdict
    finally:
        room.tearDown()


def test_varying_only_the_wait_on_a_static_page_is_one_observation(check):
    look, count, verdict = check
    assert len({look(d)['delegate_view'] for d in (100, 101, 102)}) == 1
    assert count() == 1
    with pytest.raises(ValueError, match='unchanged screen counts once'):
        verdict()


def test_waits_with_distinct_visible_results_are_preserved(check):
    look, count, verdict = check
    for d, pixels in enumerate((b'opening', b'ascent', b'orbit'), 1):
        look(1000 * d, pixels)
    assert count() == 3
    assert 'Verdict recorded' in verdict()


def test_distinct_interactions_returning_to_the_same_screen_are_retained(check):
    look, count, verdict = check
    for key in ('Enter', 'ArrowUp', 'Escape'):
        look(100, press=key)
    assert count() == 3


def test_identical_calls_stay_one_even_when_the_clock_is_visible(check):
    look, count, verdict = check
    for pixels in (b'01', b'02', b'03'):
        look(100, pixels)
    assert count() == 1


def test_query_switches_and_errors_never_take_a_good_views_place(check):
    look, count, verdict = check
    look(100, passed=False)
    look(101, page='index.html?qa=1')
    assert count() == 0
    look(102)
    assert count() == 1
    look(103, page='index.html')
    assert count() == 1


def test_legacy_or_unavailable_captures_preserve_the_old_distinct_use_rule(check):
    look, count, verdict = check
    for d in (100, 101, 102):
        assert 'delegate_view' not in look(d, None)
    assert count() == 3
