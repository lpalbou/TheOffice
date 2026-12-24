"""The context a run receives on every model call changes only when someone else changed the room.

An inference server reuses a prompt up to the first token that differs from the previous call. The context sits before
the conversation, so one changed character in it makes the server read the whole conversation again. On 2026-11-15 a
review run re-read 56-74k tokens on 16 of its 23 calls because the context echoed the run's own checks: exact field
sizes, the count of checks and the latest-checks list. What a run did itself is in its conversation; the context
leaves it out, keeps a size class per stored field, and still carries every change a teammate or the customer makes.
"""
import json
from types import SimpleNamespace

import pytest

from theoffice.context_packets import LARGEST_CLASS, project_packet, size_class, task_packet
from theoffice.engine import Office
from theoffice.team_context import OWN_RECORDS, OWN_RECORDS_EARLIER, own_records_from


@pytest.fixture
def room(tmp_path):
    o=Office(tmp_path,llm=object()); o.new_project('Prefix stability')
    t=o.create_task('Application',owner='Linus',audience='internal')
    yield o,t
    o.pool.shutdown(wait=True); o.preview_sites.shutdown()


def tools(o,t,agent='Linus',kind='task'):
    r=dict(id=kind+'-run',kind=kind,task_id=t['id'],task_version=t['version'],agent=agent,cancel=False,trace=[],status='running',created='2026-11-15T00:00:00+00:00')
    o.runs[r['id']]=r
    return r,o.tools_for(o.agents[agent],r)


def context(o,run,t):
    with o.lock: o._save()                                                          # the office indexes a run's checks when it saves
    return o.build_context(dict(o.agents[run['agent']],name=run['agent']),task_id=t['id'],run_kind=run['kind'],
                           own_run_id=run['id'],own_from=own_records_from(run))


def check(tool,value,expect=None):
    return json.loads(tool['run_check']('python3',args=['-c','print(%r)'%value],expect_output=expect or str(value)))


def test_a_runs_own_checks_and_files_leave_its_context_unchanged(room):
    o,t=room; run,tool=tools(o,t)
    assert check(tool,1)['passed']; tool['write_file']('first.py','x=1\n')       # the task's evidence and experiments now exist
    before=context(o,run,t)
    assert check(tool,2)['passed'] and not check(tool,3,expect='never printed')['passed']
    tool['write_file']('second.py','y=2\n'); tool['edit_file']('first.py','x=1','x=10')
    after=context(o,run,t)
    assert after['text']==before['text']
    brief=after['sections']['assignments'][0]
    assert after['sections']['experiments']==[] and brief['experiments_total']==0 and len(o.task(t['id'])['experiments'])==3
    assert after['sections']['own_run_records']==OWN_RECORDS
    assert brief['indexed_fields']['evidence']=='under 10,000 characters' and '"characters"' not in after['text']


def test_what_a_teammate_or_the_customer_does_reaches_the_run_at_its_next_call(room):
    o,t=room; run,tool=tools(o,t); check(tool,1); tool['write_file']('first.py','x=1\n')
    seen=context(o,run,t)['text']
    reviewer,review=tools(o,t,agent='Riley',kind='review')
    assert check(review,7)['passed']                                               # a teammate's check on the same task
    now=context(o,run,t); assert now['text']!=seen
    assert [e['agent'] for e in now['sections']['experiments']]==['Riley'] and now['sections']['assignments'][0]['experiments_total']==1
    seen=now['text']
    o.task(t['id'])['context']=(o.task(t['id']).get('context') or '')+'\n\nHandoff from Theo: also accept --json.'   # as a hand-off does
    now=context(o,run,t); assert now['text']!=seen and 'also accept --json' in now['text']; seen=now['text']
    other=o.create_task('Research',owner='Mara',audience='internal')
    o.task(t['id'])['dependencies']=[other['id']]
    seen=context(o,run,t)['text']
    o.task(other['id'])['state']='review'                                          # a dependency moves on the board
    assert context(o,run,t)['text']!=seen
    assert context(o,reviewer,t)['sections']['experiments'][0]['agent']=='Linus'   # the reviewer sees the owner's check, not its own


def test_after_the_conversation_is_shortened_the_context_carries_the_runs_earlier_checks(room):
    o,t=room; run,tool=tools(o,t)
    check(tool,1); check(tool,2)
    run['trace'].append(dict(kind='context_continuation',time='2026-11-15T00:00:00+00:00',text='Continued within the input budget.',records=[]))
    cut=own_records_from(run); assert cut==len(run['trace'])-1
    first=context(o,run,t)
    assert len(first['sections']['experiments'])==2 and all(e['trace_index']<cut for e in first['sections']['experiments'])
    assert first['sections']['own_run_records']==OWN_RECORDS+OWN_RECORDS_EARLIER
    check(tool,3); tool['write_file']('later.py','z=3\n')                         # these are in the conversation again
    assert context(o,run,t)['text']==first['text']


def test_field_sizes_are_exact_only_where_a_teammate_asked_for_the_record(room):
    o,t=room; run,tool=tools(o,t); check(tool,1)
    assert task_packet(o.task(t['id']),brief=True)['indexed_fields']['evidence']=='under 10,000 characters'        # a request that opens a run
    assert project_packet(o.project,o.tasks,o.agents)['tasks'][0]['indexed_fields']['evidence']=='under 10,000 characters'
    looked_up=json.loads(tool['project_info'](task_id=t['id']))
    assert looked_up['indexed_fields']['evidence']['characters']==len(json.dumps(o.task(t['id'])['evidence'],ensure_ascii=False))
    assert json.loads(tool['project_info']())['project']['indexed_fields']['created']['characters']>0


def test_a_size_class_changes_at_two_lengths_only():
    assert [size_class(v) for v in (None,'',[],{})]==['empty']*4
    assert size_class(0)==size_class('x')==size_class(['x'*9000])=='under 10,000 characters'
    assert size_class('x'*9998)==LARGEST_CLASS and size_class([{'text':'y'*20000}])==LARGEST_CLASS


def test_a_task_run_sends_one_system_text_while_only_it_acts_and_a_new_one_after_a_hand_off(tmp_path):
    script={1:('run_check',{'command':'python3','args':['-c','print(1)']}),2:('write_file',{'path':'a.py','content':'x=1\n'}),
            3:('run_check',{'command':'python3','args':['-c','print(2)']}),4:('write_file',{'path':'b.py','content':'y=2\n'}),
            5:('run_check',{'command':'python3','args':['-c','print(3)']})}
    class Model:
        def __init__(self): self.systems=[]; self.office=None; self.task_id=None
        def generate(self,*args,**kwargs):
            self.systems.append(kwargs['system_prompt']); n=len(self.systems)
            if n==5:                                                               # Theo hands work off while this run is under way
                with self.office.lock: self.office.task(self.task_id)['context']=(self.office.task(self.task_id).get('context') or '')+'\n\nHandoff from Theo: also accept --json.'
            call=script.get(n)
            return SimpleNamespace(content='' if call else 'Built and checked.',tool_calls=[dict(name=call[0],arguments=call[1],call_id='call%d'%n)] if call else [],finish_reason='stop',metadata={})
    model=Model(); o=Office(tmp_path,llm=model); o.new_project('Prefix stability')
    t=o.create_task('Application',owner='Linus',audience='internal'); model.office,model.task_id=o,t['id']
    try:
        with o.lock: run=o._start(o.agents['Linus'],'TASK: '+json.dumps(task_packet(t,brief=True))+'. Produce the deliverable now.','task',t['id'])
        o.pool.shutdown(wait=True)
        assert run['status']=='completed',run.get('error')
        assert [e['name'] for e in run['trace'] if e['kind']=='tool_result']==['run_check','write_file','run_check','write_file','run_check']
        s=model.systems; assert len(s)>=6
        assert s[2]==s[3]==s[4]                                                    # its own check, file and check in between
        assert s[5]!=s[4] and 'also accept --json' in s[5] and 'also accept --json' not in s[4]
    finally: o.pool.shutdown(); o.preview_sites.shutdown()
