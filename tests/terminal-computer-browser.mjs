import {useDock} from './office-views.mjs';
import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_terminal_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
try{
 const info=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(JSON.parse(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${info.port}`;
 browser=await launchBrowser();const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>window.__officeSpatialTest={});await page.goto(base);
 const open=async()=>{await useDock(page,'#shared-table');await page.locator('#resize-table').click();};
 const tab=name=>page.locator(`[data-computer-tab=${name}]`).click();
 const terminal=lane=>page.evaluate(({pid,lane})=>{const e=window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:${lane}`);if(!e)return null;let text='';for(let n=0;n<e.term.buffer.active.length;n++)text+=e.term.buffer.active.getLine(n).translateToString(true)+'\n';return {id:e.id,text,cols:e.term.cols,rows:e.term.rows};},{pid:info.project,lane});
 const waitText=async(lane,text)=>{await page.waitForFunction(({pid,lane,text})=>{const e=window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:${lane}`);if(!e)return false;let value='';for(let i=0;i<e.term.buffer.active.length;i++)value+=e.term.buffer.active.getLine(i).translateToString(true)+'\n';return value.includes(text);},{pid:info.project,lane,text},{timeout:10000});};
 const type=async(host,text)=>{await page.locator(host+' .xterm-helper-textarea').focus();await page.keyboard.type(text);await page.keyboard.press('Enter');};
 await open();assert.equal(await page.locator('#table-task').inputValue(),String(info.program));
 // The dock follows the view: Prototype is the highlighted button while the Project computer is open, Room after it closes.
 const dock=()=>page.evaluate(()=>[...document.querySelectorAll('.view-tools button.active')].map(b=>b.id));
 assert.deepEqual(await dock(),['shared-table']);assert.equal(await page.locator('#shared-table').getAttribute('aria-current'),'page');
 await page.locator('#table-close').click();assert.deepEqual(await dock(),['home-view']);assert.equal(await page.locator('#shared-table').getAttribute('aria-current'),null);
 await useDock(page,'#shared-table');assert.deepEqual(await dock(),['shared-table']);await page.locator('#board-view').click();assert.deepEqual(await dock(),['board-view']);
 await open();assert.deepEqual(await dock(),['shared-table']);
 assert.equal(await page.locator('.owner-terminal').count(),0,'opening computer must not launch a program');
 await page.locator('[data-run-solution]').click();await waitText('solution:'+info.program,'Name?');
 await type('.computer-solution-host','Ada');await waitText('solution:'+info.program,'HELLO Ada');
 assert.match((await terminal('solution:'+info.program)).text,/TTY: True True/);
 await page.screenshot({path:'/tmp/office-central-solution.png'});
 await tab('expert');await waitText('expert','%');
 await type('.computer-expert-host',"mkdir -p manual; cd manual; printf 'from expert' > note.txt; printf '\\nEXPERT_READY\\n'");await waitText('expert','EXPERT_READY');
 await type('.computer-expert-host',"printf 'HERE:'; pwd");await waitText('expert','/manual');const expert=await terminal('expert');
 await type('.computer-expert-host','sleep 60');await page.waitForTimeout(150);await page.keyboard.press('Control+c');await type('.computer-expert-host',"printf '\\nINTERRUPTED_OK\\n'");await waitText('expert','INTERRUPTED_OK');
 await type('.computer-expert-host','python3 ../tui.py');await waitText('expert','Full screen TUI ready');
 assert.equal(await page.evaluate(pid=>window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:expert`).term.buffer.active.type,info.project),'alternate');
 await page.keyboard.press('q');await waitText('expert','TUI_EXIT:q');
 assert.equal(await page.evaluate(pid=>window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:expert`).term.buffer.active.type,info.project),'normal');
 // Drop an input acknowledgement after the server accepted it. Retry must not repeat the command.
 let dropped=false;await page.route('**/api/terminal',async route=>{const d=route.request().postDataJSON();if(!dropped&&d.action==='input'){dropped=true;await route.fetch();return route.abort('connectionreset');}return route.continue();});
 await type('.computer-expert-host',"printf x >> once.txt");await type('.computer-expert-host',"printf 'COUNT:'; wc -c < once.txt");await waitText('expert','COUNT:');
 await page.waitForFunction(pid=>!window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:expert`).sending,info.project);
 const once=await page.request.get(base+'/api/artifact-text?'+new URLSearchParams({project_id:info.project,path:'manual/once.txt'}));assert.equal(await once.text(),'x');assert(dropped);await page.unroute('**/api/terminal');
 await tab('files');await page.locator('[type=search]').fill('manual/note');await page.getByRole('button',{name:/manual\/note.txt/}).click();await page.locator('#screen-file').getByText('from expert',{exact:true}).waitFor();
 await page.screenshot({path:'/tmp/office-central-files.png'});await page.locator('#screen-file').press('Escape');await page.locator('[type=search]').fill('unsafe.txt');await page.getByRole('button',{name:/unsafe.txt/}).click();await page.locator('#screen-file').getByText('<script>window.FILE_EXECUTED=true</script>',{exact:true}).waitFor();assert.equal(await page.evaluate(()=>window.FILE_EXECUTED),undefined);await page.locator('.ws-window-close').click();
 await tab('expert');assert.equal((await terminal('expert')).id,expert.id);await type('.computer-expert-host',"printf 'STILL:'; pwd");await waitText('expert','STILL:');
 const cols=(await terminal('expert')).cols;await page.setViewportSize({width:900,height:800});await page.waitForTimeout(250);assert((await terminal('expert')).cols<cols);
 for(const size of [{width:2048,height:1152},{width:900,height:800},{width:760,height:650}]){
  await page.setViewportSize(size);await page.waitForTimeout(200);
  assert(await page.locator('.computer-expert-host').evaluate(host=>{const v=host.querySelector('.terminal-canvas').getBoundingClientRect(),s=host.querySelector('.xterm-screen').getBoundingClientRect();return s.right<=v.right+1&&s.bottom<=v.bottom+1&&s.left>=v.left-1&&s.top>=v.top-1;}),JSON.stringify(size));
 }
 await page.setViewportSize({width:1440,height:1000});await page.locator('#resize-table').click();await page.waitForTimeout(800);
 assert(await page.locator('.computer-expert-host').evaluate(host=>{const v=host.querySelector('.terminal-canvas').getBoundingClientRect(),s=host.querySelector('.xterm-screen').getBoundingClientRect();return s.right<=v.right+1&&s.bottom<=v.bottom+1;}),'Projected terminal must fit too');
 await page.locator('#resize-table').click();await page.setViewportSize({width:900,height:800});await page.waitForTimeout(200);
 await page.screenshot({path:'/tmp/office-expert-terminal.png'});
 // Web programs still support capture, interaction, relaunch and sandbox isolation.
 await tab('solution');await page.locator('#table-task').selectOption(String(info.web));await page.frameLocator('#table-app').getByRole('button',{name:'Try me'}).click();await page.frameLocator('#table-app').getByRole('button',{name:'Works'}).waitFor();
 await page.locator('#table-reset').click();await page.frameLocator('#table-app').getByRole('button',{name:'Try me'}).waitFor();await page.locator('#table-comment').click();await page.locator('#table-message').waitFor();await page.locator('#cancel-table-feedback').click();
 // A solution with a page and a program shows the page alone, over the whole pane. Its console is another view, never a split.
 const boxes=()=>page.evaluate(()=>{const h=s=>{const e=document.querySelector(s);return e&&!e.hidden?Math.round(e.getBoundingClientRect().height):0};return {pane:h('.computer-solution'),bar:h('.computer-deliverable'),page:h('#table-app'),program:h('.computer-program'),run:document.querySelectorAll('[data-run-solution]').length,terminals:document.querySelectorAll('.computer-solution-host .owner-terminal').length};});
 await page.locator('#table-task').selectOption(String(info.both));await page.frameLocator('#table-app').getByRole('button',{name:'Try me'}).waitFor();
 let b=await boxes();assert(b.page>=b.pane-b.bar-2&&b.program===0&&b.run===0&&b.terminals===0,'the page fills the pane: '+JSON.stringify(b));
 await page.locator('#table-view').click();b=await boxes();assert(b.page===0&&b.program>=b.pane-b.bar-2&&b.run===1&&b.terminals===0,'the console replaces the page: '+JSON.stringify(b));
 assert(await page.locator('#table-comment').isHidden()&&await page.locator('#table-reset').isHidden());
 await page.locator('#table-view').click();b=await boxes();assert(b.page>=b.pane-b.bar-2&&b.program===0,'back to the page: '+JSON.stringify(b));
 await page.locator('#table-task').selectOption(String(info.web));assert(await page.locator('#table-view').isHidden(),'a page without a program has no console');
 await page.locator('#table-task').selectOption(String(info.program));assert(await page.locator('#table-view').isHidden()&&await page.locator('[data-run-solution]').isVisible(),'a program without a page shows its launch bar');
 // The checkpoint, the build QA last passed, is listed first among the solutions and opens the frozen copy on its own address,
 // not the working files, which have changed since.
 const sites=(await (await page.request.get(base+'/api/state')).json()).preview_sites,frozenSite=sites['accepted-builds/'+info.checkpoint];assert(frozenSite&&frozenSite!==sites['']);
 assert.match(await page.locator('#table-task optgroup[label=Solutions] option').first().innerText(),/^\[Last QA-passed build\] The application · passed QA .* with #\d+ · 1 not verified yet$/);
 await page.locator('#table-task').selectOption('checkpoint');await page.frameLocator('#table-app').getByRole('button',{name:'Try me'}).waitFor();
 assert((await page.locator('#table-app').getAttribute('src')).startsWith(frozenSite+'/'),'the checkpoint is served from its own address');
 assert.equal(await page.frameLocator('#table-app').locator('#later').count(),0,'it shows the build as QA tested it, without the later edit');
 assert(await page.locator('#table-view').isHidden()&&await page.locator('#table-fullscreen').isVisible()&&await page.locator('#table-comment').isVisible(),'page only: full screen and feedback, no program console');
 await page.locator('#table-reset').click();await page.frameLocator('#table-app').getByRole('button',{name:'Try me'}).waitFor();assert((await page.locator('#table-app').getAttribute('src')).startsWith(frozenSite+'/'),'Relaunch stays on the checkpoint');
 await page.locator('#table-task').selectOption(String(info.both));await page.frameLocator('#table-app').locator('#later').waitFor();   // the task's own entry is the working copy
 // Keyboard and full screen are covered in both browser engines by tests/computer-keyboard-browser.mjs.
 // Session survives closing/reopening the computer, reload, and switching selected projects.
 await page.locator('#table-close').click();await open();await tab('expert');assert.equal((await terminal('expert')).id,expert.id);
 await page.reload();await open();await tab('expert');await waitText('expert','/manual');assert.equal((await terminal('expert')).id,expert.id);
 const wrong=await page.request.post(base+'/api/terminal',{data:{project_id:info.other,action:'input',id:expert.id,data:'touch WRONG\r',sequence:999}});assert.equal(wrong.status(),404);
 const noScope=await page.request.post(base+'/api/terminal',{data:{action:'create'}});assert.equal(noScope.status(),400);
 const cross=await page.request.post(base+'/api/terminal',{headers:{Origin:'http://stranger.test'},data:{project_id:info.project,action:'create'}});assert.equal(cross.status(),403);
 const crossOutput=await page.request.get(base+'/api/terminal-output?'+new URLSearchParams({project_id:info.project,id:expert.id}),{headers:{Origin:'http://stranger.test'}});assert.equal(crossOutput.status(),403);
 const invalidate=await page.request.post(base+'/api/terminal',{data:{project_id:info.project,id:expert.id,action:'close'}});assert.equal(invalidate.status(),200);
 await page.route('**/api/terminal',route=>{const d=route.request().postDataJSON();if(d.action==='close'&&d.id===expert.id)return route.fulfill({status:404,json:{ok:false,error:'Terminal session not found in this project.'}});return route.continue();});
 await page.locator('[data-new-expert]').click();await page.waitForFunction(({pid,id})=>window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:expert`)?.id!==id,{pid:info.project,id:expert.id});
 await page.unroute('**/api/terminal');
 await page.request.post(base+'/api/project',{data:{id:info.other}});const state=await (await page.request.get(base+'/api/state')).json();assert.equal(state.project.id,info.other);
 const still=await page.request.get(base+'/api/terminal-session?'+new URLSearchParams({project_id:info.project,id:expert.id}));assert.equal(still.status(),200);
 await page.locator('.computer-expert-host [data-terminal=end]').click();await page.waitForFunction(()=>document.querySelector('.computer-expert-host [role=status]')?.textContent.includes('ended'));
 assert.deepEqual(errors,[]);console.log('PASS central program launch, real interactive TTY, shell persistence, full-screen TUI, deduplicated input after lost acknowledgement, Ctrl-C, files, safe rendering, resize, reconnect/reload, project isolation, cross-origin refusal, web preview/capture/relaunch and session stop');
}finally{server.kill();await browser?.close();}
