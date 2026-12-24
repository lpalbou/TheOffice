import {useDock} from './office-views.mjs';
import {chromium} from 'playwright';import {spawn} from 'node:child_process';import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',x=>resolve(Number(x.toString())));server.once('exit',c=>reject(Error('Fixture exited '+c)));});
 const base=`http://127.0.0.1:${port}`;browser=await chromium.launch({channel:'chrome'});const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base);const presented=page.waitForResponse(r=>r.url().endsWith('/api/presentation'));await useDock(page,'#find-task');await page.locator('#task-search').fill('Review sample');await page.getByRole('button',{name:/#46 Review sample/}).click();
 await page.getByRole('heading',{name:'Does this do what you wanted?'}).waitFor();const presentation=(await(await presented).json()).result;
 const before=await page.locator('iframe[title="Result to review"]').getAttribute('src');assert.match(before,/^http:\/\/127\.0\.0\.1:\d+\/$/);
 await page.frameLocator('iframe[title="Result to review"]').getByRole('button',{name:'Try me'}).waitFor();
 // Accept: one sentence and one button, and the same request the office has always sent for an acceptance.
 assert.equal(await page.locator('#customer-accept').isVisible(),false,'Nothing is accepted before the customer chooses');
 await page.getByRole('radio',{name:'Accept'}).check();const decision=page.locator('#uat-decision');
 assert.deepEqual(await decision.locator('button:visible').allInnerTexts(),['Accept task result','Theo, explain what I’m deciding']);assert.equal(await decision.locator('textarea:visible').count(),0);
 assert.equal(await page.locator('#uat-accept p').innerText(),'This accepts this task result only. A frozen copy is saved; the project is not declared finished.');
 const sent=page.waitForRequest(r=>r.url().endsWith('/api/task')&&r.method()==='POST');await page.getByRole('button',{name:'Accept task result'}).click();
 assert.deepEqual((await sent).postDataJSON(),{id:46,state:'done',presentation_id:presentation.id,project_id:(await(await page.request.get(base+'/api/state')).json()).project.id});
 await page.getByRole('heading',{name:'Task result accepted'}).waitFor();
 assert.equal(await page.locator('iframe[title="Accepted product"]').getAttribute('src'),before);
 const state=await(await page.request.get(base+'/api/state')).json();assert.equal(state.tasks.find(t=>t.id===46).accepted_by,'customer');
 // The frozen snapshot runs as its own site, never the live workspace site.
 const snapshotSite=state.project.deliveries[0].preview.split('/').slice(0,2).join('/');assert.match(snapshotSite,/^accepted-builds\//);assert.equal(new URL(before).origin,state.preview_sites[snapshotSite]);assert.notEqual(new URL(before).origin,state.preview_sites['']);assert.equal(state.project.deliveries[0].recovered,false);
 const download=await page.request.get(new URL(await page.locator('#download-accepted').getAttribute('href'),base).href);assert.equal(download.status(),200);assert.equal((await download.body()).subarray(0,2).toString(),'PK');
 assert.deepEqual(errors,[]);console.log('PASS: review displays frozen artifact, Accept shows one button and sends the acceptance request, acceptance delivers exactly that artifact, package downloads.');
}finally{await browser?.close();server.kill();}
