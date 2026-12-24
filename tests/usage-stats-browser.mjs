// Usage statistics (0300, static/usage-stats.js) on the browser fixture, whose room has the engine's own records:
// room        the line centred in the footer says the board's tasks (46 created, 0 solved, 46 open) and the room's
//             tokens (1.8M in, 373k out) as the office reports them; its tooltip says pauses do not count.
// clock       the elapsed clock ticks while the room runs, shows the office's elapsed_seconds, stands still with a
//             "paused" badge while the room is paused, and runs again after the resume.
// teammate    the chat header shows Linus's tokens (1.2M in, 340k out) and tasks, Mara's 2 created; the profile shows
//             the same figures.
// settings    Room settings has the room's line, a row per teammate and the tasks you and the office created.
// phone       at 400 px the line wraps inside the view; the page never scrolls sideways.
// Screenshots go to USAGE_SHOTS (default test-results).
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {clock,compact} from '../src/theoffice/static/usage-stats.js';

const shots=process.env.USAGE_SHOTS||'test-results';mkdirSync(shots,{recursive:true});
assert.equal(compact(1782900),'1.8M');assert.equal(compact(372620),'373k');assert.equal(compact(999),'999');assert.equal(compact(1234),'1.2k');assert.equal(compact(999500),'1M');
assert.equal(clock(0),'0:00');assert.equal(clock(3899),'1:04');assert.equal(clock(26*3600+40*60),'26:40');

const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')));}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const state=async()=>(await page.request.get(base+'/api/state')).json();
 await page.goto(base);await page.locator('#room-stats:visible').waitFor();
 const office=await state(),usage=office.project.usage;
 assert.deepEqual([usage.tasks_created,usage.tasks_solved,usage.tasks_open,usage.input_tokens,usage.output_tokens],[46,0,46,1782900,372620]);
 assert.deepEqual(usage.created_by,{Theo:11,Mara:2,customer:3,office:30});
 assert.equal(usage.agents.Linus.input_tokens,1170000);assert.equal(office.agents.find(a=>a.name==='Linus').usage.output_tokens,339500);
 assert.equal(office.projects.find(p=>p.id===office.project.id).usage.tasks_created,46);

 // room: the line centred in the footer.
 const line=page.locator('#room-stats'),stat=name=>line.locator(`[data-stat="${name}"]`).innerText();
 assert.deepEqual([await stat('created'),await stat('solved'),await stat('open'),await stat('tokens-in'),await stat('tokens-out')],['46','0','46','1.8M','373k']);
 assert.match(await line.getAttribute('title'),/pauses and closed periods do not count/);
 const box=await line.boundingBox(),toggle=await page.locator('#room-pause').boundingBox();
 const footer=await page.locator('.scene-footer').boundingBox();assert(box.y>=footer.y&&box.y+box.height<=footer.y+footer.height+1&&Math.abs((box.x+box.width/2)-(footer.x+footer.width/2))<12,`the line sits centred in the footer: ${JSON.stringify([box,footer])}`);
 await page.screenshot({path:`${shots}/usage-room.png`});

 // clock: ticks while the room runs, from the office's elapsed_seconds.
 const seconds=async()=>Number(await page.locator('#room-stats [data-room-clock]').getAttribute('data-seconds'));
 const first=await seconds(),reported=(await state()).project.elapsed_seconds;
 assert(Math.abs(first-reported)<=3,`clock ${first}s, office ${reported}s`);
 await page.waitForTimeout(2300);const later=await seconds();
 assert(later>=first+2,`the clock ticks: ${first} → ${later}`);
 assert.equal(await page.locator('#room-stats [data-room-clock] b').innerText(),clock(later));
 assert.equal(await page.locator('#room-stats .room-clock-badge').count(),0);
 // paused: the badge, and the clock stands still.
 let r=await(await page.request.post(base+'/api/project',{data:{id:office.project.id,action:'pause'}})).json();assert(r.ok,JSON.stringify(r));
 await page.locator('#room-stats [data-room-clock][data-state="paused"] .room-clock-badge').filter({hasText:'paused'}).waitFor();
 const held=await seconds();await page.waitForTimeout(2300);
 assert.equal(await seconds(),held,'the clock stands still while the room is paused');
 const paused=(await state()).project;assert(paused.paused_at&&paused.pause_log.at(-1).from&&!paused.pause_log.at(-1).to,JSON.stringify(paused.pause_log));
 assert(Math.abs(paused.elapsed_seconds-held)<=2,`paused clock ${held}s, office ${paused.elapsed_seconds}s`);
 assert.match(await line.getAttribute('title'),/stands still while the room is paused/);
 await page.screenshot({path:`${shots}/usage-room-paused.png`,clip:{x:0,y:200,width:760,height:160}});
 r=await(await page.request.post(base+'/api/project',{data:{id:office.project.id,action:'resume'}})).json();assert(r.ok,JSON.stringify(r));
 await page.locator('#room-stats [data-room-clock][data-state="running"]').waitFor();
 const resumed=await seconds();await page.waitForTimeout(2300);
 assert(await seconds()>=resumed+2,'the clock runs again after the resume');
 assert(resumed<=held+3,`the pause did not count: ${held} → ${resumed}`);

 // teammate: the chat header and the profile.
 const openChat=async name=>{await page.locator('.agent-label').filter({hasText:name}).first().evaluate(e=>e.click());await page.waitForFunction(n=>!document.querySelector('#chat').hidden&&document.querySelector('#chat-name').textContent===n,name);};
 await openChat('Linus');await page.waitForTimeout(800);
 const chatStat=name=>page.locator(`#chat-usage [data-stat="${name}"]`).innerText();
 assert.deepEqual([await chatStat('tokens-in'),await chatStat('tokens-out'),await chatStat('created'),await chatStat('solved')],['1.2M','340k','0','0']);
 assert.match(await page.locator('#chat-usage').getAttribute('title'),/Linus in this room: 1,170,000 tokens in and 339,500 out over 2 model turns in 2 runs/);
 await page.screenshot({path:`${shots}/usage-chat-linus.png`});
 await page.locator('#profile').click();await page.locator('#modal .profile-usage').waitFor();
 const figure=name=>page.locator(`#modal .profile-usage [data-stat="${name}"]`).innerText();
 assert.deepEqual([await figure('tokens-in'),await figure('tokens-out'),await figure('created'),await figure('solved')],['1.2M','340k','0','0']);
 assert.match(await page.locator('#modal .profile-usage .hint').innerText(),/2 runs · 2 model turns/);
 await page.screenshot({path:`${shots}/usage-profile-linus.png`});
 await page.keyboard.press('Escape');await page.waitForFunction(()=>!document.querySelector('#modal').open);
 await openChat('Mara');
 await page.waitForFunction(()=>document.querySelector('#chat-usage [data-stat="created"]')?.textContent==='2');
 assert.deepEqual([await chatStat('tokens-in'),await chatStat('tokens-out'),await chatStat('solved')],['64k','8.2k','0']);
 await page.locator('#close-chat').click();

 // settings: the room's line, each teammate, the other creators.
 await page.locator('#room-settings').click();await page.locator('#room-usage').waitFor();
 // A row per teammate of this room: its five, then the customer's delegate in a room that has her.
 const team=['Theo','Ada','Linus','Mara','Riley'],names=office.agents.map(a=>a.name);
 assert.deepEqual(names,names.includes('Cleo')?[...team,'Cleo']:team);
 assert.deepEqual(await page.locator('#room-usage .usage-table tbody th').allInnerTexts(),names);
 assert.deepEqual(await page.locator('#room-usage tr[data-agent="Linus"] td').allInnerTexts(),['1.2M','340k','0','0']);
 assert.deepEqual(await page.locator('#room-usage tr[data-agent="Theo"] td').allInnerTexts(),['422k','10k','11','0']);
 assert.deepEqual([await page.locator('#room-usage [data-created-by="customer"]').innerText(),await page.locator('#room-usage [data-created-by="office"]').innerText()],['3','30']);
 assert.equal(await page.locator('#room-usage [data-stat="tokens-in"]').innerText(),'1.8M');
 const inModal=Number(await page.locator('#room-usage [data-room-clock]').getAttribute('data-seconds'));await page.waitForTimeout(1300);
 assert(Number(await page.locator('#room-usage [data-room-clock]').getAttribute('data-seconds'))>inModal,'the clock ticks in Room settings too');
 await page.locator('#room-usage').scrollIntoViewIfNeeded();await page.screenshot({path:`${shots}/usage-settings.png`});
 await page.keyboard.press('Escape');

 // phone: the line wraps inside the view.
 await page.setViewportSize({width:400,height:820});await page.waitForTimeout(900);
 const phone=await page.evaluate(()=>{const b=document.querySelector('#room-stats').getBoundingClientRect();return {left:b.left,right:b.right,width:innerWidth,scroll:document.documentElement.scrollWidth};});
 assert(phone.left>=15&&phone.right<=phone.width-15&&phone.scroll<=phone.width,JSON.stringify(phone));
 await page.screenshot({path:`${shots}/usage-phone.png`});
 assert.deepEqual(errors,[]);
 console.log('PASS room line (tasks, tokens, tooltip), elapsed clock ticks and stands still while paused, teammate chat header and profile, Room settings per teammate, phone width');
}finally{await browser?.close();server.kill();}
