import {useDock} from './office-views.mjs';
// The task board (tests/serve_fixture.py: "Interaction checks", 45 backlog cards and "Review sample" in Review), at
// 1440×900, with the team's notes and a dependency added to each poll's state:
// 1. the board's heading is the project's title, never a note; the latest note is on the TEAM NOTES card, folded to
//    two lines;
// 2. a crowded column shrinks its post-its to fit before it pages: the 45 backlog cards fit on one page; with 125 the
//    board pages and the paging controls show (and an open column list follows the board);
// 3. hovering a column shows the pointer and its name and count, only after 150 ms of rest;
// 4. a click on a column lists its tasks in a panel (count, id, title, owner with colour, state badge, dependency
//    hints); a click on an entry opens the task; Escape, × and leaving the board close it;
// 5. a click on a post-it frames it close (readable, in view), without opening it; the help line says what comes next;
//    a second click opens it; a double-click outside goes back to the room; a click on a post-it in the room frames it;
// 6. dragging a post-it to another column still moves it.
// Screenshots (OFFICE_SHOTS or test-results): board-heading.png, board-framed-note.png, board-column-panel.png.
import {fetchState} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
const shots=process.env.OFFICE_SHOTS||'test-results';mkdirSync(shots,{recursive:true});
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
const NOTE={agent:'Linus',text:'Moved the save format to version two, so old games load through the migration in storage.js; please keep the board columns in sync with the new states before the next review round.',time:'10:42'};
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 // Each poll gets the team's notes and a dependency (#46 needs #1); `extra` adds backlog cards to crowd the column.
 let extra=0;const moves=[];
 await page.route('**/api/state*',async route=>{const response=await fetchState(route),json=await response.json();
  json.notes=[{agent:'Ada',text:'An older note.',time:'09:00'},NOTE];const review=json.tasks.find(t=>t.title==='Review sample');if(review)review.dependencies=[1];
  const first=json.tasks[0];for(let i=0;i<extra;i++)json.tasks.push({...first,id:1000+i,title:`Extra card ${i+1}`});
  await route.fulfill({response,json});});
 await page.route('**/api/task',async route=>{const data=route.request().postDataJSON();if(data?.state&&data.id){moves.push(data);return route.fulfill({json:{ok:true,result:{}}});}return route.continue();});
 await page.addInitScript(()=>{window.__officeSpatialTest={}});await page.goto(base);await page.locator('.agent-label:visible').first().waitFor();await page.waitForTimeout(1500);
 const s=await(await page.request.get(base+'/api/state')).json(),review=s.tasks.find(t=>t.title==='Review sample');
 const help=()=>page.locator('#view-help').innerText(),modalOpen=()=>page.locator('#modal').evaluate(d=>d.open);
 const mode=()=>page.evaluate(()=>({board:document.getElementById('board-view').classList.contains('active'),room:document.getElementById('home-view').classList.contains('active'),framed:window.__officeSpatialTest.board.framed}));
 // A room point (room coordinates) on the canvas.
 const screen=(x,y,z)=>page.evaluate(async([x,y,z])=>{const THREE=await import('three'),{camera:{camera},activeRoom}=window.__officeSpatialTest,r=document.querySelector('#canvas-host canvas').getBoundingClientRect();camera.updateMatrixWorld();const v=new THREE.Vector3(x,y,z).add(activeRoom.position).project(camera);return {x:r.left+(v.x+1)*r.width/2,y:r.top+(1-v.y)*r.height/2};},[x,y,z]);
 const postit=id=>page.evaluate(id=>{const m=window.__officeSpatialTest.board.postits().find(m=>m.userData.task===id);return m&&{x:m.position.x,y:m.position.y,z:m.position.z,scale:m.userData.scale};},id);
 const columnPoint=i=>screen(-5.15+i*2.16,3.89,-7.56);
 const toBoard=async()=>{await useDock(page,'#board-view');await page.waitForTimeout(1300);};

 // 1. The heading is the project's title; the latest note is on the notes card, folded to two lines.
 const painted=()=>page.evaluate(()=>{const b=window.__officeSpatialTest.board;return {heading:b.heading.material.map.userData.text,notes:b.notes.material.map.userData.text,lines:b.notes.material.map.userData.lines};});
 await page.waitForFunction(()=>window.__officeSpatialTest.board?.notes.material.map.userData.text);
 let p=await painted();
 assert.equal(p.heading,s.project.title,'the board heading is the project title');assert(!p.heading.includes(NOTE.text.slice(0,20))&&!p.heading.includes('Ada'),'no note in the heading');
 assert.equal(p.notes,`${NOTE.agent}: ${NOTE.text}`,'the notes card shows the latest note');assert.equal(p.lines.length,2,'folded to two lines');assert.match(p.lines[1],/…$/,'the fold is marked');
 const card=await page.evaluate(()=>{const n=window.__officeSpatialTest.board.notes,h=window.__officeSpatialTest.board.heading;n.geometry.computeBoundingBox();h.geometry.computeBoundingBox();const size=g=>g.boundingBox.getSize(n.position.clone());return {x:n.position.x,y:n.position.y,w:size(n.geometry).x,h:size(n.geometry).y,hw:size(h.geometry).x,hh:size(h.geometry).y,hy:h.position.y};});
 assert(card.x>4&&card.y<1.8&&card.w*card.h<card.hw*card.hh,'the notes card is a smaller card at the bottom right of the board: '+JSON.stringify(card));

 // 2. The board view: the 45 backlog cards fit on one page, smaller; Review keeps full size.
 await toBoard();
 const layout=()=>page.evaluate(()=>{const ps=window.__officeSpatialTest.board.postits(),col=x=>Math.round((x+5.15)/2.16),by={};for(const m of ps){const c=col(m.position.x);(by[c]??=[]).push({x:m.position.x-(-5.15+c*2.16),y:m.position.y,s:m.userData.scale});}return {by,paging:!document.getElementById('board-paging').hidden,label:document.getElementById('page-label').textContent};});
 let l=await layout();
 assert.equal(l.by[0].length,45,'every backlog card is on the board');assert(!l.paging,'no paging while the cards fit');
 assert(l.by[0].every(m=>m.s<1&&m.s>=.5&&Math.abs(m.x)+.59*m.s/2<1.08&&m.y-.37*m.s/2>.85),'smaller, inside the column and the board: '+JSON.stringify(l.by[0].slice(-2)));
 assert.equal(l.by[3].length,1);assert.equal(l.by[3][0].s,1,'a column that fits keeps full-size post-its');
 await page.screenshot({path:`${shots}/board-heading.png`,clip:await page.locator('#world').boundingBox()});

 // 3. Hover a column: nothing at once, its name and count after 150 ms.
 let at=await screen(-2.99,2,-7.56);const wallAbove=await screen(-2.99,4.85,-7.9);await page.mouse.move(wallAbove.x,wallAbove.y);await page.waitForTimeout(400);
 const canvas=page.locator('#canvas-host canvas');assert.equal(await canvas.getAttribute('title')??'','','nothing hovered on the wall above the board');
 // The pointer arrives and rests, timed inside the page: a 60 ms timer set after the move fires before a 150 ms one, so
 // a slow machine cannot make the early reading late.
 const titles=await canvas.evaluate((c,at)=>new Promise(resolve=>{c.dispatchEvent(new PointerEvent('pointermove',{clientX:at.x,clientY:at.y,bubbles:true,isPrimary:true,pointerType:'mouse'}));const now=c.title;
  setTimeout(()=>{const early=c.title;setTimeout(()=>resolve({now,early,rested:c.title,cursor:c.style.cursor}),260);},60);}),at);
 assert.equal(titles.now,'','no title at once');assert.equal(titles.early,'','no title before the pointer has rested 150 ms');
 assert.equal(titles.rested,'To do · 0 tasks · Click to list them','the column’s title after resting');assert.equal(titles.cursor,'pointer');
 await page.mouse.move(at.x,at.y);

 // 4. A click on a column lists its tasks.
 const panel=page.locator('#board-column');
 at=await columnPoint(0);await page.mouse.click(at.x,at.y);await panel.waitFor({state:'visible'});
 assert.equal(await panel.locator('h2').innerText(),'Backlog');assert.equal(await panel.locator('.board-column-count').innerText(),'45 tasks');
 const listed=await panel.locator('[data-task]').evaluateAll(b=>b.map(x=>Number(x.dataset.task)));
 assert.deepEqual(listed,s.tasks.filter(t=>t.state==='backlog').map(t=>t.id),'the backlog’s tasks, in board order');
 const first=await panel.locator('[data-task]').first().evaluate(b=>({id:b.querySelector('.bc-id').textContent,title:b.querySelector('.bc-title').textContent,owner:b.querySelector('.bc-owner').textContent,colour:b.querySelector('.bc-owner').style.getPropertyValue('--owner'),badge:b.querySelector('.bc-state').textContent}));
 assert.deepEqual(first,{id:'#1',title:'QA card 01',owner:'Linus',colour:s.agents.find(a=>a.name==='Linus').color,badge:s.tasks[0].customer_status?.label||'Backlog'});
 assert.match(await panel.locator('[data-task="1"] .bc-meta').innerText(),/needed by #46/,'the hint names the task waiting for it');
 const panelBox=await panel.boundingBox(),columnAt=await columnPoint(0);assert(panelBox.x>columnAt.x,'the panel opens away from the column');
 await page.screenshot({path:`${shots}/board-column-panel.png`,clip:await page.locator('#world').boundingBox()});
 at=await columnPoint(3);await page.mouse.click(at.x,at.y);await page.waitForFunction(()=>document.querySelector('#board-column h2').textContent==='Review');
 assert.equal(await panel.locator('.board-column-count').innerText(),'1 task');assert.deepEqual(await panel.locator('[data-task]').evaluateAll(b=>b.map(x=>Number(x.dataset.task))),[review.id]);
 assert.match(await panel.locator(`[data-task="${review.id}"] .bc-meta`).innerText(),/needs #1\b/,'the hint names what it waits for');
 await panel.locator(`[data-task="${review.id}"]`).click();await page.waitForFunction(()=>document.getElementById('modal').open);
 await page.keyboard.press('Escape');await page.waitForFunction(()=>!document.getElementById('modal').open);assert(await panel.isVisible(),'Escape closes the task first; the list stays');
 await page.keyboard.press('Escape');await panel.waitFor({state:'hidden'});
 at=await columnPoint(1);await page.mouse.click(at.x,at.y);await panel.waitFor({state:'visible'});assert.equal(await panel.locator('.board-column-count').innerText(),'No tasks');
 await panel.locator('.board-column-close').click();await panel.waitFor({state:'hidden'});
 await page.mouse.click(at.x,at.y);await panel.waitFor({state:'visible'});await useDock(page,'#home-view');await panel.waitFor({state:'hidden'});
 // A monitor in view of the board opens its workstation without passing through the room: the list closes too.
 await toBoard();at=await columnPoint(1);await page.mouse.click(at.x,at.y);await panel.waitFor({state:'visible'});
 await page.mouse.move(at.x,at.y);for(let i=0;i<6;i++){await page.mouse.wheel(0,600);await page.waitForTimeout(120);}await page.waitForTimeout(500);assert(await panel.isVisible(),'zooming keeps the list');
 const monitor=await page.evaluate(async()=>{const THREE=await import('three'),{camera:{camera},activeRoom}=window.__officeSpatialTest,scene=activeRoom.parent,canvas=document.querySelector('#canvas-host canvas'),r=canvas.getBoundingClientRect(),ray=new THREE.Raycaster(),shown=o=>{for(;o;o=o.parent)if(!o.visible)return false;return true};scene.updateMatrixWorld(true);
  const screens=[];activeRoom.traverse(o=>{if(o.isMesh&&o.userData.workstation)screens.push(o)});
  for(const o of screens){const v=o.getWorldPosition(new THREE.Vector3()).project(camera);if(Math.abs(v.x)>.95||Math.abs(v.y)>.95||v.z>1)continue;const x=r.left+(v.x+1)*r.width/2,y=r.top+(1-v.y)*r.height/2;if(document.elementFromPoint(x,y)!==canvas)continue;ray.setFromCamera(new THREE.Vector2(v.x,v.y),camera);const h=ray.intersectObjects(scene.children,true).find(h=>shown(h.object));if(h?.object.userData.workstation)return {x,y,name:h.object.userData.workstation};}
  return null;});
 assert(monitor,'a monitor is in view of the board');await page.mouse.click(monitor.x,monitor.y);await page.locator('#workstation-session').waitFor();await panel.waitFor({state:'hidden'});
 await useDock(page,'#home-view');await page.waitForTimeout(600);
 await toBoard();

 // 5. A post-it: the first click frames it, the second opens it; a double-click outside goes back to the room.
 const note=await postit(review.id);at=await screen(note.x,note.y,note.z);
 const boardDistance=await page.evaluate(()=>{const {camera,controls}=window.__officeSpatialTest.camera;return camera.position.distanceTo(controls.target);});
 await page.mouse.click(at.x,at.y);await page.waitForTimeout(1200);
 assert.equal(await modalOpen(),false,'one click frames the post-it without opening it');assert.equal((await mode()).framed,review.id);
 assert.equal(await help(),`Task #${review.id} · Click again to open · Double-click outside to go back to the room`);
 const view=await page.evaluate(async n=>{const THREE=await import('three'),{camera:{camera},activeRoom}=window.__officeSpatialTest;camera.updateMatrixWorld();const c=new THREE.Vector3(n.x,n.y,n.z).add(activeRoom.position),f=new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse));
  const corners=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([dx,dy])=>c.clone().add(new THREE.Vector3(dx*.59*n.scale/2,dy*.37*n.scale/2,0)));const width=Math.abs(corners[1].clone().project(camera).x-corners[0].clone().project(camera).x)/2;
  return {distance:camera.position.distanceTo(c),inView:corners.every(p=>f.containsPoint(p)),width};},note);
 assert(view.inView,'the framed post-it is in view');assert(view.distance<2.5&&view.distance<boardDistance/4,'the camera is close to it: '+JSON.stringify({view,boardDistance}));assert(view.width>.25,'readable: it takes a quarter of the view’s width or more: '+view.width);
 await page.screenshot({path:`${shots}/board-framed-note.png`,clip:await page.locator('#world').boundingBox()});
 at=await screen(note.x,note.y,note.z);await page.mouse.click(at.x,at.y);await page.waitForFunction(()=>document.getElementById('modal').open);
 await page.keyboard.press('Escape');await page.waitForFunction(()=>!document.getElementById('modal').open);
 // Outside: a point of the view with no post-it under it.
 const outside=await page.evaluate(async()=>{const THREE=await import('three'),{camera:{camera},board}=window.__officeSpatialTest,canvas=document.querySelector('#canvas-host canvas'),r=canvas.getBoundingClientRect(),ray=new THREE.Raycaster();
  for(const [fx,fy] of [[.1,.2],[.9,.2],[.1,.8],[.9,.8],[.5,.15]]){const x=r.left+r.width*fx,y=r.top+r.height*fy;if(document.elementFromPoint(x,y)!==canvas)continue;ray.setFromCamera(new THREE.Vector2(fx*2-1,-(fy*2-1)),camera);if(!ray.intersectObjects(board.postits(),false).length)return {x,y};}return null;});
 assert(outside,'a point outside the post-it');await page.mouse.dblclick(outside.x,outside.y);await page.waitForTimeout(700);
 let m=await mode();assert(m.room&&!m.board&&m.framed===null,'a double-click outside goes back to the room: '+JSON.stringify(m));assert.match(await help(),/go back to the office$/);
 // In the room, a click on a post-it frames it too.
 await page.waitForTimeout(800);const roomNote=await postit(review.id);at=await screen(roomNote.x,roomNote.y,roomNote.z);await page.mouse.click(at.x,at.y);await page.waitForTimeout(1200);
 m=await mode();assert(m.board&&m.framed===review.id,'a click on a post-it in the room frames it: '+JSON.stringify(m));assert.equal(await modalOpen(),false);

 // 6. Dragging a post-it to another column moves it.
 await toBoard();const from=await postit(review.id);at=await screen(from.x,from.y,from.z);const to=await screen(-2.99,from.y,from.z);
 await page.mouse.move(at.x,at.y);await page.mouse.down();for(let i=1;i<=8;i++)await page.mouse.move(at.x+(to.x-at.x)*i/8,at.y,{steps:2});await page.mouse.up();
 await page.waitForTimeout(300);assert.deepEqual(moves.map(m=>({id:m.id,state:m.state})),[{id:review.id,state:'todo'}],'the drop moves the task to To do');assert.equal(await modalOpen(),false);assert.equal((await mode()).framed,null,'a drag does not frame');

 // 2 (continued). 125 backlog cards: the smallest post-its, then pages. An open list follows the board.
 at=await columnPoint(0);await page.mouse.click(at.x,at.y);await panel.waitFor({state:'visible'});assert.equal(await panel.locator('.board-column-count').innerText(),'45 tasks');
 extra=80;await page.waitForFunction(()=>window.__officeSpatialTest.board.postits().length>70,null,{timeout:8000});await page.waitForTimeout(300);
 assert.equal(await panel.locator('.board-column-count').innerText(),'125 tasks','the open list follows the board');assert.equal(await panel.locator('[data-task]').count(),125);
 await page.keyboard.press('Escape');await panel.waitFor({state:'hidden'});
 l=await layout();assert.equal(l.by[0].length,72,'a page of the smallest post-its');assert(l.by[0].every(m=>m.s===.5));assert(l.paging,'the paging controls show for the overflow');assert.match(l.label,/^Page 1 of 2/);
 await page.locator('#next-page').click();await page.waitForTimeout(200);l=await layout();assert.equal(l.by[0].length,53,'the rest on page 2');
 assert.deepEqual(errors,[]);
 console.log('PASS the board heading is the project title and the latest note is on a two-line notes card; crowded columns shrink their post-its before paging; a column shows its name and count on hover after 150 ms and lists its tasks on click (count, owner colour, state, dependencies; an entry opens the task; Escape, × and leaving close it); a click on a post-it frames it, a second opens it, a double-click outside goes back to the room; dragging still moves a task');
}finally{await browser?.close();server.kill();}
