import {codePlaceholder} from './code-view.js';
import {markdown} from './markdown.js';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function json(value){return esc(JSON.stringify(value,null,2)).replace(/(&quot;(?:[^&]|&(?!quot;))*?&quot;)(\s*:)?|\b(true|false|null)\b|\b(-?\d+(?:\.\d+)?)\b/g,(m,str,key,bool,num)=>`<span class="${key?'syntax-key':str?'syntax-string':bool?'syntax-literal':'syntax-number'}">${m}</span>`)}
// A review request is 'REVIEW task {packet}' optionally followed by instructions: the packet is the JSON object that
// opens it (found by balanced braces outside strings); the rest is the instruction text.
export function reviewRequest(text){
 const head=/^\s*REVIEW task\s*(?=\{)/.exec(String(text??''));if(!head)return null;let depth=0,quoted=false,escaped=false;
 for(let i=head[0].length;i<text.length;i++){const c=text[i];if(quoted){if(escaped)escaped=false;else if(c==='\\')escaped=true;else if(c==='"')quoted=false;continue;}if(c==='"')quoted=true;else if(c==='{')depth++;else if(c==='}'&&--depth===0){try{const packet=JSON.parse(text.slice(head[0].length,i+1));return packet&&typeof packet==='object'?{packet,rest:text.slice(i+1).replace(/^\s*\.\s*/,'').trim()}:null}catch{return null}}}
 return null;
}
// The error a failed tool call reported, as readable text: the office's ERROR: message, a tool's `error` field or a failed
// check's summary. The code toolbar opens it in place (code-view.js), so a long request never hides why the call failed.
export function toolError(text){
 let v=text;if(typeof v==='string'){try{v=JSON.parse(v)}catch{}}
 if(typeof v==='string')return v.startsWith('ERROR:')?v.slice(6).trim():'';
 if(v&&typeof v==='object'){if(v.error)return typeof v.error==='string'?v.error:JSON.stringify(v.error,null,2);if(v.passed===false)return String(v.summary||v.message||'A check failed; the result below lists each step.');}
 return '';
}
export const failureMarker=(failed,result)=>failed?` data-code-error="${esc(toolError(result?.text)||'The call failed; its full result is below.')}"`:'';
export function renderData(value,name=''){
 if(typeof value==='string'&&value.startsWith('ERROR:'))return `<div class="review-finding failed"><b>Tool call rejected</b><p>${esc(value.slice(6).trim())}</p></div>`;
 if(typeof value==='string'&&/^data:image\/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/=\s]+$/.test(value))return `<img class="trace-media" src="${esc(value)}" alt="Image result">`;
 if(typeof value==='string'&&name==='validate_files')return value.split('\n').map(line=>`<div class="validation-line ${line.startsWith('PASS')?'passed':line.startsWith('FAIL')?'failed':''}">${esc(line)}</div>`).join('');
 if(typeof value==='string'&&name==='read_file'){const header=value.match(/^File: (.+?) \((\d+) lines?\)\n\n/);if(!header)return codePlaceholder(value,'',{raw:true});const body=value.slice(header[0].length),first=Number(body.match(/^\s*(\d+): /)?.[1]||1),count=Number(header[2]),source=body.replace(/^\s*\d+: /gm,'');
  // Show the agent's exact view: original formatting and the file's own line numbers, labelled when it is an excerpt.
  return codePlaceholder(source,header[1].split('/').pop(),{start:first,raw:true,range:first>1||/#TRUNCATION/.test(value)?`lines ${first}–${first+count-1}`:''});}
 if(value&&typeof value==='object'&&typeof value.content==='string'&&value.path)return codePlaceholder(value.content,value.path);
 if(typeof value==='string'){const review=reviewRequest(value);if(review)return renderData(review.packet)+(review.rest?`<div class="rich-text">${markdown(review.rest)}</div>`:'');}
 if(value&&typeof value==='object'&&value.title&&value.id!==undefined)return `<section class=task-card><small>TASK #${esc(value.id)} · ${esc(value.owner)} · ${esc(value.state||'')}</small><h3>${esc(value.title)}</h3>${['context','problem','solution','review_instructions'].filter(k=>value[k]).map(k=>`<details ${k==='solution'?'open':''}><summary>${esc(k.replaceAll('_',' '))}</summary><div class=rich-text>${markdown(value[k])}</div></details>`).join('')}<details><summary>Full task record</summary><pre>${json(value)}</pre></details></section>`;
 if(typeof value==='string'){try{return renderData(JSON.parse(value),name)}catch{}return `<div class="rich-text">${markdown(value)}</div>`;}
 if(value&&Array.isArray(value.steps))return `<div class="qa-summary ${value.passed?'passed':'failed'}">${value.passed?'✓ Passed checks':'! Check failed'} · ${value.steps.filter(s=>s.passed).length}/${value.steps.length} steps</div><table class="qa-table"><thead><tr><th>Result</th><th>Action</th><th>Target / expectation</th></tr></thead><tbody>${value.steps.map(s=>`<tr><td class="${s.passed?'passed':'failed'}">${s.passed?'✓':'✕'}</td><td>${esc(s.action)}</td><td>${esc(s.selector||s.name||s.key||'')}${s.value!==undefined?' → '+esc(s.value):''}${s.error?`<p class="failed">${esc(s.error)}</p>`:''}</td></tr>`).join('')}</tbody></table>${value.errors?.length?`<div class="failed">${value.errors.map(esc).join('<br>')}</div>`:''}<details><summary>Page text and test limits</summary><div class="rich-text">${markdown(value.pageText||'')}</div><p class="hint">${esc(value.limits||'')}</p></details><details><summary>Raw data</summary><pre>${json(value)}</pre></details>`;
 if(value?.verdict)return `<div class="qa-summary ${value.verdict==='pass'?'passed':'failed'}">${esc(value.verdict.replaceAll('_',' '))}</div><div class="rich-text">${markdown(value.summary||'')}</div>${(value.defects||[]).map(d=>`<div class="review-finding rich-text">${markdown(d)}</div>`).join('')}<details><summary>Full result</summary><pre>${json(value)}</pre></details>`;
 if(Array.isArray(value)&&value.every(x=>typeof x==='string'))return `<ul class="file-list">${value.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`;
 return `<pre class="formatted-json">${json(value)}</pre>`;
}
export function keyParameters(args){
 if(!args||typeof args!=='object')return '';
 const keys=['path','file','task_id','id','target','agent','owner','recipient','action','selector','url','title'];
 return keys.filter(k=>args[k]!==undefined&&['string','number','boolean'].includes(typeof args[k])).slice(0,3).map(k=>`<span class="tool-parameter"><span>${esc(k)}</span> ${esc(args[k])}</span>`).join('');
}
// The Session reads as one agent's timeline: small labels say what each entry is, never who.
const ENTRY_LABELS={request:'Request',provider_reasoning:'Reasoning',response:'Said',context_selection:'Context'};
const preview=text=>{const flat=String(text??'').replace(/\s+/g,' ').trim();return flat.length>260?flat.slice(0,260).replace(/\s+\S*$/,'')+'…':flat};
export function renderEntry(t,index=0){
 const heading=`<span class="trace-kind">${esc(ENTRY_LABELS[t.kind]||t.kind.replaceAll('_',' '))}</span><b>${esc(t.name||'')}</b><time>${esc(new Date(t.time).toLocaleTimeString())}</time>`;
 // A check-in is the manager redirecting this run; it reads as its own labelled entry, never as a tool.
 if(t.kind==='checkin')return `<article class="session-entry kind-checkin"><header><span class="trace-kind">Check-in</span><b>${esc(t.agent?'from '+t.agent:'')}</b><time>${esc(new Date(t.time).toLocaleTimeString())}</time></header><div class="rich-text">${markdown(String(t.text??''))}</div></article>`;
 if(t.kind==='incomplete_model_turn')return `<article class="session-entry kind-incomplete_model_turn"><header>${heading}</header><p class="failed">The provider returned an incomplete turn. Its tools were not executed.</p><details data-trace-key="${index}"><summary>Full provider response and request limits</summary>${renderData(t)}</details></article>`;
 if(t.kind==='rejected_tool_calls')return `<article class="session-entry kind-rejected_tool_calls"><header>${heading}</header><p class="failed">The provider returned tool calls that were not executed.</p><details data-trace-key="${index}"><summary>Full rejected tool-call record</summary>${renderData(t)}</details></article>`;
 const tool=t.kind==='tool_call'||t.kind==='tool_result',value=t.arguments??t.text??(tool?undefined:t);
 const hasDetails=t.kind==='tool_call'?!!value&&(typeof value!=='object'||Object.keys(value).length>0):value!==undefined&&value!==null&&value!=='';
 if(tool){
  const summary=`${heading}${t.kind==='tool_call'?keyParameters(t.arguments):''}`;
  return hasDetails?`<details class="session-entry session-tool kind-${esc(t.kind)}" data-trace-key="${index}"><summary>${summary}</summary><div class="tool-details">${renderData(value,t.name)}</div></details>`:`<article class="session-entry session-tool kind-${esc(t.kind)}"><header>${summary}</header></article>`;
 }
 // The request and long reasoning fold to a preview; the full text is one click away and stays open across polls.
 const text=typeof t.text==='string'?t.text:'',review=t.kind==='request'?reviewRequest(text):null;
 if((t.kind==='request'&&(text.length>260||text.split('\n').length>3))||(t.kind==='provider_reasoning'&&(text.length>420||text.split('\n').length>6)))return `<details class="session-entry kind-${esc(t.kind)} session-fold" data-trace-key="${index}"><summary><header>${heading}</header><p class="entry-preview">${esc(preview(review?`Review of #${review.packet.id} ${review.packet.title||''}. ${review.rest}`:text))}</p></summary>${review?renderData(text):`<div class="rich-text">${markdown(text)}</div>`}</details>`;
 if(t.kind==='context_selection')return `<article class="session-entry kind-context_selection"><header>${heading}</header><p class="entry-note">${esc(t.policy||t.text||'')}</p><details data-trace-key="${index}"><summary>Full context record</summary>${renderData(t)}</details></article>`;
 return `<article class="session-entry kind-${esc(t.kind)}"><header>${heading}</header>${renderData(value,t.name)}</article>`;
}
// IDs pair new traces exactly. Older traces execute tools serially, so match
// the oldest unanswered call of the same name without inventing missing calls.
export function groupTrace(trace){
 const groups=[],pending=[];
 trace.forEach((entry,index)=>{
  if(entry.kind==='tool_call'){const group={call:entry,index};groups.push(group);pending.push(group);return;}
  if(entry.kind==='tool_result'){
   const match=pending.findIndex(g=>entry.tool_call_id?g.call.tool_call_id===entry.tool_call_id&&g.call.name===entry.name:!g.call.tool_call_id&&g.call.name===entry.name);
   if(match>=0){pending.splice(match,1)[0].result=entry;return;}
   groups.push({result:entry,index});return;
  }
  groups.push({entry,index});
 });return groups;
}
export function renderTool(group,run){
 const {call,result,index}=group,t=call||result;
 let value=result?.text;
 if(typeof value==='string'){try{value=JSON.parse(value)}catch{}}
 const failed=typeof value==='string'?value.startsWith('ERROR:'):value?.passed===false||!!value?.error;
 const terminal=['completed','failed','cancelled','stopped','interrupted'].includes(run.status);
 const status=result?(failed?'Failed':'Returned'):(terminal?'No result recorded':'Running');
 const hasArgs=call?.arguments!=null&&(typeof call.arguments!=='object'||Object.keys(call.arguments).length>0);
 const summary=`<span class="trace-kind">Tool</span><b>${esc(t.name)}</b>${keyParameters(call?.arguments)}<span class="tool-status ${failed?'failed':''}">${status}</span><time>${esc(new Date(t.time).toLocaleTimeString())}</time>`;
 const body=`${hasArgs?`<section class="tool-request"${failureMarker(failed,result)}><h4>Request</h4>${renderData(call.arguments,t.name)}${call.arguments?.path&&typeof call.arguments?.content==='string'?`<details><summary>Full request parameters</summary><pre>${json(call.arguments)}</pre></details>`:''}</section>`:''}${result?`<section class="tool-result"><h4>Result</h4>${result.text==null||result.text===''?'<p class="hint">No output returned.</p>':renderData(result.text,t.name)}</section>`:''}`;
 const cls=`session-entry session-tool kind-tool_execution ${failed?'tool-failed':''}`;
 return body?`<details class="${cls}" data-trace-key="${index}"><summary>${summary}</summary><div class="tool-details">${!call?'<p class="hint">Request not present in this recorded session.</p>':''}${body}</div></details>`:`<article class="${cls}"><header>${summary}</header></article>`;
}
// A model turn is what the agent said or thought, then the tools it called; tools are indented under
// their turn and each result sits inside its call. The trace records no boundary between consecutive
// tool-only turns, so those tools stay in one block rather than inventing turns. A check-in during the run closes
// the current turn and stands between turns ({checkin}), so the turn after it is the agent's answer.
export function groupTurns(groups){
 const brief=[],turns=[];let turn=null;
 for(const g of groups){
  const kind=g.entry?.kind,model=['provider_reasoning','response','incomplete_model_turn','rejected_tool_calls'].includes(kind);
  if(kind==='checkin'&&turns.length){turns.push({checkin:g});turn=null;continue;}
  if(!turns.length&&!model&&g.entry){brief.push(g);continue;}
  if(!turn||(model&&(turn.tools.length||(kind==='provider_reasoning'&&turn.said.some(x=>x.entry?.kind==='response'))))){turn={said:[],tools:[]};turns.push(turn);}
  (g.entry&&model?turn.said:turn.tools).push(g);
 }
 return {brief,turns};
}
const turnTime=turn=>{const first=[...turn.said,...turn.tools].map(g=>(g.entry||g.call||g.result)?.time).find(Boolean);return first?`<time>${esc(new Date(first).toLocaleTimeString())}</time>`:''};
export function renderTrace(log,run){
 // Tools stay folded until opened; what the agent is doing now is the Now entry the workstation places after the trace.
 const fresh=log.dataset.run!==run.id,opened=fresh?[]:[...log.querySelectorAll('details[data-trace-key][open]')].map(el=>el.dataset.traceKey);
 const render=g=>g.entry?renderEntry(g.entry,g.index):renderTool(g,run),{brief,turns}=groupTurns(groupTrace(run.trace));
 let number=0;log.innerHTML=brief.map(render).join('')+turns.map(turn=>turn.checkin?render(turn.checkin):`<section class="session-turn"><div class="turn-head"><span class="turn-label">Turn ${++number}</span>${turnTime(turn)}</div>${turn.said.map(render).join('')}${turn.tools.length?`<div class="turn-tools">${turn.tools.map(render).join('')}</div>`:''}</section>`).join('');log.dataset.run=run.id;
 for(const key of opened){const el=log.querySelector(`details[data-trace-key="${key}"]`);if(el)el.open=true;}
}
// Perspective homography maps a real monitor's four projected corners to its DOM surface.
export function pinScreen(el,points,w=1100,h=620){
 points=points.map(p=>({x:Math.round(p.x*1000)/1000,y:Math.round(p.y*1000)/1000}));const [p0,p1,p2,p3]=points,dx1=p1.x-p2.x,dx2=p3.x-p2.x,dx3=p0.x-p1.x+p2.x-p3.x,dy1=p1.y-p2.y,dy2=p3.y-p2.y,dy3=p0.y-p1.y+p2.y-p3.y,det=dx1*dy2-dx2*dy1;
 if(Math.abs(det)<.00001){el.style.visibility='hidden';return;}el.style.visibility='visible';
 const g=(dx3*dy2-dx2*dy3)/det,k=(dx1*dy3-dx3*dy1)/det,a=p1.x-p0.x+g*p1.x,b=p3.x-p0.x+k*p3.x,d=p1.y-p0.y+g*p1.y,e=p3.y-p0.y+k*p3.y;
 el.style.transform=`matrix3d(${a/w},${d/w},0,${g/w},${b/h},${e/h},0,${k/h},0,0,1,0,${p0.x},${p0.y},0,1)`;
}
