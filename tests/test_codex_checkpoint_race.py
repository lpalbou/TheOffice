"""A handoff changes while the manager is still taking turns. No live project/provider."""
from pathlib import Path
import sys,time
from types import SimpleNamespace
sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'tests')]
from theoffice.delivery_process import board_signature
import test_content_plan as fixtures
import pytest
def check(mode):
 c=fixtures.Room();c.setUp()
 try:
  o=c.o
  b=c.base('ongoing');b.update(last_report={'agent':'Linus','time':'2026-12-13T11:30:30+00:00','run_id':'old','text':'Earlier checkpoint.'})
  run=dict(id='worker',kind='task',agent='Linus',status='running',task_id=b['id'],task_version=b['version'],cancel=False,trace=[],created='2026-12-13T11:30:30+00:00')
  run.update(submission_required=True,steps=4);o.runs[run['id']]=run
  def outcome():
   run['status']='completed'
   with o.lock:o._complete(o.agents['Linus'],run,'Partial build, further work remains.')
  class Model:
   count=0
   def generate(self,*a,**kw):
    self.count+=1
    n=self.count
    if mode=='at_final' and n==3 or mode in ('between','explicit','dashboard','consult_board') and n==2:outcome()
    tool=None
    if n==1 or (n==3 and mode=='explicit'):tool=('manage_task',dict(task_id=b['id'],action='resume',reason='Schedule remaining work on the playable base.'))
    elif n==2:
     if mode=='dashboard':tool=('update_dashboard',dict(objective='Playable demo',acceptance_criteria=['Launch the game'],next_milestone='Finish the first journey',integration_task_id=b['id']))
     else:tool=('project_info',dict(project_field='dashboard'))
    elif n==3 and mode=='consult_board':tool=('project_info',dict(project_field='dashboard'))
    ct=[dict(name=tool[0],arguments=tool[1],call_id=str(n))]if tool else []
    return SimpleNamespace(content='' if ct else 'Linus continues on the existing base. Other builders wait for its check.',tool_calls=ct,finish_reason='stop',metadata={})
  model=Model();o.injected_llm=model
  o.project['delivery_audit_signature']=board_signature(o.project,o.tasks)
  review=o._start(o.agents['Theo'],'Act on the board.','audit')
  def wait(r):
   until=time.monotonic()+10
   while r['status'] in ('running','queued') and time.monotonic()<until:time.sleep(.005)
  wait(review)
  before=model.count
  marked=o.project.get('delivery_audit_signature')==board_signature(o.project,o.tasks)
  o.project['board_audit_at']=0;o.audit_board()
  more=[r for r in o.runs.values()if r['kind']=='audit' and r['id']!=review['id']]
  for r in more:wait(r)
  return dict(mode=mode,turns=before,task=b['state'],signature_consumed=marked,new_audit=len(more),status=review['status'],issue=review.get('error'),tools=[str(e.get('text')or e.get('result'))[:140]for e in review['trace']if e.get('kind')=='tool_result'])
 finally:c.tearDown()
@pytest.mark.parametrize('mode,expected_state,audit_count',[
 ('unchanged','ongoing',0),
 ('at_final','backlog',1),
 ('between','backlog',1),
 ('dashboard','backlog',1),
 ('consult_board','backlog',1),
 ('explicit','todo',0),
])
def test_checkpoint_while_manager_is_mid_turn(mode,expected_state,audit_count):
 answer=check(mode)
 assert answer['status']=='completed',answer
 assert answer['task']==expected_state,answer
 assert answer['new_audit']==audit_count,answer
