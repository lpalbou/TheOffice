import {openOffice,useDock} from './office-views.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {fetchState} from './light-routes.mjs';
const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((r,j)=>{fixture.stdout.once('data',b=>r(Number(b.toString())));fixture.once('exit',()=>j(Error('Fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>window.__officeSpatialTest={});
 const post=async(route,data)=>{const r=await page.request.post(base+'/api/'+route,{data});const body=await r.json();assert(body.ok,JSON.stringify(body));return body.result;};
 // A room's team is its five teammates, with the customer's delegate in a room that has her.
 await page.goto(base);await page.waitForFunction(()=>window.__officeSpatialTest.figures?.size>=5);await useDock(page,'#home-view');await page.waitForTimeout(1800);
 const seated=await page.evaluate(()=>[...window.__officeSpatialTest.figures.values()].map(f=>{
  const rig=f.g.userData.motionRig,origin=window.__officeSpatialTest.activeRoom.position;
  f.g.updateWorldMatrix(true,true);
  return {name:f.data.name,seat:rig.seat,hips:rig.legs.map(l=>l.hip.getWorldPosition(l.hip.position.clone()).y-origin.y),feet:rig.legs.map(l=>l.foot.getWorldPosition(l.foot.position.clone()).y-origin.y-.065)};
 }));
 for(const f of seated){assert(f.seat>.95,JSON.stringify(f));for(const foot of f.feet)assert(foot>-.08&&foot<.12,JSON.stringify(f));}
 const motion=await page.evaluate(async()=>{
  const THREE=await import('three'),{installAgentRig,poseAgent}=await import('/static/agent-motion.js');
  const make=name=>{const g=new THREE.Group();for(const x of [-.34,.34]){const arm=new THREE.Group();arm.position.set(x,1.16,0);arm.userData.arm=x;g.add(arm);}const material=new THREE.MeshStandardMaterial();installAgentRig(g,{cloth:material,skin:material,pants:material,shoes:material,name});return {g,data:{name,home:[0,0],target:null,busy:false}};};
  const a=make('A'),b=make('B');
  for(let step=0;step<90;step++)for(const f of [a,b]){f.g.position.z=step*.03;poseAgent(f,{walking:true,now:step*1000/60,dt:1/60,reduced:false,dark:false});}
  const gait=[a,b].map(f=>f.g.userData.motionRig.legs.map(l=>[l.hip.rotation.x,l.knee.rotation.x]));
  poseAgent(a,{off:{seated:true},walking:false,now:2000,dt:1/60,reduced:false,dark:false});
  const transition=a.g.userData.motionRig.seat;
  for(let i=0;i<120;i++)poseAgent(a,{off:{seated:true},walking:false,now:2000+i*1000/60,dt:1/60,reduced:false,dark:false,attention:true});
  a.g.updateMatrixWorld(true);const rig=a.g.userData.motionRig;
  return {gait,transition,hip:rig.legs[0].hip.getWorldPosition(new THREE.Vector3()).y,feet:rig.legs.map(l=>l.foot.getWorldPosition(new THREE.Vector3()).y-.065),wave:a.g.children.find(o=>o.userData.arm>0).rotation.z};
 });
 assert.deepEqual(motion.gait[0],motion.gait[1],'agents share the same distance-driven gait');
 assert(motion.transition>0&&motion.transition<1,'sitting is a transition');
 assert(Math.abs(motion.hip-.69)<.02,JSON.stringify(motion));
 assert(motion.feet.every(y=>y>=-.02&&y<.04),JSON.stringify(motion));
 assert(motion.wave>1.5&&motion.wave<2.2,'pending hand stays raised with a bent elbow while seated');
 const couch=await page.evaluate(async()=>{const THREE=await import('three'),t=window.__officeSpatialTest,point=new THREE.Vector3(9.8,.45,1.1).add(t.activeRoom.position).project(t.camera.camera),r=document.querySelector('canvas').getBoundingClientRect();return {x:r.left+(point.x+1)*r.width/2,y:r.top+(1-point.y)*r.height/2};});
 await page.mouse.click(couch.x,couch.y);await page.locator('#couch-seat-view').waitFor();await page.waitForTimeout(1100);
 const eye=await page.evaluate(()=>window.__officeSpatialTest.camera.camera.position.clone().sub(window.__officeSpatialTest.activeRoom.position).toArray());
 assert(Math.abs(eye[0]-9.55)<.05&&Math.abs(eye[1]-1.55)<.05,JSON.stringify(eye));
 await page.mouse.move(500,400);await page.mouse.down();await page.mouse.move(620,440,{steps:8});await page.mouse.up();
 const after=await page.evaluate(()=>window.__officeSpatialTest.camera.camera.position.clone().sub(window.__officeSpatialTest.activeRoom.position).toArray());
 assert(Math.hypot(...after.map((x,i)=>x-eye[i]))<.01,'looking around must keep the eye on the couch');
 await page.screenshot({path:'/tmp/office-couch-view.png'});
 await page.getByRole('button',{name:'Stand up',exact:true}).click();
 for(let i=0;i<15;i++)await post('project',{title:'Studio '+i+' long project name',brief:'Office navigation fixture',defer_kickoff:true});
 await page.reload();await openOffice(page);await page.waitForTimeout(2000);
 assert.equal(await page.locator('#office-floor option').count(),2);
 assert.equal(await page.evaluate(()=>window.__officeSpatialTest.camera.controls.enableRotate),true);
 const beforeRotate=await page.evaluate(()=>window.__officeSpatialTest.camera.camera.position.toArray());
 await page.mouse.move(600,450);await page.mouse.down();await page.mouse.move(750,450,{steps:10});await page.mouse.up();await page.waitForTimeout(500);
 assert.notDeepEqual(await page.evaluate(()=>window.__officeSpatialTest.camera.camera.position.toArray()),beforeRotate,'floor view rotates');
 assert.equal(await page.locator('.room-label:visible').count(),7,'selected room is on the second floor');
 assert.match(await page.locator('#office-reception').innerText(),/✋/);
 assert.match(await page.locator('#office-floor option').first().innerText(),/✋/);
 await page.locator('#office-floor').selectOption('floor-1');await page.waitForTimeout(1500);
 assert.equal(await page.locator('.room-label:visible').count(),9);
 const camera=await page.evaluate(()=>{const {camera,controls}=window.__officeSpatialTest.camera;return {distance:camera.position.distanceTo(controls.target),max:controls.maxDistance};});
 await page.mouse.move(600,500);await page.mouse.wheel(0,5000);await page.waitForTimeout(1400);
 assert((await page.evaluate(()=>window.__officeSpatialTest.camera.camera.position.distanceTo(window.__officeSpatialTest.camera.controls.target)))<=camera.max+.1);
 for(const size of [{width:1440,height:1000},{width:1162,height:1096}]){
  await page.setViewportSize(size);await openOffice(page);await page.waitForTimeout(1500);
  const boxes=await page.locator('.room-label:visible').evaluateAll(es=>es.map(e=>e.getBoundingClientRect().toJSON()));
  assert.equal(boxes.length,9);
  for(let i=0;i<boxes.length;i++){const a=boxes[i];assert(a.x>=0&&a.right<=size.width&&a.y>=0&&a.bottom<=size.height,JSON.stringify(a));for(const b of boxes.slice(i+1))assert(a.right<=b.x||b.right<=a.x||a.bottom<=b.y||b.bottom<=a.y);}
  await page.screenshot({path:`/tmp/office-building-${size.width}.png`});
 }
 const reception=await page.evaluate(async()=>{const THREE=await import('three'),t=window.__officeSpatialTest,p=new THREE.Vector3(90,1.2,1).add(t.officeBuilding.group.position).project(t.camera.camera),r=document.querySelector('canvas').getBoundingClientRect();return {x:r.left+(p.x+1)*r.width/2,y:r.top+(1-p.y)*r.height/2};});
 await page.mouse.click(reception.x,reception.y);await page.waitForTimeout(1300);assert.equal(await page.locator('#office-place-view').count(),0);await page.screenshot({path:'/tmp/office-reception-3d.png'});const clerk=await page.evaluate(async()=>{const THREE=await import('three'),t=window.__officeSpatialTest,p=t.officeBuilding.clerk.localToWorld(new THREE.Vector3(0,1.9,.2)).project(t.camera.camera),r=document.querySelector('canvas').getBoundingClientRect();return {x:r.left+(p.x+1)*r.width/2,y:r.top+(1-p.y)*r.height/2};});await page.mouse.click(clerk.x,clerk.y);await page.locator('#concierge-directory').click();await page.getByRole('heading',{name:'Project directory',exact:true}).waitFor();await page.locator('#reception-query').fill('Which projects are paused?');await page.getByText('0 projects',{exact:true}).waitFor();
 await page.locator('#reception-query').fill('Studio 10');await page.locator('.directory-room').filter({hasText:'Studio 10 long project name'}).waitFor();await page.screenshot({path:'/tmp/office-reception.png'});
 await page.getByRole('button',{name:'Close dialog',exact:true}).click();
 await page.locator('#office-archive').click();await page.locator('#office-archive-open').click();await page.locator('#archive-lesson').waitFor();assert.equal(await page.locator('#modal .attachment-tray').count(),0,'archive notes do not upload into the currently selected room');const pid=await page.locator('#archive-project').inputValue();
 await page.locator('#archive-lesson').fill('Keep endpoint capabilities next to the endpoint configuration.');
 await page.locator('#archive-save-lesson').click();await page.getByText('Keep endpoint capabilities next to the endpoint configuration.',{exact:true}).waitFor();await page.screenshot({path:'/tmp/office-archive.png'});
 await page.reload();await openOffice(page);await page.locator('#office-archive').click();await page.locator('#office-archive-open').click();await page.locator('#archive-project').selectOption(pid);
 await page.getByText('Keep endpoint capabilities next to the endpoint configuration.',{exact:true}).waitFor();
 await page.getByRole('button',{name:'Close dialog',exact:true}).click();
 await page.locator('#office-organize').click();await page.locator('[data-floor="floor-1"] [name=name]').fill('Engineering');await page.locator('[data-floor="floor-1"] [name=specialty]').fill('Product delivery');
 await page.locator('[data-floor="floor-1"] button').click();await page.locator('[data-floor="floor-1"] [role=status]').getByText('Saved',{exact:true}).waitFor();
 await page.getByRole('button',{name:'Close dialog',exact:true}).click();
 await page.locator('#room-settings').click();await page.locator('#room-floor').selectOption('floor-1');
 // Floor one is full: moves fail clearly without silently replacing another room.
 await page.locator('#save-room-theme').click();await page.locator('#room-save-status').filter({hasText:'nine room addresses'}).waitFor();
 await page.getByRole('button',{name:'Close dialog',exact:true}).click();
 await page.locator('#office-organize').click();await page.locator('#add-office-floor [name=name]').fill('Research');
 await page.locator('#add-office-floor button').click();await page.locator('#add-office-floor [role=status]').getByText('Saved',{exact:true}).waitFor();
 await page.getByRole('button',{name:'Close dialog',exact:true}).click();
 await page.locator('#room-settings').click();await page.locator('#room-floor').selectOption('floor-3');await page.locator('#save-room-theme').click();
 await page.locator('#room-save-status').getByText('Room settings saved.',{exact:true}).waitFor();
 await page.getByRole('button',{name:'Close dialog',exact:true}).click();await page.locator('#office-floor').selectOption('floor-3');await page.waitForTimeout(1500);
 assert.equal(await page.locator('.room-label:visible').count(),1);
 assert.equal(await page.evaluate(()=>window.__officeSpatialTest.activeRoom.position.y),24);
 const only=page.locator('.room-label:visible');await only.click();await page.waitForTimeout(1400);
 assert.equal(await page.locator('#rooms-overview').getAttribute('aria-pressed'),'false');
 assert(Math.abs(await page.evaluate(()=>window.__officeSpatialTest.camera.controls.target.y)-24)<.1);
 assert.deepEqual(errors,[]);console.log('PASS stable floors, nine-room overview and zoom limit, reception search, archive persistence, seating contact and fixed-eye couch view');
}finally{await browser?.close();fixture.kill()}
