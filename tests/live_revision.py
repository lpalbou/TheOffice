"""Opt-in live check; uses OFFICE_* configuration, with a temporary workspace."""
import sys,tempfile,time,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
with tempfile.TemporaryDirectory() as root:
 o=Office(root);o.new_project('Revision integration check','Small documentation revision')
 (o.workspace/'README.md').write_text('# Example\nA small test project.\n')
 t=o.create_task('Improve README',owner='Linus',state='backlog');t['state']='review'
 o.request_changes(t['id'],'Add a short two-item acceptance checklist to README.md: start the app, then verify keyboard controls. Keep the existing introduction. Do not create extra tasks or application files.')
 deadline=time.monotonic()+180
 while time.monotonic()<deadline:
  o.tick(.3);time.sleep(.1)
  if t['revisions'][-1]['status'] in ('ready','failed'):break
 result={'revision':t['revisions'][-1],'runs':[{'agent':r['agent'],'kind':r['kind'],'status':r['status'],'error':r['error']} for r in o.runs.values()], 'file':(o.workspace/'README.md').read_text()}
 Path('test-results/live-revision.json').write_text(json.dumps(result,indent=2))
 print(json.dumps({'status':result['revision']['status'],'runs':result['runs'],'discussion_turns':len(result['revision']['discussion'])}))
 assert result['revision']['status']=='ready'
 assert len(result['revision']['discussion'])==2
 assert len(result['file'])>40
 o.pool.shutdown()
