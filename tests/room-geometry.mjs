import {useDock} from './office-views.mjs';
// Room geometry shared by the browser tests of the room's decor and of its time off (room-themes-browser.mjs,
// off-time-browser.mjs): the engine's walking routes, the client's routes to the wall, the office's camera framings
// (captured through the UI) and, in each framing, the decor that stands between the camera and a functional element.
import {planRoute,roomObstacles,CONSULT_SPOTS} from '../src/theoffice/static/consult-walk.js';

// The engine's walking route (engine.py Office._walk): straight segments around the central table's waypoints.
export function engineRoute(from,to){
 let start=from.slice(),[vx,vz]=[start[0],start[1]-.3],radius=Math.hypot(vx,vz);const evacuation=[];
 if(radius<1.4){if(radius<1e-9){[vx,vz]=[to[0],to[1]-.3];radius=Math.hypot(vx,vz)||1;if(!vx&&!vz)vx=1;}start=[vx/radius*1.45,.3+vz/radius*1.45];evacuation.push(start);}
 const points=[start,to,[-1.65,-1.35],[-1.65,1.95],[1.65,-1.35],[1.65,1.95]];
 const clear=(p,q)=>{const x=p[0],z=p[1]-.3,dx=q[0]-p[0],dz=q[1]-p[1],len=dx*dx+dz*dz,u=len?Math.max(0,Math.min(1,-(x*dx+z*dz)/len)):0;return Math.hypot(x+u*dx,z+u*dz)>=1.4;};
 const dist=new Map([[0,0]]),prev=new Map(),unseen=new Set(points.keys());
 while(unseen.size){const node=[...unseen].reduce((a,b)=>(dist.get(a)??Infinity)<=(dist.get(b)??Infinity)?a:b);unseen.delete(node);if(node===1||!dist.has(node))break;
  for(const other of unseen)if(clear(points[node],points[other])){const d=dist.get(node)+Math.hypot(points[node][0]-points[other][0],points[node][1]-points[other][1]);if(d<(dist.get(other)??Infinity)){dist.set(other,d);prev.set(other,node);}}}
 const route=[];if(dist.has(1)){for(let n=1;n;n=prev.get(n))route.unshift(points[n]);}else route.push(to);
 return [from,...evacuation,...route];
}
// Whether segment p→q passes through box [x0,z0,x1,z1].
export function crosses(p,q,[x0,z0,x1,z1]){let t0=0,t1=1;for(const [a,lo,hi] of [[0,x0,x1],[1,z0,z1]]){const d=q[a]-p[a];if(Math.abs(d)<1e-9){if(p[a]<lo||p[a]>hi)return false;continue;}let u=(lo-p[a])/d,v=(hi-p[a])/d;if(u>v)[u,v]=[v,u];t0=Math.max(t0,u);t1=Math.min(t1,v);if(t0>t1)return false;}return true;}
export const near=(a,b,tol)=>Math.hypot(...a.map((v,i)=>v-b[i]))<=tol;

// Walking routes: the engine's, between every place agents walk to, and the client's from each home to the wall's
// consult spots (and back).
export function walkingRoutes(agents){
 const places=[[0,-5.7],[7.7,-5.9],[-1.6,.3],[1.6,.3],...agents.flatMap(a=>[a.home,[a.home[0]+1.1,a.home[1]]])];
 const routes=[];for(const a of places)for(const b of places)if(a!==b)routes.push(engineRoute(a,b));
 for(const a of agents)for(const spot of Object.values(CONSULT_SPOTS).flat()){const rects=roomObstacles(agents,a.name);routes.push([a.home,...planRoute(a.home,spot,rects)],[spot,...planRoute(spot,a.home,rects)]);}
 return routes;
}

// The office's camera framings, captured once through the UI: office, board, the wall's two sections, the shared
// table, every workstation, and the backup unit (the framing its Power entry uses). `state()` reads /api/state.
export async function captureFramings(page,state){
 const pose=()=>page.evaluate(()=>{const {camera,controls}=window.__officeSpatialTest.camera,r=window.__officeSpatialTest.activeRoom.position;return {position:camera.position.clone().sub(r).toArray(),target:controls.target.clone().sub(r).toArray(),fov:camera.fov,aspect:camera.aspect};});
 const settle=async(selector,ms=1350)=>{await page.locator(selector).click();await page.waitForTimeout(ms);};
 const framings=[];
 await settle('#home-view');framings.push({kind:'office',...await pose()});
 await settle('#board-view');framings.push({kind:'board',...await pose()});
 for(const kind of ['architecture','designs']){await settle('#'+kind+'-view');framings.push({kind,...await pose()});}
 await settle('#home-view');await useDock(page,'#shared-table');await page.waitForTimeout(950);framings.push({kind:'table',...await pose()});await page.locator('#table-close').click();await page.waitForTimeout(900);
 // A teammate with a question for the customer answers their name card with it, so their monitor is clicked instead.
 const asking=new Set(((await state()).attention||[]).map(i=>i.agent));
 for(const name of ['Theo','Ada','Linus','Mara','Riley']){
  if(asking.has(name)){const at=await page.evaluate(name=>{const t=window.__officeSpatialTest,{camera}=t.camera;let m;t.activeRoom.traverse(o=>{if(o.userData.workstation===name&&o.geometry?.type==='BoxGeometry')m=o});const v=m.getWorldPosition(m.position.clone()).add({x:0,y:.2,z:0}).project(camera),r=document.querySelector('#canvas-host canvas').getBoundingClientRect();return {x:r.left+(v.x+1)/2*r.width,y:r.top+(1-v.y)/2*r.height};},name);await page.mouse.click(at.x,at.y);}
  else{await page.locator('.agent-label').filter({hasText:name}).evaluate(e=>e.click());await page.waitForTimeout(1300);await page.locator('#visit-screen').click();}
  await page.locator('#workstation-session').waitFor();await page.waitForTimeout(900);framings.push({kind:'workstation',name,...await pose()});await page.locator('#close-session').click();await page.waitForTimeout(1300);}
 framings.push({kind:'power',...await page.evaluate(()=>{const v=window.__officeSpatialTest.power.view(),{camera}=window.__officeSpatialTest.camera;return {position:v.position.toArray(),target:v.target.toArray(),fov:camera.fov,aspect:camera.aspect};})});
 await settle('#home-view');
 return framings;
}

// Decor between the camera and a functional element (the board, the wall's boards, where people stand, the desks and
// monitors, the backup unit, the table's tablet), in each framing: [{framing, point, by, at}] with `at` the decor's
// hit point in room coordinates.
export function decorSightlines(page,framings){return page.evaluate(async framings=>{const THREE=await import('/static/vendor/three.module.js'),t=window.__officeSpatialTest,room=t.activeRoom,decor=t.theme.decor.group,cam=new THREE.PerspectiveCamera(),ray=new THREE.Raycaster(),out=[];
   const seen=o=>{for(let p=o;p;p=p.parent)if(!p.visible)return false;return true;},R=v=>new THREE.Vector3(...v).add(room.position);
   const grid=(x0,x1,y0,y1,z0,z1,n,m)=>{const pts=[];for(let i=0;i<n;i++)for(let j=0;j<m;j++){const u=(i+.5)/n,w=(j+.5)/m;pts.push([x0+(x1-x0)*u,y0+(y1-y0)*w,z0+(z1-z0)*u]);}return pts;};
   const agents=[...t.figures.values()].map(f=>f.data),monitor=name=>{const f=[];room.traverse(o=>{if(o.userData.workstation===name&&o.geometry?.type==='PlaneGeometry')f.push(o)});const o=f[0];return [[0,0,.01],[-.4,.22,.01],[.4,.22,.01],[-.4,-.22,.01],[.4,-.22,.01]].map(p=>o.localToWorld(new THREE.Vector3(...p)).sub(room.position).toArray());};
   const board=grid(-6.1,6.7,1,4.4,-7.62,-7.62,9,5),wall={architecture:grid(-10.86,-10.86,2,4.6,.8,7.3,9,5),designs:grid(-10.86,-10.86,1.95,4.7,-7.5,-.6,9,5)};
   const standing=[[0,-5.7],[7.7,-5.9],[-1.6,.3],[1.6,.3],...agents.map(a=>a.home),...agents.map(a=>[a.home[0]+1.1,a.home[1]]),[-9.45,3.95],[-9.45,-5.35],[-8.4,4.5],[-8.4,-4.8]].flatMap(([x,z])=>[[x,.9,z],[x,1.5,z]]);
   const desks=agents.flatMap(a=>[[a.station[0],1.03,a.station[1]],[a.station[0],1.42,a.station[1]]]),unit=[[10.6,.65,-3.25],[10.55,1.4,-3.25],[10.34,1.02,-3.25]],table=[[0,1.3,.36],[0,.87,.3],[-.5,1.1,.36],[.5,1.5,.36]];
   const targets={office:[...board,...wall.architecture,...wall.designs,...standing,...desks,...unit,...table],board,architecture:wall.architecture,designs:wall.designs,table:table.slice(0,1).concat([[-.55,1.6,.36],[.55,1.0,.36]]),power:unit};
   for(const f of framings){cam.fov=f.fov;cam.aspect=f.aspect;cam.position.copy(R(f.position));cam.lookAt(R(f.target));cam.updateProjectionMatrix();cam.updateMatrixWorld();
    for(const p of f.kind==='workstation'?monitor(f.name):targets[f.kind]){const at=R(p),v=at.clone().project(cam);if(Math.abs(v.x)>1||Math.abs(v.y)>1||v.z>1)continue;const dir=at.clone().sub(cam.position),far=dir.length();ray.set(cam.position,dir.normalize());ray.far=far-.04;
     const hit=ray.intersectObject(decor,true).find(h=>seen(h.object));if(hit)out.push({framing:f.kind+(f.name?' '+f.name:''),point:p.map(n=>+n.toFixed(2)),by:hit.object.material.color?.getHexString(),at:hit.point.sub(room.position).toArray().map(n=>+n.toFixed(2))});}}
   return out;},framings);}
