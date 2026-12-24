// What the light state leaves out (0350, light_state.py), fetched by the views that show it and kept here: a run with
// its trace (/api/run), a teammate's history (/api/history, only the entries after those already here) and older events
// (/api/events). Every read is synchronous and returns what is here now; a missing or stale record is fetched once and
// `changed()` repaints the views when it arrives. The polled state says when a record is stale: a run whose
// `trace_length` or `status` changed (a live run's trace grows with every step, so it is fetched again at the poll's
// pace while it works), a teammate whose `history_length` grew. Everything is kept per room and dropped when the viewed
// room changes.
const LIVE=['queued','running'];
export function createOfficeData({getState,changed=()=>{}}){
 let room=null,version=0;
 const runs=new Map(),histories=new Map(),feeds=new Map(),failed=new Map(),loading=new Set();
 // The viewed room: a switch drops what belonged to the previous one, and an answer for it arriving later is ignored.
 function scope(){const id=getState()?.project?.id||null;if(id!==room){room=id;runs.clear();histories.clear();feeds.clear();failed.clear();loading.clear();}return id;}
 async function load(key,path,apply,fail){
  if(loading.has(key))return;const id=scope();if(!id)return;loading.add(key);
  try{const r=await fetch(path+(path.includes('?')?'&':'?')+'project_id='+encodeURIComponent(id),{cache:'no-store'}),data=await r.json().catch(()=>({}));
   if(id!==room)return;if(!r.ok)throw Error(data.error||`The office answered ${r.status}.`);apply(data);}
  catch(e){if(id===room)fail?.(e.message||String(e));}
  finally{if(id===room){loading.delete(key);version++;changed(key);}}
 }
 // A run with its trace: the light run's fields (fresh with every poll) over the fetched record. `loaded` is false until
 // the record is here; `error` says why it could not be read. The record is fetched again when the light run's
 // `trace_length` or `status` changes, and at every new state while the run is queued or running. A trace only grows:
 // once a copy is here, the next fetch asks for the entries after it (`trace_after`); when an answer does not continue
 // the copy here, the whole run is fetched again (the copy stays shown meanwhile).
 function runFull(id){
  scope();const state=getState(),light=(state?.runs||[]).find(r=>r.id===id);if(!light)return null;
  const cached=runs.get(id),stamp=light.trace_length+'|'+light.status;
  if(!cached||cached.stamp!==stamp||(LIVE.includes(light.status)&&cached.state!==state)){
   const entry=cached||{},after=entry.whole?0:entry.record?.trace?.length||0;entry.state=state;runs.set(id,entry);
   load('run:'+id,`/api/run?id=${encodeURIComponent(id)}${after?'&after='+after:''}`,data=>{
    const previous=runs.get(id)?.record,trace=!data.trace_after?data.trace||[]:previous?.trace?.length===data.trace_after?previous.trace.concat(data.trace||[]):null;
    const revision=(previous?.revision||0)+(!data.trace_after||data.trace?.length?1:0);
    runs.set(id,trace?{stamp,state,record:{...data,trace,revision}}:{stamp:'',state:null,record:previous,whole:true});
   },error=>runs.set(id,{stamp,state,record:runs.get(id)?.record,error}));
  }
  const {record,error}=runs.get(id);
  return record?{...record,...light,trace:record.trace,loaded:true,error}:{...light,loaded:false,error};
 }
 // A teammate's history: the entries here, fetched from the first one missing whenever `history_length` grew (a copy
 // fetched after the poll may be ahead of it). The office only appends to a history: a copy as long as the light
 // state's that does not end with its last entries (`history_tail`) is fetched again whole (and shown until then). The light
 // state lists the user messages still queued; their "queued" tag follows it (the office removes it in place).
 function history(name){
  scope();const agent=(getState()?.agents||[]).find(a=>a.name===name);if(!agent)return null;
  let h=histories.get(name);if(!h){h={entries:[],loaded:false};histories.set(name,h);}
  const total=agent.history_length??0,tail=(agent.history_tail||[]).map(e=>e.id).join('\n');
  if(h.loaded&&h.entries.length===total&&tail&&h.entries.slice(-(agent.history_tail||[]).length).map(e=>e.id).join('\n')!==tail)h.whole=true;
  if(h.whole||h.entries.length<total||!h.loaded){const after=h.whole?0:h.entries.length;load('history:'+name,`/api/history?agent=${encodeURIComponent(name)}&after=${after}`,data=>{
   if(data.after===0)h.entries=data.entries||[];else if(data.after===h.entries.length)h.entries.push(...(data.entries||[]));else{h.whole=true;return;}
   h.whole=false;h.loaded=true;h.error='';h.version=(h.version||0)+1;},error=>{h.error=error;h.loaded=true;});}
  const queued=new Set(agent.queued_entries||[]);
  for(const e of h.entries)if(e.kind==='user'){if(queued.has(e.id))e.queued=true;else delete e.queued;}
  return {entries:h.entries,loaded:h.loaded&&h.entries.length>=total,total,error:h.error||'',version:h.version||0};
 }
 // A feed's events (`key` names the feed; `kinds` limits it): the light state's newest events, preceded by the pages
 // "Load earlier" fetched (olderEvents; a page that could not load is the feed's `error`). Once a page is here, the events that slide out of the light state's window stay, so the
 // feed has no hole; an office that cleared its events, or a gap wider than the window, drops the pages.
 const span=s=>{const total=Math.max(s.events_total??0,s.events.length);return {total,base:total-s.events.length};};
 const indexed=s=>{const {base}=span(s);return s.events.map((e,i)=>({...e,index:base+i}));};
 function events(key,kinds){
  scope();const s=getState();if(!s)return {list:[],more:false,loading:false};
  const wanted=e=>!kinds||kinds.includes(e.kind),light=indexed(s),{total,base}=span(s);
  let f=feeds.get(key);
  if(f&&(total<f.covered||base>f.covered)){feeds.delete(key);f=null;}
  if(!f)return {list:light.filter(wanted),more:base>0,loading:loading.has('events:'+key),since:base>0?s.events[0]?.time:null,error:failed.get(key)||''};
  for(const e of light)if(e.index>=f.covered&&wanted(e))f.list.push(e);
  f.covered=total;
  return {list:f.list,more:f.more,loading:loading.has('events:'+key),since:f.more?f.since:null,error:failed.get(key)||''};
 }
 function olderEvents(key,kinds){
  scope();const s=getState();if(!s)return;const light=indexed(s),{total,base}=span(s),f=feeds.get(key),before=f?f.start:base;
  return load('events:'+key,`/api/events?before=${before}&limit=300${kinds?'&kinds='+encodeURIComponent(kinds.join(',')):''}`,data=>{
   const current=feeds.get(key)||{list:light.filter(e=>!kinds||kinds.includes(e.kind)),covered:total};
   current.list=[...(data.events||[]),...current.list.filter(e=>e.index>=before)];current.start=data.start;current.more=!!data.more;current.since=data.start_time;
   feeds.set(key,current);failed.delete(key);
  },error=>failed.set(key,error));
 }
 return {runFull,history,events,olderEvents,get version(){return version}};
}
