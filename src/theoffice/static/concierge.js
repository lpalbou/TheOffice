import {renderChatHistory} from './chat-history.js';

const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const storageKey='office-concierge-session';
let sessionId='';
try{sessionId=sessionStorage.getItem(storageKey)||'';}catch{}
let pending=null;

export function mountConcierge(root,{api,avatar,getFloorId,getRole,enterRoom,archive}){
 const log=document.getElementById('chat-history'),status=document.getElementById('chat-activity'),form=document.getElementById('chat-form'),input=document.getElementById('chat-input'),send=form.querySelector('button.primary');
 log.innerHTML='<div id="concierge-log" role="log" aria-label="Conversation with the concierge" aria-live="polite"></div><div id="concierge-sources"></div>';
 const transcript=log.querySelector('#concierge-log'),sources=log.querySelector('#concierge-sources');
 const reset=document.getElementById('concierge-new'),stop=document.getElementById('stop-run');
 let busy=false,key='',generation=0;
 const setBusy=value=>{busy=value;send.disabled=value;input.disabled=value;reset.disabled=value;transcript.setAttribute('aria-busy',String(value));};
 function render(session){
  if(!transcript.isConnected||root.hidden)return;
  const next=JSON.stringify(session.messages);
  if(key!==next){key=next;const history=session.messages.map((m,i)=>({id:String(i),kind:m.role==='user'?'user':'agent',text:m.content,time:m.time}));renderChatHistory(transcript,{name:'Concierge',role:getRole?.()||'Reception',color:'#88a9cf',history},[],`concierge:${session.id}`,{agents:[],tasks:[],avatar,emptyHint:'Ask about your projects and rooms.'});log.scrollTop=log.scrollHeight;}
  setBusy(['queued','running'].includes(session.status));
  status.textContent=session.error||(busy?(session.cancel?'Stopping after the current model call…':session.steps?`Working · step ${session.steps} of ${session.turn_limit} · ${session.activity||'Thinking'}`:session.activity||'Queued'):'Available');
  status.classList.toggle('concierge-error',session.status==='failed');stop.hidden=!busy||!!session.cancel;
  sources.innerHTML=(session.sources||[]).length?`<details><summary>⌂ Rooms · ${session.sources.length}</summary>${session.sources.map(p=>`<div class="concierge-source"><span><b>${esc(p.title)}</b><small>${p.status==='closed'?`Archived${p.former_room_number?' · Former room '+esc(p.former_room_number):''}`:esc(p.floor_name||'')+' · Room '+esc(p.room_number||'')+' · '+esc(p.status)}</small></span><button type="button" data-concierge-room="${esc(p.id)}" title="Enter room" aria-label="Enter ${esc(p.title)}">↗</button><button type="button" data-concierge-history="${esc(p.id)}" title="History" aria-label="History of ${esc(p.title)}">◷</button></div>`).join('')}</details>`:'';
  sources.querySelectorAll('[data-concierge-room]').forEach(b=>b.onclick=()=>enterRoom(b.dataset.conciergeRoom));
  sources.querySelectorAll('[data-concierge-history]').forEach(b=>b.onclick=()=>archive(b.dataset.conciergeHistory));
 }
 async function load(sequence=generation){
  if(!transcript.isConnected||root.hidden||sequence!==generation||!sessionId)return;
  try{
   const response=await fetch('/api/concierge?session_id='+encodeURIComponent(sessionId)),session=await response.json();
   if(!transcript.isConnected||root.hidden||sequence!==generation)return;
   if(response.status===404&&session.error?.startsWith('Concierge conversation not found')){sessionId='';try{sessionStorage.removeItem(storageKey);}catch{}setBusy(false);status.textContent='Available';return;}
   if(!response.ok)throw Error(response.status===404?'Restart the office server to enable the concierge.':session.error||'The concierge is unavailable.');
   render(session);
   if(busy)setTimeout(()=>load(sequence),700);
  }catch(error){if(transcript.isConnected&&!root.hidden&&sequence===generation){setBusy(false);status.textContent=error.message;status.classList.add('concierge-error');}}
 }
 form.onsubmit=async event=>{
  event.preventDefault();const message=input.value.trim();if(!message||busy||pending)return;
  setBusy(true);status.textContent='Asking the concierge…';status.classList.remove('concierge-error');
  const requestedSession=sessionId,floorId=getFloorId?.(),question={message,...(floorId?{floor_id:floorId}:{})};
  pending=(async()=>{try{return await api('concierge',{...question,...(requestedSession?{session_id:requestedSession}:{})});}catch(error){if(requestedSession&&error.message.startsWith('Concierge conversation not found')){sessionId='';try{sessionStorage.removeItem(storageKey);}catch{}return api('concierge',question);}if(error.message==='Not found')throw Error('Restart the office server to enable the concierge.');throw error;}})();
  try{
   const session=await pending;sessionId=session.id;
   try{sessionStorage.setItem(storageKey,sessionId);}catch{}
   if(!transcript.isConnected||root.hidden)return;
   input.value='';render(session);load();
  }catch(error){if(transcript.isConnected&&!root.hidden){setBusy(false);status.textContent=error.message;status.classList.add('concierge-error');}}
  finally{pending=null;}
 };
 reset.onclick=()=>{if(busy||pending)return;generation++;sessionId='';try{sessionStorage.removeItem(storageKey);}catch{}key='';transcript.replaceChildren();sources.replaceChildren();status.textContent='';status.classList.remove('concierge-error');input.value='';input.focus();};
 stop.onclick=async()=>{if(!sessionId||!busy)return;stop.disabled=true;try{const session=await api('concierge-stop',{session_id:sessionId});if(transcript.isConnected&&!root.hidden)render(session);}catch(error){if(transcript.isConnected&&!root.hidden){status.textContent=error.message;status.classList.add('concierge-error');}}finally{stop.disabled=false;}};
 input.onkeydown=event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();form.requestSubmit();}};
 render({id:'new',messages:[],status:'idle',sources:[]});
 if(pending){setBusy(true);pending.finally(()=>load()).catch(()=>{if(transcript.isConnected&&!root.hidden)setBusy(false);});}else if(sessionId)load();
}
