// Room readability: long messages fold to five lines, names stand out, hovering a teammate highlights
// them and turns them toward the viewer, and hovering a name card shows what they last said.
import {fetchState} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});
let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString().trim())));server.once('exit',c=>reject(Error('Fixture exited '+c)))});
 const base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.__officeSpatialTest={}});
 const now=new Date().toISOString();
 const long=Array.from({length:12},(_,i)=>`Paragraph ${i+1}: the plan keeps each module small and testable.`).join('\n\n');
 await page.route('**/api/state*',async route=>{const response=await fetchState(route);const state=await response.json();
  state.events=[...(state.events||[]),{id:'long-1',kind:'agent',agent:'Mara',text:long,time:now},{id:'short-1',kind:'agent',agent:'Linus',text:'Linus last said: modules are split.',time:now}];
  await route.fulfill({response,json:state});});
 await page.goto(base);await page.locator('#room-chat [data-event-id="long-1"]').waitFor();
 const long1=page.locator('#room-chat [data-event-id="long-1"]'),short1=page.locator('#room-chat [data-event-id="short-1"]');
 await page.waitForFunction(()=>document.querySelector('#room-chat [data-event-id="long-1"]')?.classList.contains('foldable'));
 const folded=await long1.locator('.room-message').evaluate(el=>({shown:el.clientHeight,full:el.scrollHeight,line:parseFloat(getComputedStyle(el).lineHeight)}));
 assert(folded.shown<=folded.line*6+2&&folded.full>folded.shown*2,JSON.stringify(folded));
 assert.equal(await long1.locator('.message-toggle').innerText(),'Show more ↓');
 assert.equal(await short1.evaluate(el=>el.classList.contains('foldable')),false);
 await long1.locator('.message-toggle').click();
 assert.equal(await long1.evaluate(el=>el.classList.contains('expanded')),true);
 assert(await long1.locator('.room-message').evaluate(el=>el.clientHeight>=el.scrollHeight-1));
 await page.waitForTimeout(1500);// survives the next poll
 assert.equal(await long1.evaluate(el=>el.classList.contains('expanded')),true);
 assert.equal(await long1.locator('.message-toggle').innerText(),'Show less ↑');
 const name=await long1.locator('.meta .name').evaluate(el=>({text:el.textContent,color:getComputedStyle(el).color}));
 assert.equal(name.text,'Mara');assert.notEqual(name.color,'rgb(217, 225, 221)','the name carries the speaker colour; the text does not');
 // Hovering Linus's name card shows what he last said.
 const card=page.locator('.agent-card',{has:page.getByRole('button',{name:/Talk to Linus/})});
 await card.locator('.agent-label').hover();await page.mouse.move(5,995);await page.waitForTimeout(350);
 assert.equal(await page.locator('.agent-card.peeking').count(),0,'a passing pointer must not open the name card');
 await card.locator('.agent-label').hover();
 await page.waitForFunction(()=>[...document.querySelectorAll('.agent-card.peeking')].some(c=>c.textContent.includes('Linus last said')));
 await page.mouse.move(5,995);
 await page.waitForFunction(()=>!document.querySelector('.agent-card.peeking'));
 // Hovering the 3D figure highlights it and turns it toward the camera.
 const head=await page.evaluate(()=>{const {figures,camera}=window.__officeSpatialTest,f=figures.get('Ada'),v=f.g.position.clone();f.g.parent.localToWorld(v);v.y+=1.2;v.project(camera.camera);const r=document.querySelector('canvas').getBoundingClientRect();return {x:r.left+(v.x+1)/2*r.width,y:r.top+(1-v.y)/2*r.height}});
 // A pointer crossing a figure does not light it up: hover takes 250 ms of rest.
 await page.mouse.move(head.x,head.y);await page.mouse.move(5,995);await page.waitForTimeout(350);
 assert.equal(await page.evaluate(()=>window.__officeSpatialTest.figures.get('Ada').hovered3d),false,'a passing pointer must not highlight');
 await page.mouse.move(head.x,head.y);
 await page.waitForFunction(()=>window.__officeSpatialTest.figures.get('Ada').hovered3d===true);
 await page.waitForTimeout(1500);
 const look=await page.evaluate(()=>{const {figures,camera,activeRoom}=window.__officeSpatialTest,f=figures.get('Ada'),c=activeRoom.worldToLocal(camera.camera.position.clone());const want=Math.atan2(c.x-f.g.position.x,c.z-f.g.position.z),got=f.g.rotation.y;return {aura:f.aura.visible,error:Math.abs(Math.atan2(Math.sin(want-got),Math.cos(want-got)))}});
 assert(look.aura,'hover ring'); assert(look.error<0.2,'turned toward the viewer: '+look.error);
 await page.mouse.move(5,995);
 await page.waitForFunction(()=>window.__officeSpatialTest.figures.get('Ada').hovered3d===false);
 assert.deepEqual(errors,[]);
 console.log('PASS: long room messages fold to five lines and unfold (surviving polls); short ones never fold; names are highlighted; name-card hover shows the last message; figure hover highlights and turns toward the viewer.');
}finally{await browser?.close();server.kill()}
