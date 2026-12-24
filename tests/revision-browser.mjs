import {useDock} from './office-views.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise(r=>server.stdout.once('data',b=>r(Number(b.toString()))));const base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});const p=await browser.newPage({viewport:{width:1440,height:1000}});p.setDefaultTimeout(15000);const errors=[];p.on('pageerror',e=>errors.push(e.message));const openTask=async()=>{await useDock(p,'#find-task');await p.locator('#task-search').fill('Review sample');await p.getByRole('button',{name:/#46 Review sample/}).click();};
 // The customer requests changes from the acceptance test; the request becomes revision 1 and the dialog closes after its confirmation.
 await p.goto(base);await openTask();await p.locator('.uat').waitFor();assert.equal(await p.locator('#modal-eyebrow').textContent(),'ACCEPTANCE TEST · first version');await p.getByRole('radio',{name:'Request changes'}).check();assert.match(await p.locator('#uat-change').innerText(),/your feedback becomes revision 1 and the team works on it; you’ll be asked again/);
 await p.locator('#customer-feedback').fill('## Requested effects\n\n- **Pickup particles**\n- `Crash` burst\n\n<script>window.pwned=true</script><img src=x onerror="window.pwned=true">[bad](javascript:alert(1))');await p.getByRole('button',{name:'Send to the team'}).click();await p.getByText('Sent. Theo is planning the next cycle.').waitFor();await p.waitForFunction(()=>!document.getElementById('modal').open,{},{timeout:4000});
 // The ticket follows the new cycle live, without being reopened.
 await openTask();await p.getByText('Team activity & technical details',{exact:true}).click();await p.locator('#task-live h2').waitFor();assert.equal(await p.locator('#task-live strong').first().innerText(),'Pickup particles');assert.equal(await p.locator('#task-live script,#task-live img').count(),0);assert.equal(await p.evaluate(()=>window.pwned),undefined);assert.equal(await p.locator('#task-live a[href^="javascript:"]').count(),0);
 await p.waitForFunction(()=>document.querySelector('.revision-status')?.textContent.includes('Ready for your decision'),{},{timeout:20000});await p.getByRole('button',{name:'Approve & finish'}).waitFor();await p.getByText('Owner–reviewer discussion',{exact:true}).click();assert.equal(await p.locator('.discussion-message').count(),2);await p.screenshot({path:'test-results/revision-workflow.png'});
 // The next acceptance test is the revision the customer asked for; another request would become revision 2.
 await p.getByRole('button',{name:'Close dialog'}).click();await openTask();await p.locator('.uat').waitFor();assert.equal(await p.locator('#modal-eyebrow').textContent(),'ACCEPTANCE TEST · revision 1');await p.getByRole('radio',{name:'Request changes'}).check();assert.match(await p.locator('#uat-change').innerText(),/your feedback becomes revision 2/);
 assert.deepEqual(errors,[]);console.log('PASS: changes requested from the acceptance test, safe Markdown, visible feedback, two-person discussion, live revision timeline, re-review and approval without reopening the ticket, and the next acceptance test as revision 1.');
}finally{await browser?.close();server.kill()}
