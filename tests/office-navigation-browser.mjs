import {openOffice,useDock} from './office-views.mjs';
// Moving around the office, and the chrome around the view (tests/serve_fixture.py --paused: the room under test,
// "Interaction checks", and a paused room, "Quiet studio"), at 1440×900:
// 1. double-click steps back one level: from a workstation, the prototype, the task board, the wall or a
//    followed teammate to the room; from the room to the office; the office is the top. A double-click on a teammate
//    follows them. In the office a single click on a room (its label or the room itself) enters it. The footer's help
//    line says where a double-click outside goes;
// 2. the header: the brand on the left, the room selector (status dot, name, caret) centred, the actions on the right;
// 3. the workspace panel folds to a rail with each section's count from the chevron on its edge, the view takes the
//    width, and the choice survives a reload; a rail icon unfolds it with that section open;
// 4. "Powered by AbstractCore" is in the footer, on the right, in every view and with the panel folded; not in the panel;
// 5. each room's label in the office has a pause button: it posts {id, action: "pause"|"resume"}, the label says
//    "paused"; the paused room's status card and Room settings offer Resume, and Pause once resumed.
// Screenshots (OFFICE_SHOTS or test-results): nav-header-1440.png, nav-panel-collapsed.png, nav-paused-badge.png.
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
const shots=process.env.OFFICE_SHOTS||'test-results';mkdirSync(shots,{recursive:true});
const server=spawn('.venv/bin/python',['tests/serve_fixture.py','--paused'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const posts=[];page.on('request',r=>{if(r.method()==='POST'&&r.url().endsWith('/api/project'))posts.push(r.postDataJSON());});
 await page.addInitScript(()=>{window.__officeSpatialTest={}});await page.goto(base);await page.locator('.agent-label:visible').first().waitFor();await page.waitForTimeout(1200);
 const state=async()=>(await page.request.get(base+'/api/state')).json();
 let s=await state();const here=s.project,quiet=s.projects.find(p=>p.title==='Quiet studio');
 assert(quiet?.paused===true&&quiet.status==='paused'&&s.projects.find(p=>p.id===here.id).paused===false,'the fixture has a paused room beside the room under test');
 const help=()=>page.locator('#view-help').innerText();
 const overview=async()=>await page.locator('#rooms-overview').getAttribute('aria-pressed')==='true';
 const inRoom=async()=>!await overview()&&(await page.locator('#home-view').getAttribute('class'))==='active'&&!await page.locator('#workstation-session').count()&&!await page.locator('#table-preview').count();
 // A point on the canvas with nothing under it that a click acts on: no teammate, no object of the room, no other room
 // (`clear: true`), or no teammate only (inside a sub-view).
 const emptyPoint=(clear=true)=>page.evaluate(async clear=>{
  const THREE=await import('three'),{camera:{camera},activeRoom,figures}=window.__officeSpatialTest,scene=activeRoom.parent,canvas=document.querySelector('#canvas-host canvas'),r=canvas.getBoundingClientRect(),ray=new THREE.Raycaster();scene.updateMatrixWorld(true);
  const shown=o=>{for(;o;o=o.parent)if(!o.visible)return false;return true},figure=o=>{for(;o;o=o.parent)if(o.userData?.agent)return true;return false};
  for(let fy=.12;fy<.84;fy+=.06)for(const fx of [.03,.97,.08,.92,.15,.85,.5]){const x=r.left+r.width*fx,y=r.top+r.height*fy;if(document.elementFromPoint(x,y)!==canvas)continue;ray.setFromCamera(new THREE.Vector2(fx*2-1,-(fy*2-1)),camera);const hit=ray.intersectObjects(scene.children,true).find(h=>shown(h.object));if(clear?!hit:!hit||!figure(hit.object))return {x,y};}
  return null;},clear);
 const backFrom=async(label,clear=false)=>{await page.waitForTimeout(1100);const at=await emptyPoint(clear);assert(at,'an empty point in '+label);assert.match(await help(),/Double-click outside( the screen)? to go back to the room$/,label+' help');await page.mouse.dblclick(at.x,at.y);await page.waitForTimeout(500);assert(await inRoom(),'double-click goes back from '+label+' to the room');assert.match(await help(),/Double-click outside to go back to the office$/,'the room says double-click goes to the office');};

 // 1. The room's help; the room steps back to the office, which is the top.
 assert.match(await help(),/Double-click a teammate to follow · Double-click outside to go back to the office$/);
 let at=await emptyPoint();assert(at,'an empty point in the room');await page.mouse.dblclick(at.x,at.y);await page.waitForTimeout(1600);
 assert(await overview(),'double-click in the room goes to the office');assert.match(await help(),/^The office · Click a room to enter it/);
 at=await emptyPoint();assert(at,'an empty point in the office');await page.mouse.dblclick(at.x,at.y);await page.waitForTimeout(600);assert(await overview(),'the office is the top: double-click stays');
 // In the office a click on a room enters it: another room by its label, the room under test by the room itself.
 await page.locator('.room-label').filter({hasText:'Quiet studio'}).click();await page.waitForFunction(()=>document.querySelector('#project-switch').textContent.includes('Quiet studio'));await page.waitForTimeout(900);
 assert(await inRoom(),'a click on a room in the office enters it');
 const floorOf=id=>page.evaluate(async id=>{const THREE=await import('three'),{camera:{camera},roomsScene}=window.__officeSpatialTest,r=document.querySelector('#canvas-host canvas').getBoundingClientRect(),v=new THREE.Vector3(-7,.1,5.5).add(roomsScene.rooms.get(id).g.position).project(camera);return {x:r.left+(v.x+1)*r.width/2,y:r.top+(1-v.y)*r.height/2};},id);
 await openOffice(page);await page.waitForTimeout(1700);let floor=await floorOf(here.id);
 await page.mouse.click(floor.x,floor.y);await page.waitForFunction(()=>document.querySelector('#project-switch').textContent.includes('Interaction checks'));await page.waitForTimeout(1300);assert(await inRoom(),'a click on another room itself enters it');
 // The room being viewed is a room to enter too.
 await openOffice(page);await page.waitForTimeout(1700);floor=await floorOf(here.id);
 await page.mouse.click(floor.x,floor.y);await page.waitForTimeout(900);assert(await inRoom(),'a click on the room being viewed enters it from the office');assert.match(await help(),/go back to the office$/);
 // The room again: a double-click on a teammate follows them; outside, back to the room.
 // A point on Ada's figure in the canvas, not under her name card.
 const adaBody=await page.evaluate(async()=>{const THREE=await import('three'),{camera:{camera},figures}=window.__officeSpatialTest,f=figures.get('Ada'),canvas=document.querySelector('#canvas-host canvas'),r=canvas.getBoundingClientRect(),ray=new THREE.Raycaster();f.g.updateWorldMatrix(true,true);
  const box=new THREE.Box3().setFromObject(f.g),corners=[];for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z])corners.push(new THREE.Vector3(x,y,z).project(camera));
  const [x0,x1,y0,y1]=[Math.min(...corners.map(v=>v.x)),Math.max(...corners.map(v=>v.x)),Math.min(...corners.map(v=>v.y)),Math.max(...corners.map(v=>v.y))];
  for(let i=1;i<12;i++)for(let j=1;j<12;j++){const v=new THREE.Vector2(x0+(x1-x0)*i/12,y0+(y1-y0)*j/12),x=r.left+(v.x+1)*r.width/2,y=r.top+(1-v.y)*r.height/2;if(document.elementFromPoint(x,y)!==canvas)continue;ray.setFromCamera(v,camera);if(ray.intersectObjects([f.g],true).length)return {x,y};}
  return null;});
 assert(adaBody,'Ada is in view');await page.mouse.dblclick(adaBody.x,adaBody.y);await page.waitForTimeout(300);
 assert.match(await help(),/^Following Ada · Drag to orbit · Double-click outside to go back to the room$/,'double-click on a teammate follows');await backFrom('following Ada');
 // A workstation, the board, the wall and the prototype each go back to the room.
 await page.locator('.agent-label').filter({hasText:'Ada'}).evaluate(e=>e.click());await page.locator('#visit-screen').click();await page.locator('#workstation-session').waitFor();
 assert.match(await help(),/^Ada’s workstation/);await backFrom('Ada’s workstation');
 await useDock(page,'#board-view');await backFrom('the task board');
 await useDock(page,'#architecture-view');await backFrom('the architecture wall');
 await useDock(page,'#designs-view');await backFrom('the designs wall');
 await useDock(page,'#shared-table');await page.locator('#table-preview').waitFor();assert.match(await help(),/^Shared prototype/);await backFrom('the prototype');

 // 2. The header: brand left, the room selector centred, the actions right, on one band.
 const header=await page.evaluate(()=>{const box=s=>{const r=document.querySelector(s).getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,mid:(r.top+r.bottom)/2}};return {brand:box('header .brand'),room:box('header .project-control'),dot:box('header .project-control>.status-dot'),button:box('#project-switch'),nav:box('header nav'),width:innerWidth,caret:getComputedStyle(document.querySelector('#project-switch'),'::after').content};});
 assert(Math.abs((header.room.left+header.room.right)/2-header.width/2)<2,'the room selector is centred: '+JSON.stringify(header.room));
 assert(header.brand.right<header.room.left&&header.room.right<header.nav.left,'brand, room selector, actions from left to right');
 assert(Math.abs(header.brand.mid-header.room.mid)<8&&Math.abs(header.nav.mid-header.room.mid)<8,'one band');
 assert(header.dot.left>=header.button.left&&header.dot.right<=header.button.right,'the status dot is inside the selector');assert.equal(header.caret,'"▾"');
 assert.equal((await page.locator('#project-switch').innerText()).trim(),here.title,'the selector shows the room name');
 await page.screenshot({path:`${shots}/nav-header-1440.png`,clip:{x:0,y:0,width:1440,height:84}});

 // 3 and 4. The panel folds to a rail and back; the choice is remembered; the footer keeps Powered by.
 const poweredBy=async label=>{const box=await page.locator('.scene-footer .powered-by').boundingBox(),world=await page.locator('#world').boundingBox();assert(box&&box.width>0,label+': Powered by is shown');assert(box.x+box.width<=world.x+world.width+.5&&box.x+box.width>world.x+world.width-40,label+': on the right of the footer');assert.match(await page.locator('.scene-footer .powered-by').innerText(),/Powered by\s*AbstractCore/);};
 assert.equal(await page.locator('aside .powered-by, aside .aside-foot').count(),0,'not in the panel');assert.equal(await page.locator('.scene-footer .powered-by a').getAttribute('href'),'https://abstractframework.ai');
 await poweredBy('room');
 const before={aside:(await page.locator('aside').boundingBox()).width,world:(await page.locator('#world').boundingBox()).width};
 assert.equal(await page.locator('#workspace-toggle').getAttribute('aria-expanded'),'true');assert(await page.locator('.workspace-rail').isHidden());
 await page.locator('#workspace-toggle').click();await page.waitForTimeout(400);
 const folded={aside:(await page.locator('aside').boundingBox()).width,world:(await page.locator('#world').boundingBox()).width,canvas:(await page.locator('#canvas-host canvas').boundingBox()).width};
 assert(folded.aside<=64&&folded.world>=before.world+before.aside-64-1&&Math.abs(folded.canvas-folded.world)<2,'the rail is thin and the view takes the width: '+JSON.stringify({before,folded}));
 assert.equal(await page.locator('#workspace-toggle').getAttribute('aria-expanded'),'false');assert(await page.locator('#room-panel').isHidden());
 const rail=await page.locator('.workspace-rail [data-section]').evaluateAll(b=>b.map(x=>[x.dataset.section,x.querySelector('small').textContent,x.title]));
 const counts=await page.evaluate(()=>['room-count','event-count','dm-count'].map(id=>document.getElementById(id).textContent));
 assert.deepEqual(rail.map(r=>r[0]),['room-panel','events-panel','dm-panel']);assert.deepEqual(rail.map(r=>r[1]),counts,'the rail shows each section’s count');assert.equal(rail[1][2],`Events (${counts[1]})`);
 assert(Number(counts[1])>0,'the fixture has events to count');
 await poweredBy('panel folded');await page.screenshot({path:`${shots}/nav-panel-collapsed.png`});
 await page.reload();await page.locator('.agent-label:visible').first().waitFor();await page.waitForTimeout(600);
 assert(await page.locator('aside').evaluate(a=>a.classList.contains('collapsed')),'folded after a reload');assert((await page.locator('aside').boundingBox()).width<=64);
 await page.locator('.workspace-rail [data-section="events-panel"]').click();await page.waitForTimeout(300);
 assert.equal(await page.locator('aside').evaluate(a=>a.classList.contains('collapsed')),false,'a rail icon unfolds the panel');assert.equal(await page.locator('#events-panel').evaluate(d=>d.open),true,'with its section open');
 await page.reload();await page.locator('.agent-label:visible').first().waitFor();await page.waitForTimeout(600);assert.equal(await page.locator('aside').evaluate(a=>a.classList.contains('collapsed')),false,'unfolded after a reload');
 assert(Math.abs((await page.locator('aside').boundingBox()).width-before.aside)<1);

 // 5. Pause from the office: the room's label button, the label's line, the paused room's Resume.
 await openOffice(page);await page.waitForTimeout(1700);await poweredBy('office');
 const label=page.locator('.room-label').filter({hasText:here.title}),pause=page.getByRole('button',{name:'Pause '+here.title,exact:true});
 await label.waitFor({state:'visible'});await pause.waitFor({state:'visible',timeout:5000}).catch(()=>{});assert(await pause.isVisible(),'the room’s label has a pause button');await page.waitForTimeout(300);
 const lbox=await label.boundingBox(),pbox=await pause.boundingBox();assert(pbox.x>=lbox.x&&pbox.x+pbox.width<=lbox.x+lbox.width&&pbox.y>=lbox.y&&pbox.y+pbox.height<=lbox.y+lbox.height,'the button is on the label');
 assert(await page.getByRole('button',{name:'Resume Quiet studio',exact:true}).isVisible(),'the paused room offers Resume');assert.match(await page.locator('.room-label').filter({hasText:'Quiet studio'}).locator('.room-line').innerText(),/^paused/);
 assert.doesNotMatch(await label.locator('.room-line').innerText(),/paused/);
 const navigated=posts.length;
 // While the office works, the button is a spinning wheel that takes no clicks; it morphs to the play icon once the room is paused.
 await page.route('**/api/project',async route=>{await new Promise(r=>setTimeout(r,700));await route.fallback();});
 await pause.click();await page.waitForTimeout(150);
 const spinning=await page.locator(`.room-pause[data-room="${here.id}"]`).evaluate(b=>({spin:!!b.querySelector('.room-spin'),disabled:b.disabled,pending:b.dataset.pending}));
 assert.deepEqual(spinning,{spin:true,disabled:true,pending:'true'},'the label button spins while the office pauses the room: '+JSON.stringify(spinning));
 await page.waitForFunction(t=>[...document.querySelectorAll('.room-label')].some(l=>l.textContent.startsWith(t)&&/paused/.test(l.querySelector('.room-line').textContent)),here.title);
 await page.unroute('**/api/project');
 await page.waitForFunction(id=>{const b=document.querySelector(`.room-pause[data-room="${id}"]`);return b&&!b.querySelector('.room-spin')&&!b.disabled&&b.dataset.paused==='true';},here.id);
 assert.deepEqual(posts.slice(navigated),[{id:here.id,action:'pause'}],'the button posts pause, and does not enter the room');assert(await overview(),'pausing stays in the office');
 assert(await page.getByRole('button',{name:'Resume '+here.title,exact:true}).isVisible());assert(await label.evaluate(l=>l.classList.contains('paused')));
 assert.equal((await state()).projects.find(p=>p.id===here.id).paused,true);
 await page.screenshot({path:`${shots}/nav-paused-badge.png`,clip:await page.locator('#world').boundingBox()});
 // The paused room: its status card says so and offers Resume; the header's dot turns amber.
 await label.click();await page.waitForTimeout(1300);assert(await inRoom());
 await page.locator('#project-activity.paused').waitFor();assert.match(await page.locator('#project-activity b').innerText(),/^Paused · the team is taking time off$/);
 assert.equal(await page.locator('.project-control').getAttribute('data-paused'),'true');
 const toggle=page.locator('#room-pause');assert.equal((await toggle.innerText()).trim(),'Resume this room');await toggle.click();
 await page.locator('#project-activity:not(.paused)').waitFor();assert.deepEqual(posts.at(-1),{id:here.id,action:'resume'});assert.equal((await toggle.innerText()).trim(),'Pause this room');
 // Room settings: Pause, then Resume, in the dialog.
 await page.locator('#room-settings').click();await page.locator('#pause-room').click();await page.locator('#resume-room').waitFor();
 assert.deepEqual(posts.at(-1),{id:here.id,action:'pause'});assert.match(await page.locator('#room-pausing').innerText(),/This room is paused/);
 await page.locator('#resume-room').click();await page.locator('#pause-room').waitFor();assert.deepEqual(posts.at(-1),{id:here.id,action:'resume'});
 assert.equal((await state()).projects.find(p=>p.id===here.id).paused,false);
 assert.deepEqual(errors,[]);
 console.log('PASS double-click steps back one level (sub-views to the room, the room to the office, the office stays) and follows a teammate; a click on a room in the office enters it; the help line says where; the room selector is centred in the header; the panel folds to a rail with counts, remembered across reloads; Powered by AbstractCore is in the footer; the pause button on each room label pauses and resumes, the label, the status card and Room settings say so');
}finally{await browser?.close();server.kill();}
