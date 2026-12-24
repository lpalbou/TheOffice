// Real browser and customer-answer route in one disposable room.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs';
import {openRoom} from './office-views.mjs';
const child=spawn('.venv/bin/python',['-B','tests/codex-answer-server.py']);
let browser;
const errors=[],rows=[];
child.stderr.on('data',s=>{if(!s.toString().includes('HTTP/1.'))process.stderr.write(s);});
try{
 const port=await new Promise((ok,fail)=>{
   const timer=setTimeout(()=>fail(Error('No fixture port')),10000);
   child.stdout.once('data',s=>{clearTimeout(timer);ok(Number(s.toString().trim()));});
   child.once('exit',()=>{clearTimeout(timer);fail(Error('Fixture exited'));});
 });
 assert(Number.isInteger(port)&&port>0&&![8780,8781,8782].includes(port));
 const base='http://127.0.0.1:'+port;
 browser=await launchBrowser();
 const page=await browser.newPage({viewport:{width:1440,height:940}});
 page.setDefaultTimeout(9000);
 page.on('pageerror',err=>errors.push(err.message));
 await page.route('**/*',route=>{
  if(new URL(route.request().url()).origin===base)return route.continue();
  if(new URL(route.request().url()).hostname!=='fonts.googleapis.com')errors.push('Unexpected request outside the test fixture');
  return route.abort();
 });
 await page.goto(base);
 await openRoom(page);
 const open=async id=>{await page.locator('#project-activity.customer').click();await page.locator('#question-'+id).waitFor();return page.locator('#question-'+id);};
 const cases=[
   ['decision-0','hold',null,'Arrêtez les essais et montrez le dernier résultat.'],
   ['decision-1','retry','Try again with a different approach','Only after the offline check.'],
   ['decision-2','drop','Drop what is blocked and finish the rest','Try again with a different approach'],
   ['decision-3','deliver','Deliver what works now',''],
   ['color',null,'Amber','Amber']
 ];
 for(const [id,action,button,text] of cases){
  if(id==='decision-2')await page.setViewportSize({width:390,height:844});
  if(id==='decision-3')await page.setViewportSize({width:1440,height:940});
  const card=await open(id);
  const input=card.locator('textarea');
  if(action){
   const keep=card.getByRole('button',{name:'Keep this task paused'});
   assert.equal(await keep.getAttribute('aria-pressed'),'true');
   await input.fill(text);
   if(button)await card.getByRole('button',{name:button,exact:true}).click();
   assert.equal(await input.inputValue(),text);
   assert.equal(await card.locator('[aria-pressed=true]').innerText(),button||'Keep this task paused');
   const note=await card.locator('.wait-note').innerText();
   assert(note.includes({hold:'until you move it',retry:'after receiving',deliver:'Nothing is accepted',drop:'Saved files stay'}[action]));
  }else{
   await card.getByRole('button',{name:button}).click();
   assert.equal(await input.inputValue(),text);
  }
  const saving=page.waitForResponse(r=>r.url()===base+'/api/customer-answer');
  if(process.env.CODEX_CAPTURE&&action)await card.screenshot({path:process.env.CODEX_CAPTURE+'/'+id+'.png',animations:'disabled'});
  assert(await card.evaluate(el=>el.scrollWidth<=el.clientWidth+1),'Choice card overflows its container');
  await card.getByRole('button',{name:'Send to Theo'}).click();
  const response=await saving;
  const sent=response.request().postDataJSON();
  assert.equal(response.status(),200,await response.text());
  assert.equal(sent.id,id);assert.equal(sent.assignment_action??null,action);assert.equal(sent.answer,text);
  await page.waitForFunction(()=>!document.getElementById('modal').open);
  const state=await (await page.request.get(base+'/api/state')).json();
  const q=state.project.customer_questions.find(q=>q.id===id);
  if(action){
   assert.equal(q.action,action);
   assert.equal(q.comment,text);
   const t=state.tasks.find(t=>t.id===q.task_id);
   assert.equal(t.state,'backlog');
   assert.equal(Boolean(t.customer_parked),action!=='retry');
  }else assert.equal(q.answer,text);
  rows.push({id,action,preserved:true,width:page.viewportSize().width});
 }
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify(rows));
}finally{
 if(browser)await browser.close();
 if(child.exitCode===null&&child.signalCode===null){const exited=once(child,'exit');child.kill('SIGINT');await exited;}
}
