import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {fetchState} from './light-routes.mjs';

// Seated teammates keep their hands on their own keyboard, and a busy one types: fingertips stay over the keys,
// at keycap height, and move.
const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{fixture.stdout.once('data',b=>resolve(Number(b.toString())));fixture.once('exit',()=>reject(Error('Fixture exited')));});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 // Linus is at work for the whole test: he sits at his desk and types.
 await page.route('**/api/state*',async route=>{const response=await fetchState(route),json=await response.json();for(const a of json.agents)if(a.name==='Linus')Object.assign(a,{busy:true,run_kind:'task',activity:'Thinking'});await route.fulfill({response,json});});
 await page.addInitScript(()=>window.__officeSpatialTest={});await page.goto(`http://127.0.0.1:${port}`);
 // A room's team is its five teammates, with the customer's delegate in a room that has her.
 await page.waitForFunction(()=>window.__officeSpatialTest.figures?.size>=5);await page.waitForTimeout(1200);
 await page.locator('.room-label:visible').first().click();await page.waitForTimeout(2500);
 assert.equal(await page.evaluate(()=>window.__officeSpatialTest.roomsScene.overview),false,'the test must view the agents from inside their room');
 const measure=()=>page.evaluate(()=>{
  const t=window.__officeSpatialTest,room=t.activeRoom,THREE=t.camera.camera.position.constructor;
  const keyboards=[];room.traverse(o=>{const p=o.geometry?.parameters;if(o.isMesh&&o.geometry.type==='BoxGeometry'&&p.width===.65&&p.height===.025&&p.depth===.23)keyboards.push(o);});
  return [...t.figures.values()].map(f=>{const a=f.data,rig=f.g.userData.motionRig;
   const seated=Math.hypot(f.g.position.x-a.home[0],f.g.position.z-a.home[1])<.05&&rig.seat>.98&&!a.target&&!a.partner&&rig.attention<.01;
   const local=v=>{const p=room.worldToLocal(v.clone());return [p.x,p.y,p.z];};
   const tips=rig.arms.flatMap(arm=>arm.userData.joints.fingers.map(finger=>{const tip=finger.children[0];return local(finger.localToWorld(new THREE(0,-(tip.geometry.parameters.length+.024),0)));}));
   const near=keyboards.map(k=>({k,d:Math.hypot(k.position.x-a.station[0],k.position.z-a.station[1])})).sort((x,y)=>x.d-y.d)[0];
   const k=near.k.position;
   return {name:a.name,busy:!!a.busy,seated,tips,keyboard:{x:k.x,y:k.y,z:k.z,distance:near.d},keyboards:keyboards.length};
  });
 });
 // A teammate raising a hand for the customer is seated but not typing, so `seated` leaves them out.
 // Every desk keyboard sits within the teammate's reach, near the desk's front edge.
 let rows=await measure();assert.equal(rows[0].keyboards,rows.length,'one keyboard per desk');
 const seated=rows.filter(r=>r.seated);assert(seated.length>=3,`most teammates sit at their desks in the fixture: ${JSON.stringify(rows.map(r=>[r.name,r.seated]))}`);
 for(const r of seated){
  assert(r.keyboard.distance<.6,`${r.name}'s keyboard belongs to their desk: ${JSON.stringify(r.keyboard)}`);
  const top=r.keyboard.y+.0125;
  for(const [x,y,z] of r.tips){
   assert(Math.abs(x-r.keyboard.x)<=.325&&Math.abs(z-r.keyboard.z)<=.115,`${r.name}'s fingertip ${[x,y,z].map(v=>v.toFixed(3))} is over the keyboard at ${JSON.stringify(r.keyboard)}`);
   assert(y>=top-.01&&y<=top+.06,`${r.name}'s fingertip height ${y.toFixed(3)} is on the keys (top ${top.toFixed(3)})`);
  }
 }
 // A busy teammate's fingers tap the keys.
 const name='Linus';assert(seated.some(r=>r.name===name&&r.busy),`busy Linus sits at his desk: ${JSON.stringify(rows.map(r=>[r.name,r.seated,r.busy]))}`);
 const heights=[];for(let i=0;i<12;i++){await page.waitForTimeout(70);const r=(await measure()).find(r=>r.name===name);assert(r.busy,'the teammate stays busy while sampled');heights.push(r.tips.map(t=>t[1]));}
 const travel=heights[0].map((_,i)=>Math.max(...heights.map(h=>h[i]))-Math.min(...heights.map(h=>h[i])));
 assert(travel.filter(d=>d>.008).length>=6,`${name}'s fingers move while typing: ${JSON.stringify(travel.map(d=>d.toFixed(3)))}`);
 await page.evaluate(name=>{const THREE=window.__officeSpatialTest.camera.camera.position.constructor,t=window.__officeSpatialTest,f=t.figures.get(name),base=f.data.station[1]<0?Math.PI:0,angle=base+Math.PI*.72,p=f.g.position.clone();p.y=0;const eye=p.clone().add(new THREE(Math.sin(angle)*2.2,2.2,Math.cos(angle)*2.2)),target=p.clone().add(new THREE(Math.sin(base)*.5,1.05,Math.cos(base)*.5));t.activeRoom.localToWorld(eye);t.activeRoom.localToWorld(target);t.camera.camera.position.copy(eye);t.camera.controls.target.copy(target);t.camera.camera.lookAt(target);},name);
 await page.waitForTimeout(400);await page.screenshot({path:process.env.TYPING_SCREENSHOT||'/tmp/office-desk-typing.png'});
 assert.deepEqual(errors,[]);console.log('PASS seated teammates rest their fingertips on their keyboards and busy ones type');
}finally{fixture.kill();await browser?.close();}
