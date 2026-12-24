import * as THREE from 'three';
// Shared skeleton and locomotion: forward is local +Z, all joints rotate at their actual pivots.
export function installAgentRig(group,{cloth,skin,pants,shoes,name}){
 const old=group.children.filter(o=>o.userData.leg||(o.isMesh&&o.geometry.type==='BoxGeometry'&&o.geometry.parameters.depth===.3&&o.geometry.parameters.height===.13));
 for(const o of old){group.remove(o);o.geometry.dispose();}
 for(const o of group.children)o.position.y+=.48;
 const legs=[];
 const mesh=(geometry,material,parent,x,y,z)=>{const o=new THREE.Mesh(geometry,material);o.position.set(x,y,z);o.castShadow=true;parent.add(o);return o};
 for(const x of [-.13,.13]){
  const hip=new THREE.Group();hip.position.set(x,1.08,0);hip.userData.leg=x;group.add(hip);
  mesh(new THREE.CylinderGeometry(.085,.075,.4,10),pants,hip,0,-.2,0);
  const knee=new THREE.Group();knee.position.y=-.4;hip.add(knee);
  mesh(new THREE.SphereGeometry(.078,10,8),pants,knee,0,0,0);
  mesh(new THREE.CylinderGeometry(.07,.06,.6,10),pants,knee,0,-.3,0);
  const foot=mesh(new THREE.BoxGeometry(.18,.13,.31),shoes,knee,0,-.615,.07);
  legs.push({hip,knee,foot});
 }
 const arms=group.children.filter(o=>o.userData.arm);
 for(const arm of arms){
  for(const child of [...arm.children]){arm.remove(child);child.geometry?.dispose();}
  mesh(new THREE.CylinderGeometry(.08,.075,.28,10),cloth,arm,0,-.14,0);
  const elbow=new THREE.Group();elbow.position.y=-.28;elbow.userData.elbow=true;arm.add(elbow);
  mesh(new THREE.CylinderGeometry(.073,.06,.27,10),cloth,elbow,0,-.135,0);
  const wrist=new THREE.Group();wrist.position.y=-.275;wrist.userData.wrist=true;elbow.add(wrist);
  const palm=mesh(new THREE.CapsuleGeometry(.045,.055,3,8),skin,wrist,0,-.05,0);palm.scale.z=.6;
  const fingers=[];
  for(const [i,x] of [-.037,-.012,.013,.038].entries()){
   const finger=new THREE.Group();finger.position.set(x,-.105,0);wrist.add(finger);
   const length=[.065,.085,.08,.06][i];
   const tip=mesh(new THREE.CapsuleGeometry(.012,length-.024,2,6),skin,finger,0,-length/2,0);tip.castShadow=false;
   finger.userData.spread=(i-1.5)*.10;fingers.push(finger);
  }
  const thumb=mesh(new THREE.CapsuleGeometry(.017,.035,2,6),skin,wrist,Math.sign(arm.userData.arm)*.055,-.058,.005);
  thumb.rotation.z=Math.sign(arm.userData.arm)*.65;thumb.castShadow=false;
  arm.userData.joints={elbow,wrist,fingers};
 }
 // Small silhouette and identity details, with the same role colours as the name cards.
 const hair=new THREE.MeshStandardMaterial({color:name==='Riley'?'#b3a68d':name==='Ada'?'#4b3531':name==='Mara'?'#393c4b':'#39443e',roughness:.9});
 for(const side of [-1,1])mesh(new THREE.SphereGeometry(.055,10,8),skin,group,side*.275,1.9,0);
 for(const [x,z] of [[-.15,.03],[0,.07],[.15,.02]]){const lock=mesh(new THREE.SphereGeometry(.13,12,10),hair,group,x,2.1,z);lock.scale.set(1,.6,1);}
 const badge=new THREE.MeshStandardMaterial({color:'#e5eadc',roughness:.7});
 mesh(new THREE.BoxGeometry(.105,.14,.025),badge,group,.16,1.47,.29);
 group.userData.motionRig={legs,arms,seat:0,phase:0,previous:null,attention:0,waveTime:0,wasAttention:false,
  waveRotation:new THREE.Quaternion(),waveEuler:new THREE.Euler()};
}
// Seated typing pose, fitted so the fingertips rest on the desk keyboard (app.js desk(): .47 from the desk centre,
// the teammate's home 1.1 from it). tests/desk-typing-browser.mjs measures the fingertips against the keyboard.
export const TYPING={shoulder:1.14,inward:.18,elbow:.31,wrist:-.24,curl:.7,tap:.3};
export function poseAgent(f,{off,walking,now,dt,reduced,dark,attention,facingViewer=false,working=false}){
 const rig=f.g.userData.motionRig;if(!rig)return;
 const a=f.data,position=f.g.position;
 const moved=rig.previous?Math.hypot(position.x-rig.previous.x,position.z-rig.previous.z):0;
 rig.previous={x:position.x,z:position.z};
 const atDesk=!off&&!walking&&!a.target&&!a.partner&&!a.consulting&&Math.hypot(position.x-a.home[0],position.z-a.home[1])<.22;
 const couch=off?.seated===true;
 const sitting=atDesk||couch,target=sitting?1:0;
 rig.seat=reduced?target:THREE.MathUtils.damp(rig.seat,target,10,dt);
 if(moved>0.0001)rig.phase+=moved*7;
 const stride=walking&&!dark&&!reduced?Math.min(1,moved/Math.max(.001,dt)/1.8):0;
 const phase=rig.phase;
 for(const [i,leg] of rig.legs.entries()){
  const step=Math.sin(phase+i*Math.PI),swing=step*.5*stride;
  leg.hip.position.set(i===0?-.13:.13,1.08,0);
  leg.hip.rotation.set(THREE.MathUtils.lerp(swing,-Math.PI/2,rig.seat),0,0);
  leg.knee.rotation.x=THREE.MathUtils.lerp(Math.max(0,-step)*.65*stride,Math.PI/2,rig.seat);
  leg.foot.rotation.x=0;
 }
 const standing=off?.kind==='celebrate'&&off.phase==='at'?position.y:Math.abs(Math.sin(phase))*stride*.035;
 position.y=THREE.MathUtils.lerp(standing,(couch ? .65 : .64)+.04-1.08,rig.seat);
 if(attention&&!rig.wasAttention)rig.waveTime=0;
 rig.wasAttention=!!attention;
 if(attention&&!reduced)rig.waveTime+=dt;
 rig.attention=reduced?(attention?1:0):THREE.MathUtils.damp(rig.attention,attention?1:0,8,dt);
 // A few small greetings, then a pause with the hand still raised. The wrist
 // leads the wave; the upper arm stays comfortably outside the head silhouette.
 const beat=rig.waveTime%5.6;
 const greeting=reduced?0:THREE.MathUtils.smoothstep(beat,.6,1)*(1-THREE.MathUtils.smoothstep(beat,2.8,3.3));
 const wave=Math.sin((beat-.6)*Math.PI*2*1.35)*greeting;
 f.g.rotation.x=stride*.035*(1-rig.seat)+rig.attention*.02;
 // Seated at the desk, the hands rest on the keyboard; a busy teammate types with alternating finger taps.
 const typing=atDesk&&!facingViewer,keys=typing&&a.busy&&!reduced&&!dark;
 for(const arm of rig.arms){
  const side=Math.sign(arm.userData.arm);
  arm.scale.set(1,1,1);
  if(walking&&rig.seat<.2){arm.rotation.x=-Math.sin(phase+(arm.userData.arm>0?0:Math.PI))*.4*stride;arm.rotation.z=arm.userData.arm>0?-.08:.08;}
  else if(typing)arm.rotation.set(-TYPING.shoulder,0,-side*TYPING.inward);
  else if(working&&!facingViewer){arm.rotation.x=-.8+(!reduced?Math.sin(now*.014+arm.userData.arm)*.035:0);arm.rotation.z=arm.userData.arm>0?-.09:.09;}
  else if(!off)arm.rotation.set(0,0,arm.userData.arm>0?-.14:.14);
  const {elbow,wrist,fingers}=arm.userData.joints;
  elbow.rotation.set(typing?-TYPING.elbow:working&&!facingViewer?-.35:walking?-.18:0,0,0);
  wrist.rotation.set(typing?TYPING.wrist+(keys?Math.sin(now*.011+side*1.3)*.035:0):0,0,0);
  const raised=arm.userData.arm>0?rig.attention:0;
  if(raised>.001){
   rig.waveRotation.setFromEuler(rig.waveEuler.set(.14,0,1.9+wave*.025));arm.quaternion.slerp(rig.waveRotation,raised);
   rig.waveRotation.setFromEuler(rig.waveEuler.set(-.14,0,1.02+wave*.08));elbow.quaternion.slerp(rig.waveRotation,raised);
   wrist.rotation.set(raised*.06,raised*.12,raised*wave*.30);
  }
  for(const [i,finger] of fingers.entries()){const tap=keys?Math.max(0,Math.sin(now*.022+i*1.9+side*2.4))**3*TYPING.tap:0;finger.rotation.x=THREE.MathUtils.lerp((typing?TYPING.curl:.7)+tap,.06,raised);finger.rotation.z=finger.userData.spread*raised;}
 }
}

export function createAgentAvatar(a){
 const group=new THREE.Group(),material=c=>new THREE.MeshStandardMaterial({color:c,roughness:.8});
 const cloth=material(a.name==='Theo'?'#293d55':a.color||'#92ac9a'),skin=material('#e4c7ac'),pants=material('#354c50'),shoes=material('#243c3f');
 const body=new THREE.Mesh(new THREE.CylinderGeometry(.25,.3,.58,10),cloth);body.position.y=.86;group.add(body);
 const head=new THREE.Mesh(new THREE.SphereGeometry(.29,12,10),skin);head.position.y=1.43;group.add(head);
 for(const x of [-.34,.34]){const arm=new THREE.Group();arm.position.set(x,1.16,0);arm.userData.arm=x;group.add(arm);}
 installAgentRig(group,{cloth,skin,pants,shoes,name:a.name});
 const detail=(shape,m,x,y,z)=>{const mesh=new THREE.Mesh(shape,m);mesh.position.set(x,y,z);group.add(mesh);return mesh};
 const white=material('#f1eee3'),ink=material('#283936'),hair=material(a.name==='Ada'?'#4b3531':'#39443e');
 const cap=detail(new THREE.SphereGeometry(.298,16,10,0,Math.PI*2,0,Math.PI*.47),hair,0,1.94,0);cap.rotation.x=-.12;
 for(const x of [-.095,.095]){
  const eye=detail(new THREE.SphereGeometry(.055,12,10),white,x,1.95,.257);eye.scale.set(1,.8,.45);
  detail(new THREE.SphereGeometry(.025,10,8),ink,x,1.947,.285);
  detail(new THREE.BoxGeometry(.09,.018,.022),hair,x,2.02,.251);
 }
 detail(new THREE.SphereGeometry(.035,10,8),skin,0,1.9,.294);
 detail(new THREE.BoxGeometry(.09,.014,.022),material('#916f5d'),0,1.815,.271);
 group.traverse(o=>o.userData.agent=a.name);
 return group;
}
