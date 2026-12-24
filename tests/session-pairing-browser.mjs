import {chromium} from 'playwright';
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';

const root=resolve('static');
const server=createServer(async(req,res)=>{
 try{
  if(req.url==='/'){res.setHeader('Content-Type','text/html');res.end('<main id="log"></main>');return;}
  const path=resolve(root,'.'+new URL(req.url,'http://fixture').pathname);
  if(!path.startsWith(root+'/'))throw Error('outside fixture');
  res.setHeader('Content-Type',path.endsWith('.css')?'text/css':'text/javascript');res.end(await readFile(path));
 }catch{res.writeHead(404);res.end();}
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));let browser;
try{
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage();
 await page.goto(`http://127.0.0.1:${server.address().port}`);
 const evidence=await page.evaluate(async()=>{
  const {groupTrace,renderTrace}=await import('/session-renderer.js'),log=document.querySelector('#log');
  const time=new Date().toISOString();
  const call=(id,args={path:id})=>({kind:'tool_call',name:'write_file',tool_call_id:id,arguments:args,time});
  const result=(id,text)=>({kind:'tool_result',name:'write_file',tool_call_id:id,text,time});
  const trace=[call('a'),call('b'),result('b','RESULT_B'),result('a','RESULT_A'),result('orphan','ORPHAN_RESULT'),call('pending')];
  const grouped=groupTrace(trace);
  renderTrace(log,{id:'first',status:'running',trace});
  const details=log.querySelector('details');details.open=true;
  const statuses=()=>[...log.querySelectorAll('.tool-status')].map(e=>e.textContent);
  const initial=statuses();
  trace.push(result('pending','ERROR: failed deliberately'));
  renderTrace(log,{id:'first',status:'completed',trace});
  const openPreserved=log.querySelector('details').open,returned=statuses();
  const orphan=log.querySelector('[data-trace-key="4"]').textContent;
  renderTrace(log,{id:'second',status:'interrupted',trace:[call('unfinished')]});
  const switchedClosed=!log.querySelector('details').open,interrupted=statuses();
  const legacy=groupTrace([call(undefined,{path:'first'}),call(undefined,{path:'second'}),result(undefined,'OLD_1'),result(undefined,'OLD_2')]);
  const mixed=groupTrace([call('has-id'),result(undefined,'DO_NOT_GUESS')]);
  const verdict={verdict:'blocked',summary:'Missing evidence',defects:[],coverage_gaps:['COMPLETE_COVERAGE_GAP'],design_comparison:'COMPLETE_DESIGN_COMPARISON'};
  renderTrace(log,{id:'third',status:'completed',trace:[result('verdict',JSON.stringify(verdict)),call('content',{path:'full.js',content:'FULL_SOURCE_'.repeat(500),extra:'KEEP_EXTRA_PARAMETER'})]});
  return {pairs:grouped.map(g=>[g.call?.tool_call_id,g.result?.text]),initial,returned,openPreserved,orphan,switchedClosed,interrupted,legacy:legacy.map(g=>[g.call.arguments.path,g.result.text]),mixedLength:mixed.length,full:log.textContent};
 });
 assert.deepEqual(evidence.pairs,[['a','RESULT_A'],['b','RESULT_B'],[undefined,'ORPHAN_RESULT'],['pending',undefined]]);
 assert.deepEqual(evidence.initial,['Returned','Returned','Returned','Running']);
 assert.deepEqual(evidence.returned,['Returned','Returned','Returned','Failed']);
 assert(evidence.openPreserved);assert(evidence.switchedClosed);assert.match(evidence.orphan,/Request not present/);
 assert.deepEqual(evidence.interrupted,['No result recorded']);
 assert.deepEqual(evidence.legacy,[['first','OLD_1'],['second','OLD_2']]);assert.equal(evidence.mixedLength,2);
 for(const text of ['COMPLETE_COVERAGE_GAP','COMPLETE_DESIGN_COMPARISON','KEEP_EXTRA_PARAMETER','FULL_SOURCE_'.repeat(500)])assert(evidence.full.includes(text));
 console.log('PASS exact ID pairing, legacy FIFO, orphan/mixed identity, pending/failure/interruption, run disclosure isolation, full modality data');
}finally{await browser?.close();await new Promise(r=>server.close(r));}
