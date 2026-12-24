import {useDock} from './office-views.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise(r=>server.stdout.once('data',b=>r(Number(b.toString()))));browser=await chromium.launch({channel:'chrome'});const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'}),base=`http://127.0.0.1:${port}`;
 const fixture=await(await page.request.get(base+'/api/state')).json();let current={...fixture,tasks:fixture.tasks.map((t,i)=>i? t:{...t,version:2,context:'Build a **playable arcade game** with clear controls. '+('The player needs responsive movement. '.repeat(35)),problem:'Players need to restart after losing all lives.',review_instructions:'Start, move, fire, lose all lives, then restart.',dependencies:[2],state:'ongoing'}),runs:[{id:'old',task_id:1,task_version:1,kind:'task',status:'completed',result:'Added the first playable stage.',finished:'2026-11-08T23:00:00Z'},{id:'current',task_id:1,task_version:2,kind:'task',status:'running',activity:'Writing files',agent:'Linus'}]};
 await page.route('**/api/state',r=>r.fulfill({contentType:'application/json',body:JSON.stringify(current)}));await page.goto(base);await useDock(page,'#find-task');await page.locator('#task-search').fill('QA card 01');await page.getByRole('button',{name:/#1 QA card 01/}).click();await page.locator('#task-brief').waitFor();
 assert.equal(await page.locator('#task-brief strong').first().innerText(),'playable arcade game');assert.match(await page.locator('#task-brief').innerText(),/Players need to restart/);assert.match(await page.locator('#task-brief').innerText(),/Version 1/);assert.match(await page.locator('#customer-next-step').innerText(),/Writing files/);
 await page.locator('[data-brief-note="objective-0"] summary').click();current={...current,runs:current.runs.map(r=>r.id==='current'?{...r,activity:'Checking syntax'}:r)};await page.waitForFunction(()=>document.querySelector('#customer-next-step').textContent.includes('Checking syntax'));assert.equal(await page.locator('[data-brief-note="objective-0"]').evaluate(e=>e.open),true);
 await page.locator('[data-brief-note="objective-0"] summary').click();await page.screenshot({path:'test-results/task-brief.png'});await page.locator('[data-brief-task="2"]').click();assert.equal(await page.locator('#modal-title').innerText(),'QA card 02');
 // 0160: the task editor offers the three deliverable types, and saving a design task keeps it a design.
 await page.keyboard.press('Escape');await page.unroute('**/api/state');await page.goto(base);await useDock(page,'#add-task');
 assert.deepEqual(await page.locator('#deliverable-type option').allTextContents(),['application','design','document']);
 await page.locator('#task-title').fill('Moor palette');await page.locator('#task-owner').selectOption('Ada');await page.locator('#task-state').selectOption('backlog');await page.locator('#deliverable-type').selectOption('design');await page.locator('#save-task').click();
 const saved=async title=>(await(await page.request.get(base+'/api/state')).json()).tasks.find(t=>t.title===title);
 const design=await saved('Moor palette');assert.equal(design?.deliverable_type,'design');
 await useDock(page,'#find-task');await page.locator('#task-search').fill('Moor palette');await page.getByRole('button',{name:new RegExp('#'+design.id+' Moor palette')}).click();
 await page.locator('summary',{hasText:'Team activity & technical details'}).click();await page.locator('summary',{hasText:'Edit task details'}).click();
 assert.equal(await page.locator('#deliverable-type').inputValue(),'design');
 await page.locator('#task-title').fill('Moor palette, revised');await page.locator('#save-task').click();await page.waitForFunction(()=>!document.querySelector('#modal').open);
 assert.equal((await saved('Moor palette, revised'))?.deliverable_type,'design');
 console.log('PASS informative ticket, formatted notes, versioned progress, live activity, expansion preservation and dependency navigation; the editor keeps a design task a design');
}finally{await browser?.close();server.kill();}
