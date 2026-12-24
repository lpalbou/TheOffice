import {floorAddresses} from './office-slots.js';
import * as THREE from 'three';
import {roomPosition} from './rooms-scene.js';
import {createAgentAvatar,poseAgent} from './agent-motion.js';
const palettes={atelier:['#8da79a','#727f78'],midnight:['#819cbb','#394450'],daylight:['#98aeb1','#818c8d'],forge:['#b79472','#70665b'],greenhouse:['#93ad83','#727c67'],loft:['#b69b83','#817568']};
// Shared spaces are ordinary world geometry. The interface is a second, accessible way to use their panels.
export function createOfficeBuilding(scene){
 let group=null,key='',targets=[],floorId=null,clerk=null,statsPanel=null,statsKey='',y=0,bounds=null,obstacles=[],liftDoors=[],liftOpen=false,ceilings=[],clerkHovered=false,clerkWait=5,clerkTarget=2.1,clerkActivity='pause',clerkDestination='computer',clerkGreeting=null,powerStation=null;
 const destinations={reception:{eye:[90,2.7,9.8],look:[90,1.7,-.8]},archive:{eye:[90,1.75,-18],look:[90,1.7,-28]},elevator:{eye:[95,1.75,-44.4],look:[95,2.6,-49.8]},dashboard:{eye:[84,1.8,-39.5],look:[84,3,-49.5]}};
 const mat=c=>new THREE.MeshStandardMaterial({color:c,roughness:.78});
 function dispose(){if(!group)return;scene.remove(group);const geometries=new Set(),materials=new Set(),textures=new Set();if(powerStation){materials.add(powerStation.feedOn);materials.add(powerStation.feedOff);}group.traverse(o=>{if(o.geometry)geometries.add(o.geometry);for(const m of (Array.isArray(o.material)?o.material:[o.material]).filter(Boolean)){materials.add(m);if(m.map)textures.add(m.map)}});geometries.forEach(g=>g.dispose());materials.forEach(m=>m.dispose());textures.forEach(t=>t.dispose());}
 function rebuild(floor,projects,floors,addresses,allProjects){
  const next=JSON.stringify([addresses,allProjects.filter(p=>p.closed).map(p=>[p.id,p.title]),floor?.id,floor?.name,floor?.specialty,floor?.theme,floors.map(f=>[f.id,f.name,f.specialty]),projects.map(p=>[p.id,p.title,p.office_slot,p.room_number])]);if(next===key)return;key=next;floorId=floor?.id;statsKey='';dispose();
  group=new THREE.Group();group.name='Office common spaces';scene.add(group);targets=[];obstacles=[];liftDoors=[];liftOpen=false;ceilings=[];clerkHovered=false;clerkWait=5;clerkTarget=2.1;clerkActivity='pause';clerkDestination='computer';clerkGreeting=null;powerStation=null;
  const index=Math.max(0,Number(floor?.id?.split('-')[1]||1)-1);y=index*12;group.position.y=y;
  const [accent,paving]=palettes[floor?.theme]||palettes.atelier,rows=3,back=-60;
  bounds={left:-13,right:103,back,front:14};
  const box=(w,h,d,x,py,z,c,parent=group)=>{const o=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),typeof c==='string'?mat(c):c);o.position.set(x,py,z);o.receiveShadow=true;o.castShadow=true;parent.add(o);if(h>.5&&py-h/2<2.2&&((w>1&&d>.5)||(w>.15&&d>4)||(w>4&&d>.15)))obstacles.push(o);return o};
  const tag=(o,destination,fields={})=>{o.traverse(m=>Object.assign(m.userData,{officeDestination:destination},fields));targets.push(o);return o};
  function panel(lines,x,py,z,width=6,height=2,parent=group){
   const canvas=document.createElement('canvas');canvas.width=1024;canvas.height=Math.round(1024*height/width);const texture=new THREE.CanvasTexture(canvas);texture.colorSpace=THREE.SRGBColorSpace;
   box(width+.18,height+.18,.16,x,py,z-.12,'#263532',parent);
   const mesh=new THREE.Mesh(new THREE.PlaneGeometry(width,height),new THREE.MeshBasicMaterial({map:texture}));mesh.position.set(x,py,z);parent.add(mesh);
   mesh.userData.canvas=canvas;mesh.userData.texture=texture;
   const draw=text=>{mesh.userData.lines=text;const c=canvas.getContext('2d'),pad=42;c.fillStyle=mesh.userData.hovered?'#638c75':mesh.userData.buttonColor||'#142724';c.fillRect(0,0,canvas.width,canvas.height);c.fillStyle=accent;c.fillRect(0,0,10,canvas.height);c.textBaseline='middle';
    const lineHeight=(canvas.height-40)/Math.max(1,text.length);text.forEach((line,i)=>{c.font=`${i===0?'600':'400'} ${Math.min(mesh.userData.fontMax|| (i===0?58:48),lineHeight*.6)}px system-ui`;c.fillStyle=i===0?'#dce9d4':'#b7cbc4';let t=String(line);while(c.measureText(t).width>canvas.width-pad*2&&t.length>1)t=t.slice(0,-2)+'…';c.fillText(t,pad,20+lineHeight*(i+.5));});texture.needsUpdate=true;};
   mesh.userData.draw=draw;draw(lines);return mesh;
  }
  // Stone concourse, contrasting runners and real thresholds establish repeatable addresses.
  box(119,.22,14-back,45,-.24,(14+back)/2,paving);
  const corridor=mat('#a4aaa1');
  for(const x of [15,45,75]){box(5.4,.04,12-back,x,-.08,(12+back)/2,corridor);for(let z=back+2;z<12;z+=4)box(.08,.01,1.2,x,-.052,z,accent);}
  for(let row=0;row<rows;row++)box(116,.04,4,45,-.08,10-row*24,corridor);

  for(const p of projects){const at=roomPosition(p.office_slot);box(5,.05,1.1,at.x,-.06,at.z+8.8,accent);const sign=panel([p.room_number+' · '+p.title],at.x,.42,at.z+9.3,6,.65);sign.userData.officeProject=p.id;sign.userData.officeRoomTitle='Room '+p.room_number+' · '+p.title;targets.push(sign);
   for(const [w,h,d,x,z] of [[22.4,5,.25,at.x,at.z-8.05],[.24,1.1,16.3,at.x-11.1,at.z],[.24,1.1,16.3,at.x+11.1,at.z]])obstacles.push({position:{x,z},geometry:{parameters:{width:w,depth:d}}});}
  // Vacant studios have a finished shell and an invitation on the floor, rather than an unexplained hole.
  for(const address of floorAddresses({floors,rooms:addresses},floor?.id)){
   if(address.project_id&&projects.some(p=>p.id===address.project_id))continue;
   const vacant=!address.project_id,g=new THREE.Group(),at=roomPosition(address.office_slot);at.y=0;g.position.copy(at);g.name=(vacant?'Available room ':'Archived room ')+address.room_number;group.add(g);
   const stone=new THREE.Color(paving).lerp(new THREE.Color('#e4e3d2'),.72),edge=vacant?'#9dad8e':'#8a9691';
   box(22.8,.28,16.8,0,-.19,0,'#5b6c63',g);box(22.4,.12,16.4,0,0,0,mat(stone),g);
   box(22.4,1.15,.24,0,.6,-8.05,'#c2cbbd',g);
   for(const x of [-11.1,11.1]){box(.2,.55,16.4,x,.3,0,'#b1bead',g);box(.16,3.5,.18,x,1.75,-8.05,edge,g);}
   const glass=new THREE.MeshStandardMaterial({color:accent,transparent:true,opacity:.26,depthWrite:false,roughness:.28});
   box(22.1,2.25,.12,0,2.3,-8.05,glass,g);box(22.4,.16,.24,0,3.5,-8.05,edge,g);
   for(const x of [-11,11])box(.08,.025,16,x,.075,0,edge,g);
   for(const z of [-7.9,7.9])box(22,.025,.08,0,.075,z,edge,g);
   if(vacant){
    const ring=new THREE.Mesh(new THREE.CylinderGeometry(2.65,2.7,.08,48),mat('#718d7b'));ring.position.set(0,.14,-1.2);g.add(ring);
    const pad=new THREE.Mesh(new THREE.CylinderGeometry(2.5,2.5,.08,48),mat('#254a40'));pad.position.set(0,.2,-1.2);g.add(pad);
    box(2.1,.08,.38,0,.28,-1.2,'#e2d19b',g);box(.38,.08,2.1,0,.28,-1.2,'#e2d19b',g);
    box(1,.6,1,8,.35,-5.8,'#7d9079',g);const plant=new THREE.Mesh(new THREE.SphereGeometry(.7,12,8),mat('#829d72'));plant.scale.y=1.5;plant.position.set(8,1.1,-5.8);g.add(plant);
   }
   const canvas=document.createElement('canvas');canvas.width=1024;canvas.height=300;const c=canvas.getContext('2d');
   c.fillStyle=vacant?'#254a40':'#52645d';c.fillRect(0,0,1024,300);c.fillStyle=vacant?'#e2d19b':'#c7d1c7';c.font='600 42px system-ui';c.textAlign='center';c.fillText('ROOM '+address.room_number+(vacant?'  /  AVAILABLE':'  /  ARCHIVED'),512,85);
   c.fillStyle='#f0f0df';c.font='600 64px system-ui';c.fillText(vacant?'COMMISSION A PROJECT':'CONSULT THE ARCHIVE',512,190);
   const tex=new THREE.CanvasTexture(canvas);tex.colorSpace=THREE.SRGBColorSpace;const plaque=new THREE.Mesh(new THREE.PlaneGeometry(14,4.1),new THREE.MeshBasicMaterial({map:tex}));plaque.rotation.x=-Math.PI/2;plaque.position.set(0,.085,4);g.add(plaque);
   const board=panel([vacant?'ROOM '+address.room_number+' · AVAILABLE':'ARCHIVED ROOM '+address.room_number,vacant?(floor.specialty||'A new project starts here'):'Project history is preserved'],0,2.35,-7.9,10,1.5,g);
   const title=vacant?'Commission room '+address.room_number+(floor.specialty?' · '+floor.specialty:''):'Consult the archive for room '+address.room_number;
   g.traverse(o=>Object.assign(o.userData,vacant?{officeVacancy:address,officeRoomTitle:title}:{officeArchivedProject:address.project_id,officeRoomTitle:title}));targets.push(g);
   // Physical room walls also bound the walking view.
   for(const [w,h,d,x,z] of [[22.4,3.5,.24,at.x,at.z-8.05],[.2,.55,16.4,at.x-11.1,at.z],[.2,.55,16.4,at.x+11.1,at.z]])obstacles.push({position:{x,z},geometry:{parameters:{width:w,depth:d}}});
  }
  function sharedRoom(x,z,title,destination){
   const g=new THREE.Group();group.add(g);g.name=title;
   box(23,.12,17,x,-.02,z,'#c9c6b5',g);
   const ceiling=box(23,.16,17,x,4.7,z,'#d4d7ca',g);ceilings.push({mesh:ceiling,room:g,x,z});ceiling.visible=false;
   for(const dx of [-7,0,7])box(2.2,.04,.7,x+dx,4.59,z,new THREE.MeshBasicMaterial({color:'#e9eddb'}),ceiling.parent).userData.ceilingLamp=true;
   box(23,4.6,.24,x,2.3,z-8.4,'#b5bdb0',g);box(.2,4.6,17,x-11.5,2.3,z,'#a4b3a7',g);box(.2,1.1,17,x+11.5,.55,z,'#a4b3a7',g);
   // The front is open, with a doorway frame and a low parapet rather than a floating label.
   for(const dx of [-8,8])box(7,1.05,.22,x+dx,.52,z+8.4,'#97a69b',g);
   for(const dx of [-4.3,4.3])box(.2,3.8,.3,x+dx,1.9,z+8.4,accent,g);
   box(9, .22,.35,x,3.8,z+8.4,accent,g);
   tag(panel([title],x,3.65,z-8.22,6,.75,g),destination);
   return g;
  }
  const reception=sharedRoom(0,27,'RECEPTION','reception'),archive=sharedRoom(60,27,'ARCHIVE','archive');
  reception.position.set(90,0,-27);archive.position.set(30,0,-51);
  const wood=mat('#8c7660'),dark=mat('#334d48');
  box(7.5,1.1,1.9,0,.55,28,dark,reception);box(7.8,.16,2.15,0,1.18,28,wood,reception);box(1.6,1.1,3.8,-3.2,.55,26.8,dark,reception);
  box(1.1,.7,.1,2.1,1.65,27.5,'#253835',reception);box(.12,.3,.12,2.1,1.3,27.5,'#56665c',reception);
  box(.9,.04,.28,2.1,1.29,27.08,'#354e4c',reception);
  clerk=createAgentAvatar({name:'Reception',color:'#536e7d'});clerk.position.set(0,0,26.2);clerk.rotation.y=0;reception.add(clerk);tag(clerk,'reception');tag(reception,'reception');clerk.traverse(o=>o.userData.officeClerk=true);
  for(const x of [-8,8]){box(2.2,.48,1.7,x,.4,30,'#647f70',reception);box(2.2,1.1,.25,x,.9,29.2,'#647f70',reception);for(const dx of [-.8,.8])box(.1,.4,.1,x+dx,.15,30,'#32423f',reception);}
  // Shelves with individual spines, two reading desks and tablets: an archive you can stand inside.
  const bookColors=['#627f89','#b9966e','#6e907a','#9c7769','#a6ab8a'];
  for(const x of [52,57.3,62.6,67.9]){
   obstacles.push({position:{x:x+30,z:-31.2},geometry:{parameters:{width:4.8,depth:1.4}}});
   for(const dx of [-2.35,2.35])box(.16,3.9,1.2,x+dx,1.95,19.8,wood,archive);
   for(let shelf=0;shelf<5;shelf++){box(4.8,.12,1.2,x,.2+shelf*.8,19.8,wood,archive);for(let i=0;i<11;i++)box(.25,.45+(i%3)*.06,.75,x-2+i*.39,.49+shelf*.8,19.75,bookColors[(i+shelf)%5],archive);}
  }
  for(const x of [55,65]){box(4,.15,2,x,1.05,28,wood,archive);for(const dx of [-1.6,1.6])for(const dz of [-.7,.7])box(.12,1,.12,x+dx,.5,28+dz,dark,archive);const tablet=panel(['ROOM HISTORY','Decisions · Lessons'],x,1.22,27.8,2,.9,archive);tablet.rotation.x=-Math.PI/3;tag(tablet,'archive');box(1.1,.12,1,x,.65,30,'#526f69',archive);box(1.1,.7,.15,x,1,30.5,'#526f69',archive);}
  tag(panel(['ARCHIVE'],60,4.16,20.6,4,.5,archive),'archive');tag(archive,'archive');
  // Lift car and doors, with a physical bank of illuminated floor buttons.
  const lift=new THREE.Group();group.add(lift);lift.position.set(65,0,-78);lift.name='Passenger lift';
  box(7,6,.3,30,3,28,'#37494b',lift);for(const x of [26.5,33.5])box(.3,6,7,x,3,31.3,'#697a78',lift);
  box(7,.25,7,30,6,31.3,'#879891',lift);box(6.7,.12,6.5,30,.02,31.3,'#444e4d',lift);
  for(const x of [28.7,31.3]){const door=box(2.55,4.6,.15,x,2.3,34.55,'#7b8985',lift);door.userData.closedX=x;liftDoors.push(door);obstacles.push(door);}

  tag(panel([String(index+1).padStart(2,'0')+' · '+(floor?.name||'Floor'),floor?.specialty||'Project studios'],30,4.7,28.2,5.8,1.05,lift),'elevator');
  tag(panel([String(index+1).padStart(2,'0')+' · '+(floor?.name||'Floor'),(floor?.specialty||'Project studios').split(/\s+/).slice(0,3).join(' ')],30,5.12,34.74,5.8,1.05,lift),'elevator');
  for(let i=0;i<Math.min(6,floors.length);i++){
   const f=floors[i],col=Math.floor(i/6),row=i%6;
   const button=panel([String(i+1).padStart(2,'0')+'  '+(f.specialty||f.name).split(/\s+/).slice(0,3).join(' ')],34.6+col*3.1,3.9-row*.55,34.7,2.8,.47,lift);
   tag(button,'elevator',{officeFloorId:f.id});
   tag(panel([String(i+1).padStart(2,'0')+'  '+(f.specialty||f.name).split(/\s+/).slice(0,3).join(' ')],30+col*3.1,3.6-row*.55,28.2,2.8,.47,lift),'elevator',{officeFloorId:f.id});
  }
  tag(panel(['ALL FLOORS'],34.6,.5,34.7,2.8,.47,lift),'elevator');tag(lift,'elevator');
  // Floor power station: the switch controls the floor pause token, while the red button activates every room.
  const dashboard=new THREE.Group();dashboard.position.set(69,0,-66);group.add(dashboard);
  box(23,.12,17,90,-.02,-48,'#c9c6b5');
  const housing=mat('#263b40'),steel=mat('#829996'),darkSteel=mat('#162a30');
  // An exposed industrial frame gives the station depth, with the working parts on display.
  const frameSteel=mat('#627f7c'),braceSteel=mat('#a8bbb1'),machine=mat('#415b5a');
  box(11.8,.28,3.5,15,.16,16.55,darkSteel,dashboard);
  box(9.4,2.8,1.15,15,1.75,15.25,machine,dashboard);
  for(const x of [9.35,20.65])for(const z of [15,18])box(.18,6.3,.18,x,3.15,z,frameSteel,dashboard);
  for(const z of [15,18]){box(11.5,.18,.18,15,6.22,z,frameSteel,dashboard);box(11.5,.14,.14,15,.7,z,frameSteel,dashboard);}
  for(const x of [9.35,20.65])box(.18,.18,3.2,x,6.22,16.5,frameSteel,dashboard);
  const strut=(a,b,r=.065)=>{const start=new THREE.Vector3(...a),end=new THREE.Vector3(...b),part=new THREE.Mesh(new THREE.CylinderGeometry(r,r,start.distanceTo(end),8),braceSteel);part.position.copy(start).add(end).multiplyScalar(.5);part.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),end.sub(start).normalize());dashboard.add(part);};
  for(const x of [9.35,20.65]){strut([x,.8,15],[x,5.95,18]);strut([x,.8,18],[x,5.95,15]);}
  for(const x of [11.4,13.8,16.2,18.6]){const drum=new THREE.Mesh(new THREE.CylinderGeometry(.56,.56,2.4,20),steel);drum.position.set(x,2.1,15.8);dashboard.add(drum);for(const yy of [1.05,3.15]){const collar=new THREE.Mesh(new THREE.CylinderGeometry(.62,.62,.12,20),darkSteel);collar.position.set(x,yy,15.8);dashboard.add(collar);}}
  box(10.3,4.9,.3,15,2.55,17.72,housing,dashboard);box(10.7,.20,1.05,15,.1,18.1,darkSteel,dashboard);
  for(const x of [10.25,19.75])box(.17,3,.17,x,1.5,17.65,darkSteel,dashboard);
  statsPanel=panel([],15.1,2.8,17.94,5.75,3.9,dashboard);tag(statsPanel,'dashboard');
  const tube=new THREE.Group();tube.position.set(11.05,0,18.15);dashboard.add(tube);
  const cyl=(radius,height,py,material,parent=tube,segments=32)=>{const mesh=new THREE.Mesh(new THREE.CylinderGeometry(radius,radius,height,segments),material);mesh.position.y=py;parent.add(mesh);return mesh;};
  cyl(.67,.35,.55,darkSteel);cyl(.61,.2,.78,steel);cyl(.61,.2,4.24,steel);cyl(.67,.28,4.47,darkSteel);
  const energyMaterial=new THREE.MeshStandardMaterial({color:'#55e8dd',emissive:'#16c8d0',emissiveIntensity:1.6,transparent:true,opacity:.8,roughness:.25});
  const core=cyl(.27,3.3,2.5,energyMaterial),glass=new THREE.MeshStandardMaterial({color:'#b6fff0',transparent:true,opacity:.20,depthWrite:false,roughness:.15,metalness:.1});
  cyl(.52,3.3,2.5,glass);
  // Side reservoirs and exposed manifolds make the station read as a machine from every angle.
  const tankGlass=new THREE.MeshStandardMaterial({color:'#98d5cb',transparent:true,opacity:.24,depthWrite:false,roughness:.16,metalness:.2});
  for(const x of [8.85,21.15]){
   const reservoir=new THREE.Group();reservoir.position.set(x,0,16.45);dashboard.add(reservoir);
   cyl(.55,.26,.5,darkSteel,reservoir,24);cyl(.48,.14,.7,steel,reservoir,24);cyl(.43,3.35,2.45,tankGlass,reservoir,24);cyl(.19,3.15,2.45,energyMaterial,reservoir,20);cyl(.48,.14,4.2,steel,reservoir,24);cyl(.55,.25,4.39,darkSteel,reservoir,24);
   for(const yy of [1.25,2.5,3.75]){const band=new THREE.Mesh(new THREE.TorusGeometry(.45,.04,8,24),steel);band.rotation.x=Math.PI/2;band.position.y=yy;reservoir.add(band);}
   for(const z of [-.42,.42])strut([x,.65,16.45+z],[x,4.25,16.45+z],.035);
  }
  const brass=mat('#c99a56');
  for(const x of [11.8,13.4,15,16.6,18.2]){box(.85,.15,.2,x,.52,15.9,brass,dashboard);for(let i=0;i<4;i++)box(.07,.65,.08,x-.27+i*.18,1.25,15.8,darkSteel,dashboard);}
  for(const x of [10.05,19.95]){const dial=new THREE.Mesh(new THREE.CylinderGeometry(.24,.24,.08,24),steel);dial.rotation.x=Math.PI/2;dial.position.set(x,3.8,18.01);dashboard.add(dial);const face=new THREE.Mesh(new THREE.CircleGeometry(.18,24),new THREE.MeshBasicMaterial({color:'#d7e7da'}));face.position.set(x,3.8,18.06);dashboard.add(face);strut([x,3.8,18.08],[x+.09,3.9,18.08],.018);}
  const filaments=new THREE.Group();filaments.position.y=.9;tube.add(filaments);
  const glow=new THREE.MeshBasicMaterial({color:'#cafff0',transparent:true,opacity:.9});
  for(let strand=0;strand<3;strand++){const points=[];for(let i=0;i<=60;i++){const t=i/60,angle=t*Math.PI*5+strand*Math.PI*2/3,r=.29+.07*Math.sin(t*Math.PI*7+strand);points.push(new THREE.Vector3(Math.cos(angle)*r,t*3.2,Math.sin(angle)*r));}filaments.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points),100,.025,5,false),glow));}
  // Transparent overhead conduits reveal traveling plasma, while colored collars expose the plumbing.
  const pipeGlass=new THREE.MeshStandardMaterial({color:'#a5eee5',transparent:true,opacity:.27,depthWrite:false,roughness:.12,metalness:.15});
  const pipeCore=new THREE.MeshStandardMaterial({color:'#5ce7d6',emissive:'#20c2bb',emissiveIntensity:1.1,transparent:true,opacity:.75});
  const pulseMaterial=new THREE.MeshBasicMaterial({color:'#d4fff3'}),plasmaFlows=[];
  for(let i=0;i<3;i++){
   const z=15.35+i*.85,curve=new THREE.CatmullRomCurve3([new THREE.Vector3(10.1,2.1+i*.4,z),new THREE.Vector3(9.8,4.75,z),new THREE.Vector3(10.5,5.72+i*.2,z),new THREE.Vector3(15,5.72+i*.2,z),new THREE.Vector3(19.5,5.72+i*.2,z),new THREE.Vector3(20.15,4.6,z),new THREE.Vector3(19.9,2.15+i*.4,z)]);
   dashboard.add(new THREE.Mesh(new THREE.TubeGeometry(curve,100,.16,10,false),pipeGlass));dashboard.add(new THREE.Mesh(new THREE.TubeGeometry(curve,100,.055,8,false),pipeCore));
   for(let j=0;j<3;j++){const pulse=new THREE.Mesh(new THREE.SphereGeometry(.12,12,8),pulseMaterial);dashboard.add(pulse);plasmaFlows.push({curve,pulse,offset:(i*.13+j/3)%1});}
  }
  const pipeCollar=mat('#cf9b59');for(const x of [10.5,19.5])for(const z of [15.35,16.2,17.05]){const collar=new THREE.Mesh(new THREE.SphereGeometry(.22,12,8),pipeCollar);collar.position.set(x,5.9,z);dashboard.add(collar);}
  const cableMaterial=new THREE.MeshStandardMaterial({color:'#338c88',emissive:'#207a78',emissiveIntensity:.65,roughness:.5});
  for(const dx of [-1,0,1]){const curve=new THREE.CatmullRomCurve3([new THREE.Vector3(11.05+dx*.18,.55,18.22),new THREE.Vector3(10.2+dx*.3,.16,19),new THREE.Vector3(9.5+dx*1.3,.09,22),new THREE.Vector3(9.5+dx*2.4,.09,26)]);dashboard.add(new THREE.Mesh(new THREE.TubeGeometry(curve,32,.055,7,false),cableMaterial));}
  const leverPlate=box(1.15,3.15,.16,18.8,2.65,18.05,darkSteel,dashboard);
  box(.10,2.15,.05,18.8,2.65,18.17,steel,dashboard);
  const lever=new THREE.Group();lever.position.set(18.8,2.65,18.32);dashboard.add(lever);
  cyl(.075,1.1,.55,steel,lever,16);const handle=new THREE.Mesh(new THREE.SphereGeometry(.22,20,12),new THREE.MeshStandardMaterial({color:'#e4bd71',emissive:'#9c6223',emissiveIntensity:.25,roughness:.36}));handle.position.y=1.13;lever.add(handle);
  const switchHit=new THREE.Mesh(new THREE.PlaneGeometry(1.22,2.8),new THREE.MeshBasicMaterial({transparent:true,opacity:0,depthWrite:false,side:THREE.DoubleSide}));switchHit.position.set(18.8,2.65,18.58);dashboard.add(switchHit);tag(switchHit,'dashboard',{officeFloorAction:'toggle'});
  switchHit.userData.setHover=on=>{handle.material.emissiveIntensity=on?1.1:.25;};
  const onLabel=panel(['▲ ON'],18.8,4.48,18.05,1.12,.36,dashboard),offLabel=panel(['▼ PAUSED'],18.8,.98,18.05,1.12,.36,dashboard);for(const label of [onLabel,offLabel]){label.userData.fontMax=180;label.userData.draw(label.userData.lines);tag(label,'dashboard',{officeFloorAction:'toggle'});label.userData.setHover=switchHit.userData.setHover;}
  const redBase=cyl(.39,.12,.6,darkSteel,dashboard);redBase.position.set(18.8,.6,18.28);redBase.rotation.x=Math.PI/2;
  const redMaterial=new THREE.MeshStandardMaterial({color:'#bd373b',emissive:'#8f1018',emissiveIntensity:.45,roughness:.3});
  const redButton=cyl(.28,.16,.6,redMaterial,dashboard);redButton.position.set(18.8,.6,18.39);redButton.rotation.x=Math.PI/2;tag(redButton,'dashboard',{officeFloorAction:'activate'});redButton.userData.setHover=on=>{redMaterial.emissiveIntensity=on?1.5:.45;};
  const redLabel=panel(['ALL ON'],17.85,.6,18.08,1.0,.38,dashboard);redLabel.userData.fontMax=180;redLabel.userData.draw(redLabel.userData.lines);tag(redLabel,'dashboard',{officeFloorAction:'activate'});redLabel.userData.setHover=redButton.userData.setHover;
  // Slim illuminated feeds follow the public corridors to each room's threshold.
  const feedOn=new THREE.MeshStandardMaterial({color:'#4da99d',emissive:'#269b8f',emissiveIntensity:.65,roughness:.6}),feedOff=mat('#485954'),roomFeeds=[];
  for(const project of projects){const at=roomPosition(project.office_slot),row=at.z+10,curve=new THREE.CatmullRomCurve3([new THREE.Vector3(80,.03,-48),new THREE.Vector3(75,.03,-48),new THREE.Vector3(75,.03,row),new THREE.Vector3(at.x,.03,row),new THREE.Vector3(at.x,.03,at.z+8.9)]);const mesh=new THREE.Mesh(new THREE.TubeGeometry(curve,48,.035,6,false),feedOff);group.add(mesh);roomFeeds.push({id:project.id,mesh});}
  powerStation={lever,energyMaterial,glow,cableMaterial,filaments,core,pipeCore,plasmaFlows,switchHit,onLabel,offLabel,redButton,feedOn,feedOff,roomFeeds,paused:false,powered:false};
  tag(dashboard,'dashboard');
  for(const x of [-11,11,79,101]){
   box(1.4,.7,1.4,x,.35,11,'#667565');const stem=new THREE.Mesh(new THREE.CylinderGeometry(.05,.09,1.5,7),wood);stem.position.set(x,1.1,11);group.add(stem);
   for(let i=0;i<5;i++){const leaf=new THREE.Mesh(new THREE.SphereGeometry(.65,12,10),mat('#618067'));leaf.scale.set(1,.55,1);leaf.position.set(x+Math.sin(i*2.4)*.3,1.4+i*.25,11+Math.cos(i*2.4)*.3);group.add(leaf);}
  }
 }
 function sync(floor,projects,visible,floors=[],addresses={},allProjects=[]){
  rebuild(floor,projects,floors,addresses,allProjects);group.visible=visible;
  const stats=floor?.stats||{};if(powerStation){powerStation.paused=!!floor?.can_resume;powerStation.powered=!!floor?.stats&&!powerStation.paused&&(stats.active||0)>0;const label=powerStation.paused?'Resume previous rooms':'Pause floor';for(const mesh of [powerStation.switchHit,powerStation.onLabel,powerStation.offLabel])mesh.userData.officeControlLabel=label;for(const feed of powerStation.roomFeeds){const project=projects.find(p=>p.id===feed.id);feed.mesh.material=project&&!project.paused&&!powerStation.paused?powerStation.feedOn:powerStation.feedOff;}}const next=JSON.stringify([stats,floor?.name]);if(statsPanel&&next!==statsKey){statsKey=next;statsPanel.userData.draw(floor?.stats?[floor?.name+' · POWER STATION',`● ${stats.working||0} working · ${stats.active||0} rooms on`,`✓ ${stats.solved||0} solved · ${stats.open||0} open · ✋ ${stats.attention||0}`,`Ⅱ ${stats.paused||0} paused · ⚡ ${stats.outages||0} offline`,`TODAY  ✓ ${stats.today?.solved||0} solved · ${stats.today?.runs||0} runs`,`7 DAYS  ✓ ${stats.week?.solved||0} solved · ${stats.week?.runs||0} runs`,`${Number(stats.input_tokens||0).toLocaleString()} in · ${Number(stats.output_tokens||0).toLocaleString()} out · tokens`]:['FLOOR POWER','Restart the Office server','to enable controls']);}
 }
 return {sync,pickables:()=>group?.visible?targets:[],get clerk(){return clerk},get powerStation(){return powerStation},get group(){return group},get floorId(){return floorId},destination(name){const d=destinations[name];return d?{position:new THREE.Vector3(...d.eye).add(new THREE.Vector3(0,y,0)),target:new THREE.Vector3(...d.look).add(new THREE.Vector3(0,y,0))}:null},
  openLift(open){liftOpen=open;},
  greetClerk(){clerkGreeting=-.7;},
  endGreeting(){clerkGreeting=null;},
  hoverClerk(value){clerkHovered=!!value;if(clerk)clerk.userData.hovered=clerkHovered;},
  walk(position,delta){
   const next=position.clone(),steps=Math.max(1,Math.ceil(delta.length()/.2)),step=delta.clone().divideScalar(steps),radius=.28;
   const blocked=(x,z)=>obstacles.some(o=>{const p=o.getWorldPosition?o.getWorldPosition(new THREE.Vector3()):o.position,g=o.geometry.parameters;return x>p.x-g.width/2-radius&&x<p.x+g.width/2+radius&&z>p.z-g.depth/2-radius&&z<p.z+g.depth/2+radius;});
   for(let i=0;i<steps;i++){
    const x=THREE.MathUtils.clamp(next.x+step.x,bounds.left,bounds.right);if(!blocked(x,next.z))next.x=x;
    const z=THREE.MathUtils.clamp(next.z+step.z,bounds.back,bounds.front);if(!blocked(next.x,z))next.z=z;
   }
   return next;
  },
  frame(now,dt,{camera,walking=false,reduced=false}={}){
   group?.updateMatrixWorld(true);
   if(powerStation){const s=powerStation,target=s.dragTarget??(s.paused?Math.PI:0);s.lever.rotation.z=reduced?target:THREE.MathUtils.damp(s.lever.rotation.z,target,7,dt);const pulse=reduced?1:.88+.12*Math.sin(now*.003);s.energyMaterial.emissiveIntensity=s.powered?1.6*pulse:.04;s.energyMaterial.opacity=s.powered?.8:.12;s.glow.opacity=s.powered?.9:.05;s.cableMaterial.emissiveIntensity=s.powered?.65:.02;s.pipeCore.emissiveIntensity=s.powered?1.1*pulse:.02;s.pipeCore.opacity=s.powered?.75:.1;for(const flow of s.plasmaFlows){flow.pulse.visible=s.powered;flow.pulse.position.copy(flow.curve.getPointAt((flow.offset+(reduced?0:now*.00009))%1));}if(!reduced&&s.powered)s.filaments.rotation.y+=dt*.35;}
   for(const roof of ceilings){const origin=roof.room.getWorldPosition(new THREE.Vector3());roof.mesh.visible=!!(walking&&camera&&Math.abs(camera.position.x-origin.x-roof.x)<11.5&&Math.abs(camera.position.z-origin.z-roof.z)<8.5);roof.room.children.filter(o=>o.userData.ceilingLamp).forEach(o=>o.visible=roof.mesh.visible);}
   for(const door of liftDoors)door.position.x=THREE.MathUtils.damp(door.position.x,door.userData.closedX+(liftOpen?(door.userData.closedX<30?-2.5:2.5):0),8,dt);
   if(clerk){
    let moving=false;
    if(!clerkHovered&&!reduced){
     if(clerkActivity==='walk'){const distance=clerkTarget-clerk.position.x,step=Math.min(Math.abs(distance),dt*.65);clerk.position.x+=Math.sign(distance)*step;moving=step>0;if(Math.abs(distance)<=dt*.65){clerkActivity=clerkDestination==='computer'?'work':'pause';clerkWait=clerkActivity==='work'?6+Math.random()*9:2+Math.random()*6;}}
     else if((clerkWait-=dt)<=0){clerkDestination=clerkActivity==='work'||Math.random()<.55?'wander':'computer';clerkTarget=clerkDestination==='computer'?2.1:-2+Math.random()*3.3;clerkActivity='walk';}
    }
    clerk.userData.activity=clerkActivity;
    let heading=moving?(clerkTarget>clerk.position.x?Math.PI/2:-Math.PI/2):0;
    if(clerkHovered&&camera){const target=clerk.parent.worldToLocal(camera.position.clone());heading=Math.atan2(target.x-clerk.position.x,target.z-clerk.position.z);}
    const delta=Math.atan2(Math.sin(heading-clerk.rotation.y),Math.cos(heading-clerk.rotation.y));clerk.rotation.y+=delta*(reduced?1:1-Math.exp(-8*dt));
    if(clerkGreeting!==null){clerkGreeting+=dt;if(clerkGreeting>1.5)clerkGreeting=null;}
    poseAgent({g:clerk,data:{name:'Reception',home:[100,100],busy:false}},{now,dt,reduced,dark:false,walking:moving,working:clerkActivity==='work'&&!clerkHovered,attention:!reduced&&clerkGreeting!==null&&clerkGreeting>=0});
   }
  }};
}
