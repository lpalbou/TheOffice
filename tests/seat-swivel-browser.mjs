import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';

const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{fixture.stdout.once('data',b=>resolve(Number(b.toString())));fixture.once('exit',()=>reject(Error('Fixture exited')));});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>window.__officeSpatialTest={});await page.goto(`http://127.0.0.1:${port}`);
 // A room's team is its five teammates, with the customer's delegate in a room that has her.
 await page.waitForFunction(()=>window.__officeSpatialTest.figures?.size>=5);await page.waitForTimeout(1800);
 // Agents turn toward the viewer inside a room, not in the rooms overview: enter the room first.
 await page.locator('.room-label:visible').first().click();await page.waitForTimeout(1600);assert.equal(await page.evaluate(()=>window.__officeSpatialTest.roomsScene.overview),false,'the test must view the agents from inside their room');
 const names=await page.evaluate(()=>{const fs=[...window.__officeSpatialTest.figures.values()];return [fs.find(f=>f.data.station[1]<0).data.name,fs.find(f=>f.data.station[1]>0).data.name];});
 async function view(name,degrees){await page.evaluate(({name,degrees})=>{const THREE=window.__officeSpatialTest.camera.camera.position.constructor,t=window.__officeSpatialTest,f=t.figures.get(name),base=f.data.station[1]<0?Math.PI:0,angle=base+degrees*Math.PI/180,p=f.g.position.clone();p.y=0;const eye=p.clone().add(new THREE(Math.sin(angle)*8,4,Math.cos(angle)*8)),target=p.clone().add(new THREE(0,1,0));t.activeRoom.localToWorld(eye);t.activeRoom.localToWorld(target);t.camera.camera.position.copy(eye);t.camera.controls.target.copy(target);t.camera.camera.lookAt(target);t.camera.camera.updateMatrixWorld();},{name,degrees});await page.waitForTimeout(2100);}
 async function read(name){return page.evaluate(name=>{const t=window.__officeSpatialTest,f=t.figures.get(name),base=f.data.station[1]<0?Math.PI:0,c=t.activeRoom.worldToLocal(t.camera.camera.position.clone()),target=Math.atan2(c.x-f.g.position.x,c.z-f.g.position.z),diff=(a,b)=>Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));return {chair:f.chair.rotation.y,heading:f.g.rotation.y,armX:f.g.userData.motionRig.arms[0].rotation.x,seat:f.g.userData.motionRig.seat,error:diff(f.g.rotation.y,target),deskError:diff(f.g.rotation.y,base),chairError:diff(f.chair.rotation.y,f.g.rotation.y-base),chairRest:diff(f.chair.rotation.y,0)};},name);}
 async function hover(name,on){await page.evaluate(({name,on})=>{window.__officeSpatialTest.figures.get(name).hovered=on;},{name,on});}
 for(const name of names){
  await view(name,45);let x=await read(name);assert(x.seat>.95&&x.chairRest<.04&&x.deskError<.08,`${name} stays at desk within 60°: ${JSON.stringify(x)}`);
  await view(name,120);x=await read(name);assert(x.seat>.95&&x.chairRest<.04&&x.deskError<.08,`${name} ignores an unhovered viewer beyond 60°: ${JSON.stringify(x)}`);
  await hover(name,true);await view(name,120);x=await read(name);assert(x.error<.12&&x.chairError<.12&&Math.abs(x.armX)<.1,`${name} and chair face viewer beyond 60°: ${JSON.stringify(x)}`);
  if(name===names[0])await page.screenshot({path:'/tmp/office-seat-swivel.png'});
  await page.waitForTimeout(900);x=await read(name);assert(x.error<.12&&x.chairError<.12,`${name} remains facing without oscillation: ${JSON.stringify(x)}`);
  await view(name,-120);x=await read(name);assert(x.error<.12&&x.chairError<.12,`${name} swivels in the opposite direction: ${JSON.stringify(x)}`);
  await hover(name,false);await view(name,-120);x=await read(name);assert(x.chairRest<.08&&x.deskError<.12,`${name} and chair return to desk once unhovered: ${JSON.stringify(x)}`);
 }
 assert.deepEqual(errors,[]);console.log('PASS seated agents face their desks unless hovered, swivel with their chairs beyond 60° on hover, stay stable and return when unhovered');
}finally{fixture.kill();await browser?.close();}
