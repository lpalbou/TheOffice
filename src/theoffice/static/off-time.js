// Time off in the room, scripted on the client with no inference. While a room is paused, once it is delivered or
// closed, and for a teammate left idle for a while in a room where others work, teammates leave their desks for short
// scenes: the couch, the theme's game (ping-pong, table football or darts, GAMES in room-themes.js), a chat in pairs, a
// stretch at the desk, or (during a celebration) a cheer around the meeting table. A scene lasts 20 to 60 seconds; then
// they wander to the next one, or in a working room back to their desk. A scene is a walk to its spots (routes around the
// furniture, the theme's decor and the game, as consult-walk.js plans them) and a pose there: seated, a paddle and a ball
// over the table, hands on the rods, darts thrown at the board, a cup in hand, arms stretched. Nothing is said: the name
// card reads what the teammate is doing ("On the couch", "Playing ping-pong", "Taking a break"); no speech is invented.
// The server's positions always win: a teammate who gets a run, a walk, a partner, a visit or a consultation from the
// server leaves the scene at once and hurries where the server puts them. The room's mode is the engine's status for it
// (`state.projects[i].status`: paused, delivered or closed), and the random choices come from a seeded generator, so a
// sequence can be replayed (tests set the seed and shorter durations through `options`). A click on the game opens the
// game view (app.js): `view()` frames the game (gameFraming) and `watch()` says whether anyone is playing it.
import * as THREE from 'three';
import {planRoute,roomObstacles,consultation} from './consult-walk.js';
import {ROOM_THEMES,GAMES,themeName} from './room-themes.js';
import {WALL_X} from './architecture-wall.js';

export const OFF_TIME_LABELS={couch:'🛋️ On the couch','ping-pong':'🏓 Playing ping-pong','table-football':'⚽ Playing table football',dartboard:'🎯 Playing darts',chat:'☕ Taking a break',stretch:'Taking a break',celebrate:'🎉 Celebrating'};
// The sofa by the right wall (app.js builds it at x 9.12..10.47, z -0.5..2.7, its cushions .65 m high): three seats
// facing the room, near its front edge so the legs hang over it, reached from in front of it.
export const COUCH={seats:[-.25,1.1,2.45].map(z=>[9.55,z]),front:8.35,height:.65,heading:-Math.PI/2};
// Where two teammates stand and talk: by the coffee corner, below the board, beside the sofa, between the left desks.
// A pair too close to the theme's game is left out.
export const CHAT_SPOTS=[[[-8.3,1],[-7.55,1.55]],[[3.2,-5],[4.1,-4.55]],[[8.05,4.75],[8.75,5.45]],[[-3.6,.45],[-3.1,1.25]]];
// Around the meeting table (centre 0, 0.3), in front of its tablet: where the team gathers to celebrate, facing it.
export const CELEBRATION_SPOTS=[-20,-70,-125,115,165].map(d=>{const a=d*Math.PI/180;return [Math.sin(a)*1.75,.3+Math.cos(a)*1.75];});
export const TABLE=[0,.3];
// The backup unit by the right wall (power.js), which routes keep clear of.
const UNIT_RECT=[10.1,-3.95,11,-2.55];
const BODY=.4,serverMoves=a=>a.state==='walking'||!!a.target||!!a.partner;
export function rng(seed){let a=seed>>>0;return ()=>{a=a+0x6d2b79f5>>>0;let t=a;t=Math.imul(t^t>>>15,t|1);t^=t+Math.imul(t^t>>>7,t|61);return ((t^t>>>14)>>>0)/4294967296;};}

// The room's time-off mode from the engine's status: 'paused', 'finished' (delivered or closed) or 'working'.
export function roomMode(state){
 const p=state?.project;if(!p)return null;const status=state.projects?.find(x=>x.id===p.id)?.status;
 return status==='paused'?'paused':status==='delivered'||status==='closed'?'finished':'working';
}
// The status card while the team is off: a paused room says so; a delivered one says the team celebrates. The title
// is time off's; a status that already describes the pause (its kind 'paused') keeps its own detail and fields, and a
// question or result waiting for the customer keeps its kind, so the card still opens it.
export function offTimeStatus(status,state){
 if(roomMode(state)==='paused'){const title='Paused · the team is taking time off';
  if(status.kind==='paused')return {...status,title};
  return status.kind==='customer'?{...status,title,detail:'Theo still has a question or result for you: look for his raised hand.'}:{...status,kind:'paused',title,detail:'Work under way finishes; nothing new starts until the room is resumed.'};}
 if(status.kind==='accepted')return {...status,title:'Delivered · the team celebrates',detail:'Your saved build is ready. Open it or download the package to share.'};
 return status;
}
export function gameOf(theme){return ROOM_THEMES[themeName(theme)].decor.find(d=>GAMES[d.kind])||null;}
// Where a game stands and where its players stand, in room coordinates. A table's long side is `along`; ping-pong
// players stand past its ends, table-football players past its long sides; the dart thrower stands at the line.
export function gameLayout(spec){
 if(!spec)return null;const g=GAMES[spec.kind];
 if(spec.kind==='dartboard'){const [z,y]=spec.at;return {kind:spec.kind,board:[WALL_X+.088,y,z],radius:g.radius,players:[{x:WALL_X+.1+g.throw,z,heading:-Math.PI/2}],rect:null};}
 const [x,z]=spec.at,turn=spec.turn||0,along=[Math.cos(turn),-Math.sin(turn)],across=[Math.sin(turn),Math.cos(turn)],L=g.length,W=g.width;
 const hx=Math.abs(along[0])*L/2+Math.abs(across[0])*W/2,hz=Math.abs(along[1])*L/2+Math.abs(across[1])*W/2;
 const pingPong=spec.kind==='ping-pong',axis=pingPong?along:across,reach=pingPong?L/2+.55:W/2+.42;
 const players=[-1,1].map(s=>{const px=x+axis[0]*reach*s,pz=z+axis[1]*reach*s;return {x:px,z:pz,heading:Math.atan2(x-px,z-pz)};});
 return {kind:spec.kind,center:[x,z],along,across,length:L,width:W,height:g.height,players,rect:[x-hx,z-hz,x+hx,z+hz]};
}
// The game view's camera, {position, target, distance} in room coordinates, for a camera of `fov` (vertical, degrees)
// and `aspect`: the table (or the board) and every player's place, head to feet, fill the view, clear of its edges and
// of the toolbar along its bottom. A table is seen from across the players' line on the room's open front, turned
// `swing` toward the side wall nearer the game (so the camera looks into the room) and raised `rise`, steeper over a
// table football so the rods show between its players. The darts are seen from the room's side of the throw, `swing`
// off the line behind the thrower and high enough to look over their head at the board's face.
const GAME_LOOK={'ping-pong':{swing:.2,rise:.7},'table-football':{swing:.3,rise:.9},dartboard:{swing:.5,rise:.4}};
export function gameFraming(layout,{fov=38,aspect=1.6}={}){
 if(!layout)return null;
 const {swing,rise}=GAME_LOOK[layout.kind],points=layout.players.flatMap(p=>[.05,2.25].flatMap(y=>[[-.3,-.3],[-.3,.3],[.3,-.3],[.3,.3]].map(([dx,dz])=>new THREE.Vector3(p.x+dx,y,p.z+dz))));
 let axis;
 if(layout.board){const [bx,by,bz]=layout.board,r=layout.radius;for(const [dy,dz] of [[-r,-r],[-r,r],[r,-r],[r,r]])points.push(new THREE.Vector3(bx,by+dy,bz+dz));axis=[1,0];}
 else{const [x0,z0,x1,z1]=layout.rect,[a,b]=layout.players,d=Math.hypot(b.x-a.x,b.z-a.z);for(const [x,z] of [[x0,z0],[x0,z1],[x1,z0],[x1,z1]])points.push(new THREE.Vector3(x,layout.height,z));axis=[(b.x-a.x)/d,(b.z-a.z)/d];}
 const target=new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3());
 let across=[-axis[1],axis[0]];if(across[1]<-1e-6||(Math.abs(across[1])<1e-6&&across[0]<0))across=across.map(v=>-v);
 const side=layout.board?1:Math.sign(axis[0]*target.x+axis[1]*target.z)||1,[main,turn]=layout.board?[axis,across]:[across,axis.map(v=>v*side)];
 const h=[main[0]*Math.cos(swing)+turn[0]*Math.sin(swing),main[1]*Math.cos(swing)+turn[1]*Math.sin(swing)];
 const dir=new THREE.Vector3(h[0]*Math.cos(rise),Math.sin(rise),h[1]*Math.cos(rise)).normalize(),cam=new THREE.PerspectiveCamera(fov,aspect,.1,200),v=new THREE.Vector3();
 const fits=()=>points.every(p=>{v.copy(p).project(cam);return v.z<1&&Math.abs(v.x)<=.66&&v.y<=.62&&v.y>=-.58;});
 let distance=1.5;for(;distance<60;distance+=.05){cam.position.copy(target).addScaledVector(dir,distance);cam.lookAt(target);cam.updateMatrixWorld();if(fits())break;}
 return {position:target.clone().addScaledVector(dir,distance).toArray(),target:target.toArray(),distance};
}
const smooth=(a,b,t)=>{const u=Math.max(0,Math.min(1,(t-a)/(b-a)));return u*u*(3-2*u);};
const facing=(from,to)=>Math.atan2(to[0]-from[0],to[1]-from[1]);

// `room` is the active room group, `figures` the app's figures by name, `decor()` the room's current decor (its theme
// and its props' footprints). The app calls update() once per frame with the state, step() for each figure (where it
// stands, or null when the server's position applies), pose() after the figure's own animation, and frame() for the
// balls and darts in flight. `watch(fn)` calls fn(playing) at once and whenever the game starts or stops (its players
// all in place, or not); watch(null) stops.
export function createOffTime({room,figures,decor,options={}}){
 const cfg={seed:20261110,idleMs:90000,sceneMs:[20000,60000],startMs:[250,2200],speed:2.4,chase:4.8,...options};
 let random=rng(cfg.seed);
 const between=(lo,hi)=>lo+random()*(hi-lo),walks=new Map(),scenes=new Set(),idleSince=new Map(),readyAt=new Map(),last=new Map(),eligible=new Map();
 let mode=null,project=null,decorShown=null,theme=null,game=null,extra=[],gathering=null,firstPicks=[],agents=[],othersBusy=new Set(),clock=0,watcher=null,watched=null;
 const playing=()=>!!game&&[...scenes].some(x=>x.kind==='game'&&x.t0!=null);
 // Balls and darts in flight live in their own group, added to the room on the first update (after the rooms overview
 // has copied the room's furniture for the other rooms, so they never appear there).
 const overlay=new THREE.Group();overlay.name='off-time';
 const ball=new THREE.Mesh(new THREE.SphereGeometry(.045,14,10),new THREE.MeshStandardMaterial({color:'#fbf8ef',roughness:.35}));ball.castShadow=true;ball.visible=false;overlay.add(ball);
 const dartMaterials=[new THREE.MeshStandardMaterial({color:'#c9ced3',roughness:.3,metalness:.8}),new THREE.MeshStandardMaterial({color:'#d9453b',roughness:.5,side:THREE.DoubleSide})];
 function dartMesh(){const g=new THREE.Group(),barrel=new THREE.Mesh(new THREE.CylinderGeometry(.009,.006,.11,8),dartMaterials[0]);barrel.rotation.z=Math.PI/2;g.add(barrel);
  for(const r of [0,Math.PI/2]){const flight=new THREE.Mesh(new THREE.PlaneGeometry(.05,.035),dartMaterials[1]);flight.position.x=.07;flight.rotation.x=r;g.add(flight);}g.visible=false;return g;}
 const darts=[0,1,2].map(()=>{const d=dartMesh();overlay.add(d);return {mesh:d,from:null,to:null,start:0};});

 function obstacles(name){
  const placed=agents.map(a=>{const f=figures.get(a.name);return f&&a.name!==name?{...a,x:f.g.position.x,z:f.g.position.z}:a;});
  return [...roomObstacles(placed,name),...extra];
 }
 // A route to a spot (through its approach point first, for a sofa seat), leaving a seat by its front first.
 function routeTo(w,pos,spot){
  const here=[pos.x,pos.z],route=[];
  if(w.seat!=null&&pos.x>COUCH.front+.05){here[0]=COUCH.front;here[1]=pos.z;route.push(here.slice());}w.seat=null;
  const goal=spot.approach||[spot.x,spot.z];route.push(...planRoute(here,goal,obstacles(w.name)));if(spot.approach)route.push([spot.x,spot.z]);
  return route;
 }
 function setTheme(d){
  decorShown=d;theme=d?.name||null;game=theme?gameLayout(gameOf(theme)):null;
  extra=[UNIT_RECT,...(d?.props||[]).filter(p=>!p.flat&&!p.wall&&!p.kind.startsWith('desk-')&&p.min[1]<2.25).map(p=>[p.min[0]-BODY,p.min[2]-BODY,p.max[0]+BODY,p.max[2]+BODY])];
  // A player stands at the table's edge, inside the room the walks keep around it: they walk to a point clear of the
  // furniture behind their spot, then step in, like into a sofa seat.
  if(game?.rect){const rects=[...roomObstacles(agents.map(a=>({station:a.station})),''),...extra],free=c=>!rects.some(r=>c[0]>r[0]&&c[0]<r[2]&&c[1]>r[1]&&c[1]<r[3]);
   for(const p of game.players){const away=[-Math.sin(p.heading),-Math.cos(p.heading)],side=[away[1],-away[0]];
    p.approach=[.5,.75,1.05].flatMap(d=>[0,.6,-.6].map(k=>[p.x+away[0]*d+side[0]*k,p.z+away[1]*d+side[1]*k])).find(free)||null;}}
  for(const s of [...scenes])if(s.kind!=='celebrate')finish(s);
  // A room that changes its look while the team is off plays its new game first.
  if(mode==='paused'||mode==='finished')firstPicks=game?['game','couch']:['couch'];
 }
 function isFree(a,attention){
  return !a.busy&&!serverMoves(a)&&!a.visit&&!consultation(a)&&!attention.has(a.name)&&!(a.pause_remaining>0)&&Array.isArray(a.home)&&Math.hypot(a.x-a.home[0],a.z-a.home[1])<.3;
 }
 // A teammate with no scene (or between two) who can take one now; `partner` asks whether they can join someone's.
 function available(name,partner=false){
  const w=walks.get(name);if(!eligible.get(name)||(w&&w.phase!=='wait'&&!(w.phase==='back'&&mode!=='working')))return false;
  if(mode==='working')return clock-(idleSince.get(name)??clock)>=cfg.idleMs&&(partner||[...othersBusy].some(n=>n!==name));
  return partner||clock>=(readyAt.get(name)??0);
 }
 // Leaving a scene: in a room that is off, wait where they stand for the next one; in a working room, go back to work.
 function release(name,w){
  if(!w)return;w.scene=null;w.role=0;
  if(mode!=='working'&&eligible.get(name)&&!gathering){w.phase='wait';w.route=w.seat!=null?[[COUCH.front,w.z]]:[];readyAt.set(name,clock+between(300,1600));}
  else {w.phase='back';w.route=null;}
 }
 function finish(s){scenes.delete(s);for(const name of s.members){const w=walks.get(name);if(w?.scene===s)release(name,w);}}
 // The server takes a teammate back: their scene ends (a pair's partner moves on) and they hurry to the server's spot.
 function abort(name){
  const w=walks.get(name);if(!w)return;const s=w.scene;
  if(s){s.members=s.members.filter(n=>n!==name);if(s.members.length&&(s.pair||s.kind==='game'))finish(s);else if(!s.members.length)scenes.delete(s);}
  w.scene=null;w.phase='back';w.route=null;w.chase=true;
 }
 function begin(kind,members,spots,extraFields={}){
  const s={kind,members,spots,until:clock+between(...cfg.sceneMs),t0:null,...extraFields};scenes.add(s);
  members.forEach((name,i)=>{const old=walks.get(name),f=figures.get(name);last.set(name,kind==='game'?game.kind:kind);
   walks.set(name,{name,scene:s,role:i,phase:'to',route:null,x:f?.g.position.x??0,z:f?.g.position.z??0,heading:old?.heading??null,seat:old?.seat??null,chase:false});});
  return s;
 }
 function pick(name){
  const a=agents.find(x=>x.name===name),partners=agents.filter(x=>x.name!==name&&available(x.name,true)).map(x=>x.name),options=[];
  const partner=()=>partners[Math.floor(random()*partners.length)];
  if(game&&![...scenes].some(s=>s.kind==='game')&&(game.players.length===1||partners.length))options.push({kind:'game',weight:3});
  const seats=COUCH.seats.map((_,i)=>i).filter(i=>![...scenes].some(s=>s.kind==='couch'&&s.seat===i));if(seats.length)options.push({kind:'couch',weight:3});
  const spots=CHAT_SPOTS.filter((pair,i)=>![...scenes].some(s=>s.kind==='chat'&&s.spot===i)&&!pair.some(p=>game&&game.players.some(q=>Math.hypot(q.x-p[0],q.z-p[1])<1.6)));
  if(spots.length&&partners.length)options.push({kind:'chat',weight:2});
  options.push({kind:'stretch',weight:mode==='working'?2:1});
  let choice=firstPicks.length&&options.find(o=>o.kind===firstPicks[0]);if(choice)firstPicks.shift();
  if(!choice){for(const o of options)if(o.kind===(last.get(name)===game?.kind?'game':last.get(name)))o.weight*=.25;let r=random()*options.reduce((t,o)=>t+o.weight,0);choice=options.find(o=>(r-=o.weight)<0)||options.at(-1);}
  if(choice.kind==='game'){const members=game.players.length===2?[name,partner()]:[name];return begin('game',members,game.players.slice(0,members.length));}
  if(choice.kind==='couch'){const seat=seats[Math.floor(random()*seats.length)],[x,z]=COUCH.seats[seat];return begin('couch',[name],[{x,z,heading:COUCH.heading,approach:[COUCH.front,z]}],{seat});}
  if(choice.kind==='chat'){const pair=spots[Math.floor(random()*spots.length)],[p,q]=pair;return begin('chat',[name,partner()],[{x:p[0],z:p[1],heading:facing(p,q)},{x:q[0],z:q[1],heading:facing(q,p)}],{spot:CHAT_SPOTS.indexOf(pair),pair:true});}
  return begin('stretch',[name],[{x:a.home[0],z:a.home[1],heading:a.station?.[1]<0?Math.PI:0}]);
 }

 function update(state,now,{dark=false}={}){
  if(!overlay.parent)room.add(overlay);
  if(state.project?.id!==project){clear();project=state.project?.id;}
  clock=now;agents=state.agents||[];const d=decor?.();if(d!==decorShown)setTheme(d);
  const next=roomMode(state);
  if(next!==mode){const was=mode;mode=next;
   if(mode==='working'){for(const s of [...scenes])if(s.kind!=='celebrate')finish(s);for(const [name,w] of walks)if(!w.scene&&w.phase==='wait'){w.phase='back';w.route=null;}for(const a of agents)idleSince.set(a.name,now);}
   else if(was!=='paused'&&was!=='finished'){for(const a of agents)readyAt.set(a.name,now+between(...cfg.startMs));firstPicks=game?['game','couch']:['couch'];}}
  const attention=new Set((state.attention||[]).map(i=>i.agent));othersBusy=new Set(agents.filter(a=>a.busy).map(a=>a.name));
  for(const a of agents){const ok=isFree(a,attention),was=eligible.get(a.name);eligible.set(a.name,ok);
   if(!ok){idleSince.delete(a.name);const w=walks.get(a.name);if(w&&(w.phase!=='back'||!w.chase))abort(a.name);}
   else{if(!idleSince.has(a.name))idleSince.set(a.name,now);if(was===false)readyAt.set(a.name,now+between(...cfg.startMs));}}
  if(dark)return;
  if(gathering&&now>=gathering.until){const done=[...scenes].filter(s=>s.kind==='celebrate');gathering=null;done.forEach(finish);}
  for(const s of [...scenes])if(s.kind!=='celebrate'&&now>=s.until)finish(s);
  if(gathering){for(const a of agents)if(eligible.get(a.name)&&walks.get(a.name)?.scene?.kind!=='celebrate'){const w=walks.get(a.name);if(w?.scene)finish(w.scene);
    const taken=new Set([...scenes].filter(s=>s.kind==='celebrate').map(s=>s.spot)),spot=CELEBRATION_SPOTS.findIndex((_,i)=>!taken.has(i));if(spot<0)continue;const [x,z]=CELEBRATION_SPOTS[spot];
    const s=begin('celebrate',[a.name],[{x,z,heading:facing([x,z],TABLE)}],{spot});s.until=gathering.until;}
   return;}
  if(mode===null)return;
  for(const a of agents)if(available(a.name))pick(a.name);
 }

 // Where the figure of agent `a` stands this frame: {x, z, heading, walking, label, kind, phase}, or null when the
 // server's position applies. `pos` is the figure's room position; `blocked` means another walk (the wall) owns it.
 function step(a,pos,dt,{blocked=false,instant=false}={}){
  let w=walks.get(a.name);if(!w)return null;
  if(blocked){walks.delete(a.name);return null;}
  const spot=w.scene?.spots[w.role];
  if(w.phase==='to'&&!w.route)w.route=routeTo(w,pos,spot);
  if(w.phase==='back'){if(!w.route)w.route=routeTo(w,pos,{x:a.x,z:a.z});if(!w.route.length)w.route.push([a.x,a.z]);w.route[w.route.length-1]=[a.x,a.z];}
  let budget=instant?Infinity:(w.phase==='back'&&(w.chase||serverMoves(a)||a.busy)?cfg.chase:cfg.speed)*dt,x=pos.x,z=pos.z,heading=w.heading,moved=false;
  if(w.phase!=='at')while(budget>0&&w.route.length){const [tx,tz]=w.route[0],dx=tx-x,dz=tz-z,dist=Math.hypot(dx,dz);if(dist>1e-6){heading=Math.atan2(dx,dz);moved=true;}if(dist<=budget){x=tx;z=tz;budget-=dist;w.route.shift();}else{x+=dx/dist*budget;z+=dz/dist*budget;budget=0;}}
  w.x=x;w.z=z;if(w.phase==='wait'&&!w.route.length)w.seat=null;
  // Into a sofa seat backwards, already facing the room.
  if(w.phase==='to'&&spot?.approach&&w.route.length===1)heading=spot.heading;
  if(w.phase==='back'&&!w.route.length){walks.delete(a.name);idleSince.set(a.name,clock);readyAt.set(a.name,clock+between(...cfg.startMs));return null;}
  if(w.phase==='to'&&!w.route.length){w.phase='at';w.arrived=clock;if(w.scene.kind==='couch')w.seat=w.scene.seat;if(w.scene.members.every(n=>walks.get(n)?.phase==='at'))w.scene.t0=clock;}
  if(w.phase==='at')heading=spot.heading;
  w.heading=heading;
  const kind=w.scene?.kind==='game'?game?.kind:w.scene?.kind;
  return {x,z,heading,walking:moved,label:w.phase==='back'?'':OFF_TIME_LABELS[kind]||(w.phase==='wait'?OFF_TIME_LABELS.stretch:''),kind:kind||null,phase:w.phase,seated:w.phase==='at'&&kind==='couch'};
 }

 // The figure's pose in its scene, over the app's own animation of it (which runs first each frame).
 const rigs=new WeakMap();
 function rig(f){
  let r=rigs.get(f);if(r)return r;
  const arms=f.g.children.filter(o=>o.userData.arm),legs=f.g.children.filter(o=>o.userData.leg),feet=f.g.children.filter(o=>o.isMesh&&o.geometry.type==='BoxGeometry'&&Math.abs(o.geometry.parameters.depth-.3)<1e-6&&Math.abs(o.geometry.parameters.height-.13)<1e-6);
  const right=arms.find(o=>o.userData.arm<0),left=arms.find(o=>o.userData.arm>0),tag=o=>{o.traverse(c=>{c.userData.agent=f.data.name;c.castShadow=true;});o.visible=false;return o;};
  const paddle=tag(new THREE.Group());{const handle=new THREE.Mesh(new THREE.CylinderGeometry(.018,.018,.11,8),new THREE.MeshStandardMaterial({color:'#b48a5a',roughness:.6}));handle.position.y=-.65;const blade=new THREE.Mesh(new THREE.CylinderGeometry(.085,.085,.014,18),new THREE.MeshStandardMaterial({color:'#c8312b',roughness:.55}));blade.rotation.x=Math.PI/2;blade.position.y=-.77;paddle.add(handle,blade);tag(paddle);right?.add(paddle);}
  const cup=tag(new THREE.Group());{const body=new THREE.Mesh(new THREE.CylinderGeometry(.045,.038,.09,12),new THREE.MeshStandardMaterial({color:'#f1ece0',roughness:.5}));body.position.set(0,-.64,.05);const coffee=new THREE.Mesh(new THREE.CircleGeometry(.04,12),new THREE.MeshStandardMaterial({color:'#5a3a24',roughness:.4}));coffee.rotation.x=-Math.PI/2;coffee.position.set(0,-.594,.05);cup.add(body,coffee);tag(cup);left?.add(cup);}
  const dart=tag(dartMesh());dart.visible=false;dart.rotation.z=-Math.PI/2;dart.position.y=-.66;right?.add(dart);
  r={arms,legs,feet,right,left,paddle,cup,dart,rest:new Map([...legs,...feet].map(o=>[o,{position:o.position.clone(),rotation:o.rotation.clone()}])),seated:false,offLabel:null};rigs.set(f,r);
  // The app rewrites the name card on every poll; the scene's words go back on at once (before anything reads or paints it).
  new MutationObserver(()=>showLabel(f,r)).observe(f.label,{childList:true});
  return r;
 }
 function label(f,text,kind){const r=rig(f);r.offLabel=text?{text,kind}:null;showLabel(f,r);}
 function showLabel(f,r){
  const small=f.label.querySelector('small'),text=r.offLabel?.text,kind=r.offLabel?.kind;if(!small)return;
  if(text){if(small.dataset.offTime!==text){if(!('base' in small.dataset))small.dataset.base=small.textContent;small.textContent=text;small.dataset.offTime=text;}if(f.label.dataset.offTime!==kind)f.label.dataset.offTime=kind;}
  else{if('base' in small.dataset){small.textContent=small.dataset.base;delete small.dataset.base;delete small.dataset.offTime;}if(f.label.dataset.offTime)delete f.label.dataset.offTime;}
 }
 function pose(f,off,now,{dark=false,reduced=false}={}){
  const r=rig(f),w=off&&walks.get(f.data.name),at=off?.phase==='at'&&w?.scene,kind=off?.kind,still=dark||reduced;
  label(f,off?.label||'',kind||'');
  if(r.seated&&!(at&&kind==='couch')){for(const [o,s] of r.rest){o.position.copy(s.position);o.rotation.copy(s.rotation);}r.seated=false;}
  if(f.g.rotation.z&&!(at&&kind==='stretch'))f.g.rotation.z=0;
  r.paddle.visible=!!at&&kind==='ping-pong';r.cup.visible=!!at&&kind==='chat';
  if(!at){r.dart.visible=false;return;}
  const t=still?0:(now-(w.scene.t0??now))/1000,role=w.role,arm=(o,x,z)=>{if(o){o.rotation.x=x;o.rotation.z=z;o.scale.y=1;}};
  if(kind==='couch'){
   for(const leg of r.legs){leg.rotation.x=-Math.PI/2;leg.position.set(leg.userData.leg,.48,.2);}
   for(const foot of r.feet){foot.rotation.x=Math.PI/2;foot.position.set(foot.position.x,.26,.4);}r.seated=true;
   f.g.position.y=COUCH.height-.48+.02+(still?0:Math.sin(t*1.7)*.008);
   const drape=(f.data.name.charCodeAt(0)+w.scene.seat)%2===0;arm(r.right,-.55,-.2);arm(r.left,drape?-.25:-.55,drape?1.25:.2);
  }else if(kind==='ping-pong'){
   const period=1.15,phase=(t/period)%2,hit=role?1:0,u=((phase-hit+3)%2)-1,swing=u<.15?smooth(-.35,.12,u):1-smooth(.15,.8,u);
   arm(r.right,-.3-swing*1.25,-.35+swing*.5);arm(r.left,-.35,.3);
  }else if(kind==='table-football'){
   const jiggle=still?0:Math.sin(t*9+role*1.7)*.09,shot=still?0:Math.max(0,Math.sin(t*2.6+role*2))**8*.4;
   arm(r.right,-1.35+jiggle-shot,.18);arm(r.left,-1.35-jiggle,-.18);
  }else if(kind==='dartboard'){
   const c=t%2.4,aim=-1.75,draw=smooth(1.05,1.3,c)*(1-smooth(1.3,1.45,c)),release=smooth(1.3,1.45,c)*(1-smooth(1.6,2.3,c));
   arm(r.right,still?aim:aim-draw*.75+release*.45,.05);arm(r.left,-.15,.2);r.dart.visible=still||c<1.42||c>2.25;
  }else if(kind==='chat'){
   const speaking=still?role===0:Math.floor(t/4.5)%2===role,sip=!still&&(t+role*3)%8<1;
   arm(r.left,sip?-1.75:-1.05,-.1);arm(r.right,speaking?-.55-Math.abs(Math.sin(t*3.1))*.4:-.15,speaking?.25+Math.sin(t*2.3)*.12:.14);
  }else if(kind==='stretch'){
   const c=t%7,up=smooth(0,1.2,c)*(1-smooth(4.2,5.4,c));
   arm(r.right,-.05*up,.14+up*2.75);arm(r.left,-.05*up,-.14-up*2.75);f.g.rotation.z=still?0:up*Math.sin((c-1.2)*1.3)*.1;
  }else if(kind==='celebrate'){
   const wave=still?0:Math.sin(t*8+role),jump=still||t>9?0:Math.max(0,Math.sin(t*6+f.data.name.length))*.12;
   arm(r.right,-.15,2.6+wave*.3);arm(r.left,-.15,-2.6+wave*.3);f.g.position.y=jump;
  }
 }

 // The game's ball, and the darts in flight and on the board, while its players are all in place.
 const v=new THREE.Vector3();
 function frame(now,dt,{dark=false,reduced=false}={}){
  const s=[...scenes].find(x=>x.kind==='game'&&x.t0!=null),still=dark||reduced;
  if(watcher&&playing()!==watched){watched=playing();watcher(watched);}
  ball.visible=!!s&&game?.kind!=='dartboard'&&!still;
  if(!s||!game){for(const d of darts){d.mesh.visible=false;d.from=null;}return;}
  const t=(now-s.t0)/1000;
  if(game.kind==='ping-pong'){
   const period=1.15,phase=(t/period)%2,dir=phase<1?1:-1,u=phase<1?phase:phase-1,[cx,cz]=game.center,end=game.length/2+.3,bounce=.72;
   const along=(-end+u*2*end)*dir,lateral=Math.sin(Math.floor(t/period)*2.4)*.35*(1-Math.abs(u-.5)),y=u<bounce?THREE.MathUtils.lerp(1,game.height+.05,u/bounce)+Math.sin(Math.PI*u/bounce)*.22:THREE.MathUtils.lerp(game.height+.05,1,(u-bounce)/(1-bounce))+Math.sin(Math.PI*(u-bounce)/(1-bounce))*.1;
   ball.scale.setScalar(1);ball.position.set(cx+game.along[0]*along+game.across[0]*lateral,y,cz+game.along[1]*along+game.across[1]*lateral);
  }else if(game.kind==='table-football'){
   const [cx,cz]=game.center,a=Math.sin(t*1.3)*(game.length/2-.18),b=Math.sin(t*2.3+1)*(game.width/2-.14);
   ball.scale.setScalar(.75);ball.position.set(cx+game.along[0]*a+game.across[0]*b,game.height-.015,cz+game.along[1]*a+game.across[1]*b);
  }else{
   // A throw every 2.4 s, released at 1.42 s into the cycle, a third of a second in the air; three darts, then the board is cleared.
   const throwIndex=Math.floor((t-1.42)/2.4),dartAt=darts[((throwIndex%3)+3)%3],thrower=figures.get(s.members[0]);
   if(throwIndex>=0&&dartAt.start!==throwIndex+1&&thrower){if(throwIndex%3===0)for(const d of darts){d.mesh.visible=false;d.from=null;}
    dartAt.from=rig(thrower).dart.getWorldPosition(v).clone().sub(room.position);const seed=Math.sin(throwIndex*12.9898)*43758.5453,ang=(seed-Math.floor(seed))*Math.PI*2,rad=Math.sqrt(Math.abs(Math.sin(throwIndex*78.233)))*game.radius*.75;
    dartAt.to=new THREE.Vector3(game.board[0]+.05,game.board[1]+Math.sin(ang)*rad,game.board[2]+Math.cos(ang)*rad);dartAt.start=throwIndex+1;dartAt.time=s.t0+(throwIndex*2.4+1.42)*1000;}
   for(const d of darts){if(!d.from)continue;const u=Math.min(1,(now-d.time)/320);d.mesh.visible=!still;d.mesh.position.lerpVectors(d.from,d.to,u);d.mesh.position.y+=Math.sin(Math.PI*u)*.12;d.mesh.rotation.set(0,0,u<1?-.25+u*.25:0);}
  }
 }

 // The celebration (celebration.js): every teammate who is free gathers around the meeting table until `until`.
 function gather(until){gathering={until};for(const s of [...scenes])if(s.kind!=='celebrate')finish(s);}
 function configure(next={}){Object.assign(cfg,next);if('seed' in next)random=rng(cfg.seed);}
 function watch(fn){watcher=fn||null;watched=watcher?playing():null;watcher?.(watched);}
 function clear(){walks.clear();scenes.clear();idleSince.clear();readyAt.clear();eligible.clear();last.clear();gathering=null;mode=null;firstPicks=[];ball.visible=false;for(const d of darts){d.mesh.visible=false;d.from=null;}}
 return {update,step,pose,frame,gather,configure,clear,watch,walks,scenes,overlay,ball,darts,
  // The game view's framing for `camera` (gameFraming), or null when the room's theme has no game.
  view:camera=>gameFraming(game,{fov:camera.fov,aspect:camera.aspect}),
  get playing(){return playing();},
  // The route a teammate would walk from a room point to a scene's spot ({x, z, approach}), as a scene's walk does.
  route:(name,from,spot)=>routeTo({name,seat:null},{x:from[0],z:from[1]},spot),
  get mode(){return mode;},get game(){return game;},get gathering(){return gathering;},get config(){return {...cfg};},
  // A readable summary for tests and diagnostics: what each teammate is doing and where.
  report(){return Object.fromEntries([...walks].map(([name,w])=>{const kind=w.scene?.kind==='game'?game?.kind:w.scene?.kind;return [name,{kind:kind||null,phase:w.phase,role:w.role,atFor:w.phase==='at'?clock-w.arrived:0,spot:w.scene?.spots[w.role]||null,x:w.x,z:w.z,label:w.phase==='back'?'':OFF_TIME_LABELS[kind]||''}];}));}};
}
