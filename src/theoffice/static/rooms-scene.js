import {createAgentAvatar,poseAgent} from './agent-motion.js';
import * as THREE from 'three';
import {clock} from './usage-stats.js';
import {themeName} from './room-themes.js';
import {closedRooms,closedRoomsHTML,bindClosedRooms} from './closed-rooms.js';
import {PAUSE_PATH,PAUSE_ICON,PLAY_ICON,SPIN_ICON,pauseTitle} from './room-pause.js';
export function roomPosition(slot){return new THREE.Vector3((slot%3)*30,Math.floor(slot/9)*12,Math.floor((slot%9)/3)*-24||0)}
// Inactive rooms have their own materials and live, read-only team snapshots. Each is shown in its own theme:
// `themes.paint(material, slot, name)` paints its copy of the room's shared materials and `themes.decor(name)` builds
// its decor ({group, dispose}), rebuilt when the room's theme changes. `r.theme` is the theme a room is shown in.
// A closed room has left the office: it has no place in the grid (unless it is the room being viewed) and the overview
// lists it under Closed rooms, with `closed.reopen(id)`.
// Every open room's label carries a pause button: `pauseRoom(id, pause)` pauses (true) or resumes (false) that room.
// In the overview a click on a room, the one being viewed included, enters it. `entering(id)` marks the room being entered
// (its strip shows a spinning wheel until `entering(null)`; 0350).
export function createRoomsScene({scene,world,themes,projectWorld,selectRoom,pauseRoom,camera,canvas,activeRoom,isInteractive,blockers=()=>[],closed:closedActions}){
 const rooms=new Map(),slots=new Map();let template=null,overview=false,hovered=null,activeId=null,entering=null,lastSync=null,visibleFloor=null,activeFloor=null,lastFrame=performance.now();
 const stored=Number(localStorage.getItem('office-room-opacity'));let opacity=Number.isFinite(stored)&&stored>=10&&stored<=100?stored:35;
 const control=document.createElement('label');control.className='room-opacity-control';control.innerHTML='<span>Other rooms</span><input type="range" min="10" max="100" step="5" aria-label="Other rooms opacity"><output></output>';world.append(control);const slider=control.querySelector('input'),output=control.querySelector('output');slider.value=opacity;output.value=opacity+'%';
 const roomTooltip=document.createElement('div');roomTooltip.className='room-hover-name';roomTooltip.setAttribute('role','tooltip');roomTooltip.hidden=true;world.append(roomTooltip);
 const originals=new WeakMap();function applyOpacity(r,value){r.g.traverse(o=>{if(!o.material)return;for(const m of Array.isArray(o.material)?o.material:[o.material]){let base=originals.get(m);if(!base){base={opacity:m.opacity,transparent:m.transparent,depthWrite:m.depthWrite};originals.set(m,base)}const transparent=base.transparent||value<1;if(m.transparent!==transparent){m.transparent=transparent;m.needsUpdate=true}m.opacity=base.opacity*value;m.depthWrite=value<1?false:base.depthWrite;}});}
 const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');let opacityFrame=0;
 function advance(r,now){const t=Math.min(1,Math.max(0,(now-r.opacityStarted)/500)),ease=t*t*(3-2*t);r.currentOpacity=r.opacityStart+(r.opacityTarget-r.opacityStart)*ease;return t<1;}
 function animateOpacity(now){opacityFrame=0;let moving=false;for(const r of rooms.values())if(r.g.visible&&r.opacityStarted!==undefined){moving=advance(r,now)||moving;applyOpacity(r,r.currentOpacity)}if(moving)opacityFrame=requestAnimationFrame(animateOpacity);}
 function updateOpacity(){const now=performance.now();let moving=false;for(const [id,r] of rooms)if(r.g.visible){const target=overview||id===hovered?1:opacity/100;if(r.currentOpacity===undefined){r.currentOpacity=target;r.opacityTarget=target;}else if(r.opacityTarget!==target){if(r.opacityStarted!==undefined)advance(r,now);r.opacityStart=r.currentOpacity;r.opacityTarget=target;r.opacityStarted=now;}if(reducedMotion.matches){r.currentOpacity=target;r.opacityTarget=target;r.opacityStarted=undefined;}else if(r.opacityStarted!==undefined&&r.currentOpacity!==r.opacityTarget)moving=true;applyOpacity(r,r.currentOpacity)}if(moving&&!opacityFrame)opacityFrame=requestAnimationFrame(animateOpacity);}
 reducedMotion.addEventListener('change',updateOpacity);
 slider.addEventListener('input',()=>{opacity=Number(slider.value);output.value=opacity+'%';localStorage.setItem('office-room-opacity',String(opacity));updateOpacity()});
 const ray=new THREE.Raycaster(),pointer=new THREE.Vector2(),activePointers=new Set();let down=null;
 function roomAt(e){if(!isInteractive())return null;const rect=canvas.getBoundingClientRect();pointer.set((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1);ray.setFromCamera(pointer,camera);scene.updateMatrixWorld(true);const candidates=[...(activeRoom.visible?[activeRoom]:[]),...[...rooms.values()].filter(r=>r.g.visible).map(r=>r.g)],hit=ray.intersectObjects([...blockers(),...candidates],true)[0];if(!hit)return null;for(const [id,r] of rooms){let o=hit.object;while(o&&o!==r.g)o=o.parent;if(o===r.g&&r.g.visible)return id}if(overview&&activeId){let o=hit.object;while(o&&o!==activeRoom)o=o.parent;if(o===activeRoom)return activeId}return null;}
 let hoverTimer=null,hoverNext=null,hoverPoint={x:0,y:0};canvas.addEventListener('pointermove',e=>{hoverPoint={x:e.clientX,y:e.clientY};if(e.pointerType==='touch')return;const next=roomAt(e);if(next===hovered&&!hoverTimer)return;if(next===hoverNext&&hoverTimer)return;clearTimeout(hoverTimer);hoverTimer=null;hoverNext=null;if(hovered!==null){hovered=null;updateOpacity()}if(next===null)return;hoverNext=next;hoverTimer=setTimeout(()=>{hoverTimer=null;hoverNext=null;hovered=next;updateOpacity()},250)});canvas.addEventListener('pointerleave',()=>{clearTimeout(hoverTimer);hoverTimer=null;hoverNext=null;hovered=null;updateOpacity()});
 canvas.addEventListener('pointerdown',e=>{activePointers.add(e.pointerId);if(activePointers.size!==1||e.button!==0||!e.isPrimary){down=null;return}down={pointerId:e.pointerId,x:e.clientX,y:e.clientY,id:roomAt(e)}},true);
 canvas.addEventListener('pointerup',e=>{const start=down;activePointers.delete(e.pointerId);down=null;if(!start||start.pointerId!==e.pointerId||e.button!==0||activePointers.size||!start.id||Math.hypot(e.clientX-start.x,e.clientY-start.y)>6)return;const id=roomAt(e);if(id===start.id){e.officeRoomSelection=true;selectRoom(id)}},true);
 canvas.addEventListener('pointercancel',e=>{activePointers.delete(e.pointerId);down=null},true);canvas.addEventListener('lostpointercapture',e=>{activePointers.delete(e.pointerId);if(down?.pointerId===e.pointerId)down=null},true);window.addEventListener('blur',()=>{activePointers.clear();down=null});
 // The office (the overview of every room) comes first in the dock, before the room itself.
 let overviewButton=document.createElement('button');overviewButton.id='rooms-overview';overviewButton.textContent='▦ Office';overviewButton.title='The office: every room at a glance';overviewButton.setAttribute('aria-pressed','false');document.querySelector('.view-tools').prepend(overviewButton);
 const closedPanel=document.createElement('div');closedPanel.className='office-closed';closedPanel.hidden=true;world.append(closedPanel);let closedKey='',closedOpen=false,closedCount=0;
 function renderClosed(projects,active){const list=closedRooms(projects),key=JSON.stringify([list.map(p=>[p.id,p.title]),active]);closedCount=list.length;closedPanel.hidden=!overview||!closedCount;if(key===closedKey)return;closedKey=key;
  closedPanel.innerHTML=closedRoomsHTML(list,active,closedOpen);bindClosedRooms(closedPanel,{handle:closedActions.handle,onToggle:open=>{closedOpen=open;},reopen:closedActions.reopen});}
 const material=color=>new THREE.MeshStandardMaterial({color,roughness:.8});
 function makeRoom(id){const g=new THREE.Group();scene.add(g);const wall=material('#bcc7ba'),floor=material('#b0b2a1'),wood=material('#c2a887'),trim=material('#6e7767');const add=(w,h,d,x,y,z,m)=>{const mesh=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);mesh.position.set(x,y,z);mesh.receiveShadow=true;g.add(mesh);return mesh};add(22.8,.5,16.8,0,-.35,0,trim);add(22.3,.12,16.3,0,-.02,0,floor);add(22.4,5,.25,0,2.45,-8.05,wall);add(.24,1.1,16.3,-11.1,.55,0,wall);add(.24,.55,16.3,11.1,.23,0,wall);add(13.2,3.7,.16,.3,2.7,-7.72,material('#304b46'));for(const x of [-5,0,5])for(const z of [-3,3]){add(2,.12,1.2,x,.9,z,wood);add(.13,.9,.13,x-.8,.45,z-.45,trim);add(.13,.9,.13,x+.8,.45,z+.45,trim);add(.8,.55,.08,x,1.3,z,material('#213a40'));}
 const label=document.createElement('button');label.className='room-label';label.style.cssText='position:absolute;transform:translate(-50%,-100%);pointer-events:auto;white-space:nowrap;background:#1b292df2;border:1px solid #b9d6a366;border-radius:8px;padding:8px 12px;z-index:4;box-shadow:0 4px 15px #0005';label.onclick=()=>selectRoom(id);label.addEventListener('pointerenter',()=>{hovered=id;updateOpacity()});label.addEventListener('pointerleave',()=>{hovered=null;updateOpacity()});label.addEventListener('focus',()=>{hovered=id;updateOpacity()});label.addEventListener('blur',()=>{hovered=null;updateOpacity()});document.getElementById('labels').append(label);
 const pause=document.createElement('button');pause.type='button';pause.className='room-pause';pause.dataset.room=id;pause.hidden=true;pause.onclick=e=>{e.stopPropagation();const r=rooms.get(id);if(r)pauseRoom(id,!r.paused)};for(const [type,value] of [['pointerenter',id],['pointerleave',null],['focus',id],['blur',null]])pause.addEventListener(type,()=>{hovered=value;updateOpacity()});document.getElementById('labels').append(pause);
 return {id,g,placeholder:{wall,floor,wood,trim},label,pause,paused:false,pausable:false,agents:new Map(),theme:null,decor:null};}
 function setTemplate(source,excluded,materials){if(template)return;template=new THREE.Group();for(const child of source.children){if(excluded.has(child))continue;const clone=child.clone(true);const originals=[];child.traverse(o=>originals.push(o));let index=0;clone.traverse(o=>{const original=originals[index++];o.userData={};if(o.material){o.material=o.material.clone();if(o.material.map)o.material.map=o.material.map.clone();for(const [name,mat] of Object.entries(materials))if(original.material===mat)o.userData.themeMaterial=name;}});template.add(clone)}for(const r of rooms.values())installTemplate(r);}
 function installTemplate(r){for(const child of [...r.g.children])if(![...r.agents.values()].includes(child)){r.g.remove(child);child.traverse(o=>{o.geometry?.dispose();o.material?.dispose()})}const copy=template.clone(true);copy.traverse(o=>{if(o.material)o.material=o.material.clone()});r.g.add(copy);r.template=copy;r.decor=null;r.theme=null;r.lightMode=null;}
 // Shows room `r` in theme `name`: its materials painted and its decor built (once the room has the template's furniture).
 function showTheme(r,name){if(r.theme===name)return;r.lightMode=null;if(r.lightOriginals)r.g.traverse(o=>{for(const m of (Array.isArray(o.material)?o.material:[o.material]).filter(Boolean)){const original=r.lightOriginals.get(m);if(original?.color)m.color.copy(original.color);if(original?.glow!=null)m.emissiveIntensity=original.glow;}});r.lightOriginals=new WeakMap();r.theme=name;for(const [slot,m] of Object.entries(r.placeholder))themes.paint(m,slot,name);r.template?.traverse(o=>{if(o.userData.themeMaterial)themes.paint(o.material,o.userData.themeMaterial,name)});
  r.decor?.dispose();r.decor=null;if(r.template){r.decor=themes.decor(name);r.g.add(r.decor.group);}}
 function sync(all,scenes,active,fallbackAgents=[]){lastSync=[all,scenes,active,fallbackAgents];renderClosed(all,active);const projects=all.filter(p=>!p.closed),live=new Set(projects.map(p=>p.id));activeId=active;activeFloor=all.find(p=>p.id===active)?.floor_id||'floor-1';if(!visibleFloor||!overview)visibleFloor=activeFloor;for(const [id,r] of rooms)if(!live.has(id)){scene.remove(r.g);r.label.remove();r.pause.remove();for(const child of r.g.children)child.traverse(o=>{if(child!==r.template)o.geometry?.dispose();if(o.material)o.material.dispose()});rooms.delete(id);slots.delete(id)}
 const ordered=[...projects].sort((a,b)=>String(a.created||'').localeCompare(String(b.created||''))||a.id.localeCompare(b.id));for(const p of ordered)if(Number.isInteger(p.office_slot))slots.set(p.id,p.office_slot);else if(!slots.has(p.id))slots.set(p.id,slots.size);const snapshots=new Map((scenes||[]).map(s=>[s.id,s]));for(const p of ordered){let r=rooms.get(p.id);if(!r){r=makeRoom(p.id);rooms.set(p.id,r);if(template)installTemplate(r)}r.floorId=p.floor_id||'floor-1';r.g.position.copy(roomPosition(slots.get(p.id)));r.g.visible=p.id!==active&&r.floorId===visibleFloor;r.label.hidden=r.floorId!==visibleFloor||(p.id===active&&!overview);r.pause.hidden=r.label.hidden||p.status==='closed';const snapshot=snapshots.get(p.id)||p;r.power=snapshot.power||{};const working=(snapshot.agents||[]).filter(a=>a.busy).length;{const busy=Array.isArray(snapshot.agents)?working:(Array.isArray(p.working)?p.working.length:0),attention=Number(p.attention)||0,status=p.status||'',paused=p.paused===true&&status!=='closed';
  const icon=(d,cls)=>`<svg class="room-icon ${cls||''}" viewBox="0 0 16 16" width="13" height="13" aria-hidden="true"><path d="${d}" fill="currentColor"/></svg>`;
  const WORK='M8 1.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5Zm-4 7h8l1 2v1H3v-1l1-2Zm-1.5 4h11v2h-11z',CHECK='M6.5 11.3 3.2 8l1.2-1.2 2.1 2.1 5.1-5.1L12.8 5z',WRENCH='M10.6 1.6a3.5 3.5 0 0 0-3.4 4.4L1.6 11.6l2.8 2.8 5.6-5.6a3.5 3.5 0 0 0 4.4-3.4l-2.2 2.2-1.7-.5-.5-1.7z',PAUSE=PAUSE_PATH,LOCK='M5 7V5a3 3 0 0 1 6 0v2h1.5v7.5h-9V7zm1.6 0h2.8V5a1.4 1.4 0 0 0-2.8 0z',PLAN='M2 3h12v2H2zm0 4h8v2H2zm0 4h10v2H2z',HAND='M6 1.5h1.5v6h.8V2.5h1.5v5h.8V3.5h1.5v6.3c0 2.6-1.9 4.7-4.3 4.7-1.4 0-2.7-.7-3.4-1.9L2.2 9.4l1.3-.8L5 10.5V4h1z';
  const state=status==='closed'?icon(LOCK)+'closed':paused?icon(PAUSE,'paused')+(busy?'paused · '+busy+' finishing':'paused'):busy?icon(WORK,'working')+busy+' working':status==='delivered'?icon(CHECK,'done')+'delivered':status==='on hold'?icon(WRENCH,'issue')+'handling a problem':status==='waiting for customer'?'':status==='planning'?icon(PLAN)+'planning':status==='new'?'not started':'between runs';
  const line=entering===p.id?`<span class="room-entering">${SPIN_ICON}Entering…</span>`:[state,attention?'<b class="room-attention">'+icon(HAND,'hand')+attention+' for you</b>':''].filter(Boolean).join(' · ');
  const elapsed=clock(p.elapsed_seconds),clockIcon='<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="M8 4v4l3 2"/></svg>';
  const key=p.title+'|'+line+'|'+busy+'|'+elapsed+'|'+r.power.dark;
  if(r.label.dataset.key!==key){
   r.label.dataset.key=key;r.label.innerHTML='<span class="room-title" aria-hidden="true"></span><small class="room-line" aria-hidden="true"></small><span class="room-metrics"></span>';
   r.label.querySelector('.room-title').textContent=p.title;r.label.querySelector('.room-line').innerHTML=line;
   const metrics=r.label.querySelector('.room-metrics');metrics.id='room-metrics-'+p.id;
   metrics.innerHTML='<span class="room-workers" title="Agents currently working">'+(entering===p.id?SPIN_ICON:icon(WORK,'working'))+'<b>'+busy+'</b></span><span class="room-time" title="Room time (hours:minutes), excluding pauses and closed periods">'+clockIcon+'<b>'+elapsed+'</b></span>'+(attention?'<span class="room-attention" title="'+attention+' pending for you">'+icon(HAND,'hand')+'<b>'+attention+'</b></span>':'');
   if(r.power.dark)metrics.insertAdjacentHTML('beforeend','<span class=room-power-issue title="'+(r.power.kind==='brownout'?'Inferencer context too small':'Inferencer unavailable')+' — check backup power" aria-label="Inferencer issue">ϟ</span>');
   metrics.setAttribute('aria-label',busy+' agents working; '+elapsed+' room time; '+attention+' pending for you');
   r.label.setAttribute('aria-describedby',metrics.id);r.label.classList.toggle('needs-you',attention>0);
  }
  r.title=p.title;r.address=p.room_number;r.label.classList.toggle('inferencer-down',!!r.power.dark);
  r.paused=paused;r.pausable=status!=='closed';r.label.classList.toggle('pausable',r.pausable);r.label.classList.toggle('paused',paused);
  if(r.pause.dataset.pending!=='true'&&r.pause.dataset.key!==paused+'|'+p.title){r.pause.dataset.key=paused+'|'+p.title;r.pause.dataset.paused=String(paused);r.pause.setAttribute('aria-pressed',String(paused));r.pause.innerHTML=paused?PLAY_ICON:PAUSE_ICON;r.pause.title=pauseTitle(p.title,paused);r.pause.setAttribute('aria-label',(paused?'Resume ':'Pause ')+p.title);}}r.label.setAttribute('aria-label','Enter project '+p.title);showTheme(r,themeName(snapshot.theme||p.theme));const agents=snapshot.agents||fallbackAgents.map(a=>({...a,x:a.home?.[0]??0,z:a.home?.[1]??0,busy:false,state:'idle'})),ids=new Set(agents.map(a=>a.name));for(const [name,person] of r.agents)if(!ids.has(name)){r.g.remove(person);r.agents.delete(name)}for(const a of agents){let person=r.agents.get(a.name);if(!person){person=createAgentAvatar(a);person.position.set(a.x||0,0,a.z||0);r.g.add(person);r.agents.set(a.name,person)}person.userData.snapshot={...a,home:a.home||[a.x||0,a.z||0]};person.userData.attention=a.name==='Theo'&&p.attention>0;person.userData.target=new THREE.Vector3(a.x||0,0,a.z||0);person.children[0].material.color.set(a.color||'#92ac9a');person.children[0].material.emissive.set(a.busy?'#24492d':'#000000');}}
 overviewButton.hidden=!all.length;control.hidden=ordered.length<2;updateOpacity();return slots.get(active)??0;}
 function lighting(r){
  const mode=r.power?.dark?(r.power.kind==='brownout'?'brownout':'outage'):r.paused?'paused':'lit';if(r.lightMode===mode)return;r.lightMode=mode;
  r.lightOriginals??=new WeakMap();
  r.g.traverse(o=>{for(const m of (Array.isArray(o.material)?o.material:[o.material]).filter(Boolean)){
   let original=r.lightOriginals.get(m);if(!original){original={color:m.color?.clone(),glow:m.emissiveIntensity};r.lightOriginals.set(m,original)}
   if((m.isMeshBasicMaterial||m.isSpriteMaterial)&&m.color)m.color.copy(original.color).multiplyScalar(mode==='lit'?1:mode==='brownout'?.45:.2);
   if(original.glow!=null)m.emissiveIntensity=original.glow*(mode==='lit'?1:mode==='brownout'?.45:.16);
  }});
 }
 function frame(mode){
  const now=performance.now(),dt=Math.min(.1,(now-lastFrame)/1000);lastFrame=now;
  roomTooltip.hidden=true;for(const r of rooms.values())lighting(r);
  const bounds=world.getBoundingClientRect(),scaleX=bounds.width/world.clientWidth,scaleY=bounds.height/world.clientHeight;
  const placed=[],candidates=[];
  for(const selector of ['.view-tools','.scene-footer','.room-opacity-control','.office-navigation','.office-closed',...(!overview?['.scene-heading']:[])]){
   const element=world.querySelector(selector);
   if(!element||element.hidden)continue;
   const b=element.getBoundingClientRect();
   if(b.width&&b.height)placed.push({left:(b.left-bounds.left)/scaleX,right:(b.right-bounds.left)/scaleX,top:(b.top-bounds.top)/scaleY,bottom:(b.bottom-bounds.top)/scaleY});
  }
  for(const r of rooms.values()){
   if(r.g.visible)for(const person of r.agents.values()){
    const a=person.userData.snapshot;if(!a)continue;
    const target=person.userData.target;if(!r.power?.dark){person.position.x=THREE.MathUtils.damp(person.position.x,target.x,12,dt);person.position.z=THREE.MathUtils.damp(person.position.z,target.z,12,dt);}
    const resting=!a.target&&Math.hypot(person.position.x-a.home[0],person.position.z-a.home[1])<.22;
    const heading=resting&&a.station?(a.station[1]<0?Math.PI:0):(a.heading||0);
    person.rotation.y+=Math.atan2(Math.sin(heading-person.rotation.y),Math.cos(heading-person.rotation.y))*Math.min(1,dt*8);
    poseAgent({g:person,data:a},{walking:!r.power?.dark&&a.state==='walking',now,dt,reduced:reducedMotion.matches,dark:!!r.power?.dark,attention:person.userData.attention});
   }
   r.pause.hidden=true;
   if(r.floorId!==visibleFloor||(!r.g.visible&&!overview)||mode!=='office'){r.label.hidden=true;continue}
   const p=projectWorld(r.g.position.clone().add(new THREE.Vector3(0,5.8,-7)));
   r.label.hidden=!p.visible||(!overview&&(p.x<0||p.x>world.clientWidth||p.y<0||p.y>world.clientHeight));
   if(r.label.hidden)continue;
   candidates.push({r,p});
  }
  if(mode==='concourse'&&hovered&&rooms.has(hovered)){
   const r=rooms.get(hovered);roomTooltip.textContent=(r.address?'Room '+r.address+' · ':'')+r.title;roomTooltip.hidden=false;
   roomTooltip.style.left=Math.max(4,Math.min(world.clientWidth-roomTooltip.offsetWidth-4,(hoverPoint.x-bounds.left)/scaleX+12))+'px';
   roomTooltip.style.top=Math.max(4,Math.min(world.clientHeight-roomTooltip.offsetHeight-4,(hoverPoint.y-bounds.top)/scaleY+14))+'px';
  }
  // Keep each strip near its room in the closest free space, clear of controls and other strips.
  candidates.sort((a,b)=>a.p.y-b.p.y||a.p.x-b.p.x);
  for(const {r,p} of candidates){
   const w=r.label.offsetWidth,h=r.label.offsetHeight;
   const preferredLeft=Math.max(4,Math.min(world.clientWidth-w-4,p.x-w/2));
   const preferredTop=Math.max(4,Math.min(world.clientHeight-h-4,p.y-h));
   const free=(x,y)=>x>=4&&x+w<=world.clientWidth-4&&y>=4&&y+h<=world.clientHeight-4&&!placed.some(b=>x<b.right+6&&x+w+6>b.left&&y<b.bottom+6&&y+h+6>b.top);
   const xs=[preferredLeft,4,world.clientWidth-w-4,...placed.flatMap(b=>[b.left-w-6,b.right+6])];
   const ys=[preferredTop,4,world.clientHeight-h-4,...placed.flatMap(b=>[b.top-h-6,b.bottom+6])];
   let left=preferredLeft,top=preferredTop,best=Infinity;
   for(const x of xs)for(const y of ys){
    const distance=2*(x-preferredLeft)**2+(y-preferredTop)**2;
    if(distance<best&&free(x,y)){best=distance;left=x;top=y;}
   }
   placed.push({left,right:left+w,top,bottom:top+h});
   r.label.style.left=(left+w/2)+'px';r.label.style.top=(top+h)+'px';
   r.pause.hidden=!r.pausable;
   if(!r.pause.hidden){r.pause.style.left=(left+w-16)+'px';r.pause.style.top=(top+h/2)+'px';}
   if(r.id===hovered){
    roomTooltip.textContent=(r.address?'Room '+r.address+' · ':'')+r.title;roomTooltip.hidden=false;
    const tw=roomTooltip.offsetWidth,th=roomTooltip.offsetHeight;
    roomTooltip.style.left=Math.max(4,Math.min(world.clientWidth-tw-4,left+w/2-tw/2))+'px';
    roomTooltip.style.top=(top>=th+10?top-th-8:top+h+8)+'px';
   }
  }
 }
 function setEntering(id){if(entering===id)return;entering=id;for(const [rid,r] of rooms){r.label.classList.toggle('entering',rid===id);r.label.setAttribute('aria-busy',String(rid===id));}if(lastSync)sync(...lastSync);}
 return {sync,frame,slots,overviewButton,rooms,setTemplate,entering:setEntering,closedPanel,setOverview(value){overview=value;world.classList.toggle('office-overview',value);overviewButton.classList.toggle('active',value);overviewButton.setAttribute('aria-pressed',String(value));closedPanel.hidden=!overview||!closedCount;if(lastSync)sync(...lastSync);},get overview(){return overview;},get floorId(){return visibleFloor;},get activeOnFloor(){return activeFloor===visibleFloor;},setFloor(id){visibleFloor=id;if(lastSync)sync(...lastSync);}};
}
