import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {fetchState} from './light-routes.mjs';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${port}`;
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.setDefaultTimeout(15000);
 page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>{window.__officeSpatialTest={}});
 let polls=0,question=true,answers=0,accepts=0,releaseAnswer,releaseAccept,answerFails=true,acceptFails=true,failPolls=false,savedDuringRequest=false;
 await page.route('**/api/state',async route=>{
  polls++;if(failPolls)return route.fulfill({status:503,json:{error:'Refresh unavailable'}});const response=await fetchState(route),state=await response.json();
  if(savedDuringRequest){const task=state.tasks.find(t=>t.id===46);task.state='done';task.customer_status={...task.customer_status,action:'none'};}
  if(question){state.project.customer_questions=[{id:'pending-question',question:'Choose a colour.',choices:['Amber','Green']}];state.attention.unshift({id:'question:pending-question',kind:'question',agent:'Theo',message:'Choose a colour.',question_id:'pending-question'});}
  await route.fulfill({response,json:state});
 });
 await page.route('**/api/customer-answer',async route=>{
  answers++;await new Promise(r=>releaseAnswer=r);
  if(answerFails)await route.fulfill({status:400,json:{ok:false,error:'Answer was not saved. Try again.'}});
  else{question=false;await route.fulfill({json:{ok:true,result:null}});}
 });
 await page.route('**/api/task',async route=>{
  if(route.request().postDataJSON().state==='done'){
   accepts++;await new Promise(r=>releaseAccept=r);
   if(acceptFails)return route.fulfill({status:400,json:{ok:false,error:'Acceptance was not saved. Try again.'}});
   failPolls=true;
  }
  await route.continue();
 });
 await page.goto(base);await page.locator('#project-activity.customer').click();
 await page.getByRole('button',{name:'Amber',exact:true}).click();
 await page.getByRole('button',{name:'Send to Theo',exact:true}).click();
 await page.locator('.answer-question .room-spin').waitFor();
 await page.waitForFunction(()=>document.querySelector('#modal')?.getAttribute('aria-busy')==='true');
 await page.locator('.answer-question').evaluate(e=>{e.click();e.onclick(new MouseEvent('click'));});
 assert.equal(answers,1);
 assert(await page.locator('.theo-answer textarea').isDisabled());
 await page.keyboard.press('Escape');assert(await page.locator('#modal').evaluate(e=>e.open));
 const rendered=await page.evaluate(()=>window.__officeSpatialTest.renderer.info.render.frame),beforePoll=polls;
 await page.waitForTimeout(1600);
 assert.equal(await page.evaluate(()=>window.__officeSpatialTest.renderer.info.render.frame),rendered,'the background WebGL scene stays frozen');
 assert(polls>beforePoll,'server polling continues under the modal');
 assert.equal(answers,1);
 releaseAnswer();
 await page.locator('.modal-submit-status').filter({hasText:'Answer was not saved. Try again.'}).waitFor();
 assert.equal(await page.locator('.theo-answer textarea').inputValue(),'Amber');
 assert.equal(await page.getByRole('button',{name:'Send to Theo',exact:true}).isDisabled(),false);
 answerFails=false;
 await page.getByRole('button',{name:'Send to Theo',exact:true}).click();await page.waitForTimeout(100);
 assert.equal(answers,2);releaseAnswer();
 await page.waitForFunction(()=>!document.querySelector('#modal').open);
 await page.waitForFunction(previous=>window.__officeSpatialTest.renderer.info.render.frame>previous,rendered);
 await page.locator('#project-activity.customer').click();await page.locator('.uat').waitFor();
 await page.getByRole('radio',{name:'Accept',exact:true}).check();
 const previewWidth=(await page.locator('.uat-frame').boundingBox()).width;
 await page.getByRole('button',{name:'Accept task result',exact:true}).click();
 await page.locator('#customer-accept .room-spin').waitFor();
 assert.equal((await page.locator('.uat-frame').boundingBox()).width,previewWidth,'pending status does not resize the preview');
 await page.locator('#customer-accept').evaluate(e=>{e.click();e.onclick(new MouseEvent('click'));});
 const frozen=await page.evaluate(()=>window.__officeSpatialTest.renderer.info.render.frame);
 await page.frameLocator('iframe[title="Result to review"]').getByRole('button',{name:'Try me'}).waitFor();
 const shot=await page.locator('.uat-frame').screenshot();
 savedDuringRequest=true;await page.waitForTimeout(1700);
 assert.equal(await page.locator('#decision-stale').count(),0,'a poll must not label our pending acceptance as a stale result');
 savedDuringRequest=false;await page.waitForTimeout(1600);
 assert.equal(accepts,1,'only one acceptance request, including after a poll');
 assert(await page.locator('#customer-accept').isDisabled());
 assert(await page.getByRole('radio',{name:'Request changes',exact:true}).isDisabled());
 assert.equal(await page.evaluate(()=>window.__officeSpatialTest.renderer.info.render.frame),frozen);
 assert.equal(await page.locator('#modal').evaluate(e=>getComputedStyle(e,'::backdrop').backdropFilter),'none');
 assert(shot.equals(await page.locator('.uat-frame').screenshot()),'the iframe preview stays visually stable');
 await page.frameLocator('iframe[title="Result to review"]').getByRole('button',{name:'Try me'}).click();
 await page.frameLocator('iframe[title="Result to review"]').getByRole('button',{name:'Works'}).waitFor();
 await page.screenshot({path:'/tmp/office-modal-pending.png'});
 releaseAccept();
 await page.locator('.modal-submit-status').filter({hasText:'Acceptance was not saved. Try again.'}).waitFor();
 assert.equal(await page.getByRole('button',{name:'Accept task result',exact:true}).isDisabled(),false);
 assert(await page.getByRole('radio',{name:'Accept',exact:true}).isChecked());
 acceptFails=false;
 await page.getByRole('button',{name:'Accept task result',exact:true}).click();await page.locator('#customer-accept .room-spin').waitFor();
 await page.waitForTimeout(100);assert.equal(accepts,2);releaseAccept();
 await page.waitForFunction(()=>!document.querySelector('#modal').open);
 await page.locator('#toast').filter({hasText:'Your response was saved.'}).waitFor();
 failPolls=false;assert.equal(accepts,2);
 assert.equal(await page.locator('#modal').getAttribute('aria-busy'),null);
 assert.deepEqual(errors,[]);
 console.log('PASS question/acceptance spinner, duplicate prevention across polls, failure retry with draft preserved, frozen WebGL and stable interactive iframe, resume after close');
}finally{await browser?.close();server.kill()}
