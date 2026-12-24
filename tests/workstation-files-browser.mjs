// Files listed in a workstation's Inputs, Desk and Ships views open inside the monitor, in one file window: images
// (SVG through <img>), web pages and PDFs in a sandboxed frame of their preview site, Markdown rendered with its
// mermaid diagrams (a broken fence shows its source and the error), and any other text as code with line numbers.
// The window survives the polls that repaint the view beneath it, closes on Escape, on its close button and on a view
// switch, and stays inside the 1100×620 screen with only its body scrolling, also when the screen is maximized.
// Screenshots go to $SCREENSHOTS (default test-results/).
import {fetchState,serveLight} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const shots=process.env.SCREENSHOTS||'test-results';fs.mkdirSync(shots,{recursive:true});
const sandbox=fs.readFileSync('static/app.js','utf8').match(/const PREVIEW_FRAME='sandbox="([^"]+)"/)?.[1];assert(sandbox,'PREVIEW_FRAME is missing from static/app.js');
// Mara's document is the office's own architecture page: flowcharts with subgraphs, HTML labels and a state diagram.
const ARCHITECTURE=fs.readFileSync('docs/architecture.md','utf8')+'\n\nThe release plan is in [the plan](../notes/plan.md).\n';
const FENCES=ARCHITECTURE.match(/```mermaid/g).length,FIRST_LABEL=ARCHITECTURE.match(/```mermaid[\s\S]*?\["([^"<]+)/)[1];
const BROKEN='# Draft\n\n```mermaid\nflowchart LR\n  A[Start --> B(\n```\n';
const TEXT={'docs/architecture.md':ARCHITECTURE,'docs/broken.md':BROKEN,'notes/plan.md':'# Plan\n\n1. Ship it.','src/model.js':'export const a = 1;\nexport const b = 2;\nexport const c = 3;\n','design/tokens.json':'{"colors":{"accent":"#b9d6a3","ink":"#101d24","paper":"#f6f4ee","warning":"#d5b86d","danger":"#de937a"},"radius":[4,8,12]}'};
// Served from the project's own preview site (index.html is the fixture's real file).
const SITE={'/design/logo.svg':['image/svg+xml','<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60"><rect width="120" height="60" rx="8" fill="#b9d6a3"/><text x="16" y="38" font-size="20" font-family="sans-serif" fill="#101d24">Atelier</text><script>top.svgScriptRan=true</script></svg>'],
 '/pages/launch.html':['text/html','<!doctype html><title>Launch</title><style>body{margin:0;font:16px/1.5 system-ui,sans-serif;color:#1d2a2f;background:#f6f4ee}header{padding:48px 56px;background:linear-gradient(120deg,#b9d6a3,#e9e2c8)}h1{margin:0 0 8px;font-size:40px}main{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;padding:32px 56px}section{padding:18px;border-radius:12px;background:#fff;box-shadow:0 6px 20px #0001}</style><header><h1>Spring launch</h1><p>Everything the team ships this quarter, on one page.</p></header><main><section><h3>Rooms</h3><p>Five specialists per project.</p></section><section><h3>Previews</h3><p>Every site on its own origin.</p></section><section><h3>Decisions</h3><p>You accept what QA tested.</p></section></main>'],
 '/design/mockup.html':['text/html','<!doctype html><title>Mockup</title><h1>Mockup</h1><p>Landing page draft.</p>'],
 '/design/brief.pdf':['application/pdf','%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n']};
const FILES=['index.html','pages/launch.html','notes/plan.md','docs/architecture.md','docs/broken.md','src/model.js','design/logo.svg','design/mockup.html','design/brief.pdf','design/tokens.json'].map((path,i)=>({path,bytes:100+i,modified:1}));
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});
let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString().trim())));server.once('exit',c=>reject(Error('Fixture exited '+c)))});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const time=new Date().toISOString(),call=(name,id,args)=>({kind:'tool_call',name,tool_call_id:id,arguments:args,time}),result=(name,id,text)=>({kind:'tool_result',name,tool_call_id:id,text,time});
 const wrote=(id,path)=>[call('write_file',id,{path,content:'…'}),result('write_file',id,'Wrote '+path)];
 let polls=0,site='';
 await page.route(u=>u.hostname==='127.0.0.1'&&u.port!==String(port)&&u.pathname in SITE,route=>{const [contentType,body]=SITE[new URL(route.request().url()).pathname];route.fulfill({contentType,body});});
 await page.route('**/api/files*',route=>route.fulfill({json:{files:FILES,truncated:false}}));
 await page.route('**/api/artifact-text*',route=>{const path=new URL(route.request().url()).searchParams.get('path');route.fulfill(path in TEXT?{contentType:'text/plain',body:TEXT[path]}:{status:400,json:{error:'Not a supported text artifact'}});});
 const light=await serveLight(page);await page.route('**/api/state*',async route=>{const response=await fetchState(route),state=await response.json(),[plan,brand,docs]=state.tasks;polls++;site=state.preview_sites[''];
  // The fixture's review result would open the customer decision; this test is about the workstation.
  state.attention=[];
  Object.assign(plan,{owner:'Theo',input_paths:['index.html','pages/launch.html','notes/plan.md'],context:`Plan the release (state poll ${polls}).`});Object.assign(brand,{owner:'Ada'});Object.assign(docs,{owner:'Mara'});
  state.runs.push(
   {id:'theo-run',agent:'Theo',task_id:plan.id,kind:'task',status:'completed',created:time,steps:1,trace:[{kind:'request',text:'Plan the release.',time}]},
   {id:'ada-run',agent:'Ada',task_id:brand.id,kind:'task',status:'completed',created:time,steps:1,trace:wrote('a1','design/logo.svg')},
   {id:'mara-run',agent:'Mara',task_id:docs.id,kind:'task',status:'completed',created:time,steps:3,trace:[...wrote('m1','docs/architecture.md'),...wrote('m2','docs/broken.md'),...wrote('m3','src/model.js')]});
  await route.fulfill({response,json:light(state)});});
 const win=page.locator('#screen-file'),body=win.locator('.ws-window-body');
 const workstation=async name=>{await page.getByRole('button',{name:new RegExp('Talk to '+name)}).evaluate(e=>e.click());await page.locator('#visit-screen').click();await page.locator('#workstation-session').waitFor();await page.waitForTimeout(1000);};
 const office=async()=>{await page.locator('#close-session').click();await page.waitForTimeout(1200);};
 const view=name=>page.locator(`[data-screen-tab="${name}"]`).click();
 const opened=async(path,type)=>{await page.waitForFunction(([path,type])=>{const w=document.getElementById('screen-file');return w?.dataset.path===path&&w.dataset.type===type},[path,type]);assert.equal(await win.locator('.ws-window-path').innerText(),path);};
 const newTab=()=>win.locator('.ws-window-tab').evaluate(a=>({href:a.href,target:a.target}));
 // Inside the screen's own 1100×620 layout box, and the page itself never scrolls.
 const fits=()=>page.evaluate(()=>{const panel=document.getElementById('workstation-session'),w=document.getElementById('screen-file');let x=0,y=0;for(let e=w;e&&e!==panel;e=e.offsetParent){x+=e.offsetLeft;y+=e.offsetTop}return {panel:[panel.offsetWidth,panel.offsetHeight],box:[x,y,x+w.offsetWidth,y+w.offsetHeight],scrolled:[document.scrollingElement.scrollTop,document.getElementById('world').scrollTop,panel.scrollTop,document.getElementById('screen-body').scrollTop]}});
 await page.goto(`http://127.0.0.1:${port}`);

 // Theo · Inputs: an HTML input opens as its live page, in the sandboxed preview frame, and stays through polls.
 await workstation('Theo');await view('inputs');
 await page.locator('#screen-inputs a[data-open-file="index.html"]').click();await opened('index.html','page');
 const frame=win.locator('iframe.ws-window-frame');
 assert.equal(await frame.getAttribute('sandbox'),sandbox);assert.equal(await frame.getAttribute('src'),site+'/');
 assert.deepEqual(await newTab(),{href:site+'/',target:'_blank'});
 const page1=page.frameLocator('#screen-file iframe');await page1.getByRole('button',{name:'Try me'}).click();await page1.getByRole('button',{name:'Works'}).waitFor();
 let fit=await fits();assert.deepEqual(fit.panel,[1100,620]);assert(fit.box[0]>=0&&fit.box[1]>=0&&fit.box[2]<=1100&&fit.box[3]<=620,'window inside the screen: '+fit.box);
 await page.evaluate(()=>{window.__fileWindow=document.getElementById('screen-file')});
 const seen=Number((await page.locator('#screen-inputs').textContent()).match(/state poll (\d+)/)[1]);
 await page.waitForFunction(n=>Number(document.getElementById('screen-inputs').textContent.match(/state poll (\d+)/)?.[1])>=n,seen+2,{timeout:8000});
 assert.equal(await page.evaluate(()=>document.getElementById('screen-file')===window.__fileWindow),true,'the window survives the polls that repaint the view beneath it');
 await page1.getByRole('button',{name:'Works'}).waitFor({timeout:1000});
 await win.locator('.ws-window-path').click();await page.keyboard.press('Escape');await win.waitFor({state:'detached'});
 await page.locator('#screen-inputs a[data-open-file="pages/launch.html"]').click();await opened('pages/launch.html','page');
 assert.equal(await page.frameLocator('#screen-file iframe').locator('h1').innerText(),'Spring launch');
 await page.screenshot({path:`${shots}/file-window-theo-html.png`});
 await page.keyboard.press('Escape');await win.waitFor({state:'detached'});
 await page.locator('#screen-inputs a[data-open-file="notes/plan.md"]').click();await opened('notes/plan.md','markdown');
 assert.equal(await win.locator('.ws-window-doc h1').innerText(),'Plan');
 await win.locator('.ws-window-close').click();await win.waitFor({state:'detached'});
 await page.locator('#screen-inputs a[data-open-file="notes/plan.md"]').click();await opened('notes/plan.md','markdown');await view('desk');await win.waitFor({state:'detached'});
 await office();

 // Ada · Desk: design tiles open as an image (SVG through <img>: its script never runs), a page, a PDF and code.
 await workstation('Ada');await view('desk');await page.locator('.ws-tile').first().waitFor();
 await page.locator('.ws-tile-view[data-open-file="design/logo.svg"]').click();await opened('design/logo.svg','image');
 const image=win.locator('.ws-window-media img');await page.waitForFunction(()=>document.querySelector('#screen-file img')?.naturalWidth>0);
 assert.equal(await image.getAttribute('src'),site+'/design/logo.svg');assert.equal(await page.evaluate(()=>window.svgScriptRan),undefined);
 assert.deepEqual(await newTab(),{href:site+'/design/logo.svg',target:'_blank'});
 await page.screenshot({path:`${shots}/file-window-ada-svg.png`});
 await image.click();assert.equal(await win.locator('.ws-window-media').evaluate(e=>e.classList.contains('actual')),true,'click shows the actual size');
 await page.keyboard.press('Escape');await win.waitFor({state:'detached'});
 await page.locator('.ws-tile-page[data-open-file="design/mockup.html"]').click();await opened('design/mockup.html','page');
 assert.equal(await win.locator('iframe').getAttribute('src'),site+'/design/mockup.html');assert.equal(await win.locator('iframe').getAttribute('sandbox'),sandbox);
 assert.equal(await page.frameLocator('#screen-file iframe').locator('h1').innerText(),'Mockup');
 await win.locator('.ws-window-close').click();await win.waitFor({state:'detached'});
 await page.locator('.ws-tile-file[data-open-file="design/brief.pdf"]').click();await opened('design/brief.pdf','pdf');
 assert.equal(await win.locator('iframe').getAttribute('src'),site+'/design/brief.pdf');assert.equal(await win.locator('iframe').getAttribute('sandbox'),sandbox);
 await win.locator('.ws-window-close').click();await win.waitFor({state:'detached'});
 await page.locator('.ws-tile-file[data-open-file="design/tokens.json"]').click();await opened('design/tokens.json','text');
 await win.locator('.code-view[data-ready="true"] .code-gutter').waitFor();assert.match(await win.locator('.code-gutter').innerText(),/^1\n2\n3\n4/);assert.match(await win.locator('.code-scroll pre').innerText(),/"accent": "#b9d6a3"/);
 // Ships: the files Ada changed open the same way.
 await view('ships');await win.waitFor({state:'detached'});
 await page.locator('#screen-ships a.ws-thumb[data-open-file="design/logo.svg"]').click();await opened('design/logo.svg','image');
 await page.keyboard.press('Escape');await win.waitFor({state:'detached'});
 await office();

 // Mara · Desk renders her documents with their diagrams; Ships opens them in the window, links and all.
 await workstation('Mara');await view('desk');
 await page.locator('.ws-doc[data-doc-path="docs/architecture.md"] figure.md-diagram svg').first().waitFor({timeout:20000});
 await page.locator('.ws-doc[data-doc-path="docs/broken.md"] .md-diagram-error').waitFor();
 await view('ships');assert.match(await page.locator('#screen-ships').innerText(),/DOCUMENTS PRODUCED/i);
 await page.locator('#screen-ships a[data-open-file="docs/architecture.md"]').click();await opened('docs/architecture.md','markdown');
 const diagram=win.locator('figure.md-diagram svg');await page.waitForFunction(n=>document.querySelectorAll('#screen-file figure.md-diagram svg').length===n,FENCES,{timeout:20000});
 assert.equal(await win.locator('pre>code.language-mermaid').count(),0,'every fence is replaced by its diagram');assert.equal(await win.locator('.md-diagram-error').count(),0);
 assert(FENCES>=2&&(await diagram.first().textContent()).includes(FIRST_LABEL),`the first diagram shows its labels (${FIRST_LABEL})`);
 assert.equal(await win.evaluate(w=>w.querySelector('.md-diagram script,.md-diagram a,.md-diagram [onclick],.md-diagram [onload]')),null,'diagram SVG is sanitized');
 await page.screenshot({path:`${shots}/file-window-mara-markdown-mermaid.png`});
 fit=await fits();assert(fit.box[0]>=0&&fit.box[1]>=0&&fit.box[2]<=1100&&fit.box[3]<=620,'window inside the screen: '+fit.box);
 assert(await body.evaluate(b=>b.scrollHeight>b.clientHeight+100),'a long document scrolls inside the window');
 const box=await win.boundingBox();await page.mouse.move(box.x+box.width/2,box.y+box.height/2);await page.mouse.wheel(0,600);
 await page.waitForFunction(()=>document.querySelector('#screen-file .ws-window-body').scrollTop>0);
 fit=await fits();assert.deepEqual(fit.scrolled,[0,0,0,0],'only the window body scrolls');
 await win.getByRole('link',{name:'the plan'}).click();await opened('notes/plan.md','markdown');
 await win.locator('.ws-window-close').click();await win.waitFor({state:'detached'});
 await page.locator('#screen-ships a[data-open-file="docs/broken.md"]').click();await opened('docs/broken.md','markdown');
 const failed=win.locator('.md-diagram-error');await failed.waitFor({timeout:20000});
 assert.equal((await failed.locator('.md-diagram-source').innerText()).trimEnd(),'flowchart LR\n  A[Start --> B(');
 assert.match(await failed.locator('.md-diagram-message').innerText(),/Parse error on line 2/);
 await win.locator('.ws-window-close').click();await win.waitFor({state:'detached'});
 await page.locator('#screen-ships a[data-open-file="src/model.js"]').click();await opened('src/model.js','text');
 await win.locator('.code-view[data-ready="true"] .code-gutter').waitFor();assert.match(await win.locator('.code-gutter').innerText(),/^1\n2\n3/);
 await win.locator('.ws-window-close').click();await win.waitFor({state:'detached'});
 // Maximized, the window fills the larger screen and still scrolls inside.
 await page.locator('#resize-workstation').click();assert.equal(await page.locator('#workstation-session').evaluate(e=>e.classList.contains('screen-maximized')),true);
 await page.locator('#screen-ships a[data-open-file="docs/architecture.md"]').click();await opened('docs/architecture.md','markdown');await diagram.first().waitFor();
 const big=await win.boundingBox(),viewport=page.viewportSize();assert(big.x>=0&&big.y>=0&&big.x+big.width<=viewport.width&&big.y+big.height<=viewport.height&&big.width>1100,'maximized window: '+JSON.stringify(big));
 await page.mouse.move(big.x+big.width/2,big.y+big.height/2);await page.mouse.wheel(0,400);await page.waitForFunction(()=>document.querySelector('#screen-file .ws-window-body').scrollTop>0);
 assert.equal(await page.evaluate(()=>document.scrollingElement.scrollTop),0);
 await body.evaluate(b=>b.scrollTop=0);await page.screenshot({path:`${shots}/file-window-maximized.png`});
 await page.keyboard.press('Escape');await win.waitFor({state:'detached'});
 assert.deepEqual(errors,[]);
 console.log('PASS: files from Inputs, Desk and Ships open in one window inside the monitor (HTML page, SVG image, PDF, Markdown with mermaid diagrams, code with line numbers, relative links), survive polls, close on Escape, close and view switches, stay inside the screen and scroll inside; a broken mermaid fence shows its source and error.');
}finally{await browser?.close();server.kill()}
