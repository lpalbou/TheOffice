// The room's left wall, where the team pins what it agreed on: the architecture diagrams at its front end (beside Mara's
// desk) and the selected designs at its back end (beside Ada's desk, by the window). Panels come only from the office
// state (`state.architecture`, `state.designs`); a section with nothing recorded stays an empty board.
// Architecture: one framed print per diagram, drawn from its mermaid source (dark ink on paper), with a caption: the
// title and the agreement status.
// Designs: one framed print per visual of each design (`design.files`): an image as itself; an HTML page as the office's
// picture of it (`render`), else a snapshot of it taken in a sandboxed preview frame, else the first picture it shows,
// else its title and opening text; a Markdown document as its title and first lines. Each print names its file. Prints are grouped by design (approved designs first, then the
// latest work, as the state lists them), each group under a small caption with its title and status, newest print
// first. Only current designs hang (`status` 'current', 0310): superseded, retired and rejected ones are in the
// Designs list. Every current print hangs: the grid (rows × columns) comes from the count and the prints shrink to fit
// the board, their captions with them (down to one line, the status a coloured dot when the run is narrow), never
// below PRINTS.floor (a third of the width twelve prints had). Beyond PRINT_CAPACITY prints at that size, the first
// PRINT_CAPACITY − 1 hang and the last place holds a "Previous designs" print that opens the Designs list.
// A print is drawn once per source (diagram text; file, kind, change time and picture) and reused across polls; a print
// that disappears releases its texture.
import * as THREE from 'three';

// The three reviewers who agree Mara's architecture (she authors it and is never in `agreed_by`).
export const REVIEWERS=['Linus','Ada','Riley'];
// Room coordinates: the wall's inner face, and each section's centre along it.
export const WALL_X=-10.95;
export const SECTIONS={designs:{label:'SELECTED DESIGNS',z:-4.05,name:'Designs'},architecture:{label:'ARCHITECTURE DIAGRAMS',z:4.05,name:'Architecture'}};
// Each section's board. The designs board is a little longer and taller than the architecture board: its prints hang
// between the storage cabinet below it and the top of the wall.
export const BOARDS={architecture:{length:7,bottom:1.8,top:4.8},designs:{length:7.4,bottom:1.74,top:4.9}},DEPTH=.06;
const AREA={width:6.6,bottom:1.95,top:4.36,gap:.2,max:3},ASPECT=.75;
// Design prints: the area they hang in, the group caption above each row of a group and the room for the approval rail
// between them (both shrink with the prints, to `minCaption` and `minLift`), the largest print, the smallest (`floor`,
// a third of the 1.08 width twelve prints had in two rows) and the most rows.
export const PRINTS={width:7.1,bottom:1.86,top:4.52,gap:.12,rowGap:.08,caption:.2,minCaption:.14,lift:.1,minLift:.03,max:2.3,floor:.36,rows:6};
const TEX={w:2048,h:1536,pad:72,caption:250},PRINT={w:1024,h:768,pad:30,band:108},FONT="'Helvetica Neue',Helvetica,Arial,sans-serif";
const TONES={good:{ink:'#2f6a3a',fill:'#e3f0da',bar:'#79b45f'},warn:{ink:'#8a5512',fill:'#fbecd0',bar:'#e0a447'},muted:{ink:'#4d5d5b',fill:'#e9ebe5',bar:null},draft:{ink:'#3f5873',fill:'#e4ebf3',bar:null}};
const KINDS={image:'IMAGE',page:'WEB PAGE',document:'DOCUMENT'};
// A page snapshot: the frame's size (the picture's size), how long the page may take to load and answer, and how long
// it runs after loading before it is captured (a first frame of its scripts).
const CAPTURE={width:1200,height:900,ms:8000,settle:700};

// Whether the reviewers agreed the architecture, and whether it changed after they did.
export function agreement(arch){
 const by=Array.isArray(arch?.agreed_by)?arch.agreed_by:[],missing=REVIEWERS.filter(n=>!by.includes(n)),all=!missing.length;
 const changed=all&&!!arch.changed_at&&!!arch.agreed_at&&Date.parse(arch.changed_at)>Date.parse(arch.agreed_at);
 return {agreed:all&&!changed,changed,pending:!all,missing,by:REVIEWERS.filter(n=>by.includes(n)),
  tag:changed?{text:'CHANGED SINCE AGREEMENT',tone:'warn'}:all?{text:'AGREED',tone:'good'}:{text:'AWAITING AGREEMENT',tone:'muted'}};
}
// A design's visuals, as the state lists them (newest first).
export function designFiles(d){return Array.isArray(d?.files)?d.files.filter(f=>f&&typeof f.path==='string'&&f.path&&Object.hasOwn(KINDS,f.kind)):[];}
export function designTag(d){return d?.approved===true?{text:`APPROVED${d.version!=null?` V${d.version}`:''}`,tone:'good'}:{text:'PROPOSAL',tone:'draft'};}
// The designs the wall hangs: the current ones (designs.on_wall in the engine).
export function onWall(state){return Array.isArray(state?.designs)?state.designs.filter(d=>d&&typeof d==='object'&&d.status==='current'):[];}
// What the wall shows for a state: one entry per diagram, then one per print of each current design (approved designs
// first). Beyond PRINT_CAPACITY prints, the last place is the "Previous designs" print (`previous`, with how many prints
// it stands for in `more`).
export function wallPanels(state){
 const panels=[],arch=state?.architecture;
 if(arch&&Array.isArray(arch.diagrams)){const {tag}=agreement(arch);arch.diagrams.forEach((d,i)=>panels.push({kind:'architecture',index:i,title:String(d?.title||`Diagram ${i+1}`),mermaid:String(d?.mermaid||''),tag,subtitle:`${arch.path}${arch.version!=null?` · v${arch.version}`:''}`}));}
 const designs=onWall(state),prints=[];
 [...designs.filter(d=>d.approved===true),...designs.filter(d=>d.approved!==true)].forEach((d,group)=>{const tag=designTag(d),title=String(d.title??'');
  designFiles(d).forEach((file,i)=>prints.push({kind:'designs',group,first:i===0,design:d,file,path:file.path,fileKind:file.kind,name:file.path.split('/').pop(),title,tag,subtitle:file.path}));});
 const hung=prints.length>PRINT_CAPACITY?prints.slice(0,PRINT_CAPACITY-1):prints;
 if(hung.length<prints.length){const more=prints.length-hung.length;hung.push({kind:'designs',previous:true,more,group:-1,first:true,design:null,file:null,path:null,fileKind:'list',name:'Designs list',title:'Previous designs',tag:{text:`${more} MORE PRINTS`,tone:'muted'},subtitle:`${more} more prints in the Designs list`});}
 hung.forEach((p,i)=>{p.index=i;});
 panels.push(...hung);
 for(const p of panels){p.key=JSON.stringify(p.kind==='architecture'?[p.kind,p.title,p.mermaid,p.tag,p.subtitle]:p.previous?[p.kind,'previous',p.more]:[p.kind,p.path,p.fileKind,p.file.changed_at??null,p.file.render??null]);
  p.place=p.kind==='architecture'?p.key:JSON.stringify([p.key,p.group,p.title,p.tag,hung.length]);}
 return panels;
}
// The largest 4:3 panels that fit `n` in the architecture section, in up to four rows.
function grid(n){let best=null;for(let rows=1;rows<=4;rows++){const cols=Math.ceil(n/rows),w=Math.min(AREA.max,(AREA.width-(cols-1)*AREA.gap)/cols,(AREA.top-AREA.bottom-(rows-1)*AREA.gap)/rows/ASPECT);if(!best||w>best.w+1e-9)best={rows,cols,w,h:w*ASPECT};}return best;}
// A row's caption band and the lift between it and its prints, for prints `h` tall: as before for large prints, smaller
// for small ones.
function band(h){return {caption:Math.min(PRINTS.caption,Math.max(PRINTS.minCaption,h*.3)),lift:Math.min(PRINTS.lift,Math.max(PRINTS.minLift,h*.12))};}
// The tallest print whose row (caption, lift and print) fits in `height`.
function rowPrint(height){let lo=0,hi=height;for(let i=0;i<40;i++){const h=(lo+hi)/2,b=band(h);if(h+b.caption+b.lift<=height)lo=h;else hi=h;}return lo;}
// The largest 4:3 prints that fit `n` in the designs section, in up to PRINTS.rows rows, each row under its captions:
// {rows, cols, w, h, caption, lift}.
export function printGrid(n){let best=null;for(let rows=1;rows<=Math.min(PRINTS.rows,Math.max(1,n));rows++){const cols=Math.ceil(n/rows),w=Math.min(PRINTS.max,(PRINTS.width-(cols-1)*PRINTS.gap)/cols,rowPrint((PRINTS.top-PRINTS.bottom-(rows-1)*PRINTS.rowGap)/rows)/ASPECT);if(!best||w>best.w+1e-9)best={rows,cols,w,h:w*ASPECT};}return {...best,...band(best.h)};}
// How many prints the board holds at PRINTS.floor or larger (75).
export const PRINT_CAPACITY=(()=>{let n=1;while(printGrid(n+1).w>=PRINTS.floor)n++;return n;})();

function fit(text,ctx,width){if(ctx.measureText(text).width<=width)return text;let s=text;while(s&&ctx.measureText(s+'…').width>width)s=s.slice(0,-1);return s+'…';}
// Lines of `text` no wider than `width`, at most `max` (the last one shortened).
function wrap(text,ctx,width,max){
 const lines=[];let line='';
 for(const word of String(text).split(/\s+/).filter(Boolean)){const next=line?line+' '+word:word;if(ctx.measureText(next).width<=width||!line){line=next;continue;}lines.push(line);line=word;if(lines.length===max)break;}
 if(line&&lines.length<max)lines.push(line);
 if(lines.length)lines[lines.length-1]=fit(lines[lines.length-1],ctx,width);
 return lines;
}
function caption(ctx,p){
 const {w,h,pad,caption:band}=TEX,top=h-band;
 ctx.fillStyle='#fbf9f3';ctx.fillRect(0,top-pad/2,w,band+pad/2);ctx.fillStyle='#d9d4c4';ctx.fillRect(pad,top,w-2*pad,3);
 const tone=TONES[p.tag.tone];ctx.font=`700 40px ${FONT}`;const pill=ctx.measureText(p.tag.text).width+64;
 ctx.fillStyle=tone.fill;ctx.beginPath();ctx.roundRect(w-pad-pill,top+44,pill,72,36);ctx.fill();ctx.fillStyle=tone.ink;ctx.textBaseline='middle';ctx.textAlign='center';ctx.fillText(p.tag.text,w-pad-pill/2,top+81);
 ctx.textAlign='left';ctx.fillStyle='#1b292c';ctx.font=`700 76px ${FONT}`;ctx.fillText(fit(p.title,ctx,w-3*pad-pill),pad,top+82);
 ctx.fillStyle='#64716e';ctx.font=`500 40px ${FONT}`;ctx.fillText(fit('ARCHITECTURE · '+p.subtitle,ctx,w-2*pad),pad,top+172);
}
// A design print names its file under the picture: the file name, and what kind of file it is.
function printLabel(ctx,p){
 const {w,h,pad,band}=PRINT,top=h-band,what=p.previous?'LIST':KINDS[p.fileKind];
 ctx.fillStyle='#fbf9f3';ctx.fillRect(0,top-pad/2,w,band+pad/2);ctx.fillStyle='#d9d4c4';ctx.fillRect(pad,top,w-2*pad,2);
 ctx.textBaseline='middle';ctx.textAlign='right';ctx.fillStyle='#74817e';ctx.font=`600 30px ${FONT}`;ctx.fillText(what,w-pad,top+band/2+2);const kind=ctx.measureText(what).width;
 ctx.textAlign='left';ctx.fillStyle='#1b292c';ctx.font=`700 50px ${FONT}`;ctx.fillText(fit(p.name,ctx,w-3*pad-kind),pad,top+band/2+2);
}
// The picture area of a panel (above its caption).
const areaOf=kind=>kind==='architecture'?{x:TEX.pad,y:TEX.pad,w:TEX.w-2*TEX.pad,h:TEX.h-TEX.caption-TEX.pad*1.5,scale:1}:{x:PRINT.pad,y:PRINT.pad,w:PRINT.w-2*PRINT.pad,h:PRINT.h-PRINT.band-PRINT.pad*1.5,scale:.5};
function message(ctx,area,title,detail){
 const {x,y,w,h,scale}=area;ctx.fillStyle='#f3efe3';ctx.fillRect(x,y,w,h);ctx.textAlign='center';ctx.textBaseline='middle';
 ctx.fillStyle='#4d5d5b';ctx.font=`600 ${54*scale}px ${FONT}`;ctx.fillText(fit(title,ctx,w-80*scale),x+w/2,y+h/2-(detail?40*scale:0));
 if(detail){ctx.fillStyle='#74817e';ctx.font=`400 ${36*scale}px ${FONT}`;ctx.fillText(fit(detail,ctx,w-80*scale),x+w/2,y+h/2+40*scale);}
}
// An SVG document as an image sized to fit `area`: its root is sized to the picture so the browser draws it as vectors
// at that size. It is loaded from a same-origin blob, where an SVG's scripts never run and nothing external loads.
async function svgImage(text,area){
 const doc=new DOMParser().parseFromString(text,'image/svg+xml'),root=doc.documentElement;
 if(root?.localName!=='svg'||doc.querySelector('parsererror'))throw Error('This file is not a readable SVG image.');
 let [,,vw,vh]=(root.getAttribute('viewBox')||'').trim().split(/[\s,]+/).map(Number);
 if(!(vw>0&&vh>0)){vw=parseFloat(root.getAttribute('width'));vh=parseFloat(root.getAttribute('height'));if(!(vw>0&&vh>0)||/%/.test(root.getAttribute('width')+root.getAttribute('height')))throw Error('This SVG has no size (no viewBox, width or height).');root.setAttribute('viewBox',`0 0 ${vw} ${vh}`);}
 const scale=Math.min(area.w/vw,area.h/vh),width=Math.round(vw*scale),height=Math.round(vh*scale);
 root.setAttribute('width',width);root.setAttribute('height',height);root.style?.removeProperty('max-width');
 const url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(root)],{type:'image/svg+xml'}));
 try{const image=new Image();image.src=url;await image.decode();return {image,width,height};}finally{URL.revokeObjectURL(url);}
}
async function rasterImage(src,area){
 const image=new Image();image.crossOrigin='anonymous';image.src=src;await image.decode();
 const scale=Math.min(area.w/image.naturalWidth,area.h/image.naturalHeight);return {image,width:Math.round(image.naturalWidth*scale),height:Math.round(image.naturalHeight*scale)};
}
// Draws a picture centred in `area`. It goes on its own canvas first: a picture the browser will not let the office
// read must not taint the panel.
function drawPicture(ctx,area,picture,what){
 const own=document.createElement('canvas');own.width=picture.width;own.height=picture.height;const o=own.getContext('2d');o.imageSmoothingQuality='high';o.drawImage(picture.image,0,0,picture.width,picture.height);
 try{o.getImageData(0,0,1,1);}catch{throw Error(`${what} is served without permission for the office to draw it.`);}
 const {x,y,w,h}=area;ctx.fillStyle='#fbf9f3';ctx.fillRect(x,y,w,h);ctx.drawImage(own,x+(w-picture.width)/2,y+(h-picture.height)/2);
}
// A Markdown document's title (its first heading, else its file name) and its first lines, without the markup; code
// and diagram blocks are left out.
export function documentText(text,path){
 const clean=s=>s.replace(/!\[[^\]]*\]\([^)]*\)/g,'').replace(/\[([^\]]*)\]\([^)]*\)/g,'$1').replace(/<[^>]+>/g,'').replace(/[*_`]+/g,'').replace(/\s+/g,' ').trim();
 const lines=[];let title='',fence=false;
 for(const raw of String(text).split(/\r?\n/)){
  if(/^\s{0,3}(```|~~~)/.test(raw)){fence=!fence;continue;}
  if(fence||/^\s*\|?\s*:?-{3,}/.test(raw))continue;
  const heading=raw.match(/^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$/);
  if(heading&&!title){title=clean(heading[1]);continue;}
  const line=clean(raw.replace(/^\s{0,3}(#{1,6}\s+|>\s?|[-*+]\s+|\d+[.)]\s+)/,'').replace(/\|/g,'  '));
  if(line)lines.push({text:line,heading:!!heading});
  if(lines.length>=30)break;
 }
 return {title:title||path.split('/').pop(),lines};
}
// A web page's title (its <title>, else its first heading, else its file name) and its first lines of text.
function pageText(doc,path){
 const text=e=>e.textContent.replace(/\s+/g,' ').trim(),first=doc.querySelector('h1,h2');
 const title=doc.title.trim()||(first?text(first):'')||path.split('/').pop();
 const lines=[...(doc.body?.querySelectorAll('h1,h2,h3,h4,p,li,figcaption,th,td,label,button')||[])].filter(e=>!e.parentElement?.closest('p,li,button,label')).map(e=>({text:text(e),heading:/^h\d$/.test(e.localName)})).filter(l=>l.text&&l.text!==title).slice(0,30);
 return {title,lines};
}
// The "Previous designs" print: a stack of sheets, its title and how many prints the Designs list holds beyond the board.
function drawPrevious(ctx,area,p){
 const {x,y,w,h}=area;ctx.fillStyle='#f3efe3';ctx.fillRect(x,y,w,h);
 const sw=w*.36,sh=sw*.7,cx=x+w/2-20,cy=y+h*.36;
 for(let i=2;i>=0;i--){const ox=i*24,oy=-i*20;ctx.fillStyle=['#ffffff','#ece7d8','#d9d3c1'][i];ctx.strokeStyle='#8f8775';ctx.lineWidth=5;ctx.fillRect(cx-sw/2+ox,cy-sh/2+oy,sw,sh);ctx.strokeRect(cx-sw/2+ox,cy-sh/2+oy,sw,sh);}
 ctx.fillStyle='#c9c2ae';for(let i=0;i<3;i++)ctx.fillRect(cx-sw/2+28,cy-sh/2+34+i*40,sw*(i===2?.45:.7),14);
 ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle='#1b292c';ctx.font=`700 84px ${FONT}`;ctx.fillText(fit('Previous designs',ctx,w-40),x+w/2,y+h*.73);
 ctx.fillStyle='#4d5d5b';ctx.font=`500 44px ${FONT}`;ctx.fillText(fit(`${p.more} more print${p.more===1?'':'s'} · open the list`,ctx,w-40),x+w/2,y+h*.89);
}
// A document or page print: its title and the lines that fit; a page under a thin browser bar.
function drawText(ctx,area,{title,lines},page){
 const {x,w}=area;let {y,h}=area;ctx.fillStyle='#ffffff';ctx.fillRect(x,y,w,h);ctx.strokeStyle='#e2ddcd';ctx.lineWidth=2;ctx.strokeRect(x+1,y+1,w-2,h-2);
 if(page){ctx.fillStyle='#e9e6dc';ctx.fillRect(x,y,w,34);ctx.fillStyle='#c4bfae';for(let i=0;i<3;i++){ctx.beginPath();ctx.arc(x+24+i*22,y+17,6,0,7);ctx.fill();}y+=34;h-=34;}
 const inner=w-72;let at=y+44;ctx.textAlign='left';ctx.textBaseline='alphabetic';
 ctx.fillStyle='#1b292c';ctx.font=`700 46px ${FONT}`;for(const line of wrap(title,ctx,inner,2)){ctx.fillText(line,x+36,at+18);at+=56;}
 at+=14;ctx.fillStyle='#d9d4c4';ctx.fillRect(x+36,at-10,inner,2);at+=26;
 for(const line of lines){
  ctx.font=line.heading?`700 28px ${FONT}`:`400 26px ${FONT}`;ctx.fillStyle=line.heading?'#2a3b3a':'#4d5b58';
  for(const part of wrap(line.text,ctx,inner,3)){if(at>y+h-22)return;ctx.fillText(part,x+36,at);at+=36;}
  at+=line.heading?4:8;
 }
}

export function createWall({room,box,textureText,renderer,materials,fileURL,posterDiagram,loadText,qaImage,sectionInset}){
 // The wall itself, its boards and headers (`shell`) are part of the room; the panels (`group`) belong to this project.
 const shell=new THREE.Group(),group=new THREE.Group();shell.name='left-wall';group.name='architecture-wall-panels';room.add(shell,group);
 box(.25,5,16.075,WALL_X-.125,2.45,.1125,materials.wall,shell);box(.15,.1,15.9,WALL_X+.07,.2,.1,materials.trim,shell);
 const boards=[],entries=new Map(),stats={renders:0,failures:0};let panels=[],captions=[],layoutKey='';
 const anisotropy=renderer.capabilities.getMaxAnisotropy(),frameMat=materials.wood;
 // One dark board per section, like the shared board on the back wall: wood rails and a printed header.
 for(const [kind,s] of Object.entries(SECTIONS)){
  const b=BOARDS[kind],board=box(DEPTH,b.top-b.bottom,b.length,WALL_X+DEPTH/2,(b.top+b.bottom)/2,s.z,materials.board,shell);board.userData.wallSection=kind;boards.push(board);
  box(.24,.07,b.length+.2,WALL_X+.12,b.bottom-.03,s.z,materials.wood,shell);box(.12,.08,b.length+.15,WALL_X+.06,b.top+.04,s.z,materials.wood,shell);
  const header=new THREE.Mesh(new THREE.PlaneGeometry(6.6,.3),new THREE.MeshBasicMaterial({map:textureText(s.label,{w:2048,h:96,size:58,fg:'#d5dfc8'}),transparent:true}));
  header.position.set(WALL_X+DEPTH+.004,b.top-.23,s.z);header.rotation.y=Math.PI/2;header.userData.wallSection=kind;shell.add(header);boards.push(header);
 }
 const canvasTexture=canvas=>{const t=new THREE.CanvasTexture(canvas);t.colorSpace=THREE.SRGBColorSpace;t.anisotropy=anisotropy;return t;};
 function entry(p){
  let e=entries.get(p.key);if(e)return e;
  const size=p.kind==='architecture'?TEX:PRINT,canvas=document.createElement('canvas');canvas.width=size.w;canvas.height=size.h;const ctx=canvas.getContext('2d');
  ctx.fillStyle='#fbf9f3';ctx.fillRect(0,0,size.w,size.h);if(p.kind==='architecture')caption(ctx,p);else printLabel(ctx,p);
  const texture=canvasTexture(canvas);
  e={key:p.key,texture,state:'drawing',error:'',source:'',title:'',disposed:false};entries.set(p.key,e);
  e.ready=paint(p,ctx,areaOf(p.kind),e).then(()=>{e.state='drawn'},error=>{e.state='failed';e.error=String(error?.message||error);stats.failures++;console.error(`The wall could not draw “${p.title}”${p.path?` (${p.path})`:''}:`,error);
   message(ctx,areaOf(p.kind),p.kind==='architecture'?'This diagram could not be drawn.':'This file could not be drawn on the wall.',e.error.split('\n')[0]);}).then(()=>{if(!e.disposed)texture.needsUpdate=true;});
  return e;
 }
 // A file's picture: an SVG as vectors (read through its preview site), any other image as pixels.
 async function filePicture(path,area){
  if(/\.svg$/i.test(path)){const r=await fetch(fileURL(path),{cache:'no-store'});if(!r.ok)throw Error(`${path} could not be loaded (HTTP ${r.status}).`);return svgImage(await r.text(),area);}
  return rasterImage(fileURL(path),area);
 }
 // The first picture a page shows: an <img> of the project (or a data: image) or an inline <svg>. Pictures from other
 // sites are never loaded. A root-absolute path resolves on the page's own site (a saved snapshot is its own site).
 async function firstPicture(doc,path,area){
  const site=path.match(/^((?:approved-designs|accepted-builds)\/[^/]+)\//)?.[1]||'',within=site?path.slice(site.length+1):path;
  for(const el of [...doc.querySelectorAll('img[src],svg')].filter(e=>!e.parentElement?.closest('svg')).slice(0,6)){
   try{
    if(el.localName==='svg')return {picture:await svgImage(new XMLSerializer().serializeToString(el),area),source:'inline svg'};
    const src=el.getAttribute('src').trim();
    if(/^data:image\//i.test(src))return {picture:await rasterImage(src,area),source:'data image'};
    if(/^([a-z][a-z0-9+.-]*:|\/\/)/i.test(src))continue;
    const target=decodeURIComponent(new URL(src,'file:///'+within).pathname.slice(1)),file=site?site+'/'+target:target;
    return {picture:await filePicture(file,area),source:file};
   }catch(error){console.warn(`The wall skipped a picture of ${path}:`,error);}
  }
  return null;
 }
 // A page as it looks now: loaded in a sandboxed frame beneath the office view (no audio, no dialogs, no popups) and
 // captured from inside by its preview site's capture bridge (static/preview-capture.js, which answers only the
 // office). One page at a time; the frame is removed as soon as it answers, or after CAPTURE.ms.
 let captures=Promise.resolve();
 function snapshot(path){const next=captures.then(()=>capturePage(path));captures=next.catch(()=>{});return next;}
 async function capturePage(path){
  const frame=document.createElement('iframe'),id=crypto.randomUUID();let receive=null,timer=0;
  Object.assign(frame,{className:'wall-capture',tabIndex:-1,title:'Snapshot of '+path});frame.setAttribute('sandbox','allow-scripts allow-same-origin');frame.setAttribute('aria-hidden','true');
  Object.assign(frame.style,{width:CAPTURE.width+'px',height:CAPTURE.height+'px'});
  try{
   return await new Promise((resolve,reject)=>{
    timer=setTimeout(()=>reject(Error(`${path} did not answer the office's snapshot request within ${CAPTURE.ms/1000} s.`)),CAPTURE.ms);
    receive=e=>{if(e.source!==frame.contentWindow||e.data?.type!=='atelier:captured'||e.data.id!==id)return;if(e.data.error)reject(Error(e.data.error));else resolve(e.data.image);};
    addEventListener('message',receive);
    frame.addEventListener('load',()=>setTimeout(()=>frame.contentWindow?.postMessage({type:'atelier:capture',id},'*'),CAPTURE.settle),{once:true});
    frame.src=fileURL(path,{entry:true});document.body.append(frame);
   });
  }finally{clearTimeout(timer);if(receive)removeEventListener('message',receive);frame.remove();}
 }
 async function paint(p,ctx,area,e){
  stats.renders++;
  if(p.previous){e.source='list';return drawPrevious(ctx,area,p);}
  if(p.kind==='architecture'){const r=await posterDiagram(p.mermaid);if(r.error)throw Error(r.error);e.source='diagram';return drawPicture(ctx,area,await svgImage(r.svg,area),'The diagram');}
  if(p.fileKind==='image'){e.source=p.path;return drawPicture(ctx,area,await filePicture(p.path,area),p.path);}
  if(p.fileKind==='document'){const text=documentText(await loadText(p.path),p.path);Object.assign(e,{source:'text',title:text.title});return drawText(ctx,area,text,false);}
  if(p.file.render){e.source='render';return drawPicture(ctx,area,await rasterImage(qaImage(p.file.render),area),`The office's picture of ${p.path}`);}
  try{const image=await snapshot(p.path);e.source='snapshot';return drawPicture(ctx,area,await rasterImage(image,area),`The snapshot of ${p.path}`);}
  catch(error){console.warn(`The wall could not take a snapshot of ${p.path}; it shows the page's first picture or its text:`,error);}
  const doc=new DOMParser().parseFromString(await loadText(p.path),'text/html'),found=await firstPicture(doc,p.path,area);
  if(found){e.source=found.source;return drawPicture(ctx,area,found.picture,found.source);}
  const text=pageText(doc,p.path);Object.assign(e,{source:'text',title:text.title});drawText(ctx,area,text,true);
 }
 function clear(){for(const o of [...group.children]){group.remove(o);o.geometry.dispose();if(o.userData.ownMaterial){o.material.map?.userData?.own&&o.material.map.dispose();o.material.dispose();}}captions=[];}
 // One framed print: wood frame, paper with its texture, and a coloured rail on top for an agreed architecture or an
 // approved design (seen from across the room).
 function hang(p,y,z,w,h){
  Object.assign(p,{center:new THREE.Vector3(WALL_X+DEPTH+.052,y,z),width:w,height:h});
  const frame=box(.05,h+.09,w+.09,WALL_X+DEPTH+.025,y,z,frameMat,group);frame.userData.wallPanel=p;
  const paper=new THREE.Mesh(new THREE.PlaneGeometry(w,h),new THREE.MeshBasicMaterial({map:entry(p).texture,toneMapped:false}));
  paper.position.copy(p.center);paper.rotation.y=Math.PI/2;paper.userData.wallPanel=p;paper.userData.ownMaterial=true;group.add(paper);p.mesh=paper;
  const bar=TONES[p.tag.tone].bar;if(bar){const mark=box(.06,.035,w+.09,WALL_X+DEPTH+.03,y+h/2+.062,z,new THREE.MeshStandardMaterial({color:bar,roughness:.5,emissive:bar,emissiveIntensity:.25}),group);mark.userData.wallPanel=p;mark.userData.ownMaterial=true;mark.userData.mark=p.tag.tone;}
 }
 // A flat label on the board: a canvas of `width`×`height` room units drawn by `draw(ctx, w, h)`.
 function label(width,height,x,y,z,draw){
  const scale=Math.min(512,2048/width),canvas=document.createElement('canvas');canvas.width=Math.round(width*scale);canvas.height=Math.round(height*scale);
  draw(canvas.getContext('2d'),canvas.width,canvas.height);const map=canvasTexture(canvas);map.userData.own=true;
  const mesh=new THREE.Mesh(new THREE.PlaneGeometry(width,height),new THREE.MeshBasicMaterial({map,transparent:true,toneMapped:false}));
  mesh.position.set(x,y,z);mesh.rotation.y=Math.PI/2;mesh.userData.ownMaterial=true;group.add(mesh);return mesh;
 }
 // A group's caption over its prints in one row: the design's title and status, and a rule as wide as its prints.
 // A caption `height` tall; its title takes what the status pill leaves, and a run too narrow for the pill (it would take
 // more than 45% of the caption) shows the status as a dot in its colour: the hover label and the window name it in full.
 function groupCaption(run,w,height){
  const first=run.prints[0],last=run.prints.at(-1),left=first.center.z+w/2,right=last.center.z-w/2,width=left-right,{title,tag}=first,tone=TONES[tag.tone];
  let compact=false;
  const mesh=label(width,height,WALL_X+DEPTH+.006,run.top-height/2,(left+right)/2,(ctx,cw,ch)=>{
   ctx.textBaseline='middle';ctx.font=`700 ${Math.round(ch*.36)}px ${FONT}`;const pill=ctx.measureText(tag.text).width+ch*.6,gap=ch*.25;compact=pill>cw*.45;
   const dot=compact?ch*.34:0,start=compact?dot+gap:2;
   if(compact){ctx.fillStyle=tone.bar||tone.fill;ctx.beginPath();ctx.arc(dot/2+2,ch*.42,dot/2,0,7);ctx.fill();}
   ctx.font=`650 ${Math.round(ch*.5)}px ${FONT}`;const text=fit(title,ctx,Math.max(ch,cw-start-(compact?2:pill+gap+4))),tw=ctx.measureText(text).width;
   ctx.fillStyle='#e9efe2';ctx.textAlign='left';ctx.fillText(text,start,ch*.42);
   if(!compact){const px=Math.min(tw+gap,cw-pill-2);ctx.fillStyle=tone.fill;ctx.beginPath();ctx.roundRect(px,ch*.14,pill,ch*.56,ch*.28);ctx.fill();
    ctx.fillStyle=tone.ink;ctx.textAlign='center';ctx.font=`700 ${Math.round(ch*.36)}px ${FONT}`;ctx.fillText(tag.text,px+pill/2,ch*.43);}
   ctx.fillStyle=tone.bar||'#a8bcae';ctx.fillRect(0,ch-Math.max(2,ch*.07),cw,Math.max(2,ch*.05));
  });
  mesh.userData.wallPanel=first;mesh.userData.groupCaption=true;
  captions.push({title,tag:tag.text,group:first.group,row:run.row,prints:run.prints.map(p=>p.path),mesh,width,height,compact});
 }
 function layout(){
  clear();
  const arch=panels.filter(p=>p.kind==='architecture');
  if(arch.length){
   const g=grid(arch.length),z0=SECTIONS.architecture.z,mid=(AREA.top+AREA.bottom)/2,total=g.rows*g.h+(g.rows-1)*AREA.gap;
   arch.forEach((p,i)=>{const row=Math.floor(i/g.cols),inRow=Math.min(g.cols,arch.length-row*g.cols),col=i-row*g.cols,width=inRow*g.w+(inRow-1)*AREA.gap;
    hang(p,mid+total/2-g.h/2-row*(g.h+AREA.gap),z0+width/2-g.w/2-col*(g.w+AREA.gap),g.w,g.h);});
  }
  // Design prints fill rows left to right on a grid sized by their count; each group's run in a row gets its caption
  // above it (the "Previous designs" print has none: it names itself).
  const prints=panels.filter(p=>p.kind==='designs');
  if(prints.length){
   const g=printGrid(prints.length),z0=SECTIONS.designs.z,mid=(PRINTS.top+PRINTS.bottom)/2,rowHeight=g.caption+g.lift+g.h,total=g.rows*rowHeight+(g.rows-1)*PRINTS.rowGap,span=g.cols*g.w+(g.cols-1)*PRINTS.gap,runs=[];
   prints.forEach((p,i)=>{const row=Math.floor(i/g.cols),col=i%g.cols,top=mid+total/2-row*(rowHeight+PRINTS.rowGap);
    hang(p,top-g.caption-g.lift-g.h/2,z0+span/2-g.w/2-col*(g.w+PRINTS.gap),g.w,g.h);
    const run=runs.at(-1);if(run&&run.group===p.group&&run.row===row)run.prints.push(p);else runs.push({group:p.group,row,top,prints:[p]});});
   for(const run of runs)if(run.group>=0)groupCaption(run,g.w,g.caption);
  }
 }
 function sync(state){
  const next=wallPanels(state),key=JSON.stringify(next.map(p=>p.place));
  if(key===layoutKey){next.forEach((p,i)=>{panels[i].design=p.design;panels[i].file=p.file;});return false;}
  layoutKey=key;panels=next;layout();
  const live=new Set(panels.map(p=>p.key));for(const [k,e] of entries)if(!live.has(k)){e.disposed=true;e.texture.dispose();entries.delete(k);}
  return true;
 }
 // Camera poses, in room coordinates: in front of a panel, slightly above it, filling most of the view; or a whole section.
 // The subject sits a little above the middle of the view, clear of the dock at the bottom of the office. `inset` is the
 // share of the view's width a panel covers on the right (the Designs list): the subject fills the rest of the view,
 // moved left by half that share (toward the screen's right is -z when facing the left wall).
 function pose(center,width,height,camera,margin,inset=0){
  const tan=Math.tan(THREE.MathUtils.degToRad(camera.fov/2)),distance=Math.max(height*margin/(2*tan),width*margin/(2*tan*camera.aspect*(1-inset))),lift=.1;
  const target=center.clone().add(new THREE.Vector3(0,-.07*2*distance*tan,-inset*distance*tan*camera.aspect));
  return {position:target.clone().add(new THREE.Vector3(Math.cos(lift)*distance,Math.sin(lift)*distance,0)),target};
 }
 return {group,shell,boards,stats,sync,agreement,
  get panels(){return panels;},
  get captions(){return captions;},
  // Like the cutaway model it is, the room drops its left wall while the camera looks at it from outside.
  cutaway(outside){shell.visible=group.visible=!outside;},
  pickables(){return shell.visible?[...group.children,...boards]:[];},
  entryOf(p){return entries.get(p.key);},
  framePanel(p,camera){return pose(p.center,p.width,p.height,camera,p.kind==='architecture'?1.45:1.6);},
  frameSection(kind,camera){const b=BOARDS[kind];return pose(new THREE.Vector3(WALL_X,(b.top+b.bottom)/2,SECTIONS[kind].z),b.length+.4,b.top-b.bottom+.4,camera,1.08,sectionInset(kind));}};
}
