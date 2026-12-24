import {clock} from './usage-stats.js';
import {markdown} from './markdown.js';
import {THEME_NAMES,ROOM_THEMES} from './room-themes.js';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function receptionMatches(question,projects){
 const q=question.toLowerCase();
 if(/attention|pending|waiting for me|waiting for (you|customer)|questions/.test(q))return projects.filter(p=>p.attention>0);
 if(/running|working|active|in progress/.test(q))return projects.filter(p=>p.working?.length||p.status==='in progress');
 if(/paused|pause/.test(q))return projects.filter(p=>p.paused);
 if(/blocked|problem|help|hold/.test(q))return projects.filter(p=>p.status==='on hold');
 if(/finished|completed|delivered/.test(q))return projects.filter(p=>p.status==='delivered');
 const words=q.replace(/[^\p{L}\p{N}\s-]/gu,' ').split(/\s+/).filter(w=>(w.length>1||/^\d+$/.test(w))&&!['what','which','where','projects','project','rooms','room','the','are','is','show','me','all','doing','status','of','floor','on','located'].includes(w));
 return words.length?projects.filter(p=>words.every(w=>(p.title+' '+p.brief+' '+(p.floor_name||'')+' '+(p.floor_specialty||'')).toLowerCase().includes(w))):projects;
}
const historyEvents=events=>events.slice().reverse().map(e=>`<article class="archive-record"><small>${esc(e.agent)} · ${esc(e.kind)} · ${esc(e.time)}</small><div class="rich-text">${markdown(e.text)}</div></article>`).join('');
export function createOfficeNavigation({world,getState,api,poll,openModal,handle,toast,showOffice,enterRoom,visit,travel,getFloorId}){
 const bar=document.createElement('nav');bar.className='office-navigation';bar.setAttribute('aria-label','Office navigation');bar.innerHTML='<label>Floor <select id="office-floor" aria-label="Office floor"></select></label><button id="office-reception">Reception</button><button id="office-archive">Archive</button><button id="office-archive-open" aria-label="Open archive" title="Open archive">⌕</button><button id="office-dashboard">Floor dashboard</button><button id="office-dashboard-open" aria-label="Floor stats and controls" title="Floor stats and controls">⚙</button><button id="office-lift">Lift</button><button id="office-lift-open" aria-label="Choose a floor" title="Choose a floor">⇅</button><button id="office-organize">Organize floors</button>';world.append(bar);
 let key='';
 const floors=()=>getState()?.office?.floors||[],projects=()=>(getState()?.projects||[]).map(p=>({...p,power:getState()?.room_scenes?.find(s=>s.id===p.id)?.power,floor_name:floors().find(f=>f.id===p.floor_id)?.name||'',floor_specialty:floors().find(f=>f.id===p.floor_id)?.specialty||''}));
 const floorName=p=>floors().find(f=>f.id===p.floor_id)?.name||'Floor 1';
 function cards(items){return items.map(p=>`<article class="directory-room"><div><small>${esc(floorName(p))} · Room ${esc(p.room_number||'')}</small><h3>${esc(p.title)}</h3>${p.brief?'<p class=directory-brief>'+esc(String(p.brief).slice(0,300))+(p.brief.length>300?'…':'')+'</p>':''}<p>${esc(p.status)}${p.power?.dark?' · Inferencer unavailable':''} · ${p.working?.length||0} working · ${clock(p.elapsed_seconds)}${p.attention?' · ✋ '+p.attention+' pending for you':''}</p></div><div><button data-office-enter="${esc(p.id)}">Enter room</button><button data-office-history="${esc(p.id)}">History & lessons</button></div></article>`).join('')||'<p>No projects match. Try a project name, “running”, “paused” or “pending for me”.</p>';}
 function bind(root){root.querySelectorAll('[data-office-enter]').forEach(b=>b.onclick=handle(async()=>{document.getElementById('modal').close();await enterRoom(b.dataset.officeEnter)}));root.querySelectorAll('[data-office-history]').forEach(b=>b.onclick=()=>archive(b.dataset.officeHistory));}
 function reception(){
  openModal('Project directory',`<p>Explore rooms across the office, including projects that need your attention.</p><label class="field">Filter projects<input id="reception-query" placeholder="Project name, running, paused…"></label><p id="reception-count" role="status"></p><div id="reception-results"></div>`,'THE WHOLE OFFICE');
  const input=document.getElementById('reception-query'),results=document.getElementById('reception-results');
  const render=()=>{const found=receptionMatches(input.value,projects());document.getElementById('reception-count').textContent=found.length+' project'+(found.length===1?'':'s');results.innerHTML=cards(found);bind(results);};input.oninput=render;render();input.focus();
 }
 function archive(id=getState()?.project?.id){
  openModal('Office archive',`<p>Project history, customer decisions, recorded setbacks and lessons. Closed rooms remain available here.</p><label class="field">Project<select id="archive-project">${projects().map(p=>`<option value="${esc(p.id)}" ${p.id===id?'selected':''}>${esc(p.title)} · ${esc(floorName(p))} / ${esc(p.room_number||'')}</option>`).join('')}</select></label><div id="archive-content" data-no-attachments aria-live="polite"></div>`,'HISTORY & LESSONS');
  const select=document.getElementById('archive-project'),content=document.getElementById('archive-content');let request=0;
  async function load(){
   const sequence=++request,pid=select.value;content.textContent='Loading room history…';
   try{
    const response=await fetch('/api/office-history?project_id='+encodeURIComponent(pid));const h=await response.json();
    if(!response.ok)throw Error(h.error||'History unavailable.');
    if(!content.isConnected||sequence!==request)return;
    content.innerHTML=`<div class="archive-totals">${h.totals.tasks} tasks · ${h.totals.runs} runs · ${h.totals.events} activity records</div><h3>Lessons & experience</h3>${h.lessons.length?h.lessons.map(l=>`<article class="archive-record"><small>${esc(l.source)}${l.truncated?' · excerpt (full text is in the project file)':''}${l.at?' · '+esc(new Date(l.at).toLocaleString()):''}</small><div class="rich-text">${markdown(l.text)}</div></article>`).join(''):'<p>No lessons have been recorded yet. Save one below.</p>'}<label class="field">Record a lesson<textarea id="archive-lesson" maxlength="10000" placeholder="What worked, what failed, and what should we remember?"></textarea></label><button id="archive-save-lesson" class="primary">Save lesson</button><p id="archive-save-status" role="status"></p><h3>Customer decisions</h3>${h.decisions.map(d=>`<article class="archive-record"><b>${esc(d.question)}</b><p>${esc(d.answer)}</p><small>${esc(d.answered||'')}</small></article>`).join('')||'<p>No answered questions recorded.</p>'}<h3>Recorded setbacks</h3>${h.setbacks.map(s=>`<article class="archive-record"><b>#${s.task_id} · ${esc(s.title)}</b><p>${esc(s.error)}</p></article>`).join('')||'<p>No current task errors recorded.</p>'}<h3 id="archive-activity-heading">Activity · ${h.timeline.length} of ${h.totals.events}</h3><div id="archive-timeline">${historyEvents(h.timeline)}</div><button id="archive-older" ${h.timeline_before>0?'':'hidden'}>Load earlier activity</button>`;
    let before=h.timeline_before,loaded=h.timeline.length;
    document.getElementById('archive-older').onclick=handle(async()=>{
     const button=document.getElementById('archive-older');button.disabled=true;button.textContent='Loading…';
     try{
      const response=await fetch('/api/events?project_id='+encodeURIComponent(pid)+'&before='+before+'&limit=100'),page=await response.json();
      if(!response.ok)throw Error(page.error||'Earlier activity is unavailable.');
      if(!content.isConnected||sequence!==request)return;
      document.getElementById('archive-timeline').insertAdjacentHTML('beforeend',historyEvents(page.events));
      before=page.start;loaded+=page.events.length;document.getElementById('archive-activity-heading').textContent='Activity · '+loaded+' of '+page.total;
      button.hidden=!page.more;
     }finally{if(button.isConnected){button.disabled=false;button.textContent='Load earlier activity';}}
    });
    document.getElementById('archive-save-lesson').onclick=handle(async()=>{
     const button=document.getElementById('archive-save-lesson'),text=document.getElementById('archive-lesson').value;
     if(!text.trim())return;button.disabled=true;button.textContent='Saving…';
     try{await api('office-layout',{action:'add-lesson',target_project_id:pid,text});await load();}
     catch(error){if(button.isConnected){button.disabled=false;button.textContent='Save lesson';document.getElementById('archive-save-status').textContent=error.message;}throw error;}
    });
   }catch(error){if(content.isConnected&&sequence===request)content.textContent=error.message;}
  }
  select.onchange=load;load();
 }
 function organize(){
  openModal('Organize the office',`<p>Each floor has nine stable room addresses. Name floors for a team or specialty, choose their shared-space theme, and move projects through Room settings. Closed rooms keep their address.</p>${floors().map(f=>`<form class="floor-editor" data-floor="${esc(f.id)}"><label class="field">Floor name<input name="name" value="${esc(f.name)}" maxlength="60" required></label><label class="field">Specialty · at most 3 words<input name="specialty" value="${esc(f.specialty)}" maxlength="60" placeholder="For example: Research & models"></label><label class="field">Shared-space theme<select name="theme">${THEME_NAMES.map(t=>`<option value="${t}" ${f.theme===t?'selected':''}>${esc(ROOM_THEMES[t].label)}</option>`).join('')}</select></label><button class="primary">Save floor</button><span role="status"></span></form>`).join('')}<form id="add-office-floor"><label class="field">New floor name<input name="name" maxlength="60" required></label><button>Add floor</button><span role="status"></span></form>`,'FLOORS & SPECIALTIES');
  for(const form of document.querySelectorAll('.floor-editor,#add-office-floor'))form.onsubmit=handle(async event=>{event.preventDefault();const b=form.querySelector('button'),data=Object.fromEntries(new FormData(form));b.disabled=true;try{await api('office-layout',form.dataset.floor?{action:'edit-floor',floor_id:form.dataset.floor,...data}:{action:'add-floor',...data});await poll();form.querySelector('[role=status]').textContent='Saved';}finally{b.disabled=false;}});
 }
 let floorSubmitting=false;
 const selectedFloor=()=>floors().find(f=>f.id===((document.getElementById('modal')?.open&&document.getElementById('floor-stats')?.dataset.floor)||getFloorId?.()))||floors()[0];
 const periods=s=>`<div class="floor-periods"><div><b>☀ Today</b><span>✓ ${s.today?.solved||0} tasks solved · ▣ ${s.today?.runs||0} runs completed</span></div><div><b>▦ Last 7 days</b><span>✓ ${s.week?.solved||0} tasks solved · ▣ ${s.week?.runs||0} runs completed</span></div></div><p class="hint">Today follows the server’s local day. Last 7 days is a rolling period. Token totals below are all-time.</p>`;
 const statTiles=s=>[['working','agents working'],['solved','tasks solved'],['open','open tasks'],['attention','pending for you'],['paused','paused rooms'],['active','active rooms'],['outages','inferencer unavailable']].map(([key,label])=>'<div><b>'+(s[key]||0)+'</b>'+label+'</div>').join('');
 function syncDashboard(){const target=document.getElementById('floor-stats');if(!target)return;const f=floors().find(f=>f.id===target.dataset.floor);if(!f||!f.stats)return;const key=JSON.stringify([f.stats,f.can_resume]);if(target.dataset.key!==key){target.dataset.key=key;target.innerHTML=statTiles(f.stats||{});const period=document.getElementById('floor-periods');if(period)period.innerHTML=periods(f.stats);const lever=document.getElementById('floor-lever');if(lever){lever.setAttribute('aria-checked',String(!f.can_resume));lever.querySelector('[aria-hidden]').textContent=f.can_resume?'Ⅱ':'⚡';lever.querySelector('b').textContent=f.can_resume?'Paused':'On';lever.querySelector('small').textContent=f.can_resume?'Resume previously active rooms':'Pause this floor';}const list=document.getElementById('floor-dashboard-rooms');list.innerHTML=cards(projects().filter(p=>!p.closed&&p.floor_id===f.id));bind(list);}}
 async function floorAction(action){
  if(floorSubmitting)return;const f=selectedFloor();if(!f)return;if(!f.stats)throw Error('Restart the Office server to enable floor controls.');const operation=action==='toggle'?(f.can_resume?'resume':'pause'):action;floorSubmitting=true;
  const buttons=[...document.querySelectorAll('[data-floor-action]')];buttons.forEach(b=>b.disabled=true);
  const status=document.getElementById('floor-control-status');if(status)status.textContent='Saving floor controls…';
  try{const result=await api('office-floor',{floor_id:f.id,action:operation});await poll();const message=result.changed.length+' room'+(result.changed.length===1?'':'s')+' updated.';if(status?.isConnected)status.textContent=message;else toast?.((operation==='pause'?'Floor paused':operation==='resume'?'Previous rooms resumed':'All rooms activated')+' · '+message);}
  catch(error){if(status?.isConnected)status.textContent=error.message;throw error;}
  finally{floorSubmitting=false;buttons.forEach(b=>{if(b.isConnected)b.disabled=false});}
 }
 function dashboard(){
  const f=selectedFloor(),s=f?.stats||{};if(!f)return;
  const members=projects().filter(p=>!p.closed&&p.floor_id===f.id);
  openModal(f.name+' · Floor power',`<div id="floor-stats" class="floor-stats" data-floor="${esc(f.id)}">${f.stats?statTiles(s):'<p>Restart the Office server to enable floor statistics and controls.</p>'}</div><div id="floor-periods">${periods(s)}</div><p>${Number(s.input_tokens||0).toLocaleString()} input tokens · ${Number(s.output_tokens||0).toLocaleString()} output tokens</p><div class="floor-controls"><button id="floor-lever" data-floor-action="toggle" role="switch" aria-label="Floor power" aria-checked="${!f.can_resume}"><span aria-hidden="true">${f.can_resume?'Ⅱ':'⚡'}</span><span><b>${f.can_resume?'Paused':'On'}</b><small>${f.can_resume?'Resume previously active rooms':'Pause this floor'}</small></span></button><button class="floor-activate-all" data-floor-action="activate"><span aria-hidden="true">●</span><span><b>Activate all rooms</b><small>Includes rooms paused individually</small></span></button></div><p class="hint">The lever pauses the floor or resumes rooms it paused. The red button activates every open room, including rooms paused individually. Paused rooms are dark; an amber lightning symbol indicates an inferencer problem.</p><p id="floor-control-status" role="status"></p><div id="floor-dashboard-rooms">${cards(members)}</div>`,'FLOOR ACTIVITY');
  bind(document.getElementById('modal'));document.querySelectorAll('[data-floor-action]').forEach(b=>b.onclick=handle(()=>floorAction(b.dataset.floorAction)));
 }
 function elevator(){
  openModal('Lift · Choose a floor',`<div class="lift-floor-list">${floors().map((f,i)=>`<button data-lift-floor="${esc(f.id)}" ${f.id===getFloorId?.()?'aria-current="true"':''}><b>${String(i+1).padStart(2,'0')}</b><span>${esc(f.name)}<small>${esc((f.specialty||'Project studios').split(/\s+/).slice(0,3).join(' '))}</small></span></button>`).join('')}</div>`,'OFFICE LIFT');
  document.querySelectorAll('[data-lift-floor]').forEach(b=>b.onclick=handle(()=>{document.getElementById('modal').close();return travel(b.dataset.liftFloor)}));
 }
 document.getElementById('office-reception').onclick=()=>visit('reception');document.getElementById('office-archive').onclick=()=>visit('archive');document.getElementById('office-archive-open').onclick=()=>archive();document.getElementById('office-dashboard').onclick=()=>visit('dashboard');document.getElementById('office-dashboard-open').onclick=()=>dashboard();document.getElementById('office-lift').onclick=()=>visit('elevator');document.getElementById('office-lift-open').onclick=()=>{visit('elevator');elevator();};document.getElementById('office-organize').onclick=organize;
 document.getElementById('office-floor').onchange=e=>showOffice(e.target.value);
 return {reception,archive,dashboard,elevator,floorAction,sync(floorId){syncDashboard();const pending=new Map(floors().map(f=>[f.id,projects().filter(p=>!p.closed&&p.floor_id===f.id).reduce((n,p)=>n+(p.attention||0),0)])),total=[...pending.values()].reduce((a,b)=>a+b,0),value=JSON.stringify([floors(),[...pending]]);if(value!==key){key=value;document.getElementById('office-reception').innerHTML='Reception'+(total?'<span class=office-attention>✋ '+total+'</span>':'');document.getElementById('office-floor').innerHTML=floors().map(f=>`<option value="${esc(f.id)}">${esc(f.name)+(pending.get(f.id)?' · ✋ '+pending.get(f.id):'')}${f.specialty?' · '+esc(f.specialty):''}</option>`).join('');}document.getElementById('office-floor').value=floorId||getState()?.project?.floor_id||floors()[0]?.id||'';}};
}
