import {spawn} from 'node:child_process';
import {chromium} from 'playwright';
import assert from 'node:assert/strict';

const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise(resolve=>fixture.stdout.once('data',b=>resolve(Number(b.toString())))),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const state=await(await page.request.get(base+'/api/state')).json();state.tasks=[];state.runs=[];state.events=[];
 state.attention=[{id:'wave',kind:'question',agent:'Theo',question_id:'wave'}];
 state.agents=state.agents.map(a=>({...a,busy:false,target:null,bubble:'',partner:null,consulting:null,state:'idle'}));
 await page.route('**/api/state',r=>r.fulfill({contentType:'application/json',body:JSON.stringify(state)}));
 await page.addInitScript(()=>window.__officeSpatialTest={});
 // A room's team is its five teammates, with the customer's delegate in a room that has her.
 await page.goto(base);await page.waitForFunction(()=>window.__officeSpatialTest.figures?.size>=5);
 const geometry=await page.evaluate(async()=>{
  const THREE=await import('three'),{createAgentAvatar,poseAgent}=await import('/static/agent-motion.js');
  const g=createAgentAvatar({name:'Theo'}),f={g,data:{home:[5,5],target:null,busy:false}},rig=g.userData.motionRig;
  const arm=rig.arms.find(a=>a.userData.arm>0),{elbow,wrist,fingers}=arm.userData.joints;
  const pose=(attention,now,reduced=false)=>poseAgent(f,{walking:false,attention,now,dt:1/60,reduced,dark:false});
  pose(true,0);const first=arm.rotation.z;
  const samples=[];
  for(let i=1;i<=220;i++){
   pose(true,i*1000/60);g.updateMatrixWorld(true);
   if(i>60){const p=g.worldToLocal(wrist.getWorldPosition(new THREE.Vector3()));samples.push({x:p.x,y:p.y,wrist:wrist.rotation.z});}
  }
  const raised={elbow:elbow.rotation.z,scale:arm.scale.y,fingers:fingers.length};
  pose(true,4000,true);const still=wrist.quaternion.toArray();pose(true,5000,true);
  const reducedStable=still.every((v,i)=>v===wrist.quaternion.toArray()[i]);
  for(let i=0;i<120;i++)pose(false,6000+i*1000/60);
  return {first,samples,raised,reducedStable,lowered:arm.rotation.z};
 });
 assert(geometry.first<.5,'raising starts smoothly rather than snapping overhead');
 assert(geometry.samples.every(p=>p.x>.5&&p.y>1.85),'hand stays outside the head and above the shoulder');
 assert(geometry.raised.elbow>.8&&geometry.raised.elbow<1.3,'wave uses a comfortably bent elbow');
 assert.equal(geometry.raised.scale,1,'arm length stays anatomical');assert.equal(geometry.raised.fingers,4);
 assert(Math.max(...geometry.samples.map(p=>p.wrist))-Math.min(...geometry.samples.map(p=>p.wrist))>.4,'wrist leads the gesture');
 assert(geometry.reducedStable,'reduced motion keeps a steady raised hand');assert(Math.abs(geometry.lowered+.14)<.01,'arm returns to rest');
 await page.waitForTimeout(1300);
 await page.evaluate(()=>{
  const t=window.__officeSpatialTest,f=t.figures.get('Theo'),p=f.g.getWorldPosition(f.g.position.clone());
  t.camera.controls.target.set(p.x,p.y+1.35,p.z);t.camera.camera.position.set(p.x+2.6,p.y+2.6,p.z+4);t.camera.controls.update();
 });
 await page.waitForTimeout(800);await page.screenshot({path:'/tmp/office-natural-wave.png'});
 state.attention=[];
 await page.waitForFunction(()=>{
  const f=window.__officeSpatialTest.figures.get('Theo');
  return f.g.userData.motionRig.attention<.01&&!f.label.classList.contains('needs-attention');
 });
 assert(await page.evaluate(()=>Math.abs(window.__officeSpatialTest.figures.get('Theo').g.userData.motionRig.arms.find(a=>a.userData.arm>0).rotation.z)<.2),'resolving attention lowers the actual office avatar’s arm');
 assert.deepEqual(errors,[]);console.log('PASS natural attention gesture: open palm, bent elbow, wrist movement, smooth transitions, head clearance and reduced motion');
}finally{await browser?.close();fixture.kill();}
