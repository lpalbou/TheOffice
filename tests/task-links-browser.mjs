import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs';
import {openRoom,useDock} from './office-views.mjs';

// Task details still give a direct route to prerequisites. Also exercise the
// event feed and archive that shared the old dependency-view browser test.
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});
let browser;
try {
 const port=await new Promise((resolve,reject)=>{
  server.stdout.once('data',data=>resolve(Number(data.toString().trim())));
  server.once('exit',()=>reject(Error('Fixture exited')));
 });
 const base=`http://127.0.0.1:${port}`;
 browser=await launchBrowser();
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 page.setDefaultTimeout(10000);
 const errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.goto(base);
 await openRoom(page);
 const panels=await page.locator('#events-panel, #dm-panel').evaluateAll(nodes=>nodes.map(el=>el.id));
 assert.deepEqual(panels,['events-panel','dm-panel']);
 assert.equal(await page.locator('#dm-panel').getAttribute('open'),null);
 const events=page.locator('#events');
 if(!await events.isVisible())await page.locator('#events-panel summary').click();
 await page.waitForFunction(()=>document.querySelector('#events').scrollHeight>document.querySelector('#events').clientHeight);
 const atBottom=()=>page.waitForFunction(()=>{
  const el=document.querySelector('#events');
  return el.scrollHeight-el.scrollTop-el.clientHeight<16;
 });
 const createTask=async(title,owner,dependencies=[])=>{
  const response=await page.request.post(base+'/api/task',{data:{title,owner,state:'backlog',dependencies}});
  assert(response.ok(),await response.text());
  await page.waitForFunction(title=>document.querySelector('#events').textContent.includes(title),title);
 };
 await atBottom();
 await events.evaluate(el=>el.scrollTop=0);
 await createTask('New planned component','Linus',[1]);
 assert.equal(await events.evaluate(el=>el.scrollTop),0,'reading position is preserved');
 await events.evaluate(el=>el.scrollTop=el.scrollHeight);
 await createTask('Another component','Ada');
 await atBottom();
 const feed=await events.innerText();
 assert(feed.indexOf('New planned component')<feed.indexOf('Another component'),'earliest event first');
 await useDock(page,'#find-task');
 await page.locator('#task-search').fill('New planned component');
 await page.locator('#task-results button').click();
 const dependency=page.locator('.brief-dependencies [data-brief-task="1"]');
 await dependency.press('Enter');
 await page.getByRole('heading',{name:'QA card 01',exact:true}).waitFor();
 await page.getByRole('button',{name:'Close dialog'}).click();
 await useDock(page,'#project-files');
 await page.getByRole('button',{name:'Open folder'}).waitFor();
 const download=page.getByRole('link',{name:/Download project ZIP/});
 const archive=await page.request.get(new URL(await download.getAttribute('href'),base).href);
 assert.equal(archive.status(),200);
 assert.equal(archive.headers()['content-type'],'application/zip');
 const bytes=await archive.body();
 assert(bytes.includes(Buffer.from('index.html')));
 assert(!bytes.includes(Buffer.from('.office.json')));
 await page.getByRole('button',{name:'Close dialog'}).click();
 await useDock(page,'#home-view');
 await page.locator('.agent-label:visible').first().waitFor();
 assert.deepEqual(errors,[]);
 console.log('PASS event feed scroll, task prerequisite navigation, archive and room return');
}finally{
 await browser?.close();
 server.kill();
}
