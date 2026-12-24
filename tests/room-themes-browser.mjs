import {openOffice,useDock} from './office-views.mjs';
// Room themes (static/room-themes.js, built by static/room-decor.js), on the browser fixture:
// 1. each of the six themes applies: its own wall and floor colours on screen (pairwise distinct), and exactly the decor
//    it declares, in one decor group;
// 2. switching themes leaves every functional element where it was (desks, monitors, chairs, the board, the left wall's
//    boards, the meeting table, the backup unit, the name cards) and the camera framings unchanged;
// 3. no decor stands on a walking route (the engine's routes between the places agents walk to, and the client's routes
//    to the wall), and no decor hides a functional element in any of the office's camera framings;
// 4. the rooms overview shows each room in its own theme: its materials, its decor and its own light (a render pass);
// 5. the dark-room rig works on a non-default theme (forge): the theme's lamps and sun go out, the emergency lamp takes
//    the theme's colour, and the relight restores the theme's own light.
// Screenshots go to test-results/room-themes-*.png (or ROOM_THEMES_SHOTS).
import {fetchState} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {THEME_NAMES,ROOM_THEMES} from '../src/theoffice/static/room-themes.js';
import {engineRoute,crosses,near,walkingRoutes,captureFramings,decorSightlines} from './room-geometry.mjs';
const shots=process.env.ROOM_THEMES_SHOTS||'test-results';mkdirSync(shots,{recursive:true});
const colourDistance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);

const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser,page;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});page=await browser.newPage({viewport:{width:1440,height:900}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 // Draw calls per frame, counted at the WebGL context (a frame may hold several render passes).
 await page.addInitScript(()=>{window.__officeSpatialTest={};window.__drawCalls=0;for(const C of [WebGL2RenderingContext,WebGLRenderingContext])for(const f of ['drawElements','drawArrays','drawElementsInstanced','drawArraysInstanced']){const o=C.prototype[f];if(o)C.prototype[f]=function(...a){window.__drawCalls++;return o.apply(this,a)};}});
 await page.goto(base);await page.locator('.agent-label:visible').first().waitFor();await page.waitForTimeout(1200);
 const state=async()=>(await page.request.get(base+'/api/state')).json();
 let pid=(await state()).project.id;
 const setTheme=async name=>{const r=await(await page.request.post(base+'/api/settings',{data:{project_id:pid,theme:name}})).json();assert(r.ok,JSON.stringify(r));await page.waitForFunction(n=>window.__officeSpatialTest.theme?.name===n&&document.querySelector('#world').dataset.theme===n,name);await page.waitForTimeout(350);};
 const settle=async(selector,ms=1350)=>{await page.locator(selector).click();await page.waitForTimeout(ms);};
 const pose=()=>page.evaluate(()=>{const {camera,controls}=window.__officeSpatialTest.camera,r=window.__officeSpatialTest.activeRoom.position;return {position:camera.position.clone().sub(r).toArray(),target:controls.target.clone().sub(r).toArray(),fov:camera.fov,aspect:camera.aspect};});
 // The rendered colour of a patch around a room point (room coordinates) in the current view.
 const patch=(points,room=null)=>page.evaluate(async({points,room})=>{const THREE=await import('/static/vendor/three.module.js'),t=window.__officeSpatialTest,{camera}=t.camera,origin=room?[...t.roomsScene.rooms.values()].find(r=>r.label.getAttribute('aria-label')==='Enter project '+room).g.position:t.activeRoom.position;
  return await new Promise(resolve=>requestAnimationFrame(()=>{const src=document.querySelector('#canvas-host canvas'),rect=src.getBoundingClientRect(),k=src.width/rect.width,c=document.createElement('canvas');c.width=c.height=12;const x=c.getContext('2d',{willReadFrequently:true});
   resolve(points.map(p=>{const v=new THREE.Vector3(...p).add(origin).project(camera),sx=(v.x+1)/2*rect.width,sy=(1-v.y)/2*rect.height;x.clearRect(0,0,12,12);x.drawImage(src,(sx-6)*k,(sy-6)*k,12*k,12*k,0,0,12,12);const d=x.getImageData(0,0,12,12).data;let s=[0,0,0],n=0;for(let i=0;i<d.length;i+=4)if(d[i+3]>200){s[0]+=d[i];s[1]+=d[i+1];s[2]+=d[i+2];n++;}return n?s.map(v=>v/n):null;}));}));},{points,room});
 // Functional furniture: every mesh of the room outside the decor, the figures, their rings and the post-its.
 const furniture=()=>page.evaluate(()=>{const t=window.__officeSpatialTest,room=t.activeRoom,out=[];room.updateMatrixWorld(true);const v=new room.position.constructor();
  room.traverse(o=>{if(!o.isMesh||o.userData.task||o.geometry.type==='RingGeometry')return;for(let p=o;p&&p!==room;p=p.parent)if(p.userData.decor||p.userData.agent||p.name==='architecture-wall-panels')return;o.getWorldPosition(v).sub(room.position);out.push(o.geometry.type+'@'+v.toArray().map(n=>n.toFixed(3)).join(','));});
  return {meshes:out.sort(),decorGroups:room.children.filter(c=>c.name==='theme-decor').length,unit:t.power.unit.position.toArray(),cards:[...document.querySelectorAll('.agent-card')].map(c=>[c.querySelector('.agent-label').textContent.slice(0,4),Math.round(parseFloat(c.style.left)),Math.round(parseFloat(c.style.top))])};});

 const framings=await captureFramings(page,state);

 const agents=(await state()).agents,routes=walkingRoutes(agents);
 assert(routes.length>200,'routes to check: '+routes.length);

 const baseline=await furniture(),officePose=framings[0],colours={},draws={};
 assert.equal(baseline.decorGroups,1,'the room has one decor group');
 for(const name of THEME_NAMES){
  await setTheme(name);await settle('#home-view');
  // 1. The theme's look: what it declares is what the room holds, and the walls and floor show its colours.
  const look=await page.evaluate(()=>{const t=window.__officeSpatialTest,d=t.theme.decor,m=t.theme.materials;let meshes=0;d.group.traverse(o=>{if(o.isMesh)meshes++;});
   return {name:t.theme.name,props:d.props,meshes,inRoom:d.group.parent===t.activeRoom,wall:{color:m.wall.color.getHexString(),map:m.wall.map?.uuid||null},floor:{color:m.floor.color.getHexString(),map:m.floor.map?.uuid||null},chair:m.chair0.color.getHexString(),
    lamps:t.power.lamps.map(l=>l.intensity),backup:t.power.lamp.color.getHexString(),sun:t.lights.sun.intensity,sky:t.lights.ambient.color.getHexString(),exposure:t.renderer.toneMappingExposure};});
  const theme=ROOM_THEMES[name],declared=new Set(['window',...theme.decor.map(d=>d.kind)]),built=new Set(look.props.map(p=>p.kind));
  assert.deepEqual([...built].sort(),[...declared].sort(),`${name}: decor built ${[...built]} vs declared ${[...declared]}`);
  assert(look.inRoom&&look.meshes>0,`${name}: its decor group is in the room`);
  for(const d of theme.decor.filter(d=>d.kind.startsWith('desk-')))assert.equal(look.props.filter(p=>p.kind===d.kind).length,agents.length,`${name}: one ${d.kind} per desk`);
  assert.equal(look.wall.map!==null,!!theme.surfaces.wall,`${name}: wall pattern as declared`);assert.notEqual(look.floor.map,null,`${name}: floor pattern`);
  if(!theme.surfaces.wall)assert.equal('#'+look.wall.color,theme.palette.wall);
  assert.equal('#'+look.chair,[].concat(theme.palette.chair)[0]);assert.equal('#'+look.backup,theme.backup.lamp);
  assert.deepEqual(look.lamps,theme.light.lamps.map(l=>l.intensity),`${name}: its lamps are lit`);assert(Math.abs(look.sun-theme.light.sun.intensity)<1e-6&&Math.abs(look.exposure-theme.light.exposure)<1e-6,`${name}: its sun and exposure`);
  colours[name]=await patch([[-10.9,3.3,.1],[-10.9,1.1,5.2],[3.8,.2,6.2],[-8,.2,-1.2]]);assert(colours[name].every(Boolean),`${name}: the wall and floor are on screen`);
  await page.evaluate(()=>{window.__drawCalls=0});await page.waitForTimeout(500);draws[name]=await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>{const a=window.__drawCalls;requestAnimationFrame(()=>r({perFrame:window.__drawCalls-a,info:window.__officeSpatialTest.renderer.info.render.calls}))})));
  await page.screenshot({path:`${shots}/room-themes-${name}.png`});
  // 2. Nothing functional moved, and the office framing is the same.
  const now=await furniture();
  assert.deepEqual(now.meshes,baseline.meshes,`${name}: the functional furniture is unchanged`);assert.equal(now.decorGroups,1,`${name}: the previous decor is gone`);assert.deepEqual(now.unit,baseline.unit);
  for(const [i,card] of now.cards.entries())assert(card[0]===baseline.cards[i][0]&&Math.abs(card[1]-baseline.cards[i][1])<=2&&Math.abs(card[2]-baseline.cards[i][2])<=2,`${name}: name card ${card} moved from ${baseline.cards[i]}`);
  const office=await pose();assert(near(office.position,officePose.position,.01)&&near(office.target,officePose.target,.01),`${name}: the office framing moved`);
  // 3a. No standing decor on a walking route (with a body's clearance); flat decor (rugs, floor markings) is walked over,
  // desk props stand on the desks and overhead lamps hang above head height.
  const body=.3;
  for(const p of look.props.filter(p=>!p.flat&&!p.kind.startsWith('desk-')&&p.min[1]<1.95)){const r=[p.min[0]-body,p.min[2]-body,p.max[0]+body,p.max[2]+body];
   for(const route of routes)for(let i=1;i<route.length;i++)assert(!crosses(route[i-1],route[i],r),`${name}: ${p.kind} at x ${p.min[0].toFixed(2)}..${p.max[0].toFixed(2)}, z ${p.min[2].toFixed(2)}..${p.max[2].toFixed(2)} stands on the route ${JSON.stringify(route)}`);}
  // 3b. No decor between the camera and a functional element in any framing.
  const hidden=await decorSightlines(page,framings);
  assert.deepEqual(hidden.slice(0,6),[],`${name}: decor hides functional elements (${hidden.length} sightlines)`);
 }
 // The themes look different at a glance: their walls (the left wall between and below its boards) and their floors
 // (by the front and by the left wall) differ pairwise on screen.
 const apart=(a,b,i,j)=>Math.max(colourDistance(colours[a][i],colours[b][i]),colourDistance(colours[a][j],colours[b][j]));
 for(const [i,a] of THEME_NAMES.entries())for(const b of THEME_NAMES.slice(i+1)){const wall=apart(a,b,0,1),floor=apart(a,b,2,3);console.log(`${a}/${b}: walls ${wall.toFixed(0)}, floors ${floor.toFixed(0)}`);assert(wall>14&&floor>14,`${a} and ${b} look alike (walls ${wall.toFixed(1)}, floors ${floor.toFixed(1)}): ${JSON.stringify([colours[a],colours[b]])}`);}
 console.log('draw calls per frame',JSON.stringify(draws));
 for(const [name,d] of Object.entries(draws))assert(d.perFrame<=draws.atelier.perFrame+60,`${name} costs ${d.perFrame} draw calls per frame against ${draws.atelier.perFrame} for atelier`);

 // 4. The overview: three rooms, each in its own theme. New rooms take the least used theme (midnight, then daylight).
 for(const title of ['Second room','Third room']){const r=await(await page.request.post(base+'/api/project',{data:{title,brief:'A separate room',defer_kickoff:true}})).json();assert(r.ok,JSON.stringify(r));}
 let s=await state();assert.equal(s.project.title,'Third room');assert.deepEqual(s.projects.map(p=>[p.title,p.theme]).sort(),[['Interaction checks','loft'],['Second room','atelier'],['Third room','midnight']].sort(),'new rooms take the least used themes');
 pid=s.project.id;await page.waitForFunction(()=>document.querySelector('#project-switch').textContent.includes('Third room'));await setTheme('forge');
 await page.evaluate(()=>{const input=document.querySelector('.room-opacity-control input');input.value='100';input.dispatchEvent(new Event('input'))});
 await openOffice(page);await page.waitForTimeout(2200);
 const overview=await page.evaluate(async()=>{const {paintMaterial}=await import('/static/room-decor.js'),THREE=await import('/static/vendor/three.module.js'),t=window.__officeSpatialTest;
  return [...t.roomsScene.rooms.values()].filter(r=>r.g.visible).map(r=>{const wall=[];r.template.traverse(o=>{if(o.userData.themeMaterial==='wall')wall.push(o.material)});const expected=new THREE.MeshStandardMaterial();paintMaterial(expected,'wall',r.theme);
   return {title:r.label.getAttribute('aria-label').replace('Enter project ',''),theme:r.theme,decor:r.decor?.group.userData.theme,inRoom:r.decor?.group.parent===r.g,walls:wall.length,wallMatches:wall.every(m=>m.map===expected.map&&m.color.equals(expected.color))};});});
 const themes=Object.fromEntries((await state()).projects.map(p=>[p.title,p.theme]));
 assert.equal(overview.length,2,JSON.stringify(overview));
 for(const r of overview){assert.equal(r.theme,themes[r.title],`${r.title} is shown in its theme`);assert.equal(r.decor,r.theme,`${r.title} has its theme's decor`);assert(r.inRoom&&r.walls>0&&r.wallMatches,JSON.stringify(r));}
 const passes=await page.evaluate(()=>window.__officeSpatialTest.passes);assert.deepEqual([...passes].sort(),['atelier','loft'],'each other room is drawn in its own light');
 const floors={};for(const title of ['Interaction checks','Second room'])floors[title]=(await patch([[3.8,.2,4.8]],title))[0];floors['Third room']=(await patch([[3.8,.2,4.8]]))[0];
 const titles=Object.keys(floors);for(const [i,a] of titles.entries())for(const b of titles.slice(i+1))assert(colourDistance(floors[a],floors[b])>14,`${a} and ${b} look alike in the overview: ${JSON.stringify(floors)}`);
 await page.screenshot({path:`${shots}/room-themes-overview.png`});

 // 5. Dark on forge: the night rig replaces forge's light, its lamps go out, the emergency lamp is forge's colour.
 await useDock(page,'#home-view');await page.waitForTimeout(1200);
 let dark=true;const since=new Date().toISOString();
 await page.route('**/api/state*',async route=>{const response=await fetchState(route),json=await response.json();if(dark)json.power={dark:true,since,reason:'The model service at http://192.168.1.7:1234/v1 (TheForge) cannot be reached: Connection refused.',endpoint:{name:'TheForge',base_url:'http://192.168.1.7:1234/v1'},affected:['Linus'],probed_at:since,next_probe_in:30};await route.fulfill({response,json});});
 const rig=()=>page.evaluate(()=>{const t=window.__officeSpatialTest,{ambient,sun,fill}=t.lights;return {level:t.power.level,theme:t.power.theme,sun:sun.intensity,sunColor:sun.color.getHexString(),ambient:ambient.intensity,sky:ambient.color.getHexString(),fill:fill.intensity,lamps:t.power.lamps.map(l=>l.intensity),emergency:t.power.lamp.intensity,emergencyColor:t.power.lamp.color.getHexString(),exposure:t.renderer.toneMappingExposure};});
 await page.waitForFunction(()=>window.__officeSpatialTest.power.level===0,null,{timeout:8000});await page.waitForTimeout(400);
 let r=await rig(),forge=ROOM_THEMES.forge;
 assert.equal(r.theme,'forge');assert(r.sun<.05&&r.ambient<1&&r.fill<.5,JSON.stringify(r));assert.equal(r.lamps.length,forge.light.lamps.length);assert(r.lamps.every(v=>v===0),'forge lamps are out: '+r.lamps);
 assert(r.emergency>5&&'#'+r.emergencyColor===forge.backup.lamp,'the emergency lamp is lit in forge colour: '+JSON.stringify(r));assert(Math.abs(r.exposure-forge.light.exposure)<1e-6);
 await page.screenshot({path:`${shots}/room-themes-forge-dark.png`});
 dark=false;await page.waitForFunction(()=>window.__officeSpatialTest.power.level===1,null,{timeout:8000});await page.waitForTimeout(300);r=await rig();
 assert(Math.abs(r.sun-forge.light.sun.intensity)<1e-6&&'#'+r.sunColor===forge.light.sun.color&&Math.abs(r.ambient-forge.light.ambient)<1e-6&&'#'+r.sky===forge.light.sky&&Math.abs(r.fill-forge.light.fill.intensity)<1e-6,'forge light restored: '+JSON.stringify(r));
 assert.deepEqual(r.lamps,forge.light.lamps.map(l=>l.intensity),'forge lamps back on');assert.equal(r.emergency,0);
 assert.deepEqual(errors,[]);
 console.log('PASS six room themes: distinct walls and floors, decor as declared, furniture, name cards and framings unchanged, decor off every walking route and sightline, the overview in each room\'s own theme and light, and the dark rig on forge');
}finally{await page?.unrouteAll({behavior:'ignoreErrors'});await browser?.close();server.kill();}
