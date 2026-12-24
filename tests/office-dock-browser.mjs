import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';

// The room dock (Room, Task board, Architecture, …) belongs to one room: the office overview hides it.
const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{fixture.stdout.once('data',b=>resolve(Number(b.toString())));fixture.once('exit',()=>reject(Error('Fixture exited')));});
 browser=await launchBrowser();
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>window.__officeSpatialTest={});await page.goto(`http://127.0.0.1:${port}`);
 // A room's team is its five teammates, with the customer's delegate in a room that has her.
 await page.waitForFunction(()=>window.__officeSpatialTest.figures?.size>=5);await page.waitForTimeout(1200);
 const overview=()=>page.evaluate(()=>window.__officeSpatialTest.roomsScene.overview),dock=page.locator('.view-tools');
 assert.equal(await overview(),true,'the fixture opens on the office overview');
 assert.equal(await dock.isVisible(),false,'the office overview hides the room dock');
 await page.locator('.room-label:visible').first().click();await page.waitForTimeout(1600);
 assert.equal(await overview(),false,'clicking a room enters it');
 assert.equal(await dock.isVisible(),true,'a room shows its dock');
 assert.equal(await page.locator('#rooms-overview').isVisible(),true,'the dock offers the way back to the office');
 assert.equal(await dock.locator('#board-view + #architecture-view').count(),1,'Architecture follows Task board');
 assert.equal(await page.getByRole('button',{name:/blueprint/i,includeHidden:true}).count(),0);
 assert.equal(await page.evaluate(()=>performance.getEntriesByType('resource').some(r=>r.name.includes('/static/blueprint.js'))),false);
 await page.locator('#rooms-overview').click();await page.waitForTimeout(1600);
 assert.equal(await overview(),true,'the Office button returns to the overview');
 assert.equal(await dock.isVisible(),false,'returning to the office hides the dock again');
 // On a narrow screen a projected speech card can overlap the Room button.
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.setViewportSize({width:390,height:844});
 await page.reload();
 await page.locator('.room-label:visible').first().click();
 for(const id of ['board-view','architecture-view','designs-view','home-view']){
  await dock.locator('#'+id).click();
  await dock.locator('#'+id+'.active').waitFor();
 }
 await page.locator('.agent-label:visible').first().waitFor();
 assert.deepEqual(errors,[]);console.log('PASS the room dock is hidden on the office overview and shown inside a room');
}finally{fixture.kill();await browser?.close();}
