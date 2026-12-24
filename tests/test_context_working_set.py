"""A run keeps the room to work: its conversation has a share of the input budget, a continuation puts the files it
is working on back in view, and continuing does not make the next continuation one turn away."""
import copy, json, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.context_budget import select_history, conversation_reserve, INDEX_SHOWN, FILES_IN_VIEW, WORKING_FILE_CAP
from theoffice.context_packets import request_metrics
from theoffice.engine import Office


def turn(i, size=4000, name='read_file'):
    return [{'role': 'assistant', 'content': 'step %d' % i, 'tool_calls': [{'id': 'c%d' % i, 'type': 'function', 'function': {'name': name, 'arguments': '{}'}}]},
            {'role': 'tool', 'name': name, 'tool_call_id': 'c%d' % i, 'content': ('%d ' % i) * (size // 2)}]


def size(messages): return len(json.dumps(messages))


def test_the_conversation_gets_a_share_of_the_budget_not_a_fixed_amount():
    assert conversation_reserve(100000, 10000) == 40500          # was 12,000 whatever the budget
    assert conversation_reserve(262144, 10000) > 100000          # a larger budget reaches the conversation too
    assert conversation_reserve(16384, 6000) == 4672
    assert conversation_reserve(8192, 7000) == 2048              # a tiny window keeps the old floor
    for budget in (8192, 32768, 100000, 262144):
        assert conversation_reserve(budget, 9000) <= budget - 9000 or budget < 12000


def test_the_notice_stays_small_and_the_archive_holds_each_message_once():
    run = {'id': 'r'}; history = [{'role': 'user', 'content': 'Build the task'}]; produced = 1; notices = []
    fits = lambda h: size(h) < 30000
    for round_ in range(12):
        for i in range(4):
            history += turn(round_ * 4 + i); produced += 2
        history, index = select_history(history, 'Build the task', run, fits)
        notices.append(len(history[0]['content']))
        assert history[0]['content'].startswith('Budget continuation') and history[-1]['role'] == 'tool'
        assert sum(1 for m in history if m.get('content') == 'Build the task') == 1, 'the request is not carried twice'
    assert len(run['context_records']) == produced, 'every message is archived once, however often the run continued'
    contents = [json.dumps(m, sort_keys=True) for m in run['context_records']]
    assert len(set(contents)) == len(contents)
    assert max(notices) < 2500 and notices[-1] <= notices[2] + 200, 'the notice does not grow with the run: %s' % notices
    assert history[0]['content'].count('"index"') <= INDEX_SHOWN and 'records 0 to %d' % (produced - 1) in history[0]['content']


def test_files_in_view_come_back_and_give_way_in_order():
    run = {'id': 'r'}; history = [{'role': 'user', 'content': 'Integrate the boss'}] + turn(0) + turn(1)
    files = [('src/main.js', 'M' * 6000), ('src/encounter.js', 'E' * 6000), ('README.md', 'R' * 6000)]
    selected, _ = select_history(copy.deepcopy(history), 'Integrate the boss', dict(run), lambda h: size(h) < 40000, files=files)
    view = selected[1]['content']
    assert view.startswith(FILES_IN_VIEW) and view.index('=== src/main.js ===') < view.index('=== src/encounter.js ===') < view.index('=== README.md ===')
    assert selected[2]['content'] == 'Integrate the boss' and selected[-1]['role'] == 'tool'
    # Less room: the least recently touched file leaves first, then the next; the newest turn always stays.
    selected, _ = select_history(copy.deepcopy(history), 'Integrate the boss', dict(run), lambda h: size(h) < 19000, files=files)
    assert '=== src/main.js ===' in selected[1]['content'] and 'README.md' not in selected[1]['content'] and selected[-1]['tool_call_id'] == 'c1'
    selected, _ = select_history(copy.deepcopy(history), 'Integrate the boss', dict(run), lambda h: size(h) < 7000, files=files)
    assert not any(FILES_IN_VIEW in str(m.get('content')) for m in selected) and selected[-1]['tool_call_id'] == 'c1', 'a file never pushes out the newest turn'


def test_a_continuation_leaves_headroom_for_the_turns_to_come():
    run = {'id': 'r'}; history = [{'role': 'user', 'content': 'Work'}]
    for i in range(10): history += turn(i)
    fits = lambda h: size(h) < 30000; roomy = lambda h: size(h) < 15000
    selected, _ = select_history(copy.deepcopy(history), 'Work', run, fits, roomy=roomy)
    assert size(selected) < 15000 and selected[-1]['tool_call_id'] == 'c9'
    assert fits(selected + turn(1) + turn(2) + turn(3)), 'three more turns fit before the next continuation'
    full, _ = select_history(copy.deepcopy(history), 'Work', {'id': 'p'}, fits)
    assert not fits(full + turn(1) + turn(2)), 'without headroom the conversation is full again within two turns'
    # A newest turn larger than the headroom is still kept when it fits the budget at all.
    big = [{'role': 'user', 'content': 'Work'}] + turn(0) + turn(1, size=20000)
    selected, _ = select_history(big, 'Work', {'id': 'q'}, fits, roomy=roomy)
    assert selected[-1]['tool_call_id'] == 'c1' and len(selected) == 4


def test_working_files_are_read_from_disk_newest_first(tmp_path):
    o = Office(tmp_path, llm=SimpleNamespace(generate=lambda *a, **k: SimpleNamespace(content='ok', tool_calls=[], finish_reason='stop', metadata={})))
    o.new_project('Files')
    for name, text in (('a.js', 'A1'), ('b.js', 'B' * (WORKING_FILE_CAP + 500)), ('c.md', 'C1')): o.path(name).write_text(text)
    o.path('shot.png').write_bytes(b'\x89PNG')
    call = lambda name, path: dict(kind='tool_call', name=name, arguments=dict(path=path))
    run = dict(trace=[call('read_file', 'a.js'), call('read_file', 'c.md'), call('read_file', 'shot.png'), call('list_files', 'a.js'),
                      call('read_file', 'gone.js'), call('edit_file', 'a.js'), call('read_file', 'b.js'), call('read_file', '../outside.txt')])
    o.path('a.js').write_text('A2 after the edit')
    files = o.working_files(run, 200000)
    assert [p for p, _ in files] == ['b.js', 'a.js', 'c.md'], 'most recently touched first; media, missing and outside paths are left out'
    assert files[1][1] == 'A2 after the edit', 'what is on disk now, the run\'s own edit included'
    assert files[0][1].startswith('B' * 100) and '[cut: 500 more characters' in files[0][1]
    assert [p for p, _ in o.working_files(run, WORKING_FILE_CAP + 500)] == ['b.js'], 'the total is bounded'


def test_a_run_that_fills_its_conversation_gets_its_files_back(tmp_path):
    """Eight files of 30k characters read one per turn overflow the conversation's share; the request after that still
    shows the latest of them, and the run did not have to be continued at every turn."""
    names = ['src/part%d.js' % i for i in range(8)]
    class Model:
        calls = []
        def generate(self, *args, **kwargs):
            self.calls.append(copy.deepcopy(kwargs)); n = len(self.calls)
            if n <= len(names): return SimpleNamespace(content='Reading', tool_calls=[dict(name='read_file', arguments={'path': names[n - 1]}, call_id='r%d' % n)], finish_reason='stop', metadata={})
            return SimpleNamespace(content='Completed.', tool_calls=[], finish_reason='stop', metadata={})
    model = Model(); o = Office(tmp_path, llm=model); o.new_project('Working set')
    # This eight-file workload is sized for a 100k input limit.
    o.config['endpoints'][0]['model_contexts'] = {o.run_config()['model']: 100000}
    for i, name in enumerate(names):
        o.path(name).parent.mkdir(parents=True, exist_ok=True); o.path(name).write_text(('// part %d line\n' % i) * 1800)
    with o.lock: run = o._start(o.agents['Linus'], 'Read the eight parts in order, one per turn.', 'chat')
    o.pool.shutdown(wait=True)
    assert run['status'] == 'completed', run.get('error')
    continued = [r for r in run['trace'] if r.get('kind') == 'context_continuation']
    assert 1 <= len(continued) <= 3, 'continued %d times in %d turns' % (len(continued), len(model.calls))
    last = model.calls[-1]; text = json.dumps(last['messages'])
    assert FILES_IN_VIEW[:40] in text and '=== src/part6.js ===' in text, 'the file read just before the continuation is back in view'
    assert '// part 7 line' in text, 'and the read made since is still in the conversation'
    budget = run['configuration']['input_context_tokens']
    assert request_metrics(last['messages'], last['system_prompt'], last['tools'])['estimated_input_tokens'] <= budget
    assert len({json.dumps(m, sort_keys=True) for m in run['context_records']}) == len(run['context_records'])
