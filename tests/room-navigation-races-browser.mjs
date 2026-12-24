import {openOffice} from './office-views.mjs';
// Delayed selection must not defeat a newer choice from another navigation surface.
import {spawn} from 'node:child_process';
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
const provider=createServer((req,res)=>{res.setHeader('Content-Type','application/json');res.end(JSON.stringify({data:[{id:'fixture-model',reasoning_levels:['off']}]}));});
await new Promise(resolve=>provider.listen(0,'127.0.0.1',resolve));
const fixture=spawn('.venv/bin/python',['tests/serve_rooms_fixture.py']);let browser;
try {
 const port=await new Promise(r=>fixture.stdout.once('data',b=>r(Number(b.toString()))));
 const base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome'});
 const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'reduce'});
 page.setDefaultTimeout(10000);const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base);await page.locator('.room-label').first().waitFor({state:'attached'});
 const state=await(await page.request.get(base+'/api/state')).json();
 const current=state.project.id,other=state.projects.find(p=>p.id!==current).id;
 let heldResolve;const held=new Promise(resolve=>heldResolve=resolve);let heldOnce=false;
 await page.route('**/api/project',route=>{const data=route.request().postDataJSON();if(data.id===other&&!heldOnce){heldOnce=true;heldResolve(route);}else route.continue();});
 await page.locator('#project-switch').click();await page.locator(`[data-enter="${other}"]`).click();
 const first=await held;
 // Returning to the still-displayed room is nevertheless a new selection intent.
 await openOffice(page);
 await page.getByRole('button',{name:'Enter project '+state.project.title,exact:true}).evaluate(el=>el.click());
 await first.continue();await page.waitForTimeout(1000);
 assert.equal((await(await page.request.get(base+'/api/state')).json()).project.id,current);
 assert.match(await page.locator('#project-switch').innerText(),new RegExp(state.project.title));
 // A new project is another destination and must supersede the older flight.
 await page.unroute('**/api/project');
 const post=async(path,data)=>{const response=await page.request.post(base+'/api/'+path,{data});assert.equal(response.status(),200);return (await response.json()).result;};
 const setup=await post('project',{title:'Connection setup',defer_kickoff:true});
 const endpoint=await post('endpoint',{name:'Fixture provider',base_url:`http://127.0.0.1:${provider.address().port}/v1`});
 await post('models',{id:endpoint.id});
 await page.reload();await page.locator('.room-label').first().waitFor({state:'attached'});
 // Prevent the uncatalogued installation URL from contacting a real provider.
 await page.route('**/api/models',route=>route.request().postDataJSON().id===endpoint.id?route.continue():route.fulfill({status:400,contentType:'application/json',body:JSON.stringify({ok:false,error:'Choose the isolated fixture provider'})}));
 let resolveCreationHeld;const creationHeld=new Promise(resolve=>resolveCreationHeld=resolve);let creationHeldOnce=false;
 await page.route('**/api/project',route=>{if(route.request().postDataJSON().id===other&&!creationHeldOnce){creationHeldOnce=true;resolveCreationHeld(route);}else route.continue();});
 await page.locator('#project-switch').click();await page.locator(`[data-enter="${other}"]`).click();
 const previousFlight=await creationHeld;
 await page.locator('#new-project').click();await page.locator('#project-title').fill('Newest room wins');await page.locator('#project-brief').fill('Continue independently in this room');
 await page.locator('#initial-endpoint').selectOption(endpoint.id);await page.locator('#initial-model').selectOption('fixture-model');
 await page.locator('#create-project').click();await page.waitForTimeout(100);await previousFlight.continue();
 await page.waitForFunction(()=>document.querySelector('#project-switch').textContent.includes('Newest room wins'));
 const createdState=await(await page.request.get(base+'/api/state')).json();
 assert.equal(createdState.project.title,'Newest room wins');assert.notEqual(createdState.project.id,setup.id);
 assert(createdState.project.kickoff_run_id,'New room starts its own work');
 assert.deepEqual(errors,[]);
 console.log('PASS delayed selection yields to newer 3D choice and new-project creation, with isolated kickoff.');
} finally {await browser?.close();fixture.kill();provider.close();}
