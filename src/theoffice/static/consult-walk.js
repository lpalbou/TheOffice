// Teammates consulting the left wall. While an agent's `consulting` ({kind, path, until}) is live, its figure walks from
// where it stands to a free spot in front of the matching section (architecture: the front end of the wall, designs:
// the back end), faces the wall and shows what it is doing; when `until` passes or the field clears it walks back to
// the position the server gives it. The server owns positions: as soon as it moves the agent (a walk, a meeting), the
// figure heads for the server's position instead. Routes go around desks, the central table and the furniture.
export const CONSULT_LABELS={architecture:'Consulting the architecture',design:'Looking at the designs'};
// Spots in front of each section, nearest the wall first; each is at least 1 m from the others, so no two overlap.
export const CONSULT_SPOTS={architecture:[[-9.45,3.95],[-9.45,5.05],[-8.4,4.5],[-8.4,5.6],[-8.4,3.4]],design:[[-9.45,-5.35],[-9.45,-4.25],[-8.4,-5.9],[-8.4,-4.8],[-8.4,-6.95]]};
const SPEED=3,CHASE=4.8,BODY=.4,FACING_WALL=-Math.PI/2,ROOM=[-10.6,-7.6,10.6,7.6];
// Furniture footprints as [x0,z0,x1,z1], grown by the figure's radius.
const FURNITURE=[[-1.3,-1,1.3,1.6],[-11,-4.15,-8.5,-2.65],[-11,1.4,-8.55,3],[-10.5,-7.4,-8.7,-5.6],[-10.52,5.58,-8.88,7.22],[8.8,-7.3,10.6,-5.5],[8.88,5.58,10.52,7.22],[8.72,-.9,10.88,3.1],[6.85,-7.75,8.55,-6.05]];

export function consultation(a,now=Date.now()){const c=a?.consulting;if(!c||!CONSULT_LABELS[c.kind])return null;const until=Date.parse(c.until);return until>now?{kind:c.kind,path:c.path,until}:null;}
const serverMoving=a=>a.state==='walking'||!!a.target||!!a.partner;
const inside=(p,r)=>p[0]>r[0]&&p[0]<r[2]&&p[1]>r[1]&&p[1]<r[3];
function crosses(p,q,r){
 let t0=0,t1=1;
 for(const axis of [0,1]){const d=q[axis]-p[axis],lo=r[axis],hi=r[axis+2];
  if(Math.abs(d)<1e-9){if(p[axis]<=lo||p[axis]>=hi)return false;continue;}
  let a=(lo-p[axis])/d,b=(hi-p[axis])/d;if(a>b)[a,b]=[b,a];t0=Math.max(t0,a);t1=Math.min(t1,b);if(t1-t0<=1e-6)return false;}
 return true;
}
// Shortest route around the rectangles (a visibility graph over their corners). Returns the points after `start`.
export function planRoute(start,goal,rects){
 const blocking=rects.filter(r=>!inside(start,r)&&!inside(goal,r)),pad=.03,nodes=[start,goal];
 for(const r of blocking)for(const p of [[r[0]-pad,r[1]-pad],[r[2]+pad,r[1]-pad],[r[0]-pad,r[3]+pad],[r[2]+pad,r[3]+pad]])
  if(p[0]>ROOM[0]&&p[0]<ROOM[2]&&p[1]>ROOM[1]&&p[1]<ROOM[3]&&!blocking.some(o=>inside(p,o)))nodes.push(p);
 const dist=nodes.map(()=>Infinity),prev=nodes.map(()=>-1),done=nodes.map(()=>false);dist[0]=0;
 for(;;){let u=-1;for(let i=0;i<nodes.length;i++)if(!done[i]&&dist[i]<Infinity&&(u<0||dist[i]<dist[u]))u=i;if(u<0||u===1)break;done[u]=true;
  for(let v=0;v<nodes.length;v++){if(done[v])continue;const d=dist[u]+Math.hypot(nodes[v][0]-nodes[u][0],nodes[v][1]-nodes[u][1]);if(d<dist[v]&&!blocking.some(r=>crosses(nodes[u],nodes[v],r))){dist[v]=d;prev[v]=u;}}}
 if(dist[1]===Infinity)return [goal.slice()];
 const route=[];for(let i=1;i>0;i=prev[i])route.unshift(nodes[i].slice());return route;
}
export function roomObstacles(agents,except){
 const rects=[...FURNITURE];
 for(const a of agents){const [x,z]=a.station||[];if(Number.isFinite(x)&&Number.isFinite(z))rects.push([x-1.35-BODY,z-.63-BODY,x+1.35+BODY,z+.63+BODY]);
  if(a.name!==except&&Number.isFinite(a.x)&&Number.isFinite(a.z))rects.push([a.x-.3-BODY,a.z-.3-BODY,a.x+.3+BODY,a.z+.3+BODY]);}
 return rects;
}

export function createConsultWalks(){
 const walks=new Map();
 function freeSpot(kind,name){
  const taken=new Set([...walks].filter(([n,w])=>n!==name&&w.kind===kind&&(w.phase!=='back'||Math.hypot(w.x-w.spot[0],w.z-w.spot[1])<1)).map(([,w])=>w.index));
  const spots=CONSULT_SPOTS[kind],index=spots.findIndex((_,i)=>!taken.has(i));return index<0?0:index;
 }
 // Where the figure of agent `a` stands this frame, or null when the server's position applies as usual.
 // `pos` is the figure's current room position; `agents` the state's agents (for routes); `instant` skips the walk.
 function step(a,pos,dt,agents,{now=Date.now(),instant=false}={}){
  let w=walks.get(a.name);const c=consultation(a,now),moving=serverMoving(a),here=[pos.x,pos.z];
  if(c&&!moving){
   if(!w||w.phase==='back'||w.kind!==c.kind){const index=freeSpot(c.kind,a.name),spot=CONSULT_SPOTS[c.kind][index];w={kind:c.kind,path:c.path,index,spot,phase:'to',x:pos.x,z:pos.z,heading:null,route:planRoute(here,spot,roomObstacles(agents,a.name))};walks.set(a.name,w);}
  }else if(w&&w.phase!=='back'){w.phase='back';w.route=planRoute(here,[a.x,a.z],roomObstacles(agents,a.name));}
  if(!w)return null;
  if(w.phase==='back'){if(!w.route.length)w.route.push([a.x,a.z]);w.route[w.route.length-1]=[a.x,a.z];}
  let budget=instant?Infinity:(w.phase==='back'&&moving?CHASE:SPEED)*dt,x=pos.x,z=pos.z,heading=w.heading;
  while(budget>0&&w.route.length){const [tx,tz]=w.route[0],dx=tx-x,dz=tz-z,d=Math.hypot(dx,dz);if(d>1e-6)heading=Math.atan2(dx,dz);if(d<=budget){x=tx;z=tz;budget-=d;w.route.shift();}else{x+=dx/d*budget;z+=dz/d*budget;budget=0;}}
  Object.assign(w,{x,z});
  if(!w.route.length&&w.phase==='back'){walks.delete(a.name);return null;}
  if(!w.route.length&&w.phase==='to')w.phase='at';
  if(w.phase==='at')heading=FACING_WALL;
  w.heading=heading;
  return {x,z,heading,walking:w.phase!=='at',label:w.phase==='back'?'':CONSULT_LABELS[w.kind],kind:w.kind,phase:w.phase};
 }
 return {step,walks,clear(){walks.clear();}};
}
