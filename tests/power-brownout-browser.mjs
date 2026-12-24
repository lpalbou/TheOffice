// Low power (tests/serve_fixture.py --brownout): the inferencer answers, but its loaded context window is too small for
// the team's requests (state.power.dark with kind "brownout"). The room dims to about a third instead of going dark, the
// monitors stay on, dim and unsteady (an open workstation too, not a dead screen), the emergency lamp still glows, and the
// backup unit's readout says LOW POWER with the engine's reason and the same two actions; the status card is one line.
// Restart probes: the first probe finds the window still too small, the next one relights the room.
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py','--brownout'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString().trim())));server.once('exit',c=>reject(Error('Fixture exited '+c)))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.__officeSpatialTest={}});await page.goto(base);
 const panel=page.locator('.backup-panel');await panel.waitFor();await page.waitForTimeout(1500);
 const {LOW_POWER}=await page.evaluate(()=>import('/static/power.js'));
 const hook=()=>page.evaluate(()=>{const t=window.__officeSpatialTest,{ambient,sun}=t.lights,faces=[];t.activeRoom.traverse(o=>{if(o.userData.workstation&&o.geometry?.type==='PlaneGeometry')faces.push(o.material)});
  return {level:t.power.level,low:t.power.low,dark:t.power.dark,sun:sun.intensity,ambient:ambient.intensity,lamp:t.power.lamp.intensity,screens:faces.map(m=>m.emissiveIntensity)};});
 const s=await(await page.request.get(base+'/api/state')).json();assert.equal(s.power.kind,'brownout');
 // Dim, not dark: the rig holds at LOW_POWER of the day, the sun still shines a little, the emergency lamp glows.
 let h=await hook();
 assert(h.dark&&h.low,JSON.stringify(h));assert(Math.abs(h.level-LOW_POWER)<1e-6,'held at low power: '+h.level);
 assert(h.sun>.5&&h.sun<3.1*.5&&h.ambient>.9&&h.ambient<2,'dimmed, not out: '+JSON.stringify(h));assert(h.lamp>5,'the emergency lamp glows');
 // The monitors stay on, dim and unsteady.
 assert.equal(h.screens.length,5);assert(h.screens.every(v=>v>.03&&v<.2),'monitors dim but on: '+h.screens);
 const samples=[];for(let i=0;i<12;i++){samples.push((await hook()).screens[0]);await page.waitForTimeout(90);}
 assert(Math.max(...samples)-Math.min(...samples)>.004,'the screens flicker: '+samples.map(v=>v.toFixed(3)));
 // The readout: LOW POWER, the engine's reason, both actions; the status card is one line about the context window.
 assert.match(await panel.locator('h3').innerText(),/^LOW POWER$/);assert.equal(await panel.locator('.bp-reason').innerText(),s.power.reason);
 assert(await panel.locator('.bp-restart').isVisible()&&await panel.locator('.bp-pick').isVisible());
 const card=page.locator('#power-status');assert.equal((await card.innerText()).trim(),'Low power: the inferencer’s context window is too small · see the backup unit');assert.equal(await card.locator('.bp-restart,.bp-pick').count(),0);
 await page.screenshot({path:'test-results/power-brownout.png'});
 // An open workstation stays on (dim), not the dead No power screen.
 await page.getByRole('button',{name:/Talk to Linus/}).click();await page.locator('#visit-screen').click();await page.locator('#workstation-session.low-power').waitFor();
 assert.equal(await page.locator('#workstation-session .power-screen').count(),0);assert(await page.locator('#screen-body').isVisible(),'the session shows, dimmed');
 await page.locator('#close-session').click();await panel.waitFor();
 // Restart: still low after the first probe, then the lights come back.
 await panel.locator('.bp-restart').click();await page.waitForFunction(()=>/Still no power/.test(document.querySelector('.backup-panel .bp-result').textContent));
 h=await hook();assert(h.low&&Math.abs(h.level-LOW_POWER)<1e-6,'still low: '+JSON.stringify(h));
 await panel.locator('.bp-restart').click();await page.waitForFunction(()=>window.__officeSpatialTest.power.level===1,null,{timeout:8000});
 h=await hook();assert(!h.dark&&!h.low&&Math.abs(h.sun-3.1)<1e-6&&h.lamp===0&&h.screens.every(v=>Math.abs(v-.35)<1e-6),'relit: '+JSON.stringify(h));
 assert.equal(await panel.isVisible(),false);assert.equal(await card.isVisible(),false);
 assert.deepEqual(errors,[]);
 console.log('PASS low power: the room dims to a third (not dark), monitors stay on dim and flickering, the readout says LOW POWER with the reason and both actions, the card is one line, and Restart relights after the window is fixed');
}finally{await browser?.close();server.kill();}
