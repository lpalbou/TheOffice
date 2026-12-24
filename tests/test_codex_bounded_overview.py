"""Overview cost, assignment fidelity, and access to omitted records for ordinary and item runs."""
import copy
import hashlib
import json

import pytest

import test_codex_items as items
from theoffice.collaboration_policy import allowed_tools
from theoffice.team_context import build_context, encode, token_estimate, item_index
from theoffice.tool_offer import sent_tools


def archive(n, opened=0):
    tasks = [dict(id=i, title=f'Work item {i}', state='done', owner='Ada', dependencies=[], version=1,
                  context=f'PRIVATE_ARCHIVE_{i}', last_report={'text': 'details ' * 60, 'version': 1})
             for i in range(1, n+1)]
    for task in tasks[-opened:] if opened else []:
        task.update(state='ongoing', context='Plan '*6000, acceptance_criteria=['Verify '*180])
    return dict(tasks=tasks, runs={}, agents={}, project=dict(id='r', title='Room', brief='Keep the room local.',
                program_network_enabled=False, customer_questions=[dict(question='Release?', answer='Never')],
                delivery_plan={'acceptance_criteria': ['Make the result reviewable.']}))


@pytest.mark.parametrize('count,opened', [(5,0), (86,0), (250,0), (2500,0), (2500,40)])
def test_overview_has_one_budget_including_briefs_and_history(count,opened):
    data = archive(count, opened)
    before = copy.deepcopy(data)
    for name in ('Theo', 'Ada'):
        ctx = build_context(data, dict(name=name, role='Specialist'), run_kind='audit' if name=='Theo' else 'consultation', max_tokens=129624)
        board = ctx['sections']['board']
        assert len(board['tasks']) + board['additional_tasks'] == count
        assert 'tasks' not in board['project']['dashboard']
        assert 'Keep the room local.' in ctx['text'] and 'Never' in ctx['text']
        assert 'Make the result reviewable.' in ctx['text']
        assert 'PRIVATE_ARCHIVE_1"' not in ctx['text']
        assert ctx['manifest']['estimated_tokens'] == token_estimate(ctx['text']) <= 10_000
        assert 'task_index' in ctx['text'] and 'project_info(task_id=N)' in ctx['text']
        assert board['counts']['done'] == count - opened
        if opened:
            assert {t['id'] for t in board['tasks']} >= set(range(count-opened+1,count+1))
    assert data == before


def test_focus_can_be_older_than_every_visible_row_and_larger_than_the_board():
    data = archive(500)
    task = data['tasks'][0]
    task.update(dependencies=[2], context='Long assignment '*5000+'FINAL INSTRUCTION', acceptance_criteria=['Exact criterion.'],
                review=dict(verdict='failed', summary='Do not lose this defect.'), progress=dict(task_version=1, next_step='Repair.'),
                last_report=dict(text='See the slow device.', version=1), solution='Try the small panel.')
    member = dict(name='Ada', role='Engineer')
    assert 1 not in {t['id'] for t in build_context(data,member)['sections']['board']['tasks']}
    context = build_context(data, member, task_id=1, max_tokens=120_000)
    first,dep = context['sections']['assignments']
    assert first['id'] == 1 and dep['id'] == 2
    for field in ('context','review','progress','acceptance_criteria','last_report','solution'):
        assert first[field] == task[field]
    assert context['manifest']['board_tokens'] <= 10_000 < token_estimate(encode(first))
    assert 'PRIVATE_ARCHIVE_499' not in context['text']


def test_oversized_customer_instructions_remain_whole_and_charged():
    data=archive(250)
    data['project']['brief'] = 'customer statement '*7000 + 'FINAL RESTRICTION'
    context=build_context(data,dict(name='Theo'),run_kind='audit',max_tokens=120_000)
    assert context['sections']['customer_requirements']['brief'] == data['project']['brief']
    assert context['manifest']['board_tokens'] <= 10_000
    assert context['manifest']['estimated_tokens'] <= 120_000
    with pytest.raises(ValueError):
        build_context(data,dict(name='Theo'),run_kind='audit',max_tokens=5000)


def test_planning_index_gives_way_to_current_work():
    items = archive(2500, 3)['tasks']
    for task in items: task['item']=dict(kind='test',file='docs/input.txt')
    text = item_index(items)
    assert '#2500 ' in text and 'other items' in text and 'task_index' in text
    assert token_estimate(text) < 10_000


@pytest.fixture
def assignment():
    fixture=items.ItemAcceptance()
    fixture.setUp()
    try:
        office=fixture.office
        task,run,_=fixture.start()
        task['dependencies']=[office.base_task()['id']]
        agent=office.agents[task['owner']]
        other=office.create_task('Old forgotten lighthouse',owner='Ada',state='backlog')
        other.update(state='done', solution='old finding ' * 4000 + 'END OF FINDING')
        yield office,task,run,agent,other
    finally:
        fixture.doCleanups()


def read_pages(reader, **kwargs):
    page=json.loads(reader(**kwargs))
    assert page['next_start_char'] is not None
    content=page['text']
    digest=page['sha256']
    while page['next_start_char'] is not None:
        page=json.loads(reader(start_char=page['next_start_char'], **kwargs))
        assert page['sha256'] == digest
        content+=page['text']
    assert hashlib.sha256(content.encode()).hexdigest()==digest
    return json.loads(content)


def test_search_older_tasks_and_recover_exact_report_in_pages(assignment):
    office,task,run,agent,other=assignment
    reader=office.tools_for(office.agents['Theo'],dict(kind='audit'))['project_info']
    rows=json.loads(reader(project_field='task_index', field='LIGHTHOUSE ada'))
    assert [r['id']for r in rows] == [other['id']]
    assert read_pages(reader,task_id=other['id'],field='full') == other
    assert json.loads(reader(project_field='task_index', field='does not exist')) == []
    with pytest.raises(ValueError):
        reader(project_field='task_index',task_id=task['id'])


def test_builder_gets_current_facts_and_can_recover_every_byte_of_own_and_input_records(assignment):
    office,task,run,agent,other=assignment
    task['progress']={'task_version':task['version'],'summary':'prior '*600+'END OF PRIOR WORK','next_step':'Retry slow path.'}
    task['review']={'verdict':'failed','summary':'Pointer misses the field.'}
    task['last_report']={'version':task['version'],'text':'Handoff from the previous build.'}
    task['attempts']=[{'result':'record '*5000+'END OF ATTEMPT'}]
    base=office.base_task()
    base['solution']='Prerequisite complete.'
    tools=office.tools_for(agent,run)
    offered=sent_tools(agent,run,task,tools)
    assert 'task_details' in offered and 'task_experiments' in offered
    assert not {'send_dm','project_info','create_task','manage_task'} & set(offered)
    text=office.item_request(task)+office.item_context(task,run)
    for part in ('END OF PRIOR WORK','Retry slow path.','Pointer misses the field.',
                 'Handoff from the previous build.','Prerequisite complete.', 'task_details('):
        assert part in text
    assert 'END OF ATTEMPT' not in text and 'END OF FINDING' not in text
    get=tools['task_details']
    assert read_pages(get,task_id=task['id'])==task
    assert json.loads(get(task_id=base['id'],field='solution'))==base['solution']
    for key in (other['id'],0,True):
        with pytest.raises(ValueError):
            get(task_id=key)
    agent['tools']=[name for name in agent['tools'] if name!='project_info']
    assert 'task_details' not in sent_tools(agent,run,task,tools)
    assert 'task_details' not in office.item_context(task,run)
    with pytest.raises(ValueError):
        get(task_id=task['id'])
    assert 'task_details' not in allowed_tools(agent,dict(kind='chat'),None)

def test_an_actual_item_turn_can_drill_down_and_use_the_result_on_its_next_request(assignment):
    from test_tool_offer import Recorder
    office,task,old,agent,other=assignment
    office.runs.pop(old['id'])
    task['attempts']=[dict(result='UNIQUE PRIOR DETAIL')]
    task['review']=dict(summary='A real failing example',verdict='failed')
    model=Recorder(
        dict(content='Inspect prior attempt.',tool_calls=[dict(name='task_details',arguments=dict(task_id=task['id'],field='attempts'),call_id='lookup')]),
        dict(content='Saving progress.',tool_calls=[dict(name='report_progress',arguments=dict(summary='Evidence retrieved.',next_step='Await missing input.',status='blocked',blocker='Missing dataset.'),call_id='pause')]),
        dict(content='Waiting for the missing dataset.'))
    office.injected_llm=model
    agent['turn_limit']=5
    with office.lock:
        run=office._start(agent,office.item_request(task),'task',task['id'])
    office.pool.shutdown(wait=True)
    assert len(model.requests) >= 2, run.get('error')
    one,two=model.requests[:2]
    assert 'task_details' in one['tools'] and 'project_info' not in one['tools']
    assert 'A real failing example' in one['system']
    assert 'UNIQUE PRIOR DETAIL' not in one['system']
    assert 'UNIQUE PRIOR DETAIL' in json.dumps(two['messages'])
    assert 'END OF FINDING' not in json.dumps(two,default=str)


def test_an_actual_room_turn_finds_an_omitted_task_then_gets_the_requested_field(assignment):
    from test_tool_offer import Recorder
    office,task,old,agent,other=assignment
    office.runs.pop(old['id'])
    other.update(solution='VISIBLE ONLY ON REQUEST',modified='2020-01-01')
    for i in range(220):
        office.tasks.append(dict(other,id=other['id']+i+1,title=f'Recent item {i}',modified='2025-01-01',solution='Unrelated work.'))
    model=Recorder(
        dict(content='Find the task.',tool_calls=[dict(name='project_info',arguments=dict(project_field='task_index',field='lighthouse'),call_id='find')]),
        dict(content='Read solution.',tool_calls=[dict(name='project_info',arguments=dict(task_id=other['id'],field='solution'),call_id='fetch')]),
        dict(content='I found the previous result.'))
    office.injected_llm=model
    with office.lock: run=office._start(agent,'Look up earlier work on lighthouses.','chat')
    office.pool.shutdown(wait=True)
    assert len(model.requests) >= 3, run.get('error')
    one,two,three=model.requests[:3]
    assert 'project_info' in one['tools']
    assert 'VISIBLE ONLY ON REQUEST' not in one['system']
    assert 'Old forgotten lighthouse' not in one['system']
    assert 'Old forgotten lighthouse' in json.dumps(two['messages'])
    assert 'VISIBLE ONLY ON REQUEST' in json.dumps(three['messages'])
    assert run['context_manifest']['estimated_tokens'] <= 10_000
