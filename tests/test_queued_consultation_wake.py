import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from theoffice.delivery_process import board_signature
from theoffice.engine import Office


class Model:
    def generate(self,*args,**kwargs):
        return SimpleNamespace(content='I will update the plan.',tool_calls=[],finish_reason='stop',metadata={})


@pytest.fixture
def setup(tmp_path):
    o=Office(tmp_path,llm=Model());o.new_project('Queued advice')
    t=o.create_task('Resolve integration',state='backlog');t['resume_required']=True
    parent=dict(id='parent',agent='Theo',kind='audit',status='completed',cancel=False,trace=[]);o.runs['parent']=parent
    question=dict(id='q',consultation=True,queued=True,sender='Theo',recipient='Mara',status='answered',parent_run_id='parent',task_id=t['id'],task_version=t['version'],text='What should we do?',time='2026-01-01T00:00:00Z')
    reply=dict(id='reply',consultation=True,reply_to='q',sender='Mara',recipient='Theo',status='delivered',text='Resume the owner on the current integration.',time='2026-01-01T00:00:00Z')
    o.dms.extend([question,reply]);o.project['delivery_audit_signature']=board_signature(o.project,o.tasks);o.project['board_audit_at']=0
    yield o,t,parent,question,reply
    o.pool.shutdown(wait=True);o.preview_sites.shutdown()


def audits(o):return [r for r in o.runs.values() if r.get('kind')=='audit' and r.get('id')!='parent']


def settle(o):
    deadline=time.monotonic()+5
    while time.monotonic()<deadline and any(r['status'] in ('queued','running') for r in audits(o)):time.sleep(.01)


def test_substantive_reply_wakes_one_audit_and_is_consumed(setup):
    o,_,_,_,reply=setup
    with patch.object(o,'power_status',return_value={'dark':False}):
        o.audit_board();settle(o)
        assert len(audits(o))==1 and reply['status']=='read'
        assert 'Resume the owner on the current integration.' in audits(o)[0]['trace'][0]['text']
        o.project['board_audit_at']=0;o.audit_board();settle(o)
        assert len(audits(o))==1


@pytest.mark.parametrize('change',['cancel','stale','cancelled_task','ordinary_dm','ack','nonmanager'])
def test_ineligible_reply_never_wakes(setup,change):
    o,t,parent,question,reply=setup
    if change=='cancel':parent['cancel']=True
    if change=='stale':t['version']+=1;o.project['delivery_audit_signature']=board_signature(o.project,o.tasks)
    if change=='cancelled_task':t['state']='cancelled';o.project['delivery_audit_signature']=board_signature(o.project,o.tasks)
    if change=='ordinary_dm':reply.pop('reply_to')
    if change=='ack':reply['text']='Acknowledged.'
    if change=='nonmanager':parent['kind']='chat'
    with patch.object(o,'power_status',return_value={'dark':False}):o.audit_board()
    assert not audits(o) and reply['status']=='delivered'


def test_pause_defers_reply_wake_until_resume(setup):
    o,_,_,_,reply=setup;o.pause_project()
    with patch.object(o,'power_status',return_value={'dark':False}):
        o.audit_board();assert not audits(o) and reply['status']=='delivered'
        o.resume_project();o.audit_board();settle(o)
    assert len(audits(o))==1 and reply['status']=='read'
