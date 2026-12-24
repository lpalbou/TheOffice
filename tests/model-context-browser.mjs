import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import assert from 'node:assert/strict';
const provider=createServer((req,res)=>{res.setHeader('content-type','application/json');res.end(JSON.stringify({data:[{id:'model-a',context_length:118016},{id:'model-b',context_length:65536}]}))});
await new Promise(r=>provider.listen(0,'127.0.0.1',r));
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const p=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 const add=async name=>{const response=await p.request.post(base+'/api/endpoint',{data:{name,base_url:`http://127.0.0.1:${provider.address().port}/${name}`}}),saved=await response.json();assert(saved.ok,JSON.stringify(saved));const id=saved.result.id;assert((await(await p.request.post(base+'/api/models',{data:{id}})).json()).ok);return id;};
 const first=await add('first'),second=await add('AIRelays');await p.goto(base);await p.locator('#settings').click();
 // Endpoint panels are folded when Connections opens: open the two under test.
 for(const id of [first,second])await p.locator(`#endpoint-list details[data-endpoint="${id}"]>summary`).click();
 const row=(id,model)=>p.locator(`[data-context-editor="${id}"][data-context-model="${model}"]`);
 const a=row(first,'model-a'),b=row(first,'model-b'),other=row(second,'model-a');
 assert.equal(await a.locator('select').inputValue(),'120000');assert.match(await a.innerText(),/101,632 input/);
 assert.deepEqual(await a.locator('option').allTextContents(),['Max','4k','8k','16k','32k','64k','100k','120k','128k','240k','256k']);
 await a.locator('select').selectOption('65536');await a.getByText('Saved',{exact:true}).waitFor();await a.locator('select').selectOption('32768');await a.getByText('Saved',{exact:true}).waitFor();
 await b.locator('select').selectOption('4096');await b.getByText('Saved',{exact:true}).waitFor();
 assert.equal(await other.locator('select').inputValue(),'240000');assert.match(await other.innerText(),/101,632 input/);
 let state=await(await p.request.get(base+'/api/state')).json();assert.equal(state.config.endpoints.find(e=>e.id===first).model_contexts['model-a'],32768);assert.equal(state.config.endpoints.find(e=>e.id===first).model_contexts['model-b'],4096);assert(!state.config.endpoints.find(e=>e.id===second).model_contexts?.['model-a']);
 // Real server rejects a bad setting; the UI restores its last saved choice.
 const deny=route=>route.fulfill({json:{ok:false,error:'Cannot save right now'}});await p.route('**/api/endpoint',deny);
 await a.locator('select').selectOption('8192');await a.getByText('Cannot save right now').waitFor();assert.equal(await a.locator('select').inputValue(),'32768');await p.unroute('**/api/endpoint',deny);
 await a.locator('select').selectOption('max');await a.getByText('Saved',{exact:true}).waitFor();assert(!/after capacity rejection/.test(await a.innerText()),'a configured larger budget is not mislabeled as a learned rejection');
 await p.setViewportSize({width:400,height:844});await a.scrollIntoViewIfNeeded();await p.screenshot({path:'/tmp/office-context-400.png'});assert(await a.locator('select').isVisible());
 await p.setViewportSize({width:1440,height:900});await a.scrollIntoViewIfNeeded();await p.screenshot({path:'/tmp/office-context-presets.png'});
 const created=await(await p.request.post(base+'/api/project',{data:{title:'Another project',brief:'Separate context',defer_kickoff:true}})).json();assert(created.ok);
 state=await(await p.request.get(base+'/api/state')).json();assert.equal(state.config.endpoints.find(e=>e.id===first).model_contexts['model-b'],4096);
 await p.reload();await p.locator('#settings').click();await p.locator(`#endpoint-list details[data-endpoint="${first}"]>summary`).click();
 await p.locator(`[data-edit-endpoint="${first}"]`).click();await p.locator('#endpoint-concurrency').fill('2');await p.locator('#save-endpoint').click();
 await p.waitForFunction(id=>!document.querySelector('#save-endpoint')?.disabled,first);
 await p.locator(`[data-edit-endpoint="${first}"]`).click();assert.equal(await p.locator('#endpoint-concurrency').inputValue(),'2');
 let learned=true,resets=0;
 await p.route('**/api/state',async route=>{const response=await route.fetch(),state=await response.json();if(learned)state.config.endpoints.find(e=>e.id===first).learned_input_budgets={'model-a':{input_tokens:16384,reason:'Memory pressure'}};await route.fulfill({response,json:state})});
 await p.route('**/api/endpoint',async route=>{const data=route.request().postDataJSON();if(data.reset_budget_model){assert.equal(data.reset_budget_model,'model-a');learned=false;resets++;}await route.continue()});
 await p.reload();await p.locator('#settings').click();await p.locator(`#endpoint-list details[data-endpoint="${first}"]>summary`).click();
 const learnedRow=row(first,'model-a');await learnedRow.getByRole('button',{name:'Reset learned budget'}).waitFor();assert.match(await learnedRow.innerText(),/Effective budget 16,384 after capacity rejection/);
 await learnedRow.getByRole('button',{name:'Reset learned budget'}).click();await learnedRow.getByRole('button',{name:'Reset learned budget'}).waitFor({state:'hidden'});assert.equal(resets,1);
 assert.deepEqual(errors,[]);console.log('PASS context presets: endpoint/model isolation, persistence, output reserve display, save failure rollback and mobile layout');
}finally{await browser?.close();server.kill();provider.close();}
