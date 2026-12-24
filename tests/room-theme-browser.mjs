import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {THEME_NAMES,themeSwatches} from '../src/theoffice/static/room-themes.js';
const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise((resolve,reject)=>{fixture.stdout.once('data',b=>resolve(Number(b.toString())));fixture.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(base);await page.locator('#event-count').filter({hasText:'46'}).waitFor();
 await page.getByRole('button',{name:'Room settings',exact:false}).click();await page.getByRole('heading',{name:'Interaction checks · Room settings'}).waitFor();
 assert.deepEqual(await page.locator('.theme-choice input').evaluateAll(i=>i.map(x=>x.value)),THEME_NAMES,'six themes, in order');
 // Each theme shows a strip of its five swatches (walls, floor, desks, chairs, accent), as the theme data has them.
 const strips=await page.locator('.theme-choice').evaluateAll(cards=>cards.map(c=>[...c.querySelectorAll('.theme-swatches i')].map(i=>getComputedStyle(i).backgroundColor)));
 const rgb=hex=>{const n=parseInt(hex.slice(1),16);return `rgb(${n>>16}, ${n>>8&255}, ${n&255})`};
 assert.deepEqual(strips,THEME_NAMES.map(t=>themeSwatches(t).map(rgb)));
 for(const box of await page.locator('.theme-swatches').evaluateAll(s=>s.map(e=>e.getBoundingClientRect().height)))assert(box>=8,'swatch strips are visible: '+box);await page.locator('input[name=room-appearance][value=midnight]').check();await page.locator('#save-room-theme').click();await page.waitForFunction(()=>document.querySelector('#room-save-status')?.textContent.startsWith('Room settings saved'));
 assert.equal(await page.locator('#world').getAttribute('data-theme'),'midnight');let snapshot=await(await page.request.get(base+'/api/state')).json();assert.equal(snapshot.project.theme,'midnight');
 await page.screenshot({path:'test-results/room-settings.png'});await page.reload();await page.locator('#event-count').filter({hasText:'46'}).waitFor();await page.locator('#room-settings').click();await page.locator('input[value=midnight]').waitFor();assert(await page.locator('input[value=midnight]').isChecked());
 await page.locator('#room-model-defaults').click();await page.getByRole('heading',{name:'Connections',exact:true}).waitFor();assert(await page.getByRole('heading',{name:'This room’s model'}).isVisible());assert.equal(await page.locator('#defaults-endpoint').count(),1);
 assert.deepEqual(errors,[]);console.log('PASS visible room settings, six themes with their swatch strips, saved appearance, persisted selection and the room model shortcut');
}finally{await browser?.close();fixture.kill();}
