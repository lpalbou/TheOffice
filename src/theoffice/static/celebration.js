// The party when the customer accepts the product. The engine records the acceptance as `project.celebration`
// ({delivery_id, task_id, title, at}) for ten minutes; the first time this browser session sees one (remembered in
// sessionStorage by room and `at`, so a reload does not replay it) the room celebrates once: the chime (the sound
// toggle decides), a burst of confetti over the meeting table that settles and is gone after six seconds, the team
// gathering around the table (off-time.js walks them there), the accepted build on the table's tablet and a
// "Delivered" banner on the board. Then the team's time off begins (off-time.js), or work resumes if there is more.
// While the room is delivered, the banner stays on the board and the tablet keeps showing the product. The tablet's
// picture is the accepted build as it renders: the build is loaded in an invisible frame of its preview site and
// captured by the office's own capture handshake (preview-capture.js, the one the table's feedback uses); a build that
// cannot be captured (a program, a site that does not answer) shows its title on the tablet instead.
import * as THREE from 'three';
import {projectStatus} from './project-status.js';

export const CONFETTI_MS=6000,GATHER_MS=16000;
const KEY='office-celebrated:',COLORS=['#f2c14e','#e86f5d','#79bde8','#83c4a1','#b5a0e5','#e98e9c','#f4f1e6'];
const remembered=key=>{try{return sessionStorage.getItem(key)==='1';}catch{return false;}};
const remember=key=>{try{sessionStorage.setItem(key,'1');}catch{}};
// Whether the room's product is delivered: the engine's status, or (paused or closed) an accepted build with nothing pending.
export function delivered(state){const status=state?.projects?.find(p=>p.id===state.project?.id)?.status;const p=state?.project&&projectStatus(state);return status==='delivered'||(p?.kind==='accepted'&&p.delivery?.delivery_scope==='final');}

// `room` is the active room group, `tableFace` the tablet's screen mesh, `previewURL(delivery)` the accepted build's
// address on its preview site, `offTime` the time-off scheduler, `chime()` the office's chime. While `held()` (a dialog
// covers the room, such as the accepted product's, which opens right after Accept) the party waits for it to close.
export function createCelebration({room,tableFace,previewURL,offTime,chime,held=()=>false,reduced=false,options={}}){
 const cfg={confettiMs:CONFETTI_MS,gatherMs:GATHER_MS,captureMs:5000,...options};
 const group=new THREE.Group();group.name='celebration';
 let project=null,playing=null,confetti=null,lastState=null,isDelivered=false,chimes=0;
 const original=tableFace.material,tablet={deliveryId:null,source:null,material:null,pending:null};

 // The board's banner: a gold ribbon over the empty columns on the left, and a string of pennants along the top rail.
 const banner=new THREE.Group();banner.name='delivered-banner';banner.visible=false;group.add(banner);
 const ribbonCanvas=document.createElement('canvas');ribbonCanvas.width=1024;ribbonCanvas.height=256;
 const ribbonTexture=new THREE.CanvasTexture(ribbonCanvas);ribbonTexture.colorSpace=THREE.SRGBColorSpace;
 const ribbon=new THREE.Mesh(new THREE.PlaneGeometry(3.6,.9),new THREE.MeshStandardMaterial({map:ribbonTexture,transparent:true,roughness:.6}));ribbon.position.set(-3.55,2.75,-7.47);ribbon.rotation.z=.035;banner.add(ribbon);
 let ribbonTitle=null;
 function drawRibbon(title){
  if(title===ribbonTitle)return;ribbonTitle=title;const x=ribbonCanvas.getContext('2d'),w=1024,h=256;x.clearRect(0,0,w,h);
  x.fillStyle='#b8862f';for(const s of [0,1]){x.beginPath();const e=s?w:0,d=s?-1:1;x.moveTo(e,40);x.lineTo(e+d*120,40);x.lineTo(e+d*120,236);x.lineTo(e,236);x.lineTo(e+d*44,138);x.closePath();x.fill();}
  const g=x.createLinearGradient(0,20,0,220);g.addColorStop(0,'#f6d77a');g.addColorStop(1,'#e2ad3f');x.fillStyle=g;x.fillRect(80,20,w-160,196);
  x.strokeStyle='#fff3c9';x.lineWidth=5;x.strokeRect(96,34,w-192,168);x.fillStyle='#3b2a12';x.textAlign='center';x.textBaseline='middle';
  x.font='700 92px sans-serif';x.fillText('✓ DELIVERED',w/2,title?100:118,w-220);if(title){x.font='500 40px sans-serif';x.fillText(title,w/2,172,w-240);}
  ribbonTexture.needsUpdate=true;
 }
 {const flags=26,pos=[],col=[],c=new THREE.Color();for(let i=0;i<flags;i++){const x0=-6.25+i*13.1/flags,x1=x0+13.1/flags*.82,sag=t=>4.93-Math.sin(Math.PI*t)*.1,t0=i/flags,t1=(i+.82)/flags;c.set(COLORS[i%COLORS.length]);
   pos.push(x0,sag(t0),-7.55,x1,sag(t1),-7.55,(x0+x1)/2,sag((t0+t1)/2)-.24,-7.54);for(let k=0;k<3;k++)col.push(c.r,c.g,c.b);}
  const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));geometry.setAttribute('color',new THREE.Float32BufferAttribute(col,3));geometry.computeVertexNormals();
  const pennants=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({vertexColors:true,side:THREE.DoubleSide,roughness:.7}));banner.add(pennants);
  const cord=new THREE.Mesh(new THREE.BoxGeometry(13.2,.015,.015),new THREE.MeshStandardMaterial({color:'#f4f1e6'}));cord.position.set(.3,4.88,-7.55);banner.add(cord);}

 // Confetti: one instanced mesh of small paper squares, thrown up over the table, drifting down, resting on the floor.
 function burst(now){
  const count=reduced?0:320;if(!count)return;const mesh=new THREE.InstancedMesh(new THREE.PlaneGeometry(.075,.05),new THREE.MeshBasicMaterial({side:THREE.DoubleSide,toneMapped:false}),count);mesh.name='confetti';mesh.frustumCulled=false;
  const c=new THREE.Color(),parts=[];for(let i=0;i<count;i++){const a=Math.random()*Math.PI*2,out=1+Math.random()*3.2,late=i>count*.6?.45:0;
   parts.push({p:new THREE.Vector3(Math.cos(a)*.3,1.6,.3+Math.sin(a)*.3),v:new THREE.Vector3(Math.cos(a)*out,3.2+Math.random()*3.6,Math.sin(a)*out),r:new THREE.Euler(Math.random()*6,Math.random()*6,Math.random()*6),w:new THREE.Vector3(Math.random()*9-4.5,Math.random()*9-4.5,Math.random()*9-4.5),delay:late*1000,landed:false});
   mesh.setColorAt(i,c.set(COLORS[i%COLORS.length]));}
  mesh.instanceColor.needsUpdate=true;group.add(mesh);confetti={mesh,parts,start:now};animateConfetti(now,0);
 }
 const m=new THREE.Matrix4(),q=new THREE.Quaternion(),one=new THREE.Vector3(1,1,1),scale=new THREE.Vector3();
 function animateConfetti(now,dt){
  if(!confetti)return;const age=now-confetti.start;
  if(age>=cfg.confettiMs){group.remove(confetti.mesh);confetti.mesh.geometry.dispose();confetti.mesh.material.dispose();confetti.mesh.dispose();confetti=null;return;}
  const fade=1-Math.max(0,(age-(cfg.confettiMs-900))/900);
  confetti.parts.forEach((s,i)=>{const live=age>=s.delay;if(live&&!s.landed){s.v.y-=7*dt;s.v.multiplyScalar(Math.max(0,1-1.8*dt));if(s.v.y<-1.4)s.v.y=-1.4;s.p.addScaledVector(s.v,dt);s.r.x+=s.w.x*dt;s.r.y+=s.w.y*dt;s.r.z+=s.w.z*dt;if(s.p.y<=.07){s.p.y=.07;s.landed=true;s.r.set(-Math.PI/2,0,s.r.z);}}
   m.compose(s.p,q.setFromEuler(s.r),live?scale.copy(one).multiplyScalar(fade):scale.set(0,0,0));confetti.mesh.setMatrixAt(i,m);});
  confetti.mesh.instanceMatrix.needsUpdate=true;
 }

 // The tablet: the accepted build's picture, or its title when it cannot be captured.
 function card(delivery){
  const c=document.createElement('canvas');c.width=1024;c.height=598;const x=c.getContext('2d');x.fillStyle='#173a2f';x.fillRect(0,0,1024,598);x.fillStyle='#f6d77a';x.textAlign='center';x.textBaseline='middle';
  x.font='700 76px sans-serif';x.fillText('✓ Delivered',512,250);x.fillStyle='#e9f2e4';x.font='500 44px sans-serif';x.fillText(delivery?.title||'Your product',512,350,940);return c;
 }
 function picture(image,delivery){
  const c=document.createElement('canvas');c.width=1024;c.height=598;const x=c.getContext('2d'),k=Math.max(1024/image.width,598/image.height);x.fillStyle='#ffffff';x.fillRect(0,0,1024,598);
  x.drawImage(image,(1024-image.width*k)/2,0,image.width*k,image.height*k);x.fillStyle='#173a2fd9';x.fillRect(0,536,1024,62);x.fillStyle='#f6d77a';x.font='600 32px sans-serif';x.textBaseline='middle';x.fillText('✓ Delivered · '+(delivery?.title||''),24,567,976);return c;
 }
 function paint(canvas,source,deliveryId){
  const map=new THREE.CanvasTexture(canvas);map.colorSpace=THREE.SRGBColorSpace;tablet.material?.map?.dispose();tablet.material?.dispose();
  tablet.material=new THREE.MeshBasicMaterial({map,toneMapped:false});tablet.source=source;tablet.deliveryId=deliveryId;tableFace.material=tablet.material;
 }
 // Loads the build in an invisible frame of its preview site and asks it for a picture of its viewport.
 async function capture(delivery){
  let url;try{url=delivery.preview?previewURL(delivery):null;}catch{url=null;}
  if(!url)return null;
  const frame=document.createElement('iframe');frame.className='tablet-capture';frame.title='Accepted build (picture for the tablet)';frame.setAttribute('aria-hidden','true');frame.tabIndex=-1;frame.setAttribute('sandbox','allow-scripts allow-same-origin');
  frame.style.cssText='position:fixed;left:0;top:0;width:1024px;height:597px;border:0;opacity:0;pointer-events:none;z-index:-1';
  try{
   const loaded=new Promise(resolve=>{frame.addEventListener('load',resolve,{once:true});setTimeout(resolve,cfg.captureMs);});
   document.body.append(frame);frame.src=url;await loaded;
   for(let attempt=0;attempt<3;attempt++){
    await new Promise(r=>setTimeout(r,attempt?900:600));const id=crypto.randomUUID();
    const shot=await new Promise(resolve=>{const timer=setTimeout(()=>{removeEventListener('message',receive);resolve(null);},cfg.captureMs);
     function receive(e){if(e.source!==frame.contentWindow||e.data?.type!=='atelier:captured'||e.data.id!==id)return;clearTimeout(timer);removeEventListener('message',receive);resolve(e.data.error?null:e.data.image);}
     addEventListener('message',receive);frame.contentWindow?.postMessage({type:'atelier:capture',id},'*');});
    if(shot){const image=new Image();image.src=shot;await image.decode();return image;}
   }
   return null;
  }finally{frame.remove();}
 }
 function showProduct(delivery){
  if(!delivery){restoreTablet();return;}
  if(tablet.deliveryId===delivery.id||tablet.pending===delivery.id)return;
  tablet.pending=delivery.id;paint(card(delivery),'card',delivery.id);
  capture(delivery).then(image=>{if(tablet.pending!==delivery.id)return;tablet.pending=null;if(image)paint(picture(image,delivery),'capture',delivery.id);}).catch(()=>{if(tablet.pending===delivery.id)tablet.pending=null;});
 }
 function restoreTablet(){if(!tablet.deliveryId&&!tablet.pending)return;tablet.pending=null;tablet.deliveryId=null;tablet.source=null;tableFace.material=original;tablet.material?.map?.dispose();tablet.material?.dispose();tablet.material=null;}

 function start(c,state,now){
  playing={key:KEY+state.project.id+':'+c.at,at:c.at,until:now+cfg.gatherMs,started:now};remember(playing.key);
  chimes++;chime?.();burst(now);offTime?.gather(now+cfg.gatherMs);
 }
 // Called each frame with the state (it does its work once per state).
 function sync(state,now,{dark=false}={}){
  if(!group.parent)room.add(group);
  if(state===lastState)return;lastState=state;
  if(state.project?.id!==project){project=state.project?.id;playing=null;clearConfetti();restoreTablet();}
  const c=state.project?.celebration,key=c&&KEY+state.project.id+':'+c.at;
  if(c&&state.project.deliveries?.some(d=>d.id===c.delivery_id&&d.delivery_scope==='final')&&!playing&&!dark&&!held()&&!remembered(key))start(c,state,now);
  isDelivered=delivered(state);const showing=isDelivered||!!playing,deliveries=state.project?.deliveries||[],delivery=deliveries.find(d=>d.id===(playing&&c?.delivery_id||state.project?.delivery_id))||null;
  banner.visible=showing;if(showing)drawRibbon(delivery?.title||state.project?.title||'');
  if(showing)showProduct(delivery);else restoreTablet();
 }
 function clearConfetti(){if(confetti){confetti.start=-Infinity;animateConfetti(0,0);}}
 function frame(now,dt){animateConfetti(now,dt);if(playing&&now>=playing.until){playing=null;lastState=null;}}
 return {sync,frame,group,banner,tablet,
  get confetti(){return confetti?confetti.parts.length:0;},get playing(){return playing;},get chimes(){return chimes;},get delivered(){return isDelivered;},configure(next={}){Object.assign(cfg,next);},
  played:key=>remembered(key)};
}
