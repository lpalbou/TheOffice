import {openOffice} from './office-views.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const fixture=spawn('.venv/bin/python',['tests/serve_floor_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{fixture.stdout.once('data',b=>resolve(Number(b.toString())));fixture.once('exit',()=>reject(Error('Fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>window.__officeSpatialTest={});
 const post=async(route,data)=>{const response=await page.request.post(base+'/api/'+route,{data}),body=await response.json();assert(body.ok,JSON.stringify(body));return body.result;};
 let state=await(await page.request.get(base+'/api/state')).json();const original=state.projects.find(p=>p.room_number==='101'),archived=state.projects.find(p=>p.room_number==='202');
 await post('office-layout',{action:'edit-floor',floor_id:'floor-2',name:'Research',specialty:'Systems research',theme:'midnight'});
 await post('project',{id:archived.id,action:'close'});
 await page.goto(base);await page.waitForFunction(()=>window.officeLoaded);await openOffice(page);await page.locator('#office-floor').selectOption('floor-2');await page.waitForTimeout(1600);
 const vacant=()=>page.evaluate(()=>window.__officeSpatialTest.officeBuilding.group.children.filter(g=>g.userData.officeVacancy).map(g=>g.userData.officeVacancy.room_number));
 assert.equal((await vacant()).length,8);assert((await vacant()).includes('202'),'archived addresses are released');
 await page.screenshot({path:'/tmp/office-vacant-rooms.png'});
 async function clickRoom(slot){const point=await page.evaluate(async slot=>{const THREE=await import('three'),t=window.__officeSpatialTest,g=t.officeBuilding.group.children.find(g=>g.userData.officeVacancy?.room_slot===slot);assertNotNull(g);const p=g.localToWorld(new THREE.Vector3(0,.3,-1.2)).project(t.camera.camera),r=t.renderer.domElement.getBoundingClientRect();return{x:r.left+(p.x+1)*r.width/2,y:r.top+(1-p.y)*r.height/2};function assertNotNull(v){if(!v)throw Error('Vacant room not present')}},slot);await page.mouse.move(point.x,point.y);await page.waitForTimeout(350);assert.match(await page.locator('#canvas-host canvas').getAttribute('title'),/Commission room/);await page.mouse.click(point.x,point.y);}
 await clickRoom(8);await page.getByRole('heading',{name:'Commission room 209',exact:true}).waitFor();
 assert.equal(await page.locator('#project-address').inputValue(),'floor-2:8');assert.match(await page.locator('#initial-model-status').innerText(),/240k \(240,000 tokens\)/);assert.match(await page.locator('#commission-floor-hint').innerText(),/should relate to Systems research/);
 assert.equal(await page.locator('#project-address option[value="floor-2:1"]').count(),1,'archived rooms can be commissioned');await page.screenshot({path:'/tmp/office-commission-form.png'});
 assert.equal(await page.locator('#initial-network').getAttribute('aria-checked'),'false');
 await page.locator('#initial-network').click();assert.equal(await page.locator('#initial-network').innerText(),'ON');assert.match(await page.locator('#initial-network-detail').innerText(),/LAN and the internet/);await page.waitForTimeout(200);await page.screenshot({path:'/tmp/office-network-creation.png'});
 let submitted;
 await page.route('**/api/project',async route=>{const data=route.request().postDataJSON();if(data.title)submitted=data;await route.continue()});
 await page.locator('#project-title').fill('Research notebook');await page.locator('#project-brief').fill('Build a research notebook for systems experiments.');await page.locator('#create-project').click();
 await page.waitForFunction(()=>document.querySelector('#project-switch')?.textContent.includes('Research notebook'));
 state=await(await page.request.get(base+'/api/state')).json();const created=state.projects.find(p=>p.title==='Research notebook');
 assert(created);assert.equal(created.program_network_enabled,true);assert.equal(submitted.program_network_enabled,true);assert.equal(created.room_number,'209');assert.equal(created.floor_id,'floor-2');assert.equal(created.theme,'midnight');assert.equal(submitted.room_slot,8);assert.equal(submitted.floor_id,'floor-2');
 assert.equal(state.projects.find(p=>p.id===original.id).room_number,'101');
 // A competing assignment while the form is open must preserve the draft and report the collision.
 await openOffice(page);await page.waitForTimeout(1500);await clickRoom(2);
 await page.locator('#project-title').fill('Keep this draft');await page.locator('#project-brief').fill('A separate systems research project.');
 await post('project',{title:'Competing tenant',brief:'Claims the room before the draft is submitted',defer_kickoff:true,floor_id:'floor-2',room_slot:2});
 await page.locator('#create-project').click();await page.locator('#creation-status').filter({hasText:'already assigned'}).waitFor();
 assert.equal(await page.locator('#project-title').inputValue(),'Keep this draft');assert.equal(await page.locator('#create-project').isDisabled(),false);
 state=await(await page.request.get(base+'/api/state')).json();assert(!state.projects.some(p=>p.title==='Keep this draft'));
 await page.getByRole('button',{name:'Close dialog',exact:true}).click();
 await page.setViewportSize({width:400,height:844});await openOffice(page);await page.waitForTimeout(1500);await page.screenshot({path:'/tmp/office-vacant-rooms-400.png'});
 assert.deepEqual(errors,[]);console.log('PASS vacant studio rendering, exact-address commissioning, floor-specialty reminder, inherited theme, released archived studios, explicit creation network toggle and collision draft preservation');
}finally{fixture.kill();await browser?.close()}
