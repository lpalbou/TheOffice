import {useDock} from './office-views.mjs';
// Time off and the celebration (static/off-time.js, static/celebration.js), on the browser fixture:
// props       each theme's game (a ping-pong table, a table football or a dartboard) is built where its data says, off
//             every walking route and out of every camera framing's sightlines; the off-time routes go around it.
// paused      (--paused-here) within a few seconds at least two teammates leave their desks for the couch or the game, with
//             the matching name-card label, seated on the couch and playing at the game (its ball in play); Theo, who
//             waits for the customer, stays at his desk; the status card says the room is paused; a server walk and a
//             run each take a teammate out of their scene at once; after the resume everybody is back at their desk.
//             Paused again, forge's dartboard and midnight's table football are played.
// delivered   (--delivered, no celebration) no confetti, the banner on the board, the accepted build on the tablet,
//             the status card, and the team on time off.
// celebration (--celebration) no party while a dialog covers the room, then the chime once, confetti for a bounded
//             time, the team gathered around the table, the accepted build on the tablet, the banner, then time off; a
//             reload does not replay it.
// idle        in a working room, a teammate idle for longer than the threshold (shortened here) drifts to a scene while
//             another works, and comes back to their desk; nobody drifts while nobody works.
// game        (--paused-here) the game view: hovering the game shows the pointer and its title ("Ping-pong table",
//             "Dartboard", "Table football") once the pointer has rested 250 ms, not before; a click on it brings the
//             camera close to the game with the table (or the board) and every player's place in view, the help line says
//             "Watching the game" (or "Nobody is playing right now" while nobody plays), the ball or the darts keep
//             moving, a double-click on the game stays, and a double-click outside goes back to the room; in the room a
//             double-click on the game opens the game view. In atelier (nobody playing, then two players), forge and
//             midnight.
// OFF_TIME_ONLY=paused,idle runs some of them; screenshots go to OFF_TIME_SHOTS (default test-results).
import {fetchState} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {THEME_NAMES,ROOM_THEMES,GAMES} from '../src/theoffice/static/room-themes.js';
import {crosses,walkingRoutes,captureFramings,decorSightlines} from './room-geometry.mjs';

const shots=process.env.OFF_TIME_SHOTS||'test-results';mkdirSync(shots,{recursive:true});
const only=new Set((process.env.OFF_TIME_ONLY||'props,paused,delivered,celebration,idle,game').split(','));
const LABELS={couch:'On the couch','ping-pong':'Playing ping-pong','table-football':'Playing table football',dartboard:'Playing darts',chat:'Taking a break',stretch:'Taking a break',celebrate:'Celebrating'};
const OFF=new Set(['couch','ping-pong','table-football','dartboard']);
let browser;

async function fixture(flags=[]){
 const server=spawn('.venv/bin/python',['tests/serve_fixture.py',...flags],{stdio:['ignore','pipe','inherit']});
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')));});
 return {server,base:`http://127.0.0.1:${port}`};
}
async function open(base,{offTime={},celebration={}}={}){
 const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(([offTime,celebration])=>{window.__officeSpatialTest={offTimeOptions:offTime,celebrationOptions:celebration};},[{seed:7,...offTime},celebration]);
 await page.goto(base);await page.locator('.agent-label:visible').first().waitFor();page.errors=errors;
 page.state=async()=>(await page.request.get(base+'/api/state')).json();
 page.setTheme=async name=>{const pid=(await page.state()).project.id,r=await(await page.request.post(base+'/api/settings',{data:{project_id:pid,theme:name}})).json();assert(r.ok,JSON.stringify(r));await page.waitForFunction(n=>window.__officeSpatialTest.theme?.name===n,name);};
 return page;
}
// What each teammate is doing: their scene (off-time.js), where their figure stands, their home, and their name card.
const team=page=>page.evaluate(()=>{const t=window.__officeSpatialTest,report=t.offTime.report();return [...t.figures.values()].map(f=>{const a=f.data,r=report[a.name]||null,small=f.label.querySelector('small'),rig=f.g.userData.motionRig;f.g.updateWorldMatrix(true,true);
 return {name:a.name,scene:r,x:f.g.position.x,y:f.g.position.y,z:f.g.position.z,rotation:f.g.rotation.y,server:[a.x,a.z],home:a.home,label:small?.textContent||'',offTime:f.label.dataset.offTime||'',legs:f.g.children.filter(o=>o.userData.leg).map(o=>o.rotation.x),seat:rig?.seat,hip:rig?.legs[0].hip.getWorldPosition(rig.legs[0].hip.position.clone()).y-t.activeRoom.position.y,feet:rig?.legs.map(l=>l.foot.getWorldPosition(l.foot.position.clone()).y-t.activeRoom.position.y-.065)};});});
const away=m=>Math.hypot(m.x-m.home[0],m.z-m.home[1]);
const atSpot=m=>m.scene?.spot&&Math.hypot(m.x-m.scene.spot.x,m.z-m.scene.spot.z)<.15;
// In place long enough to have turned to face the scene (figures turn at about two radians a second).
const settled=m=>m.scene?.phase==='at'&&m.scene.atFor>1600&&atSpot(m);
async function until(page,check,{timeout=10000,every=250,what='condition'}={}){
 const end=Date.now()+timeout;let last;for(;;){last=await check();if(last)return last;if(Date.now()>end)throw Error(`Timed out waiting for ${what}`);await page.waitForTimeout(every);}
}
// At least `count` teammates in place at the couch or the game, labelled for it; with `kinds`, each of those scenes in
// use. Who is in place first depends on the size of the team: in a room that has the customer's delegate the two
// players are, before anybody sits on the couch.
const offDesks=(page,count=2,kinds=[])=>until(page,async()=>{const t=await team(page),off=t.filter(m=>OFF.has(m.scene?.kind)&&settled(m));return off.length>=count&&kinds.every(k=>off.some(m=>m.scene.kind===k))&&{team:t,off};},{timeout:12000,what:`${count} teammates at the couch or the game`});
function assertScene(m){
 assert(away(m)>1.5,`${m.name} has left the desk (${away(m).toFixed(2)} m)`);assert(atSpot(m),`${m.name} stands at the ${m.scene.kind} spot`);
 assert(m.label.includes(LABELS[m.scene.kind]),`${m.name}'s card says ${LABELS[m.scene.kind]}: "${m.label}"`);assert.equal(m.offTime,m.scene.kind);
 if(m.scene.kind==='couch'){assert(Math.abs(m.hip-.69)<.04,`${m.name} sits on the couch (hip ${m.hip.toFixed(2)})`);assert(m.legs.every(r=>Math.abs(r+Math.PI/2)<.01),`${m.name}'s legs are bent`);}
 const turn=Math.atan2(Math.sin(m.scene.spot.heading-m.rotation),Math.cos(m.scene.spot.heading-m.rotation));assert(Math.abs(turn)<.35,`${m.name} faces the ${m.scene.kind} (${turn.toFixed(2)})`);
}
// The rendered colour around a room point in the current view.
const patch=(page,point)=>page.evaluate(async point=>{const THREE=await import('/static/vendor/three.module.js'),t=window.__officeSpatialTest,{camera}=t.camera;
 return await new Promise(resolve=>requestAnimationFrame(()=>{const src=document.querySelector('#canvas-host canvas'),rect=src.getBoundingClientRect(),k=src.width/rect.width,c=document.createElement('canvas');c.width=c.height=10;const x=c.getContext('2d',{willReadFrequently:true});
  const v=new THREE.Vector3(...point).add(t.activeRoom.position).project(camera),sx=(v.x+1)/2*rect.width,sy=(1-v.y)/2*rect.height;x.drawImage(src,(sx-5)*k,(sy-5)*k,10*k,10*k,0,0,10,10);const d=x.getImageData(0,0,10,10).data;let s=[0,0,0];for(let i=0;i<d.length;i+=4){s[0]+=d[i];s[1]+=d[i+1];s[2]+=d[i+2];}resolve(s.map(n=>n/(d.length/4)));}));},point);
// The game view (a click on the theme's game). A point on the canvas over the game itself (nothing in front of it, no
// name card over it), or over nothing a click or double-click acts on in the game view (no teammate, not the game).
const canvasPoint=(page,want)=>page.evaluate(async want=>{const THREE=await import('/static/vendor/three.module.js'),t=window.__officeSpatialTest,{camera}=t.camera,scene=t.activeRoom.parent,canvas=document.querySelector('#canvas-host canvas'),r=canvas.getBoundingClientRect(),ray=new THREE.Raycaster();scene.updateMatrixWorld(true);
 const shown=o=>{for(;o;o=o.parent)if(!o.visible)return false;return true},is=(o,key)=>{for(;o;o=o.parent)if(o.userData?.[key])return true;return false};
 const ndc=[];if(want==='game'){const g=t.theme.decor.game,box=new THREE.Box3().setFromObject(g);for(let i=1;i<8;i++)for(let j=1;j<8;j++)for(const k of [7,4,1]){const v=new THREE.Vector3(box.min.x+(box.max.x-box.min.x)*i/8,box.min.y+(box.max.y-box.min.y)*k/8,box.min.z+(box.max.z-box.min.z)*j/8).project(camera);ndc.push([v.x,v.y]);}}
 else for(let fy=.1;fy<.9;fy+=.05)for(const fx of [.05,.95,.1,.9,.2,.8,.5])ndc.push([fx*2-1,1-fy*2]);
 for(const [vx,vy] of ndc){if(Math.abs(vx)>.95||Math.abs(vy)>.95)continue;const x=r.left+(vx+1)*r.width/2,y=r.top+(1-vy)*r.height/2;if(document.elementFromPoint(x,y)!==canvas)continue;ray.setFromCamera(new THREE.Vector2(vx,vy),camera);const hit=ray.intersectObjects(scene.children,true).find(h=>shown(h.object));
  if(want==='game'?hit&&hit.object.userData.game:!hit||!is(hit.object,'agent')&&!is(hit.object,'game'))return {x,y};}
 return null;},want);
// Where the camera is against the game: its distance to the game's middle, and each of the game's points (the table's
// corners, or the board) and its players' places (feet and head) in normalized device coordinates.
const gameShot=page=>page.evaluate(async()=>{const THREE=await import('/static/vendor/three.module.js'),t=window.__officeSpatialTest,{camera,controls}=t.camera,room=t.activeRoom.position,g=t.offTime.game;camera.updateMatrixWorld();
 const at=(x,y,z)=>new THREE.Vector3(x,y,z).add(room),points=g.board?[at(...g.board)]:[[0,1],[0,3],[2,1],[2,3]].map(([i,j])=>at(g.rect[i],g.height,g.rect[j]));
 for(const p of g.players)points.push(at(p.x,.1,p.z),at(p.x,1.8,p.z));
 const middle=g.board?at((g.board[0]+g.players[0].x)/2,1,g.board[2]):at(g.center[0],g.height,g.center[1]);
 return {kind:g.kind,distance:camera.position.distanceTo(middle),ndc:points.map(p=>p.clone().project(camera).toArray()),help:document.querySelector('#view-help').textContent,
  ball:{visible:t.offTime.ball.visible,p:t.offTime.ball.position.toArray()},darts:t.offTime.darts.filter(d=>d.mesh.visible).map(d=>d.mesh.position.toArray())};});
async function watchTheGame(page,{kind,title,playing,shot,from=null,double=false}){
 // Hover intent: the title and the pointer come once the pointer has rested on the game, not on the way.
 // A dartboard is small from the room's view: look at the wall from inside the room first, as a zoom or an orbit would.
 if(from){await look(page,...from);await page.waitForTimeout(300);}
 const empty=await canvasPoint(page,'empty');assert(empty,'an empty point in the room');await page.mouse.move(empty.x,empty.y);await page.waitForTimeout(250);
 const on=await canvasPoint(page,'game');assert(on,`the ${kind} is in the room view`);await page.mouse.move(on.x,on.y);await page.waitForTimeout(40);
 const canvasTip=()=>page.evaluate(()=>{const c=document.querySelector('#canvas-host canvas');return {title:c.title,cursor:c.style.cursor};});
 assert.notEqual((await canvasTip()).title,title,'no title before the pointer rests');await page.waitForTimeout(260);
 assert.deepEqual(await canvasTip(),{title,cursor:'pointer'},`hovering the ${kind} shows its title and the pointer`);
 // A click: the camera comes close to the game and keeps all of it and its players in view.
 await page.mouse.click(on.x,on.y);await page.waitForTimeout(1400);let view=await gameShot(page);
 assert.equal(view.kind,kind);assert(view.distance<9,`the camera is close to the ${kind}: ${view.distance.toFixed(2)} m`);
 for(const v of view.ndc)assert(Math.abs(v[0])<=1&&Math.abs(v[1])<=1&&v[2]<1,`the ${kind} and its players are in view: ${JSON.stringify(view.ndc.map(v=>v.map(n=>+n.toFixed(2))))}`);
 if(playing)view=await until(page,async()=>{const v=await gameShot(page);return v.help.startsWith('Watching')&&v;},{timeout:6000,what:'the help line to say the game is on'});
 assert.equal(view.help,`${playing?'Watching the game':'Nobody is playing right now'} · Double-click outside to go back to the room`);
 // The game plays on while watched: the ball moves, or the darts fly and land.
 if(playing){const seen=[];for(let i=0;i<14;i++){seen.push(await gameShot(page));await page.waitForTimeout(170);}
  if(kind==='dartboard')assert(new Set(seen.map(v=>JSON.stringify(v.darts))).size>2,'the darts fly while watched');
  else{assert(seen.every(v=>v.ball.visible),'the ball is in play while watched');assert(Math.hypot(seen[0].ball.p[0]-seen[3].ball.p[0],seen[0].ball.p[1]-seen[3].ball.p[1],seen[0].ball.p[2]-seen[3].ball.p[2])>.05,'the ball moves while watched');}}
 else assert(!view.ball.visible&&!view.darts.length,'no game in play');
 if(shot)await page.screenshot({path:`${shots}/${shot}`});
 // A double-click on the game is that click (the view stays); outside, one step back to the room.
 const again=await canvasPoint(page,'game');assert(again,`the ${kind} is under the pointer in the game view`);await page.mouse.dblclick(again.x,again.y);await page.waitForTimeout(700);
 assert.match((await gameShot(page)).help,/^(Watching the game|Nobody is playing right now) · /,'a double-click on the game keeps the game view');
 const out=await canvasPoint(page,'empty');assert(out,'an empty point in the game view');await page.mouse.dblclick(out.x,out.y);await page.waitForTimeout(1500);
 const back=await gameShot(page);assert.match(back.help,/Double-click outside to go back to the office$/,'back in the room: '+back.help);assert(back.distance>20,`the camera is back at the room view (${back.distance.toFixed(1)} m from the game)`);
 // In the room, a double-click on the game is its click: the game view, not the office.
 if(double){const at=await canvasPoint(page,'game');assert(at,`the ${kind} in the room view again`);await page.mouse.dblclick(at.x,at.y);await page.waitForTimeout(1400);const v=await gameShot(page);
  assert(v.distance<9&&/^(Watching the game|Nobody is playing right now) · /.test(v.help),'a double-click on the game in the room opens the game view: '+v.help);
  const out=await canvasPoint(page,'empty');await page.mouse.dblclick(out.x,out.y);await page.waitForTimeout(1500);assert.match((await gameShot(page)).help,/go back to the office$/,'and back to the room');}
}
const look=(page,position,target)=>page.evaluate(([position,target])=>{const {camera,controls}=window.__officeSpatialTest.camera,r=window.__officeSpatialTest.activeRoom.position;camera.position.set(...position).add(r);controls.target.set(...target).add(r);controls.update();},[position,target]);
// The tablet shows the accepted build: its own picture (captured from the build's preview site), on screen.
async function assertTablet(page,deliveryId,shot){
 const tablet=await until(page,()=>page.evaluate(()=>{const t=window.__officeSpatialTest,c=t.celebration.tablet,face=t.activeRoom.children.find(o=>o.isMesh&&o.userData.tablePreview&&o.geometry.type==='PlaneGeometry');
  if(c.source!=='capture')return null;const image=face.material.map?.image,pixel=image?.getContext?.('2d').getImageData(512,280,1,1).data;return {deliveryId:c.deliveryId,onFace:face.material===c.material,pixel:pixel&&[...pixel]};}),{timeout:20000,what:'the accepted build on the tablet'});
 assert.equal(tablet.deliveryId,deliveryId,'the tablet shows the accepted delivery');assert(tablet.onFace,'the tablet face wears the product picture');
 assert(tablet.pixel.slice(0,3).every(v=>v>235),`the picture is the build's white page: ${tablet.pixel}`);
 await look(page,[2.3,2.5,2.6],[0,1.3,.3]);await page.waitForTimeout(400);const colour=await patch(page,[0,1.36,.35]);
 assert(colour.every(v=>v>200),`the tablet is bright on screen (the build), not the dark "try the prototype" card: ${colour.map(Math.round)}`);
 await page.screenshot({path:`${shots}/${shot}`});await useDock(page,'#home-view');await page.waitForTimeout(1300);
}

try{
 browser=await chromium.launch({channel:'chrome',headless:true});

 if(only.has('props')){
  const {server,base}=await fixture();
  try{
   const page=await open(base),framings=await captureFramings(page,page.state),agents=(await page.state()).agents,routes=walkingRoutes(agents);
   for(const name of THEME_NAMES){
    await page.setTheme(name);await page.waitForTimeout(300);const spec=ROOM_THEMES[name].decor.filter(d=>GAMES[d.kind]);assert.equal(spec.length,1,`${name} brings one game`);
    const found=await page.evaluate(()=>{const t=window.__officeSpatialTest;return {props:t.theme.decor.props.filter(p=>['ping-pong','table-football','dartboard'].includes(p.kind)),game:t.offTime.game};});
    assert(found.props.length>0&&found.props.every(p=>p.kind===spec[0].kind),`${name}: its ${spec[0].kind} is built`);assert.equal(found.game?.kind,spec[0].kind,`${name}: time off plays its ${spec[0].kind}`);
    // Off every walking route, with a body's clearance (the throwing line is flat and walked over).
    for(const p of found.props.filter(p=>!p.flat)){const r=[p.min[0]-.3,p.min[2]-.3,p.max[0]+.3,p.max[2]+.3];
     for(const route of routes)for(let i=1;i<route.length;i++)assert(!crosses(route[i-1],route[i],r),`${name}: the ${p.kind} stands on the route ${JSON.stringify(route)}`);}
    // Out of every framing's sightlines.
    const inside=(p,box)=>p.every((v,i)=>v>=box.min[i]-.02&&v<=box.max[i]+.02),hidden=(await decorSightlines(page,framings)).filter(h=>found.props.some(p=>inside(h.at,p)));
    assert.deepEqual(hidden.slice(0,4),[],`${name}: the ${spec[0].kind} hides functional elements (${hidden.length} sightlines)`);
    // Players stand clear of the game and of the furniture, and their walks there go around the table.
    const check=await page.evaluate(()=>{const t=window.__officeSpatialTest,g=t.offTime.game,out=[];for(const f of t.figures.values()){const a=f.data;for(const p of g.players)out.push({name:a.name,from:a.home,to:[p.x,p.z],route:t.offTime.route(a.name,a.home,p)});}return {rect:g.rect,players:g.players,walks:out};});
    if(check.rect){for(const p of check.players)assert(!crosses([p.x,p.z],[p.x,p.z],check.rect),`${name}: a player stands in the table`);
     const body=[check.rect[0]-.2,check.rect[1]-.2,check.rect[2]+.2,check.rect[3]+.2];
     for(const w of check.walks){const pts=[w.from,...w.route];for(let i=1;i<pts.length;i++)assert(!crosses(pts[i-1],pts[i],body),`${name}: ${w.name}'s walk to the ${spec[0].kind} crosses it: ${JSON.stringify(pts)}`);}}
   }
   assert.deepEqual(page.errors,[]);console.log('PASS props: one game per theme, built, off every route and sightline, walked around');
  }finally{server.kill();}
 }

 if(only.has('paused')){
  const {server,base}=await fixture(['--paused-here']);
  try{
   const page=await open(base),s=await page.state();
   // 1. Off their desks, at the couch and the game, within a few seconds.
   const start=Date.now(),{team:t,off}=await offDesks(page,2,['couch','ping-pong']);console.log(`paused: ${off.map(m=>m.name+' '+m.scene.kind).join(', ')} after ${Date.now()-start} ms`);
   assert(Date.now()-start<11000,'the team leaves within a few seconds');off.forEach(assertScene);
   assert(off.some(m=>m.scene.kind==='couch')&&off.some(m=>m.scene.kind==='ping-pong'),'the couch and atelier\'s ping-pong are both in use');
   const theo=t.find(m=>m.name==='Theo');assert(!theo.scene&&away(theo)<.3,'Theo, who waits for the customer, stays at his desk');
   assert.equal(await page.locator('#project-activity b').textContent(),'Paused · the team is taking time off');
   await until(page,async()=>(await team(page)).filter(m=>m.scene?.kind==='ping-pong'&&m.scene.phase==='at').length===2,{what:'both ping-pong players in place'});
   const ball=[];for(let i=0;i<3;i++){ball.push(await page.evaluate(()=>{const b=window.__officeSpatialTest.offTime.ball;return {visible:b.visible,p:b.position.toArray()};}));await page.waitForTimeout(160);}
   assert(ball.every(b=>b.visible&&b.p[1]>.76&&b.p[1]<1.4&&Math.abs(b.p[2]-7)<.9),'the ball is in play over the table: '+JSON.stringify(ball));assert(Math.hypot(ball[0].p[0]-ball[2].p[0],ball[0].p[1]-ball[2].p[1])>.05,'the ball moves');
   await page.screenshot({path:`${shots}/off-time-paused-atelier.png`});
   // 2. The server wins: a walk the server starts and a run each take a teammate out of their scene at once.
   const [walker,worker]=(await team(page)).filter(m=>m.scene&&m.name!=='Theo');let edit=null;
   await page.route('**/api/state*',async route=>{const response=await fetchState(route),json=await response.json();edit?.(json);await route.fulfill({response,json});});
   edit=json=>{for(const a of json.agents){if(a.name===walker.name)Object.assign(a,{x:0,z:-5.7,target:[0,-5.7],state:'walking'});if(a.name===worker.name)Object.assign(a,{busy:true,run_kind:'task',activity:'Thinking'});}};
   await until(page,async()=>{const m=(await team(page)).filter(m=>[walker.name,worker.name].includes(m.name));return m.every(m=>!m.scene||m.scene.phase==='back')&&m.every(m=>!m.offTime);},{timeout:2000,what:'both out of their scenes'});
   const back=await until(page,async()=>{const m=(await team(page)).filter(m=>[walker.name,worker.name].includes(m.name));return m.every(m=>!m.scene&&Math.hypot(m.x-m.server[0],m.z-m.server[1])<.3)&&m;},{timeout:9000,what:'both where the server puts them, their walks over'});
   assert(Math.hypot(back.find(m=>m.name===walker.name).x,back.find(m=>m.name===walker.name).z+5.7)<.3,`${walker.name} went to the server's spot`);
   await page.waitForTimeout(1500);assert(!(await team(page)).find(m=>m.name===worker.name).scene,`${worker.name} stays at work while the run lasts`);
   edit=null;await page.unrouteAll({behavior:'wait'});
   // 3. Resumed: everybody back at their desk.
   const r=await(await page.request.post(base+'/api/project',{data:{id:s.project.id,action:'resume'}})).json();assert(r.ok,JSON.stringify(r));
   const home=await until(page,async()=>{const t=await team(page);return t.every(m=>!m.scene&&Math.hypot(m.x-m.home[0],m.z-m.home[1])<.3&&!m.offTime&&m.seat>.99)&&t;},{timeout:15000,what:'everybody back at their desk'});
   assert(home.every(m=>Math.abs(m.hip-.68)<.04&&m.feet.every(y=>y>-.04&&y<.08)),'seated at desks again, feet on the floor');assert.equal(await page.evaluate(()=>window.__officeSpatialTest.offTime.mode),'working');
   await until(page,async()=>!(await page.locator('#project-activity b').textContent()).startsWith('Paused'),{timeout:3000,what:'the status card to leave the pause'});
   // 4. Paused again, in forge (darts) and midnight (table football).
   assert((await(await page.request.post(base+'/api/project',{data:{id:s.project.id,action:'pause'}})).json()).ok);
   await page.setTheme('forge');
   await until(page,async()=>(await team(page)).some(m=>m.scene?.kind==='dartboard'&&settled(m)),{timeout:14000,what:'a dart thrower at the line'});
   const flying=await until(page,()=>page.evaluate(()=>{const d=window.__officeSpatialTest.offTime.darts.filter(d=>d.mesh.visible);return d.length&&d.map(d=>d.mesh.position.toArray());}),{timeout:6000,what:'a dart thrown'});
   await page.waitForTimeout(600);const stuck=await page.evaluate(()=>window.__officeSpatialTest.offTime.darts.filter(d=>d.mesh.visible).map(d=>d.mesh.position.toArray()));
   assert(stuck.some(p=>p[0]<-10.7&&Math.abs(p[1]-1.72)<.3&&Math.abs(p[2]-.1)<.3),'a dart in the board: '+JSON.stringify({flying,stuck}));
   (await team(page)).filter(m=>settled(m)&&OFF.has(m.scene.kind)).forEach(assertScene);
   await page.waitForTimeout(1500);await page.screenshot({path:`${shots}/off-time-paused-forge.png`});
   await look(page,[-5.4,2.7,3.4],[-9.4,1.4,.1]);await page.waitForTimeout(1200);await page.screenshot({path:`${shots}/off-time-paused-forge-darts.png`});await useDock(page,'#home-view');await page.waitForTimeout(1300);
   await page.setTheme('midnight');
   await until(page,async()=>(await team(page)).filter(m=>m.scene?.kind==='table-football'&&settled(m)).length===2,{timeout:14000,what:'two table-football players'});
   const field=await page.evaluate(()=>{const t=window.__officeSpatialTest,b=t.offTime.ball,[x0,z0,x1,z1]=t.offTime.game.rect;return {visible:b.visible,inside:b.position.x>x0&&b.position.x<x1&&b.position.z>z0&&b.position.z<z1};});
   assert(field.visible&&field.inside,'the ball is on the field: '+JSON.stringify(field));
   (await team(page)).filter(m=>settled(m)&&OFF.has(m.scene.kind)).forEach(assertScene);
   await page.waitForTimeout(800);await page.screenshot({path:`${shots}/off-time-paused-midnight.png`});
   assert.deepEqual(page.errors,[]);console.log('PASS paused: couch and game within seconds, labelled, seated and playing; the server\'s walk and run win; everybody back after the resume; darts and table football');
  }finally{server.kill();}
 }

 if(only.has('delivered')){
  const {server,base}=await fixture(['--delivered']);
  try{
   const page=await open(base),s=await page.state();assert(!s.project.celebration,'no celebration recorded');
   await until(page,async()=>(await page.locator('#project-activity b').textContent())==='Delivered · the team celebrates',{timeout:4000,what:'the delivered status card'});
   const quiet=[];for(let i=0;i<8;i++){quiet.push(await page.evaluate(()=>{const c=window.__officeSpatialTest.celebration;return {confetti:c.confetti,playing:!!c.playing,chimes:c.chimes,banner:c.banner.visible};}));await page.waitForTimeout(300);}
   assert(quiet.every(q=>!q.confetti&&!q.playing&&!q.chimes&&q.banner),'no party, the banner on the board: '+JSON.stringify(quiet.at(-1)));
   const {off}=await offDesks(page,2);off.forEach(assertScene);assert.equal(await page.evaluate(()=>window.__officeSpatialTest.offTime.mode),'finished');
   await assertTablet(page,s.project.delivery_id,'off-time-delivered-tablet.png');
   assert.deepEqual(page.errors,[]);console.log('PASS delivered: banner, the accepted build on the tablet, no confetti, time off');
  }finally{server.kill();}
 }

 if(only.has('celebration')){
  const {server,base}=await fixture(['--celebration']);
  try{
   const s=await(await fetch(base+'/api/state')).json(),c=s.project.celebration;assert(c?.delivery_id===s.project.delivery_id&&c.at,'the engine recorded the celebration');
   // While a dialog covers the room (the accepted product's opens right after Accept), the party waits for it to close.
   {const page=await browser.newPage({viewport:{width:1440,height:900}});let release;const first=new Promise(r=>release=r);
    await page.route('**/api/state*',async route=>{await first;await route.continue();});await page.addInitScript(()=>{window.__officeSpatialTest={};});
    await page.goto(base);await page.evaluate(()=>document.getElementById('modal').showModal());release();await page.locator('.agent-label').first().waitFor({state:'attached'});
    await page.waitForTimeout(2500);const waiting=await page.evaluate(()=>{const c=window.__officeSpatialTest.celebration;return {playing:!!c.playing,confetti:c.confetti,chimes:c.chimes};});
    assert.deepEqual(waiting,{playing:false,confetti:0,chimes:0},'no party behind a dialog');
    await page.evaluate(()=>document.getElementById('modal').close());await until(page,()=>page.evaluate(()=>!!window.__officeSpatialTest.celebration.playing),{timeout:3000,what:'the party once the dialog is closed'});await page.close();}
   const page=await open(base,{celebration:{gatherMs:9000}}),t0=Date.now();
   const party=await until(page,()=>page.evaluate(()=>{const c=window.__officeSpatialTest.celebration;return c.playing&&c.confetti>0&&{confetti:c.confetti,chimes:c.chimes,banner:c.banner.visible};}),{timeout:2500,every:100,what:'the party to start'});
   assert.equal(party.chimes,1,'the chime plays once');assert(party.banner,'the banner is up');
   await page.waitForTimeout(900);await page.screenshot({path:`${shots}/off-time-celebration.png`});
   // The table has five places (off-time.js CELEBRATION_SPOTS) and the team takes them. The customer's delegate, in a
   // room that has her, is not on the team and is not waited for.
   const gathered=await until(page,async()=>{const t=(await team(page)).filter(m=>m.name!=='Cleo');return t.every(m=>m.scene?.kind==='celebrate'&&m.scene.phase==='at'&&atSpot(m))&&t;},{timeout:8000,what:'the team around the table'});
   for(const m of gathered){assert(m.label.includes('Celebrating'),m.label);assert(Math.hypot(m.x,m.z-.3)<1.9,`${m.name} is at the table`);}
   await look(page,[6.5,5.5,8.5],[0,1.1,.3]);await page.waitForTimeout(250);await page.screenshot({path:`${shots}/off-time-celebration-table.png`});await useDock(page,'#home-view');
   // Confetti for a bounded time: gone (and its mesh with it) six seconds after the start.
   await until(page,()=>page.evaluate(()=>window.__officeSpatialTest.celebration.confetti===0),{timeout:7000-(Date.now()-t0)+500,every:100,what:'the confetti to settle and go'});
   assert(Date.now()-t0<7600,'confetti lasts about six seconds');assert.equal(await page.evaluate(()=>window.__officeSpatialTest.celebration.group.children.filter(o=>o.name==='confetti').length),0,'the confetti mesh is gone');
   await assertTablet(page,c.delivery_id,'off-time-celebration-tablet.png');
   // Then time off.
   const {off}=await offDesks(page,2);off.forEach(assertScene);
   // A reload does not replay it.
   await page.reload();await page.locator('.agent-label:visible').first().waitFor();const again=[];
   for(let i=0;i<10;i++){again.push(await page.evaluate(()=>{const t=window.__officeSpatialTest,c=t.celebration;return {confetti:c.confetti,playing:!!c.playing,chimes:c.chimes,banner:c.banner.visible,celebrating:Object.values(t.offTime.report()).some(r=>r.kind==='celebrate')};}));await page.waitForTimeout(250);}
   assert(again.every(a=>!a.confetti&&!a.playing&&!a.chimes&&!a.celebrating&&a.banner),'no replay after a reload: '+JSON.stringify(again.find(a=>a.confetti||a.playing||a.chimes||a.celebrating)||again.at(-1)));
   assert(await page.evaluate(([id,at])=>sessionStorage.getItem('office-celebrated:'+id+':'+at)==='1',[s.project.id,c.at]),'remembered in sessionStorage');
   assert.deepEqual(page.errors,[]);console.log('PASS celebration: chime once, bounded confetti, the team at the table, the build on the tablet, the banner, then time off; no replay on reload');
  }finally{server.kill();}
 }

 if(only.has('idle')){
  const {server,base}=await fixture();
  try{
   const page=await open(base,{offTime:{seed:3,idleMs:2500,sceneMs:[4000,4000]}});
   await page.waitForTimeout(4500);assert.deepEqual(await page.evaluate(()=>window.__officeSpatialTest.offTime.report()),{},'nobody drifts while nobody works');
   let busy=true;await page.route('**/api/state*',async route=>{const response=await fetchState(route),json=await response.json();if(busy)for(const a of json.agents)if(a.name==='Linus')Object.assign(a,{busy:true,run_kind:'task',activity:'Thinking'});await route.fulfill({response,json});});
   const drifted=await until(page,async()=>(await team(page)).find(m=>m.scene&&m.scene.phase!=='back'&&m.offTime),{timeout:7000,what:'an idle teammate to drift'});
   assert(['Ada','Mara','Riley'].includes(drifted.name),`${drifted.name} drifts (Theo waits for the customer, Linus works)`);assert(drifted.label.includes(LABELS[drifted.scene.kind]),drifted.label);
   const linus=(await team(page)).find(m=>m.name==='Linus');assert(!linus.scene&&away(linus)<.3,'Linus stays at work');
   const seen=new Set();await until(page,async()=>{const m=(await team(page)).find(m=>m.name===drifted.name);if(m.scene)seen.add(m.scene.phase);if(m.scene&&m.scene.phase==='at')assert(atSpot(m));return seen.has('at')&&seen.has('back')&&!m.scene&&away(m)<.3&&!m.offTime&&m;},{timeout:16000,every:150,what:`${drifted.name} to come back to the desk`});
   console.log(`idle: ${drifted.name} went to the ${drifted.scene.kind} and came back`);
   busy=false;await page.unrouteAll({behavior:'wait'});
   assert.deepEqual(page.errors,[]);console.log('PASS idle: a teammate idle while another works drifts to a scene and comes back; nobody drifts in an idle room');
  }finally{server.kill();}
 }

 if(only.has('game')){
  const {server,base}=await fixture(['--paused-here']);
  try{
   // Nobody playing yet (this page's team stays at the desks): the view still frames the table.
   const quiet=await open(base,{offTime:{startMs:[6e8,6e8]}});await quiet.waitForTimeout(800);
   await watchTheGame(quiet,{kind:'ping-pong',title:'Ping-pong table',playing:false,shot:'game-view-atelier-nobody.png',double:true});assert.deepEqual(quiet.errors,[]);await quiet.close();
   const page=await open(base);
   await until(page,async()=>(await team(page)).filter(m=>m.scene?.kind==='ping-pong'&&settled(m)).length===2,{timeout:14000,what:'both ping-pong players in place'});
   await watchTheGame(page,{kind:'ping-pong',title:'Ping-pong table',playing:true,shot:'game-view-atelier.png'});
   await page.setTheme('forge');await until(page,async()=>(await team(page)).some(m=>m.scene?.kind==='dartboard'&&settled(m)),{timeout:14000,what:'a dart thrower at the line'});
   await watchTheGame(page,{kind:'dartboard',title:'Dartboard',playing:true,shot:'game-view-forge.png',from:[[-4.6,3.4,5.2],[-9.6,1.3,.1]]});
   await page.setTheme('midnight');await until(page,async()=>(await team(page)).filter(m=>m.scene?.kind==='table-football'&&settled(m)).length===2,{timeout:14000,what:'two table-football players'});
   await watchTheGame(page,{kind:'table-football',title:'Table football',playing:true,shot:'game-view-midnight.png'});
   assert.deepEqual(page.errors,[]);console.log('PASS game: hover title after the rest, a click frames the game and its players, the help line, the game plays on, double-click back to the room');
  }finally{server.kill();}
 }
 console.log('PASS off time and the celebration');
}finally{await browser?.close();}
