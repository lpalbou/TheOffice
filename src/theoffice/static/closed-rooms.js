// Closed rooms. A room the owner closes leaves the office (the overview and the room list); it is listed under a
// "Closed rooms (N)" toggle, collapsed by default, each with Reopen. The project menu and the office overview both show
// the toggle; each keeps whether it is open across refreshes.
const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const closedRooms=projects=>(projects||[]).filter(p=>p.closed===true);
export function closedRoomsHTML(list,currentId,open){
 if(!list.length)return '';
 return `<details class="closed-rooms"${open?' open':''}><summary>Archived projects (${list.length})</summary><ul>${list.map(p=>`<li><span><strong>${escape(p.title)}</strong>${p.id===currentId?'<small>Viewing archived project</small>':''}</span><button type="button" data-reopen="${escape(p.id)}" aria-label="Restore ${escape(p.title)}">Restore</button></li>`).join('')}</ul></details>`;
}
// Wires a rendered list: `onToggle(open)` remembers the toggle, `reopen(id)` reopens and selects the room.
export function bindClosedRooms(root,{onToggle,reopen,handle}){
 const details=root.querySelector('.closed-rooms');details?.addEventListener('toggle',()=>onToggle(details.open));
 root.querySelectorAll('[data-reopen]').forEach(b=>b.onclick=handle(async()=>{b.disabled=true;try{await reopen(b.dataset.reopen);}finally{b.disabled=false;}}));
}
