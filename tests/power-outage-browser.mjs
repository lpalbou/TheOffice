import {openOffice,useDock} from './office-views.mjs';
// No power (tests/serve_fixture.py --power): the room goes dark only while the office reports its model endpoint
// unreachable (state.power.dark). The lights go down to a faint ambient, the screens switch off, speech bubbles hide and
// nobody walks; the backup unit's readout names the cause, the times and who waits; Restart probes the endpoint (still
// dark, then the lights flicker back on); Pick another endpoint opens Connections at this room's model; the dock and the
// status card (one line) brings the unit into view. Provider slowdowns and retries without power.dark change nothing, a room that
// loses its power fades out, and the other rooms in the overview keep their light.
import {fetchState} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py','--power'],{stdio:['ignore','pipe','inherit']});
let browser,page;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString().trim())));server.once('exit',c=>reject(Error('Fixture exited '+c)))});
 const base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});
 page=await browser.newPage({viewport:{width:1440,height:900}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.__officeSpatialTest={}});
 // Linus has something to say, Riley is walking (the server's walk) and Ada is due at the wall: none of it shows in the dark.
 const until=new Date(Date.now()+30*60*1000).toISOString();
 const room=s=>{for(const a of s.agents){if(a.name==='Linus')a.bubble='Checking the board before the next step.';if(a.name==='Riley'){a.state='walking';a.x=a.home[0]+1+Math.sin(Date.now()*.001)*.8;}if(a.name==='Ada')a.consulting={kind:'architecture',path:'docs/architecture.md',until};}return s};
 let edit=room;
 await page.route('**/api/state*',async route=>{const response=await fetchState(route);await route.fulfill({response,json:edit(await response.json())})});
 const probes=[];let probeDelay=0;
 await page.route('**/api/power',async route=>{probes.push(route.request().postDataJSON());await new Promise(r=>setTimeout(r,probeDelay));await route.continue()});
 const hook=()=>page.evaluate(()=>{const t=window.__officeSpatialTest,{ambient,sun,fill}=t.lights,faces=[];t.activeRoom.traverse(o=>{if(o.userData.workstation&&o.geometry?.type==='PlaneGeometry')faces.push(o.material)});
  const legs=[...t.figures.get('Riley').g.children].filter(o=>o.userData.leg).map(o=>Math.abs(o.rotation.x)),ada=t.figures.get('Ada');
  return {level:t.power.level,dark:t.power.dark,ambient:ambient.intensity,sun:sun.intensity,fill:fill.intensity,lamp:t.power.lamp.intensity,screens:faces.map(m=>m.emissiveIntensity),screenColor:Math.max(...faces.map(m=>Math.max(m.color.r,m.color.g,m.color.b))),legs:Math.max(...legs),stridePhase:t.figures.get('Riley').g.userData.motionRig.phase,ada:{x:ada.g.position.x,z:ada.g.position.z,serverX:ada.data.x,serverZ:ada.data.z}};});
 // The average brightness of the room's middle, read from the frame the office has just drawn.
 const luminance=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>{const src=document.querySelector('#canvas-host canvas'),c=document.createElement('canvas');c.width=240;c.height=150;const x=c.getContext('2d',{willReadFrequently:true});x.drawImage(src,src.width*.15,src.height*.3,src.width*.5,src.height*.5,0,0,240,150);const d=x.getImageData(0,0,240,150).data;let sum=0,n=0;for(let i=0;i<d.length;i+=4)if(d[i+3]===255){sum+=.2126*d[i]+.7152*d[i+1]+.0722*d[i+2];n++}resolve(n>2000?sum/n:-1)})));
 // power.level sampled on every frame for `ms`.
 const levels=ms=>page.evaluate(ms=>new Promise(resolve=>{const out=[],start=performance.now();const tick=()=>{out.push([performance.now()-start,window.__officeSpatialTest.power.level]);if(performance.now()-start<ms)requestAnimationFrame(tick);else resolve(out)};tick();}),ms);
 const pid=(await(await page.request.get(base+'/api/state')).json()).project.id;

 await page.goto(base);
 const panel=page.locator('.backup-panel');await panel.waitFor();await page.waitForTimeout(1500);
 // The room is dark: night rig, lamp on, screens off, nobody walks or speaks, Ada stays at her desk.
 let h=await hook();
 assert.equal(h.dark,true);assert.equal(h.level,0);assert(h.sun<.05&&h.ambient<1&&h.fill<.5,JSON.stringify(h));assert(h.lamp>5,'the emergency lamp is the light: '+h.lamp);
 assert.equal(h.screens.length,5);assert(h.screens.every(v=>v===0)&&h.screenColor===0,'monitors are off: '+JSON.stringify(h.screens)+' '+h.screenColor);
 await page.waitForTimeout(200);assert.equal((await hook()).stridePhase,h.stridePhase,'Riley’s stride does not advance in the dark (seated legs keep their bend)');
 assert(Math.hypot(h.ada.x-h.ada.serverX,h.ada.z-h.ada.serverZ)<.01,'Ada stays where the server has her: '+JSON.stringify(h.ada));
 assert.equal(await page.locator('.agent-card.has-message').count(),0,'no speech bubble in the dark');
 const dark=await luminance();assert(dark>=0,'the canvas could be read');
 // The backup unit's readout: the reason, the times and who waits for the inferencer.
 const readout=await panel.innerText();
 assert.match(readout,/BACKUP POWER/i);assert.match(readout,/192\.168\.1\.7:1234\/v1 \(TheForge\) cannot be reached: \[Errno 51\] Network is unreachable\./);
 assert.match(readout,/since \d{1,2}:\d{2}.*last probe \d{1,2}:\d{2}:\d{2}.*next probe in 40s/);
 assert.match(readout,/Theo, Ada, Linus, Mara and Riley/);
 // The status card says it in one line, without buttons of its own; the usual card steps aside.
 const card=page.locator('#power-status');assert(await card.isVisible());assert.equal((await card.innerText()).trim(),'No power: the AI inferencers are unavailable · see the backup unit');assert.equal(await page.locator('#project-activity').isVisible(),false);
 assert.equal(await card.locator('.bp-restart,.bp-pick,.bp-actions').count(),0,'the readout is the one place with the actions');
 // The dock's Power entry pulses and brings the unit into view, its Restart button ready.
 const entry=page.locator('#power-view');assert(await entry.isVisible());assert.equal(await entry.evaluate(e=>getComputedStyle(e).animationName),'power-pulse');
 await entry.click();await page.waitForFunction(()=>document.activeElement?.matches('.backup-panel .bp-restart'));
 const box=await panel.boundingBox();assert(box&&box.y>=0&&box.x>=0&&box.x+box.width<=1440,'the readout is in view: '+JSON.stringify(box));
 await page.screenshot({path:'test-results/power-outage-unit.png'});
 // The status card frames the unit too, its Restart button ready.
 await useDock(page,'#home-view');await page.waitForTimeout(1000);await card.locator('.ps-open').click();await page.waitForFunction(()=>document.activeElement?.matches('.backup-panel .bp-restart'));
 // A workstation shows a dead screen instead of the session.
 await useDock(page,'#home-view');await page.getByRole('button',{name:/Talk to Linus/}).click();await page.locator('#visit-screen').click();
 await page.locator('#workstation-session .power-screen').waitFor();assert.equal(await page.locator('#screen-body').isVisible(),false);assert.match(await page.locator('#workstation-session .power-screen').innerText(),/No power/i);
 assert.equal(await panel.isVisible(),false,'the readout belongs to the room view');
 await page.locator('#close-session').click();await panel.waitFor();
 // Pick another endpoint: Connections at this room's model, its provider focused, from the readout.
 for(const pick of [panel.locator('.bp-pick')]){await pick.click();await page.waitForFunction(()=>document.querySelector('#modal').open&&document.querySelector('#modal-title').textContent==='Connections'&&document.activeElement?.id==='defaults-endpoint');assert(await page.getByRole('heading',{name:'This room’s model'}).isVisible());await page.keyboard.press('Escape');await page.waitForFunction(()=>!document.querySelector('#modal').open);}
 // Restart probes this room's endpoint: Probing…, then still no power (the fixture's first probe).
 probeDelay=700;await panel.locator('.bp-restart').click();
 await page.waitForFunction(()=>{const b=document.querySelector('.backup-panel .bp-restart');return b.disabled&&b.textContent==='Probing…'});
 await page.waitForFunction(()=>/Still no power/.test(document.querySelector('.backup-panel .bp-result').textContent));
 assert.deepEqual(probes,[{project_id:pid,action:'probe'}]);
 await page.waitForTimeout(1000);h=await hook();assert.equal(h.level,0,'still dark');assert(await panel.isVisible());
 // The second probe finds the inferencer: the lights flicker back on over ~1.5 s, screens and bubbles return.
 probeDelay=0;const relight=levels(2200);await panel.locator('.bp-restart').click();const curve=await relight;
 assert.equal(probes.length,2);
 const lit=curve.find(([,l])=>l===1);
 assert(lit&&lit[0]>1200,'relit over ~1.5 s: '+JSON.stringify(lit));
 const rise=curve.findIndex(([,l])=>l>.4),dip=curve.findIndex(([,l],i)=>i>rise&&l<.2);
 assert(rise>=0&&dip>rise&&dip<curve.indexOf(lit),'a flicker before the lights stay on: '+JSON.stringify(curve.map(([t,l])=>[Math.round(t),+l.toFixed(2)])));
 await page.waitForTimeout(400);h=await hook();
 assert.equal(h.dark,false);assert.equal(h.level,1);assert(Math.abs(h.sun-3.1)<1e-6&&Math.abs(h.ambient-2)<1e-6&&Math.abs(h.fill-1.2)<1e-6,JSON.stringify(h));assert.equal(h.lamp,0);
 assert(h.screens.every(v=>Math.abs(v-.35)<1e-6)&&h.screenColor>.03,'monitors are back: '+JSON.stringify(h.screens));
 assert.equal(await panel.isVisible(),false);assert.equal(await card.isVisible(),false);assert.equal(await entry.isVisible(),false);assert(await page.locator('#project-activity').isVisible());
 await page.waitForFunction(()=>[...document.querySelectorAll('.agent-card.has-message')].some(c=>c.textContent.includes('Checking the board')));
 const bright=await luminance();assert(bright>dark*2,`the room is lit again: ${bright} vs ${dark} in the dark`);
 await page.waitForFunction(phase=>window.__officeSpatialTest.figures.get('Riley').g.userData.motionRig.phase>phase+.1,h.stridePhase);
 await page.waitForFunction(()=>{const f=window.__officeSpatialTest.figures.get('Ada');return f.g.position.x<f.data.x-.5},null,{timeout:8000});
 // Slowdowns are not outages: provider retries and capacity waits, with no power field or power.dark false, change nothing.
 for(const powerField of [undefined,{dark:false,since:null,reason:'',endpoint:{name:'TheForge',base_url:'http://192.168.1.7:1234/v1'},affected:[],probed_at:new Date().toISOString(),next_probe_in:60}]){
  edit=s=>{s=room(s);if(powerField)s.power=powerField;else delete s.power;for(const a of s.agents)if(a.name==='Linus'){a.busy=true;a.activity='Waiting for model capacity'}
   s.runs.push({id:'slow-1',agent:'Linus',kind:'task',status:'running',task_id:s.tasks[0].id,task_version:s.tasks[0].version,steps:3,activity:'Waiting for model capacity',capacity_wait:{holder:'Riley'},error:'Provider timed out after 90.0s; retrying (attempt 2 of 3)'});
   s.runs.push({id:'slow-2',agent:'Riley',kind:'review',status:'failed',task_id:s.tasks[1].id,steps:2,error:'Connection reset by peer; retried'});return s};
  await page.waitForTimeout(2000);h=await hook();
  assert.equal(h.dark,false);assert.equal(h.level,1);assert(Math.abs(h.sun-3.1)<1e-6,JSON.stringify(h));
  assert.equal(await panel.isVisible(),false);assert.equal(await card.isVisible(),false);assert.equal(await entry.isVisible(),false);assert(await page.locator('#project-activity').isVisible());
  assert.equal(await page.locator('#world.power-dark').count(),0);
 }
 await page.screenshot({path:'test-results/power-outage-relit.png'});
 // A room that loses its power fades out over ~1.2 s.
 edit=s=>{s=room(s);s.power={dark:true,since:new Date().toISOString(),reason:'The model service at http://192.168.1.7:1234/v1 (TheForge) cannot be reached: Connection refused.',endpoint:{name:'TheForge',base_url:'http://192.168.1.7:1234/v1'},affected:['Linus'],probed_at:new Date().toISOString(),next_probe_in:30};return s};
 await page.waitForFunction(()=>window.__officeSpatialTest.power.dark);const fade=await levels(1600);
 const off=fade.find(([,l])=>l===0);assert(off&&off[0]>900,'faded over ~1.2 s: '+JSON.stringify(off));
 assert(fade.every(([,l],i)=>!i||l<=fade[i-1][1]+1e-9),'the fade only goes down');
 assert.match(await panel.innerText(),/Connection refused/);assert.match(await panel.innerText(),/Waiting for the inferencer: Linus/);
 // Only this room goes dark: another room in the overview keeps its daylight (drawn with the day rig, the lamp off).
 const second=await(await page.request.post(base+'/api/project',{data:{title:'Second room',brief:'A separate room',defer_kickoff:true}})).json();assert(second.ok,JSON.stringify(second));
 await page.waitForFunction(()=>document.querySelector('#project-switch').textContent.includes('Second room')&&window.__officeSpatialTest.power.dark);
 await page.evaluate(()=>{const input=document.querySelector('.room-opacity-control input');input.value='100';input.dispatchEvent(new Event('input'))});
 await openOffice(page);await page.waitForTimeout(2000);
 const spots=await page.evaluate(()=>{const t=window.__officeSpatialTest,camera=t.camera.camera,r=document.querySelector('#canvas-host canvas').getBoundingClientRect(),floor=new t.activeRoom.position.constructor(2,0,-5.4);
  const at=g=>{const p=g.position.clone().add(floor).project(camera);return {x:(p.x+1)/2*r.width,y:(1-p.y)/2*r.height}};const other=[...t.roomsScene.rooms.values()].find(x=>x.g.visible);return {active:at(t.activeRoom),other:at(other.g)}});
 const patch=({x,y})=>page.evaluate(([x,y])=>new Promise(resolve=>requestAnimationFrame(()=>{const src=document.querySelector('#canvas-host canvas'),k=src.width/src.getBoundingClientRect().width,c=document.createElement('canvas');c.width=24;c.height=16;const g=c.getContext('2d',{willReadFrequently:true});g.drawImage(src,(x-12)*k,(y-8)*k,24*k,16*k,0,0,24,16);const d=g.getImageData(0,0,24,16).data;let s=0,n=0;for(let i=0;i<d.length;i+=4)if(d[i+3]>200){s+=.2126*d[i]+.7152*d[i+1]+.0722*d[i+2];n++}resolve(n>100?s/n:-1)})),[x,y]);
 const [activeFloor,otherFloor]=[await patch(spots.active),await patch(spots.other)];
 assert(activeFloor>=0&&otherFloor>activeFloor*2,`the other room stays lit: ${otherFloor} vs ${activeFloor} here (${JSON.stringify(spots)})`);
 await page.screenshot({path:'test-results/power-outage-rooms.png'});
 assert.deepEqual(errors,[]);
 console.log('PASS: the room goes dark only on power.dark (night rig, emergency lamp, screens off, no bubbles, nobody walks); the backup readout shows reason, times and affected teammates; the dock and status card reach it; Restart probes (Probing…, still dark, then a flickering relight); Pick another endpoint opens the model defaults; slowdowns and retries change nothing; losing power fades out; another room in the overview stays lit.');
}finally{await page?.unrouteAll({behavior:'ignoreErrors'});await browser?.close();server.kill()}
