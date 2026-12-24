// Isolated fixtures only: delayed connection responses must not own a later dialog.
import {spawn} from 'node:child_process';
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';

const provider=createServer((req,res)=>{res.setHeader('Content-Type','application/json');res.end(JSON.stringify({data:[{id:'race-model-a',reasoning_levels:['off','low']},{id:'race-model-b',reasoning_levels:['off','low']}]}));});
await new Promise(resolve=>provider.listen(0,'127.0.0.1',resolve));

const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);
async function bounded(promise) {
  let timer;
  try { return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Expected configuration request did not arrive')),15000);})]); }
  finally { clearTimeout(timer); }
}
let browser;
try {
  const port=await new Promise((resolve,reject)=>{
    server.stdout.once('data',b=>resolve(Number(b.toString())));
    server.once('exit',code=>reject(Error(`Fixture exited: ${code}`)));
  });
  const base=`http://127.0.0.1:${port}`;
  browser=await chromium.launch({channel:'chrome'});
  const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  page.setDefaultTimeout(15000);
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const state=async()=>await(await page.request.get(base+'/api/state')).json();
  const close=()=>page.locator('#modal .modal-header button').click();
  await page.goto(base);
  await page.locator('.agent-label').first().waitFor();

  for (const [index,scenario] of [{switchProject:true,fail:true},{switchProject:false,fail:false}].entries()) {
    let resolveHeld;
    const held=new Promise(resolve=>{resolveHeld=resolve;});
    await page.route('**/api/models',route=>resolveHeld(route));
    await page.locator('#settings').click();
    await page.locator('#endpoint-name').fill(`Obsolete provider ${index}`);
    await page.locator('#endpoint-url').fill(`http://obsolete-${index}.invalid/v1`);
    await page.locator('#save-endpoint').click();
    const route=await bounded(held);
    if(scenario.switchProject) {
      const response=await page.request.post(base+'/api/project',{data:{title:'Race destination',brief:'Independent room',defer_kickoff:true}});
      assert.equal(response.status(),200);
      await page.waitForFunction(()=>document.querySelector('#project-switch').textContent.includes('Race destination'));
    } else await close();
    await page.locator('#settings').click();
    await page.locator('#endpoint-name').fill('Keep my new provider draft');
    await page.locator('#endpoint-url').fill('http://new-draft.invalid/v1');
    await route.fulfill({status:scenario.fail?503:200,contentType:'application/json',body:JSON.stringify(scenario.fail?{ok:false,error:'Obsolete discovery failed'}:{ok:true,result:['obsolete-model']})});
    await page.waitForTimeout(350);
    assert.equal(await page.locator('#endpoint-name').inputValue(),'Keep my new provider draft');
    assert.equal(await page.locator('#endpoint-url').inputValue(),'http://new-draft.invalid/v1');
    assert.equal(await page.locator('#endpoint-save-status').innerText(),'');
    await page.unroute('**/api/models');
    await close();
  }

  // Editing a different connection in the same dialog also changes ownership.
  let resolveEditor;
  const heldEditor=new Promise(resolve=>{resolveEditor=resolve;});
  await page.route('**/api/models',route=>resolveEditor(route));
  await page.locator('#settings').click();
  await page.locator('#endpoint-list details>summary').first().click();
  await page.locator('[data-edit-endpoint]').first().click();
  await page.locator('#save-endpoint').click();
  const editorRoute=await bounded(heldEditor);
  await page.locator('#new-endpoint').click();
  await page.locator('#endpoint-name').fill('Keep this replacement editor');
  await editorRoute.fulfill({status:503,contentType:'application/json',body:JSON.stringify({ok:false,error:'Old editor discovery failed'})});
  await page.waitForTimeout(350);
  assert.equal(await page.locator('#endpoint-name').inputValue(),'Keep this replacement editor');
  assert.equal(await page.locator('#endpoint-save-status').innerText(),'');
  await page.unroute('**/api/models');
  await close();

  // Use an actually discovered catalog; model fields are selection-only now.
  let current=await state();
  const endpointResponse=await page.request.post(base+'/api/endpoint',{data:{project_id:current.project.id,name:'Race catalog',base_url:`http://127.0.0.1:${provider.address().port}/v1`}});
  const endpoint=(await endpointResponse.json()).result;
  assert.equal(endpointResponse.status(),200);
  assert.equal((await page.request.post(base+'/api/models',{data:{project_id:current.project.id,id:endpoint.id}})).status(),200);
  assert.equal((await page.request.post(base+'/api/settings',{data:{project_id:current.project.id,endpoint_id:endpoint.id,model:'race-model-a',reasoning:'low'}})).status(),200);
  await page.reload();await page.locator('.agent-label').first().waitFor();
  let resolveTest;
  const heldTest=new Promise(resolve=>{resolveTest=resolve;});
  await page.route('**/api/test',route=>resolveTest(route));
  await page.locator('#settings').click();
  await page.locator('#test-connection').click();
  const route=await bounded(heldTest);
  await close();
  await page.locator('#settings').click();
  await page.locator('#defaults-model').selectOption('race-model-b');
  await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({ok:true,result:'Old connection test completed'})});
  await page.waitForTimeout(350);
  assert.equal(await page.locator('#defaults-model').inputValue(),'race-model-b');
  assert.equal(await page.locator('#test-result').innerText(),'');
  assert.equal((await state()).project.title,'Race destination');
  assert.deepEqual(errors,[]);
  console.log('PASS obsolete endpoint success/failure and connection-test responses preserve later dialogs and project ownership.');
} finally {
  await browser?.close();
  server.kill();
  provider.close();
}
