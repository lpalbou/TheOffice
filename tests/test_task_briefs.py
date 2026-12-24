import json
import pytest
from theoffice.engine import Office


def test_task_brief_fields_persist_and_are_versioned(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Work')
    task=office.create_task('Implement scoring',owner='Linus',context='Score on collision',acceptance_criteria=['A hit adds points','Score resets on retry'],input_paths=['src/game.js','specs/game.md'])
    assert task['acceptance_criteria']==['A hit adds points','Score resets on retry']
    assert task['input_paths']==['src/game.js','specs/game.md']
    office.open_project(office.project['id']);task=office.task(task['id'])
    assert task['input_paths']==['src/game.js','specs/game.md']
    office.update_task(task['id'],{'acceptance_criteria':['A hit adds points']})
    assert task['version']==1 and task['acceptance_criteria']==['A hit adds points']
    task['state']='ongoing'
    with pytest.raises(ValueError):office.update_task(task['id'],{'input_paths':['other.js']})
    assert task['input_paths']==['src/game.js','specs/game.md']
    office.pool.shutdown()


def test_task_brief_validates_inputs_without_mutating_task(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Work')
    for kwargs in ({'acceptance_criteria':'text'}, {'acceptance_criteria':['']}, {'input_paths':['../secret']}, {'input_paths':['/tmp/secret']}):
        with pytest.raises(ValueError):office.create_task('Invalid',**kwargs)
    task=office.create_task('Valid')
    with pytest.raises(ValueError):office.update_task(task['id'],{'input_paths':['../secret']})
    assert task['version']==0 and task['input_paths']==[] and len(office.tasks)==1
    office.pool.shutdown()


def test_agent_tool_accepts_typed_brief_and_does_not_limit_task_count(tmp_path):
    office=Office(tmp_path,llm=object());office.new_project('Work')
    run={'id':'run','agent':'Theo','kind':'chat','cancel':False}
    create=office.tools_for(office.agents['Theo'],run)['create_task']
    architecture=json.loads(create('Architecture','Mara',architecture=True,acceptance_criteria=['Works']))   # architecture first (0150)
    for i in range(7):
        result=json.loads(create(f'Deliverable {i}','Linus',context='Implement one bounded feature',acceptance_criteria=['Works'],input_paths=['spec.md']))
        assert result['acceptance_criteria']==['Works'] and result['input_paths']==['spec.md']
        assert result['dependencies']==[]
    assert len(office.tasks)==8
    params=create._tool_definition.parameters
    assert params['acceptance_criteria']['items']['type']=='string' and params['input_paths']['items']['type']=='string'
    office.pool.shutdown()


def test_a_third_task_chained_behind_one_owner_is_refused_and_independent_tasks_are_not(tmp_path):
    """One task in work and one prepared behind it; a third in the same chain only waits. One room queued ten
    integrations behind an eleventh that took five hours. Tasks that do not depend on the owner's open work are free."""
    import pytest
    office=Office(tmp_path,llm=object());office.new_project('Work')
    run={'id':'run','agent':'Theo','kind':'chat','cancel':False}
    create=office.tools_for(office.agents['Theo'],run)['create_task']
    json.loads(create('Architecture','Mara',architecture=True,acceptance_criteria=['Works']))
    first=json.loads(create('Integrate the first encounter','Linus',context='Wire it',acceptance_criteria=['Works']))['id']
    second=json.loads(create('Integrate the charge shot','Linus',context='Wire it',acceptance_criteria=['Works'],dependencies=[first]))['id']
    with pytest.raises(ValueError,match=f'#{first} open and #{second} waiting on it. A third task behind them would only wait'):
        create('Integrate the boss','Linus',context='Wire it',acceptance_criteria=['Works'],dependencies=[second])
    before=len(office.tasks)
    assert json.loads(create('Boss behaviour module','Mara',context='Build it',acceptance_criteria=['Works'],dependencies=[second]))['owner']=='Mara', 'someone free may take it'
    assert json.loads(create('High score table','Linus',context='Independent module',acceptance_criteria=['Works']))['dependencies']==[], 'independent work is not counted'
    assert len(office.tasks)==before+2
    office.task(first).update(state='review')                           # the first reached QA: the chain has room again
    assert json.loads(create('Integrate the boss','Linus',context='Wire it',acceptance_criteria=['Works'],dependencies=[second]))['dependencies']==[second]
    office.pool.shutdown()
