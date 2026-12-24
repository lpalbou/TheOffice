// Usage statistics (0300), as the office reports them: `state.project.elapsed_seconds` (the room's time since it was
// created, without its pauses and closed periods), `state.project.usage` ({input_tokens, output_tokens, turns,
// tasks_created, tasks_solved, tasks_open, tasks_cancelled, created_by, approximate?, agents}) and each teammate's
// `agent.usage` ({input_tokens, output_tokens, turns, runs, tasks_created, tasks_solved, approximate?}).
// The room's line sits under its status card and in Room settings; a teammate's numbers in the chat header and the
// profile. Between polls the clock runs on locally while the room runs; a paused or closed room's clock stands still.
const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const count=n=>Math.max(0,Math.round(Number(n)||0));

// 999 → "999", 1234 → "1.2k", 340120 → "340k", 1234567 → "1.2M".
export function compact(value){
 const n=count(value),unit=(v,s)=>(v<9.95?v.toFixed(1).replace(/\.0$/,''):String(Math.round(v)))+s;
 if(n<1000)return String(n);
 if(n<999500)return unit(n/1e3,'k');
 if(n<999500000)return unit(n/1e6,'M');
 return unit(n/1e9,'B');
}
// Hours and minutes: 0:00, 1:05, 26:40.
export function clock(seconds){const s=count(Math.floor(Number(seconds)||0));return `${Math.floor(s/3600)}:${String(Math.floor(s%3600/60)).padStart(2,'0')}`;}
const duration=seconds=>{const s=count(seconds),h=Math.floor(s/3600),m=Math.floor(s%3600/60);return h?`${h} h ${m} min`:`${m} min`;};
const plural=(n,word)=>`${n} ${word}${n===1?'':'s'}`;

// Token figures: a lower bound (≥) when part of them comes from runs saved before 0300, which kept only their last
// model turn's usage; "not recorded" when none of those runs recorded any.
function tokenMarkup(u){
 if(u.approximate&&!count(u.input_tokens)&&!count(u.output_tokens))return '<b data-stat="tokens">not recorded</b>';
 const at=u.approximate?'≥':'';return `<b data-stat="tokens-in">${at}${compact(u.input_tokens)}</b> in · <b data-stat="tokens-out">${at}${compact(u.output_tokens)}</b> out`;
}
const APPROXIMATE='Runs made before usage statistics existed kept only their last model turn’s usage, so their tokens are a lower bound (≥).';

// The room's state for its clock: running, paused or closed.
export const roomClockState=p=>p?.closed_at?'closed':p?.paused_at?'paused':'running';

export function roomStatsTitle(p){
 const u=p?.usage||{},state=roomClockState(p);
 return [`${duration(p?.elapsed_seconds)} of room time since it was created; pauses and closed periods do not count${state==='running'?'':` (the clock stands still while the room is ${state})`}.`,
  `Tasks: ${plural(count(u.tasks_created),'task')} created on the board (by the team, by you and by the office), ${count(u.tasks_solved)} solved (done), ${count(u.tasks_open)} open${count(u.tasks_cancelled)?`, ${count(u.tasks_cancelled)} cancelled`:''}.`,
  `Tokens: ${count(u.input_tokens).toLocaleString('en')} in and ${count(u.output_tokens).toLocaleString('en')} out, every model turn of every teammate over ${plural(count(u.turns),'turn')}.`,
  u.approximate?APPROXIMATE:''].filter(Boolean).join('\n');
}
// One line: ◷ 1:24 [paused]  Tasks 46 · 1 solved · 45 open  Tokens 1.2M in · 340k out. The clock element carries
// `data-room-clock` so the ticker updates it, with its seconds in `data-seconds`.
export function roomStatsMarkup(p){
 const u=p?.usage||{},state=roomClockState(p);
 return `<span class="room-clock" data-room-clock data-state="${state}" data-seconds="${count(p?.elapsed_seconds)}"><i aria-hidden="true">◷</i><b>${clock(p?.elapsed_seconds)}</b>${state==='running'?'':`<em class="room-clock-badge">${state}</em>`}</span>`
  +`<span class="room-stat">Tasks <b data-stat="created">${count(u.tasks_created)}</b> · <b data-stat="solved">${count(u.tasks_solved)}</b> solved · <b data-stat="open">${count(u.tasks_open)}</b> open</span>`
  +`<span class="room-stat">Tokens ${tokenMarkup(u)}</span>`;
}

// Each teammate's share, for Room settings, and the tasks the customer and the office created.
export function teammateUsageTable(agents,createdBy={}){
 const rows=(agents||[]).filter(a=>a.usage).map(a=>{const u=a.usage,at=u.approximate?'≥':'';return `<tr data-agent="${escape(a.name)}"><th scope="row">${escape(a.name)}</th><td>${at}${compact(u.input_tokens)}</td><td>${at}${compact(u.output_tokens)}</td><td>${count(u.tasks_created)}</td><td>${count(u.tasks_solved)}</td></tr>`;}).join('');
 const others=[['customer','by you'],['office','by the office'],['unknown','by someone the office could not tell (before usage statistics)']].filter(([who])=>count(createdBy?.[who])).map(([who,label])=>`<b data-created-by="${who}">${count(createdBy[who])}</b> ${label}`);
 return rows?`<div class="usage-table-wrap"><table class="usage-table"><thead><tr><th scope="col">Teammate</th><th scope="col">Tokens in</th><th scope="col">Tokens out</th><th scope="col">Tasks created</th><th scope="col">Solved</th></tr></thead><tbody>${rows}</tbody></table></div>${others.length?`<p class="hint usage-others">Other tasks created: ${others.join(', ')}.</p>`:''}`:'';
}

// A teammate: the chat header's line and its tooltip, and the profile's figures.
export function agentUsageLine(u){
 if(!u)return '';
 return `<span>Tokens ${tokenMarkup(u)}</span><span>Tasks <b data-stat="created">${count(u.tasks_created)}</b> created · <b data-stat="solved">${count(u.tasks_solved)}</b> solved</span>`;
}
export function agentUsageTitle(name,u){
 if(!u)return '';
 return [`${name} in this room: ${count(u.input_tokens).toLocaleString('en')} tokens in and ${count(u.output_tokens).toLocaleString('en')} out over ${plural(count(u.turns),'model turn')} in ${plural(count(u.runs),'run')} (check-ins they answered count as their turns).`,
  `Tasks: ${count(u.tasks_created)} created by ${name}, ${count(u.tasks_solved)} of ${name}’s tasks solved (done).`,u.approximate?APPROXIMATE:''].filter(Boolean).join('\n');
}
export function agentUsageSection(name,u){
 if(!u)return '';
 const at=u.approximate?'≥':'',figure=(label,value,stat)=>`<div><dt>${label}</dt><dd data-stat="${stat}">${value}</dd></div>`;
 return `<section class="profile-usage" title="${escape(agentUsageTitle(name,u))}"><div class="section-kicker">IN THIS ROOM</div><dl>${figure('Tokens in',at+compact(u.input_tokens),'tokens-in')}${figure('Tokens out',at+compact(u.output_tokens),'tokens-out')}${figure('Tasks created',count(u.tasks_created),'created')}${figure('Tasks solved',count(u.tasks_solved),'solved')}</dl><p class="hint">${plural(count(u.runs),'run')} · ${plural(count(u.turns),'model turn')}${u.approximate?' · '+escape(APPROXIMATE):''}</p></section>`;
}

// The room's line under the status card (after the pause toggle), and the ticker for every `[data-room-clock]`.
// The office's value is the truth at each poll; between polls a running room's clock adds the time passed, and never
// steps back a few seconds for a poll that took a moment to arrive.
export function createRoomStats({getState}){
 let anchor=null;
 function current(){if(!anchor)return 0;return anchor.state==='running'?anchor.value+(performance.now()-anchor.at)/1000:anchor.value;}
 function sync(p){
  const value=count(p.elapsed_seconds),state=roomClockState(p);
  if(anchor&&anchor.id===p.id&&anchor.state===state&&anchor.reported===value)return;
  const shown=current(),same=anchor&&anchor.id===p.id&&anchor.state==='running'&&state==='running';
  anchor={id:p.id,state,reported:value,value:same&&value<shown&&shown-value<5?shown:value,at:performance.now()};
 }
 function tick(){
  const s=Math.floor(current());
  for(const el of document.querySelectorAll('[data-room-clock]')){if(el.dataset.seconds===String(s))continue;el.dataset.seconds=String(s);el.querySelector('b').textContent=clock(s);}
 }
 function render(){
  const p=getState()?.project;let line=document.getElementById('room-stats');
  if(!p?.usage){if(line)line.hidden=true;return;}
  sync(p);
  if(!line){line=document.createElement('div');line.id='room-stats';line.className='room-stats';const start=document.querySelector('.scene-footer .footer-start');if(start)start.after(line);else document.querySelector('.scene-heading')?.append(line);}
  line.hidden=false;
  const key=JSON.stringify([p.id,roomClockState(p),p.usage.tasks_created,p.usage.tasks_solved,p.usage.tasks_open,p.usage.input_tokens,p.usage.output_tokens,p.usage.approximate,Math.floor(count(p.elapsed_seconds)/60)]);
  if(line.dataset.key!==key){line.dataset.key=key;line.innerHTML=roomStatsMarkup(p);line.title=roomStatsTitle(p);}
  tick();
 }
 setInterval(tick,1000);
 return {render,tick,seconds:()=>Math.floor(current())};
}
