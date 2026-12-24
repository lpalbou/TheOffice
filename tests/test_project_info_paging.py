import json

import pytest

from theoffice.context_budget import select_history
from theoffice.context_packets import request_metrics
from theoffice.engine import Office


@pytest.fixture
def room(tmp_path):
    o=Office(tmp_path,llm=object());o.new_project('Paging')
    t=o.create_task('Build',audience='internal')
    t['evidence']=[{'kind':'program','result':('line "quoted" café\n'*18000)}]
    o.project['large_record']={'content':'q'*30000}
    run=dict(id='reader',kind='audit',agent='Theo',cancel=False)
    yield o,t,o.tools_for(o.agents['Theo'],run)['project_info']
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def collect(tool,**selector):
    pieces=[]; hashes=set(); offset=0
    while True:
        result=json.loads(tool(**selector,start_char=offset))
        assert result['start_char']==offset and result['selector']==selector
        pieces.append(result['text']);hashes.add(result['sha256'])
        if result['next_start_char'] is None:
            assert sum(map(len,pieces))==result['characters']; break
        offset=result['next_start_char']
    assert len(hashes)==1
    return json.loads(''.join(pieces))


def test_large_task_fields_page_losslessly_and_small_fields_keep_shape(room):
    o,t,tool=room
    assert json.loads(tool(task_id=t['id'],field='title'))==t['title']
    assert collect(tool,task_id=t['id'],field='full')==t
    assert collect(tool,task_id=t['id'],field='evidence')==t['evidence']
    with pytest.raises(ValueError,match='record length'): tool(task_id=t['id'],field='full',start_char=10**7)


def test_large_run_and_project_records_use_same_paging(room):
    o,t,tool=room
    o.runs['large']={'id':'large','trace':[{'kind':'response','text':'large'*8000}]}
    assert collect(tool,project_field='large_record')==o.project['large_record']
    record=collect(tool,run_id='large',trace_index=0)
    assert record['record']==o.runs['large']['trace'][0]
    assert collect(tool,run_id='large',include_trace=True)==o.runs['large']


def test_seven_call_batch_fits_history_as_whole(room):
    o,t,tool=room
    selectors=[{'task_id':t['id'],'field':f} for f in ('full','evidence','full','evidence','full','evidence','full')]
    calls=[{'id':str(i),'type':'function','function':{'name':'project_info','arguments':json.dumps(s)}} for i,s in enumerate(selectors)]
    history=[{'role':'user','content':'Review the board'}, {'role':'assistant','content':'','tool_calls':calls}]
    history += [{'role':'tool','name':'project_info','tool_call_id':str(i),'content':tool(**s)} for i,s in enumerate(selectors)]
    def fits(messages): return request_metrics(messages,'system',[],100000,100000,0)['estimated_input_tokens']<80000
    selected,_=select_history(history,'Review the board',{'id':'r'},fits)
    assert [m.get('tool_call_id') for m in selected if m['role']=='tool']==[str(i) for i in range(7)]
