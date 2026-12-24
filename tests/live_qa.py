"""Opt-in real-model QA: deliberately broken app -> defect -> repair -> browser retest."""
import sys,tempfile,time,json,threading
from pathlib import Path
from functools import partial
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
with tempfile.TemporaryDirectory() as root:
 o=Office(root);o.new_project('QA execution proof','Start button must change status to Running.')
 (o.workspace/'index.html').write_text('<button id="start">Start</button><p id="status">Ready</p>')
 t=o.create_task('Working Start button',context='Acceptance: clicking Start changes #status from Ready to Running. Implement a self-contained HTML page.',state='backlog')
 t.update(state='review',preview='index.html',review_instructions='Click Start. Assert #status reads Running.',review={'status':'pending'})
 end=time.monotonic()+240
 while time.monotonic()<end:
  o.tick(.4);time.sleep(.1)
  if t.get('revisions') and t.get('review',{} ) and t['review'].get('status') in ('complete','blocked','failed'):break
 result=dict(task=t,runs=list(o.runs.values()),dms=o.dms)
 Path('test-results/live-qa.json').write_text(json.dumps(result,indent=2))
 print(json.dumps({'state':t['state'],'review':t.get('review'),'revisions':len(t['revisions']),'runs':[(r['agent'],r['kind'],r['status']) for r in o.runs.values()]}),flush=True)
 o.preview_sites.shutdown();o.pool.shutdown()
 assert t['revisions'] and t['revisions'][0]['author']=='Riley'
 assert t['review']['status']=='complete'
 assert any(not json.loads(e['result'])['passed'] for e in t['evidence'] if e['kind']=='browser')
 assert any(json.loads(e['result'])['passed'] for e in t['evidence'] if e['kind']=='browser')
