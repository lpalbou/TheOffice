// The room's power. The engine marks a room dark (state.power.dark) only while the model endpoint its agents use is
// unreachable, confirmed by a failed probe; slow replies, retries and capacity waits never do, and nothing here
// guesses. In the dark the lights fade to a faint blue-grey, every screen switches off, and the backup power unit by
// the right wall carries the only real light: an orange emergency lamp, with a readout of what is down and two ways
// out (probe the inferencer again, or pick another endpoint). When power returns the lights flicker back on.
// Low power (state.power.kind 'brownout': the server answers, but its loaded context window is too small for the team's
// requests) is the same outage at a lower level: the lights dim to about a third instead of going out, the screens dim
// and flicker instead of switching off, and the unit's readout says LOW POWER with the engine's reason.
// The readout is the one place with the two actions; the status card beside the heading is one line that frames it.
// The rig owns the room's lights: by day they are the room theme's (setTheme: sky, sun, fill, exposure and up to three
// lamps), in the dark the night rig replaces them, and the relight restores the theme's. Other rooms are drawn in
// their own theme's daylight (render passes), so an outage or a theme here never changes how another room looks.
import * as THREE from 'three';
import {ROOM_THEMES,themeName} from './room-themes.js';

export const FADE_OUT_MS=1200,FADE_IN_MS=1500;
// Night rig: what the three room lights become in the dark. Unlit surfaces (signs, post-its, prints) keep UNLIT of
// their brightness; glowing ones (windows, wall marks) GLOW of their glow; screens go fully off.
const NIGHT={sky:'#5a6b84',ground:'#151b24',ambient:.6,sun:0,fill:.3,fillColor:'#7f95bc'},UNLIT=.16,GLOW=.15;
// How far the lights stay up in low power (0 is the night rig, 1 the day).
export const LOW_POWER=.35;
// The unit stands against the low right wall, between the back plant and the sofa, facing the room.
export const UNIT={x:10.6,z:-3.25},LAMP={x:10.28,y:1.62,intensity:16,distance:8.5,color:'#ff9238'};
// A theme's daylight: what the three room lights, the exposure and the sun's direction are while the power is on.
const days=new Map();
export function themeDay(name){
 name=themeName(name);if(days.has(name))return days.get(name);const l=ROOM_THEMES[name].light;
 const day={sky:new THREE.Color(l.sky),ground:new THREE.Color(l.ground),ambient:l.ambient,sun:l.sun.intensity,sunColor:new THREE.Color(l.sun.color),sunDirection:new THREE.Vector3(...l.sun.direction),fill:l.fill.intensity,fillColor:new THREE.Color(l.fill.color),exposure:l.exposure};
 days.set(name,day);return day;
}

export function powerDark(state){return state?.power?.dark===true;}
export function lowPower(state){return powerDark(state)&&state.power.kind==='brownout';}
const listNames=list=>list.length>1?list.slice(0,-1).join(', ')+' and '+list.at(-1):list[0]||'';
const clock=(iso,seconds)=>{const d=new Date(iso);return Number.isNaN(d.getTime())?'':d.toLocaleTimeString([],seconds?{hour:'2-digit',minute:'2-digit',second:'2-digit'}:{hour:'2-digit',minute:'2-digit'});};
// "since 14:02 · last probe 14:05:12 · next probe in 25s", from the fields the engine sent; absent ones are left out.
export function powerTimes(p){
 const since=p?.since?clock(p.since):'',probed=p?.probed_at?clock(p.probed_at,true):'',next=Number(p?.next_probe_in);
 return [since&&'since '+since,probed&&'last probe '+probed,p?.next_probe_in!=null&&Number.isFinite(next)?`next probe in ${Math.max(0,Math.round(next))}s`:''].filter(Boolean).join(' · ');
}
// The relight: a fluorescent start (two short blinks) and then the fade up. t and the result are in [0, 1].
function relightCurve(t){
 if(t<.07)return .5;if(t<.13)return .04;if(t<.19)return .72;if(t<.25)return .1;
 const s=(t-.25)/.75;return .1+.9*s*s*(3-2*s);
}

export function createPower({scene,room,lights,helpers,screens,project,world,labels,dock,heading,probe,pickEndpoint,showUnit,isVisible,otherRooms,toast,reduced}){
 const {box,cylinder,sphere,mat}=helpers;
 // The day rig: the lights as the office created them, until a theme is set.
 let base={sky:lights.ambient.color.clone(),ground:lights.ambient.groundColor.clone(),ambient:lights.ambient.intensity,sun:lights.sun.intensity,sunColor:lights.sun.color.clone(),sunDirection:lights.sun.position.clone(),fill:lights.fill.intensity,fillColor:lights.fill.color.clone(),exposure:null};
 const night={sky:new THREE.Color(NIGHT.sky),ground:new THREE.Color(NIGHT.ground),fillColor:new THREE.Color(NIGHT.fillColor)};
 let paused=false,dark=false,low=false,target=1,power=null,projectId,level=1,fade=null,dimmed=false,probing=false,result=null,theme=null,lamps=[];
 // The sun follows the room, so its shadows fall in the room being looked at.
 if(!lights.sun.target.parent)scene.add(lights.sun.target);

 // The unit: a boxy floor-standing cabinet with a vent, a status LED and an emergency lamp on top, unlit by default.
 const unit=new THREE.Group();unit.position.set(UNIT.x,0,UNIT.z);room.add(unit);
 const shell=mat('#3c4846',{roughness:.62,metalness:.25}),face=mat('#2a3332',{roughness:.7}),slot=mat('#151b1b'),trim=mat('#c9a463',{roughness:.5,metalness:.35});
 box(.52,1.22,.86,0,.65,0,shell,unit);box(.54,.06,.88,0,1.27,0,mat('#2f3938',{roughness:.6}),unit);box(.56,.06,.9,0,.07,0,slot,unit);
 box(.02,1.0,.72,-.265,.66,0,face,unit);
 for(let i=0;i<7;i++)box(.025,.035,.52,-.28,.26+i*.075,.04,slot,unit);
 box(.02,.12,.26,-.28,1.02,-.18,mat('#0f1514'),unit);box(.022,.05,.3,-.28,.84,.18,trim,unit);
 const ledMat=new THREE.MeshStandardMaterial({color:'#5a3a10',emissive:'#ffab3d',emissiveIntensity:.25,roughness:.4});
 const led=sphere(.03,-.295,1.02,-.27,ledMat,unit);
 const bars=[0,1,2].map(i=>{const m=new THREE.MeshStandardMaterial({color:'#3a2c14',emissive:'#ff9a3a',emissiveIntensity:0,roughness:.5});box(.02,.05,.045,-.292,1.02,-.19+i*.06,m,unit);return m;});
 cylinder(.16,.08,-.02,1.34,0,mat('#252d2c',{roughness:.5}),unit);
 const bulbMat=new THREE.MeshStandardMaterial({color:'#7a4a22',emissive:'#ff6f12',emissiveIntensity:0,roughness:.35});
 const bulb=new THREE.Mesh(new THREE.SphereGeometry(.14,20,12,0,Math.PI*2,0,Math.PI/2),bulbMat);bulb.position.set(-.02,1.38,0);unit.add(bulb);
 for(const a of [0,Math.PI/2])box(.012,.15,.29,-.02,1.45,0,slot,unit).rotation.y=a;
 unit.traverse(o=>{o.userData.ownLight=true;o.userData.backupPower=true;});
 // The lamp lives at the scene root (not in the room) so the other rooms' renders can switch it off; see render().
 const lamp=new THREE.PointLight(LAMP.color,0,LAMP.distance,2);scene.add(lamp);
 const lampAt=new THREE.Vector3(LAMP.x,LAMP.y,UNIT.z);

 // The readout over the unit, projected like the name cards.
 const panel=document.createElement('section');panel.className='backup-panel';panel.hidden=true;panel.setAttribute('role','region');panel.setAttribute('aria-label','Backup power');
 panel.innerHTML='<h3><i class="bp-led" aria-hidden="true"></i><span class="bp-title">Backup power</span></h3><p class="bp-reason"></p><p class="bp-meta"></p><p class="bp-affected"></p><div class="bp-actions"><button type="button" class="bp-restart bp-primary">Restart the inferencer</button><button type="button" class="bp-pick">Pick another endpoint</button></div><p class="bp-result" role="status" aria-live="polite"></p>';
 labels.append(panel);
 // The status card's outage version, beside the room heading: one line that brings the backup unit into view.
 const card=document.createElement('div');card.id='power-status';card.className='power-status';card.hidden=true;card.setAttribute('role','alert');
 card.innerHTML='<button type="button" class="ps-open"><span class="activity-indicator" aria-hidden="true"></span><b class="ps-title"></b></button>';
 card.querySelector('.ps-open').onclick=()=>showUnit();
 heading.append(card);
 // The dock entry: pulsing amber while dark, hidden otherwise.
 const entry=document.createElement('button');entry.id='power-view';entry.type='button';entry.hidden=true;entry.title='Backup power: the AI inferencers are unavailable';entry.textContent='↯ Power';
 dock.querySelector('#home-view').after(entry);
 panel.querySelector('.bp-restart').onclick=restart;panel.querySelector('.bp-pick').onclick=()=>pickEndpoint();for(const root of [panel,card])root.addEventListener('pointerdown',e=>e.stopPropagation());
 entry.onclick=()=>showUnit();
 const text=(el,value)=>{if(el.textContent!==value)el.textContent=value;};

 async function restart(){
  if(probing||!dark)return;probing=true;result=null;paint();
  try{const r=await probe();
   if(typeof r?.dark!=='boolean')throw Error('The office did not say whether the inferencer answered the probe.');
   result=r.dark?{tone:'dark',text:r.reason&&r.reason!==power?.reason?`Still no power. ${r.reason}`:'Still no power: the inferencer did not answer the probe, for the reason above.'}:{tone:'ok',text:'The inferencer answered. The lights are coming back.'};
   if(!r.dark)toast('The AI inferencer is back. Power restored.');
  }catch(e){result={tone:'error',text:e.message};}
  probing=false;paint();
 }
 function paint(){
  const p=power||{},reason=String(p.reason||''),times=powerTimes(p),affected=Array.isArray(p.affected)?p.affected.filter(Boolean):[];
  text(panel.querySelector('.bp-reason'),reason);text(panel.querySelector('.bp-meta'),times);
  text(panel.querySelector('.bp-affected'),affected.length?`Waiting for the inferencer: ${listNames(affected)}`:'');
  text(panel.querySelector('.bp-title'),low?'Low power':'Backup power');
  text(card.querySelector('.ps-title'),low?'Low power: the inferencer’s context window is too small · see the backup unit':'No power: the AI inferencers are unavailable · see the backup unit');
  const b=panel.querySelector('.bp-restart'),out=panel.querySelector('.bp-result');b.disabled=probing;text(b,probing?'Probing…':'Restart the inferencer');text(out,probing?'Probing the inferencer…':result?.text||'');out.dataset.tone=probing?'busy':result?.tone||'';
  card.hidden=!dark;entry.hidden=!dark;entry.title=low?'Low power: the inferencer’s context window is too small':'Backup power: the AI inferencers are unavailable';world.classList.toggle('power-dark',dark);world.classList.toggle('power-low',low);
 }

 function sync(state){
  const next=powerDark(state),pid=state?.project?.id;paused=!!state?.project?.paused_at;const nextTarget=next?(lowPower(state)?LOW_POWER:0):paused ? .06 : 1;power=state?.power||null;
  if(pid!==projectId){projectId=pid;dark=next;fade=null;level=target=nextTarget;result=null;}
  else if(nextTarget!==target){if(next&&!dark)result=null;fade={from:level,to:nextTarget,start:performance.now(),relight:nextTarget===1&&dark};target=nextTarget;}
  dark=next;low=lowPower(state);
  paint();
 }
 function levelAt(now){
  if(!fade)return level;if(reduced){fade=null;return target;}
  const t=Math.min(1,(now-fade.start)/(fade.relight?FADE_IN_MS:FADE_OUT_MS));
  const shape=fade.relight?relightCurve(t):t*t*(3-2*t),value=fade.from+(fade.to-fade.from)*shape;
  if(t>=1)fade=null;return fade?value:target;
 }
 // Room surfaces that do not take light from the rig: unlit materials dim, glows fade, screens switch off.
 const originals=new WeakMap();
 // In low power the screens stay on, dim and unsteady.
 function dimRoom(now){
  const off=new Set(screens()),unlit=UNLIT+(1-UNLIT)*level,glow=GLOW+(1-GLOW)*level;
  const shown=low&&!reduced?level*(.72+.28*Math.abs(Math.sin(now*.0047)*Math.sin(now*.0131+1))):level;
  room.traverse(o=>{if(!o.material||o.userData.ownLight)return;for(const m of Array.isArray(o.material)?o.material:[o.material]){
   let b=originals.get(m);if(!b){b={color:m.color?.clone(),emissive:m.emissiveIntensity??0};originals.set(m,b);}
   if(off.has(o)){m.color.copy(b.color).multiplyScalar(shown);m.emissiveIntensity=b.emissive*shown;}
   else if(m.isMeshBasicMaterial||m.isSpriteMaterial){if(b.color)m.color.copy(b.color).multiplyScalar(unlit);}
   else if(b.emissive>0)m.emissiveIntensity=b.emissive*glow;
  }});
 }
 function rig(value){
  lights.ambient.intensity=THREE.MathUtils.lerp(NIGHT.ambient,base.ambient,value);lights.ambient.color.lerpColors(night.sky,base.sky,value);lights.ambient.groundColor.lerpColors(night.ground,base.ground,value);
  lights.sun.intensity=THREE.MathUtils.lerp(NIGHT.sun,base.sun,value);lights.sun.color.copy(base.sunColor);lights.fill.intensity=THREE.MathUtils.lerp(NIGHT.fill,base.fill,value);lights.fill.color.lerpColors(night.fillColor,base.fillColor,value);
  for(const l of lamps)l.light.intensity=l.intensity*value;
 }
 // The room theme's light becomes the day rig; its lamps are point lights that follow the room and go out in the dark.
 // The backup unit's emergency lamp takes the theme's colour.
 function setTheme(name){
  theme=themeName(name);base={...themeDay(theme)};
  for(const l of lamps){scene.remove(l.light);l.light.dispose();}
  lamps=ROOM_THEMES[theme].light.lamps.slice(0,3).map(spec=>{const light=new THREE.PointLight(spec.color,0,spec.distance,2);light.userData.themeLamp=true;scene.add(light);return {light,at:new THREE.Vector3(...spec.at),intensity:spec.intensity};});
  const color=ROOM_THEMES[theme].backup.lamp;lamp.color.set(color);bulbMat.emissive.set(color);
  place();rig(level);
 }
 function place(){
  lights.sun.target.position.copy(room.position);lights.sun.position.copy(room.position).add(base.sunDirection);
  for(const l of lamps)l.light.position.copy(l.at).add(room.position);
 }
 const anchor=new THREE.Vector3(UNIT.x-.05,1.95,UNIT.z);
 function frame(now){
  level=levelAt(now);place();rig(level);
  const out=dark?1-level:0,blink=reduced?1:(Math.floor(now/550)%2?1:.12);
  lamp.position.copy(lampAt).add(room.position);lamp.intensity=LAMP.intensity*out*(reduced?1:1+.05*Math.sin(now*.013)+.03*Math.sin(now*.031));
  bulbMat.emissiveIntensity=1.5*out;ledMat.emissiveIntensity=dark?2.2*blink:.25;bars.forEach((m,i)=>m.emissiveIntensity=dark&&i===0?1.4:0);
  if(level<1){dimRoom(now);dimmed=true;}else if(dimmed){dimRoom(now);dimmed=false;}
  placePanel();screen();
 }
 function placePanel(){
  if(!dark||!isVisible()){panel.hidden=true;return;}
  const p=project(anchor);if(!p.visible){panel.hidden=true;return;}
  panel.hidden=false;const half=panel.offsetWidth/2,w=world.clientWidth;
  panel.style.left=Math.round(Math.max(half+8,Math.min(w-half-8,p.x)))+'px';panel.style.top=Math.round(Math.max(panel.offsetHeight+8,p.y))+'px';
 }
 // The projected workstation screen shows a dead monitor while the room is dark; its session is kept underneath.
 function screen(){
  const el=document.getElementById('workstation-session');if(!el)return;
  el.classList.toggle('no-power',dark&&!low);el.classList.toggle('low-power',low);let off=el.querySelector(':scope>.power-screen');
  if(dark&&!low&&!off){off=document.createElement('div');off.className='power-screen';off.setAttribute('role','status');off.innerHTML='<b>No power</b><span>The AI inferencers are unavailable. This screen comes back with the power.</span>';el.append(off);}
  else if((!dark||low)&&off)off.remove();
 }
 // This room is drawn with its rig (the theme's day, or the night rig in an outage). Each pass then draws other rooms
 // over the same frame in the daylight of their own theme, with this room's lamps and the emergency lamp off; `passes`
 // lists [{groups, day}] for the rooms that do not share this room's current light.
 function render(renderer,camera,passes=[]){
  if(base.exposure!=null)renderer.toneMappingExposure=base.exposure;
  if(!passes.length){renderer.render(scene,camera);return;}
  const drawn=passes.flatMap(p=>p.groups);for(const g of drawn)g.visible=false;renderer.render(scene,camera);
  const shared=otherRooms().filter(g=>g.visible),clear=renderer.autoClear,shadows=renderer.shadowMap.autoUpdate,lampLevel=lamp.intensity,roomShown=room.visible;
  for(const g of shared)g.visible=false;room.visible=false;lamp.intensity=0;for(const l of lamps)l.light.intensity=0;renderer.autoClear=false;renderer.shadowMap.autoUpdate=false;
  for(const p of passes){for(const g of p.groups)g.visible=true;daylight(p.day,renderer);renderer.render(scene,camera);for(const g of p.groups)g.visible=false;}
  for(const g of [...drawn,...shared])g.visible=true;room.visible=roomShown;lamp.intensity=lampLevel;renderer.autoClear=clear;renderer.shadowMap.autoUpdate=shadows;
  if(base.exposure!=null)renderer.toneMappingExposure=base.exposure;place();rig(level);
 }
 function daylight(day,renderer){
  lights.ambient.color.copy(day.sky);lights.ambient.groundColor.copy(day.ground);lights.ambient.intensity=day.ambient;
  lights.sun.color.copy(day.sunColor);lights.sun.intensity=day.sun;lights.sun.position.copy(lights.sun.target.position).add(day.sunDirection);
  lights.fill.color.copy(day.fillColor);lights.fill.intensity=day.fill;if(day.exposure!=null)renderer.toneMappingExposure=day.exposure;
 }
 // The camera framing that shows the unit and its readout, in room coordinates.
 function view(){return {position:new THREE.Vector3(UNIT.x-7.2,4.6,UNIT.z+5.6),target:new THREE.Vector3(UNIT.x-.6,1.5,UNIT.z)};}
 function focus(){panel.querySelector('.bp-restart').focus({preventScroll:true});}
 return {sync,frame,render,view,focus,restart,setTheme,dayOf:themeDay,unit,lamp,panel,card,entry,get lamps(){return lamps.map(l=>l.light);},get theme(){return theme;},get low(){return low;},
  get paused(){return paused;},get dark(){return dark;},get level(){return level;},get unlit(){return UNLIT+(1-UNLIT)*level;}};
}
