// Verify the actual project computer on a fixture. All requests are intercepted in memory.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs';
const browser=await launchBrowser();
const checks=[];
const failures=[];
try {
 const context=await browser.newContext({serviceWorkers:'block'});
 await context.route('**/*',async route=>{
  const {hostname,pathname}=new URL(route.request().url());
  if(hostname==='office.invalid'&&pathname==='/')return route.fulfill({contentType:'text/html',body:'<main id="panel"></main>'});
  if(hostname==='office.invalid'&&/^\/static\/[A-Za-z0-9._/-]+\.m?js$/.test(pathname)){
   const body=await fs.readFile(new URL('..'+pathname,import.meta.url));
   return route.fulfill({contentType:'text/javascript',body});
  }
  if(hostname==='site.invalid')return route.fulfill({contentType:'text/html',body:'<p>'+pathname+'</p>'});
  failures.push(route.request().url());
  await route.abort();
 });
 for(const candidate of [true,false]){
  for(const cli of [false,true]){
   const page=await context.newPage();
   page.on('pageerror',err=>failures.push(err.message));
   page.on('requestfailed',request=>failures.push([request.url(),request.failure()]));
   await page.goto('https://office.invalid/');
   const result=await page.evaluate(async({candidate,cli})=>{
    const {mountComputer}=await import('/static/computer.js');
    const panel=document.querySelector('#panel');
    const entry=cli?{program:{command:'python main.py'}}:{preview:'index.html'};
    const saved=cli?entry:{preview:'accepted-builds/proof/index.html'};
    const task={id:19,title:'Last check',version:1,deliverable_type:'application',...entry,
      presentation:{id:'proof',checked:true,task_id:19,...saved},
      ...(candidate?{state:'done',audience:'internal',accepted_by:'team'}:{
        state:'review',audience:'customer',delivery_scope:'final',checked_build:{measured:'accepted with limits'}})};
    const state={project:{id:'demo',content_plan:candidate?{candidate:{task_id:19}}:{},
      checkpoint:{id:'old',task_id:3,preview:'accepted-builds/old/index.html'}},
      tasks:[{id:3,version:2,title:'Working files',audience:'internal',state:'done',integration_candidate:true,...entry},task]};
    const noop=()=>{};
    mountComputer(panel,{state,frame:'',feedbackLabel:'Feedback',relaunchIcon:'Reload',
      previewURL:t=>'https://site.invalid/'+t.preview,
      resizeButton:id=>'<button id="'+id+'">Resize</button>',onFeedback:noop,onClose:noop,onResize:noop,onDossier:noop,
      programPanel:(program,id,source)=>'<div id="program" data-build="'+source+'" data-id="'+id+'"></div>',
      bindProgramPanels:noop});
    const select=panel.querySelector('#table-task'),program=panel.querySelector('#program');
    return {selected:select.value,label:select.selectedOptions[0].textContent,
      from:cli?program.dataset.build:panel.querySelector('#table-app').src,
      programId:program?.dataset.id,liveLaunch:Boolean(panel.querySelector('[data-run-solution]'))};
   },{candidate,cli});
   assert.equal(result.selected,'19');
   assert.match(result.label,candidate?/Candidate · open findings/:/saved for your review/);
   assert.equal(result.from,cli?'proof':'https://site.invalid/accepted-builds/proof/index.html');
   assert.equal(result.liveLaunch,false);
   if(cli)assert.equal(result.programId,'19');
   else {
    const body=await page.frameLocator('#table-app').locator('p').textContent({timeout:3000});
    assert.equal(body,'/accepted-builds/proof/index.html');
   }
   checks.push({candidate,cli,...result});
   await page.close();
  }
 }
 await context.close();
 assert.deepEqual(failures,[]);
 console.log(JSON.stringify({tested:checks.length,checks,failures}));
} finally { await browser.close(); }
