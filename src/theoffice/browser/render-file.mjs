// Render one project file to a PNG so a teammate can look at what they ship (render_file in engine.py).
// HTML loads from the file's own preview site, exactly as the product loads it; SVG is drawn as an
// <img> on that site, as products and the workstation show SVG assets; Markdown goes through the
// office's own pipeline (static/markdown.js with its vendored marked and DOMPurify) and stylesheet,
// as the workstation's viewer shows it. Nothing outside the preview site is loaded: no network.
import {readFile, writeFile, rename} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {launchBrowser} from './browser-launch.mjs';
import {observePageHealth,checkEmbeddedVisuals} from './browser-health.mjs';

let input=''; for await (const chunk of process.stdin) input+=chunk;
const {mode, url, markdown: source, capture_path: capturePath, width, height}=JSON.parse(input);
if(!['page','svg','markdown'].includes(mode)||!capturePath||!Number.isInteger(width)||!Number.isInteger(height))
 throw Error('render-file.mjs needs mode page|svg|markdown, capture_path and integer width/height');
const STATIC=path.join(path.dirname(fileURLToPath(import.meta.url)),'..','static');
const OFFICE='http://office-render.invalid';   // the office pipeline's own page; this name never resolves
const WRAPPER='/.office-render/svg.html';       // a dot path: no project file can ever have it
const TYPES={'.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.html':'text/html','.json':'application/json','.svg':'image/svg+xml','.woff2':'font/woff2'};
// The office pipeline must exist; a missing piece is an office failure, never a blank render.
if(mode==='markdown')for(const file of ['markdown.js','vendor/marked.js','vendor/purify.js','style.css'])await readFile(path.join(STATIC,file));
const report={errors:[],not_loaded:[]};
const note=(list,text)=>{text=String(text).slice(0,500);if(list.length<20&&!list.includes(text))list.push(text)};
const site=mode==='markdown'?OFFICE:new URL(url).origin;
const entry=mode==='markdown'?OFFICE+'/':mode==='svg'?site+WRAPPER:url;
const html=s=>s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pages={
 svg:()=>`<!doctype html><meta charset="utf-8"><style>html,body{margin:0;height:100%;background:#fff}img{display:block;width:100vw;height:100vh;object-fit:contain}</style><img alt="" src="${html(new URL(url).pathname)}">`,
 // The workstation's Markdown viewer: <div class="rich-text ide-markdown"> inside .ide-editor, 13 px type.
 markdown:()=>`<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/style.css"><style>body{overflow:hidden}.ide-editor{height:100vh;font-size:13px}</style>`+
  `<div class="ide-editor"><div class="rich-text ide-markdown" id="doc"></div></div>`+
  `<script type="application/json" id="source">${JSON.stringify(String(source??'')).replace(/</g,'\\u003c')}</script>`+
  `<script type="module">import {markdown} from '/markdown.js';document.getElementById('doc').innerHTML=markdown(JSON.parse(document.getElementById('source').textContent));document.documentElement.dataset.rendered='1';</script>`,
};
const browser=await launchBrowser();
try{
 const context=await browser.newContext({viewport:{width,height},deviceScaleFactor:1});
 await context.route('**/*',async route=>{
  const u=new URL(route.request().url());
  if(u.origin===site&&u.pathname===new URL(entry).pathname&&mode!=='page')return route.fulfill({status:200,contentType:'text/html; charset=utf-8',body:pages[mode]()});
  if(mode==='markdown'&&u.origin===OFFICE){
   const file=path.resolve(STATIC,'.'+decodeURIComponent(u.pathname));
   if(!file.startsWith(STATIC+path.sep))return route.fulfill({status:404,body:''});
   try{return route.fulfill({status:200,contentType:TYPES[path.extname(file)]||'application/octet-stream',body:await readFile(file)})}
   catch{return route.fulfill({status:404,body:''})}
  }
  if(u.origin===site)return route.continue();
  // The office's own stylesheet imports its web font; only the document's own requests are worth reporting.
  if(mode!=='markdown')note(report.not_loaded,u.href);
  return route.abort('blockedbyclient');
 });
 const page=await context.newPage();page.setDefaultTimeout(3000);
 await observePageHealth(page,report,{site,ignoreOutsideFailures:true});
 try{await page.goto(entry,{waitUntil:'load',timeout:8000})}
 catch(e){note(report.errors,'The page did not finish loading in 8 s: '+e.message.split('\n')[0])}
 // Let module scripts, web fonts and the first frames settle before the picture is taken.
 try{await page.evaluate(()=>Promise.race([document.fonts.ready,new Promise(r=>setTimeout(r,2000))]).then(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))))}catch{}
 await page.waitForTimeout(250);
 if(mode==='svg'){
  const svg=await page.evaluate(async()=>{
   const img=document.querySelector('img');if(!img.complete)await new Promise(r=>{img.onload=img.onerror=r;setTimeout(r,2000)});
   if(img.naturalWidth)return {width:img.naturalWidth,height:img.naturalHeight};
   // An SVG that cannot be decoded draws nothing: say why, in the browser's own parser terms.
   let reason='the browser could not display it as an image';
   try{const doc=new DOMParser().parseFromString(await (await fetch(img.src)).text(),'image/svg+xml'),bad=doc.querySelector('parsererror');
    if(bad)reason='it is not well-formed XML: '+(bad.querySelector('div')||bad).textContent.replace(/\s+/g,' ').trim();
    else if(doc.documentElement.localName!=='svg')reason='its root element is <'+doc.documentElement.localName+'>, not <svg>';}catch{}
   return {error:'The SVG drew nothing because '+reason};
  }).catch(e=>({error:'The SVG could not be inspected: '+e.message}));
  if(svg.error)note(report.errors,svg.error);else report.intrinsic_size=[svg.width,svg.height];
 }
 if(mode==='markdown'&&await page.evaluate(()=>document.documentElement.dataset.rendered).catch(()=>null)!=='1')
  throw Error('The office Markdown pipeline (static/markdown.js) did not render: '+(report.errors.join('; ')||'no error was reported'));
 // The document's outline as the pipeline parsed it: a line meant as a heading that is missing here is not one.
 if(mode==='markdown'){
  const size=await page.evaluate(()=>{const doc=document.getElementById('doc');return [doc.scrollWidth,doc.scrollHeight+doc.offsetTop]}).catch(()=>null);
  if(size)report.page_size=size;
 }
 if(mode==='markdown')report.headings=await page.evaluate(()=>[...document.querySelectorAll('#doc :is(h1,h2,h3,h4,h5,h6)')].slice(0,40).map(h=>h.localName+' '+h.textContent.trim().slice(0,120)));
 if(mode==='page'){
  await checkEmbeddedVisuals(page,report);
  const size=await page.evaluate(()=>[document.documentElement.scrollWidth,document.documentElement.scrollHeight]).catch(()=>null);
  if(size)report.page_size=size;
 }
 const data=await page.screenshot({type:'png',timeout:5000});
 const partial=`${capturePath}.${process.pid}.tmp`;await writeFile(partial,data);await rename(partial,capturePath);
}finally{await browser.close()}
process.stdout.write(JSON.stringify(report));
