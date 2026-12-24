// A code block's toolbar has icon buttons with tooltips: copy and wrap, plus the error when the block is the request of a
// failed tool call, opened in place above the code (the chat row and the workstation session alike).
import {chromium} from 'playwright';import {spawn} from 'node:child_process';import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))});
 browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1000,height:1000}}),errors=[];page.on('pageerror',e=>{if(/code-view|chat-history|session-renderer/.test(e.stack||''))errors.push(e.stack);});   // the fixture's app.js keeps polling the page this test replaced
 await page.goto(`http://127.0.0.1:${port}`);
 await page.evaluate(async()=>{
  const {renderChatHistory}=await import('/static/chat-history.js');const {renderTool}=await import('/static/session-renderer.js');const {hydrateCode}=await import('/static/code-view.js');
  const t='2026-11-15T12:47:00Z',source=Array.from({length:73},(_,i)=>`print(${i})`).join('\n');
  const history=(id,result)=>[{kind:'user',text:'probe',time:t},{kind:'tool',tool_kind:'tool_call',name:'write_file',arguments:{path:`docs/_probe${id}.py`,content:source},tool_call_id:'c'+id,run_id:'r1',time:t},
                              {kind:'tool',tool_kind:'tool_result',name:'write_file',result,tool_call_id:'c'+id,run_id:'r1',time:t}];
  document.body.innerHTML='<section id="chat" style="position:static;width:640px;height:620px;display:flex;flex-direction:column"><div id="chat-history"></div></section><div id="bad-session" style="width:640px"></div>';
  // The chat as the office mounts it (app.js: renderChatHistory on #chat-history); a test switches its history.
  window.showChat=(scope,result)=>renderChatHistory(document.getElementById('chat-history'),{name:'Linus',color:'#8cf',history:history(scope,result)},[{id:'r1',status:'completed'}],scope,{agents:[],tasks:[],avatar:()=>'<span class="avatar"></span>'});
  const session=document.getElementById('bad-session');
  session.innerHTML=renderTool({call:{name:'write_file',arguments:{path:'docs/_probe3.py',content:source},time:t},result:{name:'write_file',text:JSON.stringify({error:'Disk quota exceeded'}),time:t},index:0},{status:'completed'});
  session.querySelector('details').open=true;await hydrateCode(session);
 });
 const open=async()=>{await page.locator('#chat-history details.tool-row').first().evaluate(d=>{d.open=true});await page.locator('#chat-history .code-view[data-ready="true"]').waitFor();};
 const buttons=root=>page.locator(`${root} .code-toolbar button`).evaluateAll(bs=>bs.map(b=>({cls:b.className,title:b.title,label:b.getAttribute('aria-label'),text:b.textContent.trim(),icon:!!b.querySelector('svg')})));
 const check=list=>{for(const b of list){assert(b.icon,b.cls);assert.equal(b.text,'',`${b.cls} shows an icon, not a word`);assert.equal(b.label,b.title);}};

 // A call that went well: two icons, copy and wrap.
 await page.evaluate(()=>showChat('1','Wrote docs/_probe1.py (73 lines)'));await open();
 const ok=await buttons('#chat-history');assert.deepEqual(ok.map(b=>b.title),['Copy code','Wrap lines']);check(ok);
 const wrap=page.locator('#chat-history .code-wrap');await wrap.click();
 assert.equal(await wrap.getAttribute('aria-pressed'),'true');assert.equal(await wrap.getAttribute('title'),'Stop wrapping lines');
 assert(await page.locator('#chat-history .code-view').evaluate(v=>v.classList.contains('wrapped')));
 await wrap.click();assert.equal(await wrap.getAttribute('aria-pressed'),'false');assert.equal(await wrap.getAttribute('title'),'Wrap lines');
 await page.context().grantPermissions(['clipboard-read','clipboard-write'],{origin:`http://127.0.0.1:${port}`});
 const copy=page.locator('#chat-history .code-copy');await copy.click();await page.waitForFunction(()=>document.querySelector('#chat-history .code-copy').title!=='Copy code');
 assert.equal(await copy.getAttribute('title'),'Copied');
 assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),Array.from({length:73},(_,i)=>`print(${i})`).join('\n'));

 // A failed call: three icons; the error opens in place above the code and closes again.
 await page.evaluate(()=>showChat('2','ERROR: docs/_probe2.py is outside the files this task may write.'));await open();
 const bad=await buttons('#chat-history');assert.deepEqual(bad.map(b=>b.title),['Show the error','Copy code','Wrap lines']);check(bad);
 const panel=page.locator('#chat-history .code-error-panel'),error=page.locator('#chat-history .code-error');assert(await panel.isHidden());
 await error.click();assert(await panel.isVisible());assert.match(await panel.innerText(),/outside the files this task may write/);
 assert.equal(await error.getAttribute('aria-expanded'),'true');assert.equal(await error.getAttribute('title'),'Hide the error');
 const [panelBox,codeBox]=await Promise.all([panel.boundingBox(),page.locator('#chat-history .code-scroll').boundingBox()]);assert(panelBox.y<codeBox.y,'the error sits above the code');
 await page.locator('#chat-history .tool-row').first().screenshot({path:'test-results/code-toolbar-error.png'});
 await error.click();assert(await panel.isHidden());assert.equal(await error.getAttribute('aria-expanded'),'false');

 // The workstation session's failed step has the same three icons.
 const session=await buttons('#bad-session');assert.deepEqual(session.map(b=>b.title),['Show the error','Copy code','Wrap lines']);check(session);
 await page.locator('#bad-session .code-error').click();assert.match(await page.locator('#bad-session .code-error-panel').innerText(),/Disk quota exceeded/);
 assert.deepEqual(errors,[]);
 console.log('PASS code toolbar: copy and wrap icons with tooltips, and the error in place for a failed call');
}finally{await browser?.close();server.kill();}
