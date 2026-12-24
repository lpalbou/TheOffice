import {openOffice} from './office-views.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1110,height:996},deviceScaleFactor:2}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.__officeSpatialTest={}});
 await page.goto(base);await page.locator('#room-settings').click();
 await page.locator('#room-name').fill('Renamed studio');
 await page.getByRole('switch',{name:'Program network access'}).click();
 await page.waitForTimeout(180);assert.equal(await page.locator('#room-network').innerText(),'ON');await page.locator('.network-access').screenshot({path:'/tmp/office-network-settings.png'});
 await page.locator('#save-room-theme').click();
 await page.getByText('Room settings saved.',{exact:true}).waitFor();
 await page.reload();await page.locator('#room-settings').click();
 assert.equal(await page.locator('#room-name').inputValue(),'Renamed studio');
 assert.equal(await page.locator('#room-network').getAttribute('aria-checked'),'true');
 await page.locator('#room-network').focus();await page.locator('#room-network').press('Space');assert.equal(await page.locator('#room-network').innerText(),'OFF');await page.locator('#save-room-theme').click();
 await page.getByText('Room settings saved.',{exact:true}).waitFor();
 await page.getByRole('button',{name:'Close dialog',exact:true}).click();
 for(let i=0;i<15;i++){
  const res=await page.request.post(base+'/api/project',{data:{title:`Studio ${i+1} — a deliberately very long room name to verify compact labels`,brief:'Fixture',defer_kickoff:true}});
  assert((await res.json()).ok);
 }
 await page.route('**/api/state',async route=>{
  const response=await route.fetch({headers:{...route.request().headers(),'if-none-match':''}});
  const state=await response.json();
  for(const [i,p] of state.projects.entries()){
   p.elapsed_seconds=90000;p.working=['Linus','Ada'];p.attention=i%3===0?2:0;
  }
  for(const room of state.room_scenes||[])room.agents.forEach((a,i)=>a.busy=i<2);
  await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(state)});
 });
 await page.reload();await openOffice(page);
 await page.waitForFunction(()=>document.querySelectorAll('.room-label:not([hidden])').length===7);
 await page.waitForTimeout(1800);
 for(const size of [{width:1110,height:996},{width:1440,height:900},{width:760,height:900},{width:741,height:564}]){
  await page.setViewportSize({width:size.width,height:size.height});await page.waitForTimeout(1400);
  await page.screenshot({path:`/tmp/office-labels-${size.width}.png`});
  const boxes=await page.locator('.room-label:visible').evaluateAll(es=>es.map(e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,title:e.title,scroll:e.querySelector('.room-title').scrollWidth}}));
  assert.equal(boxes.length,7,JSON.stringify(size));
  const obstacles=await page.locator('.view-tools:visible,.scene-footer:visible,.room-opacity-control:visible').evaluateAll(es=>es.map(e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom}}));
  for(const a of boxes)for(const b of obstacles)assert(a.right<=b.x||b.right<=a.x||a.bottom<=b.y||b.bottom<=a.y,JSON.stringify({size,a,b}));
  for(let i=0;i<boxes.length;i++){
   const a=boxes[i];assert(a.width<=177);assert(a.x>=0&&a.right<=size.width);assert(a.y>=0&&a.bottom<=size.height,JSON.stringify({size,a}));
   for(const b of boxes.slice(i+1))assert(a.right<=b.x||b.right<=a.x||a.bottom<=b.y||b.bottom<=a.y,JSON.stringify({a,b}));
  }
    assert.equal(await page.locator('.room-label:visible .room-workers b').first().innerText(),'2');
  assert.equal(await page.locator('.room-label:visible .room-time b').first().innerText(),'25:00');
  assert.equal(await page.locator('.room-label:visible .room-metrics .room-attention').count(),await page.locator('.room-label:visible.needs-you').count());

 }
 await page.setViewportSize({width:1110,height:996});await page.waitForTimeout(1400);
 const label=page.locator('.room-label:visible').first(),name=(await label.getAttribute('aria-label')).replace('Enter project ','');
 await label.hover();await page.getByRole('tooltip').filter({hasText:name}).waitFor();
 await page.screenshot({path:'/tmp/office-room-hover.png'});
 await page.mouse.move(5,85);await page.getByRole('tooltip').waitFor({state:'hidden'});
 await label.focus();await page.getByRole('tooltip').filter({hasText:name}).waitFor();
 await label.evaluate(e=>e.blur());
 const point=await page.evaluate(async()=>{
  const THREE=await import('three'),{roomsScene,camera}=window.__officeSpatialTest;
  const r=[...roomsScene.rooms.values()].find(r=>r.g.visible),rect=document.querySelector('canvas').getBoundingClientRect();
  const v=new THREE.Vector3(7,.1,5).add(r.g.position).project(camera.camera);
  return {x:rect.left+(v.x+1)*rect.width/2,y:rect.top+(1-v.y)*rect.height/2,title:r.title,id:r.id};
 });
 await page.mouse.move(point.x,point.y);await page.getByRole('tooltip').filter({hasText:point.title}).waitFor();
 const pause=page.locator('.room-pause:visible').filter({has:page.locator('svg')}).first();
 const before=await pause.getAttribute('data-paused');await pause.click();
 await page.waitForFunction(({id,before})=>document.querySelector('.room-pause[data-room="'+id+'"]')?.dataset.paused!==before,{id:await pause.getAttribute('data-room'),before});
 assert.deepEqual(errors,[]);
 console.log('PASS saved room settings; visible-floor compact strips clear of each other and UI at four sizes; pending hands; counts/clock; mesh hover, keyboard focus and pause');
}finally{await browser?.close();server.kill()}
