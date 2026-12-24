import {marked} from './vendor/marked.js';
import DOMPurify from './vendor/purify.js';
export function markdown(text){
 const html=marked.parse(String(text??''),{gfm:true,breaks:true});
 const clean=DOMPurify.sanitize(html,{USE_PROFILES:{html:true},FORBID_TAGS:['img','video','audio','iframe','style','form','input','button'],FORBID_ATTR:['style']});
 if(clean.includes('language-mermaid'))watchDiagrams();
 return clean;
}
export function plain(text){const el=document.createElement('div');el.innerHTML=markdown(text);return el.textContent.trim()}

// ```mermaid fences become SVG diagrams wherever markdown() output is put in the page: once a fence has been seen, a
// document observer replaces each fence's <pre> with its diagram. The renderer (vendor/mermaid.min.js, a self-contained
// build) loads on first use. Drawn diagrams are cached by source, so a repaint swaps the SVG back in before the next
// frame. A fence mermaid cannot parse shows its source and the error, never a blank.
const FENCE='pre>code.language-mermaid',drawn=new Map();
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let observer=null,renderer=null,queue=Promise.resolve(),serial=0,look='screen';
function watchDiagrams(){if(observer||typeof MutationObserver==='undefined')return;observer=new MutationObserver(records=>{if(records.some(r=>[...r.addedNodes].some(n=>n.nodeType===1&&(n.matches(FENCE)||n.querySelector(FENCE)))))renderDiagrams(document);});observer.observe(document.documentElement,{childList:true,subtree:true});}
function loadRenderer(){return renderer??=new Promise((resolve,reject)=>{if(window.mermaid)return resolve(window.mermaid);const script=document.createElement('script');script.src=import.meta.resolve('./vendor/mermaid.min.js');script.onload=()=>window.mermaid?resolve(window.mermaid):reject(Error('The diagram renderer did not start.'));script.onerror=()=>reject(Error('The diagram renderer could not be loaded.'));document.head.append(script);}).then(mermaid=>{mermaid.initialize(MERMAID);look='screen';return mermaid;}).catch(error=>{renderer=null;error.transient=true;throw error;});}
// A diagram's own config (an init directive or front matter) may not change these: theme CSS, variables and fonts are
// written into the page's styles while mermaid lays the diagram out, so they could make it load anything.
const MERMAID={startOnLoad:false,securityLevel:'strict',suppressErrorRendering:true,secure:['secure','securityLevel','startOnLoad','maxTextSize','suppressErrorRendering','maxEdges','theme','themeCSS','themeVariables','fontFamily','altFontFamily','darkMode','htmlLabels'],theme:'base',fontFamily:"'DM Sans',system-ui,sans-serif",
 themeVariables:{darkMode:true,background:'#0b151d',fontFamily:"'DM Sans',system-ui,sans-serif",fontSize:'13px',primaryColor:'#1d3138',primaryTextColor:'#e6ece8',primaryBorderColor:'#7fa596',secondaryColor:'#2a3a2f',secondaryTextColor:'#e6ece8',secondaryBorderColor:'#9fbf8a',tertiaryColor:'#16252c',tertiaryTextColor:'#d9e1dd',tertiaryBorderColor:'#4f6a66',lineColor:'#9db3ad',textColor:'#d9e1dd',mainBkg:'#1d3138',nodeBorder:'#7fa596',clusterBkg:'#13232a',clusterBorder:'#4f6a66',titleColor:'#eef3ef',edgeLabelBackground:'#13232a',noteBkgColor:'#3a3524',noteTextColor:'#f3ead2',noteBorderColor:'#d5b86d'}};
// The room's wall prints diagrams as posters: dark ink on paper, in a font every machine has, with plain SVG text labels
// (no HTML in <foreignObject>), so the picture also draws into a canvas and onto a 3D panel exactly as it reads here.
const POSTER_FONT="'Helvetica Neue',Helvetica,Arial,sans-serif",POSTER_CSS='.node rect,.node polygon,.node circle,.node ellipse,.node path,.cluster rect,rect.actor,.actor-line,.stateGroup rect,.statediagram-state rect{stroke-width:1.6px}.flowchart-link,.edgePath .path,.messageLine0,.messageLine1,.transition,.relation{stroke-width:1.8px}',
 LOOKS={screen:MERMAID,poster:{...MERMAID,htmlLabels:false,fontFamily:POSTER_FONT,themeCSS:POSTER_CSS,
 themeVariables:{darkMode:false,background:'#fbf9f3',fontFamily:POSTER_FONT,fontSize:'15px',primaryColor:'#ffffff',primaryTextColor:'#1b292c',primaryBorderColor:'#2f4a47',secondaryColor:'#edf3e7',secondaryTextColor:'#1b292c',secondaryBorderColor:'#5d7b55',tertiaryColor:'#f4f0e4',tertiaryTextColor:'#1b292c',tertiaryBorderColor:'#9b8f70',lineColor:'#3b5451',textColor:'#1b292c',mainBkg:'#ffffff',nodeBorder:'#2f4a47',clusterBkg:'#f2f0e7',clusterBorder:'#9aa799',titleColor:'#1b292c',edgeLabelBackground:'#fbf9f3',noteBkgColor:'#fff3cc',noteTextColor:'#3a3219',noteBorderColor:'#c6a24a',actorBkg:'#ffffff',actorBorder:'#2f4a47',actorTextColor:'#1b292c',actorLineColor:'#6d817d',signalColor:'#2f4a47',signalTextColor:'#1b292c',labelBoxBkgColor:'#ffffff',labelBoxBorderColor:'#2f4a47',labelTextColor:'#1b292c',loopTextColor:'#1b292c',activationBkgColor:'#edf3e7',activationBorderColor:'#2f4a47',sequenceNumberColor:'#ffffff'}}};
// The SVG is sanitized like Markdown HTML, keeping what diagrams need: SVG, the HTML labels mermaid places in
// <foreignObject>, and its scoped <style>. Nothing in it may load a resource: styles and attributes keep only
// in-document url(#…) references, and elements that fetch (images, links, <use>, feImage) are removed.
const offsite=css=>css.replace(/@import[^;]*;?/gi,'').replace(/url\(\s*(?!['"]?#)[^)]*\)/gi,'none');
function cleanSVG(svg){
 const fragment=DOMPurify.sanitize(svg,{USE_PROFILES:{svg:true,svgFilters:true,html:true},ADD_TAGS:['foreignobject'],HTML_INTEGRATION_POINTS:{'annotation-xml':true,foreignobject:true},FORBID_TAGS:['img','image','video','audio','iframe','form','input','button','a','script','use','feimage'],RETURN_DOM_FRAGMENT:true});
 for(const style of fragment.querySelectorAll('style'))style.textContent=offsite(style.textContent);
 for(const el of fragment.querySelectorAll('*'))for(const {name,value} of [...el.attributes])if(/url\(|@import/i.test(value))el.setAttribute(name,offsite(value));
 const box=document.createElement('div');box.append(fragment);return box.innerHTML;
}
async function draw(source,style='screen'){
 const mermaid=await loadRenderer(),id='office-diagram-'+(++serial);
 if(look!==style){mermaid.initialize(LOOKS[style]);look=style;}
 try{await mermaid.parse(source);const {svg}=await mermaid.render(id,source);return {html:cleanSVG(svg),id,copies:0};}
 finally{for(const stray of [id,'d'+id])document.getElementById(stray)?.remove();}
}
function failure(source,error){return `<div class="md-diagram-error" role="note"><p><b>This diagram could not be drawn.</b> The diagram source is shown as written.</p><pre class="md-diagram-message">${esc(String(error?.message||error||'Unknown diagram error').trim())}</pre><pre class="md-diagram-source"><code>${esc(source)}</code></pre></div>`;}
// Each copy of a cached diagram gets its own ids (its style and markers are scoped by the diagram's id).
function place(pre,result){if(!pre.isConnected)return;const figure=document.createElement('figure');figure.className='md-diagram'+(result.error?' failed':'');figure.innerHTML=result.id&&result.copies++?result.html.replaceAll(result.id,`${result.id}-${result.copies}`):result.html;pre.replaceWith(figure);}
// Render every mermaid fence under `root`; resolves once each is drawn (or shown with its error).
export function renderDiagrams(root=document){
 const jobs=[];
 for(const code of root.querySelectorAll(FENCE)){
  const pre=code.parentElement;if(pre.dataset.diagram)continue;const source=code.textContent;
  if(drawn.has(source)){place(pre,drawn.get(source));continue;}
  pre.dataset.diagram='pending';
  // Mermaid renders one diagram at a time. A parse error is cached like a drawing; a renderer that failed to load is retried.
  const job=queue.then(()=>drawn.get(source)||draw(source).then(r=>r,error=>({error:true,transient:!!error?.transient,html:failure(source,error)}))).then(result=>{if(!result.transient){drawn.set(source,result);if(drawn.size>64)drawn.delete(drawn.keys().next().value);}delete pre.dataset.diagram;place(pre,result);});
  queue=job.catch(()=>{});jobs.push(job);
 }
 return Promise.all(jobs);
}

// One diagram drawn as a wall poster: resolves to {svg} (sanitized markup, its root sized by its viewBox) or {error}.
// Drawings are cached by source; a renderer that failed to load is retried on the next call.
const posters=new Map();
export function posterDiagram(source){
 source=String(source??'');if(posters.has(source))return posters.get(source);
 const job=queue.then(()=>draw(source,'poster')).then(result=>({svg:result.html}),error=>{if(error?.transient)posters.delete(source);return {error:String(error?.message||error||'Unknown diagram error').trim()};});
 queue=job.catch(()=>{});posters.set(source,job);if(posters.size>64)posters.delete(posters.keys().next().value);
 return job;
}
