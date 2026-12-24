"""The room's saved state does not hold each tool result several times.

The run's trace keeps every call and result whole. A teammate's history and the event feed keep a short echo with
the same run_id and tool_call_id, and a run keeps a summary of its context manifest."""
import copy, json, sys, time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office, echo_tool, manifest_summary, TOOL_ECHO


def reply(text='', calls=None): return SimpleNamespace(content=text, tool_calls=calls or [], finish_reason='stop', metadata={})


def test_a_large_tool_result_is_whole_in_the_trace_and_short_everywhere_else(tmp_path):
    big = 'const tile = 1; // line\n' * 1800                     # 43k characters; larger files are read by range
    written = 'export const level = [' + ', '.join(str(i) for i in range(6000)) + '];'
    class Model:
        calls = 0
        def generate(self, *args, **kwargs):
            Model.calls += 1
            if Model.calls == 1: return reply(calls=[dict(name='read_file', arguments={'path': 'src/big.js'}, call_id='r1')])
            if Model.calls == 2: return reply(calls=[dict(name='write_file', arguments={'path': 'src/level.js', 'content': written}, call_id='w1')])
            return reply('Done.')
    o = Office(tmp_path, llm=Model()); o.new_project('Size')
    try:
        o.path('src').mkdir(); o.path('src/big.js').write_text(big)
        with o.lock: run = o._start(o.agents['Linus'], 'Read src/big.js and write src/level.js.', 'chat')
        deadline = time.monotonic() + 10
        while o.agents['Linus']['busy'] and time.monotonic() < deadline: time.sleep(.005)
        assert run['status'] == 'completed', run.get('error')
        assert o.path('src/level.js').read_text() == written, 'the file itself is written whole'
        trace = {(r['kind'], r.get('name')): r for r in run['trace'] if r['kind'] in ('tool_call', 'tool_result')}
        assert len(str(trace[('tool_result', 'read_file')]['text'])) > 40000 and trace[('tool_call', 'write_file')]['arguments']['content'] == written, 'the run record keeps everything'
        tools = [h for h in o.agents['Linus']['history'] if h['kind'] == 'tool']
        assert len(tools) == 4 and all(len(json.dumps(h)) < 3 * TOOL_ECHO + 600 for h in tools), [len(json.dumps(h)) for h in tools]
        result = next(h for h in tools if h.get('tool_kind') == 'tool_result' and h['name'] == 'read_file')
        assert result['characters'] > 40000 and 'whole in the run record' in result['text'] and 'whole in the run record' in result['result']
        assert (result['run_id'], result['tool_call_id']) == (run['id'], 'r1'), 'the echo says where the whole result is'
        call = next(h for h in tools if h.get('tool_kind') == 'tool_call' and h['name'] == 'write_file')
        assert call['arguments']['path'] == 'src/level.js' and len(call['arguments']['content']) < 300
        events = [e for e in o.events if e['kind'] == 'tool']
        assert len(events) == 4 and max(len(e['text']) for e in events) < TOOL_ECHO + 80
        saved = json.dumps(dict(agents={n: a['history'] for n, a in o.agents.items()}, events=o.events))
        assert len(saved) < 40000, 'histories and events together are a fraction of one of the results (%d characters)' % len(saved)
    finally:
        o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def test_a_short_tool_record_is_kept_as_it_is():
    entry = dict(kind='tool', text='read_file → ok', result='ok', arguments={'path': 'a.js'}, name='read_file')
    before = copy.deepcopy(entry)
    assert echo_tool(entry) == 'read_file → ok' and entry == before


def test_a_run_keeps_a_summary_of_its_context_manifest():
    manifest = dict(role='developer', target_tokens=40000, max_tokens=50000, estimated_tokens=49000, over_target=True,
                    selected=[dict(run_id='r%d' % i, trace_index=i) for i in range(200)], omitted=[dict(run_id='o%d' % i, reason='Available context budget') for i in range(1500)])
    kept = manifest_summary(manifest)
    assert kept['estimated_tokens'] == 49000 and kept['over_target'] is True and kept['role'] == 'developer'
    assert len(kept['selected']) == 80 and kept['selected_count'] == 200 and len(kept['omitted']) == 20 and kept['omitted_count'] == 1500
    assert len(json.dumps(kept)) < len(json.dumps(manifest)) / 10 and len(manifest['omitted']) == 1500, 'the builder\'s own manifest is untouched'
