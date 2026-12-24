// Editing a connection opens a compact form under that connection, prefilled with what the office reports: name, URL,
// whether a key is saved, and its simultaneous calls (a limit, or endpoint managed). Cancel puts the add form back.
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
 const limited=await post('endpoint',{name:'oMLX fixture',base_url:mock+'/omlx/v1',max_concurrent_requests:3,api_key:'secret-token'});
 const managed=await post('endpoint',{name:'Strata fixture',base_url:mock+'/strata/v1',max_concurrent_requests:null});
 await page.goto(base);await page.locator('#settings').click();
 const editor=page.locator('#endpoint-editor');
 assert.equal(await editor.evaluate(e=>e.previousElementSibling?.id),'endpoint-list','the add form sits below the pool');
 const edit=async e=>{const card=page.locator(`details[data-endpoint="${e.id}"]`);if(!await card.evaluate(d=>d.open))await card.locator('>summary').click();await page.locator(`[data-edit-endpoint="${e.id}"]`).click();};

 // A connection with a limit and a saved key.
 await edit(limited);
 assert.equal(await editor.evaluate((ed,id)=>ed.previousElementSibling?.dataset.endpoint,limited.id),limited.id,'the form opens under the card it edits');
 assert.equal(await page.locator('#endpoint-name').inputValue(),'oMLX fixture');
 assert.equal(await page.locator('#endpoint-url').inputValue(),mock+'/omlx/v1');
 assert.equal(await page.locator('#endpoint-token').inputValue(),'','the key itself never comes back to the page');
 assert.equal(await page.locator('#endpoint-token').getAttribute('placeholder'),'Key saved · leave blank to keep');
 assert.equal(await page.locator('#endpoint-concurrency-mode').inputValue(),'limit');
 assert.equal(await page.locator('#endpoint-concurrency').inputValue(),'3');
 const height=(await editor.boundingBox()).height;assert(height<300,`compact form (${Math.round(height)}px)`);
 await editor.screenshot({path:'test-results/endpoint-editor.png'});await page.locator('.endpoint-pool').screenshot({path:'test-results/endpoint-editor-in-pool.png'});

 // A connection the endpoint manages, with no key.
 await edit(managed);
 assert.equal(await editor.evaluate(ed=>ed.previousElementSibling?.dataset.endpoint),managed.id);
 assert.equal(await page.locator('#endpoint-name').inputValue(),'Strata fixture');
 assert.equal(await page.locator('#endpoint-concurrency-mode').inputValue(),'managed');
 assert.equal(await page.locator('#endpoint-concurrency').inputValue(),'');
 assert.match(await page.locator('#endpoint-token').getAttribute('placeholder'),/No key saved|Leave blank to keep/);

 // Switching to a limit and saving it; the form keeps showing the saved value.
 await page.locator('#endpoint-concurrency-mode').selectOption('limit');assert.equal(await page.locator('#endpoint-concurrency').inputValue(),'1');
 await page.locator('#endpoint-concurrency').fill('4');await page.locator('#save-endpoint').click();
 await page.locator('#endpoint-save-status').filter({hasText:'4 concurrent queries'}).waitFor();
 assert.equal((await (await page.request.get(base+'/api/state')).json()).config.endpoints.find(e=>e.id===managed.id).max_concurrent_requests,4);
 await edit(managed);assert.equal(await page.locator('#endpoint-concurrency-mode').inputValue(),'limit');assert.equal(await page.locator('#endpoint-concurrency').inputValue(),'4');
 // Back to endpoint managed.
 await page.locator('#endpoint-concurrency-mode').selectOption('managed');assert.equal(await page.locator('#endpoint-concurrency').inputValue(),'');
 await page.locator('#save-endpoint').click();await page.locator('#endpoint-save-status').filter({hasText:'endpoint-managed'}).waitFor();
 assert.equal((await (await page.request.get(base+'/api/state')).json()).config.endpoints.find(e=>e.id===managed.id).max_concurrent_requests,null);

 // Cancel returns to an empty add form below the pool.
 await page.locator('#cancel-endpoint').click();
 assert.equal(await editor.evaluate(e=>e.previousElementSibling?.id),'endpoint-list','cancel puts the add form back below the pool');
 assert.equal(await page.locator('#endpoint-name').inputValue(),'');assert.equal(await page.locator('#endpoint-concurrency-mode').inputValue(),'managed');
 assert.equal(await page.locator('#save-endpoint').innerText(),'Add & discover models');
 assert.deepEqual(errors,[]);
 console.log('PASS endpoint editor: compact, under the edited card, prefilled with name, URL, key state and simultaneous calls');
}finally{await browser?.close();fixture.kill();provider.close();}
