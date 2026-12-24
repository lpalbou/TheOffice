import {openOffice,useDock} from './office-views.mjs';
// The office on a phone (400×860, Chrome and WebKit; tests/serve_fixture.py --paused):
// 1. no horizontal page scroll in the room, in the office, with the workspace sheet open, in the dialogs and the chat;
// 2. the header wraps: the brand and the actions (icons) on the first row, the room selector centred under them;
// 3. the dock scrolls sideways inside the view, within 16px gutters;
// 4. the workspace is a bottom sheet folded to its rail (each section's count) by default, even when the panel was left
//    open on a wider screen; it opens and folds again;
// 5. the footer keeps Powered by AbstractCore;
// 6. Room settings, Connections and the acceptance test fit the viewport with 16px gutters and their primary actions
//    reachable; the chat keeps 16px gutters.
// Screenshots (OFFICE_SHOTS or test-results): phone-header.png, phone-room.png, phone-sheet.png, phone-acceptance.png.
import {chromium,webkit} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
const shots=process.env.OFFICE_SHOTS||'test-results';mkdirSync(shots,{recursive:true});
const server=spawn('.venv/bin/python',['tests/serve_fixture.py','--paused'],{stdio:['ignore','pipe','inherit']});
const W=400,H=860,GUTTER=16;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 for(const [name,type,options] of [['Chrome',chromium,{channel:'chrome'}],['WebKit',webkit,{}]]){
  const browser=await type.launch({headless:true,...options});
  try{
   const page=await browser.newPage({viewport:{width:W,height:H}}),errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(15000);
   await page.addInitScript(()=>{window.__officeSpatialTest={};localStorage.setItem('office-workspace','open')});await page.goto(base);await page.locator('.agent-label:visible').first().waitFor();await page.waitForTimeout(1200);
   const shot=file=>name==='Chrome'?page.screenshot({path:`${shots}/${file}`}):null;
   const noSideScroll=async where=>{const m=await page.evaluate(()=>({doc:document.documentElement.scrollWidth,body:document.body.scrollWidth,x:scrollX,inner:innerWidth}));assert(m.doc<=m.inner&&m.body<=m.inner&&m.x===0,`${name} ${where}: no horizontal page scroll `+JSON.stringify(m));};
   const box=sel=>page.locator(sel).evaluate(e=>{const r=e.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height};});
   const within=(r,label)=>assert(r.left>=GUTTER-.5&&r.right<=W-GUTTER+.5,`${name} ${label}: inside the 16px gutters `+JSON.stringify(r));
   await noSideScroll('the room');

   // 2. Header: brand and actions, then the room selector centred under them.
   const brand=await box('header .brand'),nav=await box('header nav'),room=await box('header .project-control');
   assert(room.top>=Math.max(brand.bottom,nav.bottom)-1,`${name}: the selector is under the brand row`);assert(Math.abs(brand.top-nav.top)<12,`${name}: brand and actions share a row`);
   assert(Math.abs((room.left+room.right)/2-W/2)<2,`${name}: the selector is centred`);within(room,'the selector');assert(brand.left>=GUTTER-.5&&nav.right<=W-GUTTER+.5,`${name}: header gutters`);
   assert.deepEqual(await page.locator('header nav button').evaluateAll(b=>b.filter(x=>x.offsetParent).map(x=>[...x.querySelectorAll('span')].every(s=>getComputedStyle(s).display==='none'))).then(a=>a.every(Boolean)),true,`${name}: the actions are icons`);
   if(name==='Chrome')await page.screenshot({path:`${shots}/phone-header.png`,clip:{x:0,y:0,width:W,height:Math.ceil(room.bottom+10)}});

   // 3. The dock scrolls inside the view.
   const dock=await box('.view-tools');within(dock,'the dock');
   const scrolled=await page.locator('.view-tools').evaluate(el=>{const wide=el.scrollWidth>el.clientWidth+1;el.scrollLeft=el.scrollWidth;return {wide,left:el.scrollLeft};});
   assert(scrolled.wide&&scrolled.left>0,`${name}: the dock scrolls sideways `+JSON.stringify(scrolled));
   const last=await page.locator('.view-tools button:visible').last().evaluate(e=>e.getBoundingClientRect().right);assert(last<=dock.right+.5,`${name}: the last dock button scrolls into the dock`);
   await page.locator('.view-tools').evaluate(el=>{el.scrollLeft=0});await noSideScroll('the dock scrolled');

   // 4 and 5. The workspace: a folded bottom rail with counts; the sheet opens and folds; the footer keeps Powered by.
   assert(await page.locator('aside').evaluate(a=>a.classList.contains('collapsed')),`${name}: the workspace starts folded, though it was left open on a wider screen`);
   const rail=await box('aside');assert(Math.abs(rail.bottom-H)<1&&rail.height<=64&&rail.left<=0.5&&rail.right>=W-.5,`${name}: the rail is a bar at the bottom `+JSON.stringify(rail));
   const counts=await page.evaluate(()=>['room-count','event-count','dm-count'].map(id=>document.getElementById(id).textContent));
   assert.deepEqual(await page.locator('.workspace-rail [data-section] small').allInnerTexts(),counts,`${name}: the rail's counts`);
   for(const b of await page.locator('.workspace-rail [data-section]').all())within(await b.evaluate(e=>{const r=e.getBoundingClientRect();return {left:r.left,right:r.right};}),'a rail button');
   const powered=await box('.scene-footer .powered-by');assert(powered.width>0&&powered.right<=W-GUTTER+.5&&powered.bottom<=rail.top+.5,`${name}: Powered by is in the footer `+JSON.stringify(powered));
   assert.match(await page.locator('.scene-footer .powered-by').innerText(),/Powered by\s*AbstractCore/);
   await shot('phone-room.png');
   await page.locator('#workspace-toggle').click();await page.locator('#room-panel').waitFor();
   const sheet=await box('aside');assert(sheet.height>=300&&Math.abs(sheet.bottom-H)<1&&sheet.left<=.5&&sheet.right>=W-.5,`${name}: the sheet opens from the bottom `+JSON.stringify(sheet));
   assert.equal(await page.locator('#workspace-toggle').getAttribute('aria-expanded'),'true');await noSideScroll('the sheet');await shot('phone-sheet.png');
   await page.locator('#workspace-toggle').click();await page.waitForFunction(()=>document.querySelector('aside').classList.contains('collapsed'));
   await page.locator('.workspace-rail [data-section="events-panel"]').click();await page.locator('#events-panel .feed').waitFor();assert(await page.locator('#events-panel').evaluate(d=>d.open),`${name}: a rail section opens the sheet at it`);
   await page.locator('#workspace-toggle').click();await page.waitForFunction(()=>document.querySelector('aside').classList.contains('collapsed'));

   // 1. The office overview.
   await openOffice(page);await page.waitForTimeout(1600);await noSideScroll('the office');
   await useDock(page,'#home-view');await page.waitForTimeout(1000);

   // 6. Dialogs: 16px gutters, no sideways scroll, the primary action reachable.
   const dialog=async(label,primary)=>{
    await page.locator('#modal[open]').waitFor();await page.waitForTimeout(300);const m=await box('#modal');within(m,label);assert(m.top>=0&&m.bottom<=H,`${name} ${label}: fits the height `+JSON.stringify(m));
    const body=await page.locator('#modal-body').evaluate(b=>({scroll:b.scrollWidth,client:b.clientWidth}));assert(body.scroll<=body.client+1,`${name} ${label}: no sideways scroll inside `+JSON.stringify(body));await noSideScroll(label);
    const action=page.locator(primary).first();await action.scrollIntoViewIfNeeded();const a=await action.evaluate(e=>{const r=e.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom};});
    assert(a.top>=0&&a.bottom<=H&&a.left>=GUTTER-.5&&a.right<=W-GUTTER+.5,`${name} ${label}: ${primary} is reachable `+JSON.stringify(a));
    const hitTop=await action.evaluate(e=>{const r=e.getBoundingClientRect(),el=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return e.contains(el)||el?.closest('label')?.contains(e)||e.closest('label')?.contains(el);});assert(hitTop,`${name} ${label}: ${primary} is not covered`);
   };
   const closeDialog=async()=>{await page.locator('#modal .modal-header button').click();await page.waitForFunction(()=>!document.getElementById('modal').open);};
   await page.locator('#room-settings').click();await dialog('Room settings','#save-room-theme');await dialog('Room settings','#pause-room');await closeDialog();
   await page.locator('#settings').click();await dialog('Connections','#modal-body button.primary');await closeDialog();
   await page.locator('#project-activity.customer').click();await page.locator('.uat').waitFor();await dialog('the acceptance test','#decision-accept');await dialog('the acceptance test','iframe[title="Result to review"]');
   await page.locator('#uat-decision').scrollIntoViewIfNeeded();await shot('phone-acceptance.png');await closeDialog();
   // The chat.
   await page.locator('.agent-label').filter({hasText:'Ada'}).evaluate(e=>e.click());await page.locator('#chat:not([hidden])').waitFor();await page.waitForTimeout(1300);
   within(await box('#chat'),'the chat');await noSideScroll('the chat');
   assert.deepEqual(errors,[]);
   console.log(`PASS ${name} at 400×860: no horizontal page scroll; the header wraps with the room selector centred under the brand; the dock scrolls inside 16px gutters; the workspace is a folded bottom rail with counts that opens as a sheet; Powered by stays in the footer; Room settings, Connections, the acceptance test and the chat fit with their actions reachable`);
  }finally{await browser.close();}
 }
}finally{server.kill();}
