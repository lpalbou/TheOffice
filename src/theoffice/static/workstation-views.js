// Workstation tabs besides Session, with one meaning for every agent: Inputs (what this run received), Desk (the
// role's work surface) and Ships (what this run delivers). Each section renders only what the server recorded on the
// run, its task or the project: an absent field has no section, and nothing is inferred or matched by text.
// Every file they list carries data-open-file: a click opens it inside the monitor, in the workstation's file window
// (the engineer's changed files open in the code workspace); its href is the same file on its preview site, so a
// modifier-click still opens a browser tab.
import {markdown} from './markdown.js';
import {groupTrace,renderData,reviewRequest} from './session-renderer.js';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clock=t=>{const d=new Date(t);return t&&!isNaN(d)?d.toLocaleTimeString():''};
const strings=v=>Array.isArray(v)?v.filter(x=>typeof x==='string'&&x.trim()):[];
const plural=(n,word)=>`${n} ${word}${n===1?'':'s'}`;
const IMAGE=/\.(png|jpe?g|gif|webp|svg|avif)$/i,DOCUMENT=/\.(md|markdown|txt)$/i,LIVE=['running','queued'];
// The customer's delegate is known by her name, as in the office (customer_delegate.py): a role can be reworded in a
// profile. Her desk is the customer record; a room without her has no such desk.
export const DELEGATE='Cleo';
export function deskKind(role='',name=''){if(name===DELEGATE)return 'delegate';const r=String(role).toLowerCase();return /manager|product lead/.test(r)?'manager':/architect|research/.test(r)?'architect':/designer/.test(r)?'designer':/qa|reviewer/.test(r)?'qa':'engineer';}
export const DESK_TITLES={manager:'Project board',architect:'Documents and decisions',designer:'Design studio',qa:'Quality checks',engineer:'Code workspace',delegate:'Customer record'};
// Tool calls of this run with their results (the Session's own pairing), optionally limited to some tool names.
function calls(run,names){return groupTrace(Array.isArray(run?.trace)?run.trace:[]).filter(g=>g.call&&(!names||names.includes(g.call.name)));}
const succeeded=g=>!!g.result&&!String(g.result.text??'').startsWith('ERROR:');
const callState=(g,run)=>g.result?(succeeded(g)?'done':'rejected'):LIVE.includes(run?.status)?'running':'no result recorded';
const resultText=g=>{const v=g.result?.text;return typeof v==='string'?v.replace(/^ERROR:\s*/,''):v==null?'':JSON.stringify(v)};
// Files this run wrote or edited successfully, in the order first changed.
export function changedFiles(run){return [...new Set(calls(run,['write_file','edit_file']).filter(succeeded).map(g=>g.call.arguments?.path).filter(p=>typeof p==='string'&&p))];}
const empty=text=>`<p class="ws-empty">${esc(text)}</p>`;
function card(label,meta,body,{title='',cls=''}={}){return `<section class="ws-card${cls?' '+cls:''}"><header><span class="ws-label">${esc(label)}</span>${title?`<h3>${esc(title)}</h3>`:''}${meta?`<span class="ws-meta">${esc(meta)}</span>`:''}</header>${body}</section>`;}
// Long prose is clamped with a Show more toggle (bound by the workstation); short prose is shown whole.
function prose(text,limit=600){const value=String(text??'').trim();if(!value)return '';const html=`<div class="rich-text">${markdown(value)}</div>`;return value.length>limit||value.split('\n').length>12?`<div class="ws-fold">${html}<button type="button" class="ws-fold-toggle">Show more</button></div>`:html;}
const sublabel=text=>`<h4 class="ws-sublabel">${esc(text)}</h4>`;
// A project file as a link that opens in the monitor; `entry` opens a site entry (a preview, an approved design) as
// its site. A file with no preview-site URL stays plain text. `name` is what the file window calls it, for a file of
// the customer's, which is saved under an identifier.
function fileLink(path,url,text,{entry=false,cls='',name=''}={}){return url?`<a${cls?` class="${cls}"`:''} href="${esc(url)}" target="_blank" rel="noopener noreferrer" data-open-file="${esc(path)}"${entry?' data-file-entry="1"':''}${name?` data-file-name="${esc(name)}"`:''} title="Open ${esc(name||path)} on this screen">${esc(text)}</a>`:esc(text);}
function thumbs(paths,fileURL,names={}){return `<div class="ws-thumbs">${paths.map(p=>{const url=fileURL(p),name=names[p]||p;return url?`<a class="ws-thumb" href="${esc(url)}" target="_blank" rel="noopener noreferrer" data-open-file="${esc(p)}" title="${esc(p)}"><img src="${esc(url)}" alt="${esc(name)}" loading="lazy"><span>${esc(name)}</span></a>`:`<span class="ws-thumb unavailable"><span>${esc(name)}</span></span>`}).join('')}</div>`;}
function fileList(paths,fileURL,names={},open=false){return `<ul class="ws-files">${paths.map(p=>`<li>${open?`<button type="button" class="ws-open-file" data-open-file="${esc(p)}" data-file-ide="1" title="Show in the code workspace">${esc(p)}</button>`:fileLink(p,fileURL(p),p)}${names[p]&&names[p]!==p.split('/').pop()?`<span class="ws-meta">${esc(names[p])}</span>`:''}${open&&fileURL(p)?fileLink(p,fileURL(p),'Open ↗',{cls:'ws-meta'}):''}</li>`).join('')}</ul>`;}
// Images inline as thumbnails, other files as links.
function files(paths,fileURL,names={}){const images=paths.filter(p=>IMAGE.test(p)),others=paths.filter(p=>!IMAGE.test(p));return `${images.length?thumbs(images,fileURL,names):''}${others.length?fileList(others,fileURL,names):''}`;}
const feedbackShots=t=>(t?.evidence||[]).filter(e=>e?.kind==='file'&&typeof e.path==='string'&&e.path.startsWith('feedback/')&&IMAGE.test(e.path)).map(e=>e.path);

// ── Inputs ──
export function inputsView({run,task,state,fileURL,entryURL}){
 const trace=Array.isArray(run?.trace)?run.trace:[],tasks=state?.tasks||[],request=trace.find(e=>e.kind==='request'&&String(e.text??'').trim());
 const attachments=state?.project?.attachments||[],names=Object.fromEntries(attachments.map(a=>[a.path,a.name])),attached=attachments.filter(a=>strings(run?.attachment_ids).includes(a.id)).map(a=>a.path);
 const inputs=[...new Set([...strings(task?.input_paths),...attached])],main=[],side=[];
 const review=request&&reviewRequest(request.text);
 if(request)main.push(review?card('Review request',clock(request.time),`${prose(review.rest,900)}<details class="ws-packet"><summary>Task packet as sent</summary>${renderData(review.packet)}</details>`):card('Request',clock(request.time),prose(request.text,900)));
 if(task)main.push(taskPacket(task,tasks));
 if(task&&task.feedback_for!=null){const shots=feedbackShots(task);if(shots.length)main.push(card('Customer feedback screenshots',plural(shots.length,'screenshot'),thumbs(shots,fileURL)));}
 for(const rev of [...(Array.isArray(task?.revisions)?task.revisions:[])].reverse())main.push(revisionCard(rev,tasks,fileURL));
 // What the run read before its request (0330): the PROJECT STATUS, and a conversation's task brief.
 if(request?.project_status)side.push(card('Project status','read first',`<pre class="ws-status">${esc(request.project_status.replace(/^PROJECT STATUS[^\n]*\n/,''))}</pre>`));
 if(request?.task_brief&&!task){try{const brief=JSON.parse(request.task_brief);side.push(card('Task brief','what this conversation is about',renderData(brief)));}catch{}}
 if(inputs.length)side.push(card('Input files',plural(inputs.length,'file'),files(inputs,fileURL,names)));
 if(task?.design_contract)side.push(contractCard(task.design_contract,entryURL));
 const selections=trace.filter(e=>e.kind==='context_selection');if(selections.length)side.push(card('Context selection','',selections.map(contextNote).join('')));
 if(!main.length&&!side.length)return empty('No inputs were recorded for this run.');
 return `<div class="ws-columns${side.length&&main.length?'':' single'}">${main.length?`<div>${main.join('')}</div>`:''}${side.length?`<div>${side.join('')}</div>`:''}</div>`;
}
function taskPacket(task,tasks){
 const objective=[...new Set([task.context,task.problem].filter(x=>String(x??'').trim()))],criteria=strings(task.acceptance_criteria),owned=strings(task.owned_paths),deps=Array.isArray(task.dependencies)?task.dependencies:[];
 const body=`${objective.map(x=>prose(x,700)).join('')}${criteria.length?sublabel('Acceptance criteria')+`<ul class="ws-checklist">${criteria.map(c=>`<li>${esc(c)}</li>`).join('')}</ul>`:''}${String(task.review_instructions??'').trim()?sublabel('Review instructions')+prose(task.review_instructions,500):''}${owned.length?`<p class="brief-owns"><b>Owns:</b> ${owned.map(x=>`<code>${esc(x)}</code>`).join(', ')}</p>`:''}${deps.length?sublabel('Depends on')+`<ul class="ws-plain">${deps.map(id=>{const d=tasks.find(t=>t.id===id);return `<li>${d?`<button type="button" class="ws-task-link" data-ws-task="${esc(id)}">#${esc(id)} ${esc(d.title)}</button> <span class="ws-meta">${esc(d.customer_status?.label||d.state)}</span>`:`Task #${esc(id)} is unavailable`}</li>`}).join('')}</ul>`:''}`;
 return card('Task',[task.owner,task.customer_status?.label||task.state,task.deliverable_type].filter(Boolean).join(' · '),body,{title:`#${task.id} ${task.title}`,cls:'ws-task'});
}
function revisionCard(rev,tasks,fileURL){
 const sources=[...new Set([rev.feedback_task_id,...(Array.isArray(rev.feedback_items)?rev.feedback_items:[]).map(i=>i?.feedback_task_id)].filter(x=>x!=null))];
 const shots=[...new Set(sources.flatMap(id=>feedbackShots(tasks.find(t=>t.id===id))))],talk=(Array.isArray(rev.discussion)?rev.discussion:[]).filter(d=>String(d?.text??'').trim());
 const body=`${prose(rev.feedback,600)}${shots.length?thumbs(shots,fileURL):''}${talk.length?sublabel('Discussion')+`<div class="ws-discussion">${talk.map(d=>`<div><b>${esc(d.agent)}</b><div class="rich-text">${markdown(d.text)}</div></div>`).join('')}</div>`:''}`;
 return card('Revision '+(rev.number??''),[rev.author?'from '+rev.author:'',rev.status,clock(rev.created)].filter(Boolean).join(' · '),body);
}
function contractCard(c,entryURL){const url=c.preview?entryURL(c.preview):'';return card('Approved design',[`from task #${c.task_id}`,c.version!=null?`version ${c.version}`:''].filter(Boolean).join(' · '),`${c.reconstructed_from_current_files?'<p class="ws-meta">Reconstructed from the current files.</p>':''}${prose(c.requirements,500)}<p class="ws-links">${url?fileLink(c.preview,url,'Open the approved design ↗',{entry:true}):''}<code>${esc(c.preview||'')}</code></p>`);}
function contextNote(e){const facts=Object.entries(e).filter(([k,v])=>!['kind','time','policy','text'].includes(k)&&['string','number','boolean'].includes(typeof v));return `<div class="ws-context-note">${e.policy||e.text?`<p>${esc(e.policy||e.text)}</p>`:''}${facts.length?`<dl class="ws-facts">${facts.map(([k,v])=>`<dt>${esc(k.replaceAll('_',' '))}</dt><dd>${esc(v)}</dd>`).join('')}</dl>`:''}</div>`;}

// ── Desk ──
const stepValue=v=>typeof v==='string'?v:JSON.stringify(v);
function stepTarget(s){const what=[s.role&&s.name?`${s.role} “${s.name}”`:s.name,s.selector,s.key,s.expression,s.ms!=null?s.ms+' ms':'',s.width&&s.height?`${s.width}×${s.height}`:''].filter(x=>x!=null&&x!=='').join(' ');return what+(s.value!==undefined?' → '+stepValue(s.value):s.expected!==undefined?' = '+stepValue(s.expected):'');}
function checkCard({kind,r,n,time},qaImage){
 const ok=!!r?.passed;let meta,body;
 if(kind==='browser'){const steps=Array.isArray(r?.steps)?r.steps:[],shot=r?.screenshot?qaImage(r.screenshot):'';
  meta=[r?.target&&r.target!=='implementation'?String(r.target).replaceAll('_',' '):'',`${steps.filter(s=>s.passed).length}/${plural(steps.length,'step')}`,clock(time)];
  body=`<div class="qa-check-body"><div>${steps.length?`<table class="qa-steps"><tbody>${steps.map(s=>`<tr class="${s.passed?'ok':'bad'}"><td>${s.passed?'✓':'✕'}</td><td><code>${esc(s.action)}</code></td><td>${esc(stepTarget(s))}${s.error?`<div class="qa-error">${esc(s.error)}</div>`:''}</td></tr>`).join('')}</tbody></table>`:''}${(r?.errors||[]).length?`<ul class="qa-errors">${r.errors.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}</div>${shot?`<button type="button" class="qa-shot" data-lightbox="${esc(shot)}" title="Open full size"><img src="${esc(shot)}" alt="Page after browser check ${n}" loading="lazy"></button>`:''}</div>`;}
 else{meta=[r?.error?'could not run':r?.timed_out?`stopped after ${r.timeout_s} s`:`exit ${r?.exit_code}`,r?.duration_s!=null?`${r.duration_s} s`:'',clock(time)];
  body=`${r?.command?`<code class="program-command">${esc(r.command)}</code>`:''}${r?.expected_output?`<p class="ws-meta">Expected output: <code>${esc(r.expected_output)}</code></p>`:''}${r?.stdout?`<pre class="qa-output">${esc(r.stdout)}</pre>`:''}${r?.stderr?`<details class="qa-more"><summary>Messages</summary><pre class="qa-output">${esc(r.stderr)}</pre></details>`:''}${r?.error?`<p class="qa-error">${esc(r.error)}</p>`:''}`;}
 return `<article class="qa-check ${ok?'ok':'bad'}"><header><span class="qa-mark">${ok?'✓':'✕'}</span><b>${kind==='browser'?'Browser check':'Program check'} ${n}</b><span class="ws-meta">${esc(meta.filter(Boolean).join(' · '))}</span></header>${body}</article>`;
}
function verdictView(v){
 const verdict=String(v.verdict||v.status||''),pass=verdict==='pass',defects=strings(v.defects),gaps=strings(v.coverage_gaps),limits=strings(v.limits);
 return `<div class="qa-verdict ${pass?'passed':'failed'}">${esc(verdict.replaceAll('_',' '))}</div>${prose(v.summary||v.text,700)}${defects.length?sublabel('Defects')+defects.map(d=>`<div class="review-finding rich-text">${markdown(d)}</div>`).join(''):''}${gaps.length?sublabel('Coverage gaps')+`<ul class="ws-plain">${gaps.map(g=>`<li>${esc(g)}</li>`).join('')}</ul>`:''}${limits.length?sublabel('Not observable by the team')+`<ul class="ws-plain">${limits.map(g=>`<li>${esc(g)}</li>`).join('')}</ul>`:''}${String(v.design_comparison??'').trim()?sublabel('Design comparison')+prose(v.design_comparison,500):''}`;
}
export function qaDesk({run,task,qaImage}){
 const live=LIVE.includes(run?.status),times=name=>calls(run,[name]).filter(succeeded).map(g=>g.result.time);
 const bt=times('browser_test'),pt=times('run_program');
 // A check's time is its tool result's: each successful call appended exactly one report, in order.
 const checks=[...(run?.browser_checks||[]).map((r,i)=>({kind:'browser',r,n:i+1,time:bt[i]})),...(run?.program_checks||[]).map((r,i)=>({kind:'program',r,n:i+1,time:pt[i]}))];
 if(checks.every(c=>c.time))checks.sort((a,b)=>String(a.time).localeCompare(String(b.time)));
 const running=live?calls(run,['browser_test','run_program']).filter(g=>!g.result):[],passed=checks.filter(c=>c.r?.passed).length,criteria=strings(task?.acceptance_criteria);
 const list=running.map(g=>`<article class="qa-check running"><header><span class="qa-mark">●</span><b>${g.call.name==='browser_test'?'Browser check':'Program check'} running</b><span class="ws-meta">${esc(clock(g.call.time))}</span></header><progress aria-label="Check running"></progress></article>`).join('')+[...checks].reverse().map(c=>checkCard(c,qaImage)).join('');
 const frame=run?.browser_view?`<section class="ws-card qa-frame-card"><header><span class="ws-label" id="qa-frame-status"></span></header><button type="button" class="qa-frame-open" title="Open full size"><img id="qa-frame" alt="Captured frame from the actual QA browser"></button></section>`:'';
 const verdict=run?.verdict?card('Verdict','',verdictView(run.verdict)):card('Verdict','',empty(live?'No verdict submitted yet.':'No verdict was recorded in this run.'));
 return `<div class="ws-desk-head"><h3>${task?esc(`#${task.id} ${task.title}`):'Quality checks'}</h3><span class="ws-meta">${esc([plural(checks.length,'check'),checks.length?`${passed} passed`:'',checks.length-passed?`${checks.length-passed} failed`:''].filter(Boolean).join(' · '))}</span></div><div class="qa-board"><div class="qa-checks">${list||empty('No checks have run in this run yet.')}</div><div class="qa-side">${frame}${criteria.length?card('Acceptance criteria',criteria.length===1?'1 criterion':criteria.length+' criteria',`<ul class="ws-checklist">${criteria.map(c=>`<li>${esc(c)}</li>`).join('')}</ul>`):''}${verdict}</div></div>`;
}
export function designDesk({run,task,state,files,filesError,filesLoading,fileURL,entryURL,frame}){
 // The desk shows what this designer made: the files under design/ plus every visual her task recorded, wherever it lives
 // (the same source as the designs wall), so a sheet saved under assets/ is on her desk too.
 const changed=new Set(changedFiles(run)),under=(files||[]).filter(f=>typeof f.path==='string'&&f.path.startsWith('design/'));
 const recorded=((state?.designs||[]).find(d=>task&&d.task_id===task.id)?.files||[]).filter(f=>typeof f.path==='string'&&!f.path.startsWith('design/')).map(f=>({path:f.path}));
 const design=[...under,...recorded];
 const tile=f=>{const url=fileURL(f.path),ext=f.path.split('.').pop().toLowerCase(),name=f.path.startsWith('design/')?f.path.slice('design/'.length):f.path,mark=changed.has(f.path);
  const open=`data-open-file="${esc(f.path)}" title="Open ${esc(f.path)} on this screen"`;
  const view=!url?`<div class="ws-tile-file">${esc(ext)}</div>`:IMAGE.test(f.path)?`<button type="button" class="ws-tile-view" ${open}><img src="${esc(url)}" alt="${esc(f.path)}" loading="lazy"></button>`:/\.html?$/i.test(f.path)?`<div class="ws-tile-view ws-tile-page" ${open}><iframe title="${esc(f.path)}" ${frame} src="${esc(url)}" loading="lazy" tabindex="-1"></iframe></div>`:`<div class="ws-tile-file" ${open}>${esc(ext)}</div>`;
  return `<figure class="ws-tile${mark?' changed':''}">${view}<figcaption><span title="${esc(f.path)}">${esc(name)}</span>${mark?'<i>changed in this run</i>':''}${url?fileLink(f.path,url,'Open ↗'):''}</figcaption></figure>`;};
 const c=task?.design_contract,contractURL=c?.preview?entryURL(c.preview):'';
 const contract=c?card('Approved design contract',[`from task #${c.task_id}`,c.version!=null?`version ${c.version}`:''].filter(Boolean).join(' · '),`${prose(c.requirements,500)}${contractURL?`<iframe class="ws-contract-frame" title="Approved design" ${frame} src="${esc(contractURL)}"></iframe><p class="ws-links">${fileLink(c.preview,contractURL,'Open the approved design ↗',{entry:true})}</p>`:`<p class="ws-links"><code>${esc(c.preview||'')}</code></p>`}`):'';
 const listing=filesError?empty('The file list could not be loaded: '+filesError):design.length?`<div class="ws-tiles">${design.map(tile).join('')}</div>`:empty(filesLoading?'Loading the project files…':'No design files yet: this designer has not written under design/ or recorded a visual on this task.');
 return `<div class="ws-desk-head"><h3>Design artifacts</h3><span class="ws-meta">${esc(plural(under.length,'file'))} under design/${recorded.length?` · ${esc(plural(recorded.length,'visual'))} elsewhere`:''}${changed.size?` · ${[...changed].filter(p=>design.some(f=>f.path===p)).length} changed in this run`:''}</span></div>${listing}${contract}`;
}
// The check-ins this teammate gave, across every run of the room: the office lists the newest in the light state
// (`checkins_given`, newest first, with `checkins_given_total`; 0350), so no view reads every run's trace.
function checkinsGiven(state,agent){const a=(state?.agents||[]).find(x=>x.name===agent),shown=Array.isArray(a?.checkins_given)?a.checkins_given:[];return {shown,total:Math.max(shown.length,a?.checkins_given_total??0)};}
function checkinsCard(state,agent){const {shown,total}=checkinsGiven(state,agent);if(!shown.length)return '';return card('Check-ins given',total>shown.length?`latest ${shown.length} of ${total}`:plural(total,'check-in'),`<ul class="ws-entries">${shown.map(e=>{const t=state.tasks?.find(x=>x.id===e.task_id);return `<li><header><b>→ ${esc(e.to)}</b>${t?`<span>#${esc(t.id)} ${esc(t.title)}</span>`:''}<span class="ws-meta">${esc([e.decision,clock(e.time)].filter(Boolean).join(' · '))}</span></header>${String(e.text??'').trim()?`<div class="rich-text">${markdown(e.text)}</div>`:''}</li>`}).join('')}</ul>`);}
const ARG_LABELS={action:'Action',rationale:'Rationale',instructions:'Instructions',replacement:'Replacement',question:'Question',message:'Message',context:'Context',reason:'Reason'};
function callCard(g,run,title){const args=g.call.arguments&&typeof g.call.arguments==='object'?g.call.arguments:{},fields=Object.entries(args).filter(([k,v])=>ARG_LABELS[k]&&k!=='action'&&String(v??'').trim());
 return `<li class="ws-call ${callState(g,run).replaceAll(' ','-')}"><header><b>${esc(title)}</b><span class="ws-meta">${esc([callState(g,run),clock(g.call.time)].join(' · '))}</span></header>${fields.map(([k,v])=>`<div class="ws-field"><span>${esc(ARG_LABELS[k])}</span><div class="rich-text">${markdown(String(v))}</div></div>`).join('')}${g.result?`<p class="ws-result">${esc(resultText(g))}</p>`:''}</li>`;}
export function architectDesk({run,state,agent,fileURL}){
 const changed=changedFiles(run),docs=changed.filter(p=>DOCUMENT.test(p)),other=changed.filter(p=>!DOCUMENT.test(p)),decisions=calls(run,['resolve_review','resolve_stall']);
 const parts=docs.map(p=>`<article class="ws-card ws-doc" data-doc-path="${esc(p)}"><header><span class="ws-label">Document</span><h3>${esc(p)}</h3>${fileURL(p)?fileLink(p,fileURL(p),'Open ↗',{cls:'ws-meta'}):''}</header><div class="rich-text ws-doc-body"><p class="ws-meta">Loading the document…</p></div></article>`);
 if(decisions.length)parts.push(card('Decisions',plural(decisions.length,'decision'),`<ul class="ws-entries">${decisions.map(g=>callCard(g,run,`${g.call.name==='resolve_review'?'QA escalation':'Stalled work'} · ${g.call.arguments?.action||'no action'}`)).join('')}</ul>`));
 if(other.length)parts.push(card('Other files changed',plural(other.length,'file'),fileList(other,fileURL)));
 const given=checkinsCard(state,agent);if(given)parts.push(given);
 return parts.join('')||empty('No documents or decisions were recorded in this run.');
}
const COLUMN_LABELS={backlog:'Backlog',todo:'To do',ongoing:'Ongoing',review:'Review',done:'Done',cancelled:'Cancelled'};
const HANDOFFS={consult_specialist:'Consulted',send_dm:'Message',go_talk_to:'Talked to',create_replacement:'Replacement task',resolve_stall:'Stalled work'};
export function managerDesk({run,state,agent,colors,blocked}){
 const columns=(state.columns||[]).filter(c=>c!=='cancelled'),tasks=state.tasks||[];
 const board=`<div class="ws-board">${columns.map(c=>{const list=tasks.filter(t=>t.state===c),shown=list.slice(-6).reverse();return `<div class="ws-col"><h4>${esc(COLUMN_LABELS[c]||c)}<span>${list.length}</span></h4>${shown.map(t=>`<button type="button" class="ws-board-task" data-ws-task="${esc(t.id)}"><span>#${esc(t.id)} ${esc(t.title)}</span><i style="--owner:${esc(colors[t.owner]||'#8da09c')}">${esc(t.owner)}</i></button>`).join('')}${list.length>shown.length?`<small>+${list.length-shown.length} more</small>`:''}</div>`}).join('')}</div>`;
 const open=(state.project?.customer_questions||[]).filter(q=>q&&!q.answer);
 const questions=open.length?card('Open customer questions',plural(open.length,'question'),`<ul class="ws-entries">${open.map(q=>`<li><div class="rich-text">${markdown(q.question)}</div>${strings(q.choices).length?`<p class="ws-choices">${strings(q.choices).map(x=>`<span>${esc(x)}</span>`).join('')}</p>`:''}<span class="ws-meta">${esc(clock(q.created))}</span></li>`).join('')}</ul>`):'';
 const handoffs=calls(run,Object.keys(HANDOFFS)),moves=handoffs.length?card('Handoffs in this run',plural(handoffs.length,'handoff'),`<ul class="ws-entries">${handoffs.map(g=>callCard(g,run,`${HANDOFFS[g.call.name]}${g.call.arguments?.recipient||g.call.arguments?.agent?' · '+(g.call.arguments.recipient||g.call.arguments.agent):''}`)).join('')}</ul>`):'';
 const notice=blocked?'<button type="button" class="monitor-blocker" data-team-issue><b>Team recovery</b><span>The team is handling a problem. Nothing is needed from you.</span><strong>What happened ↗</strong></button>':'';
 const panels=[questions+checkinsCard(state,agent),moves].filter(Boolean);
 return `${notice}<div class="ws-desk-head"><h3>Board</h3><span class="ws-meta">${esc(plural(tasks.length,'task'))}</span></div>${board}${panels.length?`<div class="ws-columns${panels.length<2?' single':''}">${panels.map(x=>`<div>${x}</div>`).join('')}</div>`:''}`;
}
// The customer record: the desk of the customer's delegate. It shows what passed between the customer and her, from
// the room's own records, the same whichever run is selected: her questions with the customer's answers
// (project.customer_questions marked `delegate`), the files the customer gave (project.attachments), what she recorded
// of their wishes (project.intent) and her verdicts, newest first.
const stamp=t=>{const d=new Date(t);if(!t||isNaN(d))return '';const time=d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});return d.toDateString()===new Date().toDateString()?time:`${d.toLocaleDateString([],{day:'numeric',month:'short'})}, ${time}`;};
const fileSize=n=>!Number.isFinite(n)?'':n<1024?`${n} B`:n<1048576?`${Math.ceil(n/1024)} KB`:`${(n/1048576).toFixed(1)} MB`;
const FILE_KINDS={'image/png':'PNG image','image/jpeg':'JPEG image','image/webp':'WebP image','application/pdf':'PDF document','text/plain':'Text file','text/markdown':'Markdown document','application/vnd.openxmlformats-officedocument.wordprocessingml.document':'Word document'};
const ON_SCREEN=/\.(pdf|md|markdown|txt)$/i;   // besides pictures, what the file window shows
const givenName=a=>String(a.name||a.path),givenMeta=a=>[fileSize(a.size),FILE_KINDS[a.type]||a.type].filter(Boolean).join(' · ');
// An answer sent with files carries a line the office wrote, "Attachments in shared dossier: dossier/<id>.<ext> (name), …"
// (server.py). The files it names show under the answer, and the line is left out of the answer's text.
const DOSSIER_LINE='Attachments in shared dossier: ';
function answerParts(answer,attachments){
 const lines=String(answer??'').split('\n'),at=lines.findIndex(l=>l.startsWith(DOSSIER_LINE)),given=at<0?[]:attachments.filter(a=>lines[at].includes(a.path+' ('));
 return {text:(given.length?lines.filter((_,i)=>i!==at):lines).join('\n').trim(),given};
}
function questionsCard(questions,attachments,fileURL){
 const item=(q,i)=>{const {text,given}=answerParts(q.answer,attachments),choices=strings(q.choices);
  const reply=q.answer?`<div class="cr-answer"><header><span class="ws-label">The customer answered</span><span class="ws-meta">${esc(stamp(q.answered))}</span></header>${prose(text,700)}${given.length?`<p class="cr-with">With ${esc(plural(given.length,'file'))}: ${given.map(a=>fileLink(a.path,fileURL(a.path),givenName(a),{name:givenName(a)})).join(', ')}</p>`:''}</div>`
   :`<div class="cr-answer waiting"><span>No reply yet. You can still answer.</span><button type="button" class="primary" data-answer-question="${esc(q.id)}">Answer</button></div>`;
  return `<li><header><b>Question ${i+1}</b><span class="ws-meta">${esc(['asked',stamp(q.created)].filter(Boolean).join(' '))}</span></header><div class="rich-text">${markdown(String(q.question??''))}</div>${choices.length?`<p class="ws-choices">${choices.map(x=>`<span>${esc(x)}</span>`).join('')}</p>`:''}${reply}</li>`;};
 return card('Questions and answers',questions.length?`${plural(questions.length,'question')} · ${questions.filter(q=>q.answer).length} answered`:'',questions.length?`<ul class="ws-entries">${questions.map(item).join('')}</ul>`:empty('She has not asked the customer anything.'));
}
// A picture is a thumbnail that opens at full size in the file window, like every file a view lists; another file is a
// link that opens there when the window can show it, with its download from the dossier.
function givenCard(attachments,fileURL,attachmentURL){
 const images=attachments.filter(a=>IMAGE.test(a.path)),others=attachments.filter(a=>!IMAGE.test(a.path));
 const thumb=a=>{const url=fileURL(a.path),name=givenName(a),caption=`<span>${esc(name)}</span><small>${esc(givenMeta(a))}</small>`;return url?`<a class="ws-thumb" href="${esc(url)}" target="_blank" rel="noopener noreferrer" data-open-file="${esc(a.path)}" data-file-name="${esc(name)}" title="Open ${esc(name)} at full size"><img src="${esc(url)}" alt="${esc(name)}" loading="lazy">${caption}</a>`:`<span class="ws-thumb unavailable">${caption}</span>`;};
 const row=a=>{const down=attachmentURL(a.id);return `<li>${ON_SCREEN.test(a.path)?fileLink(a.path,fileURL(a.path),givenName(a),{name:givenName(a)}):esc(givenName(a))}<span class="ws-meta">${esc(givenMeta(a))}</span>${down?`<a class="ws-meta" href="${esc(down)}" download="${esc(givenName(a))}">Download ↓</a>`:''}</li>`;};
 return card('Files given by the customer',attachments.length?plural(attachments.length,'file'):'',attachments.length?`${images.length?`<div class="ws-thumbs">${images.map(thumb).join('')}</div>`:''}${others.length?`<ul class="ws-files">${others.map(row).join('')}</ul>`:''}`:empty('The customer has given no file.'),{cls:'cr-files'});
}
const points=(label,items,ordered=false)=>items.length?`${sublabel(label)}<${ordered?'ol':'ul'} class="ws-plain">${items.map(x=>`<li>${esc(x)}</li>`).join('')}</${ordered?'ol':'ul'}>`:'';
// What the customer wrote outside her questions: to her, or to the team. It is in the record word for word, newest first.
// (The record's list is read by destructuring: a task has a field of the same name that the page is not sent, and
// tests/test_light_state.py looks for reads of it by name.)
function wroteCard(intent){
 const {answers:said}=intent||{};
 const rows=(Array.isArray(said)?said:[]).filter(a=>a&&typeof a==='object'&&!a.question_id&&String(a.answer??'').trim()).reverse();
 if(!rows.length)return '';
 const to=a=>String(a.source??'').replace(/^message to /,'to ')||'to the team';
 return card('What you wrote',`${plural(rows.length,'message')} · newest first`,`<ul class="ws-entries">${rows.map(a=>`<li><header><b>${esc(to(a))}</b><span class="ws-meta">${esc(stamp(a.time))}</span></header>${prose(a.answer,700)}</li>`).join('')}</ul>`);
}
function recordCard(intent){
 if(!intent)return card('What she recorded','',empty('Nothing is recorded yet. She records what the customer wants when she reads the brief.'));
 const words=(Array.isArray(intent.words)?intent.words:[]).filter(w=>String(w?.quote??'').trim()),open=strings(intent.open_points);
 const quoted=words.length?`${sublabel('The customer’s words')}<ul class="cr-words">${words.map(w=>`<li${w.prohibition?' class="prohibition"':''}>${w.prohibition?'<span class="cr-tag stop">Must not be done</span> ':''}<span>“${esc(w.quote)}”</span>${w.source?`<span class="ws-meta">${esc(w.source)}</span>`:''}</li>`).join('')}</ul>`:'';
 const left=open.length?`<h4 class="ws-sublabel">Left open by their words <span class="cr-tag">Provisional</span></h4><ul class="ws-plain">${open.map(x=>`<li>${esc(x)}</li>`).join('')}</ul><p class="ws-meta">Provisional: not a requirement, and never a reason to hold a delivery.</p>`:'';
 return card('What she recorded',[intent.revision!=null?`revision ${intent.revision}`:'',stamp(intent.time)].filter(Boolean).join(' · '),`${quoted}${String(intent.first_minutes??'').trim()?sublabel('Their first ten minutes, if they are delighted')+prose(intent.first_minutes,700):''}${points('Conditions of success',strings(intent.conditions),true)}${points('What would disappoint them',strings(intent.disappoint))}${left}`);
}
const COURSES={'on course':['good','On course'],'off course':['bad','Off course']},ENOUGH={enough:['good','Enough'],'not yet':['wait','Not enough yet'],unknown:['','Enough: unknown']};
const verdictStage=v=>v.stage==='design'?'First design':v.round===0?'Base':Number.isFinite(v.round)?`Round ${v.round}`:'Build';
function verdictsCard(verdicts){
 const mark=([cls,text],title='')=>`<span class="cr-mark${cls?' '+cls:''}"${title?` title="${esc(title)}"`:''}>${esc(text)}</span>`;
 const item=v=>{const b=v.blocker&&typeof v.blocker==='object'?v.blocker:null,changes=strings(v.changes),relied=strings(v.quotes),design=v.stage==='design';
  const blocker=b?`<div class="cr-blocker"><span class="ws-label">Blocker</span><p>${esc(b.what)}</p>${b.quote?`<p class="ws-meta">The customer said: “${esc(b.quote)}”</p>`:''}${b.evidence?`<p class="ws-meta">She observed: ${esc(b.evidence)}</p>`:''}</div>`:'';
  return `<li><header><b>${esc(verdictStage(v))}</b>${mark(COURSES[v.course]||['',String(v.course??'')])}${mark(ENOUGH[v.enough]||['',String(v.enough??'')],design?'Nothing is built yet at the first design.':'')}<span class="ws-meta">${esc(stamp(v.time))}</span></header>${blocker}${String(v.observed??'').trim()?sublabel('What she observed')+prose(v.observed,420):''}${relied.length?`${sublabel('The customer’s words she relies on')}<ul class="cr-words">${relied.map(x=>`<li><span>“${esc(x)}”</span></li>`).join('')}</ul>`:''}${changes.length?points('Her changes, the most important first',changes,true):sublabel('Her changes')+'<p class="ws-meta">She asks for no change.</p>'}${points('Keep',strings(v.keep))}${points('She did not observe',strings(v.unknown))}</li>`;};
 return card('Her verdicts',verdicts.length?`${plural(verdicts.length,'verdict')} · newest first`:'',verdicts.length?`<ul class="ws-entries cr-verdicts">${verdicts.map(item).join('')}</ul>`:empty('No verdict yet. She gives one on the first design and after every check of the build.'));
}
export function delegateDesk({state,agent,fileURL,attachmentURL}){
 const project=state?.project||{},intent=project.intent&&typeof project.intent==='object'?project.intent:null,list=v=>Array.isArray(v)?v:[];
 const questions=list(project.customer_questions).filter(q=>q?.delegate),attachments=list(project.attachments).filter(a=>typeof a?.path==='string'&&a.path),verdicts=list(intent?.verdicts).filter(v=>v&&typeof v==='object').reverse();
 const head=meta=>`<div class="ws-desk-head"><h3>${esc(DESK_TITLES.delegate)}</h3><span class="ws-meta">${esc(meta)}</span></div>`;
 if(!intent&&!questions.length&&!attachments.length)return head('nothing recorded yet')+empty(`${agent||DELEGATE} has no record in this room yet. Her questions to the customer, their answers, the files they give and her verdicts show here.`);
 return `${head([plural(questions.length,'question'),plural(attachments.length,'file'),plural(verdicts.length,'verdict')].join(' · '))}<div class="ws-columns cr-columns"><div>${questionsCard(questions,attachments,fileURL)}${wroteCard(intent)}${recordCard(intent)}</div><div>${givenCard(attachments,fileURL,attachmentURL)}${verdictsCard(verdicts)}</div></div>`;
}

// ── Ships ──
export function shipsView(ctx){const html=ctx.kind==='qa'?qaShips(ctx):ctx.kind==='manager'?managerShips(ctx):ctx.kind==='architect'?architectShips(ctx):buildShips(ctx);return html||empty('Nothing shipped in this run yet.');}
function buildShips({kind,run,task,latest,fileURL,previewURL,frame,programPanel}){
 const parts=[],published=calls(run,['publish_preview','publish_program']).filter(succeeded),changed=changedFiles(run);
 // The live task's preview and program are what this agent ships only on its latest run of the task; an earlier
 // run lists what it published, and never shows the current files as if they were its own.
 if(latest&&task?.preview){let url='';try{url=previewURL(task)}catch{}parts.push(`<section class="ws-card ws-ship-preview"><header><span class="ws-label">${kind==='designer'?'Published presentation':'Published preview'}</span><h3>${esc(task.preview)}</h3>${url?fileLink(task.preview,url,'Open ↗',{entry:true,cls:'ws-meta'}):''}</header>${url?`<iframe title="Published preview" ${frame} src="${esc(url)}"></iframe>`:empty('The preview site is unavailable.')}</section>`);}
 if(latest&&task?.program)parts.push(card('Published program','',programPanel(task.program,task.id)));
 if(!latest&&published.length)parts.push(card('Published in this run',plural(published.length,'publication'),`<ul class="ws-files">${published.map(g=>`<li>${g.call.name==='publish_preview'?'Preview':'Program'} <code>${esc(g.call.arguments?.entry||g.call.arguments?.command||'')}</code><span class="ws-meta">${esc(clock(g.result.time))}</span></li>`).join('')}</ul><p class="ws-meta">This is an earlier run; the task now shows a later version.</p>`));
 if(changed.length)parts.push(card('Files changed in this run',plural(changed.length,'file'),kind==='designer'?files(changed,fileURL):fileList(changed,fileURL,{},true)));
 return parts.join('');
}
function evidenceItem(e,qaImage){let r;try{r=typeof e.result==='string'?JSON.parse(e.result):e.result}catch{}const ok=!!r?.passed,shot=r?.screenshot?qaImage(r.screenshot):'';const what=e.kind==='browser'?`Browser check · ${(r?.steps||[]).filter(s=>s.passed).length}/${plural((r?.steps||[]).length,'step')}`:`Program check · ${r?.timed_out?'timed out':'exit '+r?.exit_code}`;return `<li class="${ok?'ok':'bad'}"><span class="qa-mark">${ok?'✓':'✕'}</span><span>${esc(what)}</span><span class="ws-meta">${esc(clock(e.time))}</span>${shot?`<button type="button" class="qa-shot small" data-lightbox="${esc(shot)}" title="Open full size"><img src="${esc(shot)}" alt="Evidence screenshot" loading="lazy"></button>`:''}</li>`;}
function qaShips({run,task,latest,qaImage}){
 const v=run?.verdict||(latest&&task?.review&&(task.review.verdict||task.review.summary)?task.review:null),evidence=(task?.evidence||[]).filter(e=>e?.run_id&&e.run_id===run?.id&&['browser','program'].includes(e.kind));
 return `${v?card(run?.verdict?'Review verdict':'Task review',task?`#${task.id} ${task.title}`:'',verdictView(v)):''}${evidence.length?card('Evidence',plural(evidence.length,'check'),`<ul class="qa-evidence">${evidence.map(e=>evidenceItem(e,qaImage)).join('')}</ul>`):''}`;
}
function managerShips({run}){
 const ok=names=>calls(run,names).filter(succeeded),created=ok(['create_task']),asked=ok(['ask_customer']),delegated=ok(['delegate_feedback']);
 return `${created.length?card('Tasks created',plural(created.length,'task'),`<ul class="ws-entries">${created.map(g=>`<li><header><b>${esc(g.call.arguments?.title||'')}</b>${g.call.arguments?.owner?`<span>→ ${esc(g.call.arguments.owner)}</span>`:''}<span class="ws-meta">${esc(clock(g.result.time))}</span></header><p class="ws-result">${esc(resultText(g))}</p></li>`).join('')}</ul>`):''}${asked.length?card('Customer questions asked',plural(asked.length,'question'),`<ul class="ws-entries">${asked.map(g=>`<li><div class="rich-text">${markdown(String(g.call.arguments?.question||''))}</div>${strings(g.call.arguments?.choices).length?`<p class="ws-choices">${strings(g.call.arguments.choices).map(x=>`<span>${esc(x)}</span>`).join('')}</p>`:''}<span class="ws-meta">${esc(clock(g.result.time))}</span></li>`).join('')}</ul>`):''}${delegated.length?card('Feedback delegated',plural(delegated.length,'delegation'),`<ul class="ws-entries">${delegated.map(g=>`<li><div class="rich-text">${markdown(String(g.call.arguments?.instructions||''))}</div><p class="ws-result">${esc(resultText(g))}</p></li>`).join('')}</ul>`):''}`;
}
function architectShips({run,fileURL}){const changed=changedFiles(run),docs=changed.filter(p=>DOCUMENT.test(p)),other=changed.filter(p=>!DOCUMENT.test(p));return `${docs.length?card('Documents produced',plural(docs.length,'document'),fileList(docs,fileURL)):''}${other.length?card('Other files changed',plural(other.length,'file'),fileList(other,fileURL)):''}`;}
