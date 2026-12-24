import {spawn} from 'node:child_process';
import {chromium} from 'playwright';
import assert from 'node:assert/strict';

const server=spawn('.venv/bin/python',['tests/serve_scope_fixture.py'],{stdio:['ignore','pipe','inherit']});
let browser;
try{
 const info=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(JSON.parse(b)));server.once('exit',()=>reject(Error('fixture exited')))});
 browser=await chromium.launch({channel:'chrome',headless:true});
 for(const width of [1440,900]){
  const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:'+info.port);await page.locator('#project-switch:enabled').waitFor();
  if(await page.locator('#workspace').evaluate(e=>e.classList.contains('collapsed')))await page.locator('#workspace-toggle').click();
  await page.locator('#delivery-panel summary').first().click();
  await page.getByText('Delivery manager · Theo',{exact:true}).waitFor();
  await page.getByText('Verify the integrated application',{exact:true}).waitFor();
  await page.locator('#delivery-dashboard details summary').click();
  await page.locator('#delivery-dashboard').getByText('The main user workflow works.',{exact:true}).waitFor();
  const geometry=await page.locator('#delivery-dashboard').evaluate(e=>({width:e.clientWidth,scroll:e.scrollWidth}));
  assert(geometry.scroll<=geometry.width+1,'dashboard must fit its sidebar');
  await page.screenshot({path:`/tmp/office-delivery-dashboard-${width}.png`});
  await page.getByRole('button',{name:'Talk to Theo',exact:true}).click();
  await page.locator('#chat').waitFor();assert.match(await page.locator('#chat-name').innerText(),/Theo/);
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS live delivery dashboard, shared product criteria, responsive layout and manager navigation');
}finally{await browser?.close();server.kill();}
