"""Read the latest change once. On later turns, keep the full record outside the request."""
import copy
from types import SimpleNamespace
import pytest
from theoffice.engine import Office
from theoffice.context_budget import _earlier_edit, replay_history
from theoffice.context_packets import request_metrics

TEXT = 'original content ' * 600
HEADER = 'Edited /example/app.js (+1 -1) replacements=1/2'
REGION = '@@ -4,3 +4,3 @@'
EXCERPT = 'Post-edit excerpt (to avoid an extra read_file):'
NOTES = ('Note: 1 more match(es) remain.\nNotice: lint (javascript) delimiters\n'
         '  - unclosed_delimiter: example\nDiagrams: 1 of 3 remain.')
FULL = '\n'.join([HEADER, REGION, ' 4 4 | one', '-5   | ' + TEXT, '+  5 | modified text',
                  ' 6 6 | two', '', EXCERPT, 'File: /example/app.js (lines 1-7)', '',
                  '4: one', '5: modified text', '6: two', '', NOTES])


def result(name='edit_file', content=FULL, cid='edit'):
    return dict(role='tool', name=name, tool_call_id=cid, content=content)


def test_later_copy_keeps_coordinates_and_all_warnings():
    second = '@@ -20,3 +20,3 @@'
    receipt = FULL.replace('\n\n'+EXCERPT, '\n'+second+'\n-21    | a\n+   21 | b\n\n'+EXCERPT)
    shorter = _earlier_edit(receipt)
    assert shorter.startswith(HEADER+'\n'+REGION+'\n'+second+'\n')
    assert shorter.endswith(NOTES)
    assert TEXT not in shorter and 'read_file' in shorter


@pytest.mark.parametrize('content', [
    'ERROR: '+FULL, FULL.replace(HEADER,'Preview /example/app.js (+1 -1)'),
    FULL.replace(EXCERPT,'Review this unexpected tool note.'),
    FULL.replace(TEXT, 'small'), FULL.replace(REGION,'@@ format unknown @@'),
    FULL.replace(REGION,REGION+'\nNOTE: unexpected note'), FULL[:6000], None,
])
def test_failure_small_and_unknown_results_are_untouched(content):
    assert _earlier_edit(content) == content


def test_each_batch_is_shown_once_and_only_old_edits_change():
    first = [dict(role='assistant', content=''), result(), result('read_file',FULL,'read'),
             result('edit_file', FULL, 'edit-2'), dict(role='user', content='a reminder')]
    assert replay_history(first) == first
    second = first+[dict(role='assistant', content=FULL), result(cid='next'), result('write_file',FULL,'file')]
    unchanged = copy.deepcopy(second)
    show = replay_history(second)
    assert second == unchanged
    assert [i for i in range(len(second)) if show[i] != second[i]] == [1,3]
    assert [m.get('tool_call_id') for m in show] == [m.get('tool_call_id') for m in unchanged]
    assert show[1]['content'].endswith(NOTES)
    assert replay_history(show)==show


def test_actual_office_loop_keeps_exact_first_edit_and_read(tmp_path):
    class Recorder:
        def __init__(self):self.calls=[]
        def generate(self,*args,**kwargs):
            self.calls.append(copy.deepcopy(kwargs))
            args_list=[('edit_file',dict(path='one.txt',pattern='OLD MARK',replacement='NEW MARK')),
                       ('read_file',dict(path='one.txt',start_line=1,end_line=1))]
            n = len(self.calls)-1
            actions=[] if n>=2 else [dict(name=args_list[n][0],arguments=args_list[n][1],call_id='t'+str(n))]
            return SimpleNamespace(content='Working.' if actions else 'Verified.',tool_calls=actions,finish_reason='stop',metadata={})
    m=Recorder()
    o=Office(tmp_path,llm=m)
    try:
        o.new_project('Changes')
        o.path('one.txt').write_text('OLD MARK '+TEXT+'\n')
        with o.lock:
            r = o._start(o.agents['Linus'],'Update the marker in one.txt, then reread the first line.','chat')
        o.pool.shutdown(wait=True)
        assert r['status']=='completed',r.get('error')
        assert len(m.calls)==3
        assert o.path('one.txt').read_text()=='NEW MARK '+TEXT+'\n'
        edited,read = [q for q in r['trace'] if q['kind']=='tool_result']
        assert edited['text'].startswith('Edited ') and 'NEW MARK' in edited['text'] and 'OLD MARK' in edited['text']
        assert m.calls[1]['messages'][-1]['content']==edited['text']
        last=m.calls[2]['messages']
        old,current=[q for q in last if q.get('role')=='tool']
        assert current['content']==read['text'] and 'NEW MARK' in read['text']
        assert 'Earlier edit' in old['content'] and 'OLD MARK' not in old['content']
        orig=copy.deepcopy(last)
        next(q for q in orig if q.get('role')=='tool')['content']=edited['text']
        metric=lambda messages:request_metrics(messages,m.calls[2]['system_prompt'],m.calls[2]['tools'])['estimated_input_tokens']
        assert metric(last) < metric(orig)
    finally:
        o.pool.shutdown(wait=True)
