import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
const root=resolve('static');
const server=createServer(async(req,res)=>{try{if(req.url==='/'){res.setHeader('Content-Type','text/html');res.end('<main id="chat"></main>');return}const path=resolve(root,'.'+new URL(req.url,'http://fixture').pathname);if(!path.startsWith(root+'/'))throw Error();res.setHeader('Content-Type','text/javascript');res.end(await readFile(path))}catch{res.writeHead(404);res.end()}});
await new Promise(r=>server.listen(0,'127.0.0.1',r));let browser;
try{
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage();await page.goto(`http://127.0.0.1:${server.address().port}`);
 const e=await page.evaluate(async()=>{
  const {chatGroups,renderChatHistory}=await import('/chat-history.js'),{workstationActivity}=await import('/workstation-activity.js');
  const time='2026-01-01T12:00:00Z',call=(run,id,args={path:run})=>({kind:'tool',tool_kind:'tool_call',run_id:run,tool_call_id:id,name:'read_file',arguments:args,time,text:'original'}),result=(run,id,text)=>({kind:'tool',tool_kind:'tool_result',run_id:run,tool_call_id:id,name:'read_file',result:text,time,text});
  const history=[call('old','same'),call('new','same'),result('new','same','NEW_RESULT'),result('old','same','OLD_RESULT'),result('missing','orphan','ORPHAN_FULL'),{kind:'tool',id:'legacy',time,text:'Calling read_file · {"path":"lost.txt"}'},{kind:'user',time,text:'A later request'},call('absent','unknown'),call('live','active')];
  const groups=chatGroups(history),el=document.querySelector('#chat'),agent={name:'Ada',color:'#aaa',busy:true,history},runs=[{id:'live',agent:'Ada',status:'running'}];
  const context={agents:[agent],tasks:[],avatar:(name,c)=>`<span class="avatar" style="--speaker-color:${c}">${name[0]}</span>`},statusOf=()=>[...el.querySelectorAll('.tool-call>summary>.tool-status')].map(x=>x.getAttribute('aria-label'));
  renderChatHistory(el,agent,runs,'project/Ada',context);const statuses=statusOf();
  // Tool details render when opened; the orphan result keeps its full text.
  const orphan=el.querySelectorAll('details.tool-call')[2],lazy=!el.textContent.includes('ORPHAN_FULL');orphan.open=true;await new Promise(r=>setTimeout(r,50));const orphanFull=orphan.textContent.includes('ORPHAN_FULL');orphan.open=false;
  el.querySelector('details').open=true;history.push(result('live','active','ERROR: not permitted'));renderChatHistory(el,agent,runs,'project/Ada',context);const preserved=el.querySelector('details').open,failed=statusOf()[5],failedRow=el.querySelectorAll('.tool-call')[5].querySelector('summary').textContent;
  renderChatHistory(el,agent,runs,'other-project/Ada',context);const reset=!el.querySelector('details').open;
  const c=(name,id,args)=>({kind:'tool_call',name,tool_call_id:id,arguments:args,time}),r=(name,id,text)=>({kind:'tool_result',name,tool_call_id:id,text,time});
  const legacy=[c('read_file',undefined,{path:'FIRST'}),c('read_file',undefined,{path:'SECOND'}),r('read_file',undefined,'FIRST_CONTENT')];
  const written=[c('write_file','w',{path:'app.js',content:'FULL_SAVED_CODE'}),r('write_file','w','Saved')];
  const activity=trace=>workstationActivity({id:'run',status:'running',trace});
  return {pairs:groups.filter(g=>g.call).slice(0,2).map(g=>g.result.text),statuses,preserved,failed,failedRow,reset,lazy,orphanFull,
   legacy:activity(legacy),narrative:activity([...written,{kind:'response',text:'LATEST_NARRATIVE'}]),generic:activity([...written,c('project_info','i',{}),r('project_info','i','FULL_PROJECT_INFO')]),
   stopped:workstationActivity({status:'interrupted',trace:[written[0]]}),
   wrongFrame:workstationActivity({status:'completed',trace:[c('browser_test','b',{}),r('browser_test','b','{"passed":true,"screenshot":"old.png"}')],browser_view:{image:'new.png',status:'captured'}}),
   incomplete:workstationActivity({status:'failed',error:'Provider turn incomplete',trace:[...written,{kind:'incomplete_model_turn',content:'PARTIAL',finish_reason:'length'}]})};
 });
 assert.deepEqual(e.pairs,['OLD_RESULT','NEW_RESULT']);assert.deepEqual(e.statuses,['Returned','Returned','Returned','No result recorded','No result recorded','Running']);
 assert(e.preserved&&e.reset);assert.equal(e.failed,'Failed');assert.match(e.failedRow,/^Read live · not permitted/);assert(e.lazy&&e.orphanFull,'tool payloads render on open, in full');
 assert.equal(e.legacy.path,'FIRST');assert.equal(e.legacy.text,'FIRST_CONTENT');assert.equal(e.narrative.text,'LATEST_NARRATIVE');assert.equal(e.generic.name,'project_info');assert.equal(e.generic.text,'FULL_PROJECT_INFO');
 assert.equal(e.stopped.action,'Write requested');assert.equal(e.wrongFrame.frame,null);assert.equal(e.incomplete.kind,'diagnostic');
 console.log('PASS cross-run chat IDs, orphan/error/pending states, scope isolation, latest activity, legacy pairing, terminal requests and browser frame provenance');
}finally{await browser?.close();await new Promise(r=>server.close(r))}
