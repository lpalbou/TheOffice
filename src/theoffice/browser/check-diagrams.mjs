// Check that each mermaid diagram draws (engine.check_diagrams): every diagram goes through the office's own pipeline,
// static/markdown.js's posterDiagram with its vendored mermaid (static/vendor/mermaid.min.js), the exact call the room's
// wall makes, so "could not be drawn" here is what the wall shows. One headless Chrome per check; nothing outside the
// office's static folder is loaded.
//
// stdin:  {"diagrams": [{"file", "index", "title", "mermaid", "start"}], "budget": ms}   (start: the file line of the diagram's
//         first line; budget: how long the drawing may take, from the script's start)
// stdout: [{"file", "index", "title", "ok", "error", "line", "start"}]    one entry per diagram, in input order; `line` is
//         the file line mermaid names in its error (the diagram's first line when it names none), null when ok.
// A diagram the pipeline could not judge (its renderer did not load, the check ran out of time) is reported with
// "unavailable" and its reason instead of ok/error: the engine never counts it as drawn. Diagrams the budget leaves no time
// for are returned that way too, so what was judged is kept and the next check goes on from there.
const started=Date.now();
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {launchBrowser} from './browser-launch.mjs';

let input=''; for await (const chunk of process.stdin) input+=chunk;
const {diagrams,budget}=JSON.parse(input);
if(!Array.isArray(diagrams)||diagrams.some(d=>!d||typeof d.mermaid!=='string'))throw Error('check-diagrams.mjs needs {"diagrams": [{"file", "index", "title", "mermaid", "start"}]}');
const STATIC=path.join(path.dirname(fileURLToPath(import.meta.url)),'..','static');
const OFFICE='http://office-check.invalid';   // the office pipeline's own page; this name never resolves
const TYPES={'.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.html':'text/html'};
// The pipeline must exist; a missing piece is an office failure, never a diagram that "renders".
for(const file of ['markdown.js','vendor/marked.js','vendor/purify.js','vendor/mermaid.min.js'])await readFile(path.join(STATIC,file));
const PAGE='<!doctype html><meta charset="utf-8"><script src="/vendor/mermaid.min.js"></script>';
const PER_DIAGRAM=8000;   // ms: a diagram still drawing after this is not judged
const deadline=started+(Number.isFinite(budget)?budget:15000);

const browser=await launchBrowser();
let results;
try{
 const context=await browser.newContext({viewport:{width:1200,height:800}});
 await context.route('**/*',async route=>{
  const u=new URL(route.request().url());
  if(u.origin!==OFFICE)return route.abort('blockedbyclient');
  if(u.pathname==='/')return route.fulfill({status:200,contentType:'text/html; charset=utf-8',body:PAGE});
  const file=path.resolve(STATIC,'.'+decodeURIComponent(u.pathname));
  if(!file.startsWith(STATIC+path.sep))return route.fulfill({status:404,body:''});
  try{return route.fulfill({status:200,contentType:TYPES[path.extname(file)]||'application/octet-stream',body:await readFile(file)})}
  catch{return route.fulfill({status:404,body:''})}
 });
 const page=await context.newPage();
 await page.goto(OFFICE+'/',{waitUntil:'load',timeout:10000});
 results=await page.evaluate(async({sources,limit,deadline})=>{
  if(!window.mermaid)return sources.map(()=>({unavailable:'the diagram renderer (static/vendor/mermaid.min.js) did not start'}));
  const {posterDiagram}=await import('/markdown.js');
  const out=[];
  for(const source of sources){
   const left=Math.min(limit,deadline-Date.now());
   if(left<=0){out.push({unavailable:'the check ran out of time before this diagram'});continue;}
   let timer;
   const late=new Promise(resolve=>{timer=setTimeout(()=>resolve({late:true}),left)});
   const drawn=await Promise.race([posterDiagram(source),late]);clearTimeout(timer);
   if(drawn.late){out.push({unavailable:`the diagram was still drawing after ${Math.round(left/100)/10} s`});continue;}
   out.push(drawn.error!==undefined?{error:String(drawn.error)}:typeof drawn.svg==='string'&&drawn.svg.includes('<svg')?{ok:true}:{error:'The diagram drew no picture.'});
  }
  return out;
 },{sources:diagrams.map(d=>d.mermaid),limit:PER_DIAGRAM,deadline});
}finally{await browser.close()}

process.stdout.write(JSON.stringify(diagrams.map((d,i)=>{
 const r=results[i]||{unavailable:'no result'},start=Number.isInteger(d.start)?d.start:null;
 const base={file:d.file??null,index:d.index??i+1,title:d.title??null,start};
 if(r.unavailable)return {...base,ok:null,error:null,line:null,unavailable:r.unavailable};
 if(r.ok)return {...base,ok:true,error:null,line:null};
 // Mermaid names the line of its own source ("Parse error on line 8", "Lexical error on line 3"); the file line follows from where the diagram starts.
 const named=/\bon line (\d+)/i.exec(r.error);
 const last=d.mermaid.split('\n').length;   // mermaid may name the line after the last one: the error is at the end
 return {...base,ok:false,error:r.error.trim().slice(0,1000),line:start==null?null:start+(named?Math.min(Number(named[1]),last):1)-1};
})));
