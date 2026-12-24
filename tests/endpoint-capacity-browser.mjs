import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import assert from 'node:assert/strict';
const provider=createServer((req,res)=>{res.setHeader('content-type','application/json');res.end(JSON.stringify({data:[{id:'fixture-model'}]}));});
await new Promise(r=>provider.listen(0,'127.0.0.1',r));
const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise((resolve,reject)=>{fixture.stdout.once('data',b=>resolve(Number(b.toString())));fixture.once('exit',()=>reject(Error('fixture exited')));}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1280,height:1000}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 async function post(path,data){const r=await page.request.post(base+'/api/'+path,{data}),body=await r.json();assert(body.ok,JSON.stringify(body));return body.result;}
 const mock=`http://127.0.0.1:${provider.address().port}`;
 const cloud=await post('endpoint',{name:'Relay fixture',base_url:mock+'/relay/v1',max_concurrent_requests:20});
 const local=await post('endpoint',{name:'Local fixture',base_url:mock+'/local/v1',max_concurrent_requests:3});
 let discovery=0;
 page.on('request',r=>{if(new URL(r.url()).pathname==='/api/models')discovery++;});
 await page.route('**/api/state*',async route=>{const headers={...route.request().headers()};delete headers['if-none-match'];const response=await route.fetch({headers}),state=await response.json(),e=state.config.endpoints.find(e=>e.id===cloud.id);if(e)e.inference_queue={active:2,queued:7,limit:e.max_concurrent_requests};await route.fulfill({response,json:state});});
 await page.goto(base);await page.locator('#settings').click();await page.locator(`details[data-endpoint="${cloud.id}"]>summary`).click();await page.locator(`[data-edit-endpoint="${cloud.id}"]`).click();
 const input=page.locator('#endpoint-concurrency');assert.equal(await input.getAttribute('type'),'number');assert.equal(await input.getAttribute('max'),null);assert.equal(await input.inputValue(),'20');
 await page.locator(`[data-endpoint-queue="${cloud.id}"]`).filter({hasText:'2 slots in use · 7 queued · limit 20'}).waitFor();
 await input.fill('360');await page.waitForTimeout(1300);assert.equal(await input.inputValue(),'360');assert.equal(await page.evaluate(()=>document.activeElement.id),'endpoint-concurrency');
 await page.locator('#save-endpoint').click();await page.locator('#endpoint-save-status').filter({hasText:'360 concurrent queries'}).waitFor();assert.equal(discovery,0,'capacity edits must not rediscover models');
 let state=await(await page.request.get(base+'/api/state')).json();assert.equal(state.config.endpoints.find(e=>e.id===cloud.id).max_concurrent_requests,360);assert.equal(state.config.endpoints.find(e=>e.id===local.id).max_concurrent_requests,3);
 await page.screenshot({path:'/tmp/office-endpoint-capacity.png'});
 await input.fill('');await page.locator('#save-endpoint').click();await page.locator('#endpoint-save-status').filter({hasText:'endpoint-managed'}).waitFor();
 state=await(await page.request.get(base+'/api/state')).json();assert.equal(state.config.endpoints.find(e=>e.id===cloud.id).max_concurrent_requests,null);
 await page.reload();await page.locator('#settings').click();await page.locator(`details[data-endpoint="${cloud.id}"]>summary`).click();await page.locator(`[data-edit-endpoint="${cloud.id}"]`).click();assert.equal(await input.inputValue(),'');
 await page.setViewportSize({width:400,height:844});await input.scrollIntoViewIfNeeded();const bounds=await input.boundingBox();assert(bounds.x>=0&&bounds.x+bounds.width<=401);await page.screenshot({path:'/tmp/office-endpoint-capacity-400.png'});
 assert.deepEqual(errors,[]);console.log('PASS independent endpoint capacities 20/3 and 360, no fixed maximum, endpoint-managed mode, live queue counters, draft/focus preservation, capacity-only saves and reload/mobile layout');
}finally{await browser?.close();fixture.kill();provider.close();}
