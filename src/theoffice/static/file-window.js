// The workstation's file window. A file listed in the Inputs, Desk or Ships view opens here, inside the monitor, the
// way a desktop opens a document: a title bar with the file's path, "Open in new tab ↗" and close, and a body rendered
// by type. Images (SVG included) are <img>, so an SVG's scripts never run; web pages and PDFs run in a sandboxed frame
// on the file's own preview site; Markdown is rendered with its diagrams; any other text is shown as code with line
// numbers. The window sits beside the view panes, so a poll that repaints a pane never closes or reloads it.
import {markdown,renderDiagrams} from './markdown.js';
import {codePlaceholder,hydrateCode} from './code-view.js';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const TYPES=[['image',/\.(png|jpe?g|gif|webp|avif|bmp|ico|svg)$/i],['page',/\.html?$/i],['pdf',/\.pdf$/i],['audio',/\.(mp3|wav|ogg|oga|m4a|flac)$/i],['video',/\.(mp4|webm|mov|ogv)$/i],['markdown',/\.(md|markdown)$/i]];
const LABELS={image:'Image',page:'Web page',pdf:'PDF',audio:'Audio',video:'Video',markdown:'Document',text:'Text'};
// A site entry (a published preview, an approved design) is a page whatever its file name.
export function fileType(path,entry=false){return entry?'page':TYPES.find(([,pattern])=>pattern.test(path))?.[0]||'text';}
const note=text=>`<p class="ws-window-note">${esc(text)}</p>`;
function media(type,path,url,frame){
 if(!url)return note('The preview site that serves this file is unavailable.');
 if(type==='image')return `<div class="ws-window-media${/\.svg$/i.test(path)?' vector':''}"><img src="${esc(url)}" alt="${esc(path)}" title="Click to switch between fit and actual size"></div>`;
 if(type==='page'||type==='pdf')return `<iframe class="ws-window-frame" title="${esc(path)}" ${frame} src="${esc(url)}"></iframe>`;
 if(type==='audio')return `<div class="ws-window-media"><audio controls src="${esc(url)}"></audio></div>`;
 return `<div class="ws-window-media"><video controls src="${esc(url)}"></video></div>`;
}
// Opens `path` in the window inside `host`, replacing any open file. `loadText(path)` resolves to the file's text;
// `open(path)` opens another project file (a relative link in a document). `name` is shown in the title bar in place
// of the path, for a file the customer gave, which is saved under an identifier.
export function openFileWindow(host,{path,url='',type=fileType(path),frame='',loadText,open,opener=null,name=''}){
 closeFileWindow(host,{restoreFocus:false});
 const win=document.createElement('section'),textual=type==='markdown'||type==='text';
 win.id='screen-file';win.className=`ws-window ws-window-${type}`;win.dataset.path=path;win.dataset.type=type;win.tabIndex=-1;win.setAttribute('role','dialog');win.setAttribute('aria-label',path);
 win.innerHTML=`<header class="ws-window-bar"><span class="ws-window-type">${LABELS[type]}</span><b class="ws-window-path" title="${esc(path)}">${esc(name||path)}</b>${url?`<a class="ws-window-tab" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open in new tab ↗</a>`:''}<button type="button" class="ws-window-close" title="Close (Esc)" aria-label="Close ${esc(path)}">×</button></header><div class="ws-window-body">${textual?note('Loading the file…'):media(type,path,url,frame)}</div>`;
 win.openedFrom=opener;host.append(win);win.focus({preventScroll:true});
 win.addEventListener('click',e=>{
  if(e.target.closest('.ws-window-close')){e.stopPropagation();closeFileWindow(host);return;}
  const image=e.target.closest('.ws-window-media img');if(image){image.parentElement.classList.toggle('actual');return;}
  // Links inside a document: other project files open here; web links open in a new tab.
  const link=e.target.closest('.ws-window-doc a[href]');if(!link)return;const href=link.getAttribute('href');
  if(/^[a-z][a-z0-9+.-]*:/i.test(href)){link.target='_blank';link.rel='noopener noreferrer';return;}
  e.preventDefault();e.stopPropagation();if(href.startsWith('#')||!open)return;
  const target=decodeURIComponent(new URL(href,'file:///'+path).pathname.slice(1));if(target)open(target);
 });
 if(textual)loadText(path).then(text=>{
  const body=win.querySelector('.ws-window-body');if(!win.isConnected)return;
  if(type==='markdown'){body.innerHTML=`<article class="rich-text ws-window-doc">${markdown(text)}</article>`;renderDiagrams(body);}
  else{body.innerHTML=`<div class="ws-window-code">${codePlaceholder(text,path)}</div>`;hydrateCode(body);}
 },error=>{if(win.isConnected)win.querySelector('.ws-window-body').innerHTML=note(`${error?.message||'This file could not be loaded.'}${url?' Open in new tab ↗ shows it in the browser.':''}`);});
 return win;
}
export function closeFileWindow(host,{restoreFocus=true}={}){const win=host?.querySelector(':scope>#screen-file');if(!win)return false;const opener=win.openedFrom;win.remove();if(restoreFocus&&opener?.isConnected)opener.focus({preventScroll:true});return true;}
