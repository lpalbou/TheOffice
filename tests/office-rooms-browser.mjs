import {openOffice,useDock} from './office-views.mjs';
// The office and its rooms (tests/serve_fixture.py --closed: the room under test and a closed room, "Old studio"):
// 1. naming: the dock starts with Office (the overview of every room), then Room (this room), then the room's views;
//    the workstation, the prototype tablet and the wall go "back to the room";
// 2. closed rooms leave the office: not in the room list nor the overview, but under a "Archived projects (N)" toggle,
//    collapsed by default, in the room list and in the overview, each with Reopen;
// 3. Room settings closes this room after an in-page confirmation, then shows the office; the closed room being viewed
//    carries a one-line "This room is closed" banner with Reopen;
// 4. Reopen (banner, list) reopens the room and selects it.
// Screenshots: test-results/office-dock.png, office-close-room.png, office-closed-rooms.png (or OFFICE_SHOTS).
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
const shots=process.env.OFFICE_SHOTS||'test-results';mkdirSync(shots,{recursive:true});
const server=spawn('.venv/bin/python',['tests/serve_fixture.py','--closed'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const posts=[];page.on('request',r=>{if(r.method()==='POST'&&r.url().endsWith('/api/project'))posts.push(r.postDataJSON());});
 await page.addInitScript(()=>{window.__officeSpatialTest={}});await page.goto(base);await page.locator('.agent-label:visible').first().waitFor();await page.waitForTimeout(800);
 const state=async()=>(await page.request.get(base+'/api/state')).json();
 let s=await state();const here=s.project,old=s.projects.find(p=>p.title==='Old studio');
 assert(old?.closed===true&&old.status==='closed'&&!here.closed,'the fixture has a closed room beside the open one');

 // 1. The dock: Office first, then Room, then the room's views; labels as the owner named them.
 const dock=await page.locator('.view-tools > button:visible').evaluateAll(b=>b.map(x=>x.textContent.replace(/\s+\d+$/,'').trim()));
 assert.deepEqual(dock,['▦ Office','⌂ Room','▤ Task board','⊞ Architecture','◐ Designs','▣ Prototype','▱ Files','⌕','＋ Task','Couch'],'dock order and labels: '+JSON.stringify(dock));
 await page.screenshot({path:`${shots}/office-dock.png`,clip:{x:0,y:740,width:1130,height:120}});
 await openOffice(page);await page.waitForTimeout(1600);
 assert.equal(await page.locator('#rooms-overview').getAttribute('aria-pressed'),'true','Office shows the overview');
 await page.getByRole('button',{name:'⌂ Room',exact:true}).click();await page.waitForTimeout(1200);
 assert.equal(await page.locator('#rooms-overview').getAttribute('aria-pressed'),'false');assert.equal(await page.locator('#home-view').getAttribute('class'),'active','Room is the room view');
 await page.locator('.agent-label').filter({hasText:'Ada'}).evaluate(e=>e.click());await page.waitForTimeout(1200);await page.locator('#visit-screen').click();
 assert.equal((await page.locator('#close-session').textContent()).trim(),'Back to the room ×');await page.locator('#close-session').click();await page.waitForTimeout(900);
 await useDock(page,'#shared-table');assert.equal((await page.locator('#table-close').textContent()).trim(),'Back to the room ×');await page.locator('#table-close').click();await page.waitForTimeout(900);
 await useDock(page,'#home-view');await page.waitForTimeout(900);

 // 2. The closed room is out of the office: not in the room list, not a room in the overview; listed as closed.
 await page.locator('#project-switch').click();const menu=page.locator('#project-menu');await menu.waitFor();
 assert.deepEqual(await menu.locator('.project-list .enter-project strong').allTextContents(),[here.title],'the room list holds the open rooms');
 const toggle=menu.locator('.closed-rooms');assert.equal(await toggle.locator('summary').textContent(),'Archived projects (1)');assert.equal(await toggle.evaluate(d=>d.open),false,'collapsed by default');
 assert.equal(await toggle.locator('li').isVisible(),false);await toggle.locator('summary').click();assert(await toggle.getByRole('button',{name:'Restore Old studio'}).isVisible());
 await page.screenshot({path:`${shots}/office-closed-rooms.png`});
 await page.keyboard.press('Escape');
 await openOffice(page);await page.waitForTimeout(1600);
 const overview=await page.evaluate(()=>({rooms:[...window.__officeSpatialTest.roomsScene.rooms.keys()],labels:[...document.querySelectorAll('.room-label')].map(l=>l.textContent)}));
 assert(!overview.rooms.includes(old.id)&&!overview.labels.some(l=>l.includes('Old studio')),'no closed room in the overview: '+JSON.stringify(overview));
 const panel=page.locator('.office-closed');assert(await panel.isVisible(),'the overview lists closed rooms');assert.equal(await panel.locator('summary').textContent(),'Archived projects (1)');assert.equal(await panel.locator('details').evaluate(d=>d.open),false);
 await useDock(page,'#home-view');await page.waitForTimeout(1200);assert.equal(await panel.isVisible(),false,'the list belongs to the overview');

 // 3. Close this room: Room settings asks in the dialog, then the room closes and the office comes into view.
 await page.locator('#room-settings').click();await page.locator('#close-room').click();
 const ask=page.locator('#close-room-confirm');await ask.waitFor();
 assert.equal((await ask.locator('#close-room-question').innerText()).replace(/\s+/g,' ').trim(),`Archive ${here.title}? The team stops and this room becomes available for a new project. All files, tasks, decisions and history are kept. You can restore the project into an available room.`);
 await page.screenshot({path:`${shots}/office-close-room.png`});
 await page.locator('#close-room-cancel').click();assert.equal(await ask.isVisible(),false,'Keep it open cancels');assert.deepEqual(posts,[],'nothing is sent before the confirmation');
 await page.locator('#close-room').click();await page.locator('#close-room-confirmed').click();
 await page.waitForFunction(()=>document.querySelector('#rooms-overview').getAttribute('aria-pressed')==='true');
 assert.deepEqual(posts.at(-1),{id:here.id,action:'close'});s=await state();assert.equal(s.projects.find(p=>p.id===here.id).closed,true);
 assert.equal(await page.locator('#modal').evaluate(m=>m.open),false);await page.waitForTimeout(1500);
 assert.equal(await page.evaluate(()=>window.__officeSpatialTest.activeRoom.visible),false,'the closed room leaves the overview');
 assert.equal(await panel.locator('summary').textContent(),'Archived projects (2)');
 // In the room, the banner says it is closed; Reopen opens it again.
 await useDock(page,'#home-view');const banner=page.locator('#room-closed');await banner.waitFor();
 assert.equal((await banner.innerText()).replace(/\s+/g,' ').trim(),'Archived project · its room is available for new work Restore project');assert(await page.evaluate(()=>window.__officeSpatialTest.activeRoom.visible));
 await banner.getByRole('button',{name:'Restore project'}).click();await page.waitForFunction(()=>document.querySelector('#room-closed').hidden);
 assert.deepEqual(posts.at(-1),{id:here.id,action:'reopen'});assert.equal((await state()).projects.find(p=>p.id===here.id).closed,false);

 // 4. Reopen from the list: the room is open again and selected.
 // The toggle stays as it was left (open, from above).
 await page.locator('#project-switch').click();assert.equal(await menu.locator('.closed-rooms').evaluate(d=>d.open),true,'the toggle keeps its state');await menu.getByRole('button',{name:'Restore Old studio'}).click();
 await page.waitForFunction(()=>document.querySelector('#project-switch').textContent.includes('Old studio'));
 assert.deepEqual(posts.filter(p=>p.action).at(-1),{id:old.id,action:'reopen'});s=await state();assert.equal(s.project.id,old.id);assert.equal(s.projects.find(p=>p.id===old.id).closed,false);
 assert.equal(await page.locator('#room-closed').isVisible(),false);
 await page.locator('#project-switch').click();assert.equal(await menu.locator('.closed-rooms').count(),0,'no closed rooms left');
 assert.deepEqual(errors,[]);
 console.log('PASS the dock starts with Office then Room; views go back to the room; archived projects release rooms and stay listed under Archived projects; archiving asks in Room settings and shows the office; Restore reopens the saved project');
}finally{await browser?.close();server.kill();}
