import {useDock} from './office-views.mjs';
// Room collaboration: a manager check-in (event kind 'checkin') is its own labelled, accented message that never
// folds, and shows on the manager's name card for 10 s when it arrives; consecutive messages from one speaker within
// three minutes sit under one speaker pill; a task's owned_paths show on its card and as "owned" IDE badges, and
// nothing shows when they are not declared; a check-in in the owner's trace is a distinct Session entry between turns.
import {fetchState,serveLight} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});
let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString().trim())));server.once('exit',c=>reject(Error('Fixture exited '+c)))});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const t0=Date.now()-10*60*1000,at=s=>new Date(t0+s*1000).toISOString();
 const long=Array.from({length:12},(_,i)=>`Step ${i+1}: stop rewriting game.js; move the level loader into js/levels/.`).join('\n\n');
 const say=(id,s,text,extra={})=>({id,kind:'agent',agent:'Linus',text,time:at(s),...extra});
 const history=[say('g1',0,'Starting the level loader.'),say('g2',30,'The loader reads level files now.'),say('g3',60,'Sending the asset list to Ada.',{recipient:'Ada'}),say('g4',300,'Back after a break: the loader tests pass.'),
  {id:'checkin-1',kind:'checkin',agent:'Theo',text:long,task_id:1,run_id:'live-run',time:at(320)},say('g5',330,'Understood, splitting it now.')];
 const live={id:'checkin-live',kind:'checkin',agent:'Theo',text:'Linus, pause the boss fight and finish the loader first.',task_id:1,run_id:'live-run'};
 let injectLive=false,declareOwnership=true;
 const files=[{path:'index.html',bytes:120,modified:1},{path:'src/game.js',bytes:300,modified:1},{path:'js/levels/one.js',bytes:80,modified:1},{path:'js/levelsX.js',bytes:10,modified:1}];
 await page.route('**/api/files*',route=>route.fulfill({json:{files,truncated:false}}));
 await page.route('**/api/artifact-text*',route=>route.fulfill({contentType:'text/plain',body:'export const ready = true;\n'}));
 const light=await serveLight(page);await page.route('**/api/state*',async route=>{const response=await fetchState(route),state=await response.json(),task=state.tasks.find(t=>t.id===1);
  task.owner='Linus';if(declareOwnership)task.owned_paths=['src/game.js','js/levels/'];
  state.events=[...(state.events||[]),...history];
  if(injectLive){live.time??=new Date().toISOString();state.events.push(live);}
  state.runs.push({id:'live-run',agent:'Linus',task_id:1,task_version:task.version,kind:'task',status:'running',activity:'Thinking',created:at(0),steps:2,configuration:{model:'fixture',reasoning:'off',turn_limit:50},trace:[
   {kind:'request',text:'Build the level loader.',time:at(0)},{kind:'response',text:'I will rewrite game.js.',time:at(10)},
   {kind:'tool_call',name:'read_file',tool_call_id:'r1',arguments:{path:'src/game.js'},time:at(11)},{kind:'tool_result',name:'read_file',tool_call_id:'r1',text:'File: /w/src/game.js (1 lines)\n\n1: export const ready = true;',time:at(12)},
   {kind:'checkin',agent:'Theo',text:'Split the loader into js/levels/ instead of rewriting game.js.',time:at(320)},
   {kind:'response',text:'Understood, splitting it now.',time:at(330)}]});
  await route.fulfill({response,json:light(state)});});
 await page.goto(`http://127.0.0.1:${port}`);
 const item=id=>page.locator(`#room-chat [data-event-id="${id}"]`);
 await item('checkin-1').waitFor();
 await page.waitForFunction(()=>document.querySelector('#room-chat [data-event-id="g4"]')?.dataset.measured);
 // The check-in names who checked in on whom (the task's owner), is accented, and is never folded, even when long.
 assert.equal(await item('checkin-1').locator('.meta .name').innerText(),'Theo');assert.match(await item('checkin-1').locator('.checkin-label').innerText(),/^check-in → linus$/i);
 const checkin=()=>item('checkin-1').evaluate(el=>{const body=el.querySelector('.checkin-message'),cs=getComputedStyle(el.querySelector('.msg'));return {foldable:el.classList.contains('foldable'),toggle:!!el.querySelector('.message-toggle'),shown:body.clientHeight,full:body.scrollHeight,line:parseFloat(getComputedStyle(body).lineHeight),border:cs.borderLeftWidth,color:cs.borderLeftColor}});
 let c=await checkin();
 assert(!c.foldable&&!c.toggle,'never folded: '+JSON.stringify(c));assert(c.shown>=c.full-1&&c.shown>c.line*6,'shown whole: '+JSON.stringify(c));
 assert.equal(c.border,'2px');assert.notEqual(c.color,'rgba(0, 0, 0, 0)');
 await page.waitForTimeout(1800);
 c=await checkin();assert(!c.foldable&&c.shown>=c.full-1,'still whole after polls');
 // Consecutive same-speaker messages within three minutes share one speaker pill; a gap or a check-in starts a new one.
 const rows=await page.evaluate(()=>['g1','g2','g3','g4','g5'].map(id=>{const el=document.querySelector(`#room-chat [data-event-id="${id}"]`);return {continued:el.classList.contains('continued'),pills:el.querySelectorAll('.meta .name:not(.again)').length,meta:el.querySelector('.meta').textContent}}));
 assert.deepEqual(rows.map(r=>r.continued),[false,true,true,false,false],JSON.stringify(rows));
 assert.deepEqual(rows.map(r=>r.pills),[1,0,0,1,1]);
 assert.match(rows[2].meta,/→ Ada/,'a changed recipient stays visible');assert.doesNotMatch(rows[1].meta,/→/);
 const gap=await page.evaluate(()=>{const a=document.querySelector('#room-chat [data-event-id="g1"]').getBoundingClientRect(),b=document.querySelector('#room-chat [data-event-id="g2"]').getBoundingClientRect();return b.top-a.bottom});
 assert(gap<2,'continued messages sit directly under their group: '+gap);
 // A check-in already in the first state does not pop up; one that arrives shows on Theo's card for 10 s.
 assert.equal(await page.locator('.agent-card.checking-in').count(),0);
 injectLive=true;
 await page.waitForFunction(()=>[...document.querySelectorAll('.agent-card.checking-in')].some(c=>c.textContent.includes('pause the boss fight')),null,{timeout:6000});
 const shownAt=Date.now();
 const card=await page.locator('.agent-card.checking-in').evaluate(c=>({label:c.querySelector('.speech').dataset.checkin,before:getComputedStyle(c.querySelector('.speech'),'::before').content,name:c.querySelector('.agent-label').textContent}));
 assert.equal(card.label,'Check-in · Theo → Linus');assert.match(card.before,/Check-in · Theo → Linus/);assert.match(card.name,/Theo/);
 await page.waitForFunction(()=>{const c=document.querySelector('.agent-card.checking-in');return !c.hidden&&c.querySelector('.agent-speech-region').getBoundingClientRect().height>20},null,{timeout:3000});
 await item('checkin-live').waitFor();
 await page.waitForFunction(()=>!document.querySelector('.agent-card.checking-in'),null,{timeout:15000});
 assert(Date.now()-shownAt>=8000,'shown for about 10 s: '+(Date.now()-shownAt));
 // Owned paths on the task card.
 await useDock(page,'#find-task');await page.getByRole('button',{name:/#1 QA card 01/}).click();
 await page.locator('#task-brief .brief-owns').waitFor();
 assert.equal(await page.locator('#task-brief .brief-owns').innerText(),'Owns: src/game.js, js/levels/');
 await page.keyboard.press('Escape');
 await useDock(page,'#find-task');await page.getByRole('button',{name:/#2 QA card 02/}).click();
 await page.locator('#task-brief').waitFor();assert.equal(await page.locator('#task-brief .brief-owns').count(),0,'not declared: no text');
 await page.keyboard.press('Escape');
 // Session: the check-in in the owner's trace is its own entry between turns.
 await page.getByRole('button',{name:/Talk to Linus/}).evaluate(e=>e.click());await page.locator('#visit-screen').click();
 await page.locator('#session-log .session-entry.kind-checkin').waitFor();
 const log=await page.locator('#session-trace').evaluate(el=>({order:[...el.children].map(x=>x.classList.contains('session-turn')?'turn':x.classList.contains('kind-checkin')?'checkin':x.className),labels:[...el.querySelectorAll('.turn-label')].map(x=>x.textContent),checkin:el.querySelector('.kind-checkin').textContent}));
 assert.deepEqual(log.order,['session-entry kind-request','turn','checkin','turn'],JSON.stringify(log));
 assert.deepEqual(log.labels,['Turn 1','Turn 2']);assert.match(log.checkin,/Check-in\s*from Theo[\s\S]*Split the loader/);
 // IDE: files under an owned path carry an "owned" badge; a sibling with a matching prefix does not.
 await page.locator('[data-screen-tab="inputs"]').click();
 assert.match(await page.locator('#screen-inputs .brief-owns').innerText(),/Owns: src\/game\.js, js\/levels\//);
 await page.locator('[data-screen-tab="desk"]').click();
 await page.locator('.ide-explorer .ide-file').first().waitFor();
 const owned=p=>page.locator(`.ide-file[data-path="${p}"] .ide-badge.owned`).count();
 assert.equal(await owned('src/game.js'),1);assert.equal(await owned('js/levels/one.js'),1);assert.equal(await owned('js/levelsX.js'),0);assert.equal(await owned('index.html'),0);
 declareOwnership=false;
 await page.waitForFunction(()=>document.querySelector('.ide-explorer .ide-file')&&!document.querySelector('.ide-badge.owned'),null,{timeout:6000});
 await page.locator('[data-screen-tab="inputs"]').click();
 await page.waitForFunction(()=>document.querySelector('#screen-inputs .ws-task')&&!document.querySelector('#screen-inputs .brief-owns'),null,{timeout:6000});
 assert.deepEqual(errors,[]);
 console.log('PASS: check-ins are labelled, accented and never folded; a new one shows on Theo\'s card for 10 s; same-speaker runs share one pill; owned paths show on the task card and as IDE badges, and nothing when undeclared; a trace check-in stands between turns.');
}finally{await browser?.close();server.kill()}
