import {useDock} from './office-views.mjs';
import {spawn} from 'node:child_process';
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_scope_fixture.py','--recovery'],{stdio:['ignore','pipe','inherit']});let browser;
try {
 const {port}=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(JSON.parse(b)));server.once('exit',()=>reject(Error('fixture exited')))});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(`http://127.0.0.1:${port}`);await page.locator('#project-switch:enabled').waitFor();
 if(await page.locator('#workspace').evaluate(e=>e.classList.contains('collapsed')))await page.locator('#workspace-toggle').click();
 await page.locator('#delivery-panel summary').first().click();
 await page.locator('#delivery-dashboard').getByText('Waiting for prerequisite #1 (review)',{exact:true}).waitFor();
 await page.locator('#delivery-dashboard').getByText('Integration task',{exact:false}).waitFor();
 await useDock(page,'#home-view');
 assert.equal(await page.locator('.agent-label.needs-attention').count(),0);
 assert.equal(await page.getByText('RECOVERY EXHAUSTED',{exact:true}).count(),0);
 const state=await (await page.request.get(`http://127.0.0.1:${port}/api/state`)).json();
 assert.deepEqual(state.attention,[]);
 assert.equal(state.dashboard.tasks.find(t=>t.id===1).blocker,'Environment repair exhausted');
 assert.deepEqual(errors,[]);await page.screenshot({path:'/tmp/office-recovery-exhausted.png'});
 console.log('PASS internal recovery dashboard without customer attention or false acceptance');
}finally{await browser?.close();server.kill();}
