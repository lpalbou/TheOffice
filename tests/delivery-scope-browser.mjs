import {useDock} from './office-views.mjs';
import {spawn} from 'node:child_process';import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs';import assert from 'node:assert/strict';
const browser=await launchBrowser();try{
 for(const mode of ['task','final','no-solution']){
  const server=spawn('.venv/bin/python',['tests/serve_scope_fixture.py',...(mode==='task'?[]:['--'+mode])],{stdio:['ignore','pipe','inherit']});let context;
  try{
   const info=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(JSON.parse(b)));server.once('exit',()=>reject(Error('fixture exited')))}),base='http://127.0.0.1:'+info.port;
   context=await browser.newContext({viewport:{width:1440,height:1000}});const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(base);
   await useDock(page,'#shared-table');await page.locator('#resize-table').click();
   const values=await page.locator('#table-task option').evaluateAll(es=>es.map(e=>e.value));assert(!values.includes(String(info.probe)));
   if(mode==='no-solution'){
    assert.equal(await page.locator('#table-task').inputValue(),'');await page.getByRole('heading',{name:'No runnable customer solution published yet'}).waitFor();assert.equal(await page.getByRole('button',{name:'Run solution',exact:true}).count(),0);
    await page.screenshot({path:'/tmp/office-computer-no-solution.png'});
    await page.locator('[data-internal-tools]').check();await page.locator('#table-task').selectOption(String(info.probe));await page.getByRole('button',{name:'Run internal tool',exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:'Run solution',exact:true}).count(),0);
   }else{
    assert.equal(await page.locator('#table-task').inputValue(),String(info.task));
    await page.locator('#table-close').click();await useDock(page,'#find-task');await page.locator('#task-search').fill('The runnable application');await page.getByRole('button',{name:/#1 The runnable application/}).click();
    await page.locator('#uat-decision').waitFor();if(mode==='final'){await page.getByRole('heading',{name:'Final solution proposed',exact:true}).waitFor();await page.screenshot({path:'/tmp/office-final-proposal.png'});}assert.match(await page.locator('#modal-eyebrow').innerText(),mode==='final'?/FINAL SOLUTION PROPOSAL/:/TASK RESULT · INTERMEDIATE/);
    await page.getByRole('radio',{name:'Accept',exact:true}).check();await page.getByRole('button',{name:mode==='final'?'Accept final solution':'Accept task result',exact:true}).click();
    await page.getByRole('heading',{name:mode==='final'?'Final solution accepted':'Task result accepted',exact:true}).waitFor();
    if(mode==='task')await page.getByText('1 project task remains open.',{exact:true}).waitFor();
    const state=await(await page.request.get(base+'/api/state')).json();assert.equal(state.project.deliveries[0].delivery_scope,mode);
    await page.screenshot({path:'/tmp/office-acceptance-'+mode+'.png'});
    // The accepted solution opens the build that was accepted (the frozen copy on its own address), not the live files.
    const delivery=state.project.deliveries[0],frozenSite=state.preview_sites['accepted-builds/'+delivery.id];assert(frozenSite&&frozenSite!==state.preview_sites[''],'the accepted build has its own address');
    await page.getByRole('button',{name:'Close dialog'}).click();await page.waitForTimeout(1500);await useDock(page,'#shared-table');
    assert.match(await page.locator('#table-task').evaluate(list=>list.options[list.selectedIndex].text),/the build you accepted$/);
    assert((await page.locator('#table-app').getAttribute('src')).startsWith(frozenSite+'/'),'the Solution tab shows the accepted build, not the working files');
    assert((await page.locator('#table-open').getAttribute('href')).startsWith(frozenSite+'/'));
   }
   assert.deepEqual(errors,[]);console.log('PASS',mode,'explicit acceptance scope, latest customer solution, tagged documents and internal-tool filtering');
  }finally{server.kill();await context?.close()}
 }
}finally{await browser.close()}
