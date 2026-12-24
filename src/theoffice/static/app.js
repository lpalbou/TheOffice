import {mountTaskExperiments} from './task-experiments.js';
import {createDeliveryDashboard} from './delivery-dashboard.js';
import {mountComputer} from './computer.js';
import {installHeaderTips} from './header-tips.js';
import {createOfficeBuilding} from './office-building.js';
import {createOfficeNavigation} from './office-navigation.js';
import {mountConcierge} from './concierge.js';
import {installAgentRig,poseAgent} from './agent-motion.js';
import {renderChatHistory} from './chat-history.js';
import {workstationActivity} from './workstation-activity.js';
import {createRoomsScene,roomPosition} from './rooms-scene.js';
import {modelSelectorMarkup,mountModelSelector} from './model-select.js';
import {createConnections} from './connections.js';
import {createProjectUI} from './projects-ui.js';
import {createRoomPause,SPIN_ICON} from './room-pause.js';
import {createWorkspacePanel} from './workspace-panel.js';
import {projectStatus} from './project-status.js';
import {createEventFeed} from './event-feed.js';
import {createOfficeData} from './office-data.js';
import {codePlaceholder,hydrateCode} from './code-view.js';
import {decisionBrief,deliveryReceipt,decisionRevision,deliveryPoints,acceptanceFeedback} from './customer-dialogue.js';
import {taskBrief,taskNextStep,ownedPaths,ownsPath} from './task-brief.js';
import {renderTrace,renderData,pinScreen,keyParameters} from './session-renderer.js';
import {deskKind,DESK_TITLES,inputsView,qaDesk,designDesk,architectDesk,managerDesk,delegateDesk,shipsView} from './workstation-views.js';
import {openFileWindow,closeFileWindow,fileType} from './file-window.js';
import {createBoardPanel,columnLayout,postitPlace,columnTitle,POSTIT} from './board-panel.js';
import {markdown,plain,posterDiagram} from './markdown.js';
import {createWall,WALL_X,designFiles,designTag,onWall} from './architecture-wall.js';
import {createDesignsList} from './designs-view.js';
import {createConsultWalks,consultation,CONSULT_LABELS} from './consult-walk.js';
import {createPower} from './power.js';
import {ROOM_THEMES,GAMES,themeName} from './room-themes.js';
import {buildDecor,paintMaterial,worldUV} from './room-decor.js';
import {createOffTime,offTimeStatus} from './off-time.js';
import {createCelebration} from './celebration.js';
import {createRoomStats,agentUsageLine,agentUsageTitle,agentUsageSection} from './usage-stats.js';
import * as THREE from 'three';
import {OrbitControls} from './vendor/OrbitControls.js';

const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let taskModalId=null,revisionKey='',modalEpoch=0,modalProjectId=null,stateRequest=0,stateApplied=0,lastAttentionIds=null,customerDecision=null;
let modalSubmission=null;
let state=null,selected=null,following=null,mode='office',page=0,boardKey='',lastBell=null,sound=localStorage.getItem('office-sound')!=='off',voice=false,audio=null,lastHistory='',lastFeed='',cameraGoal=null;
const spoken=new Set(),seenCheckins=new Set();let checkinsPrimed=false;
// The polled state is light (0350): a run's trace, a teammate's history and older events are fetched by the view that
// shows them (static/office-data.js), which repaints that view when they arrive.
const SPOKEN=['agent','user','checkin','architecture'];
const officeData=createOfficeData({getState:()=>state,changed:key=>{if(!state)return;if(key.startsWith('run:'))renderSession();else if(key.startsWith('history:'))renderChat();else renderFeeds();}});
let stateTag='',pollTimer=0,polling=false;
// The view's place in the navigation: `roomFramed` is a close-up inside the room (the backup unit, a recovery meeting),
// one step from the room like a sub-view; `backGesture` is the double-click being made (see `viewLevel`).
let roomFramed=false,backGesture=null;
const ROOM_HELP='Click a teammate · Double-click a teammate to follow · Double-click outside to go back to the office';
let toastTimer;
function toast(text){const t=$('toast');t.textContent=text;t.hidden=false;try{if(!t.matches(':popover-open'))t.showPopover();}catch(e){}clearTimeout(toastTimer);toastTimer=setTimeout(()=>{t.hidden=true;try{if(t.matches(':popover-open'))t.hidePopover();}catch(e){}},6000)}
const projectRoutes=new Set(['power','program-run','task','changes','review','presentation','chat','peer-review','customer-answer','screen-feedback','agent','stop','clear','open-folder','attachments','kickoff','settings','test']);
async function api(path,data={}){const scoped=projectRoutes.has(path),projectId=data.project_id??(scoped&&$('modal').open?modalProjectId:state?.project?.id)??'__installation__';const attached=projectUI?.attachmentsFor(path)||[];if(attached.length&&!data.attachment_ids)data={...data,attachment_ids:attached};const payload=scoped?{...data,project_id:projectId}:data;const r=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const j=await r.json();if(!r.ok||!j.ok)throw Error(j.error||`HTTP ${r.status}`);if(scoped&&projectId!==(state?.project?.id??'__installation__'))throw Error('The project changed. Reopen this view before continuing.');if(path==='project')stateApplied=++stateRequest;return j.result}
function handle(fn){return async e=>{try{await fn(e)}catch(err){toast(err.message)}}}
function color(name){return state?.agents.find(a=>a.name===name)?.color||'#bdc9bc'}
const expandIcon='<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M14 3h7v7M21 3l-7 7M10 21H3v-7M3 21l7-7"/></svg>';
const relaunchIcon='<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4v5h-5"/></svg>';
const feedbackIcon='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.2"/></svg>';
const FEEDBACK_LABEL=feedbackIcon+' Feedback';
function resizeButton(id){return `<button id="${id}" class="screen-resize" title="Maximize screen" aria-label="Maximize screen" aria-pressed="false">${expandIcon}</button>`;}
function bindResize(id,panel,cls='screen-maximized'){const button=$(id);if(!button)return;button.onclick=()=>{const active=panel.classList.toggle(cls);button.setAttribute('aria-pressed',String(active));button.setAttribute('aria-label',active?'Restore screen':'Maximize screen');button.title=active?'Restore screen':'Maximize screen';};}
function openModal(title,body,eyebrow='YOUR WORKSPACE'){modalSubmission=null;$('modal').removeAttribute('aria-busy');$('modal').querySelector('.modal-header button').disabled=false;projectUI?.modalReset();modalEpoch++;customerDecision=null;modalProjectId=state?.project?.id;$('modal').classList.remove('application-maximized','wall-modal');taskModalId=null;revisionKey=''; $('modal-title').textContent=title;$('modal-eyebrow').textContent=eyebrow;$('modal-body').innerHTML=body;if(!$('modal').open)$('modal').showModal() }
$('modal').addEventListener('close',()=>{modalSubmission=null;$('modal').removeAttribute('aria-busy');modalEpoch++;taskModalId=null;customerDecision=null;$('modal').classList.remove('wall-modal');});
// One customer decision at a time, including while a background poll refreshes the dialog.
async function submitModal(button,label,send){
 const modal=$('modal'),epoch=modalEpoch;
 if(modalSubmission||!button?.isConnected||button.disabled)return;
 const pending={epoch};modalSubmission=pending;
 const controls=[...modal.querySelectorAll('button,input,textarea,select')].map(el=>[el,el.disabled]),original=button.innerHTML;
 for(const [el] of controls)el.disabled=true;
 modal.setAttribute('aria-busy','true');button.innerHTML=SPIN_ICON+'<span>'+esc(label)+'</span>';
 let region=button.closest('.theo-answer,.uat-decision')||$('modal-body'),status=region.querySelector('.modal-submit-status');
 if(!status){status=document.createElement('p');status.className='modal-submit-status';status.setAttribute('role','status');region.append(status);}
 status.textContent=label;
 let succeeded=false;
 try{await send(()=>{pending.acknowledged=true;});succeeded=true;}
 catch(error){
  if(pending.acknowledged){
   if(epoch===modalEpoch&&modal.open)modal.close();
   toast('Your response was saved. The office will refresh when the connection returns.');
   return;
  }
  if(epoch===modalEpoch&&modal.open)status.textContent=error.message;throw error;
 }
 finally{
  if(modalSubmission===pending){modalSubmission=null;if(epoch===modalEpoch&&modal.open){
   for(const [el,disabled] of controls)el.disabled=disabled;
   button.innerHTML=original;modal.removeAttribute('aria-busy');if(succeeded)status.remove();renderCustomerDecision();
  }}
 }
}
const field=(label,id,value='',type='text')=>`<label class="field">${label}<input id="${id}" type="${type}" value="${esc(value)}"></label>`;
const area=(label,id,value='')=>`<label class="field">${label}<textarea id="${id}">${esc(value)}</textarea></label>`;
const options=(values,current)=>values.map(v=>`<option ${v===current?'selected':''}>${esc(v)}</option>`).join('');
const time=s=>new Date(s).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});

// A warm, cutaway architectural model. All geometry and textures are local.
const host=$('canvas-host'),world=$('world');
const scene=new THREE.Scene(),activeRoom=new THREE.Group();scene.add(activeRoom);
const camera=new THREE.PerspectiveCamera(38,1,.1,400);camera.position.set(0,38,1);
let renderer;
try{renderer=new THREE.WebGLRenderer({antialias:true,alpha:true})}catch(e){toast('WebGL is unavailable. Enable hardware acceleration to view the office.');throw e}
renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.15;host.appendChild(renderer.domElement);
const controls=new OrbitControls(camera,renderer.domElement);controls.target.set(0,0,0);controls.enableDamping=true;controls.dampingFactor=.07;controls.minDistance=5;controls.maxDistance=55;controls.maxPolarAngle=Math.PI*.48;controls.mouseButtons={LEFT:THREE.MOUSE.ROTATE,MIDDLE:THREE.MOUSE.DOLLY,RIGHT:THREE.MOUSE.PAN};
controls.addEventListener('start',()=>cameraGoal=null);
if(window.__officeSpatialTest)Object.assign(window.__officeSpatialTest,{camera:{camera,controls},renderer});
const ambient=new THREE.HemisphereLight(0xe5eee3,0x758580,2);scene.add(ambient);
const sun=new THREE.DirectionalLight(0xfff1d6,3.1);sun.position.set(-9,20,10);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-17,right:17,top:17,bottom:-17});sun.shadow.normalBias=.03;scene.add(sun);
const fill=new THREE.DirectionalLight(0xb7d7e4,1.2);fill.position.set(8,8,-8);scene.add(fill);
const mat=(color,extra={})=>new THREE.MeshStandardMaterial({color,roughness:.78,...extra});
const wood=mat('#c2a887'),darkWood=mat('#6e7767'),metal=mat('#455b58'),cream=mat('#e0ddc9'),wall=mat('#bcc7ba'),floorMat=mat('#b0b2a1'),screen=mat('#213a40',{emissive:'#406573',emissiveIntensity:.35}),ink=mat('#304546');
// The room's shared materials: a room theme (room-themes.js) paints them, so every wall, desk, chair, monitor, board
// and the sofa take the theme's palette without being rebuilt. The theme's decor is its own group (room-decor.js).
const baseMat=mat('#52635c'),boardMat=mat('#304b46'),bezel=mat('#304546'),sofaMat=mat('#7d9888'),sofaBackMat=mat('#8ca493'),cushionMat=mat('#a9b9a2'),chairSeats=[0,1,2,3,4].map(()=>mat('#435e59')),chairBacks=[0,1,2,3,4].map(()=>mat('#526f64'));
const themedMaterials={wall,floor:floorMat,base:baseMat,trim:darkWood,wood,metal,board:boardMat,bezel,sofa:sofaMat,sofaBack:sofaBackMat,cushion:cushionMat,cream,...Object.fromEntries(chairSeats.map((m,i)=>['chair'+i,m])),...Object.fromEntries(chairBacks.map((m,i)=>['chairBack'+i,m]))};
const anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy()),deskStations=()=>(state?.agents||[]).map(a=>a.station).filter(Array.isArray);
let roomTheme=null,roomDecor=null;
// A theme switch repaints the shared materials, swaps the decor group and hands the theme's light to the power rig,
// which owns the room's lights (and dims them in an outage). The desks, boards, table and backup unit stay as they are.
function applyRoomTheme(theme){
 const name=themeName(theme);if(name===roomTheme)return;roomTheme=name;const t=ROOM_THEMES[name];
 for(const [slot,m] of Object.entries(themedMaterials))paintMaterial(m,slot,name,anisotropy);
 roomDecor?.dispose();roomDecor=buildDecor(name,{stations:deskStations(),anisotropy});activeRoom.add(roomDecor.group);
 power.setTheme(name);world.dataset.theme=name;world.style.background=t.backdrop;
 if(window.__officeSpatialTest)window.__officeSpatialTest.theme={name,decor:roomDecor,materials:themedMaterials};
}
window.applyRoomTheme=applyRoomTheme;
function box(w,h,d,x,y,z,m,parent=activeRoom){const o=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);o.position.set(x,y,z);o.castShadow=true;o.receiveShadow=true;parent.add(o);return o}
function cylinder(r,h,x,y,z,m,parent=activeRoom,rt=r){const o=new THREE.Mesh(new THREE.CylinderGeometry(rt,r,h,32),m);o.position.set(x,y,z);o.castShadow=true;o.receiveShadow=true;parent.add(o);return o}
function sphere(r,x,y,z,m,parent=activeRoom){const o=new THREE.Mesh(new THREE.SphereGeometry(r,20,14),m);o.position.set(x,y,z);o.castShadow=true;parent.add(o);return o}
function textureText(text,{w=1024,h=256,bg=null,fg='#ecf0dc',size=60,align='center'}={}){const c=document.createElement('canvas');c.width=w;c.height=h;const x=c.getContext('2d');if(bg){x.fillStyle=bg;x.fillRect(0,0,w,h)}x.fillStyle=fg;x.font=`500 ${size}px sans-serif`;x.textAlign=align;x.textBaseline='middle';x.fillText(text,align==='center'?w/2:30,h/2,w-50);const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;t.userData.text=text;return t}
function sign(text,w,h,x,y,z,size=58,fg='#ecf0dc',bg=null){const o=new THREE.Mesh(new THREE.PlaneGeometry(w,h),new THREE.MeshBasicMaterial({map:textureText(text,{w:768,h:128,size:90,fg,bg}),transparent:!bg}));o.position.set(x,y,z);activeRoom.add(o);return o}
box(22.8,.55,16.8,0,-.35,0,baseMat);box(22.3,.12,16.3,0,-.02,0,floorMat);
// A low right edge and tall rear and left walls frame the room without hiding it; the floor's pattern is the theme's.
// The left wall carries the team's architecture diagrams (front end, by Mara) and selected designs (back end, by Ada).
box(22.4,5,.25,0,2.45,-8.05,wall);box(.24,.55,16.3,11.1,.23,0,wall);
box(22,.1,.15,0,.2,-7.88,darkWood);
// Physical kanban board, with actual pickable post-it meshes.
const boardPanel=box(13.2,3.7,.16,.3,2.7,-7.72,boardMat);
boardPanel.userData.board=true;
box(13.5,.08,.34,.3,.82,-7.6,wood);box(13.45,.1,.22,.3,4.6,-7.7,wood);
// The board's heading is the project's title and nothing else. The team's latest note has its own card at the bottom
// right of the board, folded to two lines; a click on the card lists every note.
const boardTitle=sign('',11,.34,.3,4.35,-7.6,46,'#d5dfc8');boardTitle.userData.board=true;let boardTitleKey=null;
const NOTE_CARD={x:5.72,y:1.24,w:1.9,h:.62};
const noteSign=new THREE.Mesh(new THREE.PlaneGeometry(NOTE_CARD.w,NOTE_CARD.h),new THREE.MeshBasicMaterial({map:noteCardTexture(null)}));noteSign.position.set(NOTE_CARD.x,NOTE_CARD.y,-7.53);noteSign.userData.notes=true;activeRoom.add(noteSign);let notesKey='';
const colNames=['BACKLOG','TO DO','IN PROGRESS','REVIEW','DONE','CANCELLED'];
const columnX=i=>-5.15+i*2.16;
// Post-its fill each column from just under its name sign down to the board's bottom edge, or to the notes card.
const POSTIT_TOP=3.735,columnBottom=i=>i===5?NOTE_CARD.y+NOTE_CARD.h/2+.05:.95;
// A column is pickable as a whole, its name sign and its area (an invisible plane in front of the board, behind the
// post-its): in the board view a click on it lists the column's tasks (board-panel.js).
const columnAreas=[];
for(let i=0;i<6;i++){sign(colNames[i],1.9,.27,columnX(i),3.89,-7.59,43,'#bbcdb5').userData.column=i;if(i<5)box(.014,2.65,.01,columnX(i)+1.08,2.35,-7.6,mat('#759183'));const area=new THREE.Mesh(new THREE.PlaneGeometry(2.16,3.16),new THREE.MeshBasicMaterial({visible:false}));area.position.set(columnX(i),2.45,-7.56);area.userData.column=i;activeRoom.add(area);columnAreas.push(area)}
// `framedNote` is the task whose post-it the camera is close on (a first click); a second click on it opens the task.
let framedNote=null;const columnPicks=()=>mode==='board'&&framedNote===null?columnAreas:[];
const deliveryDashboard=createDeliveryDashboard({openTask:id=>showTask(id),openManager:()=>openChat('Theo')});
const columnPanel=createBoardPanel({host:world,color,openTask:id=>showTask(id),active:()=>mode==='board'});
if(window.__officeSpatialTest)window.__officeSpatialTest.board={heading:boardTitle,notes:noteSign,areas:columnAreas,postits:()=>postits,panel:columnPanel,get framed(){return framedNote;}};
// Bell station at the board.
const bellGroup=new THREE.Group();bellGroup.position.set(7.7,0,-6.9);activeRoom.add(bellGroup);cylinder(.45,.08,0,.87,0,wood,bellGroup);cylinder(.06,.85,0,.43,0,metal,bellGroup);cylinder(.23,.26,0,1.08,0,mat('#cfac61',{metalness:.55,roughness:.3}),bellGroup,.08);sphere(.05,0,1.27,0,metal,bellGroup);
// The sculpted central table (its rug is the theme's).
const tableTablet=box(1.3,.8,.07,0,1.3,.3,bezel);tableTablet.userData.tablePreview=true;const tableFace=new THREE.Mesh(new THREE.PlaneGeometry(1.2,.7),screen.clone());tableFace.position.set(0,1.3,.346);tableFace.userData.tablePreview=true;activeRoom.add(tableFace);tableFace.material.map=textureText('TRY THE PROTOTYPE',{w:512,h:256,size:28,fg:'#bcd6aa',bg:'#142b32'});
cylinder(.9,.12,0,.8,.3,wood);cylinder(.34,.7,0,.4,.3,metal);
box(.28,.03,.35,-.24,.89,.3,cream);cylinder(.09,.16,.35,.94,.25,mat('#c0d1b3'));
// Storage, sofa, and a small coffee nook.
box(1.8,1.7,.7,-9.8, .85,-3.4,wood);for(const y of [.3,.8,1.3])box(1.7,.055,.75,-9.8,y,-3.35,darkWood);
for(let i=0;i<8;i++)box(.11,.35,.3,-10.5+i*.19,.99,-3.22,mat(['#b5c2a0','#d5b786','#829ca2'][i%3]));
const couchMeshes=[box(1.35,.5,3.2,9.8,.27,1.1,sofaMat),box(.3,1.1,3.2,10.35,.65,1.1,sofaBackMat)];
for(const z of [-.25,1.1,2.45])couchMeshes.push(box(.9,.12,.95,9.65,.59,z,cushionMat));
for(const mesh of couchMeshes)mesh.userData.couch=true;
box(1.5,.9,.8,-9.7,.45,2.2,wood);box(.4,.5,.35,-9.7,1.15,2.2,ink);cylinder(.1,.16,-9.2,1,2.2,cream);
const monitors=[],monitorFaces=new Map();const figures=new Map(),postits=[],boardMeshes=[];if(window.__officeSpatialTest)window.__officeSpatialTest.figures=figures;
const posterWall=createWall({room:activeRoom,box,textureText,renderer,materials:{wall,trim:darkWood,wood,board:boardMat},fileURL,posterDiagram,loadText:path=>artifactText(path),qaImage:name=>'/api/qa-image?project_id='+encodeURIComponent(state.project.id)+'&name='+encodeURIComponent(name),sectionInset:kind=>kind==='designs'?designsList.inset():0}),consultWalks=createConsultWalks(),WALL_VIEWS=['architecture','designs'];let wallView=null,wallHover=null;const cameraLocal=new THREE.Vector3();
if(window.__officeSpatialTest)Object.assign(window.__officeSpatialTest,{wall:posterWall,consultWalks});
// Walls and floor carry UVs in metres, so the theme's patterns keep their scale on every surface.
activeRoom.traverse(o=>{if(o.isMesh&&(o.material===wall||o.material===floorMat))worldUV(o.geometry)});
// No power: the room goes dark only while the engine reports its model endpoint unreachable (state.power.dark).
const power=createPower({scene,room:activeRoom,lights:{ambient,sun,fill},helpers:{box,cylinder,sphere,mat},screens:()=>[...monitorFaces.values(),tableFace],project,world,labels:$('labels'),dock:document.querySelector('.view-tools'),heading:document.querySelector('.scene-heading'),reduced:matchMedia('(prefers-reduced-motion: reduce)').matches,toast,
 probe:async()=>{const result=await api('power',{project_id:state.project.id,action:'probe'});await pollOnce();return result},pickEndpoint:()=>showTeamDefaults(),isVisible:()=>['office','follow'].includes(mode)&&!roomsScene.overview,otherRooms:()=>[...roomsScene.rooms.values()].map(r=>r.g).concat(officeBuilding.group?[officeBuilding.group]:[]),
 showUnit:()=>{if(!state?.project)return;setView('office');roomFramed=true;cameraGoal={...power.view(),duration:900};$('view-help').textContent='Backup power · The AI inferencers are unavailable · Double-click outside to go back to the room';setTimeout(()=>power.focus(),950)}});
if(window.__officeSpatialTest)Object.assign(window.__officeSpatialTest,{power,lights:{ambient,sun,fill}});
// Time off (off-time.js): in a paused or delivered room, and for a teammate idle for a while, scripted scenes on the
// client (the couch, the theme's game, a chat, a stretch); the server's positions always win. A customer acceptance is
// celebrated once (celebration.js): confetti, the team at the table, the accepted build on the tablet, a banner.
const offTime=createOffTime({room:activeRoom,figures,decor:()=>roomDecor,options:window.__officeSpatialTest?.offTimeOptions}),celebration=createCelebration({room:activeRoom,tableFace,offTime,chime:()=>chime(),previewURL:d=>previewURL(d),held:()=>$('modal').open,reduced:matchMedia('(prefers-reduced-motion: reduce)').matches,options:window.__officeSpatialTest?.celebrationOptions});
if(window.__officeSpatialTest)Object.assign(window.__officeSpatialTest,{offTime,celebration});
function desk(a){const [x,z]=a.station;const side=z<0?1:-1;
box(2.7,.13,1.25,x,.95,z,wood);for(const dx of [-1.1,1.1])for(const dz of [-.45,.45])box(.09,.92,.09,x+dx,.46,z+dz,metal);
const monitor=box(1.05,.66,.075,x,1.42,z-.12*side,bezel);const face=new THREE.Mesh(new THREE.PlaneGeometry(.92,.52),screen.clone());face.position.set(x,1.44,z-.12*side+.046*side);face.rotation.y=side<0?Math.PI:0;activeRoom.add(face);monitor.userData.workstation=a.name;face.userData.workstation=a.name;monitors.push(monitor,face);monitorFaces.set(a.name,face);box(.08,.22,.08,x,1.08,z-.12*side,metal);box(.36,.04,.27,x,1.01,z-.12*side,metal);
box(.65,.025,.23,x,1.03,z+.47*side,mat('#61736e'));box(.4,.025,.5,x-.95,1.03,z+.1,mat(a.color));cylinder(.09,.18,x+.98,1.1,z+.22,cream);
const cz=z+1.12*side,seat=figures.size%chairSeats.length,chair=new THREE.Group();chair.position.set(x,0,cz);activeRoom.add(chair);
cylinder(.36,.12,0,.58,0,chairSeats[seat],chair);box(.7,.6,.12,0,.94,.3*side,chairBacks[seat],chair);cylinder(.045,.5,x,.28,cz,metal);box(.75,.06,.08,x,.08,cz,metal);box(.08,.06,.65,x,.08,cz,metal);
return chair;
}
function figure(a){const chair=desk(a);const g=new THREE.Group();activeRoom.add(g);const manager=a.name==='Theo',cloth=mat(manager?'#293d55':a.color),skin=mat('#e4c7ac'),pants=mat(manager?'#243449':'#354c50');
cylinder(.25,.58,0,.86,0,cloth,g,.3);sphere(.29,0,1.43,0,skin,g);const hair=sphere(.294,0,1.54,-.025,mat(a.name==='Riley'?'#c9baa0':'#485149'),g);hair.scale.y=.6;
for(const x of [-.13,.13]){const leg=box(.15,.43,.18,x,.36,0,pants,g);leg.userData.leg=x;box(.18,.13,.3,x,.11,.055,ink,g)}
for(const x of [-.34,.34]){const arm=new THREE.Group();arm.position.set(x,1.16,0);arm.userData.arm=x;arm.rotation.z=x>0?-.14:.14;g.add(arm);cylinder(.075,.56,0,-.28,0,cloth,arm);sphere(.085,0,-.60,0,skin,arm);}
if(manager){
 // Tailored jacket, ivory shirt and gold tie identify the customer-facing manager.
 const shirt=mat('#f4eedc'),lapel=mat('#476078'),gold=mat(a.color);
 const patch=(points,material,z=.285)=>{const shape=new THREE.Shape();points.forEach(([x,y],i)=>i?shape.lineTo(x,y):shape.moveTo(x,y));shape.closePath();const mesh=new THREE.Mesh(new THREE.ShapeGeometry(shape),material);mesh.position.z=z;g.add(mesh);};
 patch([[-.14,1.15],[.14,1.15],[.09,.78],[-.09,.78]],shirt);
 patch([[-.22,1.13],[-.12,1.17],[-.025,.86],[-.20,.98]],lapel,.30);
 patch([[.22,1.13],[.12,1.17],[.025,.86],[.20,.98]],lapel,.30);
 patch([[0,1.10],[.045,1.05],[.025,.86],[0,.81],[-.025,.86],[-.045,1.05]],gold,.315);
 box(.09,.025,.025,.16,1.025,.32,shirt,g);
 for(const y of [.76,.66])sphere(.018,.025,y,.285,gold,g);
}
for(const x of [-.10,.10])sphere(.025,x,1.45,.261,ink,g);
if(a.name==='Riley'){for(const x of [-.1,.1]){const lens=new THREE.Mesh(new THREE.TorusGeometry(.08,.015,8,20),ink);lens.position.set(x,1.46,.275);g.add(lens)}}
installAgentRig(g,{cloth,skin,pants,shoes:ink,name:a.name});g.traverse(o=>o.userData.agent=a.name);g.position.set(a.x,0,a.z);
const label=document.createElement('button');label.className='agent-label';label.setAttribute('aria-label',`Talk to ${a.name}, ${a.role}`);let clickTimer;label.addEventListener('click',()=>{clearTimeout(clickTimer);clickTimer=setTimeout(()=>state.attention?.some(i=>i.agent===a.name)?showCustomerAttention():openChat(a.name),250);});label.addEventListener('dblclick',()=>{clearTimeout(clickTimer);follow(a.name);});$('labels').append(label);
const bubble=document.createElement('button');bubble.className='speech';bubble.style.setProperty('--speaker-color',a.color);bubble.setAttribute('aria-label',`${a.name} says · Open conversation`);bubble.onclick=()=>openChat(a.name);const card=document.createElement('div');card.className='agent-card';card.style.setProperty('--speaker-color',a.color);const speechRegion=document.createElement('div');speechRegion.className='agent-speech-region';speechRegion.append(bubble);card.append(speechRegion,label);$('labels').append(card);
 // Hovering the name card shows what the agent last said, for readers who missed the live bubble.
 let cardHover=null;card.addEventListener('pointerenter',()=>{clearTimeout(cardHover);cardHover=setTimeout(()=>{const f=figures.get(a.name);if(f)f.hovered=true},HOVER_DELAY)});card.addEventListener('pointerleave',()=>{clearTimeout(cardHover);const f=figures.get(a.name);if(f)f.hovered=false});
const aura=new THREE.Mesh(new THREE.RingGeometry(.52,.59,40),new THREE.MeshBasicMaterial({color:a.color,transparent:true,opacity:.6,side:THREE.DoubleSide}));aura.rotation.x=-Math.PI/2;aura.position.y=.085;aura.userData.ownLight=true;activeRoom.add(aura);
return {g,chair,label,bubble,card,speechRegion,aura,data:a};}
const ring=new THREE.Mesh(new THREE.RingGeometry(.43,.56,48),new THREE.MeshBasicMaterial({color:'#d5e8bc',side:THREE.DoubleSide,transparent:true,opacity:.8}));ring.rotation.x=-Math.PI/2;ring.position.y=.09;ring.visible=false;activeRoom.add(ring);
function postitTexture(task){const c=document.createElement('canvas');c.width=384;c.height=256;const x=c.getContext('2d');x.fillStyle=color(task.owner);x.fillRect(0,0,384,256);x.fillStyle='#ffffff25';x.fillRect(0,0,384,35);x.fillStyle='#243c38';x.font='600 28px sans-serif';const words=task.title.split(/\s+/);let line='',y=72;for(const word of words){if(x.measureText(line+' '+word).width>330){x.fillText(line,25,y);y+=36;line=word;if(y>210){line+='…';break}}else line+=(line?' ':'')+word}x.fillText(line,25,y);return new THREE.CanvasTexture(c)}
// The team-notes card: its label, who wrote the latest note, and the note folded to two lines.
function noteCardTexture(note){const c=document.createElement('canvas');c.width=736;c.height=240;const x=c.getContext('2d');x.fillStyle='#efe8d2';x.fillRect(0,0,736,240);x.fillStyle=note?color(note.agent):'#a9b9a6';x.fillRect(0,0,12,240);
 x.textBaseline='alphabetic';x.fillStyle='#5f7468';x.font='700 30px sans-serif';x.fillText('TEAM NOTES'+(note?' · '+note.agent:''),36,52,670);
 const text=note?String(note.text||'').replace(/\s+/g,' ').trim():'No notes yet.',lines=[];x.font=`${note?500:400} 40px sans-serif`;let line='';
 for(const word of text.split(' ')){const next=line?line+' '+word:word;if(x.measureText(next).width<=670||!line){line=next;continue}lines.push(line);line=word;if(lines.length===2)break}
 if(lines.length<2&&line)lines.push(line);const folded=lines.length===2&&lines.join(' ').length<text.length;if(folded){let last=lines[1];while(last&&x.measureText(last+'…').width>670)last=last.slice(0,-1);lines[1]=last.trimEnd()+'…'}
 x.fillStyle=note?'#243c38':'#7d8c84';lines.forEach((l,i)=>x.fillText(l,36,120+i*54,670));
 const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;t.userData.text=note?`${note.agent}: ${note.text}`:'';t.userData.lines=lines;return t}
function syncBoard(){columnPanel.sync(state);const title=state.project?.title||'';if(title!==boardTitleKey){boardTitleKey=title;boardTitle.material.map.dispose();boardTitle.material.map=textureText(title,{w:4096,h:128,size:84,fg:'#d5dfc8'});}
const note=state.notes?.at(-1)||null,nk=JSON.stringify(note);if(nk!==notesKey){notesKey=nk;noteSign.material.map.dispose();noteSign.material.map=noteCardTexture(note);}
const key=JSON.stringify([state.tasks.map(t=>[t.id,t.title,t.state,t.owner]),page]);if(key===boardKey)return;boardKey=key;
for(const m of postits){activeRoom.remove(m);m.geometry.dispose();m.material.map.dispose();m.material.dispose()}postits.length=0;
// A crowded column shrinks its post-its to fit (columnLayout) before the board pages; the pages are the longest column's.
const byColumn=state.columns.map(c=>state.tasks.filter(t=>t.state===c)),layouts=byColumn.map((tasks,c)=>columnLayout(tasks.length,POSTIT_TOP-columnBottom(c)));
const pages=Math.max(1,...byColumn.map((tasks,c)=>Math.ceil(tasks.length/layouts[c].perPage)));page=Math.min(page,pages-1);
for(let c=0;c<6;c++){const layout=layouts[c],s=layout.scale;byColumn[c].slice(page*layout.perPage,(page+1)*layout.perPage).forEach((t,i)=>{const at=postitPlace(layout,i),mesh=new THREE.Mesh(new THREE.PlaneGeometry(POSTIT.w*s,POSTIT.h*s),new THREE.MeshBasicMaterial({map:postitTexture(t)}));mesh.position.set(columnX(c)+at.dx,POSTIT_TOP+at.dy,-7.51);mesh.rotation.z=((t.id%5)-2)*.012;mesh.userData.task=t.id;mesh.userData.scale=s;activeRoom.add(mesh);postits.push(mesh)})}
$('board-paging').hidden=mode!=='board'||pages===1;$('page-label').textContent=`Page ${page+1} of ${pages} · ${state.tasks.length} items`;$('prev-page').disabled=page===0;$('next-page').disabled=page>=pages-1;
}
// A click on a post-it brings the camera close to it, readable, like a print on the wall; a second click on the framed
// post-it opens its task (the board seen behind the prototype or a workstation screen does not take clicks). A click on
// a column in the board view lists its tasks.
function clickNote(id,mesh){if(mode==='board'&&framedNote===id)return showTask(id);frameNote(id,mesh);}
function frameNote(id,mesh){const at=mesh.position.clone(),s=mesh.userData.scale||1;if(mode!=='board')setView('board');columnPanel.close();framedNote=id;controls.minDistance=.3;
 const tan=Math.tan(THREE.MathUtils.degToRad(camera.fov/2)),distance=Math.max(POSTIT.h*s*2.5/(2*tan),POSTIT.w*s*2.5/(2*tan*camera.aspect));
 cameraGoal={position:at.clone().add(new THREE.Vector3(0,distance*.08,distance)),target:at,duration:800};$('view-help').textContent=`Task #${id} · Click again to open · Double-click outside to go back to the room`;}
function openColumn(index){if(mode==='board')columnPanel.open(index,state);}
function setView(view){leaveOfficeDestination();camera.fov=38;camera.updateProjectionMatrix();$('couch-seat-view')?.remove();framedNote=null;columnPanel.close();framedPanel=null;roomFramed=false;gameView=false;offTime.watch(null);document.querySelector('.scene-heading').hidden=false;$('workstation-view').hidden=true;$('workstation-view').classList.remove('active');$('workstation-view').removeAttribute('aria-current');roomsScene.setOverview(false);$('table-preview')?.remove();$('shared-table').classList.remove('active');$('shared-table').removeAttribute('aria-current');controls.minDistance=5;controls.enabled=true;controls.mouseButtons.LEFT=THREE.MOUSE.ROTATE;for(const f of figures.values())f.g.visible=true;sessionAgent=null;$('workstation-session')?.remove();document.querySelector('.scene-heading h1').textContent='Your team, in the room.';mode=view;following=null;controls.enableRotate=view!=='board';cameraGoal=view==='board'?{position:new THREE.Vector3(.3,3.1,-7.65+Math.max(12,7.5/(Math.tan(THREE.MathUtils.degToRad(camera.fov/2))*camera.aspect))),target:new THREE.Vector3(.3,2.7,-7.65)}:{position:new THREE.Vector3(20,22,27).multiplyScalar(Math.max(1,1.2/camera.aspect)),target:new THREE.Vector3(0,0,0)};$('home-view').classList.toggle('active',view==='office');$('board-view').classList.toggle('active',view==='board');$('view-help').textContent=view==='board'?'Click a post-it to read it · Click a column to list its tasks · Drag a post-it to another column · Double-click outside to go back to the room':ROOM_HELP;controls.maxDistance=Math.max(camera.aspect<.8?110:55,camera.position.distanceTo(controls.target));wallView=WALL_VIEWS.includes(view)?view:null;for(const v of WALL_VIEWS)$(v+'-view').classList.toggle('active',v===wallView);if(wallView){mode='wall';document.querySelector('.scene-heading').hidden=true;controls.minDistance=2;cameraGoal=posterWall.frameSection(view,camera);$('view-help').textContent=`Click a ${view==='architecture'?'diagram':'design'} to open it · Double-click outside to go back to the room`;}boardKey='';if(state)syncBoard();}
function seatOnCouch(){
 if(!state?.project||roomsScene.overview)return;
 setView('office');mode='couch';document.querySelector('.scene-heading').hidden=true;selected=null;$('chat').hidden=true;following=null;controls.enabled=false;
 const occupied=new Set([...offTime.walks.values()].filter(w=>w.scene?.kind==='couch'&&w.phase==='at').map(w=>w.scene.seat));
 const seats=[1.1,-.25,2.45],z=seats.find((_,i)=>!occupied.has([1,0,2][i]))??1.1;
 cameraGoal={position:new THREE.Vector3(9.55,1.55,z),target:new THREE.Vector3(-1,1.4,z),duration:850};
 const panel=document.createElement('div');panel.id='couch-seat-view';panel.innerHTML='<span>On the couch · Drag to look around</span><button type="button">Stand up</button>';world.append(panel);panel.querySelector('button').onclick=()=>setView('office');
 $('view-help').textContent='On the couch · Drag to look around · Stand up to return to the room';
}
window.addEventListener('keydown',event=>{
 if(mode!=='couch'||$('modal').open||event.target.matches('input,textarea,select,[contenteditable=true]'))return;
 if(event.key==='Escape'){event.preventDefault();setView('office');return;}
 const arrows={ArrowLeft:[-.08,0],ArrowRight:[.08,0],ArrowUp:[0,-.06],ArrowDown:[0,.06]},delta=arrows[event.key];
 if(!delta)return;event.preventDefault();cameraGoal=null;
 const direction=controls.target.clone().sub(camera.position).normalize(),angle=new THREE.Spherical().setFromVector3(direction);
 angle.theta-=delta[0];angle.phi=THREE.MathUtils.clamp(angle.phi+delta[1],.6,2.4);
 controls.target.copy(camera.position).add(new THREE.Vector3().setFromSpherical(angle).multiplyScalar(10));camera.lookAt(controls.target);
});
const couchViewButton=document.createElement('button');couchViewButton.id='couch-view';couchViewButton.textContent='Couch';couchViewButton.title='Sit on the couch and look around';document.querySelector('.view-tools').append(couchViewButton);couchViewButton.onclick=seatOnCouch;
const followPosition=new THREE.Vector3();
function frameAgent(name,withChat=false){
 const f=figures.get(name);if(!f)return;
 if(['workstation','table','board','wall'].includes(mode))setView('office');
 following=name;followPosition.copy(f.g.position);mode='follow';controls.enabled=true;controls.minDistance=1.8;controls.maxDistance=35;controls.enableRotate=true;
 const offset=new THREE.Vector3(3.8,2.8,4.5).applyAxisAngle(new THREE.Vector3(0,1,0),f.g.rotation.y);
 const target=f.g.position.clone().add(new THREE.Vector3(0,1.58,0));
 if(withChat){
  // Pan the same close-up framing to leave space beside the person; don't zoom out.
  const panel=Math.min(440,world.clientWidth-24),pixels=(panel+48)/2;
  const right=new THREE.Vector3().crossVectors(new THREE.Vector3(0,1,0),offset).normalize();
  target.addScaledVector(right,pixels*2*offset.length()*Math.tan(THREE.MathUtils.degToRad(camera.fov/2))/world.clientHeight);
 }
 cameraGoal={position:target.clone().add(offset),target,duration:1100};
 $('view-help').textContent=`Following ${name} · Drag to orbit · Double-click outside to go back to the room`;$('board-paging').hidden=true;
}
function follow(name){selected=null;$('chat').hidden=true;frameAgent(name);}
// The left wall: the dock and the boards frame a section; a panel frames itself and opens what it shows. A diagram
// opens as the full drawing with the reviewers' agreement and a way to Mara's document; a design print opens its file
// full size (an image as itself, a page in the sandboxed preview frame, a document rendered), with the other prints of
// its design one step away.
const SECTIONS_TITLE={architecture:'Architecture diagrams · Click to look at the wall',designs:'Selected designs · Click to look at the wall'};
const wallLabel=document.createElement('div');wallLabel.className='wall-label';wallLabel.hidden=true;$('labels').append(wallLabel);
const listNames=list=>list.length>1?list.slice(0,-1).join(', ')+' and '+list.at(-1):list[0]||'';
const wallTime=s=>new Date(s).toLocaleString([],{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
const tagLabel=tag=>tag.text[0]+tag.text.slice(1).toLowerCase();
// The Designs view: the list beside the designs section (static/designs-view.js). A current design opens its first print
// (framed when it hangs); Restore puts a previous design or print back on the wall; folding the list reframes the wall.
const designsList=createDesignsList({host:world,esc,when:s=>wallTime(s),
 onOpen:design=>{const p=posterWall.panels.find(x=>x.kind==='designs'&&!x.previous&&x.design?.id===design.id);if(p)return showWallPanel(p);const first=designFiles(design)[0];if(first)showDesign(design,first.path);},
 onRestore:handle(async target=>{await api('design',{project_id:state.project.id,...target,action:'restore'});toast('Restored: it is back on the wall.');await pollOnce();}),
 onFold:()=>{if(mode==='wall'&&wallView==='designs'&&!framedPanel)cameraGoal={...posterWall.frameSection('designs',camera),duration:600};}});
function syncWall(){posterWall.sync(state);designsList.sync(state);const counts={architecture:Array.isArray(state.architecture?.diagrams)?state.architecture.diagrams.length:0,designs:onWall(state).length};for(const [kind,n] of Object.entries(counts)){$(kind+'-count').hidden=!n;$(kind+'-count').textContent=n?String(n):'';}if(wallHover&&!wallHover.mesh?.parent)wallHover=null;}
function positionWallLabel(){
 designsList.show(mode==='wall'&&wallView==='designs'&&!framedPanel);
 const p=wallHover;if(!p?.mesh?.parent||['workstation','table','board'].includes(mode)){wallLabel.hidden=true;return;}
 const at=project(p.center.clone().add(new THREE.Vector3(0,p.height/2+.12,0)));if(!at.visible){wallLabel.hidden=true;return;}
 if(wallLabel.dataset.key!==p.key){wallLabel.dataset.key=p.key;wallLabel.innerHTML=`<b>${esc(p.name?`${p.title} · ${p.name}`:p.title)}</b><small>${esc(tagLabel(p.tag))}</small>`;}
 wallLabel.hidden=false;wallLabel.style.left=at.x+'px';wallLabel.style.top=at.y+'px';
}
function framePanel(p){
 if(['workstation','table','board','follow'].includes(mode))setView('office');
 selected=null;following=null;$('chat').hidden=true;mode='wall';wallView=p.kind;document.querySelector('.scene-heading').hidden=true;for(const v of WALL_VIEWS)$(v+'-view').classList.toggle('active',v===p.kind);$('home-view').classList.remove('active');
 controls.enabled=true;controls.enableRotate=true;controls.minDistance=.5;cameraGoal={...posterWall.framePanel(p,camera),duration:900};$('view-help').textContent='Drag to orbit · Double-click outside to go back to the room';
}
let framedPanel=null;
function samePanel(a,b){return !!a&&!!b&&a.kind===b.kind&&a.index===b.index&&a.path===b.path;}
function showWallPanel(p){framePanel(p);framedPanel=p;return p.kind==='architecture'?showDiagram(p.index):showDesign(p.design,p.path);}
function openWallPanel(p){
 // The "Previous designs" print, hung when the board is full, opens the Designs view with its Previous designs.
 if(p.previous){designsList.open({previous:true});if(!(mode==='wall'&&wallView==='designs'))setView('designs');return;}
 // A click brings the print up close; a second click on the framed print opens it full size with its navigation.
 if(mode==='wall'&&samePanel(framedPanel,p))return showWallPanel(p);
 framePanel(p);framedPanel=p;$('view-help').textContent='Click the print again to open it full size · Drag to orbit · Double-click outside to go back to the room';
}
function wallStep(kind,index,delta){const list=posterWall.panels.filter(p=>p.kind===kind);return list.length?list[(index+delta+list.length)%list.length]:null;}
function agreementText(arch){
 const g=posterWall.agreement(arch);
 if(g.changed)return {tone:'warn',label:'Changed since agreement',detail:`${listNames(g.by)} agreed on it${arch.agreed_at?' on '+wallTime(arch.agreed_at):''}; it changed${arch.changed_at?' on '+wallTime(arch.changed_at):''}.`};
 if(g.agreed)return {tone:'good',label:`Agreed by ${listNames(g.by)}`,detail:arch.agreed_at?`Agreed on ${wallTime(arch.agreed_at)}.`:''};
 return {tone:'muted',label:'Awaiting agreement',detail:g.by.length?`${listNames(g.by)} agreed; waiting for ${listNames(g.missing)}.`:`Waiting for ${listNames(g.missing)} to agree on it.`};
}
function wallNav(count){return count>1?`<button type="button" id="wall-prev">← Previous</button><button type="button" id="wall-next">Next →</button>`:'';}
function bindWallNav(kind,index){for(const [id,delta] of [['wall-prev',-1],['wall-next',1]])if($(id))$(id).onclick=()=>{const next=wallStep(kind,index,delta);if(next)showWallPanel(next);};}
async function showDiagram(index){
 const arch=state.architecture,d=arch?.diagrams?.[index];if(!d)return toast('This diagram is no longer on the wall.');
 const status=agreementText(arch),count=arch.diagrams.length,task=state.tasks.find(t=>t.id===arch.task_id);
 openModal(d.title,`<div class="wall-detail" data-wall-kind="architecture" data-wall-index="${index}"><div class="wall-detail-meta"><span class="wall-mark ${status.tone}">${esc(status.label)}</span><span class="wall-detail-source">${esc(arch.path)}${arch.version!=null?` · v${esc(arch.version)}`:''}</span>${count>1?`<span class="wall-detail-count">Diagram ${index+1} of ${count}</span>`:''}</div>${status.detail?`<p class="wall-detail-note">${esc(status.detail)}</p>`:''}<figure class="wall-detail-diagram" aria-busy="true" aria-label="${esc(d.title)}"></figure><div class="actions">${wallNav(count)}${task?`<button type="button" id="wall-task">Task #${task.id}</button>`:''}<button type="button" id="wall-open-doc" class="primary">Open ${esc(arch.path)}</button></div></div>`,'ARCHITECTURE · ON THE WALL');
 $('modal').classList.add('wall-modal');const epoch=modalEpoch;bindWallNav('architecture',index);
 $('wall-open-doc').onclick=handle(async()=>openArchitectureDoc(arch.path));if($('wall-task'))$('wall-task').onclick=()=>showTask(task.id);
 const drawing=await posterDiagram(d.mermaid);if(epoch!==modalEpoch)return;
 const figure=$('modal-body').querySelector('.wall-detail-diagram');figure.removeAttribute('aria-busy');figure.classList.toggle('failed',!!drawing.error);
 figure.innerHTML=drawing.error?`<div class="md-diagram-error" role="note"><p><b>This diagram could not be drawn.</b> The diagram source is shown as written.</p><pre class="md-diagram-message">${esc(drawing.error)}</pre><pre class="md-diagram-source"><code>${esc(d.mermaid)}</code></pre></div>`:drawing.svg;
}
function showDesign(design,path){
 const files=designFiles(design),index=files.findIndex(f=>f.path===path),file=files[index];if(!file)return toast('This print is no longer on the wall.');
 const url=file.kind==='document'?'':safeFileURL(file.path,file.kind==='page'),task=design.task_id!=null?state.tasks.find(t=>t.id===design.task_id):null,title=String(design.title??''),tone=designTag(design).tone;
 const body=file.kind==='document'?'<article class="rich-text wall-detail-doc" aria-busy="true"></article>':!url?'<p class="hint">The preview site that serves this file is unavailable.</p>':file.kind==='page'?`<iframe class="wall-detail-frame" title="${esc(title)} · ${esc(file.path)}" ${PREVIEW_FRAME} src="${esc(url)}"></iframe>`:`<div class="wall-detail-image"><img src="${esc(url)}" alt="${esc(title)} · ${esc(file.path)}"></div>`;
 const tab=file.kind==='document'?safeFileURL(file.path):url;
 openModal(title,`<div class="wall-detail" data-wall-kind="designs" data-wall-path="${esc(file.path)}"><div class="wall-detail-meta"><span class="wall-mark ${tone}">${esc(design.approved===true?`Approved${design.version!=null?` · v${design.version}`:''}`:'Proposal')}</span><span class="wall-detail-source">${esc(file.path)}</span>${tab?`<a class="wall-detail-tab" href="${esc(tab)}" target="_blank" rel="noopener noreferrer">Open in new tab ↗</a>`:''}${files.length>1?`<span class="wall-detail-count">Print ${index+1} of ${files.length}</span>`:''}</div>${files.length>1?`<nav class="wall-detail-views" aria-label="Prints of this design">${files.map(f=>`<button type="button" data-wall-view="${esc(f.path)}"${f===file?' class="active" aria-pressed="true"':' aria-pressed="false"'}>${esc(f.path.split('/').pop())}</button>`).join('')}</nav>`:''}${body}<div class="actions">${wallNav(files.length)}${task?`<button type="button" id="wall-task">Task #${task.id}</button>`:''}</div></div>`,'DESIGNS · ON THE WALL');
 $('modal').classList.add('wall-modal');const epoch=modalEpoch;
 // Previous and Next step through this design's prints; the camera follows to each one hung on the wall.
 const go=next=>{const p=posterWall.panels.find(x=>x.kind==='designs'&&x.path===next&&x.design?.task_id===design.task_id&&x.design?.approved===design.approved);if(p)framePanel(p);showDesign(design,next);};
 for(const [id,delta] of [['wall-prev',-1],['wall-next',1]])if($(id))$(id).onclick=()=>go(files[(index+delta+files.length)%files.length].path);
 $('modal-body').querySelectorAll('[data-wall-view]').forEach(b=>b.onclick=()=>go(b.dataset.wallView));
 if($('wall-task'))$('wall-task').onclick=()=>showTask(task.id);
 if(file.kind==='document')artifactText(file.path).then(text=>{if(epoch!==modalEpoch)return;const doc=$('modal-body').querySelector('.wall-detail-doc');doc.removeAttribute('aria-busy');doc.innerHTML=markdown(text);},error=>{if(epoch!==modalEpoch)return;const doc=$('modal-body').querySelector('.wall-detail-doc');doc.removeAttribute('aria-busy');doc.innerHTML=`<p class="hint">${esc(error.message)}</p>`;});
}
// The architecture document opens where it is kept: in the file window on the architect's workstation.
function openArchitectureDoc(path){const architect=state.agents.find(a=>deskKind(a.role)==='architect');if(!architect)throw Error('No teammate on this team keeps the architecture document.');$('modal').close();openWorkstation(architect.name);openScreenFile(path);}

const ray=new THREE.Raycaster(),pointer=new THREE.Vector2();
// A hovered teammate gets a steady highlight ring and turns to look at the viewer.
function hoverFigure(name){for(const [n,f] of figures)f.hovered3d=n===name}
// Hover intent: a thing under the pointer reacts only once the pointer has rested on it for HOVER_DELAY, so a pointer
// crossing the room does not light up everything on its way. Leaving a thing releases it at once.
const HOVER_DELAY=250;let hoverTimer=null,hoverKey='',hoverOfficeButton=null;
function clearSceneHover(){clearTimeout(hoverTimer);hoverTimer=null;hoverKey='';hoverFigure(null);officeBuilding?.hoverClerk(false);wallHover=null;if(hoverOfficeButton){hoverOfficeButton.userData.hovered=false;if(hoverOfficeButton.userData.setHover)hoverOfficeButton.userData.setHover(false);else hoverOfficeButton.userData.draw?.(hoverOfficeButton.userData.lines);hoverOfficeButton=null;}renderer.domElement.style.cursor='grab';renderer.domElement.title='';}
function applySceneHover(h){officeBuilding?.hoverClerk(!!h?.object.userData.officeClerk);if(h?.object.userData.officeFloorAction&&(h.object.userData.setHover||h.object.userData.draw)){hoverOfficeButton=h.object;hoverOfficeButton.userData.hovered=true;if(hoverOfficeButton.userData.setHover)hoverOfficeButton.userData.setHover(true);else hoverOfficeButton.userData.draw(hoverOfficeButton.userData.lines);}hoverFigure(h?.object.userData.agent||null);wallHover=h?.object.userData.wallPanel||null;renderer.domElement.style.cursor=h?'pointer':'grab';renderer.domElement.title=h?.object.userData.officeFloorAction?(h.object.userData.officeControlLabel||({pause:'Pause floor',resume:'Resume previous rooms',toggle:'Floor power lever',activate:'Activate all rooms'}[h.object.userData.officeFloorAction])):(h?.object.userData.officeVacancy||h?.object.userData.officeArchivedProject)?h.object.userData.officeRoomTitle:h?.object.userData.officeDestination?({archive:'Archive · History and lessons',reception:'Reception · Find a project',dashboard:'Floor dashboard · Stats and room controls',elevator:'Lift · Choose a floor'}[h.object.userData.officeDestination]):h?.object.userData.officeProject?h.object.userData.officeRoomTitle:h?.object.userData.couch?'Sit on the couch':h?.object.userData.workstation?'Workstation: '+h.object.userData.workstation:h?.object.userData.game?GAMES[h.object.userData.game.kind]?.title||'':h?.object.userData.task?state.tasks.find(t=>t.id===h.object.userData.task)?.title||'':h?.object.userData.wallSection?SECTIONS_TITLE[h.object.userData.wallSection]:h&&h.object.userData.column!==undefined?columnTitle(state,h.object.userData.column):'';}
const lookTarget=new THREE.Vector3();
// The theme's game (room-decor.js) answers the pointer while it is shown: a click on it opens the game view, where the
// camera frames the game and its players and the scene plays on; it is one step from the room, like following a
// teammate, and the help line says whether anyone is playing (off-time.js tells when that changes).
let gameView=false;
function gamePicks(){const g=roomDecor?.game;for(let o=g;o;o=o.parent)if(!o.visible)return [];return g?[g]:[];}
const watchingGame=()=>gameView&&roomFramed&&mode==='office'&&!roomsScene.overview;
function watchGame(){
 const framing=offTime.view(camera);if(!framing)return;
 setView('office');roomFramed=true;gameView=true;selected=null;$('chat').hidden=true;controls.minDistance=1.2;
 cameraGoal={position:new THREE.Vector3(...framing.position),target:new THREE.Vector3(...framing.target),duration:1100};
 offTime.watch(playing=>{if(watchingGame())$('view-help').textContent=`${playing?'Watching the game':'Nobody is playing right now'} · Double-click outside to go back to the room`;});
}
function hit(e,objects){const r=renderer.domElement.getBoundingClientRect();pointer.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);ray.setFromCamera(pointer,camera);scene.updateMatrixWorld(true);return ray.intersectObjects(objects,true)[0]}
let down=null,drag=null,floorLeverDrag=null;
function cancelBoardDrag(){if(!drag)return;drag.mesh.position.copy(drag.original);const id=drag.pointerId;drag=null;controls.enabled=true;if(renderer.domElement.hasPointerCapture(id))renderer.domElement.releasePointerCapture(id)}
// Give the lever the pointer before OrbitControls so dragging it never moves the camera.
renderer.domElement.addEventListener('pointerdown',e=>{if(e.button===0&&e.isPrimary&&mode==='concourse'&&currentOfficeDestination==='dashboard'&&hit(e,officeBuilding.pickables())?.object.userData.officeFloorAction==='toggle')controls.enabled=false;},true);
renderer.domElement.addEventListener('pointerdown',e=>{if(e.button!==0||!e.isPrimary){down=null;cancelBoardDrag();return}down={x:e.clientX,y:e.clientY,pointerId:e.pointerId};if(mode==='concourse'&&currentOfficeDestination==='dashboard'){const control=hit(e,officeBuilding.pickables());if(control?.object.userData.officeFloorAction==='toggle'){floorLeverDrag={pointerId:e.pointerId,startY:e.clientY,startAngle:officeBuilding.powerStation.paused?Math.PI:0};renderer.domElement.setPointerCapture(e.pointerId);return;}}const h=roomsScene.overview||['table','workstation','couch'].includes(mode)?null:hit(e,postits);if(h){drag={id:h.object.userData.task,mesh:h.object,original:h.object.position.clone(),pointerId:e.pointerId};controls.enabled=false;renderer.domElement.setPointerCapture(e.pointerId)}});
renderer.domElement.addEventListener('pointerleave',clearSceneHover);
renderer.domElement.addEventListener('pointermove',e=>{if(floorLeverDrag?.pointerId===e.pointerId){if(officeBuilding.powerStation)officeBuilding.powerStation.dragTarget=THREE.MathUtils.clamp(floorLeverDrag.startAngle+(e.clientY-floorLeverDrag.startY)*Math.PI/100,0,Math.PI);return;}if((mode==='couch'||(mode==='concourse'&&!['reception','dashboard'].includes(currentOfficeDestination)))&&down){
 cameraGoal=null;const dx=e.clientX-(down.lookX??down.x),dy=e.clientY-(down.lookY??down.y);down.lookX=e.clientX;down.lookY=e.clientY;
 const direction=controls.target.clone().sub(camera.position).normalize(),spherical=new THREE.Spherical().setFromVector3(direction);
 spherical.theta-=dx*.004;spherical.phi=THREE.MathUtils.clamp(spherical.phi+dy*.003,.6,2.4);
 controls.target.copy(camera.position).add(new THREE.Vector3().setFromSpherical(spherical).multiplyScalar(10));camera.lookAt(controls.target);return;
 }if(drag){hit(e,[]);const point=new THREE.Vector3();ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0,0,1),7.5-activeRoom.position.z),point);drag.mesh.position.copy(point.sub(activeRoom.position));drag.mesh.position.z=-7.45}else{const h=hit(e,roomsScene.overview?officeBuilding.pickables():[...figures.values()].map(f=>f.g).concat(monitors,postits,columnPicks(),boardPanel,noteSign,tableTablet,tableFace,posterWall.pickables(),gamePicks(),couchMeshes,officeBuilding.pickables()));const key=h?h.object.uuid:'';if(key===hoverKey&&!hoverTimer)return;clearSceneHover();if(!h)return;hoverTimer=setTimeout(()=>{hoverTimer=null;hoverKey=key;applySceneHover(h)},HOVER_DELAY)}});
renderer.domElement.addEventListener('pointercancel',e=>{if(floorLeverDrag?.pointerId===e.pointerId){floorLeverDrag=null;controls.enabled=true;if(officeBuilding.powerStation)officeBuilding.powerStation.dragTarget=null;}if(down?.pointerId===e.pointerId)down=null;if(drag?.pointerId===e.pointerId)cancelBoardDrag()});
let figureClickTimer;
// Clicks reach only the teammates in view: a workstation hides its owner, whose seat the camera takes.
const shownFigures=()=>[...figures.values()].filter(f=>f.g.visible).map(f=>f.g);
renderer.domElement.addEventListener('pointerup',handle(async e=>{if(floorLeverDrag?.pointerId===e.pointerId){const d=floorLeverDrag,delta=e.clientY-d.startY;floorLeverDrag=null;controls.enabled=true;down=null;const station=officeBuilding.powerStation;if(station)station.dragTarget=null;if(renderer.domElement.hasPointerCapture(e.pointerId))renderer.domElement.releasePointerCapture(e.pointerId);if(!station)return;if(Math.abs(delta)<8)await officeNavigation.floorAction('toggle');else if((delta>0)!==station.paused)await officeNavigation.floorAction(delta>0?'pause':'resume');return;}if(e.officeRoomSelection){down=null;return}if(!down||down.pointerId!==e.pointerId||e.button!==0)return;const distance=Math.hypot(e.clientX-down.x,e.clientY-down.y);down=null;if(drag){const d=drag;drag=null;controls.enabled=true;if(renderer.domElement.hasPointerCapture(e.pointerId))renderer.domElement.releasePointerCapture(e.pointerId);if(distance<6){d.mesh.position.copy(d.original);clickNote(d.id,d.mesh);return}const col=Math.round((d.mesh.position.x+5.15)/2.16);d.mesh.position.copy(d.original);if(col>=0&&col<6){if(state.columns[col]==='cancelled'){cancelTask(d.id);return;}await api('task',{id:d.id,state:state.columns[col]});await pollOnce()}return}if(distance>6)return;const h=hit(e,roomsScene.overview?officeBuilding.pickables():shownFigures().concat(monitors,columnPicks(),boardPanel,noteSign,tableTablet,tableFace,posterWall.pickables(),gamePicks(),couchMeshes,officeBuilding.pickables()));if(h?.object.userData.officeVacancy){projectUI.create(h.object.userData.officeVacancy);}else if(h?.object.userData.officeArchivedProject){officeNavigation.archive(h.object.userData.officeArchivedProject);}else if(h?.object.userData.officeDestination){const destination=h.object.userData.officeDestination;if(mode!=='concourse'||currentOfficeDestination!==destination){visitOfficeDestination(destination);if(h.object.userData.officeClerk)openConcierge();}else if(h.object.userData.officeFloorId)await travelOfficeFloor(h.object.userData.officeFloorId);else if(h.object.userData.officeFloorAction)await officeNavigation.floorAction(h.object.userData.officeFloorAction);else openOfficeDestination(destination);}else if(h?.object.userData.officeProject)await navigateRoom(h.object.userData.officeProject);else if(h?.object.userData.couch)seatOnCouch();else if(h&&h.object.userData.column!==undefined)openColumn(h.object.userData.column);else if(h?.object.userData.tablePreview)openTablePreview();else if(h?.object.userData.game)watchGame();else if(h?.object.userData.workstation)openWorkstation(h.object.userData.workstation);else if(h?.object.userData.wallPanel)openWallPanel(h.object.userData.wallPanel);else if(h?.object.userData.wallSection)setView(h.object.userData.wallSection);else if(h?.object.userData.agent){clearTimeout(figureClickTimer);figureClickTimer=setTimeout(()=>openChat(h.object.userData.agent),250);}else if(h?.object.userData.notes)openModal('Notes from the team.',state.notes?.length?state.notes.map(n=>`<div class="review-box"><b style="color:${color(n.agent)}">${esc(n.agent)}</b><p>${esc(n.text)}</p><small>${esc(n.time)}</small></div>`).join(''):'<p class="hint">Ask a teammate to write a note on the board. They will walk over to post it here.</p>');else if(h?.object.userData.board)setView('board')}));
// Double-click steps back one level: a sub-view (a workstation, the prototype, the task board, the wall,
// following a teammate, a close-up such as the backup unit) goes back to the room; the room goes back to the office; the
// office is the top. On a teammate it follows them. The view and the object under the gesture's first press decide, since
// that press may already have changed the view: a double-click on something a click opens (in the room a monitor, the
// board, the wall or the tablet; a post-it on the board; a print on the wall) or on a room to enter is that click.
function viewLevel(){return roomsScene.overview?'office':mode==='office'&&!roomFramed?'room':'view';}
function backTarget(e,level){
 if(roomsScene.overview&&hit(e,officeBuilding.pickables())?.object.userData.officeClerk)return {concierge:true};
 if(level==='office')return null;
 const opens=level==='room'?[...monitors,...postits,boardPanel,noteSign,tableTablet,tableFace,...posterWall.pickables(),...gamePicks()]:mode==='board'?[...postits,...columnPicks()]:mode==='wall'?posterWall.pickables().filter(o=>o.userData.wallPanel):watchingGame()?gamePicks():[];
 const h=hit(e,shownFigures().concat(opens));
 return h?.object.userData.agent?{agent:h.object.userData.agent}:h?{opens:true}:null;
}
renderer.domElement.addEventListener('pointerdown',e=>{if(e.button!==0||!e.isPrimary)return;const now=performance.now(),last=backGesture;if(last&&now-last.at<700&&Math.hypot(e.clientX-last.x,e.clientY-last.y)<12)return;const level=viewLevel();backGesture={at:now,x:e.clientX,y:e.clientY,level,target:backTarget(e,level),room:false};});
renderer.domElement.addEventListener('pointerup',e=>{if(e.officeRoomSelection&&backGesture)backGesture.room=true;});
function stepBack(level){if(mode==='concourse'){showOffice();return;}if(level==='room')showOffice();else if(level==='view')setView('office');}
renderer.domElement.addEventListener('dblclick',e=>{clearTimeout(figureClickTimer);if(mode==='concourse'&&currentOfficeDestination==='dashboard'){const h=hit(e,officeBuilding.pickables());if(!h?.object.userData.officeDestination)showOffice();backGesture=null;return;}if(mode==='concourse'&&currentOfficeDestination==='reception'){const h=hit(e,officeBuilding.pickables());if(backGesture?.target?.concierge||h?.object.userData.officeClerk){$('chat').hidden=true;restoreTeamChat();}else showOffice();backGesture=null;return;}const recent=backGesture&&performance.now()-backGesture.at<1200?backGesture:null,level=recent?recent.level:viewLevel(),g=recent||{level,target:backTarget(e,level),room:false};backGesture=null;if(g.room||level==='office')return;if(g.target?.agent)return follow(g.target.agent);if(g.target)return;stepBack(level);});
for(const v of WALL_VIEWS)$(v+'-view').onclick=()=>state&&setView(v);$('home-view').onclick=()=>setView('office');$('board-view').onclick=()=>setView('board');$('prev-page').onclick=()=>{page--;syncBoard()};$('next-page').onclick=()=>{page++;syncBoard()};

world.append($('chat'));
let chatAnchor=null,conciergeOpen=false;
function openChat(name){restoreTeamChat();selected=name;frameAgent(name,true);following=null;const figure=figures.get(name);figure.g.updateWorldMatrix(true,true);chatAnchor=new THREE.Box3().setFromObject(figure.g);lastHistory='';chatHeadKey='';$('chat').hidden=false;renderChat();positionChat();const history=$('chat-history');history.scrollTop=history.scrollHeight;$('chat-input').focus({preventScroll:true})}
$('close-chat').onclick=()=>{selected=null;$('chat').hidden=true;if(conciergeOpen)restoreTeamChat();};
// The header says who this is and what they are doing now; the working bar above the composer names the live run's
// current phase. Stop shows only while a run is live; the workstation is the secondary way in.
let chatRun=null,chatSending=false,chatHeadKey='';
function renderChat(){if(!selected||!state)return;const a=state.agents.find(a=>a.name===selected);if(!a)return;const run=state.runs.findLast(r=>r.agent===a.name&&['running','queued'].includes(r.status)),limit=run?.configuration?.turn_limit;chatRun=run||null;
 const activity=run?(run.cancel?'Stopping after the current model call':run.status==='queued'?'Queued':`Working · step ${run.steps||0}${limit?' of '+limit:''}`):a.state==='walking'?'Walking to the next workstation':a.activity;
 const working=run?(run.cancel?'Stopping after the current model call':run.status==='queued'?'Queued':run.activity||'Working'):a.state==='walking'?'Walking to the next workstation':'';
 const blocked=!!figures.get(a.name)?.blocked;
 const head=JSON.stringify([a.name,a.role,a.color,activity,working,!!run,!!run?.cancel,a.busy,a.state,chatSending,blocked,a.usage]);
 if(head!==chatHeadKey){chatHeadKey=head;
  $('chat').style.setProperty('--speaker-color',a.color);$('chat-avatar').innerHTML=avatar(a.name,esc(a.color));$('chat-name').textContent=a.name;$('chat-role').textContent=a.role;
  $('chat-activity').innerHTML=`<i class="${run?'live':a.state==='walking'?'moving':''}" aria-hidden="true"></i>${esc(activity)}`;$('stop-run').hidden=!run||!!run.cancel;
  $('chat-usage').hidden=!a.usage;$('chat-usage').innerHTML=agentUsageLine(a.usage);$('chat-usage').title=agentUsageTitle(a.name,a.usage);
  $('chat-state').hidden=!working;$('chat-state').innerHTML=working?`<span><b>${esc(a.name)}</b> · ${esc(working)}…</span><progress aria-label="${esc(working)}"></progress>`:'';
  let issue=$('chat-issue');if(!issue){issue=document.createElement('div');issue.id='chat-issue';issue.className='chat-issue';$('chat-state').insertAdjacentElement('afterend',issue);}
  issue.hidden=!blocked;issue.innerHTML=blocked?`<span>Handling an issue · nothing is needed from you</span><button type="button" id="chat-issue-open">What’s happening?</button>`:'';
  if(blocked)$('chat-issue-open').onclick=()=>showTeamIssue();
  $('chat-form').classList.toggle('sending',chatSending);$('chat-input').readOnly=chatSending;$('chat-form').querySelector('button.primary').disabled=chatSending;
 }
 const history=officeData.history(a.name),key=JSON.stringify([history.version,history.entries.length,history.loaded,history.error,a.queued_entries,a.role,a.color,state.runs.filter(r=>r.agent===a.name).map(r=>[r.id,r.status])]);if(key!==lastHistory){lastHistory=key;const el=$('chat-history'),bottom=el.scrollHeight-el.scrollTop-el.clientHeight<80;renderChatHistory(el,{...a,history:history.entries},state.runs,(state.project?.id||'')+':'+a.name,{agents:state.agents,tasks:state.tasks,avatar,loading:!history.loaded&&!history.error,error:history.error});if(bottom||!history.entries.length)el.scrollTop=el.scrollHeight}}
$('stop-run').onclick=handle(async()=>{if(!chatRun)return;await api('stop',{id:chatRun.id});await pollOnce()});
$('visit-screen').onclick=()=>{if(selected)openWorkstation(selected)};
function fitChatInput(){const input=$('chat-input');input.style.height='auto';input.style.height=Math.min(input.scrollHeight+2,140)+'px'}
$('chat-form').onsubmit=handle(async e=>{e.preventDefault();const message=$('chat-input').value.trim();if(!message||chatSending)return;chatSending=true;renderChat();try{const sent=await api('chat',{agent:selected,message});$('chat-input').value='';fitChatInput();projectUI.clearChat();if(sent.queued)toast(selected+' is busy: your message is queued and read when the current run ends.');await pollOnce()}finally{chatSending=false;renderChat()}});
$('chat-input').oninput=fitChatInput;
$('chat-input').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('chat-form').requestSubmit()}};
const teamSubmit=$('chat-form').onsubmit,teamKeydown=$('chat-input').onkeydown,teamStop=$('stop-run').onclick;
function restoreTeamChat(){conciergeOpen=false;if(!document.getElementById('concierge-new'))return;document.getElementById('concierge-new').remove();document.getElementById('concierge-directory').remove();const panel=$('chat');$('workspace').classList.remove('concierge-dock');$('workspace').setAttribute('aria-label','The workspace');panel.classList.remove('concierge-chat');panel.style.removeProperty('left');panel.style.removeProperty('top');panel.style.removeProperty('right');panel.style.removeProperty('width');panel.style.removeProperty('max-height');world.append(panel);$('chat-form').onsubmit=teamSubmit;$('chat-input').onkeydown=teamKeydown;$('stop-run').onclick=teamStop;$('profile').hidden=false;$('tools').hidden=false;$('visit-screen').hidden=false;const tray=$('chat-form').querySelector('.attachment-tray');if(tray)tray.hidden=false;$('chat-input').placeholder='Give your teammate a task…';$('chat-input').readOnly=false;$('chat-input').disabled=false;$('chat-form').querySelector('button.primary').disabled=false;}
function openConcierge(){
 restoreTeamChat();selected=null;conciergeOpen=true;const panel=$('chat');panel.style.setProperty('--speaker-color','#88a9cf');panel.classList.add('concierge-chat');$('workspace').classList.add('concierge-dock');$('workspace').setAttribute('aria-label','Concierge conversation');$('workspace').append(panel);panel.hidden=false;
 $('chat-avatar').innerHTML=avatar('Concierge','#88a9cf');$('chat-name').textContent='Concierge';$('chat-role').textContent='Reception';$('chat-activity').textContent='Available';$('chat-usage').hidden=true;$('chat-state').hidden=true;$('stop-run').hidden=true;$('profile').hidden=false;$('tools').hidden=true;$('visit-screen').hidden=true;const issue=$('chat-issue');if(issue)issue.hidden=true;
 const tray=$('chat-form').querySelector('.attachment-tray');if(tray)tray.hidden=true;$('chat-input').placeholder='Ask about projects, rooms or decisions…';
 const icons=panel.querySelector('.chat-icons');icons.insertAdjacentHTML('afterbegin','<button type="button" id="concierge-directory" aria-label="Explore projects" title="Explore projects"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h7l2 2h9v10H3z"/><circle cx="15" cy="13" r="2.5"/><path d="m17 15 2 2"/></svg></button><button type="button" id="concierge-new" aria-label="New conversation" title="New conversation"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19h4l10-10-4-4L4 15zM12.5 6.5l4 4M13 19h7"/></svg></button>');
 $('concierge-directory').onclick=()=>officeNavigation.reception();
 fetch('/api/concierge-profile').then(r=>r.ok?r.json():null).then(a=>{if(a&&conciergeOpen&&!panel.hidden)$('chat-role').textContent=a.role;}).catch(()=>{});
 mountConcierge(panel,{api,avatar,getFloorId:()=>roomsScene.floorId,getRole:()=>$('chat-role').textContent,archive:id=>officeNavigation.archive(id),enterRoom:handle(async id=>{panel.hidden=true;await navigateRoom(id);})});$('chat-input').focus({preventScroll:true});
}
// A teammate's profile. Opened from a Connections row (back), saving returns to Connections.
function showAgentProfile(name,{back=false}={}){
 const a=state.agents.find(a=>a.name===name),projectId=state.project?.id;if(!a)return;
 openModal(`${a.name}’s profile`,agentUsageSection(a.name,a.usage)+field('Role / responsibility','role',a.role)+area('Identity and working style','personality',a.personality)+`<section class="profile-model"><div class="section-kicker">MODEL ASSIGNMENT</div>${modelSelectorMarkup('agent')}<label class="field">Maximum turns (empty uses the room’s limit · ${state.config.turn_limit??50})<input id="agent-turn-limit" type="number" min="1" max="1000" value="${a.turn_limit??''}"></label></section><div class="actions">${back?'<button id="profile-back" type="button">Back to Connections</button>':''}<button id="save-profile" class="primary">Save profile</button></div>`);
 const epoch=modalEpoch,root=$('agent-selector'),valid=()=>epoch===modalEpoch&&root.isConnected,selector=mountModelSelector({prefix:'agent',getState:()=>state,api,poll:pollOnce,endpointId:a.endpoint_id||'',model:a.model||'',reasoning:a.reasoning||'',inherit:true});
 $('save-profile').onclick=handle(async()=>{const selection=selector.value();await api('agent',{project_id:projectId,agent:a.name,role:$('role').value,personality:$('personality').value,...selection,turn_limit:$('agent-turn-limit').value?Number($('agent-turn-limit').value):null});if(state?.agents?.find(x=>x.name===a.name)?.busy)toast(a.name+' keeps working: the current run continues on the new model from its next turn.');if(!valid())return;if(back){await pollOnce();if(valid())connections.show({keep:true,focus:'room-agents'});return}$('modal').close();await pollOnce()});
 if(back)$('profile-back').onclick=()=>connections.show({keep:true,focus:'room-agents'});
}
async function showConciergeProfile(){
 const response=await fetch('/api/concierge-profile'),a=await response.json();if(!response.ok)throw Error(a.error||'Could not load the concierge profile.');if(!conciergeOpen)return;
 openModal('Concierge profile','<div data-no-attachments></div>'+field('Role / responsibility','role',a.role)+area('Identity and working style','personality',a.personality)+`<section class="profile-model"><div class="section-kicker">MODEL ASSIGNMENT</div>${modelSelectorMarkup('concierge-agent')}<label class="field">Maximum turns (empty uses the office limit · ${a.defaults.turn_limit})<input id="concierge-turn-limit" type="number" min="1" max="1000" value="${a.turn_limit??''}"></label></section><div class="actions"><button id="save-concierge-profile" class="primary">Save profile</button></div>`);
 const epoch=modalEpoch,root=$('concierge-agent-selector'),valid=()=>epoch===modalEpoch&&root.isConnected;
 const officeState=()=>({...state,config:{...state.config,...state.config.initial_defaults}});
 const selector=mountModelSelector({prefix:'concierge-agent',getState:officeState,api,poll:pollOnce,endpointId:a.endpoint_id||'',model:a.model||'',reasoning:a.reasoning||'',inherit:true,defaultLabel:'Office default'});
 $('save-concierge-profile').onclick=handle(async()=>{const saved=await api('concierge-profile',{role:$('role').value,personality:$('personality').value,...selector.value(),turn_limit:$('concierge-turn-limit').value?Number($('concierge-turn-limit').value):null});if(!valid())return;$('chat-role').textContent=saved.role;document.querySelectorAll('#concierge-log .chat-entry.agent .role').forEach(role=>role.textContent=saved.role);$('modal').close();});
}
$('profile').onclick=handle(()=>conciergeOpen?showConciergeProfile():showAgentProfile(selected));
$('tools').onclick=()=>{if(!Array.isArray(state.write_tools))return toast('The office did not report which tools change files. Reload the office.');if(!state.tool_access||!state.run_labels)return toast('The office did not report where each tool is sent. Restart the office.');const a=state.agents.find(a=>a.name===selected),managerExcluded=new Set(state.write_tools),access=state.tool_access[a.name];if(!access)return toast(`The office did not report where ${a.name}’s tools are sent. Restart the office.`);const runs=kinds=>kinds.map(k=>state.run_labels[k]||k).join(', ');openModal(`${a.name}’s tools`,`<p class="hint">Permissions are checked before every action. File tools stay inside this project. Command execution requires an OS sandbox. Each tool lists the runs that send it to ${esc(a.name)}’s model; a tool is never described to a run that does not send it.</p>`+Object.entries(state.tool_meta).map(([id,[name,description]])=>{const x=access[id];if(!x)throw Error(`The office did not report where ${id} is sent. Restart the office.`);const never=!x.runs.length,always=!never&&x.always.length===x.runs.length,restricted=never||always,note=never?(a.name==='Theo'&&managerExcluded.has(id)?'Theo coordinates the team; implementation and publishing belong to specialists.':`Not part of ${a.name}’s role: no run sends it.`):always?`Always included in ${runs(x.always)}.`:`Sent in ${runs(x.runs)}${x.always.length?` (always in ${runs(x.always)})`:''}.`;return `<label class="tool-option"><input type="checkbox" value="${esc(id)}" ${always||(!never&&a.tools.includes(id))?'checked':''} ${restricted?'disabled':''}><span>${esc(name)}<small>${esc(description)}</small><small>${esc(note)}</small></span></label>`}).join('')+'<div class="actions"><button id="save-tools" class="primary">Save permissions</button></div>');$('save-tools').onclick=handle(async()=>{await api('agent',{agent:a.name,tools:[...$('modal-body').querySelectorAll('input:checked')].map(x=>x.value)});$('modal').close();await pollOnce()})};

let roomNavigationRevision=0,roomNavigationPending=0,roomNavigationSerial=Promise.resolve();
// A click on a room shows at once that the office goes there (0350): its label says Entering… with a spinning wheel,
// the camera starts toward its place and the help line names it. The room appears when its state arrives; a failure
// puts the label and the office view back, and the toast (handle) says why.
function enteringRoom(id){const title=state?.projects?.find(p=>p.id===id)?.title||'the room',slot=roomsScene.slots.get(id);roomsScene.entering(id);$('view-help').textContent=`Entering ${title}…`;if(roomsScene.overview&&slot!==undefined){const target=roomPosition(slot);cameraGoal={position:target.clone().add(new THREE.Vector3(20,22,27).multiplyScalar(Math.max(1,1.2/camera.aspect))),target,duration:1100,world:true};}}
function navigateRoom(id){if(!roomNavigationPending&&id===state?.project?.id){setView('office');return Promise.resolve(true)}const revision=++roomNavigationRevision;roomNavigationPending=revision;enteringRoom(id);const task=roomNavigationSerial.catch(()=>{}).then(async()=>{if(revision!==roomNavigationRevision)return false;let arrived=false;try{await api('project',{id});if(revision!==roomNavigationRevision)return false;await pollOnce({navigation:revision});arrived=revision===roomNavigationRevision&&state?.project?.id===id;return arrived;}finally{if(roomNavigationPending===revision)roomNavigationPending=0;if(revision===roomNavigationRevision){roomsScene.entering(null);if(!arrived&&roomsScene.overview)showOffice();}}});roomNavigationSerial=task;return task;}
function createRoom(payload){const revision=++roomNavigationRevision;roomNavigationPending=revision;const task=roomNavigationSerial.catch(()=>{}).then(async()=>{try{return await api('project',payload)}finally{if(roomNavigationPending===revision)roomNavigationPending=0}});roomNavigationSerial=task;return task;}
const roomPause=createRoomPause({api,poll:pollOnce,getState:()=>state,toast,openModal,handle}),workspacePanel=createWorkspacePanel();
const roomStats=createRoomStats({getState:()=>state});
let projectUI=createProjectUI({getState:()=>state,api,poll:pollOnce,openModal,toast,handle,openChat,openModelDefaults:showTeamDefaults,onSelect:navigateRoom,onCreate:createRoom,closeRoom,reopenRoom,pauseRoom:roomPause.toggle,onSwitch:()=>{selected=null;lastBell=null;page=0;$('chat').hidden=true;}});
const connections=createConnections({getState:()=>state,api,poll:pollOnce,openModal,toast,handle,modalEpoch:()=>modalEpoch,openProfile:name=>showAgentProfile(name,{back:true})});
function newProject(){projectUI.create();}
$('room-settings').onclick=()=>projectUI.roomSettings();$('new-project').onclick=newProject;$('start-project').onclick=newProject;
$('project-switch').onclick=()=>projectUI.toggle();
// The power unit's Pick another endpoint, Room settings and the startup dialog open Connections at the room's model.
function showTeamDefaults(){showEndpoints({focus:'room-model',discover:true});}

function showTask(id,technical=false){
 const customerTask=state.tasks.find(t=>t.id===id);if(!technical&&customerTask?.state==='done'&&customerTask?.delivery_id)return showAcceptedDelivery(customerTask.delivery_id);if(!technical&&customerTask?.customer_status?.action==='decide')return showCustomerDialogue(customerTask);
 const t=id?state.tasks.find(t=>t.id===id):null,owners=state.agents.filter(a=>a.name!=='Cleo').map(a=>a.name);
 const edit=field('Title','task-title',t?.title)+`<div class="row"><label class="field">Responsible agent<select id="task-owner">${options(owners,t?.owner||'Linus')}</select></label><label class="field">State<select id="task-state">${options(t?state.columns:['backlog','todo'],t?.state||'todo')}</select></label></div>`+`<label class="field">Deliverable type<select id="deliverable-type">${options(['application','design','document'],t?.deliverable_type||'application')}</select></label>`+`<div id="cancellation-field" ${t?.state==='cancelled'?'':'hidden'}>`+area('Why is this task cancelled?','cancellation-reason',t?.cancellation?.reason||'')+'</div>'+area('Context / description','task-context',t?.context)+area('Problem to solve','task-problem',t?.problem)+field('Dependencies (task IDs, comma separated)','task-deps',t?.dependencies.join(', '))+field('Responsible people (comma separated)','task-people',t?.people.join(', '))+(t?area('Solution / deliverable','task-solution',t.solution)+area('Human review instructions','task-instructions',t.review_instructions):'')+`<div class="actions"><button id="save-task" class="primary">${t?'Save changes':'Create task'}</button></div>`;
 const reportPath=t?.evidence?.find(e=>e.kind==='file'&&/\.md$/i.test(e.path||''))?.path;const preview=t?`<div class="actions"><button class="open-project-folder">Open project folder ↗</button><a class="download-project" href="/api/archive?project_id=${encodeURIComponent(state.project.id)}" download>Download ZIP ↓</a></div><div class="review-box"><b>${t.deliverable_type==='document'?'Supporting work':'The result'}</b>${t.preview?`<p>${esc(t.review_instructions||'Take a look at the result. The team handles technical checks.')}</p><button id="try-preview">▶ Try it out</button> <a href="${previewURL(t)}" target="_blank" rel="noopener">Open in new tab ↗</a><div id="preview-slot"></div>${t.program?programPanel(t.program,t.id):''}`:t.program?programPanel(t.program,t.id):reportPath?'<button id="read-task-report">Read report</button><div id="task-report" class="rich-text"></div>':'<p class="hint">The team has not attached a visual result to this task.</p>'}<div class="actions" id="decision-actions"></div></div>`:'';
 const review=t?.review?`<details class="task-section"><summary>Internal QA record <span class="badge" id="review-status">${esc(t.review.status)}</span></summary><div class="long-text rich-text" id="review-content">${markdown(t.review.text||'The reviewer will inspect the saved files.')}</div>${t.state==='review'?'<button id="run-qa">Run QA again</button>':''}</details>`:'';
 const evidence=t?.evidence?.length?`<details class="task-section"><summary>Saved evidence (${t.evidence.length})</summary><p class="long-text">${t.evidence.map(e=>esc(e.path||e.result)).join('<br>')}</p></details>`:'';
 openModal(t?t.title:'A concrete next step.',t?`<div class="task-meta"><span class="badge">${esc(t.customer_status?.label||t.state)}</span> &nbsp; #${t.id} · ${esc(t.owner)}<br>Created ${esc(t.created)} · Modified ${esc(t.modified)}</div><div id="customer-next-step"></div><div id="task-brief"></div>${t.implementation_task?`<p>Design accepted. Engineering continues in <button id="follow-implementation">task #${t.implementation_task} ↗</button>.</p>`:''}${t.state==='cancelled'?`<section class="cancellation-box"><b>Why this task was cancelled</b><div class="rich-text">${markdown(t.cancellation?.reason||'No reason was recorded for this older cancellation.')}</div>${t.cancellation?`<small>${esc(t.cancellation.actor)} · ${esc(new Date(t.cancellation.time).toLocaleString())}${t.cancellation.recovered?' · recovered from saved context':''}</small>`:''}</section>`:''}${t.state==='cancelled'?'':preview}<details class="task-section technical-record"><summary>Team activity & technical details</summary>${t.error?`<p class="error-text">${esc(t.error)}</p>`:''}<div id="task-live"></div>${review}${evidence}<details class="task-section"><summary>Context & solution</summary><div class="long-text rich-text">${markdown([t.context,t.problem,t.solution].filter(Boolean).join('\n\n')||'No details yet.')}</div></details><details class="task-section"><summary>Edit task details</summary><div class="task-edit">${edit}</div></details></details>`:edit,t?'TASK DETAIL':'THE SHARED BOARD');
 if(t)mountTaskExperiments($('modal-body'),{projectId:state.project.id,taskId:t.id});
 if($('follow-implementation'))$('follow-implementation').onclick=()=>showTask(t.implementation_task);$('task-state').onchange=()=>{$('cancellation-field').hidden=$('task-state').value!=='cancelled'};taskModalId=t?.id||null;renderRevision();document.querySelectorAll('.open-project-folder').forEach(b=>b.onclick=handle(()=>api('open-folder')));
 $('save-task').onclick=handle(async()=>{const d={cancellation_reason:$('cancellation-reason').value,deliverable_type:$('deliverable-type').value,title:$('task-title').value,owner:$('task-owner').value,context:$('task-context').value,problem:$('task-problem').value,state:$('task-state').value,people:$('task-people').value.split(',').map(x=>x.trim()).filter(Boolean),dependencies:$('task-deps').value.split(',').map(x=>x.trim()).filter(Boolean).map(Number)};if(t)Object.assign(d,{id:t.id,solution:$('task-solution').value,review_instructions:$('task-instructions').value});await api('task',d);$('modal').close();await pollOnce()});
 bindProgramPanels($('modal'));
 if($('try-preview'))$('try-preview').onclick=()=>{$('preview-slot').innerHTML=`<iframe title="Project preview" class="preview-frame" ${PREVIEW_FRAME} src="${previewURL(t)}"></iframe>`};
 if($('read-task-report'))$('read-task-report').onclick=handle(async()=>{const output=$('task-report'),projectId=state.project.id;const r=await fetch('/api/artifact-text?project_id='+encodeURIComponent(projectId)+'&path='+encodeURIComponent(reportPath));if(!r.ok)throw Error('Report is unavailable.');const text=await r.text();if(output?.isConnected&&output===$('task-report')&&state.project?.id===projectId)output.innerHTML=markdown(text)});bindDecision(t);
}
function bindDecision(t){
 const actions=$('decision-actions');if(!actions||!t)return;
 const status={...(t.customer_status||{label:t.state,owner:t.owner,action:'none',message:'The team is handling this work.'})};
 const concrete=taskNextStep(t,state.tasks,state.runs);if(status.action==='none'&&concrete)Object.assign(status,concrete);
 if($('task-brief')){ const brief=$('task-brief'),openNotes=new Set([...brief.querySelectorAll('details[data-brief-note][open]')].map(d=>d.dataset.briefNote)); brief.innerHTML=taskBrief(t,state.tasks,state.runs,markdown,{fileURL:projectFileURL}); brief.querySelectorAll('details[data-brief-note]').forEach(d=>{if(openNotes.has(d.dataset.briefNote))d.open=true}); brief.querySelectorAll('[data-brief-task]').forEach(b=>b.onclick=()=>showTask(Number(b.dataset.briefTask))); }
 if($('customer-next-step'))$('customer-next-step').innerHTML=`<section class="customer-next-step ${status.action==='decide'?'customer-decision':''}"><div class="section-kicker">${status.action==='decide'?'YOUR NEXT STEP':'NEXT STEP · '+esc(status.owner)}</div><h3>${esc(status.label)}</h3><p>${esc(status.message)}</p>${status.action==='none'?'<small>We’ll update this ticket as work progresses.</small>':''}</section>`;
 actions.innerHTML=status.action==='decide'?'<button id="request-changes">Request changes</button><button id="approve" class="primary">Approve & finish</button>':'<span class="hint">The next step belongs to '+esc(status.owner)+'.</span>';
 if($('run-qa')){$('run-qa').disabled=['pending','running'].includes(t.review?.status);$('run-qa').onclick=handle(async()=>{await api('review',{id:t.id});await pollOnce();showTask(t.id);toast('Riley will run QA and report the evidence.')})}
 if($('approve'))$('approve').onclick=handle(async()=>{await api('task',{id:t.id,state:'done'});$('modal').close();await pollOnce();if(state.tasks.find(x=>x.id===t.id)?.delivery_id)showAcceptedDelivery(state.tasks.find(x=>x.id===t.id).delivery_id);else toast('Task approved. Nicely done.')});
 if($('request-changes'))$('request-changes').onclick=()=>{openModal('What needs to change?',area('Feedback for the responsible agent','feedback')+'<div class="actions"><button id="send-feedback" class="primary">Send back to To do</button></div>');$('send-feedback').onclick=handle(async()=>{await api('changes',{id:t.id,feedback:$('feedback').value});await pollOnce();showTask(t.id);toast('Changes recorded. The owner and reviewer will discuss them before implementation.')})};
}
const revisionLabels={architecture_review:'Architect resolving the technical approach',queued:'Queued for discussion',discussing:'Owner + reviewer discussing',queued_implementation:'Discussion complete · implementation queued',implementing:'Implementing changes',bringing_to_board:'Bringing changes to the board',reviewing:'Riley is reviewing the revision',approved:'Approved by you',ready:'Ready for your decision',failed:'Needs attention',stopped:'Stopped',recorded:'Earlier feedback'};
function renderRevision(){
 if(!taskModalId||!$('modal').open||!$('task-live'))return;
 const t=state.tasks.find(t=>t.id===taskModalId);if(!t)return;
 const key=JSON.stringify([t.revisions,t.state,t.customer_status,t.review,t.evidence,t.context,t.problem,t.solution,t.review_instructions,t.dependencies,state.tasks.map(x=>[x.id,x.title,x.state,x.customer_status?.label]),state.runs.filter(r=>r.task_id===t.id).map(r=>[r.id,r.status,r.activity,r.result])]);if(key===revisionKey)return;revisionKey=key;bindDecision(t);
 const revisions=t.revisions||[];
 const expanded=new Set([...$('task-live').querySelectorAll('details[open]>summary')].map(el=>el.textContent));
 $('task-live').innerHTML=revisions.length?`<section class="revision-panel"><div class="revision-heading"><b>Change requests & QA feedback</b><span class="badge">${revisions.length} revision${revisions.length===1?'':'s'}</span></div>${revisions.slice().reverse().map((r,i)=>`<${i?'details':'section'} class="revision-entry">${i?`<summary>Revision ${r.number} · ${esc(revisionLabels[r.status]||r.status)}</summary>`:`<div class="revision-status" data-stage="${esc(r.status)}"><span class="status-dot"></span>Revision ${r.number} · ${esc(revisionLabels[r.status]||r.status)}</div>`}<div class="rich-text feedback-text">${markdown(r.feedback)}</div><small>${esc(r.author||'You')} requested changes · ${esc(r.owner)} owns implementation · Riley reviews${r.created?' · '+esc(new Date(r.created).toLocaleString()):''}${r.imported?' · recovered from saved history':''}</small><ol class="revision-timeline">${(r.timeline||[]).map(e=>`<li><b>${esc(e.agent)}</b> · ${esc(revisionLabels[e.stage]||e.stage)} <time>${time(e.time)}</time></li>`).join('')}</ol>${r.discussion?.length?`<details><summary>Owner–reviewer discussion</summary>${r.discussion.map(d=>`<div class="discussion-message"><b style="color:${color(d.agent)}">${esc(d.agent)}</b><div class="rich-text">${markdown(d.text)}</div></div>`).join('')}</details>`:''}${r.implementation?`<details><summary>What the owner changed</summary><div class="rich-text">${markdown(r.implementation)}</div></details>`:''}${r.review?`<details><summary>Review of this revision</summary><div class="rich-text">${markdown(r.review)}</div></details>`:''}</${i?'details':'section'}>`).join('')}</section>`:'<p class="hint">No revision history.</p>';
 $('task-live').querySelectorAll('details').forEach(d=>{if(expanded.has(d.querySelector('summary')?.textContent))d.open=true});
 if($('review-status'))$('review-status').textContent=t.review?.status||'Awaiting repair';
 if($('review-content')&&t.review?.text)$('review-content').innerHTML=markdown(t.review.text);
}
// Each preview site runs at the root of its own loopback origin (preview.py): the live workspace,
// and every saved build or approved design separately. Previews are therefore cross-origin to this
// page, which is what makes allow-same-origin safe here: it gives the app a real origin (ES modules,
// fetch to its own files, storage) but a frame can only escape its sandbox when it shares an origin
// with its parent. Never reuse these attributes for same-origin content.
const PREVIEW_FRAME='sandbox="allow-scripts allow-forms allow-same-origin allow-modals allow-pointer-lock allow-popups allow-downloads" allow="fullscreen; autoplay; gamepad"';
// One resolver for project paths: the longest site prefix in the server's map wins (a saved build or
// design runs on its own site). `entry` opens an index.html as its folder, as hosts serve it to routers,
// and refuses to fall back to the live site for a snapshot that has no site: never run the wrong copy.
function fileURL(path,{entry=false}={}){const sites=state.preview_sites||{},key=Object.keys(sites).filter(k=>k&&(path+'/').startsWith(k+'/')).sort((x,y)=>y.length-x.length)[0]??'';if(entry&&!key&&/^(accepted-builds|approved-designs)\//.test(path))throw Error(`No preview site is published for ${path}.`);const origin=sites[key];if(!origin)throw Error('The project preview site is unavailable.');const parts=(key?path.slice(key.length+1):path).split('/');if(entry&&parts.at(-1)==='index.html')parts[parts.length-1]='';return `${origin}/${parts.map(encodeURIComponent).join('/')}`}
function previewURL(t){return t.preview_url||fileURL(t.preview,{entry:true})}
// Non-web deliverables (programs.py): the human runs the published program in a sandboxed copy,
// with optional arguments and input, and sees exactly what it printed and produced.
function programPanel(program,taskId,source=''){return `<div class="program-panel" data-task="${taskId}" data-source="${esc(source)}"><p>${esc(program.instructions||'Run the program to try it.')}</p><code class="program-command">${esc(program.command)}</code><label>Arguments <input class="program-args" placeholder="optional, e.g. --level 2" autocomplete="off"></label><label>Input <textarea class="program-stdin" rows="3" placeholder="optional text typed into the program"></textarea></label><button class="primary program-run">▶ Run it</button><div class="program-output" hidden></div></div>`}
function programReport(r){if(r.error)return `<p class="program-status problem"><b>This program could not run here.</b></p><p class="hint">The team handles this; nothing is needed from you. The cause is recorded in the project events.</p>`;const status=r.timed_out?`Stopped after ${r.timeout_s} s`:r.exit_code===0?'Finished normally':`Ended with an error (exit code ${r.exit_code})`;const block=(label,text,open=true)=>text?`<details ${open?'open':''}><summary>${label}</summary><pre>${esc(text)}</pre></details>`:'';return `<p class="program-status ${r.exit_code===0&&!r.timed_out?'ok':'problem'}"><b>${esc(status)}</b> · ${esc(String(r.duration_s??0))} s</p>${block('Output',r.stdout)}${block('Messages',r.stderr,!r.stdout)}${(r.files||[]).length?`<details><summary>Files it produced (${r.files.length})</summary>${r.files.map(f=>`<p><code>${esc(f.path)}</code> · ${f.bytes} bytes</p>${f.text?`<pre>${esc(f.text)}</pre>`:''}`).join('')}</details>`:''}`}
function bindProgramPanels(root){root.querySelectorAll('.program-panel:not([data-bound])').forEach(panel=>{panel.dataset.bound='1';const projectId=state.project?.id,button=panel.querySelector('.program-run'),out=panel.querySelector('.program-output');button.onclick=handle(async()=>{button.disabled=true;button.textContent='Running…';try{const r=await api('program-run',{project_id:projectId,task_id:Number(panel.dataset.task),source:panel.dataset.source,args:panel.querySelector('.program-args').value,stdin:panel.querySelector('.program-stdin').value});out.hidden=false;out.innerHTML=programReport(r)}finally{button.disabled=false;button.textContent='▶ Run it'}})})}
const projectFileURL=path=>fileURL(path);
$('find-task').onclick=()=>{openModal('Find a task.',field('Search titles, owners, or states','task-search')+'<div id="task-results" style="max-height:50vh;overflow:auto"></div>');const render=()=>{const q=$('task-search').value.toLowerCase();$('task-results').innerHTML=state.tasks.filter(t=>`${t.title} ${t.owner} ${t.state}`.toLowerCase().includes(q)).map(t=>`<button class="project-choice" data-task-id="${t.id}">#${t.id} ${esc(t.title)}<small>${esc(t.owner)} · ${esc(t.state)}</small></button>`).join('')||'<p class="hint">No matching tasks.</p>';document.querySelectorAll('[data-task-id]').forEach(b=>b.onclick=()=>showTask(Number(b.dataset.taskId)))};$('task-search').oninput=render;render();$('task-search').focus()};
$('add-task').onclick=()=>state?.project?showTask():newProject();
$('clear-events').onclick=handle(async()=>{await api('clear');await pollOnce()});
$('help').onclick=()=>openModal('A team you can see and hear.',`<p>1. Create a project. Every workspace is saved in a separate folder.</p><p>2. Click Theo, the product manager, and describe a deliverable. Or create a task and assign it directly.</p><p>3. Click an agent to read its conversation and tool activity. Profile and tool controls are in the chat header.</p><p>4. Open the task board. Click a post-it for details; drag it between columns to postpone, queue, or cancel work.</p><p>5. Riley inspects completed work. Use <b>Try it out</b> on a review card, then approve or request changes.</p><p>Double-click an agent to follow. Double-click outside to go back one step: from a workstation, the board, the wall or a teammate you follow to the room, from the room to the office. In the office, click a room to enter it. Sound enables review chimes; Voice reads actual messages aloud using your browser’s voices.</p><p class="hint">Stopping prevents further tool actions; an in-flight model call may finish first. Completed file writes stay saved. Restarted runs wait in Backlog for you to resume.</p>`);
// Sound is the master switch: off, the office plays nothing, neither chimes nor voice. Voice keeps its own setting
// and reads agent messages aloud only while sound is on.
const headerTips=installHeaderTips(document.querySelector('header nav'),{delay:HOVER_DELAY});
function updateAudioButtons(){const s=$('sound'),v=$('voice');s.setAttribute('aria-pressed',String(sound));s.setAttribute('aria-label','Sound '+(sound?'on':'off'));s.dataset.tip=sound?'Sound on · chimes and voice can play':'Sound off · the office is silent';v.setAttribute('aria-pressed',String(voice));v.setAttribute('aria-label','Voice '+(voice?'on':'off'));v.dataset.tip=!voice?'Voice off · read agent messages aloud':sound?'Voice on · agent messages are read aloud':'Voice on · silent while sound is off';v.classList.toggle('muted',voice&&!sound);headerTips.refresh(s);headerTips.refresh(v);}
updateAudioButtons();document.addEventListener('pointerdown',()=>{if(!sound)return;try{audio??=new AudioContext()}catch(e){return}if(audio.state!=='running')audio.resume().catch(()=>{})});
$('sound').onclick=async()=>{sound=!sound;localStorage.setItem('office-sound',sound?'on':'off');if(!sound)window.speechSynthesis?.cancel();updateAudioButtons();if(sound){audio??=new AudioContext();await audio.resume();chime()}};
$('voice').onclick=()=>{if(!('speechSynthesis'in window))return toast('Speech synthesis is not supported in this browser.');voice=!voice;if(!voice)speechSynthesis.cancel();updateAudioButtons();if(state)state.agents.forEach(a=>(a.history_tail||[]).forEach(h=>spoken.add(h.id)))};
// The chime: the context is created on demand and resumed before every ring, because Safari and Chrome suspend an
// AudioContext that was created before a gesture or while the tab was in the background, and a suspended context plays nothing.
let chimes=0;
function chime(){if(!sound)return;try{audio??=new AudioContext()}catch(e){return}chimes++;const ring=()=>{[523.25,659.25,783.99].forEach((hz,i)=>{const o=audio.createOscillator(),g=audio.createGain();o.type='sine';o.frequency.value=hz;o.connect(g);g.connect(audio.destination);const t=audio.currentTime+i*.12;g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(.10,t+.02);g.gain.exponentialRampToValueAtTime(.001,t+1.2);o.start(t);o.stop(t+1.3)})};if(audio.state==='running')ring();else audio.resume().then(ring).catch(()=>{})}
if(window.__officeSpatialTest)window.__officeSpatialTest.sound={get on(){return sound},get chimes(){return chimes},get audio(){return audio?audio.state:'none'}};
const updateEventFeed=createEventFeed($('events'),e=>`<div class="meta"><b style="color:${color(e.agent)}">${esc(e.agent)}</b><time>${time(e.time)}</time></div><div class="rich-text">${e.kind==='error'?`<span class="error-era">${state.runs.some(r=>r.agent===e.agent&&r.status==='completed'&&r.finished>e.time)?'Earlier error · this agent has since completed a run':'Run failed · see agent chat'}</span>${esc(e.text)}`:e.kind==='tool'?esc(e.text.startsWith('Calling ')?e.text.split(' · ')[0]:e.text.split(' → ')[0]+' finished'):markdown(e.text)}</div>`,undefined,{loadEarlier:()=>officeData.olderEvents('events')});
// A check-in (kind 'checkin', from Theo or Mara) is a manager redirecting an owner's run: it names who checked in
// on whom (the task's owner, else the run's agent), carries an accent border and is never folded.
function checkinLabel(e){const owner=state.tasks.find(t=>t.id===e.task_id)?.owner||state.runs.find(r=>r.id===e.run_id)?.agent||'';return `Check-in · ${e.agent}${owner&&owner!==e.agent?' → '+owner:''}`;}
// A continued message (same speaker as the one before, within three minutes) shows no speaker pill of its own;
// its time, and its recipient when that changes, sit at the end of its first line.
const roleOf=name=>state?.agents.find(a=>a.name===name)?.role||'';
const avatar=(name,c)=>`<span class="avatar" style="--speaker-color:${c}" aria-hidden="true">${esc(name==='You'?'Y':String(name).slice(0,1))}</span>`;
// Room messages: every message names its speaker (a colour dot and the name; dimmer when it continues the
// previous one), the role only on the first of a group, neutral text, and a thin rail in the speaker's colour.
const updateRoomFeed=createEventFeed($('room-chat'),e=>{if(e.kind==='architecture'){const named=state.agents.some(a=>a.name===e.agent);return `<div class="msg" style="--speaker-color:${named?color(e.agent):'var(--accent)'}"><div class="meta">${named?`<b class="name">${esc(e.agent)}</b>`:''}<span class="checkin-label">Architecture${e.task_id?` · #${esc(e.task_id)}`:''}</span><time>${time(e.time)}</time></div><div class="rich-text room-message checkin-message">${markdown(e.text)}</div></div>`}if(e.kind==='checkin'){const c=color(e.agent);return `<div class="msg" style="--speaker-color:${c}"><div class="meta"><b class="name">${esc(e.agent)}</b><span class="checkin-label">${esc(checkinLabel(e).replace(/^Check-in · \S+ /,'Check-in '))}</span><time>${time(e.time)}</time></div><div class="rich-text room-message checkin-message">${markdown(e.text)}</div></div>`}const who=e.kind==='user'?'You':e.agent,c=e.kind==='user'?'var(--accent)':color(e.agent),to=e.recipient&&(!e.continued||e.recipientChanged)?`<span class="to">→ ${esc(e.recipient)}</span>`:'';return `<div class="msg" style="--speaker-color:${c}"><div class="meta"><b class="name${e.continued?' again':''}">${esc(who)}</b>${!e.continued&&roleOf(who)?`<span class="role">${esc(roleOf(who))}</span>`:''}${to}<time>${time(e.time)}</time></div><div class="rich-text room-message">${markdown(e.text)}</div><button class="message-toggle" type="button"></button></div>`},(node,e)=>node.classList.toggle('continued',!!e.continued),{loadEarlier:()=>officeData.olderEvents('room',SPOKEN)});
const GROUP_MS=3*60*1000;
function groupRoom(room){return room.map((e,i)=>{const p=room[i-1],continued=!!p&&!['checkin','architecture'].includes(e.kind)&&p.kind===e.kind&&p.agent===e.agent&&Date.parse(e.time)-Date.parse(p.time)<=GROUP_MS;return {...e,continued,recipientChanged:continued&&(e.recipient||'')!==(p.recipient||'')};});}
// Long room messages fold to five lines; the reader unfolds one to read it whole. The state lives on the
// feed item, which survives polling (event-feed.js re-renders only its contents).
const FOLD_LINES=6;
function foldRoomMessages(all=false){for(const item of $('room-chat').querySelectorAll('.feed-item:not(.checkin):not(.architecture)')){const body=item.querySelector('.room-message');if(!body)continue;if(!all&&item.dataset.measured===item._content)continue;item.dataset.measured=item._content;const line=parseFloat(getComputedStyle(body).lineHeight)||18,foldable=body.scrollHeight>line*FOLD_LINES+line/2;item.classList.toggle('foldable',foldable);const toggle=item.querySelector('.message-toggle');if(toggle)toggle.textContent=item.classList.contains('expanded')?'Show less ↑':'Show more ↓';}}
$('room-chat').addEventListener('click',e=>{const item=e.target.closest('.feed-item.foldable');if(!item||(e.target.closest('a')&&!e.target.closest('.message-toggle')))return;if(!e.target.closest('.message-toggle')&&item.classList.contains('expanded'))return;if(!item.classList.contains('expanded'))updateRoomFeed.hold();item.classList.toggle('expanded');delete item.dataset.measured;foldRoomMessages();});
new ResizeObserver(()=>foldRoomMessages(true)).observe($('room-chat'));
// Both feeds show the light state's newest events and the pages "Load earlier" fetched (office-data.js). The Room
// conversation shows the direct messages from the oldest event it shows on; the Direct messages panel shows them all.
// The repaint key is cheap: counts, last ids and statuses, never the events themselves.
function renderFeeds(){const room=officeData.events('room',SPOKEN),all=officeData.events('events'),key=[state.project?.id,state.events_total,state.events.at(-1)?.id,officeData.version,state.dms.map(d=>d.id+d.status).join(),state.runs.map(r=>r.id+r.status).join(),state.tasks.map(t=>t.id+t.owner).join()].join('|');if(key===lastFeed)return;lastFeed=key;
$('dms').innerHTML=state.dms.length?state.dms.slice().reverse().map(d=>`<div class="feed-item"><div class="meta"><b style="color:${color(d.sender)}">${esc(d.sender)}</b><span>→</span><b style="color:${color(d.recipient)}">${esc(d.recipient)}</b><time>${time(d.time)}</time></div><div class="rich-text">${markdown(d.text)}</div><small class="hint">${esc(d.status)}</small></div>`).join(''):'<div class="feed-empty"><span>⌁</span>A quiet room, ready for ideas.<br>Team conversations will appear here.</div>';
const spoken=room.list,signatures=new Set(spoken.map(e=>e.agent+'\n'+e.text));const items=groupRoom(spoken.concat(state.dms.filter(d=>!signatures.has(d.sender+'\n'+d.text)&&(!room.since||d.time>=room.since)).map(d=>({...d,id:'dm-'+d.id,agent:d.sender,kind:'agent'}))).sort((a,b)=>a.time.localeCompare(b.time)));updateRoomFeed(items,state.project?.id,room);foldRoomMessages();$('room-count').textContent=items.length;updateEventFeed(all.list,state.project?.id,all);$('dm-count').textContent=state.dms.length;$('event-count').textContent=state.events_total??state.events.length;}

// The name card's speech: a fresh check-in for 10 s, else the live bubble, else what the agent last said (shown on hover).
const CHECKIN_MS=10000;
function liveCheckin(f){return !!f.checkin&&f.checkin.until>performance.now();}
function setSpeech(f){const live=liveCheckin(f),speech=live?f.checkin.text:plain(f.data.bubble)||f.lastSaid;f.bubble.dataset.checkin=live?f.checkin.label:'';if(!speech)return;const text=speech.length>180?speech.slice(0,177)+'…':speech;if(f.bubble.textContent!==text)f.bubble.textContent=text;}
function resetProjectView(){projectUI.reset();consultWalks.clear();wallHover=null;seenCheckins.clear();checkinsPrimed=false;for(const f of figures.values())f.checkin=null;modalEpoch++;selected=null;following=null;lastBell=null;lastAttentionIds=null;lastAttentionSound=0;page=0;boardKey='';notesKey='';sessionKey='';currentScreenRun=null;lastHistory='';lastFeed='';spoken.clear();speechSynthesis.cancel();$('chat').hidden=true;$('chat-input').value='';$('modal').close();setView('office');}
// The state answers 304 when it has not changed since the copy here (its ETag): nothing is downloaded or parsed, and the
// page is brought up to date with the state it has (local changes such as a pause button's wheel settle as on any poll).
async function pollOnce({navigation=0}={}){if(roomNavigationPending&&navigation!==roomNavigationPending)return;const request=++stateRequest;const r=await fetch('/api/state',{cache:'no-store',headers:state&&stateTag?{'If-None-Match':stateTag}:{}}),same=r.status===304&&!!state;if(!r.ok&&!same)throw Error('Office server is unavailable');const next=same?state:await r.json();if((roomNavigationPending&&navigation!==roomNavigationPending)||(navigation&&navigation!==roomNavigationRevision)||request<stateApplied)return;stateApplied=request;if(!same)stateTag=r.headers.get('ETag')||'';const switched=state&&state.project?.id!==next.project?.id;state=next;const roomSlot=roomsScene.sync(state.projects,state.room_scenes,state.project?.id,state.agents),roomOffset=roomPosition(roomSlot),firstRoom=!roomPositioned;roomPositioned=true;const previousRoomOffset=activeRoom.position.clone();activeRoom.position.copy(roomOffset);if(!firstRoom&&!switched&&!roomsScene.overview&&!previousRoomOffset.equals(roomOffset)){const delta=roomOffset.clone().sub(previousRoomOffset);camera.position.add(delta);controls.target.add(delta);if(cameraGoal&&(cameraGoal.world||cameraGoal.started!==undefined)){cameraGoal.position.add(delta);cameraGoal.target.add(delta);cameraGoal.startTarget?.add(delta);}}if(firstRoom){camera.position.add(roomOffset);controls.target.add(roomOffset)}else if(switched){roomsScene.setOverview(false);resetProjectView();}window.officeLoaded=true;$('startup-error').hidden=true;$('project-switch').disabled=false;$('room-settings').disabled=!state.project;$('connection-state').innerHTML='<i class="status-dot"></i> Office connected';$('project-switch').innerHTML='<span class="room-name">'+esc(state.project?.title||'Create your first project')+'</span>';$('subtitle').textContent=state.project?.brief||'Five specialists. One shared workspace.';window.applyRoomTheme?.(state.project?.theme);projectUI.sync();officeNavigation.sync(roomsScene.floorId);syncOfficeBuilding();$('active-count').textContent=`${state.agents.filter(a=>a.busy).length} working · ${state.agents.length} teammates`;$('task-count').textContent=state.tasks.length;$('empty-hint').hidden=!!state.project;const lastSaid=new Map();for(const e of state.events)if(e.kind==='agent'&&e.agent)lastSaid.set(e.agent,e.text);
// The name card's last words: the newest room message in the state's events, else the office's `last_said` (the state
// holds the newest 300 events, 0350).
for(const a of state.agents){let f=figures.get(a.name);if(!f){f=figure(a);figures.set(a.name,f)}f.data=a;f.label.setAttribute('aria-label',`Talk to ${a.name}, ${a.role}`);const consulting=consultation(a),consultText=consulting&&!(a.state==='walking'||a.target||a.partner)?CONSULT_LABELS[consulting.kind]:'';f.label.innerHTML=`<i style="background:${a.color}"></i>${esc(a.name)}<small>${esc(consultText||(a.run_kind==='orchestration'?'Coordinating recovery':a.activity&&a.activity!=='Available'?a.activity:a.role))}</small>`;f.label.dataset.consulting=consultText?consulting.kind:'';f.lastSaid=plain(lastSaid.get(a.name)??a.last_said?.text??'');setSpeech(f);f.bubble.title='Open full conversation';f.label.dataset.activity=a.run_kind||a.state;for(const h of a.history_tail||[]){if(!spoken.has(h.id)){spoken.add(h.id);if(voice&&sound&&h.kind==='agent'){const u=new SpeechSynthesisUtterance(a.name+': '+plain(h.text));u.rate=1.05;speechSynthesis.speak(u)}}}}
// A check-in that arrives while the room is open shows on its speaker's name card for 10 s; one already present
// in a project's first state shows only for what remains of its 10 s.
for(const e of state.events){if(e.kind!=='checkin'||seenCheckins.has(e.id))continue;seenCheckins.add(e.id);const f=figures.get(e.agent),left=checkinsPrimed?CHECKIN_MS:CHECKIN_MS-(Date.now()-Date.parse(e.time));if(f&&left>0){f.checkin={text:plain(e.text),label:checkinLabel(e),until:performance.now()+left};setSpeech(f);}}checkinsPrimed=true;
roomsScene.setTemplate(activeRoom,new Set([posterWall.group,ring,noteSign,boardTitle,...columnAreas,roomDecor.group,...monitorFaces.values(),...postits,...[...figures.values()].flatMap(f=>[f.g,f.aura])]),themedMaterials);roomsScene.sync(state.projects,state.room_scenes,state.project?.id,state.agents);
const attentionIds=new Set((state.attention||[]).map(i=>i.id));if(lastAttentionIds&&[...attentionIds].some(id=>!lastAttentionIds.has(id))){chime();lastAttentionSound=performance.now();toast([...attentionIds].some(id=>!lastAttentionIds.has(id)&&!state.attention.find(i=>i.id===id)?.advisory)?'Theo has an update for you.':'Cleo has a question for you. Your reply is optional.');bellGroup.rotation.z=.2}lastAttentionIds=attentionIds;if(lastBell!==null&&state.bell>lastBell&&performance.now()-lastAttentionSound>1500){const rung=(state.events||[]).filter(e=>e.kind==='bell').pop();chime();lastAttentionSound=performance.now();bellGroup.rotation.z=.2;toast(rung?rung.agent+' rang the bell: #'+String(rung.text).replace(/^#?(\d+).*$/,'$1')+' is in Review. Riley checks it next.':'A task is in Review. Riley checks it next.')}lastBell=state.bell;deliveryDashboard.sync(state);syncBoard();syncWall();renderFeeds();renderChat();renderRevision();connections.refresh();renderSession();renderAttention();power.sync(state);renderProjectStatus();roomPause.render();renderCustomerDecision();if(firstRoom)showOffice();}
// Every 800 ms while the tab is visible, every 5 s while it is hidden; showing the tab polls at once.
async function poll(){clearTimeout(pollTimer);if(polling)return;polling=true;try{await pollOnce()}catch(e){$('connection-state').textContent='Disconnected · retrying…'}finally{polling=false}pollTimer=setTimeout(poll,document.hidden?5000:800)}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
const projected=new THREE.Vector3();
function projectWorld(p){projected.copy(p).project(camera);return {x:(projected.x+1)/2*world.clientWidth,y:(1-projected.y)/2*world.clientHeight,visible:projected.z<1&&projected.z>-1}}
function project(p){return projectWorld(p.clone().add(activeRoom.position))}
function positionChat(){
 const el=$('chat'),f=figures.get(selected);if(!f||el.hidden)return;
 const bounds=chatAnchor;if(!bounds)return;const points=[];
 for(const x of [bounds.min.x,bounds.max.x])for(const y of [bounds.min.y,bounds.max.y])for(const z of [bounds.min.z,bounds.max.z])points.push(projectWorld(new THREE.Vector3(x,y,z)));
 const xs=points.map(p=>p.x),ys=points.map(p=>p.y),rect={left:Math.min(...xs),right:Math.max(...xs),top:Math.min(...ys),bottom:Math.max(...ys)};
 // The panel stays above the view dock whenever that still leaves it a usable height.
 const w=world.clientWidth,margin=w<=760?16:12,gap=16,dock=document.querySelector('.view-tools')?.getBoundingClientRect(),dockTop=dock?.height?dock.top-world.getBoundingClientRect().top:Infinity,h=dockTop-2*margin>=420?Math.min(world.clientHeight,dockTop):world.clientHeight,width=Math.min(440,w-2*margin);
 el.style.width=width+'px';el.style.maxHeight=Math.max(0,h-2*margin)+'px';
 const right=rect.right+gap,left=rect.left-gap-width;
 let x,y;if(right+width<=w-margin&&right>=margin){x=right;y=Math.max(margin,Math.min(h-el.offsetHeight-margin,rect.top));}
 else if(left>=margin&&left+width<=w-margin){x=left;y=Math.max(margin,Math.min(h-el.offsetHeight-margin,rect.top));}
 else {x=Math.max(margin,Math.min(w-width-margin,(rect.left+rect.right-width)/2));const above=rect.top-gap-margin,below=h-margin-rect.bottom-gap;if(Math.max(above,below)<300){x=w-width-margin;y=Math.max(margin,(h-el.offsetHeight)/2);}else{const useAbove=above>=below;el.style.maxHeight=Math.min(580,useAbove?above:below)+'px';y=useAbove?rect.top-gap-el.offsetHeight:rect.bottom+gap;}}
 const nextLeft=Math.round(Math.max(margin,Math.min(w-width-margin,x)));let nextTop=Math.round(Math.max(margin,Math.min(h-el.offsetHeight-margin,y)));
 if(Math.abs((parseFloat(el.style.left)||0)-nextLeft)>=2)el.style.left=nextLeft+'px';if(Math.abs((parseFloat(el.style.top)||0)-nextTop)>=2)el.style.top=nextTop+'px';el.style.visibility='visible';
 el.dataset.figureBounds=JSON.stringify(rect);
}
let roomPositioned=false;
const roomsScene=createRoomsScene({scene,world,closed:{handle,reopen:id=>reopenRoom(id)},themes:{paint:(m,slot,name)=>paintMaterial(m,slot,name,anisotropy),decor:name=>buildDecor(name,{stations:deskStations(),anisotropy})},projectWorld,camera,canvas:renderer.domElement,activeRoom,blockers:()=>officeBuilding.pickables(),isInteractive:()=>mode==='office'||mode==='follow'||mode==='concourse',selectRoom:handle(async id=>{await navigateRoom(id)}),pauseRoom:(id,pause)=>handle(()=>roomPause.toggle(id,pause))()});
const officeBuilding=createOfficeBuilding(scene);
const officeNavigation=createOfficeNavigation({world,getState:()=>state,api,poll:pollOnce,openModal,handle,toast,showOffice,enterRoom:navigateRoom,visit:visitOfficeDestination,travel:travelOfficeFloor,getFloorId:()=>roomsScene.floorId});
function syncOfficeBuilding(){
 const floor=state?.office?.floors.find(f=>f.id===roomsScene.floorId);
 const projects=(state?.projects||[]).filter(p=>!p.closed&&p.floor_id===roomsScene.floorId);
 officeBuilding.sync(floor,projects,roomsScene.overview,state.office?.floors||[],state.office?.rooms||{},state.projects||[]);
}
if(window.__officeSpatialTest)Object.assign(window.__officeSpatialTest,{roomsScene,activeRoom,officeBuilding,officeNavigation,seatOnCouch,visitOfficeDestination,showOffice});
// Every room is drawn in its own theme's light: the other rooms of each theme that differs from this room's get a pass
// of their own (all of them while this room is darker than the others, in an outage).
function roomPasses(){
 const byTheme=new Map();for(const r of roomsScene.rooms.values()){
  if(!r.g.visible||!r.theme)continue;
  const lighting=r.power?.dark?(r.power.kind==='brownout'?'brownout':'outage'):r.paused?'paused':'lit',key=r.theme+':'+lighting;
  if(lighting==='lit'&&power.level===1&&r.theme===roomTheme)continue;
  if(!byTheme.has(key)){
   const day={...power.dayOf(r.theme)};
   if(lighting==='brownout'){day.ambient=THREE.MathUtils.lerp(.6,day.ambient,.35);day.sun*=.35;day.fill=THREE.MathUtils.lerp(.3,day.fill,.35);day.sky=new THREE.Color('#5a6b84').lerp(day.sky,.35);day.ground=new THREE.Color('#151b24').lerp(day.ground,.35);}
   else if(lighting!=='lit'){day.ambient=.6;day.sun=0;day.fill=.25;day.sky=new THREE.Color(lighting==='paused'?'#a2a5a1':'#6c83a7');day.ground=new THREE.Color('#11171b');day.fillColor=new THREE.Color('#627082');}
   byTheme.set(key,{theme:key,groups:[],day});
  }
  byTheme.get(key).groups.push(r.g);
 }
 const passes=[...byTheme.values()];
 if(officeBuilding.group?.visible)passes.push({theme:'concourse',groups:[officeBuilding.group],day:power.dayOf(state.office?.floors.find(f=>f.id===roomsScene.floorId)?.theme||'atelier')});
 if(window.__officeSpatialTest)window.__officeSpatialTest.passes=passes.map(p=>p.theme);return passes;
}
// The office: every open room at a glance (a closed room has left it, the one being viewed included).
function showOffice(floorId){
 if(!state?.projects)return;
 const chosen=typeof floorId==='string'?floorId:(roomsScene.floorId||state.project?.floor_id);
 setView('office');roomsScene.setOverview(true);if(chosen)roomsScene.setFloor(chosen);
 officeNavigation.sync(roomsScene.floorId);syncOfficeBuilding();
 $('home-view').classList.remove('active');$('view-help').textContent='Choose a floor · Click a room or visit Reception · Drag to rotate · Right-drag to pan · Scroll to zoom';
 selected=null;$('chat').hidden=true;following=null;mode='office';controls.enabled=true;controls.enableRotate=true;controls.mouseButtons.LEFT=THREE.MOUSE.ROTATE;
 const shown=state.projects.filter(p=>(!p.closed||p.id===state.project?.id)&&p.floor_id===roomsScene.floorId);
 const floorIndex=state.office?.floors.findIndex(f=>f.id===roomsScene.floorId)??0;
 const positions=shown.map(p=>roomPosition(p.office_slot)),rows=Math.max(1,...positions.map(p=>Math.round(-p.z/24)+1));
 const center=new THREE.Vector3(45,Math.max(0,floorIndex)*12,-23),width=119,depth=74;
 // Fit the actual floor bounds into the space between navigation and dock, for any aspect ratio.
 const direction=new THREE.Vector3(0,1.8,1).normalize(),probe=camera.clone(),corners=[];
 for(const x of [-14,104])for(const y of [center.y,center.y+6])for(const z of [14,14-depth])corners.push(new THREE.Vector3(x,y,z));
 let low=20,high=800;for(let i=0;i<18;i++){
  const d=(low+high)/2;probe.position.copy(center).addScaledVector(direction,d);probe.lookAt(center);probe.updateMatrixWorld();
  const points=corners.map(p=>p.clone().project(probe));
  const top=1-2*90/Math.max(300,world.clientHeight),bottom=-1+2*115/Math.max(300,world.clientHeight);
  if(points.every(p=>p.x>-.93&&p.x<.93&&p.y<top&&p.y>bottom))high=d;else low=d;
 }
 const distance=high;controls.minDistance=1;controls.maxDistance=distance*1.08;controls.maxPolarAngle=Math.PI*.49;camera.far=Math.max(500,distance*4);camera.updateProjectionMatrix();
 cameraGoal={position:center.clone().addScaledVector(direction,distance),target:center,duration:1100,world:true};
}

let currentOfficeDestination=null,clerkFocus=null;
const officeMoveKeys=new Set();
function leaveOfficeDestination(){currentOfficeDestination=null;clerkFocus=null;$('room-settings').hidden=false;officeBuilding?.openLift(false);officeBuilding?.endGreeting();if(floorLeverDrag){if(officeBuilding?.powerStation)officeBuilding.powerStation.dragTarget=null;if(renderer.domElement.hasPointerCapture(floorLeverDrag.pointerId))renderer.domElement.releasePointerCapture(floorLeverDrag.pointerId);floorLeverDrag=null;down=null;}officeMoveKeys.clear();world.classList.remove('office-walk');document.querySelector('main').classList.remove('reception-mode');if(conciergeOpen){$('chat').hidden=true;restoreTeamChat();}}
function openOfficeDestination(destination){
 if(destination==='reception')openConcierge();else if(destination==='archive')officeNavigation.archive();else if(destination==='dashboard')officeNavigation.dashboard();else officeNavigation.elevator();
}
function visitOfficeDestination(destination){
 if(!roomsScene.overview)showOffice();
 const view=officeBuilding.destination(destination);if(!view)return;
 leaveOfficeDestination();currentOfficeDestination=destination;officeBuilding.openLift(destination==='elevator');if(destination==='reception'){officeBuilding.greetClerk();document.querySelector('main').classList.add('reception-mode');$('room-settings').hidden=true;clerkFocus=officeBuilding.clerk.getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(0,1.58,0));view.target.copy(clerkFocus);view.position.copy(clerkFocus).add(new THREE.Vector3(3.8,2.8,4.5));}mode='concourse';camera.fov=destination==='reception'?38:60;camera.updateProjectionMatrix();world.classList.add('office-walk');
 selected=null;following=null;$('chat').hidden=true;document.querySelector('.scene-heading').hidden=true;controls.enabled=['reception','dashboard'].includes(destination);if(controls.enabled){controls.minDistance=destination==='reception'?1.8:5;controls.maxDistance=35;controls.enableRotate=true;}
 cameraGoal={...view,duration:1100,world:true};
 const titles={reception:'Reception',archive:'Archive',elevator:'Lift',dashboard:'Floor dashboard'};
 const hint=['dashboard','reception'].includes(destination)?'Drag to orbit · Scroll to zoom':'Drag to look · W/S walk · A/D turn';
 $('view-help').textContent=titles[destination]+' · '+hint+' · Esc for the floor overview';
}
let floorTravelling=false;
async function travelOfficeFloor(id){
 if(floorTravelling)return;if($('modal').open)$('modal').close();
 const oldY=officeBuilding.group?.position.y||0;floorTravelling=true;officeBuilding.openLift(false);
 try{
  await new Promise(resolve=>setTimeout(resolve,650));
  if(currentOfficeDestination!=='elevator')return;
  showOffice(id);const newY=officeBuilding.group?.position.y||0;camera.position.y+=newY-oldY;controls.target.y+=newY-oldY;
  visitOfficeDestination('elevator');toast('Arrived at '+(state.office?.floors.find(f=>f.id===id)?.name||'the floor'));
 }finally{floorTravelling=false;}
}
window.addEventListener('keydown',e=>{
 if(mode!=='concourse'||$('modal').open)return;
 if(e.key==='Escape'){e.preventDefault();showOffice();return;}
 if(e.target.matches('input,textarea,select,[contenteditable=true]'))return;
 if(['reception','dashboard'].includes(currentOfficeDestination))return;
 if(['w','a','s','d','ArrowUp','ArrowLeft','ArrowDown','ArrowRight','Shift'].includes(e.key)){e.preventDefault();officeMoveKeys.add(e.key);}
});
window.addEventListener('keyup',e=>officeMoveKeys.delete(e.key));window.addEventListener('blur',()=>officeMoveKeys.clear());
function walkOffice(dt){
 if(mode!=='concourse'||['dashboard','reception'].includes(currentOfficeDestination)||!officeMoveKeys.size||$('modal').open)return;
 const turn=(officeMoveKeys.has('a')||officeMoveKeys.has('ArrowLeft')?1:0)-(officeMoveKeys.has('d')||officeMoveKeys.has('ArrowRight')?1:0);
 if(turn){cameraGoal=null;controls.target.sub(camera.position).applyAxisAngle(new THREE.Vector3(0,1,0),turn*dt*1.8).add(camera.position);camera.lookAt(controls.target);}
 const forward=controls.target.clone().sub(camera.position);forward.y=0;forward.normalize();const delta=new THREE.Vector3();
 for(const [keys,sign] of [[['w','ArrowUp'],1],[['s','ArrowDown'],-1]])if(keys.some(k=>officeMoveKeys.has(k)))delta.addScaledVector(forward,sign);
 if(!delta.lengthSq())return;delta.normalize().multiplyScalar(dt*(officeMoveKeys.has('Shift')?12:6));cameraGoal=null;
 const next=officeBuilding.walk(camera.position,delta),moved=next.sub(camera.position);camera.position.add(moved);controls.target.add(moved);
}
roomsScene.overviewButton.onclick=showOffice;
// Closing a room stops its team and takes it out of the office, then the office comes into view; reopening selects it.
async function closeRoom(id){await api('project',{id,action:'close'});if($('modal').open)$('modal').close();await pollOnce();showOffice();toast('Project archived. The room is free; files and history are kept in Archived projects.');}
async function reopenRoom(id){await api('project',{id,action:'reopen'});await pollOnce();await navigateRoom(id);toast(`Restored ${state.projects.find(p=>p.id===id)?.title||'the project'} in an available room.`);}
const closedBanner=document.createElement('div');closedBanner.id='room-closed';closedBanner.className='room-closed';closedBanner.hidden=true;closedBanner.setAttribute('role','status');closedBanner.innerHTML='<span>Archived project · its room is available for new work</span><button type="button">Restore project</button>';world.append(closedBanner);
closedBanner.querySelector('button').onclick=handle(()=>reopenRoom(state.project.id));
const roomClosed=()=>state?.projects?.find(p=>p.id===state.project?.id)?.closed===true;
let previous=performance.now();const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
function frame(){const now=performance.now(),elapsed=now-previous,dt=Math.min(.1,elapsed/1000);previous=now;if($('modal').open){if(cameraGoal?.started!==undefined)cameraGoal.started+=elapsed;requestAnimationFrame(frame);return;}if(cameraGoal){
 const goal=cameraGoal;
 if(goal.started===undefined){if(!goal.world){goal.position.add(activeRoom.position);goal.target.add(activeRoom.position)}goal.started=now;goal.startTarget=controls.target.clone();goal.startOffset=camera.position.clone().sub(controls.target);}
 const progress=reduced?1:Math.min(1,(now-goal.started)/(goal.duration??1000));
 const ease=progress*progress*(3-2*progress),endOffset=goal.position.clone().sub(goal.target);
 const rotation=new THREE.Quaternion().setFromUnitVectors(goal.startOffset.clone().normalize(),endOffset.clone().normalize());
 const offset=goal.startOffset.clone().applyQuaternion(new THREE.Quaternion().slerp(rotation,ease)).setLength(THREE.MathUtils.lerp(goal.startOffset.length(),endOffset.length(),ease));
 controls.target.lerpVectors(goal.startTarget,goal.target,ease);camera.position.copy(controls.target).add(offset);
 if(progress===1){camera.position.copy(goal.position);controls.target.copy(goal.target);cameraGoal=null;if(!roomsScene.overview&&(mode==='office'||mode==='board'))controls.maxDistance=camera.aspect<.8?110:55;}
}
walkOffice(dt);
if(following){const f=figures.get(following);if(f){const delta=f.g.position.clone().sub(followPosition);delta.y=0;camera.position.add(delta);controls.target.add(delta);if(cameraGoal){cameraGoal.position.add(delta);cameraGoal.target.add(delta);cameraGoal.startTarget?.add(delta);}followPosition.copy(f.g.position)}}if(mode!=='couch'&&(mode!=='concourse'||['reception','dashboard'].includes(currentOfficeDestination)))controls.update();else camera.lookAt(controls.target);
// The camera is final for this frame: refresh its matrices now, before anything is projected. three.js only does it
// inside render(), so the screens, labels and chat placed below would otherwise use the previous frame's camera and
// trail the monitor while the camera moves.
camera.updateMatrixWorld();
if(state){offTime.update(state,now,{dark:power.dark});celebration.sync(state,now,{dark:power.dark});}
for(const f of figures.values()){const a=f.data;
// A teammate consulting the wall walks there and back on the client; otherwise the figure follows the server's position.
// A teammate on time off walks to a scene and back on the client too (off-time.js); the wall's walk comes first.
const dark=power.dark,consult=dark&&(a.state==='walking'||a.target||a.partner)?null:consultWalks.step(a,f.g.position,dark?0:dt,state.agents,{instant:reduced&&!dark}),off=offTime.step(a,f.g.position,dark?0:dt,{blocked:!!consult,instant:reduced&&!dark}),walking=!dark&&(a.state==='walking'||!!consult?.walking||!!off?.walking),placed=consult||off;
if(placed){f.g.position.x=placed.x;f.g.position.z=placed.z;}else if(!dark)f.g.position.lerp(new THREE.Vector3(a.x,0,a.z),Math.min(1,dt*10));f.g.position.y=walking&&!reduced?Math.abs(Math.sin(now*.01))*.04:0;const hovered=f.hovered||f.hovered3d;f.aura.visible=!!(a.busy||a.partner||f.blocked||hovered);f.aura.material.color.set(f.blocked?'#e6ad66':a.color).multiplyScalar(power.unlit);f.aura.position.set(f.g.position.x,.085,f.g.position.z);f.aura.material.opacity=hovered?.95:reduced?.55:.4+Math.sin(now*.005)*.22;f.aura.scale.setScalar(hovered?1.14:reduced?1:1+Math.sin(now*.004)*.06);
let heading=a.heading;
const partner=a.partner&&figures.get(a.partner);
if(placed)heading=placed.heading??f.g.rotation.y;
else if(partner&&a.state!=='walking'&&partner.data.state!=='walking')heading=Math.atan2(partner.g.position.x-f.g.position.x,partner.g.position.z-f.g.position.z);
else if(!a.partner&&a.state!=='walking'&&Math.hypot(a.x-a.home[0],a.z-a.home[1])<.25){heading=a.station[1]<0?Math.PI:0;f.g.position.y=reduced||!a.busy||dark?0:Math.sin(now*.004)*.015;}
// A hovered seated teammate swivels with the chair to face a viewer outside the desk's 60° forward cone.
// Teammates only ever turn toward the viewer on hover; otherwise they keep facing their desk.
// Measure against the desk, not the current heading, so facing the viewer never toggles the turn off.
const deskHeading=a.station[1]<0?Math.PI:0,atDesk=!off&&!walking&&!a.target&&!a.partner&&!a.consulting&&Math.hypot(f.g.position.x-a.home[0],f.g.position.z-a.home[1])<.22;
let swivel=false;
if(hovered&&atDesk&&!roomsScene.overview&&(mode==='office'||mode==='follow')){activeRoom.worldToLocal(lookTarget.copy(camera.position));const viewerHeading=Math.atan2(lookTarget.x-f.g.position.x,lookTarget.z-f.g.position.z),angle=Math.atan2(Math.sin(viewerHeading-deskHeading),Math.cos(viewerHeading-deskHeading));if(Math.abs(angle)>Math.PI/3){heading=viewerHeading;swivel=true;}}
if(hovered&&!walking){activeRoom.worldToLocal(lookTarget.copy(camera.position));heading=Math.atan2(lookTarget.x-f.g.position.x,lookTarget.z-f.g.position.z);}
const turn=Math.atan2(Math.sin(heading-f.g.rotation.y),Math.cos(heading-f.g.rotation.y));f.g.rotation.y+=reduced?turn:Math.max(-dt*2.2,Math.min(dt*2.2,turn));
const chairTarget=swivel?Math.atan2(Math.sin(f.g.rotation.y-deskHeading),Math.cos(f.g.rotation.y-deskHeading)):0,chairTurn=Math.atan2(Math.sin(chairTarget-f.chair.rotation.y),Math.cos(chairTarget-f.chair.rotation.y));f.chair.rotation.y+=reduced?chairTurn:Math.max(-dt*2.2,Math.min(dt*2.2,chairTurn));
const attention=state.attention?.some(i=>i.agent===a.name),raisedHand=attention;
f.g.children.forEach(o=>{if(o.userData.arm){o.scale.set(1,1,1);o.rotation.z=o.userData.arm>0?-.14:.14;o.rotation.x=a.busy&&!reduced&&!consult&&!dark?(a.run_kind==='meeting'?Math.sin(now*.004)*.35:a.run_kind==='review'?-.35+Math.sin(now*.003)*.06:-.7+Math.sin(now*.018+o.userData.arm*3)*.14):0;}if(o.userData.leg)o.rotation.x=walking&&!reduced?Math.sin(now*.012)*.3*Math.sign(o.userData.leg):0});
offTime.pose(f,off,now,{dark,reduced});poseAgent(f,{off,walking,now,dt,reduced,dark,facingViewer:swivel,attention:state.attention?.some(i=>i.agent===a.name)});
const p=project(f.g.position.clone().add(new THREE.Vector3(0,raisedHand?2.8:2.45,0)));
f.card.hidden=roomsScene.overview||!p.visible||mode==='board'||(mode==='workstation'&&sessionAgent===a.name);
f.label.hidden=f.card.hidden;
if(f.checkin&&!liveCheckin(f)){f.checkin=null;setSpeech(f);}
const checkin=!dark&&!!f.checkin,peeking=!dark&&!checkin&&!a.bubble&&!!f.hovered&&!!f.lastSaid,speaking=!dark&&(checkin||!!a.bubble||peeking);
f.card.classList.toggle('has-message',speaking);f.card.classList.toggle('peeking',peeking);f.card.classList.toggle('checking-in',checkin);f.speechRegion.inert=!speaking;f.speechRegion.setAttribute('aria-hidden',String(!speaking));
if(!f.card.hidden){
 const labelWidth=f.label.offsetWidth+2,width=speaking?Math.max(250,labelWidth):labelWidth;
 f.card.style.width=Math.min(world.clientWidth-16,width)+'px';
 f.speechRegion.style.height=(speaking?f.bubble.scrollHeight:0)+'px';
 const half=f.card.offsetWidth/2,partnerPoint=partner&&project(partner.g.position.clone().add(new THREE.Vector3(0,2,0)));
 const side=speaking&&partnerPoint?.visible?(p.x<partnerPoint.x?-1:1):0;
 const preferred=p.x+side*(half-24),x=Math.max(half+8,Math.min(world.clientWidth-half-8,preferred));
 f.label.style.marginLeft=side>0?'0':'auto';f.label.style.marginRight=side<0?'0':'auto';
 f.card.style.left=x+'px';f.card.style.top=p.y+'px';
}

}
ring.visible=!!selected;if(selected){const f=figures.get(selected);if(f){ring.position.set(f.g.position.x,.09,f.g.position.z);positionChat()}}
const outsideLeft=activeRoom.worldToLocal(cameraLocal.copy(camera.position)).x<WALL_X-.3;posterWall.cutaway(outsideLeft);if(roomDecor)roomDecor.leftWall.visible=!outsideLeft;positionWallLabel();roomsScene.frame(mode);positionScreen();positionTableScreen();bellGroup.rotation.z*=.94;power.frame(now);offTime.frame(now,dt,{dark:power.dark,reduced});celebration.frame(now,dt);const closedHere=roomClosed();activeRoom.visible=!(roomsScene.overview&&(closedHere||!roomsScene.activeOnFloor));if(officeBuilding.group)officeBuilding.group.visible=roomsScene.overview;officeBuilding.frame(now,dt,{camera,walking:mode==='concourse'&&currentOfficeDestination!=='reception',reduced});if(currentOfficeDestination==='reception'&&clerkFocus&&officeBuilding.clerk){const focus=officeBuilding.clerk.getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(0,1.58,0)),delta=focus.clone().sub(clerkFocus);camera.position.add(delta);controls.target.add(delta);if(cameraGoal){cameraGoal.position.add(delta);cameraGoal.target.add(delta);cameraGoal.startTarget?.add(delta);}clerkFocus.copy(focus);camera.lookAt(controls.target);}const banner=!closedHere||roomsScene.overview;if(closedBanner.hidden!==banner)closedBanner.hidden=banner;power.render(renderer,camera,roomPasses());requestAnimationFrame(frame)}
// The world resizes with the window and the workspace panel; the office overview keeps its zoom range.
new ResizeObserver(()=>{renderer.setSize(world.clientWidth,world.clientHeight);camera.aspect=world.clientWidth/world.clientHeight;if(!roomsScene.overview)controls.maxDistance=camera.aspect<.8?110:55;camera.updateProjectionMatrix();if(mode==='board'&&cameraGoal)setView(mode);if(mode==='table'&&!$('table-preview')?.classList.contains('screen-maximized'))frameTableCamera()}).observe(world);
// First paint starts at the familiar office view, with no arrival flight.
camera.aspect=world.clientWidth/Math.max(1,world.clientHeight);camera.updateProjectionMatrix();controls.maxDistance=camera.aspect<.8?110:55;
camera.position.copy(new THREE.Vector3(20,22,27).multiplyScalar(Math.max(1,1.2/(world.clientWidth/Math.max(1,world.clientHeight)))));controls.target.set(0,0,0);controls.update();cameraGoal=null;
poll();frame();

$('project-files').onclick=()=>state?.project?projectUI.dossier():newProject();

let sessionAgent=null,sessionKey='',screenTab='session';
$('workstation-view').onclick=()=>{const panel=$('workstation-session');if(panel){panel.tabIndex=-1;panel.focus({preventScroll:true})}};
// Four tabs with one meaning for every agent: Session (the live timeline), Inputs (what this run received),
// Desk (the role's work surface) and Ships (what this run delivers). Only the visible tab is rendered on a poll.
// The desk of the customer's delegate is her customer record: its tab carries that name, and her screen opens on it.
const SCREEN_PANES={session:'session-pane',inputs:'screen-inputs',desk:'screen-desk',ships:'screen-ships'};
function openWorkstation(name){
 $('workstation-view').hidden=false;$('workstation-view').classList.add('active');$('workstation-view').setAttribute('aria-current','page');$('workstation-view').title=name+'’s workstation';for(const id of ['home-view','board-view','architecture-view','designs-view'])$(id).classList.remove('active');document.querySelector('.scene-heading').hidden=true;
 sessionAgent=name;sessionKey='';screenTab='session';selected=null;following=null;$('chat').hidden=true;mode='workstation';controls.enableRotate=true;$('view-help').textContent=`${name}’s workstation · Double-click outside the screen to go back to the room`;
 const a=state.agents.find(a=>a.name===name),[x,z]=a.station,side=z<0?1:-1,desk=deskKind(a.role,a.name);
 controls.minDistance=.3;controls.enabled=false;figures.get(name).g.visible=false;const distance=Math.max(1.15,.92/(2*Math.tan(THREE.MathUtils.degToRad(camera.fov/2))*camera.aspect*.9));cameraGoal={position:new THREE.Vector3(x+.35,1.44,z+side*distance),target:new THREE.Vector3(x,1.44,z-.12*side),duration:650};
 $('workstation-session')?.remove();const panel=document.createElement('section');panel.id='workstation-session';panel.innerHTML=`<div class="session-header"><div class="ws-title"><h2>${esc(name)}’s workstation</h2><span>${esc(a.role)}</span></div><div class="ws-actions"><button id="request-peer-review">Request review</button><button id="close-session">Back to the room ×</button>${resizeButton("resize-workstation")}</div></div><div id="session-status"></div><div class="ws-tabbar"><nav class="screen-tabs" aria-label="Workstation views">${Object.keys(SCREEN_PANES).map(tab=>`<button data-screen-tab="${tab}"${tab==='session'?' class="active"':''}${tab==='desk'?` title="${esc(DESK_TITLES[desk])}"`:''}>${tab==='desk'&&desk==='delegate'?esc(DESK_TITLES.delegate):tab[0].toUpperCase()+tab.slice(1)}</button>`).join('')}</nav><label class="ws-run">Run<select id="session-run"></select></label></div><div id="screen-body"><div id="session-pane"><div id="session-log"><div id="session-trace"></div><section id="screen-activity" class="session-now" aria-label="Now" hidden></section></div></div><div id="screen-inputs" hidden></div><div id="screen-desk" class="desk-${desk}" hidden></div><div id="screen-ships" hidden></div><div id="screen-review" hidden></div><div id="screen-lightbox" hidden><img alt="Full-size screenshot"><button type="button" id="close-lightbox">Close ×</button></div></div>`;world.append(panel);bindResize('resize-workstation',panel);panel.addEventListener('pointerdown',e=>e.stopPropagation());panel.addEventListener('wheel',e=>e.stopPropagation());panel.addEventListener('click',screenClick);panel.querySelectorAll('[data-screen-tab]').forEach(b=>b.onclick=()=>showScreenTab(b.dataset.screenTab));$('request-peer-review').onclick=showScreenReview;$('close-session').onclick=()=>setView('office');$('session-run').onchange=()=>{sessionKey='';renderSession()};renderSession();
 // The screen of the customer's delegate opens on her customer record: it is what her desk is kept for.
 if(desk==='delegate')showScreenTab('desk');
}
function showScreenTab(tab){screenTab=tab;closeFileWindow($('screen-body'),{restoreFocus:false});document.querySelectorAll('#workstation-session [data-screen-tab]').forEach(x=>x.classList.toggle('active',x.dataset.screenTab===tab));for(const [key,id] of Object.entries(SCREEN_PANES))$(id).hidden=key!==tab;$('screen-review').hidden=true;$('screen-lightbox').hidden=true;renderScreenPane();}
// One delegated handler for the views: screenshots open full size, long notes unfold, files open on the screen, task
// references open the task, and the recovery notice explains the team issue.
function screenClick(e){const t=e.target;
 const shot=t.closest('[data-lightbox]');if(shot){e.preventDefault();const box=$('screen-lightbox');box.querySelector('img').src=shot.dataset.lightbox;box.hidden=false;return;}
 if(t.id==='screen-lightbox'||t.closest('#close-lightbox')){$('screen-lightbox').hidden=true;return;}
 const fold=t.closest('.ws-fold-toggle');if(fold){const box=fold.closest('.ws-fold');box.classList.toggle('open');fold.textContent=box.classList.contains('open')?'Show less':'Show more';return;}
 const file=t.closest('[data-open-file]');if(file){if(file.tagName==='A'&&(e.metaKey||e.ctrlKey||e.shiftKey))return;e.preventDefault();openScreenFile(file.dataset.openFile,{entry:!!file.dataset.fileEntry,inIde:!!file.dataset.fileIde,opener:file,name:file.dataset.fileName||''});return;}
 const task=t.closest('[data-ws-task]');if(task){showTask(Number(task.dataset.wsTask));return;}
 const open=t.closest('[data-answer-question]');if(open){answerOpenQuestion(open.dataset.answerQuestion);return;}
 if(t.closest('[data-team-issue]'))showTeamIssue();
}
// An open question on the customer record is answered in the form every customer question has (showCustomerAttention),
// brought to that question.
function answerOpenQuestion(id){showCustomerAttention();const el=$('modal').open&&$('question-'+id);if(!el)return toast('This question is no longer open.');el.closest('.uat-card')?.scrollIntoView({block:'center'});el.querySelector('textarea')?.focus({preventScroll:true});}
// A file listed by a view opens on the screen: the engineer's changed files in the code workspace, which is that
// role's file viewer, and every other file in the file window over the views. The window is not part of any pane,
// so a poll's repaint leaves it open; switching views, Escape and its close button close it.
function openScreenFile(path,{entry=false,inIde=false,opener=null,name=''}={}){
 const role=state.agents.find(a=>a.name===sessionAgent)?.role,host=$('screen-body');if(!host)return;
 if(inIde&&deskKind(role,sessionAgent)==='engineer'){ide.selected=path;ide.manual=true;ide.viewKey='';showScreenTab('desk');return;}
 const type=fileType(path,entry);openFileWindow(host,{path,type,url:safeFileURL(path,type==='page'),frame:PREVIEW_FRAME,loadText:artifactText,open:next=>openScreenFile(next),opener,name});
}
async function artifactText(path){const r=await fetch('/api/artifact-text?project_id='+encodeURIComponent(state.project.id)+'&path='+encodeURIComponent(path));if(!r.ok)throw Error('This file cannot be shown as text here.');return r.text();}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!e.defaultPrevented&&!$('modal').open&&closeFileWindow($('screen-body')))e.preventDefault();});
// Replace a view's markup only when it changed, so polls keep scroll positions, open folds and loaded frames.
const painted=new WeakMap();
function paint(el,html){if(!el||painted.get(el)===html)return false;painted.set(el,html);el.innerHTML=html;return true;}
function renderSession(){
 for(const a of state.agents){const face=monitorFaces.get(a.name);if(!face)continue;const text=a.name==='Theo'&&projectStatus(state).kind==='blocked'?'TEAM ISSUE · View room discussion':a.name+' · '+a.activity;if(face.userData.text!==text){face.userData.text=text;face.material.map?.dispose();face.material.map=textureText(text,{w:512,h:256,size:30,fg:a.color,bg:'#10232a'});face.material.needsUpdate=true;}}
 if(!sessionAgent||!$('session-log'))return;
 const runs=state.runs.filter(r=>r.agent===sessionAgent).reverse(),selector=$('session-run'),chosen=selector.value;
 const ids=runs.map(r=>r.id+r.status).join(',');if(selector.dataset.ids!==ids){selector.dataset.ids=ids;selector.innerHTML='<option value="">Latest run (follow live)</option>'+runs.map(r=>`<option value="${esc(r.id)}">${esc([r.kind,r.task_id!=null?'#'+r.task_id:'',time(r.created),r.status].filter(Boolean).join(' · '))}</option>`).join('');selector.value=chosen;}
 currentScreenRun=runs.find(r=>r.id===selector.value)||runs[0];renderScreenStatus(currentScreenRun);renderScreenPane();
}
// Header: status · kind · task · owner on one line; model, reasoning, turn and a context meter on the second.
function renderScreenStatus(run){
 if(!run)return paint($('session-status'),'<p class="hint">No runs yet.</p>');
 const cfg=run.configuration||{},usage=run.context_usage||{},count=n=>Number.isFinite(n)&&n>=0?Math.round(n).toLocaleString():null,dot='<span class="ws-dot" aria-hidden="true">·</span>';
 const windowTokens=cfg.context_tokens??usage.context_tokens,budget=cfg.input_context_tokens??usage.input_context_tokens,estimated=usage.estimated_input_tokens,provider=run.provider_usage?.prompt_tokens,used=Number.isFinite(provider)?provider:estimated;
 const task=state.tasks.find(t=>t.id===run.task_id),owner=task&&state.agents.find(a=>a.name===task.owner),live=['running','queued'].includes(run.status);
 const measured=[count(estimated)!==null?`≈${count(estimated)} estimated`:'',count(provider)!==null?`${count(provider)} provider`:''].filter(Boolean).join(' · '),figures=measured?measured+(count(windowTokens)!==null?` / ${count(windowTokens)} window`:''):count(windowTokens)!==null?`window ${count(windowTokens)}`:'';
 const share=Number.isFinite(used)&&windowTokens>0?Math.min(1,used/windowTokens):null,mark=budget>0&&windowTokens>0?Math.min(1,budget/windowTokens):null;
 const title=[count(estimated)!==null?`Estimated input ≈${count(estimated)} tokens`:'',count(provider)!==null?`provider-reported input ${count(provider)} tokens`:'',count(budget)!==null?`input budget ${count(budget)} tokens`:'',count(windowTokens)!==null?`context window ${count(windowTokens)} tokens`:''].filter(Boolean).join(' · ');
 const meter=figures?`<span class="ws-context" title="${esc(title)}">${share!==null?`<span class="ws-meter" aria-hidden="true"><i style="width:${(share*100).toFixed(1)}%"></i>${mark!==null?`<b style="left:${(mark*100).toFixed(1)}%"></b>`:''}</span>`:''}<span>Context ${esc(figures)}</span></span>`:'';
 const first=[`<span class="workstation-status workstation-status-${esc(run.status)}">${esc(run.status)}</span>`,`<span class="workstation-kind">${esc(run.kind)}</span>`,task?`<span class="workstation-task">#${esc(task.id)} ${esc(task.title)}</span>`:'',task?`<span class="ws-owner" style="--owner:${esc(owner?.color||'#8da09c')}">${esc(task.owner)}</span>`:'',live&&run.activity?`<span class="ws-phase">${esc(run.activity)}</span>`:''].filter(Boolean).join(dot);
 const second=[`<span>${esc(cfg.model||state.config.model)}</span>`,`<span>reasoning ${esc(cfg.reasoning||state.config.reasoning)}</span>`,`<span>turn ${esc(run.steps??0)}/${esc(cfg.turn_limit??24)}</span>`,meter].filter(Boolean).join(dot);
 paint($('session-status'),`<div class="ws-status-line">${first}</div><div class="ws-status-line ws-status-meta">${second}</div>${run.error?`<div class="ws-status-error" title="${esc(run.error)}">${esc(run.error)}</div>`:''}`);
}
function screenContext(run){
 const a=state.agents.find(x=>x.name===sessionAgent),task=state.tasks.find(t=>t.id===run?.task_id),project=state.project?.id;
 const latest=!!task&&state.runs.findLast(r=>r.agent===sessionAgent&&r.task_id===task.id)?.id===run?.id;
 return {run,task,state,agent:sessionAgent,kind:deskKind(a?.role,a?.name),latest,files:ide.project===project?ide.files:[],filesError:ide.error,filesLoading:ide.loading||ide.project!==project,fileURL:safeFileURL,entryURL:path=>safeFileURL(path,true),previewURL,frame:PREVIEW_FRAME,programPanel,qaImage:name=>'/api/qa-image?project_id='+encodeURIComponent(project)+'&name='+encodeURIComponent(name),attachmentURL:id=>'/api/attachment?project_id='+encodeURIComponent(project)+'&id='+encodeURIComponent(id),blocked:projectStatus(state).kind==='blocked',colors:Object.fromEntries(state.agents.map(x=>[x.name,x.color]))};
}
// Project files link only to their loopback preview site; anything else stays plain text.
function safeFileURL(path,entry=false){const parts=String(path).split('/');if(path.startsWith('/')||path.includes('\\')||!parts.every(p=>p&&!p.startsWith('.')))return '';try{const href=fileURL(path,{entry});return /^http:\/\/127\.0\.0\.1:\d{1,5}\//.test(href)?href:''}catch{return ''}}
// The selected run with its trace and the records only its views show, fetched once and kept (office-data.js); until
// it is here, the views say they are loading it.
function screenRun(){return currentScreenRun&&(officeData.runFull(currentScreenRun.id)||currentScreenRun);}
const runPending=run=>!!run&&!run.loaded;
const pendingNote=run=>`<p class="ws-empty">${run.error?'This run could not be loaded: '+esc(run.error):'Loading this run…'}</p>`;
function renderScreenPane(){
 const run=screenRun();if(!sessionAgent||!$('screen-body'))return;
 if(screenTab==='session')return renderSessionPane(run);
 if(runPending(run)&&screenTab!=='desk')return paint($(SCREEN_PANES[screenTab]),pendingNote(run));
 if(screenTab==='inputs')return paint($('screen-inputs'),inputsView(screenContext(run)));
 if(screenTab==='desk')return renderDesk(run);
 if(screenTab==='ships'&&paint($('screen-ships'),shipsView(screenContext(run))))bindProgramPanels($('screen-ships'));
}
function renderSessionPane(run){
 const log=$('session-log'),bottom=log.scrollHeight-log.scrollTop-log.clientHeight<40,stick=()=>{if(bottom)log.scrollTop=log.scrollHeight};
 renderWorkstationActivity(run);const key=JSON.stringify([run?.id,run?.revision,run?.trace?.length,run?.status,run?.loaded,run?.error]);if(key===sessionKey)return stick();sessionKey=key;const trace=$('session-trace');
 if(run?.trace?.length)renderTrace(trace,run);else trace.innerHTML=!run?'<p class="hint">Give this agent a task to see its session here.</p>':runPending(run)?`<p class="hint">${run.error?'This run could not be loaded: '+esc(run.error):'Loading this run’s session…'}</p>`:'<p class="hint">No detailed trace was saved for this older run. Its inputs, desk and deliverables remain available.</p>';
 if(run?.error)trace.insertAdjacentHTML('beforeend',`<p class="error-text session-error">${esc(run.error)}</p>`);hydrateCode(trace).then(stick);stick();
}
// The Now entry closes the timeline while the run is live: phase and progress, the current tool request, and the
// file or browser frame it is working on. The agent's own words are the entries just above it.
function renderWorkstationActivity(run){const el=$('screen-activity');if(!el)return;const live=['running','queued'].includes(run?.status);el.hidden=!live;if(!live){el.dataset.key='';el.innerHTML='';return;}const activity=workstationActivity(run),key=JSON.stringify([state.project?.id,run?.id,activity]);if(el.dataset.key!==key){el.dataset.key=key;
 let frame='';
 if(activity.kind==='file')frame=`<div class="workstation-activity-caption"><span>${esc(activity.action)}</span> <strong>${esc(activity.path||'Recorded file')}</strong></div><div class="workstation-activity-content">${activity.readResult?renderData(activity.text,'read_file'):codePlaceholder(activity.text,activity.codePath||activity.path)}</div>`;
 else if(activity.kind==='browser'){const shown=activity.frame?.image&&activity.frame.status!=='unavailable';frame=shown?`<div class="workstation-activity-caption">Actual browser · ${activity.frame.status==='running'?'updating after each action':'captured frame'}</div><img id="activity-frame" alt="Captured frame from the actual browser">`:activity.report?`<div class="workstation-activity-caption">Browser test · no frame recorded</div><div class="workstation-narrative">${renderData(activity.report,'browser_test')}</div>`:`<p class="ws-meta">${activity.pending?'The browser test is running; no frame has been recorded yet.':'No browser frame was recorded for this test.'}</p>`;}
 else if(activity.kind==='tool'){let value=activity.text;try{value=JSON.parse(value)}catch{}const simple=value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).every(k=>['status','message'].includes(k));frame=`<div class="workstation-activity-caption">${esc(activity.name)} · ${activity.pending?'awaiting result':activity.missing?'no result recorded':'result'}</div>${activity.pending||activity.missing?'':`<div class="workstation-narrative">${simple?`<p>${esc(value.status||'')}${value.message?' · '+esc(value.message):''}</p>`:renderData(value,activity.name)}</div>`}`;}
 else if(activity.kind==='error')frame=`<div class="workstation-activity-caption">${esc(activity.name)} ${esc(activity.path)}</div><p class="error-text">${esc(activity.text)}</p>`;
 const request=activity.toolRequest?`<details class="workstation-request"><summary><span class="trace-kind">Tool</span><b>${esc(activity.toolRequest.name)}</b>${keyParameters(activity.toolRequest.arguments)}</summary>${renderData(activity.toolRequest.arguments,activity.toolRequest.name)}</details>`:'';
 const progress=activity.computing?`<div class="workstation-computing" role="status"><progress aria-label="${esc(activity.phase)}"></progress><small>Waiting for the next result · completion is not reported</small></div>`:'';
 el.innerHTML=`<div class="now-head"><span class="session-now-label">Now</span><span class="now-phase">${esc(activity.phase)}</span><span class="ws-meta">turn ${esc(activity.step)}</span></div>${progress}${request}${frame}`;hydrateCode(el);
 }
 const image=$('activity-frame');if(image&&activity.frame){const v=activity.frame,src='/api/qa-image?project_id='+encodeURIComponent(state.project.id)+'&name='+encodeURIComponent(v.image)+(v.status==='running'?'&t='+Math.floor(Date.now()/900):'');if(image.getAttribute('src')!==src)image.src=src;}
}

// Connections (static/connections.js): this room's model with each teammate's routing, then the endpoint pool.
function showEndpoints(options={}){connections.show(options);}
$('settings').onclick=()=>showEndpoints();

function cancelTask(id){openModal('Why cancel this task?',area('Reason for cancelling','cancel-reason')+'<p class="hint">Explain what changed, or which task replaces this work. The reason stays on the ticket.</p><div class="actions"><button id="keep-task">Keep task</button><button id="confirm-cancel" class="primary">Cancel task</button></div>');$('keep-task').onclick=()=>$('modal').close();$('confirm-cancel').onclick=handle(async()=>{const reason=$('cancel-reason').value.trim();if(!reason)throw Error('Enter a cancellation reason.');await api('task',{id,state:'cancelled',cancellation_reason:reason});await pollOnce();showTask(id)});$('cancel-reason').focus();}

let currentScreenRun=null;
function positionScreen(){const el=$('workstation-session');if(!el||!sessionAgent||el.classList.contains('screen-maximized'))return;const a=state.agents.find(a=>a.name===sessionAgent),[x,z]=a.station,side=z<0?1:-1;if((camera.position.z-activeRoom.position.z-(z-.12*side))*side<=.08){el.style.visibility='hidden';return;}const points=[[-.46,.26],[.46,.26],[.46,-.26],[-.46,-.26]].map(([dx,dy])=>project(new THREE.Vector3(x+dx*side,1.44+dy,z-.12*side+.06*side)));pinScreen(el,points);}
function showScreenReview(){const run=currentScreenRun;if(!run)return toast('Select an agent run first.');closeFileWindow($('screen-body'),{restoreFocus:false});const panel=$('screen-review');panel.hidden=false;panel.innerHTML=`<h3>Request a review of this work</h3><p class="hint">Reviewers receive this run, its task and artifact context. They can inspect and test, but cannot change the implementation.</p><div class="review-team">${state.agents.filter(a=>a.name!==sessionAgent&&a.name!=='Cleo').map(a=>`<label><input type="checkbox" value="${esc(a.name)}"> ${esc(a.name)} <small>${esc(a.role)}</small></label>`).join('')}</div><label class="field">What should they focus on?<textarea id="review-focus" placeholder="e.g. layout, accessibility, edge cases"></textarea></label><div class="actions"><button id="dismiss-screen-review">Back</button><button id="send-screen-review" class="primary">Send review request</button></div>`;$('dismiss-screen-review').onclick=()=>panel.hidden=true;$('send-screen-review').onclick=handle(async()=>{const agents=[...panel.querySelectorAll('input:checked')].map(x=>x.value);if(!agents.length)throw Error('Select at least one reviewer.');await api('peer-review',{run_id:run.id,agents,focus:$('review-focus').value,artifact:''});panel.innerHTML='<h3>Reviews queued</h3><p>Each reviewer has a task on the board. Their findings will be saved there.</p><button id="dismiss-screen-review">Back to screen</button>';$('dismiss-screen-review').onclick=()=>panel.hidden=true;await pollOnce()});}

let outsideDown=null;
document.addEventListener('pointerdown',e=>{outsideDown={x:e.clientX,y:e.clientY,target:e.target,chat:!$('chat').hidden,modal:$('modal').open};},true);
document.addEventListener('pointerup',e=>{const d=outsideDown;if(!d||Math.hypot(e.clientX-d.x,e.clientY-d.y)>6)return;const m=$('modal'),r=m.getBoundingClientRect(),outside=e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom;if(d.modal&&outside&&d.target===m)m.close();if(d.chat&&!d.target.closest('#chat,dialog,.agent-label,.speech')&&!e.target.closest('#chat,dialog,.agent-label,.speech')){$('chat').hidden=true;selected=null;}},true);
// Code workspace as an IDE: the project's files on the left, the selected file on the right. The task's input
// files are tagged, files under the task's owned paths carry an "owned" badge, files this run changed are marked, and the
// file the agent is writing right now pulses.
// The editor follows the agent's current file until the viewer picks one.
const ide={project:null,files:[],paths:'',truncated:false,error:'',listKey:'',viewKey:'',selected:'',manual:false,loading:false};
function runFileActivity(run){const answered=new Set((run?.trace||[]).filter(e=>e.kind==='tool_result').map(e=>e.tool_call_id)),changed=new Set();let editing='';for(const e of run?.trace||[]){if(e.kind!=='tool_call'||!['write_file','edit_file'].includes(e.name)||typeof e.arguments?.path!=='string')continue;if(answered.has(e.tool_call_id))changed.add(e.arguments.path);else if(['running','queued'].includes(run.status))editing=e.arguments.path;}return {changed,editing};}
async function refreshIdeFiles(){const projectId=state.project?.id;ide.loading=true;ide.error='';try{const r=await fetch('/api/files?project_id='+encodeURIComponent(projectId));const data=await r.json();if(!r.ok)throw Error(data.error||r.statusText);if(projectId===state.project?.id){ide.paths=data.files.map(f=>f.path).join('\n');ide.files=data.files;ide.truncated=!!data.truncated;ide.project=projectId;}}catch(err){ide.error=err.message}finally{ide.loading=false}if($('desk-ide'))renderCodeWorkspace(true);else if(screenTab==='desk')renderScreenPane();}
function ideTree(files){const root={dirs:new Map(),files:[]};for(const f of files){const parts=f.path.split('/');let node=root;for(const dir of parts.slice(0,-1)){if(!node.dirs.has(dir))node.dirs.set(dir,{dirs:new Map(),files:[]});node=node.dirs.get(dir);}node.files.push(f);}return root;}
function ideTreeHTML(node,marks,depth=0){const pad=`style="padding-left:${8+depth*12}px"`;return [...node.dirs].map(([name,child])=>`<details open class="ide-folder"><summary ${pad}>${esc(name)}</summary>${ideTreeHTML(child,marks,depth+1)}</details>`).join('')+node.files.map(f=>{const name=f.path.split('/').pop(),editing=marks.editing===f.path,changed=marks.changed.has(f.path),input=marks.inputs.has(f.path),owned=ownsPath(marks.owned,f.path);return `<button class="ide-file${f.path===ide.selected?' selected':''}${editing?' editing':''}" data-path="${esc(f.path)}" ${pad} title="${esc(f.path)}"><span>${esc(name)}</span>${owned?'<span class="ide-badge owned" title="Owned by this task">owned</span>':''}${input?'<span class="ide-badge">input</span>':''}${editing?'<span class="ide-badge editing">editing</span>':changed?'<span class="ide-dot" title="Changed in this run"></span>':''}</button>`}).join('');}
async function showIdeFile(){const ed=$('ide-editor'),path=ide.selected,f=ide.files.find(x=>x.path===path);if(!ed)return;if(!f){ed.innerHTML='<p class="hint">No file selected.</p>';return;}const ext=path.split('.').pop().toLowerCase(),url=projectFileURL(path),head=`<div class="ide-tabbar"><b>${esc(path)}</b><span>${f.bytes.toLocaleString()} bytes</span>${ide.manual?'<button id="ide-follow">Follow the agent</button>':''}<a href="${esc(url)}" target="_blank" rel="noopener" data-open-file="${esc(path)}" title="Open ${esc(path)} in a window on this screen">Open ↗</a></div>`;
 if(['png','jpg','jpeg','gif','webp','svg','avif'].includes(ext))ed.innerHTML=head+`<div class="ide-media"><img src="${esc(url)}" alt="${esc(path)}"></div>`;
 else if(['mp3','wav','ogg','m4a','flac'].includes(ext))ed.innerHTML=head+`<div class="ide-media"><audio controls src="${esc(url)}"></audio></div>`;
 else if(['mp4','webm','mov'].includes(ext))ed.innerHTML=head+`<div class="ide-media"><video controls src="${esc(url)}"></video></div>`;
 else if(ext==='pdf')ed.innerHTML=head+`<iframe class="ide-frame" title="${esc(path)}" ${PREVIEW_FRAME} src="${esc(url)}"></iframe>`;
 else{const r=await fetch('/api/artifact-text?project_id='+encodeURIComponent(state.project.id)+'&path='+encodeURIComponent(path));if(ide.selected!==path||!$('ide-editor'))return;if(!r.ok){ed.innerHTML=head+'<p class="hint">This file cannot be shown as text. Use Open ↗ to view it.</p>';}else{const text=await r.text();if(ide.selected!==path)return;ed.innerHTML=head+(ext==='md'?`<div class="rich-text ide-markdown">${markdown(text)}</div>`:`<div class="ide-code">${codePlaceholder(text,path)}</div>`);hydrateCode(ed);}}
 if($('ide-follow'))$('ide-follow').onclick=()=>{ide.manual=false;ide.viewKey='';renderCodeWorkspace(true)};}
// The project's file list, fetched once per project, run and trace length; shared by the IDE and the design desk.
function ensureFiles(run){if(ide.project!==state.project?.id){Object.assign(ide,{project:state.project?.id,files:[],paths:'',error:'',listKey:'',viewKey:'',selected:'',manual:false});}const listKey=JSON.stringify([state.project?.id,run?.id,run?.trace_length??(run?.trace||[]).length]);if(listKey!==ide.listKey&&!ide.loading){ide.listKey=listKey;refreshIdeFiles();}}
function renderCodeWorkspace(force=false){const area=$('desk-ide');if(!area)return;
 const run=screenRun(),task=state.tasks.find(t=>t.id===run?.task_id),{changed,editing}=runFileActivity(run),inputs=new Set(task?.input_paths||[]),owned=ownedPaths(task);ensureFiles(run);
 if(!ide.manual&&editing&&ide.files.some(f=>f.path===editing))ide.selected=editing;
 if(!ide.files.some(f=>f.path===ide.selected))ide.selected=[editing,...[...changed].reverse(),...inputs,'index.html'].find(p=>ide.files.some(f=>f.path===p))||ide.files[0]?.path||'';
 if(!area.querySelector('.ide'))area.innerHTML='<div class="ide"><nav class="ide-explorer" aria-label="Project files"><div class="ide-explorer-title">Explorer</div><div id="ide-tree"></div></nav><div class="ide-editor" id="ide-editor"></div></div>';
 const treeKey=[ide.paths,changed.size,editing,inputs.size,owned.join('\n'),ide.selected,ide.truncated,ide.error].join('\0');if(force||area.dataset.treeKey!==treeKey){area.dataset.treeKey=treeKey;$('ide-tree').innerHTML=ideTreeHTML(ideTree(ide.files),{changed,editing,inputs,owned})+(ide.truncated?'<p class="hint">Showing the first 2,000 files.</p>':'')+(ide.error?`<p class="hint">The file list could not be loaded: ${esc(ide.error)}</p>`:!ide.files.length?'<p class="hint">No files yet.</p>':'');$('ide-tree').querySelectorAll('.ide-file').forEach(b=>b.onclick=()=>{ide.selected=b.dataset.path;ide.manual=true;renderCodeWorkspace(true)});}
 const f=ide.files.find(x=>x.path===ide.selected),viewKey=JSON.stringify([ide.selected,f?.modified,ide.manual]);if(viewKey!==ide.viewKey){ide.viewKey=viewKey;showIdeFile();}}

// Desk: the engineer's code workspace, or the role's board rendered from the run, its task and the project.
function renderDesk(run){
 const el=$('screen-desk'),ctx=screenContext(run);
 // The customer record is the room's, not a run's: it shows while a run loads and in a room where she has not run yet.
 if(ctx.kind==='delegate')return paint(el,delegateDesk(ctx));
 if(runPending(run)&&ctx.kind!=='engineer')return paint(el,pendingNote(run));
 if(ctx.kind==='engineer'){if($('desk-ide'))return renderCodeWorkspace();paint(el,'<div id="desk-ide"></div>');ide.viewKey='';return renderCodeWorkspace(true);}
 if(ctx.kind==='designer')ensureFiles(run);
 const html=ctx.kind==='qa'?qaDesk(ctx):ctx.kind==='designer'?designDesk(ctx):ctx.kind==='architect'?architectDesk(ctx):managerDesk(ctx);
 if(paint(el,html)&&ctx.kind==='architect')loadDocuments(el);
 if(ctx.kind==='qa')updateQaFrame(run);
}
async function loadDocuments(root){const projectId=state.project.id;for(const doc of root.querySelectorAll('[data-doc-path]')){const body=doc.querySelector('.ws-doc-body');try{const r=await fetch('/api/artifact-text?project_id='+encodeURIComponent(projectId)+'&path='+encodeURIComponent(doc.dataset.docPath));if(!r.ok)throw Error('This document could not be loaded.');const text=await r.text();if(body.isConnected)body.innerHTML=markdown(text);}catch(err){if(body.isConnected)body.innerHTML=`<p class="hint">${esc(err.message)}</p>`;}}}
// The QA browser frame: live while a check runs (refreshed with each poll), else the last captured frame.
function updateQaFrame(run){const image=$('qa-frame'),v=run?.browser_view;if(!image||!v?.image)return;$('qa-frame-status').textContent=v.status==='running'?'Live browser · updating after each action':v.status==='unavailable'?'No frame was captured':'Last captured frame';const src='/api/qa-image?project_id='+encodeURIComponent(state.project.id)+'&name='+encodeURIComponent(v.image)+(v.status==='running'?'&t='+Math.floor(Date.now()/900):'');if(image.getAttribute('src')!==src)image.src=src;image.closest('.qa-frame-open').dataset.lightbox=src;}

let lastAttentionSound=0;
function customerAttention(){return (state.attention||[]).filter(i=>i.kind==='question'||i.kind==='result');}
function renderAttention(){const items=customerAttention();for(const [name,f] of figures){const pending=items.filter(i=>i.agent===name);f.label.classList.toggle('needs-attention',!!pending.length);f.label.title=pending.length?`${pending.length} item${pending.length===1?'':'s'} for you · Click to see`:'Open conversation';if(pending.length){f.label.insertAdjacentHTML('afterbegin','<span class="attention-wave" aria-hidden="true">✋</span>');f.label.querySelector('small').textContent=`${pending.length} item${pending.length===1?'':'s'} for you`;}}if(items.length&&!document.hidden&&!$('modal').open&&performance.now()-lastAttentionSound>60000){chime();lastAttentionSound=performance.now();}}

// Theo's questions (with their choices) and results waiting for a decision, in the acceptance test's look. A question of
function showCustomerAttention(){const items=customerAttention();if(!items.length)return;if(items.length===1&&items[0].kind==='result'){const task=state.tasks.find(t=>t.id===items[0].task_id);if(task)return showCustomerDialogue(task);}const asking=items.some(i=>i.kind==='question'&&!i.advisory),advice=items.every(i=>i.advisory);
 const roomId=state.project?.id,roomName=state.project?.title||'This project';
 openModal(advice?roomName:'Theo has something for you',`<div class="theo-asks"><p class="uat-theo"><span class="theo-avatar">${advice?'C':'T'}</span><span><b>${advice?'Cleo':'Theo'}</b> · ${advice?'Your replies are optional. Cleo will add them to the customer record.':asking?'Your answer decides how the team continues. They wait for it.':'A result is waiting for you to test.'}</span></p>${items.map((item,index)=>item.kind==='result'?`<section class="uat-card"><div class="section-kicker">ACCEPTANCE TEST</div><h3>${esc(item.message)}</h3><button data-attention-task="${item.task_id}" class="primary">See the result</button></section>`:`<section class="uat-card"><div class="section-kicker">${item.advisory?(advice?'QUESTION '+(index+1)+' OF '+items.length:'CLEO  /  '+esc(roomName)):'QUESTION'}</div><h3>${esc(item.message)}</h3><div class="theo-answer" id="question-${esc(item.question_id)}"></div></section>`).join('')}<button type="button" class="uat-link" id="attention-chat">Talk to Theo</button></div>`,advice?(items.length===1?'A QUESTION FROM CLEO':'QUESTIONS FROM CLEO'):asking?'A QUESTION FROM THEO':'FROM THEO');
 $('attention-chat').onclick=()=>{$('modal').close();openChat('Theo')};document.querySelectorAll('[data-attention-task]').forEach(b=>b.onclick=()=>showTask(Number(b.dataset.attentionTask)));
 for(const q of state.project.customer_questions||[]){
  const el=$('question-'+q.id);if(!el)continue;
  const validate=()=>{
   if(!roomId||state.project?.id!==roomId||modalProjectId!==roomId||state.project.closed_at||state.project.closed)
    throw Error('This question belongs to '+roomName+'. Reopen it in that room.');
   if(!state.project.customer_questions?.some(item=>item.id===q.id&&!item.answer))
    throw Error('That question is no longer open. Your draft has not been sent.');
  };
  const actions=q.assignment_actions;
  const options=actions?Object.entries(actions):(q.choices||[]).map(label=>['',label]);
  let selected=actions?'hold':'';
  const consequences={
   hold:'Task #'+q.task_id+' stays paused until you move it to To do. A comment alone keeps it paused.',
   retry:'Theo can restart #'+q.task_id+' after receiving your instructions. The previous retry stays off the queue.',
   deliver:'Theo will set #'+q.task_id+' aside and prepare what works for your review. Nothing is accepted automatically.',
   drop:'Theo will set #'+q.task_id+' aside and review the remaining work. Saved files stay in the project.'
  };
  const notice=actions?consequences[selected]:q.advisory?(advice?'':'Optional. Cleo will add your reply to the customer record.'):'The team waits for your answer. Work under way finishes. Nothing new starts until you reply.';
  const buttons=options.map(([id,label])=>`<button type="button" class="question-choice" aria-pressed="${!!id&&id===selected}">${esc(label)}</button>`).join('');
  el.innerHTML=`<p class="wait-note"${notice?'':' hidden'}>${esc(notice)}</p>${buttons?`<div class="theo-choices" role="group" aria-label="Choices">${buttons}</div>`:''}<label class="field">${actions?'Comment for Theo (optional)':'Your answer'}<textarea placeholder="${actions?'Add conditions or a note':buttons?'Pick a choice above, or write your own answer':'Write your answer'}"></textarea></label><div class="uat-send"><div class="attachment-slot"></div><button class="answer-question primary">Send to ${q.advisory?'Cleo':'Theo'}</button></div>`;
  const files=projectUI?.questionTray?.(el.querySelector('.attachment-slot'),validate);
  const choices=el.querySelectorAll('.question-choice'),note=el.querySelector('.wait-note');
  if(actions)note.setAttribute('aria-live','polite');
  choices.forEach((b,index)=>b.onclick=()=>{
   if(actions){selected=options[index][0];note.textContent=consequences[selected];}
   else el.querySelector('textarea').value=b.textContent;
   choices.forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
  });
  const button=el.querySelector('.answer-question');
  button.onclick=handle(()=>submitModal(button,'Sending answer…',async acknowledge=>{
   validate();
   const body={id:q.id,project_id:roomId,answer:el.querySelector('textarea').value};
   if(files)body.attachment_ids=files();
   if(actions)body.assignment_action=selected;
   await api('customer-answer',body);acknowledge();
   // An answer to one optional question must leave the other drafts and attachments in place.
   if(el.isConnected&&modalProjectId===roomId){
    const card=el.closest('.uat-card');
    const others=[...$('modal-body').querySelectorAll('.theo-answer')].filter(s=>s!==el);
    if(card&&others.length&&(q.advisory||others.some(s=>s.querySelector('textarea')?.value.trim()||s.querySelector('.attachment-chip')))){
     card.remove();toast('Answer saved in '+roomName+'.');
    }else $('modal').close();
   }
   await pollOnce();
  }));
 }
}
function frameTableCamera(){const distance=Math.max(1.804,.6/(Math.tan(THREE.MathUtils.degToRad(camera.fov/2))*camera.aspect*.82));cameraGoal={position:new THREE.Vector3(0,1.3,.346+distance),target:new THREE.Vector3(0,1.3,.346),duration:650};}
function openTablePreview(){if(!state?.project)return;const snapshot=state;setView('office');mode='table';$('home-view').classList.remove('active');$('shared-table').classList.add('active');$('shared-table').setAttribute('aria-current','page');$('view-help').textContent='Project computer · Solution, files and your terminal · Double-click outside to return';document.querySelector('.scene-heading').hidden=true;controls.minDistance=.3;controls.enabled=false;frameTableCamera();const panel=document.createElement('section');panel.id='table-preview';world.append(panel);mountComputer(panel,{state:snapshot,frame:PREVIEW_FRAME,previewURL,resizeButton,feedbackLabel:FEEDBACK_LABEL,relaunchIcon,onClose:()=>setView('office'),onFeedback:captureTableFeedback,onResize:()=>bindResize('resize-table',panel),programPanel,bindProgramPanels,onDossier:()=>projectUI.dossier()});}
async function captureTableFeedback(){const panel=$('table-preview'),frame=$('table-app'),button=$('table-comment'),taskId=Number(panel.dataset.feedbackTask||$('table-task').value),taskVersion=Number(panel.dataset.taskVersion),projectId=state.project.id,id=crypto.randomUUID();if(!Number.isInteger(taskVersion))throw Error('Reopen the preview before sending feedback.');button.disabled=true;button.textContent='Capturing…';try{const shot=await new Promise((resolve,reject)=>{const timer=setTimeout(()=>{removeEventListener('message',receive);reject(Error('Capture unavailable. Try again after the preview loads.'));},15000);function receive(e){if(e.source!==frame.contentWindow||e.data?.type!=='atelier:captured'||e.data.id!==id)return;clearTimeout(timer);removeEventListener('message',receive);e.data.error?reject(Error(e.data.error)):resolve(e.data);}addEventListener('message',receive);frame.contentWindow.postMessage({type:'atelier:capture',id},'*');});const el=$('table-feedback');if(!el||!panel.isConnected||panel.dataset.computerTab!=='solution'||frame.hidden||$('table-app')!==frame||Number($('table-task')?.value)!==taskId||Number(panel.dataset.taskVersion)!==taskVersion||state.project?.id!==projectId)return;const owner=state.tasks.find(t=>t.id===taskId)?.owner||'the team';el.hidden=false;el.innerHTML=`<h3>Tell ${esc(owner)} what you would like changed</h3><img alt="Captured preview viewport" src="${esc(shot.image)}"><textarea id="table-message" placeholder="What did you notice? What would you prefer?"></textarea><div><button id="cancel-table-feedback">Keep testing</button><button id="send-table-feedback" class="primary">Send screenshot & comment</button></div>`;$('cancel-table-feedback').onclick=()=>el.hidden=true;$('send-table-feedback').onclick=handle(async()=>{const sent=await api('screen-feedback',{project_id:projectId,task_id:taskId,task_version:taskVersion,message:$('table-message').value,image:shot.image,viewport:shot.viewport});el.innerHTML=`<h3>Sent to ${esc(sent?.owner||owner)}</h3><p>${esc(sent?.note||'Your comment and captured screen are saved together.')}</p><button id="return-testing">Keep testing</button>`;$('return-testing').onclick=()=>el.hidden=true;await pollOnce();});}catch(e){toast(e.message);}finally{button.disabled=false;button.innerHTML=FEEDBACK_LABEL;}}
function positionTableScreen(){const el=$('table-preview');if(!el||el.classList.contains('screen-maximized'))return;if(camera.position.z-activeRoom.position.z<=.34){el.style.visibility='hidden';return;}pinScreen(el,[[-.6,.35],[.6,.35],[.6,-.35],[-.6,-.35]].map(([x,y])=>project(new THREE.Vector3(x,1.3+y,.346))));}

$('shared-table').onclick=openTablePreview;

// The acceptance test (UAT): the result to try on the left with what to check; on the right what the team
// did and one decision, Accept or Request changes. The decision stays in view; only the left side scrolls.
function showCustomerDialogue(t){return handle(async()=>{const projectId=state.project?.id,epoch=++modalEpoch;const presentation=(t.preview||t.program)?await api('presentation',{id:t.id,project_id:projectId}):null;if(projectId!==state.project?.id||epoch!==modalEpoch)return;const latest=state.tasks.find(x=>x.id===t.id);if(!latest||latest.version!==t.version||latest.customer_status?.action!=='decide')return toast('This result is no longer awaiting your decision. Theo will update you when it is ready.');
 const shown=presentation||t,brief=decisionBrief(t),revision=decisionRevision(t),criteria=(t.acceptance_criteria||[]).map(String).filter(c=>c.trim()),note=deliveryPoints(t.solution),limits=[...(t.review?.limits||[]),...(t.review?.coverage_gaps||[])].map(String).filter(l=>l.trim()),program=shown.program?programPanel(shown.program,t.id,presentation?.id||''):'';
 const url=t.preview?esc(previewURL(shown)):'';
 const result=t.preview?`<div class="uat-frame"><div class="uat-frame-bar"><b>The result</b><button type="button" id="uat-fullscreen" aria-pressed="false">${expandIcon}<span>Full screen</span></button><a href="${url}" target="_blank" rel="noopener">Open in new tab ↗</a></div><iframe title="Result to review" ${PREVIEW_FRAME} src="${url}"></iframe></div>${program}`:program||'<p class="uat-empty">The team has not attached a preview. Ask Theo to explain or show the result before deciding.</p>';
 const tryList=criteria.length?`<section class="uat-try"><h3>What to try <small id="uat-try-count"></small></h3><p class="hint">Tick each point once you have seen it work. Theo receives what you ticked with your feedback.</p><ul class="uat-checklist">${criteria.map((c,i)=>`<li><label><input type="checkbox" data-criterion="${i}"><span>${esc(c)}</span></label></li>`).join('')}</ul></section>`:'';
 const did=note||limits.length?`<section class="uat-did"><h3>What the team did</h3>${note?`<div class="rich-text uat-note" id="uat-note">${markdown(note)}</div><button type="button" class="uat-link" id="uat-more" hidden>Show more</button>`:''}${limits.length?`<div class="uat-limits"><b>Known limits</b><p>What QA could not check:</p><ul>${limits.map(l=>`<li>${esc(l)}</li>`).join('')}</ul></div>`:''}</section>`:'';
 const decision=`<section class="uat-decision" id="uat-decision" aria-labelledby="uat-question"><h3 id="uat-question">${esc(brief.title)}</h3><fieldset class="uat-switch"><legend class="sr-only">Your decision</legend><label><input type="radio" name="uat-choice" id="decision-accept" value="accept"><span>Accept</span></label><label><input type="radio" name="uat-choice" id="decision-change" value="change"><span>Request changes</span></label></fieldset><p class="hint" id="uat-choose">Test the result, then choose.</p><div class="uat-option" id="uat-accept" hidden><p>${esc(brief.acceptNote)}</p><button id="customer-accept" class="primary">${esc(brief.acceptLabel)}</button></div><div class="uat-option" id="uat-change" hidden><label class="field">${esc(brief.change)}<textarea id="customer-feedback" rows="4" placeholder="${esc(brief.placeholder)}"></textarea></label><div class="uat-send"><div class="attachment-slot"></div><button id="customer-send" class="primary" disabled>Send to the team</button></div><p class="hint">Theo starts a new cycle: your feedback becomes revision ${revision+1} and the team works on it; you’ll be asked again.</p></div><button type="button" class="uat-link" id="customer-explain">Theo, explain what I’m deciding</button></section>`;
 openModal(t.delivery_scope==='final'?'Final solution proposed':t.title,`<div class="uat"><p class="uat-theo"><span class="theo-avatar">T</span><span><b>Theo</b> · ${esc(brief.intro)}</span></p><div class="uat-test">${result}${tryList}</div><div class="uat-side">${did}${decision}</div></div>`,`${brief.scopeLabel} · ${revision?'revision '+revision:'first version'}`);
 customerDecision={taskId:t.id,version:t.version};bindProgramPanels($('modal'));
 const modal=$('modal'),full=$('uat-fullscreen'),boxes=[...modal.querySelectorAll('[data-criterion]')],noteText=$('uat-note'),more=$('uat-more');
 if(full)full.onclick=()=>{const on=modal.classList.toggle('application-maximized');full.setAttribute('aria-pressed',String(on));full.innerHTML=on?`${shrinkIcon}<span>Exit full screen</span>`:`${expandIcon}<span>Full screen</span>`;};
 const counted=()=>{if($('uat-try-count'))$('uat-try-count').textContent=`${boxes.filter(b=>b.checked).length} of ${boxes.length} confirmed`};counted();boxes.forEach(b=>b.onchange=counted);
 if(noteText&&more){const clamped=noteText.scrollHeight>noteText.clientHeight+1;noteText.classList.toggle('clamped',clamped);more.hidden=!clamped;more.onclick=()=>{const open=noteText.classList.toggle('expanded');more.textContent=open?'Show less':'Show more';};}
 const choose=()=>{const choice=modal.querySelector('input[name="uat-choice"]:checked')?.value;$('uat-accept').hidden=choice!=='accept';$('uat-change').hidden=choice!=='change';$('uat-choose').hidden=!!choice;if(choice==='change')$('customer-feedback').focus();renderCustomerDecision();};
 $('decision-accept').onchange=choose;$('decision-change').onchange=choose;$('customer-feedback').oninput=renderCustomerDecision;
 $('customer-accept').onclick=handle(()=>submitModal($('customer-accept'),'Recording acceptance…',async acknowledge=>{await api('task',{id:t.id,state:'done',presentation_id:presentation?.id,project_id:projectId});acknowledge();await pollOnce();if(state.tasks.find(x=>x.id===t.id)?.delivery_id)return showAcceptedDelivery(state.tasks.find(x=>x.id===t.id).delivery_id);openModal('Thanks — your choice is recorded.',`<p>${esc(brief.acceptNote)}</p><p>${state.tasks.find(x=>x.id===t.id)?.implementation_task?'Linus is queued to implement this direction in task #'+state.tasks.find(x=>x.id===t.id).implementation_task+'. The team will test the updated result before bringing it back.':'Your acceptance is saved.'}</p>`,'THEO');}));
 $('customer-send').onclick=handle(()=>submitModal($('customer-send'),'Sending feedback…',async acknowledge=>{const decided=customerDecision,feedback=acceptanceFeedback($('customer-feedback').value,boxes.map(b=>({text:criteria[Number(b.dataset.criterion)],confirmed:b.checked})));decided.sending=true;renderCustomerDecision();try{await api('changes',{id:t.id,feedback});acknowledge();}finally{decided.sending=false;renderCustomerDecision();}
  if(customerDecision!==decided||!modal.open)return pollOnce();customerDecision=null;const screen=modal.querySelector('.uat');screen.classList.add('uat-done');screen.innerHTML=`<section class="uat-sent" role="status"><span class="theo-avatar">✓</span><b>Sent. Theo is planning the next cycle.</b><p>Your feedback becomes revision ${revision+1}. You’ll be asked again when the team has the next result.</p></section>`;$('modal-eyebrow').textContent='ACCEPTANCE TEST · SENT TO THE TEAM';const sent=modalEpoch;setTimeout(()=>{if(sent===modalEpoch&&modal.open)modal.close()},1500);await pollOnce();}));
 $('customer-explain').onclick=handle(async()=>{await api('chat',{agent:'Theo',message:'The customer is unsure what decision you need on task #'+t.id+' ('+t.title+'). Explain in plain language what they are looking at, the specific choice needed, and what happens next. Do not ask them to inspect technical details. If a preference is needed, use ask_customer with clear options.'});$('modal').close();openChat('Theo');await pollOnce();});
})();}
const shrinkIcon='<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 14h6v6M3 21l7-7M20 10h-6V4M21 3l-7 7"/></svg>';
// In full screen the dialog's close button is hidden: Escape returns to the acceptance test instead of closing it.
$('modal').addEventListener('cancel',e=>{if(modalSubmission){e.preventDefault();return;}const full=$('uat-fullscreen');if(full&&$('modal').classList.contains('application-maximized')){e.preventDefault();full.click();}});

function renderCustomerDecision(){
 if(!customerDecision||!$('modal').open||!$('customer-accept'))return;
 const t=state.tasks.find(t=>t.id===customerDecision.taskId),valid=t?.version===customerDecision.version&&t?.customer_status?.action==='decide';
 if(!modalSubmission)customerDecision.invalid ||= !valid;const closed=customerDecision.invalid||!!modalSubmission;for(const id of ['decision-accept','decision-change','customer-accept'])$(id).disabled=closed;$('customer-send').disabled=closed||!!customerDecision.sending||!$('customer-feedback').value.trim();
 if(!valid&&!modalSubmission&&!$('decision-stale')){const notice=document.createElement('p');notice.id='decision-stale';notice.setAttribute('role','status');notice.textContent='This result has changed since you opened it. Close this view; Theo will show the updated result when it is ready.';$('uat-decision').prepend(notice);}
}

function renderProjectStatus(){const status=offTimeStatus(projectStatus(state),state);let panel=$('project-activity');if(!panel){panel=document.createElement('button');panel.id='project-activity';document.querySelector('.scene-heading').append(panel);}panel.hidden=power.dark;panel.className='project-activity '+status.kind;panel.innerHTML=`<span class="activity-indicator"></span><span><b>${esc(status.title)}</b><small>${esc(status.detail)}</small></span>`;panel.onclick=()=>{if(status.paused)return roomPause.explain();if(status.kind==='customer')return showCustomerAttention();if(status.coordination)return openChat('Theo');if(status.kind==='blocked')return showTeamIssue();if(status.recovery)return showBlocker();if(status.kind==='accepted')return showAcceptedDelivery();openModal(status.title,`<p>${esc(status.detail)}</p>${status.held.length?'<p>The team is also following up on these unfinished items. Theo’s updates explain what is recorded so far.</p>':''}${status.held.map(t=>`<button class="blocked-task-link" data-blocked-task="${t.id}">#${t.id} · ${esc(t.title)} ↗</button>`).join('')}`,'PROJECT STATUS');document.querySelectorAll('[data-blocked-task]').forEach(b=>b.onclick=()=>showTeamIssue(Number(b.dataset.blockedTask)));};
 for(const [name,f] of figures){f.blocked=status.kind==='blocked'&&name==='Theo';f.label.classList.toggle('verification-blocked',f.blocked);if(f.blocked){f.label.querySelector('small').textContent='Handling an issue';f.label.title='What happened and what the team is doing';}}
 $('active-count').textContent=status.kind==='blocked'?'Team follow-up needed':`${status.active.length} active · ${state.agents.length} teammates`;
 roomStats.render();
}

// Startup failures have a concrete service cause and recovery actions.
function showStartupIssue(){
 const status=projectStatus(state);if(!status.projectIssue)return toast('The team has already resumed.');
 const pid=state.project.id,kickoff=state.runs.find(r=>r.id===state.project.kickoff_run_id),recovery=state.project.orchestration_recovery;
 const count=state.tasks.length,canRetry=!status.active.length&&!count&&['failed','interrupted','cancelled'].includes(kickoff?.status);
 const explanation=status.startupTimeout?'The model service did not finish its reply before the time limit. Theo could not finish starting the team.':/model.*(available|returned)|endpoint|reasoning level/i.test(status.startupError)?'The selected model or connection is unavailable for this project. The team needs a working connection to continue.':'The team stopped while starting this project. The recorded error is available below.';
 const attempts=recovery?.kickoff_run_id===kickoff?.id?'Theo also attempted recovery. '+(recovery.status==='failed'?'That attempt stopped before resolving the problem.':'Its recorded status is '+recovery.status+'.'):'';
 openModal('The team could not start yet',`<div class="theo-intro"><span class="theo-avatar">T</span><div><b>Theo · Your product manager</b><p>${esc(explanation)}</p></div></div><p>${esc(attempts)}</p><p>${count?'Existing project work is saved.':'Your brief and reference files are saved. No tasks have been created yet.'}</p><p class="hint">${canRetry?'Retry starting with the saved brief, or choose another model for this room.':'Open Theo’s workspace to inspect the saved work and continue from there.'}</p><div class="actions">${canRetry?'<button id="retry-project-start" class="primary">Retry starting project</button>':''}<button id="startup-model-settings">This room’s model</button><button id="startup-theo">Talk to Theo</button></div><p id="startup-action-status" role="status"></p><details><summary>Recorded service error</summary><pre>${esc(status.startupError||'No detailed error was recorded.')}</pre></details>`,'PROJECT STARTUP');
 const root=$('startup-action-status'),valid=()=>root.isConnected&&state.project?.id===pid;
 $('startup-model-settings').onclick=showTeamDefaults;$('startup-theo').onclick=()=>{$('modal').close();openChat('Theo')};
 if($('retry-project-start'))$('retry-project-start').onclick=handle(async()=>{const button=$('retry-project-start');button.disabled=true;root.textContent='Restarting from your saved brief…';try{await api('kickoff',{project_id:pid});await pollOnce();if(valid()){$('modal').close();toast('Theo is restarting from your saved brief.');openChat('Theo')}}catch(e){if(valid())root.textContent=e.message;throw e}finally{if(valid())button.disabled=false}});
}

// Internal problems are explained, never handed to the customer: what happened, what the team
// is doing, and that nothing is needed from them (task.issue is written server-side from the
// recovery record, collaboration_policy.customer_issue). Decisions arrive only as Theo's questions.
function showTeamIssue(taskId){
 const status=projectStatus(state);if(status.projectIssue)return showStartupIssue();
 const tasks=taskId?status.held.filter(t=>t.id===taskId):status.held;if(!tasks.length)return toast('This issue is no longer active.');
 openModal('What’s happening with your project',`<p class="hint">Nothing is needed from you. The team solves technical problems itself; Theo asks you only about what you want.</p>${tasks.map(t=>`<section class="team-issue"><h3>#${t.id} · ${esc(t.title)}</h3><p><b>What happened.</b> ${esc(t.issue?.what||`Work on “${t.title}” is unfinished.`)}</p><p><b>What the team is doing.</b> ${esc(t.issue?.doing||'The team will pick it up again; the discussion shows the latest.')}</p></section>`).join('')}<div class="actions"><button id="team-issue-discussion">See the team’s discussion</button></div>`,'TEAM UPDATE');
 $('team-issue-discussion').onclick=()=>showBlocker(taskId);
}

// The team's own discussion of a problem: room activity, not a customer dialog.
function showBlocker(taskId){
 const status=projectStatus(state);if(status.projectIssue)return showStartupIssue();const task=status.held.find(t=>t.id===taskId)||status.held.at(-1);
 const meeting=state.meetings?.find(m=>['verification_recovery','orchestration_recovery'].includes(m.kind)&&(!taskId||m.task_id===taskId));
 if(!task&&!meeting&&!status.projectIssue)return toast('This issue is no longer active.');
 $('modal').close();selected=null;$('chat').hidden=true;setView('office');
 if(meeting){
  cameraGoal={position:new THREE.Vector3(7,9,12),target:new THREE.Vector3(0,.8,.3)};roomFramed=true;
  $('view-help').textContent=`${meeting.a} and ${meeting.b} · Team recovery meeting · Double-click outside to go back to the room`;
 }else $('view-help').textContent=task?.resume_required?'Work is paused. The task board shows the saved pause and next step.':status.detail;
 workspacePanel.reveal('room-panel');
 $('room-chat').scrollTop=$('room-chat').scrollHeight;
 $('room-panel').classList.remove('recovery-focus');void $('room-panel').offsetWidth;$('room-panel').classList.add('recovery-focus');
}

function showAcceptedDelivery(id=state.project?.delivery_id){
 const delivery=state.project?.deliveries?.find(d=>d.id===id);if(!delivery)return;
 const receipt=deliveryReceipt(delivery,state.tasks);
 openModal(receipt.title,`<div class="customer-conversation"><div class="theo-intro"><span class="theo-avatar">✓</span><div><b>Theo · Your product manager</b><p>${esc(receipt.intro)}</p><p class="delivery-progress">${esc(receipt.progress)}</p></div></div><div class="customer-result"><b>${esc(receipt.taskTitle)}</b>${delivery.preview?`<iframe title="Accepted product" class="preview-frame" ${PREVIEW_FRAME} src="${previewURL(delivery)}"></iframe><div class="preview-controls">${resizeButton('maximize-application')}<a href="${previewURL(delivery)}" target="_blank" rel="noopener">Open in new tab ↗</a></div>`:''}${delivery.program?programPanel(delivery.program,delivery.task_id,delivery.id):''}</div><section class="customer-choice"><span class="accepted-badge">✓ ${esc(receipt.status)}</span><h3>${esc(receipt.packageTitle)}</h3><p>${receipt.final?'Download the final solution as a ZIP.':'Download the frozen files for this accepted task.'}</p><a class="button primary" id="download-accepted" href="/api/archive?delivery=${encodeURIComponent(delivery.id)}&project_id=${encodeURIComponent(state.project.id)}" download>${esc(receipt.downloadLabel)}</a><p class="hint">This downloads the files. It does not publish a public website.</p>${delivery.recovered?'<p class="hint">For this earlier approval, the saved copy was created from the current project files.</p>':''}</section></div>`,receipt.eyebrow);
 bindResize('maximize-application',$('modal'),'application-maximized');bindProgramPanels($('modal'));
}
