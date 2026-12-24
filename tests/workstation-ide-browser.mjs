// The workstation reads like a live session and an IDE: turns with indented tools, a live Now entry closing the timeline,
// ranged reads at their real line numbers, and a code workspace with an explorer that tags inputs, marks
// changed files and follows the file the agent is writing.
import {fetchState,serveLight} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});
let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString().trim())));server.once('exit',c=>reject(Error('Fixture exited '+c)))});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const time=new Date().toISOString(),call=(name,id,args)=>({kind:'tool_call',name,tool_call_id:id,arguments:args,time}),result=(name,id,text)=>({kind:'tool_result',name,tool_call_id:id,text,time});
 const files=[{path:'index.html',bytes:120,modified:1},{path:'notes.md',bytes:40,modified:1},{path:'src/game.js',bytes:300,modified:1},{path:'design/logo.svg',bytes:60,modified:1}];
 await page.route('**/api/files*',route=>route.fulfill({json:{files,truncated:false}}));
 await page.route('**/api/artifact-text*',route=>{const path=new URL(route.request().url()).searchParams.get('path');route.fulfill({contentType:'text/plain',body:path==='notes.md'?'# Release notes\n\nModules are split.':`// ${path}\nexport const ready = true;\n`})});
 const light=await serveLight(page);await page.route('**/api/state*',async route=>{const response=await fetchState(route),state=await response.json(),task=state.tasks[0];task.owner='Linus';task.input_paths=['design/logo.svg'];task.preview='index.html';
  state.runs.push({id:'live-run',agent:'Linus',task_id:task.id,task_version:task.version,kind:'task',status:'running',activity:'Thinking',created:time,steps:3,configuration:{model:'fixture',reasoning:'off',turn_limit:50},trace:[
   {kind:'request',text:'Build the game in modules.',time},
   {kind:'response',text:'I will read the boss section first.',time},
   call('read_file','r1',{path:'src/game.js',start_line:340,end_line:342}),result('read_file','r1','File: /w/src/game.js (3 lines)\n\n340: const a = 1;\n341: const b = 2;\n342: const c = 3;'),
   call('edit_file','e1',{path:'notes.md',pattern:'old',replacement:'new'}),result('edit_file','e1','Edited notes.md'),
   {kind:'response',text:'Now I split the game loop into its own module.',time},
   call('write_file','w1',{path:'src/game.js',content:'export const ready = true;'})]});
  await route.fulfill({response,json:light(state)});});
 await page.goto(`http://127.0.0.1:${port}`);
 await page.getByRole('button',{name:/Talk to Linus/}).evaluate(e=>e.click());await page.locator('#visit-screen').click();
 // Session is the live view; Now is its last entry.
 assert.equal(await page.locator('[data-screen-tab="session"]').getAttribute('class'),'active');
 await page.locator('#session-log .session-turn').first().waitFor();
 assert.equal(await page.locator('#session-log .session-turn').count(),2);
 assert.equal(await page.locator('#session-log .session-turn').nth(0).locator('.turn-tools .session-tool').count(),2);
 assert.match(await page.locator('#session-log .session-turn').nth(1).locator('.turn-label').innerText(),/Turn 2/i);
 await page.locator('#session-log #screen-activity .workstation-computing progress').waitFor();
 assert.match(await page.locator('#screen-activity .session-now-label').innerText(),/Now/i);
 // A ranged read shows the file's own line numbers.
 await page.locator('#session-log details.session-tool').first().locator('summary').click();
 await page.locator('#session-log details.session-tool[open] .code-gutter').waitFor();
 assert.match(await page.locator('#session-log details.session-tool[open] .code-gutter').innerText(),/^340\n341\n342/);
 assert.match(await page.locator('#session-log details.session-tool[open] .code-toolbar').innerText(),/lines 340–342/);
 // The code workspace is an IDE.
 await page.locator('[data-screen-tab="desk"]').click();
 await page.locator('.ide-explorer .ide-file').first().waitFor();
 const file=p=>page.locator(`.ide-file[data-path="${p}"]`);
 assert.equal(await file('src/game.js').evaluate(e=>e.classList.contains('editing')&&e.classList.contains('selected')),true,'follows the file being written');
 assert.equal(await file('notes.md').locator('.ide-dot').count(),1,'changed in this run');
 assert.match(await file('design/logo.svg').innerText(),/input/);
 await page.locator('#ide-editor .code-view').waitFor();assert.match(await page.locator('#ide-editor').innerText(),/src\/game\.js/);
 await file('notes.md').click();
 await page.locator('#ide-editor .ide-markdown h1').waitFor();
 assert.equal(await page.locator('#ide-editor .ide-markdown h1').innerText(),'Release notes');
 await page.waitForTimeout(1500);// the next poll keeps the reader's choice
 assert.equal(await file('notes.md').evaluate(e=>e.classList.contains('selected')),true);
 await page.getByRole('button',{name:'Follow the agent'}).click();
 await page.waitForFunction(()=>document.querySelector('.ide-file[data-path="src/game.js"]')?.classList.contains('selected'));
 // Ships: the latest run of the task shows its published preview, live, and the files it changed open in the IDE.
 await page.locator('[data-screen-tab="ships"]').click();
 const frame=page.frameLocator('#screen-ships .ws-ship-preview iframe');
 await frame.getByRole('button',{name:'Try me'}).click();await frame.getByRole('button',{name:'Works'}).waitFor();
 await page.locator('#screen-ships button[data-open-file="notes.md"]').click();
 assert.equal(await page.locator('[data-screen-tab="desk"]').getAttribute('class'),'active');
 await page.waitForFunction(()=>document.querySelector('.ide-file[data-path="notes.md"]')?.classList.contains('selected'));
 // Inputs: the request and the task packet as received.
 await page.locator('[data-screen-tab="inputs"]').click();
 assert.match(await page.locator('#screen-inputs').innerText(),/Build the game in modules\./);
 assert.match(await page.locator('#screen-inputs').innerText(),/INPUT FILES[\s\S]*logo\.svg/i);
 assert.deepEqual(errors,[]);
 console.log('PASS: session turns with indented tools, live Now entry, ranged reads at real line numbers, IDE desk with inputs, changes, live editing, file viewer and follow mode, published preview in Ships, and the run inputs.');
}finally{await browser?.close();server.kill()}
