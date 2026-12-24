// Present only recorded task information; keep full notes available on demand.
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const currentRun=(task,r)=>!['done','cancelled'].includes(task.state)&&r.task_id===task.id&&(r.task_version==null||r.task_version===task.version)&&['queued','running'].includes(r.status);
function excerpt(value,limit,render,key){
 const text=String(value??'').trim();if(!text)return '';
 const short=text.length>limit?text.slice(0,limit).replace(/\s+\S*$/,'').trimEnd()+'…':text;
 return `<div class="brief-prose rich-text">${render(short)}</div>${short!==text?`<details class="brief-more" data-brief-note="${key}"><summary>Read full note</summary><div class="brief-prose rich-text">${render(text)}</div></details>`:''}`;
}
// The project paths (files, or folders ending in '/') a task owns. A task without owned_paths has not declared any.
export function ownedPaths(task){return Array.isArray(task?.owned_paths)?task.owned_paths.filter(x=>typeof x==='string'&&x.trim()):[];}
// Whether a project file lies under one of the owned paths (the path itself, or anything inside an owned folder).
export function ownsPath(owned,path){return owned.some(o=>{const dir=o.replace(/\/+$/,'');return path===dir||path.startsWith(dir+'/');});}
export function taskRequirements(task,{fileURL}={}){
 const owned=ownedPaths(task),criteria=Array.isArray(task?.acceptance_criteria)?task.acceptance_criteria.filter(x=>typeof x==='string'&&x.trim()):[],inputs=Array.isArray(task?.input_paths)?task.input_paths.filter(x=>typeof x==='string'&&x.trim()):[];
 // fileURL maps a project path to its preview site (app.js projectFileURL); links must stay on loopback http.
 const inputLink=path=>{const parts=path.split('/');if(typeof fileURL!=='function'||path.startsWith('/')||path.includes('\\')||!parts.every(p=>p&&!p.startsWith('.')))return esc(path);let href;try{href=fileURL(path)}catch{return esc(path)}return /^http:\/\/127\.0\.0\.1:\d{1,5}\//.test(href)?`<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(path)}</a>`:esc(path)};
 return `${owned.length?`<p class="brief-owns"><b>Owns:</b> ${owned.map(x=>`<code>${esc(x)}</code>`).join(', ')}</p>`:''}${criteria.length?`<section><h3>Acceptance criteria</h3><ul class="brief-requirements">${criteria.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></section>`:''}${inputs.length?`<section><h3>Input files</h3><ul class="brief-inputs">${inputs.map(x=>`<li>${inputLink(x)}</li>`).join('')}</ul></section>`:''}`;
}
export function taskBrief(task,tasks=[],runs=[],render=text=>`<p>${esc(text)}</p>`,options={}){
 if(!task)return '';
 const objective=[task.context,task.problem].filter(x=>String(x||'').trim()).filter((x,i,a)=>a.indexOf(x)===i);
 const latest=[...runs].reverse().find(r=>r.task_id===task.id&&r.kind==='task'&&r.status==='completed'&&r.result);
 const progress=latest?.result||task.solution||'';
 const active=[...runs].reverse().find(r=>currentRun(task,r));
 const current=active?.activity&&active.activity!=='Thinking'?`${active.agent}: ${active.activity}`:'';
 const review=task.review||{};
 const issue=review.verdict==='blocked'||['blocked','failed','changes_requested'].includes(review.status)?(review.summary||review.text||task.team_hold||task.error):task.team_hold||'';
 const dependencies=(task.dependencies||[]).map(id=>{const dep=tasks.find(x=>x.id===id);return dep?`<button type="button" class="brief-link" data-brief-task="${esc(id)}">#${esc(id)} ${esc(dep.title)} <span>${esc(dep.customer_status?.label||dep.state)}</span></button>`:`<span class="brief-missing">Task #${esc(id)} is unavailable</span>`}).join('');
 const progressMeta=latest?[latest.finished||latest.created,latest.task_version!=null?`Version ${latest.task_version}`:''].filter(Boolean).map(esc).join(' · '):'';
 return `<div class="task-brief">${objective.length?`<section><h3>What this work is for</h3>${objective.map((x,i)=>excerpt(x,800,render,'objective-'+i)).join('')}</section>`:''}${taskRequirements(task,options)}${task.review_instructions?`<section><h3>What to look for</h3>${excerpt(task.review_instructions,600,render,'criteria')}</section>`:''}${current?`<section><h3>Happening now</h3>${excerpt(current,600,render,'activity')}</section>`:''}${progress?`<section><h3>Latest recorded progress</h3>${progressMeta?`<small>${progressMeta}</small>`:''}${excerpt(progress,600,render,'progress')}</section>`:''}${issue?`<section class="brief-issue"><h3>${['done','cancelled'].includes(task.state)?'Earlier review findings':'Still being worked through'}</h3>${excerpt(issue,600,render,'issue')}</section>`:''}${dependencies?`<section><h3>Depends on</h3><div class="brief-dependencies">${dependencies}</div></section>`:''}</div>`;
}
function dependencyReady(dep,tasks,seen=new Set()){
 if(!dep||seen.has(dep.id))return false;seen.add(dep.id);
 if(dep.superseded_by&&dep.state==='cancelled')return dependencyReady(tasks.find(t=>t.id===dep.superseded_by),tasks,seen);
 if(dep.state==='done')return true;
 if(dep.audience==='customer'&&['document','design'].includes(dep.deliverable_type)&&dep.owner==='Ada')return false;
 if(dep.state!=='review'||dep.peer_review)return false;
 const r=dep.review||{};
 if(!dep.team_hold&&r.status==='complete'&&r.verdict==='pass'&&Object.hasOwn(r,'source_files'))return true;
 // Delivered, verification pending (engine.py dependency_ready, 0160): QA could not finish twice and Mara's escalation
 // owns the verdict for this version; the delivered files are on disk, so work that builds on them starts. The
 // architecture is the exception: its verdict is the input.
 const retry=dep.review_recovery||{};
 return retry.status==='escalated'&&retry.task_version===dep.version&&!dep.architecture_document;
}
export function taskNextStep(task,tasks=[],runs=[]){
 if(['done','cancelled'].includes(task.state))return null;
 const active=[...runs].reverse().find(r=>currentRun(task,r));
 if(active)return {owner:active.agent||task.owner,message:active.activity&&active.activity!=='Thinking'?`${active.activity}.`:`${active.agent||task.owner} is working on this task.`};
 const blocked=['todo','backlog'].includes(task.state)?(task.dependencies||[]).map(id=>({id,dep:tasks.find(t=>t.id===id)})).filter(x=>!dependencyReady(x.dep,tasks)):[];
 if(blocked.length)return {owner:task.owner,message:`Waiting for ${blocked.map(({id,dep})=>dep?`#${id} ${dep.title}`:`unavailable task #${id}`).join(', ')} before this work can continue.`};
 const rev=task.revisions?.at(-1);
 if(rev&&['queued','discussing','queued_implementation','implementing','reviewing'].includes(rev.status))return {owner:rev.status==='reviewing'?'Riley':task.owner,message:rev.status==='reviewing'?'Riley is checking the changes.':`The team is addressing revision ${rev.number}: ${String(rev.feedback||'').slice(0,180)}`};
 if(task.team_hold)return {owner:'Theo',message:'Theo and the team are resolving the review issue recorded below.'};
 if(task.state==='review'&&['pending','running'].includes(task.review?.status))return {owner:'Riley',message:'Riley will check the result against the requirements before it is presented.'};
 return null;
}
