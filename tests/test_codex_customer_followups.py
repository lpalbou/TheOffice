"""Preserve the customer's later restrictions when an assignment changes who sees the work."""
import json

import pytest

from theoffice.context_packets import customer_messages
from theoffice.team_context import build_context
from test_tool_offer import Recorder
import test_codex_items as items
from test_codex_bounded_overview import archive


MARKER='Keep the experiment local. Do not contact anyone outside the room.'


@pytest.fixture
def room():
    sample=items.ItemAcceptance()
    sample.setUp()
    try:
        office=sample.office
        t=office.create_task('Demonstrate the route', owner='Linus',state='backlog',context='Show the route.')
        t.update(state='ongoing',preview='index.html')
        yield office,t
    finally:
        sample.doCleanups()


def work(sample, kind, name, topic, model=None):
    office,t=sample
    if kind=='review': t['state']='review'
    office.injected_llm=model or Recorder(dict(content='No action.'))
    agent=office.agents[name]
    agent['turn_limit']=3
    with office.lock:
        run=office._start(agent,'Look at the current task.',kind,t['id'] if topic else None,
                          extra={'queued_consultation':True} if kind=='consultation' else None)
    office.pool.shutdown(wait=True)
    req=office.injected_llm.requests
    assert req,run.get('error')
    return [r['system']+'\n'+json.dumps(r['messages'],ensure_ascii=False) for r in req]


@pytest.mark.parametrize('kind,name,topic',[
    ('task','Linus',True),('review','Riley',True),('audit','Theo',False),
    ('consultation','Linus',True),('consultation','Ada',False),('chat','Linus',False)])
def test_latest_question_does_not_replace_an_instruction_to_the_manager(room,kind,name,topic):
    office,_=room
    office.say(office.agents['Theo'],office.project['brief'],'user')
    office.say(office.agents['Theo'],MARKER,'user')
    for n in range(18):
        office.say(office.agents['Theo'],f'What is the status at step {n}?','user')
    office.say(office.agents['Theo'],'A response is not a customer instruction.','agent')
    lead=work(room,kind,name,topic)[0]
    assert lead.count(MARKER)==1
    assert 'A response is not a customer instruction.' not in lead


def test_private_recipient_and_manager_only_in_chronological_order():
    def message(time,text,kind='user'):return dict(time=str(time),kind=kind,text=text)
    project=dict(brief='Initial brief')
    agents={'Theo':dict(history=[message(0,'Initial brief'),message(2,MARKER),message(3,'Never share this answer','agent'),message(5,'What progress?')]),
            'Mara':dict(history=[message(1,'Only to Mara')]),
            'Linus':dict(history=[message(4,'Only to Linus')])}
    rows=customer_messages(project,agents,'Linus')
    assert [r[2] for r in rows]==[MARKER,'Only to Linus','What progress?']
    assert [r[2] for r in customer_messages(project,agents,'Theo')]==[MARKER,'What progress?']
    assert customer_messages(project,agents,'Theo',conversation=True)==[]
    assert [r[2] for r in customer_messages(project,agents,'Linus',conversation=True)]==[MARKER,'What progress?']


def test_a_direct_instruction_is_available_when_the_recipient_returns_to_work(room):
    office,_=room
    office.say(office.agents['Linus'],MARKER,'user')
    office.say(office.agents['Mara'],'ANOTHER_RECIPIENT_ONLY','user')
    lead=work(room,'task','Linus',True)[0]
    assert lead.count(MARKER)==1 and 'ANOTHER_RECIPIENT_ONLY' not in lead


def test_inflight_instruction_reaches_next_request_without_a_restart(room):
    office,_=room
    class Changes(Recorder):
        def generate(self,*args,**kwargs):
            answer=super().generate(*args,**kwargs)
            if len(self.requests)==1:
                with office.lock: office.say(office.agents['Theo'],MARKER,'user')
            return answer
    model=Changes(dict(content='Read.',tool_calls=[dict(name='read_file',arguments=dict(path='query.js'),call_id='read')]),
                  dict(content='No further action.'))
    req=work(room,'task','Linus',True,model)
    assert MARKER not in req[0] and req[1].count(MARKER)==1


@pytest.mark.parametrize('long', [False, True])
def test_large_board_and_extended_instruction_preserve_the_final_sentence(long):
    snap=archive(2500,opened=40)
    notes='Background. '*6000 if long else 'A short comment. '
    snap['agents']={'Theo':dict(name='Theo',role='Manager',history=[dict(kind='user',time='1',text=notes+MARKER)])}
    ctx=build_context(snap,dict(name='Linus',role='Developer'),run_kind='consultation')
    assert ctx['text'].count(MARKER)==1
    assert ctx['manifest']['board_tokens']<=6500
    if long:
        assert 'followups' in ctx['sections']['customer_requirements']
        assert ctx['manifest']['estimated_tokens']>10000
    else:
        assert ctx['manifest']['estimated_tokens']<=10000
