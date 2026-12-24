import assert from 'node:assert/strict';
import http from 'node:http';
import {readFile} from 'node:fs/promises';
import {chromium} from 'playwright';
const source=await readFile(new URL('../src/theoffice/static/task-experiments.js',import.meta.url),'utf8');
const calls=[];
const server=http.createServer((req,res)=>{
 if(req.url==='/module.js'){res.setHeader('Content-Type','text/javascript');return res.end(source);}
 if(req.url.startsWith('/api/task-experiments?')){
  const q=new URL(req.url,'http://local').searchParams;calls.push(Object.fromEntries(q));res.setHeader('Content-Type','application/json');
  if(q.get('experiment_id'))return res.end(JSON.stringify({record:{text:'EXACT FAILURE <script>window.injected=true</script>'}}));
  return res.end(JSON.stringify({total:2,next_offset:q.get('offset')==='0'?1:null,experiments:[{id:'run:'+q.get('offset'),time:'2026-11-14T15:00:00Z',kind:'run_check',outcome:q.get('offset')==='0'?'failed':'passed',agent:'Linus',summary:'Observed <b>literal text</b>'}]}));
 }
 res.setHeader('Content-Type','text/html');res.end('<main id="history"></main><script type="module">import{mountTaskExperiments}from"/module.js";mountTaskExperiments(document.querySelector("main"),{projectId:"room-a",taskId:7});</script>');
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));const browser=await chromium.launch({headless:true});
try{
 const page=await browser.newPage();await page.goto(`http://127.0.0.1:${server.address().port}`);
 await page.getByText('Experiment history · successes and failures',{exact:true}).click();
 await page.getByText('Older experiments',{exact:true}).waitFor();
 assert.equal(await page.getByText('Observed <b>literal text</b>',{exact:true}).count(),1);
 await page.locator('details details summary').click();
 await page.getByText('Inspect exact experiment',{exact:true}).click();
 await page.locator('pre').waitFor();assert.match(await page.locator('pre').innerText(),/EXACT FAILURE/);
 await page.getByText('Older experiments',{exact:true}).click();
 await page.waitForFunction(()=>document.querySelectorAll('details details').length===2);
 assert.equal(await page.locator('script').count(),1);assert.equal(await page.evaluate(()=>window.injected),undefined);
 assert(calls.every(q=>q.project_id==='room-a'&&q.task_id==='7'));assert(calls.some(q=>q.experiment_id==='run:0'));
 console.log('Experiment history browser: paginated chronology, exact detail, scope and literal text passed');
}finally{await browser.close();await new Promise(r=>server.close(r));}
