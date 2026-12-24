// Connections: this room's model above the endpoint pool.
// 1. Every endpoint is a folded panel when the dialog opens; its header says what it is (index, name, URL, model count,
//    Room default, key hint). An open panel stays open when a poll renders the pool again.
// 2. Each teammate's row shows the routing it runs on; an override shows as the teammate's own.
// 3. The room's model saved from the top section is the project's configuration: the installation defaults and every
//    teammate's own override stay as they were.
// 4. Override… opens the teammate's profile; saving it returns to Connections with the same panels open.
// 5. With no project open the section is "Default for new rooms" and saves the installation scope.
// Isolated fixture and a local mock provider only.
import {fetchState} from './light-routes.mjs';
import {chromium} from 'playwright';import {spawn} from 'node:child_process';import {createServer} from 'node:http';import assert from 'node:assert/strict';
const catalogs={a:[{id:'alpha-1',context_length:65536,reasoning_levels:['low','high']},{id:'alpha-2',context_length:32768}],b:[{id:'beta-1',context_length:131072,reasoning_levels:['medium']}]};
const provider=createServer((req,res)=>{res.setHeader('content-type','application/json');res.end(JSON.stringify({data:catalogs[req.url.split('/')[1]]||[]}))});
await new Promise(r=>provider.listen(0,'127.0.0.1',r));
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(15000);page.setDefaultNavigationTimeout(30000);
 const state=async()=>await(await page.request.get(base+'/api/state')).json();
 const post=async(path,data)=>{const response=await page.request.post(base+'/api/'+path,{data}),body=await response.json();assert(body.ok,path+': '+JSON.stringify(body));return body.result;};
 const mock=`http://127.0.0.1:${provider.address().port}`;
 const a=await post('endpoint',{name:'Alpha rig',base_url:mock+'/a/v1'});await post('models',{id:a.id});
 const b=await post('endpoint',{name:'Beta box',base_url:mock+'/b/v1'});await post('models',{id:b.id});
 const pid=(await state()).project.id;
 await post('settings',{project_id:pid,endpoint_id:a.id,model:'alpha-1',reasoning:'high'});
 await post('agent',{project_id:pid,agent:'Ada',endpoint_id:b.id,model:'beta-1',reasoning:'medium'});
 const installationBefore=(await state()).config.initial_defaults;
 // Only the mock provider is ever discovered: the fixture's default endpoint must not contact anything.
 const onlyMock=route=>[a.id,b.id].includes(route.request().postDataJSON().id)?route.continue():route.fulfill({status:400,contentType:'application/json',body:JSON.stringify({ok:false,error:'Fixture: only the mock provider is discovered'})});
 await page.route('**/api/models',onlyMock);
 await page.goto(base);await page.locator('.agent-label').first().waitFor();
 await page.locator('#settings').click();
 const panel=id=>page.locator(`#endpoint-list details[data-endpoint="${id}"]`),isOpen=id=>panel(id).evaluate(d=>d.open);
 await panel(a.id).waitFor();

 // 1. Folded by default, the header says what each endpoint is.
 assert.deepEqual(await page.locator('#endpoint-list details').evaluateAll(ds=>ds.map(d=>d.open)),[false,false,false]);
 assert.equal(await panel(a.id).locator('[data-discover]').isVisible(),false,'the panel body is folded away');
 assert.match(await panel(a.id).locator('summary').innerText(),/02[\s\S]*Alpha rig[\s\S]*\/a\/v1[\s\S]*Room default[\s\S]*2 available models[\s\S]*No key/i);
 assert.match(await panel(b.id).locator('summary').innerText(),/03[\s\S]*Beta box[\s\S]*\/b\/v1[\s\S]*1 available model\b[\s\S]*No key/);   // the office says which endpoints hold a key (presence only), so no endpoint is 'unknown'
 assert.equal(await panel(b.id).locator('[data-room-default]').count(),0);
 assert.equal(await page.locator('#team-defaults').count(),0,'no separate Project defaults button');
 assert.equal(await page.getByRole('heading',{name:'This room’s model'}).count(),1);
 // Open a panel: what the card always showed. A poll that renders the pool again (the endpoint renamed elsewhere)
 // keeps it open and the other one folded.
 await panel(b.id).locator('summary').click();assert.equal(await isOpen(b.id),true);
 assert(await panel(b.id).locator('[data-discover]').isVisible()&&await panel(b.id).locator('[data-edit-endpoint]').isVisible()&&await panel(b.id).locator('[data-context-editor] select').isVisible());
 await post('endpoint',{id:b.id,name:'Beta box (renamed)'});
 await panel(b.id).locator('summary').filter({hasText:'Beta box (renamed)'}).waitFor();
 assert.equal(await isOpen(b.id),true,'the open panel stays open when a poll renders the pool again');
 assert.equal(await isOpen(a.id),false);
 await panel(b.id).locator('[data-discover]').click();await panel(b.id).getByText('Discovered 1 model.').waitFor();assert.equal(await isOpen(b.id),true,'and after Refresh');

 // 2. Each teammate's row: Ada's own model, Theo on the room's.
 const row=name=>page.locator(`#room-agents [data-room-agent="${name}"]`);
 assert.match(await row('Ada').innerText(),/Beta box \(renamed\) · beta-1 · reasoning medium · 50 turns[\s\S]*Own endpoint, model, reasoning[\s\S]*Edit override…/i);
 assert.match(await row('Theo').innerText(),/Alpha rig · alpha-1 · reasoning high · 50 turns[\s\S]*Uses the room’s model[\s\S]*Override…/);
 assert.equal(await page.locator('#room-agents [data-own="true"]').count(),1);

 // 3. The room's model from the top section: the project's configuration, nobody's override.
 await page.locator('#defaults-model').selectOption('alpha-2');assert(await page.locator('#defaults-reasoning').isDisabled());await page.locator('#turn-limit').fill('70');
 await page.locator('#save-connection').click();await page.locator('#test-result').filter({hasText:'Saved'}).waitFor();
 let s=await state();
 assert.deepEqual([s.config.scope,s.config.project_id,s.config.endpoint_id,s.config.model,s.config.reasoning,s.config.turn_limit],['project',pid,a.id,'alpha-2','off',70]);
 const ada=s.agents.find(x=>x.name==='Ada');
 assert.deepEqual([ada.endpoint_id,ada.model,ada.reasoning,ada.turn_limit],[b.id,'beta-1','medium',null],'the room model leaves a teammate’s own model alone');
 assert(s.agents.filter(x=>x.name!=='Ada').every(x=>!x.endpoint_id&&!x.model&&!x.reasoning&&x.turn_limit==null),'and gives nobody an override');
 assert.deepEqual(s.config.initial_defaults,installationBefore,'the installation defaults are not the room’s');
 await row('Theo').filter({hasText:'Alpha rig · alpha-2 · reasoning off · 70 turns'}).waitFor();
 assert.match(await row('Ada').innerText(),/Beta box \(renamed\) · beta-1 · reasoning medium · 70 turns/);
 assert.equal(await page.locator('#modal').evaluate(m=>m.open),true,'the dialog stays open');assert.equal(await isOpen(b.id),true);

 // 4. Override… opens Theo's profile; saving it comes back to Connections, folds as they were.
 await row('Theo').getByRole('button',{name:'Override…'}).click();await page.getByRole('heading',{name:'Theo’s profile'}).waitFor();
 await page.locator('#agent-endpoint').selectOption(b.id);await page.waitForFunction(()=>[...document.querySelector('#agent-model').options].some(o=>o.value==='beta-1'));await page.locator('#agent-model').selectOption('beta-1');
 await page.locator('#save-profile').click();await page.getByRole('heading',{name:'Connections',exact:true}).waitFor();
 await row('Theo').filter({hasText:/Own endpoint, model/i}).waitFor();
 assert.match(await row('Theo').innerText(),/Beta box \(renamed\) · beta-1 · reasoning medium · 70 turns/);
 assert.equal(await isOpen(b.id),true,'folds persist on the way back from a profile');assert.equal(await isOpen(a.id),false);
 assert.equal((await state()).config.model,'alpha-2','an agent override leaves the room model alone');
 await page.screenshot({path:'test-results/connections-room-model.png'});
 await page.keyboard.press('Escape');await page.waitForFunction(()=>!document.querySelector('#modal').open);
 await page.locator('#settings').click();await panel(b.id).waitFor();assert.deepEqual(await page.locator('#endpoint-list details').evaluateAll(ds=>ds.map(d=>d.open)),[false,false,false],'a new dialog starts folded');

 // 5. No project open: the defaults for new rooms, saved in the installation scope.
 const installation=await browser.newPage({viewport:{width:1440,height:1000}});installation.on('pageerror',e=>errors.push(e.message));installation.setDefaultTimeout(15000);installation.setDefaultNavigationTimeout(30000);
 await installation.route('**/api/state',async route=>{const response=await fetchState(route),data=await response.json();Object.assign(data,{project:null,projects:[],room_scenes:[],tasks:[],runs:[],events:[],attention:[],meetings:[],dms:[]});data.config={...data.config,...data.config.initial_defaults,scope:'installation',project_id:null};await route.fulfill({response,json:data})});
 let sent=null;await installation.route('**/api/settings',route=>{sent=route.request().postDataJSON();route.fulfill({json:{ok:true,result:{}}})});
 await installation.route('**/api/models',onlyMock);
 await installation.goto(base);await installation.locator('#settings').click();
 await installation.getByRole('heading',{name:'Default for new rooms'}).waitFor();
 assert.match(await installation.locator('#room-model').innerText(),/NO ROOM OPEN[\s\S]*A new room starts with this model\. Every teammate uses it unless their profile says otherwise\./);
 assert.equal(await installation.getByRole('heading',{name:'This room’s model'}).count(),0);
 assert.equal(await installation.locator('#room-agents').count(),0,'no teammate rows without a room');
 assert.match(await installation.locator('#endpoint-list summary').first().innerText(),/New-room default/i);
 await installation.locator('#defaults-endpoint').selectOption(a.id);await installation.waitForFunction(()=>[...document.querySelector('#defaults-model').options].some(o=>o.value==='alpha-1'));
 await installation.locator('#defaults-model').selectOption('alpha-1');
 assert.equal(await installation.locator('#save-connection').innerText(),'Save default for new rooms');
 await installation.locator('#save-connection').click();await installation.locator('#test-result').filter({hasText:'Saved as the default for new rooms.'}).waitFor();
 assert.deepEqual(sent,{project_id:'__installation__',endpoint_id:a.id,model:'alpha-1',reasoning:'low',turn_limit:50});
 assert.deepEqual(errors,[]);
 console.log('PASS Connections: endpoints folded by default and an open panel survives polls, a Refresh and a profile visit; teammate rows show their routing and overrides; the room model saves to the project and no override; Override… opens the profile; no project open: default for new rooms in the installation scope');
}finally{await browser?.close();server.kill();provider.close();}
