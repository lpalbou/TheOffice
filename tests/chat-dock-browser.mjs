import {fetchState,serveLight} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let browser;
try{
 const port=await new Promise(r=>server.stdout.once('data',b=>r(Number(b.toString()))));
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});let revision=0;
 await page.addInitScript(()=>window.__officeSpatialTest={});
 // Three reads of one file collapse into one row; eight distinct calls clamp their strip to the last five rows.
 const call=(id,name,args)=>({id:'c-'+id,kind:'tool',text:'Calling '+name,time:new Date().toISOString(),run_id:'run-1',tool_call_id:id,tool_kind:'tool_call',name,arguments:args}),reply=(id,name,result)=>({id:'r-'+id,kind:'tool',text:name+' → '+result,time:new Date().toISOString(),run_id:'run-1',tool_call_id:id,tool_kind:'tool_result',name,result});
 const reads=[1,2,3].flatMap(n=>[call('read'+n,'read_file',{path:'index.html',start_line:n*10,end_line:n*10+9}),reply('read'+n,'read_file',`File: index.html (10 lines)\n\n${n*10}: <p>${n}</p>`)]);
 const many=[...'abcdefgh'].flatMap(x=>[call('many-'+x,'read_file',{path:x+'.js'}),reply('many-'+x,'read_file',`File: ${x}.js (1 line)\n\n1: ${x}`)]);
 const plan=Array.from({length:30},(_,i)=>`Paragraph ${i+1} of a long plan.`).join('\n\n');
 const light=await serveLight(page);await page.route('**/api/state',async route=>{const s=await (await fetchState(route)).json();const a=s.agents.find(a=>a.name==='Ada'),time=new Date().toISOString();a.history=[
 {id:'c1',kind:'tool',text:'Calling read_file · {"path":"design/a.svg"}',time},
 ...(revision?[{id:'r1',kind:'tool',text:'read_file → File: design/a.svg (1 lines)\n\n1: <svg>FULL_SVG</svg>',time}]:[]),
 {id:'a1',kind:'agent',text:'Checking the palette.',time},
 {id:'c2',kind:'tool',text:'Calling list_files · {}',time,run_id:'run-1',tool_call_id:'x',tool_kind:'tool_call',name:'list_files',arguments:{}},
 {id:'r2',kind:'tool',text:'list_files → ["design/a.svg"]',time,run_id:'run-1',tool_call_id:'x',tool_kind:'tool_result',name:'list_files',result:'["design/a.svg"]'},
 ...reads,{id:'long',kind:'agent',text:plan,time},...many,
 {id:'revision',kind:'agent',text:'Fixture revision '+revision,time}];await route.fulfill({json:light(s)});});
 await page.goto(`http://127.0.0.1:${port}`);await page.getByRole('button',{name:/Talk to Ada/}).click();await page.waitForTimeout(1400);
 const history=page.locator('#chat-history');assert.equal(await history.locator('.tool-call').count(),13);assert.equal(await history.locator('details[open]').count(),0);
 assert.equal(await page.locator('#chat-avatar .avatar').innerText(),'A');assert(await page.locator('#stop-run').isHidden(),'Stop shows only while a run is live');assert.match(await page.locator('#visit-screen').innerText(),/Open workstation/);
 // Tool calls read as sentences under the agent's text; same-tool, same-file calls collapse into one row.
 const group=history.locator('.tool-group');assert.equal(await group.count(),1);assert.match(await group.locator(':scope > summary').innerText(),/^Read index\.html ×3/);assert.equal(await group.locator('.tool-call').count(),3);
 await group.locator(':scope > summary').click();assert.match(await group.locator('.tool-call').first().locator(':scope > summary').innerText(),/^Read index\.html lines 10–19/);
 assert.match(await history.locator('[data-chat-key="c2"] > summary').innerText(),/^Listed project files · 1 file/);
 const strip=history.locator('.tool-strip.clamped');assert.equal(await strip.count(),1);assert.equal(await strip.locator(':scope > .tool-row:visible').count(),5);assert.match(await strip.locator('.tool-strip-toggle').innerText(),/Show 3 earlier tool calls/);
 await strip.locator('.tool-strip-toggle').click();const unfolded=history.locator('.tool-strip.unfolded');assert.equal(await unfolded.locator(':scope > .tool-row:visible').count(),8);
 // Long messages fold like the room's, with a Show more link.
 const long=history.locator('[data-chat-key="long"]');assert(await long.evaluate(e=>e.classList.contains('foldable')&&!e.classList.contains('expanded')));const folded=await long.locator('.chat-text').evaluate(e=>[e.clientHeight,e.scrollHeight]);assert(folded[0]<folded[1]/2,'long message folds');
 assert.equal(await long.locator('.message-toggle').innerText(),'Show more ↓');await long.locator('.message-toggle').click();assert.equal(await long.locator('.message-toggle').innerText(),'Show less ↑');assert.equal(await long.locator('.chat-text').evaluate(e=>e.clientHeight===e.scrollHeight),true);
 const tool=history.locator('[data-chat-key="c1"]');assert.match(await tool.locator(':scope > summary').innerText(),/^Read design\/a\.svg/);await tool.locator(':scope > summary').click();
 revision=1;await history.getByText('Fixture revision 1').waitFor();assert(await tool.evaluate(e=>e.open));assert.equal(await history.locator('.tool-call').count(),13);assert.match(await tool.locator('.tool-result').innerText(),/FULL_SVG/);
 assert(await group.evaluate(e=>e.open),'an opened row stays open across polls');assert(await long.evaluate(e=>e.classList.contains('expanded')),'an unfolded message stays unfolded across polls');assert.equal(await history.locator('.tool-strip.unfolded').count(),1,'an unfolded strip stays unfolded across polls');
 const before=await page.locator('#chat').boundingBox();
 await page.evaluate(()=>{const f=window.__officeSpatialTest.figures.get('Ada');for(const child of f.g.children)child.position.y+=.7;f.g.rotation.y+=.5;});await page.waitForTimeout(300);const after=await page.locator('#chat').boundingBox();assert(Math.abs(before.y-after.y)<1&&Math.abs(before.x-after.x)<1,'Avatar pose must not move the chat');
 await page.locator('#visit-screen').click();await page.waitForTimeout(1000);
 for(const width of [1440,1000,400]){
  await page.setViewportSize({width,height:1000});
  const dock=await page.locator('.view-tools').evaluate(el=>{const boxes=[...el.querySelectorAll('button')].filter(e=>!e.hidden).map(e=>e.getBoundingClientRect());return {ys:boxes.map(b=>b.y),h:el.getBoundingClientRect().height,scroll:el.scrollWidth,width:el.clientWidth};});
  assert(Math.max(...dock.ys)-Math.min(...dock.ys)<2,'Dock is one row at '+width);assert(dock.h<75);
  const rooms=page.locator('#rooms-overview');
  // Keyboard focus scrolls overflow controls into view on narrow displays.
  const last=page.locator('.view-tools button:visible').last();await last.focus();assert(await last.isVisible());
 }
 await page.setViewportSize({width:1440,height:1000});await page.screenshot({path:'test-results/chat-dock.png'});
 console.log('PASS chat pairing/full details/poll disclosure, tool sentences, same-file collapse, strip clamp, message fold, stable position during pose changes, single-line dock desktop and mobile');
}finally{await browser?.close();server.kill();}
