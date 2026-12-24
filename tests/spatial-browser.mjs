import {useDock} from './office-views.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const pose=p=>p.evaluate(()=>{const {camera,controls}=window.__officeSpatialTest.camera;return {position:camera.position.toArray(),target:controls.target.toArray(),distance:camera.position.distanceTo(controls.target)}});
const delta=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
// A projected screen must stay attached to its 3D surface while the camera moves. On every animation frame (after the
// office's own frame), compare the DOM screen's top-left corner with the projection of the surface's top-left corner
// through the camera that rendered that frame. `corner` is in the surface mesh's own coordinates: the workstation
// screen sits 14 mm in front of the monitor glass, the prototype screen on the tablet face.
const trackScreen=(p,{selector,mesh,corner})=>p.evaluate(async({selector,mesh,corner})=>{
 const THREE=await import('/static/vendor/three.module.js'),{camera}=window.__officeSpatialTest.camera,world=document.getElementById('world');
 const face=window.__officeSpatialTest.activeRoom.children.find(o=>o.isMesh&&o.geometry.type==='PlaneGeometry'&&Object.entries(mesh).every(([k,v])=>o.userData[k]===v));
 if(!face)throw Error('No surface mesh matches '+JSON.stringify(mesh));
 const samples=window.__screenTrack=[];let previous=null;
 const tick=()=>{if(!window.__screenTrack)return;const el=document.querySelector(selector),pose=camera.matrixWorld.toArray();
  if(el&&el.style.transform&&getComputedStyle(el).visibility==='visible'){
   const dom=new DOMMatrix(getComputedStyle(el).transform).transformPoint(new DOMPoint(0,0)),v=face.localToWorld(new THREE.Vector3(...corner)).project(camera);
   const x=(v.x+1)/2*world.clientWidth,y=(1-v.y)/2*world.clientHeight;
   samples.push({error:Math.hypot(el.offsetLeft+dom.x-x,el.offsetTop+dom.y-y),moving:!!previous&&pose.some((n,i)=>Math.abs(n-previous[i])>1e-6)});}
  previous=pose;requestAnimationFrame(tick);};
 requestAnimationFrame(tick);
},{selector,mesh,corner});
const trackedScreen=async p=>{const samples=await p.evaluate(()=>{const s=window.__screenTrack;window.__screenTrack=null;return s;}),moving=samples.filter(s=>s.moving);return {frames:samples.length,moving:moving.length,worst:Math.max(0,...moving.map(s=>s.error))};};
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try {
 const port=await new Promise(r=>server.stdout.once('data',b=>r(Number(b.toString()))));
 browser=await chromium.launch({channel:'chrome',headless:true});
 for(const viewport of [{width:1440,height:900},{width:900,height:700}]){
  const p=await browser.newPage({viewport});const errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.addInitScript(()=>{window.__officeSpatialTest={};});await p.goto(`http://127.0.0.1:${port}`);await p.locator('.agent-label:visible').first().waitFor();
  const arrival=await pose(p);await p.waitForTimeout(300);assert(delta(arrival.position,(await pose(p)).position)<.001,'First office view must not fly in');
  await p.locator('.agent-label').filter({hasText:'Ada'}).evaluate(e=>e.dispatchEvent(new MouseEvent('dblclick',{bubbles:true})));await p.waitForTimeout(1400);
  const followed=await pose(p);assert(Math.abs(followed.distance-Math.hypot(3.8,2.8,4.5))<.01,'Double-click close-up distance');
  await p.locator('.agent-label').filter({hasText:'Ada'}).evaluate(e=>e.click());await p.waitForTimeout(1500);
  const chatted=await pose(p);assert(Math.abs(chatted.distance-followed.distance)<.01,'Chat must use the same zoom as double-click');
  const geometry=await p.locator('#chat').evaluate(el=>{const c=el.getBoundingClientRect(),w=el.parentElement.getBoundingClientRect(),f=JSON.parse(el.dataset.figureBounds||'null');return {c:{left:c.left-w.left,right:c.right-w.left,top:c.top-w.top,bottom:c.bottom-w.top,width:c.width},world:{width:w.width,height:w.height},f,visibility:getComputedStyle(el).visibility}});
  console.log(viewport,geometry);assert.equal(geometry.visibility,'visible');assert(geometry.c.width>=Math.min(439,geometry.world.width-24));assert(geometry.c.left>=0&&geometry.c.right<=geometry.world.width&&geometry.c.top>=0&&geometry.c.bottom<=geometry.world.height);const {c,f}=geometry;assert(c.right<=f.left||c.left>=f.right||c.bottom<=f.top||c.top>=f.bottom,'chat overlaps figure bounds');
  await p.screenshot({path:`test-results/chat-closeup-${viewport.width}.png`});
  // Session button opens the monitor using the actual UI path. It finishes in under a second.
  await trackScreen(p,{selector:'#workstation-session',mesh:{workstation:'Ada'},corner:[-.46,.26,.014]});
  await p.locator('#visit-screen').click();await p.waitForTimeout(800);const monitor=await pose(p);
  const approach=await trackedScreen(p);console.log('monitor approach',approach);assert(approach.moving>=10,'The camera must move while the screen is sampled');assert(approach.worst<.5,`The workstation screen trails the monitor by ${approach.worst.toFixed(1)} px while the camera moves`);await p.waitForTimeout(250);assert(delta(monitor.position,(await pose(p)).position)<.002,'Monitor must settle within 800ms');assert(monitor.distance<2,'Monitor should be close enough to read');assert.equal(await p.evaluate(()=>window.__officeSpatialTest.figures.get('Ada').g.visible),false,'Foreground avatar must not obscure monitor');
  await useDock(p,'#home-view');await p.waitForTimeout(1150);assert.equal(await p.evaluate(()=>window.__officeSpatialTest.figures.get('Ada').g.visible),true,'Avatar restored on return to office');
  await p.locator('.agent-label').filter({hasText:'Linus'}).evaluate(e=>e.click());await p.waitForTimeout(550);const middle=await pose(p);await p.waitForTimeout(1000);const end=await pose(p);assert(delta(middle.position,end.position)>.05,'Agent movement must remain eased, not instantaneous');await p.waitForTimeout(150);assert(delta(end.position,(await pose(p)).position)<.002,'Agent transition must finish, without a slow tail');
  await trackScreen(p,{selector:'#table-preview',mesh:{tablePreview:true},corner:[-.6,.35,0]});await useDock(p,'#shared-table');await p.waitForTimeout(900);
  const table=await trackedScreen(p);console.log('prototype approach',table);assert(table.moving>=10,'The camera must move while the prototype screen is sampled');assert(table.worst<.5,`The prototype screen trails the tablet by ${table.worst.toFixed(1)} px while the camera moves`);
  await p.locator('#table-close').click();await p.waitForTimeout(1150);
  await p.evaluate(()=>window.applyRoomTheme('midnight'));assert.equal(await p.locator('#world').getAttribute('data-theme'),'midnight');assert.deepEqual(errors,[]);await p.close();
 }
 console.log('PASS immediate arrival, quick monitors, matching chat/follow zoom, nonoverlap, finite eased transitions, and screens attached to their monitor and tablet on every frame of a camera move');
}finally{await browser?.close();server.kill();}
