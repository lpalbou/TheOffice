import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise(r=>server.stdout.once('data',b=>r(Number(b.toString()))));
 browser=await chromium.launch({channel:'chrome'});
 const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
 const base=`http://127.0.0.1:${port}`,fixture=await(await page.request.get(base+'/api/state')).json();
 let current={...fixture,tasks:[],attention:[],runs:[],events:[{id:'speech',agent:'Linus',kind:'agent',text:'We will check the repair together.',time:new Date().toISOString()}],meetings:[],agents:fixture.agents.map(a=>({...a,busy:false,target:null,partner:null,bubble:'',state:'idle'}))};
 current.agents.find(a=>a.name==='Linus').x=-1.6;current.agents.find(a=>a.name==='Linus').z=.3;
 current.agents.find(a=>a.name==='Riley').x=1.6;current.agents.find(a=>a.name==='Riley').z=.3;
 for(const [name,partner] of [['Linus','Riley'],['Riley','Linus']])Object.assign(current.agents.find(a=>a.name===name),{partner,bubble:'Let’s check this repair together.',run_kind:'meeting'});
 await page.route('**/api/state',r=>r.fulfill({contentType:'application/json',body:JSON.stringify(current)}));
 await page.addInitScript(()=>{window.__officeSpatialTest={};});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(base);await page.locator('.speech:visible').first().waitFor();await page.waitForTimeout(1000);
 for(const name of ['Linus','Riley']){
  const metrics=await page.evaluate(name=>{const f=window.__officeSpatialTest.figures.get(name),other=window.__officeSpatialTest.figures.get(f.data.partner),l=f.label.getBoundingClientRect(),b=f.bubble.getBoundingClientRect(),desired=Math.atan2(other.g.position.x-f.g.position.x,other.g.position.z-f.g.position.z);return {gap:l.top-b.bottom,angle:Math.atan2(Math.sin(desired-f.g.rotation.y),Math.cos(desired-f.g.rotation.y)),tail:getComputedStyle(f.bubble,'::before').content,shared:f.label.parentElement===f.bubble.parentElement.parentElement,border:getComputedStyle(f.bubble).borderTopColor};},name);
  assert(Math.abs(metrics.angle)<.01,`${name} must face partner`);assert(Math.abs(metrics.gap)<1,`${name} message and nameplate must be joined: ${metrics.gap}`);assert.equal(metrics.tail,'none');assert(metrics.shared,'Message and label belong to one card');
 }
 const color=await page.locator('#room-chat .room-message p').evaluate(e=>getComputedStyle(e).color);
 assert.equal(color,await page.locator('#room-chat .meta b').evaluate(e=>getComputedStyle(e).color));
 await page.screenshot({path:'test-results/conversation-scene.png'});
 await page.emulateMedia({reducedMotion:'no-preference'});
 current.agents.find(a=>a.name==='Linus').bubble='';
 await page.waitForFunction(()=>!window.__officeSpatialTest.figures.get('Linus').card.classList.contains('has-message'));
 const fading=await page.evaluate(()=>{const f=window.__officeSpatialTest.figures.get('Linus');return {height:f.speechRegion.offsetHeight,text:f.bubble.textContent,inert:f.speechRegion.inert}});
 assert(fading.height>0,'Message must animate closed instead of disappearing');assert(fading.text.length>0);assert(fading.inert);
 await page.waitForTimeout(500);assert.equal(await page.evaluate(()=>window.__officeSpatialTest.figures.get('Linus').speechRegion.offsetHeight),0);
 current.agents.find(a=>a.name==='Linus').bubble='The message and nameplate now share one card.';
 await page.waitForFunction(()=>window.__officeSpatialTest.figures.get('Linus').card.classList.contains('has-message'));
 await page.waitForTimeout(150);
 assert(await page.evaluate(()=>{const f=window.__officeSpatialTest.figures.get('Linus');return f.speechRegion.offsetHeight>0&&f.speechRegion.offsetHeight<f.bubble.scrollHeight}),'Message must animate open');
 await page.waitForTimeout(450);await page.emulateMedia({reducedMotion:'reduce'});

 // Stopped internal work gets a visible gesture, but opening it stays in the room.
 current={...current,agents:current.agents.map(a=>({...a,partner:null,bubble:''})),tasks:[{...fixture.tasks[0],state:'review',team_hold:'Missing evidence',review:{status:'blocked'}}]};
 await page.locator('.agent-label.verification-blocked').waitFor();
 assert(await page.evaluate(()=>window.__officeSpatialTest.figures.get('Theo').g.children.find(o=>o.userData.arm>0).rotation.z>1.5));
 await page.locator('#project-activity').click();await page.locator('#room-panel.recovery-focus').waitFor();assert.equal(await page.locator('#modal').evaluate(e=>e.open),false);
 // Active recovery opens the meeting; it never asks for customer acceptance.
 current={...current,meetings:[{kind:'verification_recovery',a:'Linus',b:'Riley',status:'arriving',task_id:current.tasks[0].id}]};
 await page.getByText('The team is resolving an issue',{exact:true}).waitFor();await page.locator('#project-activity').click();assert.match(await page.locator('#view-help').textContent(),/Linus and Riley/);assert.equal(await page.locator('#modal').evaluate(e=>e.open),false);
 current={...current,tasks:[],meetings:[]};await page.locator('#project-activity.idle').waitFor();await page.waitForTimeout(100);
 assert(await page.evaluate(()=>window.__officeSpatialTest.figures.get('Theo').g.children.find(o=>o.userData.arm>0).rotation.z<.2));assert.equal(await page.locator('.verification-blocked').count(),0);assert.deepEqual(errors,[]);
 console.log('PASS reciprocal gaze, unified animated speaker cards, message colors, issue gesture cleanup and recovery without customer dialogs');
}finally{await browser?.close();server.kill();}
