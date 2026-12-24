// Pausing a room. A paused room parks each run before its next LLM request; the office reports the room's
// summary with `paused: true` and status "paused". The office overview's room labels, the current room's status card
// and Room settings each offer Pause or Resume, all through `POST /api/project {id, action: "pause"|"resume"}`.
const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const svg=d=>`<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="${d}" fill="currentColor"/></svg>`;
export const PAUSE_PATH='M4 3h3v10H4zm5 0h3v10H9z';
export const PAUSE_ICON=svg(PAUSE_PATH),PLAY_ICON=svg('M4.5 2.5v11l9-5.5z');
// While the office is asked to pause or resume, every button for that room shows a spinning wheel and takes no clicks;
// the icon morphs to the new state when the office confirms it (or back when it refuses).
export const SPIN_ICON='<svg class="room-spin" viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="22 13" stroke-linecap="round"/></svg>';
export const pendingRooms=new Set();
function roomButtons(id,current){return [...document.querySelectorAll(`.room-pause[data-room="${CSS.escape(id)}"]`),...(current?[document.getElementById('room-pause')].filter(Boolean):[])];}
export function markPending(id,pause,current){pendingRooms.add(id);for(const b of roomButtons(id,current)){b.disabled=true;b.dataset.pending='true';b.innerHTML=b.id==='room-pause'?`${SPIN_ICON}<span>${pause?'Pausing…':'Resuming…'}</span>`:SPIN_ICON;}}
export function clearPending(id,current){pendingRooms.delete(id);for(const b of roomButtons(id,current)){b.disabled=false;delete b.dataset.pending;b.dataset.key='';}}
// A room's summary as the office lists it; only an open room can be paused.
export const roomSummary=(state,id)=>state?.projects?.find(p=>p.id===id);
export const isPaused=p=>p?.paused===true;
export const pauseTitle=(title,paused)=>paused?`Resume ${title}: continue from saved states`:`Pause ${title}: save state before the next LLM call`;
// The words for a room's paused state, shared by the status card and Room settings.
export function pausedDetail(working){return working?`${working} teammate${working===1?' is':'s are'} saving state after the current call. No next LLM call starts until you resume.`:'Paused before the next LLM call. Resume continues from saved tasks and conversations.';}
// `toggle(id, pause)` asks the office and checks that the room's summary now says what was asked; an office that does
// not pause rooms (an older server) is reported instead of being taken for a paused room.
export function createRoomPause({api,poll,getState,toast,openModal,handle}){
 async function toggle(id,pause){
  const before=roomSummary(getState(),id);if(!before)throw Error('This room is no longer in the office.');
  const current=getState()?.project?.id===id;markPending(id,pause,current);
  try{
   await api('project',{id,action:pause?'pause':'resume'});await poll();
   const after=roomSummary(getState(),id);
   if(isPaused(after)!==pause)throw Error(`The office did not ${pause?'pause':'resume'} ${before.title}. Restart the office server so it can pause rooms.`);
   toast(pause?`${after.title} is paused: no new work starts there.`:`${after.title} is running again.`);
  }finally{clearPending(id,current);render();}
 }
 // The current room's toggle sits under its status card (hidden for a closed room); the header's status dot turns amber.
 function render(){
  const s=getState(),p=roomSummary(s,s?.project?.id),card=document.getElementById('project-activity');if(!card)return;
  let button=document.getElementById('room-pause');
  if(!button){button=document.createElement('button');button.id='room-pause';button.type='button';button.className='room-pause-toggle';card.after(button);
   button.onclick=handle(async()=>{const current=roomSummary(getState(),getState()?.project?.id);if(!current)return;button.disabled=true;try{await toggle(current.id,!isPaused(current));}finally{button.disabled=false;}});}
  document.querySelector('.project-control')?.setAttribute('data-paused',String(isPaused(p)));
  button.hidden=!p||p.closed===true;if(button.hidden)return;
  if(button.dataset.pending==='true')return;
  const paused=isPaused(p),key=String(paused)+'|'+p.title;if(button.dataset.key===key)return;button.dataset.key=key;
  button.dataset.paused=String(paused);button.title=pauseTitle(p.title,paused);
  button.innerHTML=paused?`${PLAY_ICON}<span>Resume this room</span>`:`${PAUSE_ICON}<span>Pause this room</span>`;
 }
 // Clicking the paused status card says what pausing means, with Resume.
 function explain(){
  const s=getState(),p=roomSummary(s,s?.project?.id);if(!p)return;const working=(s.agents||[]).filter(a=>a.busy).length;
  openModal(`${p.title} is paused`,`<p>${escape(pausedDetail(working))}</p><p class="hint">Pausing stops the team from starting runs in this room; the other rooms carry on.</p><div class="actions"><button class="primary" id="resume-paused-room">Resume this room</button></div>`,'THIS ROOM');
  const button=document.getElementById('resume-paused-room');button.onclick=handle(async()=>{button.disabled=true;try{await toggle(p.id,false);document.getElementById('modal').close();}finally{if(button.isConnected)button.disabled=false;}});
 }
 return {toggle,render,explain};
}
