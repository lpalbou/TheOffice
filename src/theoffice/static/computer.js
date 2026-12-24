import {solutionCatalog} from './solution-catalog.js';
import {attachTerminal} from './terminal-panel.js';
import {openFileWindow,closeFileWindow} from './file-window.js';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Every callback captures this computer's project, rather than whichever room is selected later.
export function mountComputer(panel,{state,frame,previewURL,resizeButton,feedbackLabel,relaunchIcon,onClose,onFeedback,onResize,programPanel,bindProgramPanels,onDossier}){
 const projectId=state.project.id,catalog=solutionCatalog(state.tasks),tasks=catalog.all;
 // A pending decision opens the copy the checker used. The live workspace stays a separate choice.
 const candidate=tasks.find(t=>t.id===state.project.content_plan?.candidate?.task_id&&t.presentation?.checked);
 const frozen=t=>t.presentation?.checked?t.presentation:
  (t.delivery_id&&(state.project?.deliveries||[]).find(d=>d.id===t.delivery_id&&d.preview))||null;
 const pageURL=t=>previewURL(frozen(t)||t);
 // The checkpoint: the build QA last passed, frozen by the office and served from its own address. It is what opens by
 // default while the product is being built, because the working copy can be mid-edit or broken at any moment. It is
 // not a task: its entry stands apart from the list's tasks, and feedback on it goes to the work in progress.
 const saved=state.project?.checkpoint,checkpoint=(()=>{if(!saved?.preview)return null;try{previewURL(saved);}catch{return null;}
  const at=new Date(saved.saved_at),time=isNaN(at)?'':' at '+at.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});
  return {id:'checkpoint',checkpoint:true,preview:saved.preview,state:'done',text:`The application · passed QA${time} with #${saved.task_id}${saved.unverified_count?` · ${saved.unverified_count} not verified yet`:''}`};})();
 const chosen=()=>{const value=find('#table-task').value;return value==='checkpoint'?checkpoint:tasks.find(t=>t.id===Number(value));};
 const option=t=>{
  if(t===candidate)return `<option value="${t.id}">[Candidate · open findings] ${esc(t.title)}</option>`;
  if(t.checkpoint)return `<option value="checkpoint">[Last QA-passed build] ${esc(t.text)}</option>`;
  if(t.checked_build&&t.presentation?.checked){
   const outcome=t.checked_build.measured==='pass'?'QA passed':'Accepted with limits';
   return `<option value="${t.id}">[${outcome}] ${esc(t.title)} · ${t.delivery_id?'the build you accepted':'saved for your review'}</option>`;
  }
  const detail=t.delivery_id?' · the build you accepted':t.presentation?.checked?' · saved for your review':'';
  return `<option value="${t.id}">[${catalog.label(t)}] ${esc(catalog.title(t))}${detail}</option>`;
 };
 const solutions=[candidate,checkpoint,...catalog.solutions.filter(t=>t!==candidate)].filter(Boolean);
 const options=(internal=false)=>'<option value="">Choose a solution or document…</option>'+[['Solutions',solutions],['Documents & designs',catalog.documents],...(internal?[['Internal tools & verification',catalog.internal.filter(t=>t!==candidate)]]:[])].filter(([,items])=>items.length).map(([label,items])=>`<optgroup label="${label}">${items.map(option).join('')}</optgroup>`).join('');
 panel.innerHTML=`<div class="table-toolbar"><b>Project computer</b><nav aria-label="Computer views"><button data-computer-tab="solution" aria-pressed="true">Solution</button><button data-computer-tab="files" aria-pressed="false">Files</button><button data-computer-tab="expert" aria-pressed="false">Expert terminal</button></nav><button id="table-close">Back to the room ×</button>${resizeButton('resize-table')}</div><div class="computer-solution" data-computer-pane="solution"><div class="computer-deliverable"><select id="table-task" aria-label="Published result">${options()}</select><label class="computer-internal-toggle"><input type="checkbox" data-internal-tools> Internal tools (${catalog.internal.length})</label><button id="table-view" aria-pressed="false" hidden></button><button id="table-fullscreen" title="Show only the application, on the whole screen" hidden>Full screen</button><a id="table-open" target="_blank" rel="noopener" title="Open the application in its own browser tab" hidden>Open in new tab ↗</a><button id="table-comment" class="with-icon">${feedbackLabel}</button><button id="table-reset" class="screen-resize" title="Relaunch the prototype" aria-label="Relaunch the prototype">${relaunchIcon}</button></div><iframe id="table-app" title="Shared prototype" ${frame} hidden></iframe><div class="computer-program" hidden></div></div><div class="computer-files" data-computer-pane="files" hidden><div class="computer-file-tools"><input type="search" aria-label="Search project files" placeholder="Find a project file…"><button data-files-refresh>Refresh</button><button data-dossier>Project dossier</button><span role="status"></span></div><div class="computer-file-list"></div></div><div class="computer-expert" data-computer-pane="expert" hidden><div class="computer-terminal-heading"><span>Your shell · live project files · host permissions</span><button data-new-expert>New shell</button></div><div class="computer-expert-host"></div></div><section id="table-feedback" hidden></section>`;
 const find=s=>panel.querySelector(s),solution=find('.computer-program'),expert=find('.computer-expert-host');
 // A solution of the customer's (delivered or awaiting their decision) opens first; otherwise the checkpoint, then the working copy.
 const initial=candidate||catalog.solutions.find(t=>t.checked_build)||catalog.solutions.find(t=>t!==catalog.live)||checkpoint||catalog.solutions[0];
 // The keyboard belongs to the application while its page is shown. Any office control used here takes it away (the
 // list, Maximize, Full screen, Relaunch), and a page that listens on one element, as a game does on its canvas, then
 // hears nothing, even once the frame itself is focused again. So after each of those the office focuses the frame and
 // asks the page to restore its own focus (preview-capture.js). Never while you type in the office, give feedback or
 // answer a dialog. A load the office did not ask for (a page that reloads itself) takes the keyboard only when nothing
 // else in the office holds it, and choosing in the list with the keyboard leaves the keyboard in the list.
 const app=find('#table-app');
 function focusApp(){
  if(!panel.isConnected||app.hidden||(panel.dataset.computerTab||'solution')!=='solution'||!find('#table-feedback').hidden)return;
  if(document.querySelector('dialog[open]')||document.activeElement?.matches?.('input:not([type=checkbox]),textarea,[contenteditable=true]'))return;
  let origin;try{origin=new URL(app.src).origin;}catch{return;}
  if(origin==='null')return;
  app.focus();app.contentWindow?.postMessage({type:'atelier:focus'},origin);
 }
 // `asked` is where the focus was when the office itself loaded a page (a choice in the list, Relaunch). When that load
 // completes the keyboard goes to the application only if the focus is still there: you may have moved on meanwhile.
 let asked=null,listByKeyboard=false;
 const ask=()=>{asked=document.activeElement||document.body;};
 app.addEventListener('load',()=>{const active=document.activeElement,mine=asked;asked=null;if(!active||active===document.body||active===app||active===mine)focusApp();});
 find('#table-task').addEventListener('keydown',()=>{listByKeyboard=true;});find('#table-task').addEventListener('pointerdown',()=>{listByKeyboard=false;});
 // The keyboard returns when the feedback form closes: only on that change, not each time the form is told to stay hidden.
 let feedbackOpen=false;new MutationObserver(()=>{const open=!find('#table-feedback').hidden;if(feedbackOpen&&!open)focusApp();feedbackOpen=open;}).observe(find('#table-feedback'),{attributes:true,attributeFilter:['hidden']});
 // Full screen is the frame itself, so nothing of the office stays on screen; Escape leaves it. A browser that
 // refuses opens the application in its own tab instead, where the browser's own full screen works.
 find('#table-fullscreen').onclick=()=>{
  const enter=app.requestFullscreen||app.webkitRequestFullscreen,tab=()=>window.open(app.src,'_blank','noopener');
  if(!enter)return tab();
  try{Promise.resolve(enter.call(app)).catch(tab);}catch{tab();}
 };
 const fullscreenChanged=()=>{if(panel.isConnected)return focusApp();document.removeEventListener('fullscreenchange',fullscreenChanged);document.removeEventListener('webkitfullscreenchange',fullscreenChanged);};
 document.addEventListener('fullscreenchange',fullscreenChanged);document.addEventListener('webkitfullscreenchange',fullscreenChanged);
 const terminalError=(host,error)=>{host.textContent=error.message;};
 let expertOpening=null;
 async function expertSession(restart=false){if(expertOpening)return expertOpening;const button=find('[data-new-expert]');button.disabled=true;button.textContent='Starting…';expertOpening=attachTerminal(expert,{projectId,start:true,restart});try{await expertOpening;}catch(e){terminalError(expert,e);}finally{expertOpening=null;button.disabled=false;button.textContent='New shell';}}
 function tab(name){
  panel.dataset.computerTab=name;
  closeFileWindow(find('.computer-files'),{restoreFocus:false});
  for(const pane of panel.querySelectorAll('[data-computer-pane]'))pane.hidden=pane.dataset.computerPane!==name;
  for(const button of panel.querySelectorAll('[data-computer-tab]'))button.setAttribute('aria-pressed',String(button.dataset.computerTab===name));
  find('#table-feedback').hidden=true;
  if(name==='expert')expertSession();if(name==='files'&&!filesLoaded)loadFiles();if(name==='solution')focusApp();
 }
 panel.querySelectorAll('[data-computer-tab]').forEach(b=>b.onclick=()=>tab(b.dataset.computerTab));
 find('[data-new-expert]').onclick=()=>expertSession(true);
 function display(){
  const task=chosen();
  // A solution with a page shows the page, alone and at full height: it is what the customer asked to see. When the team
  // also published a program for it (often only a file server for that page), its console is a second view behind a
  // toggle, built when first opened. The two were once stacked: the page was a 35% strip above a launch bar whose
  // button started that server in a terminal.
  const both=Boolean(task?.preview&&task?.program),toggle=find('#table-view');let view='page',mounted=false;
  const mountProgram=()=>{
   if(mounted)return;mounted=true;
   const copy=frozen(task);
   if(copy?.checked&&copy.program){
    solution.innerHTML=programPanel(copy.program,task.id,copy.id);
    bindProgramPanels(solution);
    return;
   }
   const program=task.program,isSolution=catalog.kind(task)==='solutions',runLabel=isSolution?'Run solution':'Run internal tool',restartLabel=isSolution?'Restart solution':'Restart internal tool';
   solution.innerHTML=`<div class="computer-launch"><div><b><span class="computer-kind">${catalog.label(task)}</span> ${esc(task.title)}</b><small>${task.state==='done'?'Published':'Work in progress'} · live workspace</small></div><label>Arguments <input data-solution-args placeholder="Optional extra arguments"></label><button class="primary" data-run-solution>${runLabel}</button></div><details class="computer-program-info"><summary>Command, instructions & sandbox check</summary><pre>${esc(program.build_command?program.build_command+' && ':'')}${esc(program.command)}</pre><p>${esc(program.instructions||'')}</p>${programPanel(program,task.id,'')}</details><div class="computer-solution-host"></div>`;
   bindProgramPanels(solution);
   const host=find('.computer-solution-host'),button=find('[data-run-solution]');
   // Resume an already launched program, including after a page reload, without running a second copy.
   attachTerminal(host,{projectId,lane:'solution:'+task.id,taskId:task.id}).then(entry=>{if(entry)button.textContent=restartLabel;}).catch(e=>terminalError(host,e));
   button.onclick=async()=>{if(button.disabled)return;button.disabled=true;button.textContent='Starting…';try{
    const entry=await attachTerminal(host,{projectId,lane:'solution:'+task.id,taskId:task.id,args:find('[data-solution-args]').value,start:true,restart:true});
    if(entry)button.textContent=restartLabel;
   }catch(e){terminalError(host,e);button.textContent=runLabel;}finally{button.disabled=false;}};
  };
  const show=()=>{
   const consoleView=Boolean(task?.program)&&(!task.preview||view==='program'),page=Boolean(task?.preview)&&!consoleView;
   find('#table-app').hidden=!page;solution.hidden=!consoleView;
   find('#table-comment').hidden=!page;find('#table-reset').hidden=!page;find('#table-fullscreen').hidden=!page;find('#table-open').hidden=!page;
   toggle.hidden=!both;toggle.textContent=view==='page'?'Program console':'Back to the page';toggle.setAttribute('aria-pressed',String(view==='program'));
   if(consoleView)mountProgram();
  };
  toggle.onclick=()=>{view=view==='page'?'program':'page';find('#table-feedback').hidden=true;show();focusApp();};
  find('#table-feedback').hidden=true;solution.replaceChildren();show();
  if(!task){solution.hidden=false;solution.innerHTML=`<div class="computer-empty"><h2>${catalog.solutions.length||checkpoint?'Choose a solution':'No runnable customer solution published yet'}</h2><p>${catalog.solutions.length||checkpoint?'Select a customer solution from the list.':'The published items are supporting work. The team still needs to publish the application you asked for.'}</p><p>Documents and designs are labelled in the list. Internal tools are available with the checkbox. Files and Expert terminal give you direct workspace access.</p></div>`;return;}
  const target=task.checkpoint?(catalog.live?catalog.feedbackTask(catalog.live):state.tasks.find(t=>t.id===saved.task_id)||{id:saved.task_id,version:saved.version}):catalog.feedbackTask(task);panel.dataset.taskVersion=String(target.version);panel.dataset.feedbackTask=String(target.id);
  if(task.preview){if(listByKeyboard&&document.activeElement===find('#table-task'))asked=null;else ask();find('#table-app').src=pageURL(task);find('#table-open').href=pageURL(task);}else find('#table-app').src='about:blank';
 }
 if(initial)find('#table-task').value=initial.id;display();find('#table-task').onchange=display;
 find('[data-internal-tools]').onchange=()=>{const old=find('#table-task').value;find('#table-task').innerHTML=options(find('[data-internal-tools]').checked);if([...find('#table-task').options].some(o=>o.value===old))find('#table-task').value=old;else find('#table-task').value=initial?.id||'';display();};
 find('#table-comment').onclick=onFeedback;find('#table-close').onclick=onClose;
 // Relaunch: empty the frame, and load the page again once the empty document is in place. Loading it on the next
 // animation frame instead raced the empty document in WebKit and left the screen blank about one time in four.
 find('#table-reset').onclick=()=>{const task=chosen();if(!task?.preview)return;
  app.addEventListener('load',()=>{if(panel.isConnected){ask();app.src=pageURL(task);}},{once:true});app.src='about:blank';};
 onResize();find('#resize-table').addEventListener('click',()=>focusApp());
 let files=[],filesLoaded=false;
 const fileList=find('.computer-file-list'),fileStatus=find('.computer-file-tools [role=status]');
 function listFiles(){const text=find('[type=search]').value.toLowerCase();fileList.innerHTML=files.filter(f=>f.path.toLowerCase().includes(text)).map(f=>`<button data-file-path="${esc(f.path)}"><span aria-hidden="true">▤</span><span>${esc(f.path)}</span><small>${f.bytes.toLocaleString()} B</small></button>`).join('')||'<p class="computer-empty">No matching files.</p>';}
 async function loadFiles(){fileStatus.textContent='Loading…';try{
  const r=await fetch('/api/files?'+new URLSearchParams({project_id:projectId})),j=await r.json();if(!r.ok)throw Error(j.error||'Cannot load files.');files=j.files.sort((a,b)=>a.path.localeCompare(b.path));filesLoaded=true;listFiles();fileStatus.textContent=`${files.length} files${j.truncated?' · list capped; use Expert terminal for the full tree':''}`;
 }catch(e){fileStatus.textContent=e.message;}}
 async function loadText(path){const r=await fetch('/api/artifact-text?'+new URLSearchParams({project_id:projectId,path}));if(!r.ok)throw Error('File unavailable or too large for this viewer. Use the Expert terminal.');return r.text();}
 function urlFor(path){
  const sites=state.preview_sites||{},key=Object.keys(sites).filter(k=>k&&(path+'/').startsWith(k+'/')).sort((a,b)=>b.length-a.length)[0]??'',origin=sites[key];
  return origin?origin+'/'+(key?path.slice(key.length+1):path).split('/').map(encodeURIComponent).join('/'):'';
 }
 function open(path,opener){openFileWindow(find('.computer-files'),{path,url:urlFor(path),frame,loadText,open:p=>open(p),opener});}
 fileList.onclick=e=>{const b=e.target.closest('[data-file-path]');if(b)open(b.dataset.filePath,b);};
 find('[type=search]').oninput=listFiles;find('[data-files-refresh]').onclick=loadFiles;find('[data-dossier]').onclick=onDossier;
 panel.addEventListener('keydown',e=>{if(e.key==='Escape'&&closeFileWindow(find('.computer-files'))){e.preventDefault();e.stopPropagation();}});
 panel.dataset.computerTab='solution';
}
