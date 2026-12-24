// Keep DOM identity and scroll intent independent from polling and scene updates.
// decorate(node,event) runs on every update, for classes that follow the event's neighbours (e.g. grouping).
// loadEarlier() (0350): the feed shows the newest events the office state carries; a "Load earlier" button above them
// asks for older ones, which arrive in the next update. update(events, projectId, {more, loading, error}) shows the
// button while older events remain, keeps each node in the events' order (older ones go above) and keeps the event
// the reader was looking at in place when older ones are inserted above it.
export function createEventFeed(feed, render, decorate, {loadEarlier}={}){
 const items=document.createElement('div');items.id=feed.id==='events'?'event-items':feed.id+'-items';
 const earlier=document.createElement('button');earlier.type='button';earlier.className='feed-earlier';earlier.hidden=true;
 feed.replaceChildren(...(loadEarlier?[earlier]:[]),items);
 let pinned=true,lastTop=0,project,initialized=false;const nodes=new Map();
 const bottom=()=>feed.scrollHeight-feed.scrollTop-feed.clientHeight<35;
 const follow=()=>{if(pinned){feed.scrollTop=feed.scrollHeight;lastTop=feed.scrollTop;}};
 feed.addEventListener('scroll',()=>{if(bottom())pinned=true;else if(feed.scrollTop<lastTop-1)pinned=false;lastTop=feed.scrollTop;});
 feed.addEventListener('wheel',e=>{if(e.deltaY<0)pinned=false;},{passive:true});
 new ResizeObserver(follow).observe(items);new ResizeObserver(follow).observe(feed);
 if(loadEarlier)earlier.onclick=()=>{pinned=false;loadEarlier();};
 // hold(): stop following the bottom, e.g. when the reader unfolds a message and should stay at its start.
 const update=(events,projectId,{more=false,loading=false,error=''}={})=>{
  if(project!==projectId){project=projectId;nodes.clear();items.replaceChildren();pinned=true;initialized=false;}
  const oldTop=feed.scrollTop,ids=new Set(events.map(e=>e.id));
  for(const [id,node] of nodes)if(!ids.has(id)){node.remove();nodes.delete(id);}
  items.querySelector('.feed-empty')?.remove();
  const anchor=items.firstElementChild,anchorTop=anchor?.offsetTop;let previous=null,above=false;
  for(const e of events){const html=render(e);let node=nodes.get(e.id);if(!node){node=document.createElement('div');node.className='feed-item '+e.kind;node.dataset.eventId=e.id;nodes.set(e.id,node);if(previous)previous.after(node);else{items.prepend(node);above=!!anchor;}if(initialized){node.classList.add('event-new');node.addEventListener('animationend',()=>node.classList.remove('event-new'),{once:true});}}if(node._content!==html){node.innerHTML=html;node._content=html;}decorate?.(node,e);previous=node;}
  if(!events.length){items.innerHTML='<div class="feed-empty">Nothing in motion. Yet.<br>Real work will leave a trail here.</div>';pinned=true;}
  earlier.hidden=!loadEarlier||!(more||error);earlier.disabled=loading;earlier.textContent=error?'Earlier events could not load · Try again':loading?'Loading earlier…':'Load earlier';
  initialized=true;if(pinned)follow();else feed.scrollTop=above&&anchor.isConnected?oldTop+anchor.offsetTop-anchorTop:oldTop;lastTop=feed.scrollTop;
 };
 update.hold=()=>{pinned=false;};
 return update;
}
