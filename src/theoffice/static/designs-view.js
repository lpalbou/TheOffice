// The Designs view (0310): with the designs section of the left wall in view (the dock's Designs entry), a list beside
// it of every design the office knows (`state.designs`, designs.py): the current ones first, those the wall hangs (a
// click opens the design's first print), then a folded "Previous designs (N)" section with each superseded, retired
// or rejected design (why, when and by whom, and its files) and each print retired on its own, each with Restore
// (`POST /api/design {design | path, action: "restore"}`, through `onRestore`). The "Previous designs" print, hung when
// the board is full, opens the list with that section unfolded.
// The list folds to its header (the choice holds for the session). Open, it covers the right of the view, and the
// wall's framing of the section makes room for it (`inset`, the share of the view's width it covers); at phone width
// it starts folded and opens over the view. It steps panel while a print is brought up close.
const STATUS={superseded:'Superseded',retired:'Retired',rejected:'Rejected'};
const plural=(n,word)=>`${n} ${word}${n===1?'':'s'}`;
export function createDesignsList({host,esc,when,onOpen,onRestore,onFold}){
 const panel=document.createElement('section');panel.id='designs-list';panel.className='designs-list';panel.hidden=true;panel.setAttribute('aria-label','Designs');host.append(panel);
 const phone=matchMedia('(max-width: 760px)');
 let folded=phone.matches,previousOpen=false,key='',designs=[];
 const by=who=>who==='You'?'by you':who&&who!=='Office'?`by ${who}`:'';
 const files=d=>[...d.files,...d.previous_files].map(f=>f.path.split('/').pop());
 const tag=d=>d.approved?{tone:'good',text:`Approved${d.version!=null?` · v${d.version}`:''}`}:{tone:'draft',text:'Proposal'};
 function current(d){
  const t=tag(d),latest=d.files[0]?.changed_at;
  return `<li class="dl-design" data-design-id="${esc(d.id)}"><button type="button" class="dl-open" data-open-design="${esc(d.id)}" title="Open ${esc(d.title)} on the wall"><span class="dl-line"><span class="dl-title">${esc(d.title)}</span><span class="wall-mark ${t.tone}">${esc(t.text)}</span></span><small>${esc([d.task_id!=null?`#${d.task_id}`:'',plural(d.files.length,'print'),latest?`changed ${when(latest)}`:''].filter(Boolean).join(' · '))}</small></button></li>`;
 }
 function previous(d){
  const names=files(d);
  return `<li class="dl-design dl-prev ${esc(d.status)}" data-design-id="${esc(d.id)}" data-status="${esc(d.status)}"><div class="dl-line"><span class="dl-title">${esc(d.title)}</span><span class="dl-status ${esc(d.status)}">${esc(STATUS[d.status]||d.status)}</span></div>${d.status_reason?`<p class="dl-reason">${esc(d.status_reason)}</p>`:''}<small>${esc([d.task_id!=null?`#${d.task_id}`:'',d.status_at?when(d.status_at):'',by(d.status_by),names.length?`${plural(names.length,'file')}: ${names.slice(0,4).join(', ')}${names.length>4?' …':''}`:''].filter(Boolean).join(' · '))}</small><button type="button" class="dl-restore" data-restore-design="${esc(d.id)}">Restore</button></li>`;
 }
 function retiredPrint({design,file}){
  return `<li class="dl-file dl-prev retired" data-path="${esc(file.path)}" data-status="retired"><div class="dl-line"><span class="dl-title">${esc(file.path.split('/').pop())}</span><span class="dl-status retired">Retired print</span></div>${file.status_reason?`<p class="dl-reason">${esc(file.status_reason)}</p>`:''}<small>${esc([`from “${design.title}”`,file.status_at?when(file.status_at):'',by(file.status_by)].filter(Boolean).join(' · '))}</small><button type="button" class="dl-restore" data-restore-path="${esc(file.path)}">Restore</button></li>`;
 }
 function render(){
  const shown=designs.filter(d=>d.status==='current'),gone=designs.filter(d=>d.status!=='current');
  const prints=shown.flatMap(d=>d.previous_files.filter(f=>f.status==='retired').map(file=>({design:d,file}))),count=gone.length+prints.length;
  panel.classList.toggle('folded',folded);
  panel.innerHTML=`<button type="button" class="dl-fold" aria-expanded="${!folded}" aria-controls="designs-list-body" title="${folded?'Show the list of designs':'Fold the list'}"><b>Designs</b><span class="dl-count">${esc(`${shown.length} on the wall${count?` · ${count} previous`:''}`)}</span><span class="dl-chevron" aria-hidden="true">${folded?'‹':'›'}</span></button>`
   +`<div class="dl-body" id="designs-list-body"${folded?' hidden':''}>${shown.length?`<ol class="dl-current">${shown.map(current).join('')}</ol>`:'<p class="dl-empty">No design on the wall yet.</p>'}`
   +(count?`<details class="dl-previous"${previousOpen?' open':''}><summary>Previous designs (${count})</summary><p class="dl-hint">Off the wall: replaced by newer work, retired by Ada or Theo, or sent back by you. Restore puts one back on the wall.</p><ol>${gone.map(previous).join('')}${prints.map(retiredPrint).join('')}</ol></details>`:'')+'</div>';
 }
 panel.addEventListener('click',e=>{
  const fold=e.target.closest('.dl-fold');if(fold){folded=!folded;render();onFold();return;}
  const open=e.target.closest('[data-open-design]');if(open){const d=designs.find(x=>x.id===open.dataset.openDesign);if(d)onOpen(d);return;}
  const restore=e.target.closest('[data-restore-design],[data-restore-path]');
  if(restore){restore.disabled=true;Promise.resolve(onRestore(restore.dataset.restoreDesign?{design:restore.dataset.restoreDesign}:{path:restore.dataset.restorePath})).finally(()=>{restore.disabled=false;});}
 });
 panel.addEventListener('toggle',e=>{if(e.target.classList?.contains('dl-previous'))previousOpen=e.target.open;},true);
 return {
  element:panel,
  sync(state){
   designs=Array.isArray(state?.designs)?state.designs:[];
   const next=JSON.stringify(designs.map(d=>[d.id,d.title,d.status,d.status_reason,d.status_at,d.status_by,d.approved,d.version,d.task_id,d.files.map(f=>[f.path,f.changed_at]),d.previous_files.map(f=>[f.path,f.status,f.status_reason,f.status_at,f.status_by])]));
   if(next!==key){key=next;render();}
  },
  // Shown while the designs section is in view.
  show(on){if(panel.hidden===!on)return;panel.hidden=!on;},
  // Unfolded, optionally with Previous designs open and in view.
  open({previous=false}={}){folded=false;if(previous)previousOpen=true;render();onFold();
   const section=panel.querySelector('.dl-previous');if(previous&&section){section.scrollIntoView({block:'nearest'});section.querySelector('summary').focus({preventScroll:true});}},
  inset(){const w=host.clientWidth;return folded||phone.matches||!w?0:(Math.min(340,w*.4)+24)/w;},
  get folded(){return folded;}
 };
}
