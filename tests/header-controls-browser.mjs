import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {fetchState} from './light-routes.mjs';

// The header's icon-only buttons (Sound, Voice, Room settings, Connections) name themselves in a tooltip after the
// office's hover delay; Sound is the master switch and silences voice too; New project keeps its label.
const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{fixture.stdout.once('data',b=>resolve(Number(b.toString())));fixture.once('exit',()=>reject(Error('Fixture exited')));});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1700,height:1000},deviceScaleFactor:2}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 // Speech is counted, not played; a test message from Ada is appended to her history on demand.
 await page.addInitScript(()=>{window.__spoken=[];window.speechSynthesis.speak=u=>window.__spoken.push(u.text);window.speechSynthesis.cancel=()=>{};});
 let message=null;
 await page.route('**/api/state*',async route=>{const response=await fetchState(route),json=await response.json();if(message)for(const a of json.agents)if(a.name==='Ada')a.history_tail=[...(a.history_tail||[]),{id:message,kind:'agent',text:'Message '+message,time:new Date().toISOString()}];await route.fulfill({response,json});});
 await page.goto(`http://127.0.0.1:${port}`);await page.locator('#sound').waitFor();await page.waitForTimeout(1500);
 const tip=page.locator('#header-tip');

 for(const id of ['sound','voice','room-settings','settings']){
  const button=page.locator('#'+id);
  assert.equal((await button.innerText()).trim(),'',`#${id} shows an icon only`);
  assert.equal(await button.getAttribute('title'),null,`#${id} has no native tooltip competing with the office's`);
  assert.ok(await button.getAttribute('aria-label'),`#${id} keeps an accessible name`);
 }
 assert.match(await page.locator('#new-project').innerText(),/New project/,'New project keeps its label');

 // The tooltip waits for the hover delay, then names the button below it, and leaves with the pointer.
 const room=page.locator('#room-settings'),box=await room.boundingBox();
 await page.mouse.move(box.x+box.width/2,box.y+box.height/2);await page.waitForTimeout(120);
 assert.equal(await tip.isVisible(),false,'no tooltip before the hover delay');
 await page.waitForTimeout(250);
 assert.equal(await tip.isVisible(),true,'the tooltip shows after the hover delay');
 assert.match(await tip.innerText(),/^Room settings · /);
 const t=await tip.boundingBox();assert(t.y>=box.y+box.height,'the tooltip sits below the button');
 await page.mouse.move(5,500);await page.waitForTimeout(50);assert.equal(await tip.isVisible(),false,'leaving hides the tooltip');
 const conn=await page.locator('#settings').boundingBox();await page.mouse.move(conn.x+conn.width/2,conn.y+conn.height/2);await page.waitForTimeout(450);
 assert.match(await tip.innerText(),/^Connections · /);

 // Sound starts on; its icon draws waves, and a click turns it off with the tooltip following the state.
 const sound=page.locator('#sound'),voice=page.locator('#voice'),s=await sound.boundingBox();
 assert.equal(await sound.getAttribute('aria-pressed'),'true','sound starts on');
 assert.equal(await sound.locator('.tip-on').isVisible(),true);assert.equal(await sound.locator('.tip-off').isVisible(),false);
 await page.mouse.move(s.x+s.width/2,s.y+s.height/2);await page.waitForTimeout(450);assert.match(await tip.innerText(),/^Sound on/);
 await sound.click();await page.waitForTimeout(100);
 assert.equal(await sound.getAttribute('aria-pressed'),'false');assert.equal(await sound.getAttribute('aria-label'),'Sound off');
 assert.equal(await tip.isVisible(),true,'a toggle keeps its tooltip open');assert.match(await tip.innerText(),/^Sound off/);
 assert.equal(await sound.locator('.tip-on').isVisible(),false);assert.equal(await sound.locator('.tip-off').isVisible(),true);

 // Voice on while sound is off: muted, and nothing is read aloud.
 await voice.click();await page.waitForTimeout(100);
 assert.equal(await voice.getAttribute('aria-pressed'),'true');assert.equal(await voice.getAttribute('aria-label'),'Voice on');
 assert.match(await voice.getAttribute('data-tip'),/silent while sound is off/);assert.equal(await voice.evaluate(b=>b.classList.contains('muted')),true);
 message='voice-test-1';await page.waitForTimeout(2500);
 assert.deepEqual(await page.evaluate(()=>window.__spoken),[],'sound off silences voice');
 await page.screenshot({path:process.env.HEADER_SCREENSHOT_OFF||'/tmp/office-header-off.png',clip:{x:s.x-20,y:s.y-10,width:conn.x+conn.width-s.x+40,height:s.height+20}});

 // Sound on again: the next agent message is read aloud.
 await sound.click();await page.waitForTimeout(100);
 assert.match(await voice.getAttribute('data-tip'),/^Voice on · agent messages are read aloud/);assert.equal(await voice.evaluate(b=>b.classList.contains('muted')),false);
 message='voice-test-2';await page.waitForFunction(()=>window.__spoken.length>0,null,{timeout:5000});
 assert.deepEqual(await page.evaluate(()=>window.__spoken),['Ada: Message voice-test-2']);
 await page.mouse.move(5,500);await page.waitForTimeout(50);
 await page.screenshot({path:process.env.HEADER_SCREENSHOT_ON||'/tmp/office-header-on.png',clip:{x:s.x-20,y:s.y-10,width:conn.x+conn.width-s.x+40,height:s.height+20}});
 assert.deepEqual(errors,[]);console.log('PASS header icons name themselves after the hover delay, and sound is the master switch for voice');
}finally{fixture.kill();await browser?.close();}
