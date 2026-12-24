import {fetchState,serveLight} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))});
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}});
 let revision=0;
 const light=await serveLight(page);await page.route('**/api/state',async route=>{const r=await fetchState(route),s=await r.json();const time=new Date().toISOString();s.runs.push({id:'tool-folds',agent:'Ada',kind:'chat',created:time,status:revision?'completed':'running',steps:2,configuration:{model:'fixture',reasoning:'off',turn_limit:50},trace:[
  {kind:'tool_call',name:'write_file',arguments:{path:'design/reference.svg',content:'FULL_PAYLOAD_'.repeat(200)},time},
  ...(revision?[{kind:'tool_result',name:'write_file',text:'Saved design/reference.svg',time}]:[]),
  {kind:'tool_call',name:'list_files',arguments:{},time},
  {kind:'tool_result',name:'list_files',text:'["design/reference.svg"]',time},
  {kind:'response',text:'Revision '+revision,time},
  {kind:'incomplete_model_turn',content:'PRESERVED_PROVIDER_OUTPUT',finish_reason:'length',raw_response:{complete_record:true},limits:{output_limit_explicit:false},time}
 ]});await route.fulfill({json:light(s)})});
 await page.goto(`http://127.0.0.1:${port}`);await page.getByRole('button',{name:/Talk to Ada/}).click();await page.locator('#visit-screen').click();await page.locator('[data-screen-tab="session"]').click();
 const log=page.locator('#session-log');await log.getByText('Revision 0').waitFor();
 assert.equal(await log.locator('details[open]').count(),0);
 assert.match(await log.locator('details[data-trace-key="0"] > summary').innerText(),/write_file.*path.*design\/reference.svg/s);
 assert.equal(await log.locator('.kind-tool_execution').count(),2,'One panel per tool execution');
 assert.match(await log.locator('details[data-trace-key="0"] > summary').innerText(),/Running/);
 assert.equal(await log.locator('details[data-trace-key="0"] .tool-details').isVisible(),false);
 await log.locator('details[data-trace-key="0"] > summary').click();assert((await log.locator('details[data-trace-key="0"] .tool-details').innerText()).includes('FULL_PAYLOAD_'.repeat(200)));
 revision=1;await log.getByText('Revision 1').waitFor();assert(await log.locator('details[data-trace-key="0"]').evaluate(e=>e.open),'Polling preserves opened tool');
 assert.equal(await log.locator('.kind-tool_execution').count(),2,'Result merges into original request panel');
 await log.locator('details[data-trace-key="0"] .tool-result').getByText('Saved design/reference.svg',{exact:true}).waitFor();
 assert.match(await log.locator('details[data-trace-key="0"] > summary').innerText(),/Returned/);
 const list=log.locator('.kind-tool_execution').filter({hasText:'list_files'});assert.equal(await list.locator('.tool-request').count(),0);assert.equal(await list.evaluate(e=>e.open),false);await list.locator('summary').click();await list.locator('.file-list').waitFor();
 await log.locator('.kind-incomplete_model_turn summary').click();await log.getByText(/PRESERVED_PROVIDER_OUTPUT/).waitFor();await page.screenshot({path:'test-results/session-tools.png'});console.log('PASS unified tool panels, pending-to-result merge, key parameters, full payloads, no empty request, preserved disclosure');
}finally{await browser?.close();server.kill()}
