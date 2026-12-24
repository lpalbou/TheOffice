import {chromium,webkit} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);
try{
 const port=await new Promise((r,j)=>{server.stdout.once('data',b=>r(Number(b.toString())));server.once('exit',()=>j(Error('Fixture exited')))}),base=`http://127.0.0.1:${port}`;
 for(const [name,type,opts] of [['Chrome',chromium,{channel:'chrome'}],['WebKit',webkit,{}]]){
  const b=await type.launch({headless:true,...opts});try{
   const p=await b.newPage();let staleRequests=0;const errors=[];p.on('pageerror',e=>errors.push(e.message));
   // Simulate the previous renderer still cached at its original URL.
   await p.route('**/static/session-renderer.js',async route=>{staleRequests++;await route.fulfill({contentType:'application/javascript',body:'export function renderEntry(){}'})});
   const response=await p.goto(base);assert.equal(response.headers()['cache-control'],'no-store');
   await p.waitForFunction(()=>window.officeLoaded===true);assert.match(await p.locator('#project-switch').innerText(),/Interaction checks/);assert(await p.locator('#empty-hint').isHidden());assert.equal(staleRequests,0);assert.deepEqual(errors,[]);
   const imports=await p.locator('script[type="importmap"]').textContent();assert.match(JSON.parse(imports).imports['/static/session-renderer.js'],/\?v=/);
   const failing=await b.newPage();await failing.route('**/static/session-renderer.js?*',route=>route.fulfill({contentType:'application/javascript',body:'export function renderEntry(){}'}));await failing.goto(base);await failing.locator('#startup-error').waitFor();assert(await failing.locator('#empty-hint').isHidden());assert.match(await failing.locator('#project-switch').innerText(),/Loading projects/);assert(await failing.locator('#project-switch').isDisabled());
   await failing.unroute('**/static/session-renderer.js?*');await failing.locator('#reload-office').click();await failing.waitForFunction(()=>window.officeLoaded===true);assert(await failing.locator('#startup-error').isHidden());
   console.log('PASS',name,'versioned dependency graph, no false empty workspace, actionable load failure and reload recovery');
  }finally{await b.close()}
 }
}finally{server.kill()}
