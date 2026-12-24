import {renderData,failureMarker} from './session-renderer.js';
import {hydrateCode} from './code-view.js';
import {markdown} from './markdown.js';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clock=s=>s?new Date(s).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):'';
const TERMINAL=['completed','failed','cancelled','stopped','interrupted'];
const STATUS={running:'Running',returned:'Returned',failed:'Failed',missing:'No result recorded'};
// Consecutive agent turns within three minutes share one speaker header, as in the room. Long messages fold to
// FOLD_LINES; a strip of more than STRIP_ROWS+2 rows shows its last STRIP_ROWS until the reader asks for the earlier ones.
const GROUP_MS=3*60*1000,FOLD_LINES=8,STRIP_ROWS=5;

// Older saved conversations contain textual tool records. Parse their explicit
// prefixes only; never interpret agent prose as a tool invocation.
export function chatGroups(history){
 const groups=[],pending=[];let epoch=0;
 for(const [index,m] of history.entries()){
  if(m.kind==='user'){for(const g of pending)g.closed=true;pending.length=0;epoch++;}
  let call,result;
  if(m.kind==='tool'){
   if(m.tool_kind){
    const id=m.tool_call_id?`${m.run_id||epoch}:${m.tool_call_id}`:undefined;
    const t={name:m.name,time:m.time,tool_call_id:id};
    if(m.tool_kind==='tool_call')call={...t,arguments:m.arguments};
    else if(m.tool_kind==='tool_result')result={...t,text:m.result};
   }else{
    const request=m.text.match(/^Calling (\S+) · ([\s\S]*)$/),response=m.text.match(/^(\S+) → ([\s\S]*)$/);
    if(request){let args=request[2];try{args=JSON.parse(args)}catch{}call={name:request[1],arguments:args,time:m.time};}
    else if(response)result={name:response[1],text:response[2],time:m.time};
    else if(m.text.startsWith('ERROR:')&&pending.length)result={name:pending.at(-1).call.name,text:m.text,time:m.time};
   }
  }
  if(call){const g={call,index,key:m.id||String(index),runId:m.run_id};groups.push(g);pending.push(g);continue;}
  if(result){
   const i=pending.findIndex(g=>result.tool_call_id?g.call.tool_call_id===result.tool_call_id&&g.call.name===result.name:!g.call.tool_call_id&&g.call.name===result.name);
   if(i>=0)pending.splice(i,1)[0].result=result;
   else groups.push({result,index,key:m.id||String(index),runId:m.run_id});
   continue;
  }
  groups.push({message:m,index});
 }
 return groups;
}

// The conversation reads as entries: your messages, check-ins, and the agent's turns. A turn is what the agent
// said followed by the tools it called before it spoke again; tools with no text before them open a turn of their own.
export function chatBlocks(groups){
 const blocks=[];let turn=null;
 for(const g of groups){
  const m=g.message;
  if(m&&['user','checkin'].includes(m.kind)){blocks.push({kind:m.kind,message:m,key:m.id||String(g.index),time:m.time});turn=null;continue;}
  if(m){turn={kind:'agent',message:m,tools:[],key:m.id||String(g.index),time:m.time};blocks.push(turn);continue;}
  if(!turn){turn={kind:'agent',tools:[],key:'turn:'+g.key,time:(g.call||g.result).time};blocks.push(turn);}
  turn.tools.push(g);
 }
 blocks.forEach((b,i)=>{const p=blocks[i-1];b.continued=b.kind==='agent'&&p?.kind==='agent'&&Date.parse(b.time)-Date.parse(p.time)<=GROUP_MS;});
 return blocks;
}

const parse=text=>{if(typeof text!=='string')return text;try{return JSON.parse(text)}catch{return text}};
const short=(s,n=48)=>{s=String(s??'').replace(/\s+/g,' ').trim();return s.length>n?s.slice(0,n-1)+'…':s};
const plural=(n,word)=>`${n} ${word}${n===1?'':'s'}`;
// A tool call reads as a sentence: verb forms [running, done, failed or unrecorded], the subject it acted on, a
// detail dropped when calls collapse (a line range), and an outcome read from the recorded result; `failed` marks
// a check whose recorded result reports failures.
const TOOLS={
 read_file:a=>({family:'read',verbs:['Reading','Read','Read'],subject:a.path,detail:a.start_line&&a.end_line?`lines ${a.start_line}–${a.end_line}`:a.start_line>1?`from line ${a.start_line}`:''}),
 project_info:a=>({family:'read',verbs:['Reading','Read','Read'],subject:a.task_id?`task #${a.task_id}`:'project context'}),
 list_files:(a,v)=>({family:'read',verbs:['Listing','Listed','List'],subject:'project files',outcome:Array.isArray(v)?plural(v.length,'file'):''}),
 search_files:a=>({family:'search',verbs:['Searching for','Searched for','Search for'],subject:`“${short(a.pattern,40)}”`,detail:a.path?'in '+a.path:''}),
 write_file:a=>({family:'write',verbs:['Writing','Wrote','Write'],subject:a.path,detail:typeof a.content==='string'?plural(a.content.split('\n').length,'line'):''}),
 edit_file:a=>({family:'edit',verbs:['Editing','Edited','Edit'],subject:a.path}),
 validate_files:(a,v)=>{const lines=typeof v==='string'?v.split('\n'):[],passed=lines.filter(l=>l.startsWith('PASS')).length,failed=lines.filter(l=>l.startsWith('FAIL')).length;return {family:'test',verbs:['Validating','Validated','Validate'],subject:'files',outcome:failed?`${failed} failed`:passed?`${passed} passed`:'',failed:failed>0};},
 browser_test:(a,v)=>{const steps=Array.isArray(v?.steps)?v.steps:null,ok=steps?.filter(s=>s.passed).length;return {family:'test',verbs:['Running','Ran','Run'],subject:'browser test',outcome:steps?(v.passed?`${plural(steps.length,'step')} passed`:`${steps.length-ok} of ${plural(steps.length,'step')} failed`):''};},
 run_program:(a,v)=>({family:'run',verbs:['Running','Ran','Run'],subject:'program',detail:Array.isArray(a.args)&&a.args.length?short(a.args.join(' '),30):'',outcome:v&&typeof v==='object'&&'exit_code' in v?(v.timed_out?'timed out':v.exit_code==null?'did not start':`exit ${v.exit_code}`):''}),
 execute_command:a=>({family:'run',verbs:['Running','Ran','Run'],subject:short(a.command,48)}),
 publish_preview:a=>({family:'publish',verbs:['Publishing','Published','Publish'],subject:'preview',outcome:a.entry}),
 publish_program:a=>({family:'publish',verbs:['Publishing','Published','Publish'],subject:'program',outcome:short(a.command,32)}),
 finish_review:a=>({family:'test',verbs:['Submitting','Submitted','Submit'],subject:'QA verdict',outcome:a.verdict?String(a.verdict).replaceAll('_',' '):''}),
 resolve_review:a=>({family:'other',verbs:['Resolving','Resolved','Resolve'],subject:'QA escalation',outcome:a.action}),
 ask_customer:a=>({family:'other',verbs:['Asking','Asked','Ask'],subject:'the customer',outcome:short(a.question,48)}),
 create_task:a=>({family:'other',verbs:['Delegating','Delegated','Delegate'],subject:`“${short(a.title,40)}”`,detail:a.owner?'to '+a.owner:''}),
 consult_specialist:a=>({family:'other',verbs:['Consulting','Consulted','Consult'],subject:a.recipient}),
 delegate_feedback:()=>({family:'other',verbs:['Delegating','Delegated','Delegate'],subject:'customer feedback'}),
 send_dm:a=>({family:'other',verbs:['Messaging','Messaged','Message'],subject:a.recipient}),
 go_talk_to:a=>({family:'other',verbs:['Meeting','Met','Meet'],subject:a.recipient}),
 whiteboard_write:()=>({family:'other',verbs:['Writing','Wrote','Write'],subject:'a team note'}),
 resolve_stall:a=>({family:'other',verbs:['Resolving','Resolved','Resolve'],subject:'team stall',outcome:a.action}),
 create_replacement:a=>({family:'other',verbs:['Replacing','Replaced','Replace'],subject:a.dependency_id!=null?`task #${a.dependency_id}`:'a task'}),
};
export function describeTool(name,args,result){const a=args&&typeof args==='object'?args:{},v=parse(result?.text),d=TOOLS[name]?.(a,v);return d?{...d,subject:d.subject==null?'':String(d.subject)}:{family:'other',verbs:['Using','Used','Use'],subject:String(name||'tool')};}
const GLYPH={
 read:'<path d="M4 2.5h5.5L12 5v8.5H4z"/><path d="M9.5 2.5V5H12M6 8h4M6 10.5h4"/>',
 search:'<circle cx="7" cy="7" r="3.8"/><path d="m10 10 3.5 3.5"/>',
 write:'<path d="M4 2.5h5.5L12 5v8.5H4z"/><path d="M8 7v4M6 9h4"/>',
 edit:'<path d="m3 13 .8-2.9 6.9-6.9 2.1 2.1-6.9 6.9z"/><path d="m9.4 4.5 2.1 2.1"/>',
 test:'<circle cx="8" cy="8" r="5.5"/><path d="m5.6 8.1 1.7 1.7 3.2-3.4"/>',
 run:'<path d="M5 3.5v9l7-4.5z"/>',
 publish:'<path d="M9 3h4v4M13 3 7.5 8.5"/><path d="M11 9.5V13H3V5h3.5"/>',
 other:'<circle cx="8" cy="8" r="2.2"/>',
};
const glyph=family=>`<svg class="tool-glyph" viewBox="0 0 16 16" aria-hidden="true">${GLYPH[family]}</svg>`;
function toolStatus(g,run){const v=parse(g.result?.text),failed=typeof v==='string'?v.startsWith('ERROR:'):v?.passed===false||!!v?.error;return g.result?(failed?'failed':'returned'):TERMINAL.includes(run.status)?'missing':'running';}
function sentence(item,{count=1,detail=true}={}){
 const {d,status,error}=item,verb=d.verbs[status==='running'?0:status==='returned'?1:2],outcome=status==='failed'&&error?error:d.outcome;
 return `<span class="tool-verb">${esc(verb)}</span>${d.subject?` <span class="tool-subject">${esc(d.subject)}</span>`:''}${detail&&d.detail?` <span class="tool-detail">${esc(d.detail)}</span>`:''}${count>1?` <span class="tool-count">×${count}</span>`:''}${outcome?` <span class="tool-outcome">· ${esc(outcome)}</span>`:''}`;
}
// Consecutive calls of the same tool on the same subject collapse into one row ("Read index.html ×4").
function toolRows(tools,runs,agent){
 const rows=[];
 for(const g of tools){
  // A call names its run; an older one recorded without it belongs to a run long finished (the office has recorded the
  // run of every call since conversations kept tool records), so it reads as finished: the light state (0350) carries
  // no trace to match it against.
  const t=g.call||g.result,run=g.runId?runs.find(r=>r.id===g.runId):undefined;
  const d=describeTool(t.name,g.call?.arguments,g.result),recorded=toolStatus(g,run||{status:'completed'}),status=recorded==='returned'&&d.failed?'failed':recorded,value=parse(g.result?.text);
  const item={g,key:g.key,time:t.time,name:t.name,status,d,error:typeof value==='string'&&value.startsWith('ERROR:')?short(value.slice(6),70):''};
  const last=rows.at(-1);
  if(last&&last.name===item.name&&last.subject===item.d.subject)last.items.push(item);else rows.push({name:item.name,subject:item.d.subject,items:[item]});
 }
 return rows;
}
function toolSummary(item,label){return `<summary>${glyph(item.d.family)}<span class="tool-sentence">${label}</span><span class="tool-status" data-status="${item.status}" role="img" title="${STATUS[item.status]}" aria-label="${STATUS[item.status]}"></span><time>${esc(clock(item.time))}</time></summary>`;}
function toolCall(item,label,cls=''){return `<details class="tool-row tool-call${cls}" data-chat-key="${esc(item.key)}" data-family="${item.d.family}" data-status="${item.status}">${toolSummary(item,label)}<div class="tool-body"></div></details>`;}
function toolRow(row,early){
 const items=row.items,last=items.at(-1),cls=early?' early':'';
 if(items.length===1)return toolCall(last,sentence(last),cls);
 const failed=items.filter(i=>i.status==='failed').length,note=failed&&last.status!=='failed'?` <span class="tool-failures">· ${failed} failed</span>`:'';
 return `<details class="tool-row tool-group${cls}" data-chat-key="${esc('group:'+items[0].key)}" data-family="${last.d.family}" data-status="${last.status}">${toolSummary(last,sentence(last,{count:items.length,detail:false})+note)}<div class="tool-members">${items.map(i=>toolCall(i,sentence(i))).join('')}</div></details>`;
}
function toolStrip(key,tools,runs,agent,registry){
 const rows=toolRows(tools,runs,agent),hidden=rows.length>STRIP_ROWS+2?rows.length-STRIP_ROWS:0,earlier=rows.slice(0,hidden).reduce((n,r)=>n+r.items.length,0);
 for(const row of rows)for(const item of row.items)registry.set(item.key,item);
 return `<div class="tool-strip${hidden?' clamped':''}" data-chat-key="${esc('strip:'+key)}">${hidden?`<button class="tool-strip-toggle" type="button" data-earlier="${plural(earlier,'earlier tool call')}"></button>`:''}${rows.map((r,i)=>toolRow(r,i<hidden)).join('')}</div>`;
}
function toolBody(item){
 const {call,result}=item.g,name=item.name,args=call?.arguments,hasArgs=args!=null&&(typeof args!=='object'||Object.keys(args).length>0);
 const request=hasArgs?`<section class="tool-request"${failureMarker(item.status==='failed',result)}><h4>Request</h4>${renderData(args,name)}</section>`:'';
 const answer=result?`<section class="tool-result"><h4>Result</h4>${result.text==null||result.text===''?'<p class="hint">No output returned.</p>':renderData(result.text,name)}</section>`:`<p class="hint">${item.status==='running'?'Waiting for the result…':'No result was recorded.'}</p>`;
 return `${call?'':'<p class="hint">Request not present in this recorded session.</p>'}${request}${answer}`;
}
// Tool details render when opened: a long history keeps its full payloads out of the DOM until asked for.
function fillTool(el,details){const body=details.querySelector(':scope>.tool-body'),item=el._chatTools?.get(details.dataset.chatKey);if(!body||!item||body.dataset.filled)return;body.innerHTML=toolBody(item);body.dataset.filled='true';hydrateCode(body);}
function foldChat(el){
 const items=[...el.querySelectorAll('.chat-entry[data-fold]')],tall=items.map(item=>{const body=item.querySelector('.chat-text'),line=parseFloat(getComputedStyle(body).lineHeight)||19;return body.scrollHeight>line*FOLD_LINES+line/2;});
 items.forEach((item,i)=>{item.classList.toggle('foldable',tall[i]);const toggle=item.querySelector('.message-toggle');if(toggle)toggle.textContent=item.classList.contains('expanded')?'Show less ↑':'Show more ↓';});
 for(const strip of el.querySelectorAll('.tool-strip-toggle'))strip.textContent=strip.parentElement.classList.contains('clamped')?`Show ${strip.dataset.earlier} ↑`:'Hide earlier tool calls ↓';
}
function bind(el){
 el._chatBound=true;
 el.addEventListener('toggle',e=>{if(e.target.matches?.('details.tool-call')&&e.target.open)fillTool(el,e.target);},true);
 el.addEventListener('click',e=>{
  const strip=e.target.closest('.tool-strip-toggle');if(strip){const unfolded=strip.parentElement.classList.toggle('clamped')===false;strip.parentElement.classList.toggle('unfolded',unfolded);foldChat(el);return;}
  const item=e.target.closest('.chat-entry.foldable');if(!item)return;const toggle=e.target.closest('.message-toggle');
  if(!toggle&&(e.target.closest('a')||item.classList.contains('expanded')||!e.target.closest('.chat-text')))return;
  item.classList.toggle('expanded');foldChat(el);if(!item.classList.contains('expanded'))item.scrollIntoView({block:'nearest'});
 });
 // A conversation read at its end stays at its end when the panel or its messages change height.
 el.addEventListener('scroll',()=>{el._pinned=el.scrollHeight-el.scrollTop-el.clientHeight<80;},{passive:true});
 new ResizeObserver(()=>{const pinned=el._pinned!==false;foldChat(el);if(pinned)el.scrollTop=el.scrollHeight;}).observe(el);
}
// context: {agents, tasks, avatar, loading, error} from the office state; avatar is the room's avatar(name,colour) helper;
// `loading` while the history is fetched (0350, office-data.js), `error` when it could not be.
export function renderChatHistory(el,agent,runs,scope,context){
 if(!el._chatBound)bind(el);
 const same=el.dataset.scope===scope,keys=selector=>new Set(same?[...el.querySelectorAll(selector)].map(x=>x.dataset.chatKey):[]);
 const present=keys('details[data-chat-key]'),opened=keys('details[data-chat-key][open]'),expanded=keys('.chat-entry.expanded'),strips=keys('.tool-strip.unfolded');
 const colour=name=>name===agent.name?agent.color:context.agents.find(a=>a.name===name)?.color,speaker=c=>c?` style="--speaker-color:${esc(c)}"`:'';
 const registry=new Map(),blocks=chatBlocks(chatGroups(agent.history));
 const html=blocks.map(b=>{
  const m=b.message,key=esc(b.key),attachments=(m?.attachments||[]).map(file=>`<span class="attachment-chip">▱ ${esc(file.name)}</span>`).join('');
  if(b.kind==='user')return `<div class="chat-entry user" data-chat-key="${key}" data-fold><div class="meta"><span class="name">You</span><time>${esc(clock(m.time))}</time>${m.queued?'<span class="queued-tag">queued · read when the current run ends</span>':''}</div><div class="bubble"><div class="rich-text chat-text">${markdown(m.text)}</div>${attachments?`<div class="chat-attachments">${attachments}</div>`:''}<button class="message-toggle" type="button"></button></div></div>`;
  if(b.kind==='checkin'){
   const from=m.agent||agent.name,target=m.agent?'':context.tasks.find(t=>t.id===m.task_id)?.owner||runs.find(r=>r.id===m.run_id)?.agent||'',prefix=m.agent?m.agent+' (check-in): ':'',text=prefix&&m.text.startsWith(prefix)?m.text.slice(prefix.length):m.text;
   return `<div class="chat-entry checkin" data-chat-key="${key}"${speaker(colour(from))}>${context.avatar(from,esc(colour(from)||'var(--accent)'))}<div class="msg"><div class="meta"><span class="name">${esc(from)}</span><span class="checkin-label">Check-in${target&&target!==from?' → '+esc(target):''}</span><time>${esc(clock(m.time))}</time></div><div class="rich-text chat-text">${markdown(text)}</div></div></div>`;
  }
  const head=b.continued?'':`<div class="meta"><span class="name">${esc(agent.name)}</span>${agent.role?`<span class="role">${esc(agent.role)}</span>`:''}<time>${esc(clock(b.time))}</time></div>`;
  const body=!m?'':`${m.kind==='agent'?`<div class="rich-text chat-text">${markdown(m.text)}</div>`:`<div class="chat-text chat-note ${esc(m.kind)}">${esc(m.text)}</div>`}<button class="message-toggle" type="button"></button>`;
  const gutter=b.continued?`<time class="gutter-time">${esc(b.time?new Date(b.time).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',hour12:false}):'')}</time>`:context.avatar(agent.name,esc(agent.color));
  return `<div class="chat-entry agent${b.continued?' continued':''}${b.message?'':' tools-only'}" data-chat-key="${key}"${m?' data-fold':''}${speaker(agent.color)}>${gutter}<div class="msg">${head}${body}${attachments?`<div class="chat-attachments">${attachments}</div>`:''}${b.tools.length?toolStrip(b.key,b.tools,runs,agent,registry):''}</div></div>`;
 }).join('');
 el.innerHTML=html||(context.loading?`<div class="chat-empty chat-loading">${context.avatar(agent.name,esc(agent.color))}<b>Loading the conversation…</b></div>`:context.error?`<div class="chat-empty">${context.avatar(agent.name,esc(agent.color))}<b>The conversation could not be loaded.</b><span>${esc(context.error)}</span></div>`:`<div class="chat-empty">${context.avatar(agent.name,esc(agent.color))}<b>${esc(agent.name)} is ready.</b><span>${esc(context.emptyHint||'Ask a question or give a concrete task.')}</span></div>`);
 el.dataset.scope=scope;el._chatTools=registry;
 for(const entry of el.querySelectorAll('.chat-entry[data-chat-key]'))if(expanded.has(entry.dataset.chatKey))entry.classList.add('expanded');
 for(const strip of el.querySelectorAll('.tool-strip.clamped'))if(strips.has(strip.dataset.chatKey))strip.classList.replace('clamped','unfolded');
 // A row that grew into a collapsed group stays open when the call it was is open.
 for(const details of el.querySelectorAll('details[data-chat-key]')){const k=details.dataset.chatKey,grown=details.matches('.tool-group')&&!present.has(k)&&[...details.querySelectorAll('.tool-call')].some(c=>opened.has(c.dataset.chatKey));if(!opened.has(k)&&!grown)continue;details.open=true;if(details.matches('.tool-call'))fillTool(el,details);}
 for(const row of el.querySelectorAll('.tool-strip.clamped>.tool-row.early[open]'))row.parentElement.classList.replace('clamped','unfolded');
 foldChat(el);
}
