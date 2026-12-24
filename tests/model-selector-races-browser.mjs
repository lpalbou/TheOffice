// Exercise the actual selector component with controlled discovery completion order.
import {spawn} from 'node:child_process';
import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const fixture=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try {
 const port=await new Promise(r=>fixture.stdout.once('data',b=>r(Number(b.toString()))));
 browser=await chromium.launch({channel:'chrome'});const page=await browser.newPage();
 await page.route('**/selector-fixture',r=>r.fulfill({contentType:'text/html',body:'<main id="fixture"></main>'}));
 await page.goto(`http://127.0.0.1:${port}/selector-fixture`);
 await page.evaluate(async()=>{
  const {modelSelectorMarkup,mountModelSelector}=await import('/static/model-select.js');
  window.sample={project:{id:'one'},config:{endpoint_id:'a',model:'a-model',reasoning:'high',endpoints:[{id:'a',name:'First',models:['a-model']},{id:'b',name:'Second',models:['b-model']}],model_capabilities:{a:{'a-model':{reasoning_levels:['low','high']}},b:{'b-model':{reasoning_levels:[]}}}}};
  window.pending=[];document.querySelector('#fixture').innerHTML=modelSelectorMarkup('test');
  window.selector=mountModelSelector({prefix:'test',inherit:true,getState:()=>window.sample,poll:async()=>{},api:()=>new Promise(resolve=>window.pending.push(resolve))});
 });
 await page.locator('#test-endpoint').selectOption('b');
 await page.locator('#test-endpoint').selectOption('a');
 await page.evaluate(()=>window.pending[1]());await page.locator('#test-model').selectOption('a-model');await page.locator('#test-reasoning').selectOption('high');
 await page.evaluate(()=>window.pending[0]());await page.waitForTimeout(50);
 assert.equal(await page.locator('#test-model').inputValue(),'a-model');assert.equal(await page.locator('#test-reasoning').inputValue(),'high');
 await page.locator('#test-endpoint').selectOption('b');await page.evaluate(()=>window.pending[2]());await page.locator('#test-model').selectOption('b-model');
 assert.equal((await page.evaluate(()=>window.selector.value())).reasoning,'off');
 await page.locator('#test-refresh').click();await page.evaluate(()=>{window.sample.project.id='two';document.querySelector('#test-model-status').textContent='Keep new project state';window.pending[3]();});await page.waitForTimeout(50);
 assert.equal(await page.locator('#test-model-status').textContent(),'Keep new project state');
 console.log('PASS latest provider wins, dependent reasoning resets, nonreasoning override disables reasoning, stale project discovery cannot repaint.');
} finally {await browser?.close();fixture.kill();}
