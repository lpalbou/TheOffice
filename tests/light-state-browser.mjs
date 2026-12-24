import {openOffice,useDock} from './office-views.mjs';
// The light office state (0350) on a room after days of work (tests/serve_fixture.py --heavy: 1,000 history entries per
// teammate, 150 runs of 200 trace entries, 4,000 events, about 20 MB saved, and a light room beside it):
// 1. /api/state stays under 300 KB: runs without traces, teammates without histories, the newest 300 events;
// 2. a teammate's conversation shows their whole history, fetched when the chat opens, oldest entry included; a message
//    sent shows with the entries fetched after those already there, and the "queued" tag follows the state;
// 3. the workstation's Session shows the whole trace of a 200-entry run, fetched when the run is shown, and Theo's
//    desk lists the check-ins he gave across every run (from the state, never every run's trace);
// 4. Events shows the newest 300 events and "Load earlier" puts the 300 before them above;
// 5. in the office a click on a room says "Entering…" on its label at once (under 100 ms) and the room is there in
//    under 2 s, both ways (into the light room and back into the heavy one); a refused switch puts the label back and
//    the toast says why;
// 6. the page polls with the ETag of the state it has (If-None-Match), keeps its state on a 304, and polls every 5 s
//    while the tab is hidden, at once when it shows again.
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {fetchState} from './light-routes.mjs';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py','--heavy'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const requests=[];page.on('request',r=>{const u=new URL(r.url());if(u.pathname.startsWith('/api/'))requests.push(u.pathname+u.search);});
 // 1. The polled state.
 const response=await page.request.get(base+'/api/state'),body=await response.body(),state=JSON.parse(body);
 assert(body.length<300_000,`the polled state is ${body.length} bytes`);assert.equal(response.headers()['content-encoding'],'gzip','the state is gzipped for a client that accepts it');
 assert(state.runs.length>=150&&state.runs.every(r=>!('trace' in r))&&state.runs.find(r=>r.id==='heavy-run-147').trace_length===200,'runs without traces');
 // The day's records are the team's: the customer's delegate, in a room that has her, has no conversation.
 assert(state.agents.every(a=>!('history' in a)&&(a.history_length>=1000||a.name==='Cleo')),'teammates without histories');
 assert.equal(state.events.length,300);assert(state.events_total>=4000);
 // In-page clocks for the room click: the click (capturing, before the label's own handler), the label saying
 // Entering…, and the room's name in the header (the state of the room has arrived).
 await page.addInitScript(()=>{window.__officeSpatialTest={};window.__clock={};
  document.addEventListener('click',e=>{if(e.target.closest?.('.room-label'))window.__clock.click=performance.now();},true);
  new MutationObserver(()=>{const c=window.__clock;if(c.click&&!c.entering&&document.querySelector('.room-label.entering')?.textContent.includes('Entering…'))c.entering=performance.now();if(c.click&&!c.arrived&&c.target&&document.querySelector('#project-switch .room-name')?.textContent===c.target)c.arrived=performance.now();}).observe(document,{subtree:true,childList:true,attributes:true,characterData:true});});
 await page.goto(base);await page.locator('.agent-label:visible').first().waitFor();await page.waitForTimeout(1200);
 assert(!requests.some(r=>r.startsWith('/api/history')||r.startsWith('/api/run')),'nothing heavy is fetched before a view shows it');
 // 2. The conversation, fetched when it opens.
 await page.getByRole('button',{name:/Talk to Linus/}).click();const chat=page.locator('#chat-history');
 await chat.getByText('HEAVY-OLDEST Linus: where does the level loader stand?').waitFor({timeout:15000});
 await chat.getByText('Linus · note 999: module 13 loads its level; the next module follows.').waitFor();
 assert(await chat.locator('.chat-entry').count()>=500,'every entry of the history is in the conversation');
 assert(requests.some(r=>r.startsWith('/api/history?agent=Linus&after=0')),'the history is fetched from its first entry');
 await page.locator('#chat-input').fill('HEAVY-NEW: is the loader done?');await page.locator('#chat-input').press('Enter');
 await chat.getByText('HEAVY-NEW: is the loader done?').waitFor({timeout:10000});
 assert(requests.some(r=>r.startsWith('/api/history?agent=Linus&after=1000')),'a new message comes with the entries after those already here');
 await page.route('**/api/state',async route=>{const response=await fetchState(route),s=await response.json();s.agents.find(a=>a.name==='Linus').queued_entries=['heavy-Linus-0000'];await route.fulfill({response,json:s});});
 const oldest=chat.locator('[data-chat-key="heavy-Linus-0000"]');await oldest.locator('.queued-tag').waitFor({timeout:5000});
 await page.unroute('**/api/state');await oldest.locator('.queued-tag').waitFor({state:'detached',timeout:5000});
 // 3. A 200-entry run in the workstation's Session.
 await page.locator('#visit-screen').click();await page.locator('#workstation-session').waitFor();await page.locator('#session-run').selectOption('heavy-run-147');
 const trace=page.locator('#session-trace');await trace.getByText('HEAVY-TRACE-END 147').waitFor({timeout:15000});
 assert.match(await trace.innerText(),/HEAVY-REQUEST 147/);assert.equal(await trace.locator('details.session-tool').count(),66,'every tool call of the run');
 assert(requests.some(r=>r.startsWith('/api/run?id=heavy-run-147')));
 await page.locator('#close-session').click();await page.waitForTimeout(500);
 // The check-ins Theo gave across every run, listed on his desk from the state (the newest 8 of his 30).
 await page.route('**/api/state',async route=>{const response=await fetchState(route),s=await response.json();s.attention=[];await route.fulfill({response,json:s});});await page.waitForTimeout(1200);
 await page.getByRole('button',{name:/Talk to Theo/}).click();await page.locator('#visit-screen').click();await page.locator('[data-screen-tab="desk"]').click();
 const given=page.locator('#screen-desk .ws-card',{hasText:'Check-ins given'});await given.waitFor({timeout:10000});
 assert.match(await given.innerText(),/latest 8 of 30/);assert.match(await given.locator('li').first().innerText(),/→ Linus[\s\S]*HEAVY-CHECKIN 147: split the loader by level\./);
 await page.locator('#close-session').click();await page.unroute('**/api/state');await page.waitForTimeout(500);
 // 4. Events: the newest 300, then Load earlier.
 await page.locator('#events-panel > summary').click();const events=page.locator('#events .feed-item');
 await page.waitForFunction(()=>document.querySelectorAll('#events .feed-item').length===300);
  assert(Number(await page.locator('#event-count').innerText())>=4000,'the count is every event of the room');
 const newest=await events.last().getAttribute('data-event-id'),earlier=page.locator('#events .feed-earlier');assert.equal(await earlier.innerText(),'Load earlier');
 await earlier.click();await page.waitForFunction(()=>document.querySelectorAll('#events .feed-item').length===600);
 const ids=await events.evaluateAll(nodes=>nodes.map(n=>n.dataset.eventId));
 assert.equal(ids.at(-1),newest,'the newest event stays last');assert(ids.slice(0,300).every(id=>id.startsWith('heavy-event-')),'older events go above');
 assert(Number(ids[0].slice(12))<Number(ids[299].slice(12)),'in their order');
 // A page that cannot load says so on the button, and the button tries again.
 await page.route('**/api/events*',route=>route.fulfill({status:503,json:{error:'busy'}}));await earlier.click();
 await page.waitForFunction(()=>document.querySelector('#events .feed-earlier')?.textContent==='Earlier events could not load · Try again');
 await page.unroute('**/api/events*');await earlier.click();await page.waitForFunction(()=>document.querySelectorAll('#events .feed-item').length===900);
 // 5. A click on a room in the office.
 const enter=async title=>{
  await openOffice(page);await page.waitForTimeout(1600);
  await page.evaluate(title=>{window.__clock={target:title};},title);
  await page.locator('.room-label',{hasText:title}).click();
  await page.waitForFunction(()=>window.__clock.arrived,null,{timeout:5000});
  const c=await page.evaluate(()=>window.__clock);return {entering:c.entering-c.click,arrived:c.arrived-c.click};
 };
 const light=await enter('Second studio');await page.waitForTimeout(800);const heavy=await enter('Interaction checks');
 console.log(`room click: Entering… after ${light.entering.toFixed(0)} ms / ${heavy.entering.toFixed(0)} ms; room there after ${light.arrived.toFixed(0)} ms (light room) / ${heavy.arrived.toFixed(0)} ms (heavy room)`);
 for(const t of [light,heavy]){assert(t.entering<100,`Entering… shows in ${t.entering} ms`);assert(t.arrived<2000,`the room is there in ${t.arrived} ms`);}
 assert.equal(await page.locator('.room-label.entering').count(),0,'no label says Entering… once the room is there');
 // While the switch is under way the label and the help line say where the office goes.
 let release;await page.route('**/api/project',async route=>{await new Promise(r=>release=r);await route.fulfill({status:503,json:{ok:false,error:'The office could not open this room right now.'}});});
 await openOffice(page);await page.waitForTimeout(1600);await page.locator('.room-label',{hasText:'Second studio'}).click();
 const label=page.locator('.room-label',{hasText:'Second studio'});assert.match(await label.innerText(),/Entering…/);assert.equal(await label.locator('.room-spin').count(),1);
 assert.equal(await page.locator('#view-help').innerText(),'Entering Second studio…');
 release();await page.locator('#toast').getByText('The office could not open this room right now.').waitFor();
 await page.waitForFunction(()=>!document.querySelector('.room-label.entering'));assert.doesNotMatch(await label.innerText(),/Entering/);
 assert.match(await page.locator('#view-help').innerText(),/The office · Click a room to enter it/);
 await page.unroute('**/api/project');await useDock(page,'#home-view');await page.waitForTimeout(1000);
 // 6. Conditional polls: the page sends the ETag of its copy, and a 304 keeps the room as it is.
 const polls=[];const onRequest=r=>{if(new URL(r.url()).pathname==='/api/state')polls.push({at:Date.now(),tag:r.headers()['if-none-match']||''});};page.on('request',onRequest);
 const tags=[];const onResponse=r=>{if(new URL(r.url()).pathname==='/api/state'&&r.status()===200)tags.push(r.headers()['etag']);};page.on('response',onResponse);
 await page.waitForTimeout(2500);
 assert(polls.length>=2&&polls.slice(1).every(p=>p.tag&&tags.includes(p.tag)),'every poll sends the ETag of a state it received: '+JSON.stringify(polls.slice(0,3)));
 await page.route('**/api/state',route=>route.fulfill({status:304,headers:{etag:tags.at(-1)}}));await page.waitForTimeout(1800);
 assert.equal(await page.locator('#project-switch .room-name').innerText(),'Interaction checks');assert.match(await page.locator('#connection-state').innerText(),/Office connected/);
 assert.equal(await page.locator('.agent-label:visible').count(),state.agents.length,'a 304 keeps the room shown');await page.unroute('**/api/state');
 // While the tab is hidden the page polls every 5 s; showing it polls at once.
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'));});
 await page.waitForTimeout(1500);polls.length=0;await page.waitForTimeout(7000);
 const gaps=polls.slice(1).map((p,i)=>p.at-polls[i].at);assert(polls.length>=1&&polls.length<=2&&gaps.every(g=>g>=4500),`hidden: ${polls.length} polls in 7 s, gaps ${gaps}`);
 const shown=Date.now();await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});document.dispatchEvent(new Event('visibilitychange'));});
 await page.waitForTimeout(400);assert(polls.some(p=>p.at>=shown&&p.at-shown<300),'showing the tab polls at once');
 await page.waitForTimeout(2000);assert(polls.filter(p=>p.at>shown).length>=3,'then every 800 ms');
 assert.deepEqual(errors,[]);
 console.log('PASS: the polled state is under 300 KB; the conversation, a 200-entry session and earlier events load on demand; a room click says Entering… at once and the room is there in under 2 s; a refused switch puts the label back and says why; polls send their ETag, a 304 keeps the room, a hidden tab polls every 5 s');
 // Closing the page first: Chrome closes a page that has shown the office in a moment, and the browser after it
 // (closing the browser with this page open waited 25 to 80 s).
 await page.close();
}finally{await browser?.close();server.kill();}
