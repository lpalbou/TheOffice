// Builds a room theme (room-themes.js) in three.js: paints the room's shared materials and makes the theme's decor.
// The decor is one group per room, built from the theme's data and rebuilt whole on a theme switch; the functional
// furniture is never touched. Props are merged by material, so a theme costs a handful of draw calls however many
// plants it has; each prop's footprint is kept in `props` (room coordinates) for the spatial checks. Decor hung on the
// left wall lives in `leftWall`, which hides with the wall while the camera looks at the room from outside it. The
// theme's game is merged on its own into `game` (its meshes carry `userData.game = {kind}`), so a click can find it:
// in the room for a table, in `leftWall` for a dartboard (its throwing line on the floor stays plain decor).
// Textures are drawn on canvases from a seeded random generator, so a theme looks the same on every load.
import * as THREE from 'three';
import {ROOM_THEMES,GAMES,themeName} from './room-themes.js';
import {WALL_X,SECTIONS,BOARDS} from './architecture-wall.js';

// The back wall's inner face, and the height where every wall ends.
const BACK_Z=-7.925,WALL_TOP=4.95;
// Every palette slot starts with the office's plain finish; a theme's `finish` overrides it per slot.
const FINISH={roughness:.78,metalness:0};
function rng(seed){let a=seed>>>0;return ()=>{a=a+0x6d2b79f5>>>0;let t=a;t=Math.imul(t^t>>>15,t|1);t^=t+Math.imul(t^t>>>7,t|61);return ((t^t>>>14)>>>0)/4294967296;};}
const seedOf=text=>[...String(text)].reduce((h,c)=>Math.imul(h^c.charCodeAt(0),16777619),2166136261);
const pick=(r,list)=>list[Math.floor(r()*list.length)%list.length];
function canvas(w,h){const c=document.createElement('canvas');c.width=w;c.height=h;return [c,c.getContext('2d')];}
function texture(c,{repeat=null,anisotropy=1}={}){const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;t.anisotropy=anisotropy;if(repeat){t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(repeat[0],repeat[1]);}return t;}

// Surface patterns, each drawn as a seamless tile of `size` metres (walls and floors carry UVs in metres; see worldUV).
// `x` is the canvas context, `px` pixels per metre, `r` the seeded random source.
const PATTERNS={
 // Boards along z, `plank` wide, two per tile length with staggered end joints, and a fine grain.
 planks(x,s,px,r){const size=px*s.size,w=s.plank*px,n=Math.round(s.size/s.plank),len=size/2;
  for(let i=0;i<n;i++){const offset=r()*size;for(let k=-2;k<3;k++){x.fillStyle=pick(r,s.colors);x.fillRect(i*w,offset+k*len,w,len);x.fillStyle=s.seam;x.fillRect(i*w,offset+k*len-1,w,2);}
   for(let g=0;g<6;g++){x.globalAlpha=.06;x.fillStyle=g%2?'#ffffff':'#000000';x.fillRect(i*w+r()*w,0,1+r()*2,size);}x.globalAlpha=1;x.fillStyle=s.seam;x.fillRect(i*w,0,Math.max(1.5,px*.012),size);}},
 // Deck boards along x with dark gaps between them.
 decking(x,s,px,r){const size=px*s.size,w=s.plank*px,n=Math.round(s.size/s.plank),len=size/2;
  for(let i=0;i<n;i++){const offset=r()*size;for(let k=-2;k<3;k++){x.fillStyle=pick(r,s.colors);x.fillRect(offset+k*len,i*w,len,w);x.fillStyle=s.seam;x.fillRect(offset+k*len-1,i*w,2,w);}
   for(let g=0;g<5;g++){x.globalAlpha=.08;x.fillStyle=g%2?'#ffffff':'#2a1a0e';x.fillRect(0,i*w+r()*w,size,1+r()*1.5);}x.globalAlpha=1;x.fillStyle=s.seam;x.fillRect(0,i*w,size,Math.max(2,w*.09));}},
 // Square tiles with a soft sheen and dark grout.
 tiles(x,s,px,r){const w=s.tile*px,n=Math.round(s.size/s.tile);for(let i=0;i<n;i++)for(let j=0;j<n;j++){x.fillStyle=pick(r,s.colors);x.fillRect(i*w,j*w,w,w);const g=x.createLinearGradient(i*w,j*w,i*w+w,j*w+w);g.addColorStop(0,'#ffffff12');g.addColorStop(.5,'#ffffff00');g.addColorStop(1,'#00000016');x.fillStyle=g;x.fillRect(i*w,j*w,w,w);x.strokeStyle=s.seam;x.lineWidth=3;x.strokeRect(i*w+1.5,j*w+1.5,w-3,w-3);}},
 // Mottled concrete with speckle and saw-cut joints every `joint` metres; blotches wrap around the tile's edges.
 concrete(x,s,px,r){const size=px*s.size;x.fillStyle=s.colors[0];x.fillRect(0,0,size,size);
  for(let i=0;i<700;i++){const cx=r()*size,cy=r()*size,rad=4+r()*40;x.globalAlpha=.05+r()*.12;x.fillStyle=pick(r,s.colors);for(const dx of [-size,0,size])for(const dy of [-size,0,size]){x.beginPath();x.arc(cx+dx,cy+dy,rad,0,Math.PI*2);x.fill();}}
  x.globalAlpha=.22;for(let i=0;i<2500;i++){x.fillStyle=r()<.5?'#ffffff':'#3d3c3a';x.fillRect(r()*size,r()*size,1.4,1.4);}x.globalAlpha=1;
  x.fillStyle=s.seam;const j=px*s.joint;for(let k=0;k<size;k+=j){x.fillRect(k,0,2.5,size);x.fillRect(0,k,size,2.5);}},
 // Chevron parquet: columns of short boards laid at 45 degrees, alternating direction column by column.
 chevron(x,s,px,r){const size=px*s.size,cols=4,cw=size/cols,period=size/16;x.fillStyle=s.seam;x.fillRect(0,0,size,size);
  for(let c=0;c<cols;c++){x.save();x.beginPath();x.rect(c*cw,0,cw,size);x.clip();const dir=c%2?1:-1;
   for(let k=-20;k<36;k++){const color=s.colors[((k%16)+16)%s.colors.length];const y0=k*period;x.fillStyle=color;x.beginPath();
    x.moveTo(c*cw,y0);x.lineTo(c*cw+cw,y0+dir*cw);x.lineTo(c*cw+cw,y0+dir*cw+period-2);x.lineTo(c*cw,y0+period-2);x.closePath();x.fill();}
   x.restore();x.fillStyle=s.seam;x.fillRect(c*cw,0,2,size);}},
 // Vertical acoustic panels with a groove between them.
 panels(x,s,px,r){const size=px*s.size,w=px*s.panel;for(let i=0;i*w<size;i++){x.fillStyle=pick(r,s.colors);x.fillRect(i*w,0,w,size);x.fillStyle=s.seam;x.fillRect(i*w,0,3,size);x.fillStyle='#ffffff08';x.fillRect(i*w+3,0,w*.4,size);}},
 // Running-bond brick in a `brick` [length, height] module, with mortar and a little colour per brick.
 brick(x,s,px,r){const size=px*s.size,bw=s.brick[0]*px,bh=s.brick[1]*px,m=Math.max(2,bh*.12);x.fillStyle=s.seam;x.fillRect(0,0,size,size);
  for(let row=0;row*bh<size;row++){const off=row%2?bw/2:0;for(let col=-1;col*bw<size;col++){const bx=col*bw+off+m/2,by=row*bh+m/2;x.fillStyle=pick(r,s.colors);x.fillRect(bx,by,bw-m,bh-m);x.globalAlpha=.12;x.fillStyle=r()<.5?'#000000':'#ffffff';x.fillRect(bx,by,(bw-m)*r(),(bh-m)*.4);x.globalAlpha=1;}}},
 // A diamond lattice of white laths over the wall, with a few leaves caught in it.
 trellis(x,s,px,r){const size=px*s.size;x.fillStyle=s.colors[0];x.fillRect(0,0,size,size);x.strokeStyle=s.lattice;x.lineWidth=size*.035;
  for(let k=-2;k<=2;k++){x.beginPath();x.moveTo(k*size/2,0);x.lineTo(k*size/2+size,size);x.stroke();x.beginPath();x.moveTo(k*size/2+size,0);x.lineTo(k*size/2,size);x.stroke();}
  for(let i=0;i<14;i++){const cx=size*.1+r()*size*.8,cy=size*.1+r()*size*.8;x.fillStyle=pick(r,s.leaves);x.beginPath();x.ellipse(cx,cy,size*.035,size*.018,r()*Math.PI,0,Math.PI*2);x.fill();}},
};
const surfaceCache=new Map();
// The theme's texture for a surface ('floor' or 'wall'), or null where the theme keeps a plain colour.
export function surfaceTexture(name,surface,anisotropy=1){
 name=themeName(name);const spec=ROOM_THEMES[name].surfaces?.[surface];if(!spec)return null;
 const key=name+':'+surface;if(surfaceCache.has(key))return surfaceCache.get(key);
 const px=512/spec.size,[c,x]=canvas(512,512);PATTERNS[spec.pattern](x,spec,px,rng(seedOf(key)));
 const t=texture(c,{repeat:[1/spec.size,1/spec.size],anisotropy});surfaceCache.set(key,t);return t;
}
// The colour a theme gives a palette slot; desk chairs (`chair0`…, `chairBack0`…) cycle through the theme's chair colours.
export function slotColor(name,slot){
 const p=ROOM_THEMES[themeName(name)].palette,chair=slot.match(/^chair(Back)?(\d)$/);
 if(!chair)return p[slot];
 const seats=[].concat(p.chair),backs=[].concat(p.chairBack||seats.map(c=>'#'+new THREE.Color(c).offsetHSL(0,0,.05).getHexString())),i=Number(chair[2]);
 return chair[1]?backs[i%backs.length]:seats[i%seats.length];
}
// The room's shared materials that a theme paints, by slot.
export const PALETTE_SLOTS=['wall','floor','base','trim','wood','metal','board','bezel','sofa','sofaBack','cushion','cream',...[0,1,2,3,4].flatMap(i=>['chair'+i,'chairBack'+i])];
// Paints one of the room's shared materials for a theme: colour, finish and, for walls and floors, the pattern.
export function paintMaterial(m,slot,name,anisotropy=1){
 const theme=ROOM_THEMES[themeName(name)],finish={...FINISH,...theme.finish?.[slot]};
 const map=slot==='wall'||slot==='floor'?surfaceTexture(name,slot,anisotropy):undefined;
 if(map!==undefined&&m.map!==map){if(!m.map!==!map)m.needsUpdate=true;m.map=map;}
 m.color.set(m.map?'#ffffff':slotColor(name,slot));m.roughness=finish.roughness;m.metalness=finish.metalness;
}
// UVs in metres on a box, so a repeating pattern keeps its scale on walls and floors of any size.
export function worldUV(geometry){
 const p=geometry.parameters,uv=geometry.attributes.uv;if(geometry.type!=='BoxGeometry'||!uv||geometry.userData.worldUV)return;
 const faces=[[p.depth,p.height],[p.depth,p.height],[p.width,p.depth],[p.width,p.depth],[p.width,p.height],[p.width,p.height]];
 for(let f=0;f<6;f++)for(let v=0;v<4;v++){const i=f*4+v;uv.setXY(i,uv.getX(i)*faces[f][0],uv.getY(i)*faces[f][1]);}
 uv.needsUpdate=true;geometry.userData.worldUV=true;
}

// Pictures for frames, posters, rugs and the city outside, drawn once and shared.
const ART={
 botanical(x,w,h){x.fillStyle='#f3eee0';x.fillRect(0,0,w,h);x.strokeStyle='#d8cfb8';x.lineWidth=6;x.strokeRect(18,18,w-36,h-36);x.strokeStyle='#55705a';x.lineWidth=5;x.beginPath();x.moveTo(w/2,h*.88);x.quadraticCurveTo(w*.46,h*.5,w*.54,h*.14);x.stroke();
  for(let i=0;i<7;i++){const y=h*(.82-i*.095),side=i%2?1:-1;x.fillStyle=i%3?'#7d9a72':'#9db08a';x.beginPath();x.ellipse(w/2+side*w*.13,y,w*.13,h*.035,side*-.5,0,Math.PI*2);x.fill();}
  x.fillStyle='#c98f6b';x.beginPath();x.arc(w*.54,h*.13,w*.05,0,Math.PI*2);x.fill();},
 sun(x,w,h){x.fillStyle='#efe6d8';x.fillRect(0,0,w,h);x.fillStyle='#b5452a';x.fillRect(24,24,w-48,h*.62);x.fillStyle='#f0c36a';x.beginPath();x.arc(w/2,h*.44,w*.24,0,Math.PI*2);x.fill();
  for(let i=0;i<4;i++){x.fillStyle=i%2?'#2d3b52':'#b5452a';x.fillRect(24,h*.62+24+i*h*.07,w-48,h*.045);}x.fillStyle='#2d3b52';x.fillRect(24,h-70,w*.45,10);},
 stripes(x,w,h){x.fillStyle='#e9dfcc';x.fillRect(0,0,w,h);x.save();x.beginPath();x.rect(22,22,w-44,h-44);x.clip();const colors=['#2d3b52','#c9963e','#b5452a','#e9dfcc'];
  for(let i=-8;i<16;i++){x.fillStyle=colors[(i+16)%4];x.beginPath();x.moveTo(i*w*.16,h);x.lineTo(i*w*.16+w*.16,h);x.lineTo(i*w*.16+w*.16+h*.8,0);x.lineTo(i*w*.16+h*.8,0);x.fill();}x.restore();},
 stripesRug(x,w,h,r,colors){x.fillStyle=colors[0];x.fillRect(0,0,w,h);const bands=9;for(let i=0;i<bands;i++){x.fillStyle=colors[1+i%(colors.length-1)];x.fillRect(w*.06+i*(w*.88/bands),h*.1,w*.88/bands*.55,h*.8);}x.strokeStyle=colors[1];x.lineWidth=10;x.strokeRect(w*.03,h*.05,w*.94,h*.9);},
 persian(x,w,h,r,colors){x.fillStyle=colors[0];x.fillRect(0,0,w,h);x.strokeStyle=colors[1];x.lineWidth=14;x.strokeRect(20,20,w-40,h-40);x.fillStyle=colors[2];x.fillRect(48,48,w-96,h-96);x.strokeStyle=colors[1];x.lineWidth=6;x.strokeRect(64,64,w-128,h-128);
  for(const [rx,ry,c] of [[.22,.26,0],[.12,.15,1],[.05,.06,3]]){x.fillStyle=colors[c];x.beginPath();x.ellipse(w/2,h/2,w*rx,h*ry,0,0,Math.PI*2);x.fill();}
  for(let i=0;i<4;i++){x.fillStyle=colors[1];x.beginPath();x.arc(i%2?w-120:120,i<2?120:h-120,30,0,Math.PI*2);x.fill();}x.globalAlpha=.08;for(let i=0;i<1600;i++){x.fillStyle=r()<.5?'#000':'#fff';x.fillRect(r()*w,r()*h,2,2);}x.globalAlpha=1;},
 city(x,w,h,r,spec){const g=x.createLinearGradient(0,0,0,h);g.addColorStop(0,spec.sky[0]);g.addColorStop(1,spec.sky[1]);x.fillStyle=g;x.fillRect(0,0,w,h);for(let i=0;i<70;i++){x.fillStyle=r()<.5?'#ffffff55':'#ffffff99';x.fillRect(r()*w,r()*h*.4,1.5,1.5);}
  for(const [lit,shade] of [[false,'#141c38'],[true,'#0a0f22']])for(let bx=-20;bx<w;){const bw=40+r()*90,bh=h*(lit?.25+r()*.45:.35+r()*.4);x.fillStyle=shade;x.fillRect(bx,h-bh,bw,bh);
   if(lit){for(let wy=h-bh+12;wy<h-8;wy+=16)for(let wx=bx+8;wx<bx+bw-8;wx+=14)if(r()<.38){x.fillStyle=pick(r,spec.lights);x.globalAlpha=.55+r()*.45;x.fillRect(wx,wy,7,9);x.globalAlpha=1;}if(r()<.25){x.fillStyle='#ff4040';x.fillRect(bx+bw/2-2,h-bh-5,4,4);}}
   bx+=bw+(lit?2+r()*10:r()*30);}},
 crate(x,w,h){x.fillStyle='#b48a5a';x.fillRect(0,0,w,h);for(let i=0;i<5;i++){x.fillStyle=i%2?'#a97f50':'#bc9363';x.fillRect(0,i*h/5,w,h/5-3);}x.fillStyle='#7d5a36';x.fillRect(0,0,w,18);x.fillRect(0,h-18,w,18);x.fillRect(0,0,18,h);x.fillRect(w-18,0,18,h);x.save();x.translate(w/2,h/2);x.rotate(-Math.PI/4);x.fillRect(-w*.7,-9,w*1.4,18);x.restore();},
 pegboard(x,w,h){x.fillStyle='#a8865f';x.fillRect(0,0,w,h);x.fillStyle='#5b4430';for(let i=12;i<w;i+=22)for(let j=12;j<h;j+=22){x.beginPath();x.arc(i,j,3,0,Math.PI*2);x.fill();}},
 // A dartboard face: twenty segments, the double and treble rings in red and green, the bull.
 dartboard(x,w,h){const c=w/2,R=w/2-2,ring=(r0,r1,colors)=>{for(let i=0;i<20;i++){const a=(i-.5)*Math.PI/10-Math.PI/2;x.fillStyle=colors[i%2];x.beginPath();x.arc(c,c,r1,a,a+Math.PI/10);x.arc(c,c,r0,a+Math.PI/10,a,true);x.closePath();x.fill();}};
  x.fillStyle='#151515';x.fillRect(0,0,w,h);ring(0,R*.8,['#1c1c1c','#efe2c2']);ring(R*.74,R*.8,['#c8312b','#2f7d43']);ring(R*.44,R*.5,['#c8312b','#2f7d43']);
  x.fillStyle='#2f7d43';x.beginPath();x.arc(c,c,R*.08,0,Math.PI*2);x.fill();x.fillStyle='#c8312b';x.beginPath();x.arc(c,c,R*.035,0,Math.PI*2);x.fill();
  x.strokeStyle='#b9b4a8';x.lineWidth=1.2;for(const r of [R*.8,R*.74,R*.5,R*.44])x.beginPath(),x.arc(c,c,r,0,Math.PI*2),x.stroke();},
 hazard(x,w,h){x.clearRect(0,0,w,h);x.save();x.beginPath();x.rect(0,0,w,h);x.rect(w*.14,h*.12,w*.72,h*.76);x.clip('evenodd');x.fillStyle='#1d1d1d';x.fillRect(0,0,w,h);x.fillStyle='#e8b93a';for(let i=-h;i<w+h;i+=48){x.beginPath();x.moveTo(i,0);x.lineTo(i+24,0);x.lineTo(i+24-h,h);x.lineTo(i-h,h);x.fill();}x.restore();},
};
const artCache=new Map();
function art(kind,w,h,{seed=kind,data=null,anisotropy=1}={}){const key=[kind,w,h,seed].join(':');if(artCache.has(key))return artCache.get(key);const [c,x]=canvas(w,h);ART[kind](x,w,h,rng(seedOf(key)),data);const t=texture(c,{anisotropy});artCache.set(key,t);return t;}

// Parts are merged by material: every part keeps its own transform, and each material becomes one mesh.
function mergeParts(list){
 const parts=list.map(([g,m])=>{const n=g.index?g.toNonIndexed():g;if(n!==g)g.dispose();n.applyMatrix4(m);return n;});
 let count=0;for(const n of parts)count+=n.attributes.position.count;
 const pos=new Float32Array(count*3),nor=new Float32Array(count*3),uv=new Float32Array(count*2);let o=0;
 for(const n of parts){pos.set(n.attributes.position.array,o*3);nor.set(n.attributes.normal.array,o*3);if(n.attributes.uv)uv.set(n.attributes.uv.array,o*2);o+=n.attributes.position.count;n.dispose();}
 const out=new THREE.BufferGeometry();out.setAttribute('position',new THREE.BufferAttribute(pos,3));out.setAttribute('normal',new THREE.BufferAttribute(nor,3));out.setAttribute('uv',new THREE.BufferAttribute(uv,2));out.computeBoundingBox();out.computeBoundingSphere();return out;
}
const euler=new THREE.Euler(),quat=new THREE.Quaternion();
function transform(x,y,z,{rx=0,ry=0,rz=0,sx=1,sy=1,sz=1,order='XYZ'}={}){euler.set(rx,ry,rz,order);quat.setFromEuler(euler);return new THREE.Matrix4().compose(new THREE.Vector3(x,y,z),quat,new THREE.Vector3(sx,sy,sz));}
const POTS={cream:'#e1d4b9',terracotta:'#c4673f',white:'#f2f1ec',black:'#232529',concrete:'#9d9a94',rust:'#9c4a32'};
const LEAVES={bush:['#63866a','#819a72'],tall:['#4f7a4a','#69924f'],fern:['#5f9150','#78a85c'],snake:['#3f6b45','#7d9a4a'],cactus:['#5f8f55','#6f9d5f'],palm:['#5c8f4c','#79a85a'],succulent:['#7fa98a','#9cc0a0']};

// The decor of theme `name`: {group, leftWall, game, props, dispose}; `game` is null for a theme without one. `stations`
// are the desks' [x, z]: desk props go on them.
export function buildDecor(name,{stations=[],anisotropy=1}={}){
 name=themeName(name);const theme=ROOM_THEMES[name],P=theme.palette;
 const group=new THREE.Group(),leftWall=new THREE.Group(),game=new THREE.Group();group.name='theme-decor';leftWall.name='theme-decor-left-wall';game.name='theme-game';group.add(leftWall);group.userData={theme:name,decor:true};
 const materials=new Map(),batches=new Map(),props=[];let prop=null,layer='room';
 // A material for a spec, shared by every part that asks for the same one.
 const M=spec=>{const key=JSON.stringify(spec,(k,v)=>v?.isTexture?v.uuid:v);if(!materials.has(key)){const {basic,shadow,...rest}=spec;
  const m=basic?new THREE.MeshBasicMaterial(rest):new THREE.MeshStandardMaterial({roughness:.78,...rest});m.userData.castShadow=shadow!==false&&!basic&&!rest.transparent;materials.set(key,m);}return materials.get(key);};
 const solid=(color,o={})=>M({color,...o}),glow=(color,emissive,emissiveIntensity,o={})=>M({color,emissive,emissiveIntensity,shadow:false,...o});
 const add=(geometry,material,matrix)=>{const key=layer+'|'+material.uuid;if(!batches.has(key))batches.set(key,{material,layer,parts:[]});batches.get(key).parts.push([geometry,matrix]);
  if(prop){geometry.computeBoundingBox();prop.box.union(geometry.boundingBox.clone().applyMatrix4(matrix));}};
 // A prop: its parts, and its footprint recorded under `kind` (flat props lie on the floor and can be walked over).
 // A game's parts (`game: true`) are merged apart from the rest, into `game`.
 const begin=(kind,fn,{flat=false,wall=false,game:played=false}={})=>{const saved=layer;layer=played?'game':wall?'left':'room';if(played){game.userData.game={kind};(wall?leftWall:group).add(game);}prop={box:new THREE.Box3()};fn();props.push({kind,flat,wall,min:prop.box.min.toArray(),max:prop.box.max.toArray()});prop=null;layer=saved;};
 const box=(w,h,d,x,y,z,m,o)=>add(new THREE.BoxGeometry(w,h,d),m,transform(x,y,z,o));
 const cyl=(rb,h,x,y,z,m,{rt=rb,seg=16,open=false,...o}={})=>add(new THREE.CylinderGeometry(rt,rb,h,seg,1,open),m,transform(x,y,z,o));
 const ball=(r,x,y,z,m,{seg=12,...o}={})=>add(new THREE.SphereGeometry(r,seg,Math.max(6,Math.round(seg*2/3))),m,transform(x,y,z,o));
 const plane=(w,h,x,y,z,m,{uv=null,...o}={})=>{const g=new THREE.PlaneGeometry(w,h);if(uv){const a=g.attributes.uv;for(let i=0;i<a.count;i++)a.setXY(i,uv[0]+a.getX(i)*(uv[2]-uv[0]),uv[1]+a.getY(i)*(uv[3]-uv[1]));}add(g,m,transform(x,y,z,o));};
 const ring=(r,tube,x,y,z,m,{arc=Math.PI*2,...o}={})=>add(new THREE.TorusGeometry(r,tube,6,24,arc),m,transform(x,y,z,o));

 // A potted plant at floor (or desk) height: a pot and foliage of one of several shapes, scaled by `scale`.
 function plant({type='bush',at,scale:s=1,pot='cream',leaves,y=0}){
  const [px,pz]=at,potM=solid(POTS[pot]||pot,{roughness:.7}),L=(leaves||LEAVES[type]).map(c=>solid(c,{roughness:.75}));
  const P3=(x,yy,z)=>[px+x*s,y+yy*s,pz+z*s];
  const B=(r,x,yy,z,m,o={})=>ball(r*s,...P3(x,yy,z),m,o),C=(rb,h,x,yy,z,m,{rt=rb,...o}={})=>cyl(rb*s,h*s,...P3(x,yy,z),m,{rt:rt*s,...o});
  if(pot==='concrete')box(.62*s,.5*s,.62*s,...P3(0,.25,0),potM);else if(pot==='terracotta'){C(.27,.48,0,.24,0,potM,{rt:.34});C(.37,.08,0,.5,0,potM);}else C(.31,.52,0,.26,0,potM,{rt:.38});
  C(.3,.02,0,.5,0,solid('#4a3b2c'));
  if(type==='bush')for(let i=0;i<7;i++){const a=i*Math.PI*2/7;B(.25,Math.cos(a)*.22,.85+(i%3)*.14,Math.sin(a)*.22,L[i%2],{sx:.7,sy:2,sz:.55,rz:Math.cos(a)*.45});}
  else if(type==='tall'){C(.035,1.5,0,1.2,0,solid('#6b5a44'));for(let i=0;i<11;i++){const a=i*2.4,r=.2+(i%3)*.05;B(.2,Math.cos(a)*r,1.05+i*.09,Math.sin(a)*r,L[i%2],{sy:1.3,sz:.35,ry:Math.PI/2-a,rx:.5,order:'YXZ'});}}
  else if(type==='fern')for(let i=0;i<12;i++){const a=i*Math.PI*2/12+(i%2)*.2,tilt=.45+(i%3)*.18,len=.62;B(1,Math.cos(a)*Math.cos(tilt)*len*.5,.58+Math.sin(tilt)*len*.5,Math.sin(a)*Math.cos(tilt)*len*.5,L[i%2],{sx:.13,sy:.035,sz:len*.5,ry:Math.PI/2-a,rx:-tilt,order:'YXZ'});}
  else if(type==='snake')for(let i=0;i<8;i++){const a=i*Math.PI*2/8+i*.3,r=.06+(i%3)*.04,h=.55+(i%4)*.09;B(1,Math.cos(a)*r,.5+h,Math.sin(a)*r,L[i%2],{sx:.07,sy:h,sz:.022,ry:-a,rz:Math.cos(a)*.12,rx:Math.sin(a)*.12});}
  else if(type==='cactus'){C(.15,1.05,0,1.02,0,L[0],{seg:10});B(.15,0,1.55,0,L[0],{seg:10});for(const [side,h] of [[1,1.05],[-1,1.25]]){C(.085,.22,side*.2,h-.2,0,L[1],{rz:Math.PI/2,seg:8});C(.085,.34,side*.3,h-.04,0,L[1],{seg:8});B(.085,side*.3,h+.13,0,L[1],{seg:8});}B(.05,0,1.72,0,solid('#e86f8a'),{seg:8});}
  else if(type==='palm'){for(let i=0;i<4;i++)C(.09-i*.012,.55,i*.03,.78+i*.5,0,solid(i%2?'#7c6247':'#8d7254'),{rt:.08-i*.012,seg:10});for(let i=0;i<9;i++){const a=i*Math.PI*2/9,tilt=-.15-(i%3)*.12,len=1.05;B(1,.12+Math.cos(a)*len*.45,2.55+Math.sin(tilt)*len*.45,Math.sin(a)*len*.45,L[i%2],{sx:.16,sy:.03,sz:len*.5,ry:Math.PI/2-a,rx:-tilt,order:'YXZ'});}}
  else if(type==='succulent')for(let i=0;i<9;i++){const a=i*2.4,r=i?.09:0;B(.06,Math.cos(a)*r,i?.62:.67,Math.sin(a)*r,L[i%2],{sx:.75,sy:1.4,sz:.75,ry:-a,rz:i?.7:0});}
 }

 // The back wall's windows, one style per theme, beside the board (it takes x -6.4..7).
 const W=theme.window;
 begin('window',()=>{
  const frame=solid(W.frame,{roughness:.55,metalness:['factory','arched'].includes(W.style)?.5:0}),Z=BACK_Z+.06;
  const pane=W.style==='city'?M({basic:true,map:art('city',1024,512,{seed:name,data:W}),shadow:false}):glow(W.glass,W.glow,{wide:.6,glasshouse:.5}[W.style]??.32);
  const grid=(cx,cy,w,h,cols,rows,t=.05)=>{for(const y of [cy+h/2,cy-h/2])box(w+t,t*1.4,.1,cx,y,Z,frame);for(let i=0;i<=cols;i++)box(t,h,.1,cx-w/2+i*w/cols,cy,Z,frame);for(let j=1;j<rows;j++)box(w,t*.8,.09,cx,cy-h/2+j*h/rows,Z,frame);};
  if(W.style==='tall')for(const x of [-9.5,9.5]){box(2.2,3.6,.08,x,2.65,-7.87,pane);for(const dx of [-1.1,0,1.1])box(.055,3.7,.12,x+dx,2.65,-7.79,frame);box(2.3,.06,.12,x,2.65,-7.79,frame);}
  else if(W.style==='wide')for(const [x,w] of [[-8.95,3.7],[9.2,3.3]]){box(w,3.9,.06,x,2.65,-7.89,pane);grid(x,2.65,w,3.9,3,1,.07);box(w,.07,.1,x,3.35,Z,frame);box(w+.2,.06,.26,x,.68,BACK_Z+.13,frame);}
  else if(W.style==='city')for(const [x,w,u] of [[-9.15,3.2,[0,0,.52,1]],[9.25,3,[.48,0,1,1]]]){plane(w,3.4,x,2.7,BACK_Z+.02,pane,{uv:u});grid(x,2.7,w,3.4,2,1,.06);box(w+.18,.06,.24,x,.98,BACK_Z+.12,frame);}
  else if(W.style==='factory')for(const [x,y,w,h,c,r] of [[9.45,3.3,2.9,2.6,4,3],[-8.85,3.98,3.6,1.24,5,2]]){box(w,h,.05,x,y,-7.895,pane);grid(x,y,w,h,c,r,.05);}
  else if(W.style==='glasshouse')for(const [x,w,c] of [[-8.78,4.45,5],[9.08,3.85,4]]){box(w,4.55,.05,x,2.575,-7.895,pane);grid(x,2.575,w,4.55,c,4,.06);}
  else if(W.style==='arched')for(const x of [-9,9.35]){const r=1.25,y0=3.65,bottom=.8,shape=new THREE.Shape();shape.moveTo(-r,bottom-y0);shape.lineTo(r,bottom-y0);shape.lineTo(r,0);shape.absarc(0,0,r,0,Math.PI,false);shape.lineTo(-r,bottom-y0);
   add(new THREE.ShapeGeometry(shape,16),pane,transform(x,y0,-7.89));ring(r,.05,x,y0,Z,frame,{arc:Math.PI});for(const dx of [-r,r])box(.1,y0-bottom,.1,x+dx,(y0+bottom)/2,Z,frame);box(2*r+.1,.08,.1,x,bottom,Z,frame);
   box(.06,y0+r-bottom,.08,x,(y0+r+bottom)/2,Z,frame);for(const y of [1.75,2.7,y0])box(2*r,.05,.08,x,y,Z,frame);for(const a of [Math.PI/4,3*Math.PI/4])box(.05,r,.08,x+Math.cos(a)*r/2,y0+Math.sin(a)*r/2,Z,frame,{rz:a-Math.PI/2});box(2*r+.3,.07,.28,x,bottom-.04,BACK_Z+.14,frame);}
 });

 for(const d of theme.decor){
  if(d.kind==='slats')begin('slats',()=>{const m=solid(P.trim);for(let x=d.from;x<d.to;x+=.2)box(.07,4.6,.15,x,2.4,-7.8,m);});
  else if(d.kind==='rug')begin('rug',()=>{const [x,z]=d.at,[w,depth]=d.size,flat={shadow:false};
   if(d.shape==='round'){const r=w/2,sz=depth/w;cyl(r,.015,x,.06,z,solid(d.colors[0],flat),{seg:40,sz});if(d.colors[1]){cyl(r*.84,.015,x,.064,z,solid(d.colors[1],flat),{seg:40,sz});cyl(r*.76,.015,x,.068,z,solid(d.colors[0],flat),{seg:40,sz});}}
   else box(w,.014,depth,x,.061,z,M({color:'#ffffff',map:art(d.pattern==='persian'?'persian':'stripesRug',1024,720,{seed:name,data:d.colors,anisotropy}),shadow:false,roughness:.95}));},{flat:true});
  else if(d.kind==='plant')begin('plant',()=>plant(d));
  else if(d.kind==='desk-plant')for(const [x,z] of stations)begin('desk-plant',()=>plant({type:d.type,at:[x+1.05,z-.3],scale:d.type==='bush'?.32:.42,pot:d.pot,y:1.015}));
  else if(d.kind==='desk-lamp'){const body=solid(d.color,{roughness:.45,metalness:.4}),bulb=d.glow?glow('#fff1d8','#ffb15c',2.4):solid('#d9d2c0'),inner=d.glow?glow('#ffe2b0','#ffc070',1.4,{side:THREE.DoubleSide}):body;
   for(const [x,z] of stations)begin('desk-lamp',()=>{const lx=x+1.05,lz=z-.3;cyl(.09,.025,lx,1.03,lz,body);box(.025,.4,.025,lx-.05,1.22,lz,body,{rz:.25});box(.025,.34,.025,lx-.22,1.48,lz,body,{rz:-1});cyl(.1,.13,lx-.37,1.47,lz,body,{rt:.03,rz:-.5,open:true});ball(.045,lx-.38,1.43,lz,bulb,{seg:8});cyl(.095,.005,lx-.38,1.415,lz,inner,{rz:-.5});});}
  else if(d.kind==='print'||d.kind==='poster')begin(d.kind,()=>{const [x,y]=d.at,[w,h]=d.size,picture=M({color:'#ffffff',map:art(d.art,512,Math.round(512*h/w),{seed:name}),roughness:.9});
   if(d.kind==='print')box(w+.08,h+.08,.04,x,y,BACK_Z+.02,solid(P.wood,{roughness:.6}));else box(w+.03,h+.03,.02,x,y,BACK_Z+.01,solid('#1c1c1c'));plane(w,h,x,y,BACK_Z+(d.kind==='print'?.045:.025),picture);});
  else if(d.kind==='neon'){const core=c=>M({basic:true,color:c,shadow:false}),halo=c=>M({basic:true,color:c,transparent:true,opacity:.28,blending:THREE.AdditiveBlending,depthWrite:false,shadow:false});
   // Around the shared board's frame, then around each of the left wall's boards (those hide with the wall).
   begin('neon',()=>{for(const [m,t] of [[core(d.board),.035],[halo(d.board),.12]]){box(13.6,t,t,.3,4.7,-7.62,m);box(13.6,t,t,.3,.9,-7.4,m);for(const x of [-6.36,6.96])box(t,3.72,t,x,2.72,-7.64,m);}});
   begin('neon',()=>{for(const [kind,s] of Object.entries(SECTIONS)){const b=BOARDS[kind];for(const [m,t] of [[core(d.wall),.035],[halo(d.wall),.12]]){box(t,t,b.length+.22,WALL_X+.08,b.top+.13,s.z,m);box(t,t,b.length+.22,WALL_X+.26,b.bottom-.03,s.z,m);for(const dz of [-1,1])box(t,b.top-b.bottom,t,WALL_X+.08,(b.top+b.bottom)/2,s.z+dz*(b.length/2+.09),m);}}},{wall:true});}
  else if(d.kind==='pendant')for(const [x,y,z] of d.at)begin('pendant',()=>{const cord=solid(d.style==='paper'?'#d8d2c4':'#1d1d1d',{roughness:.6}),top=WALL_TOP;cyl(.012,top-y,x,(top+y)/2,z,cord,{seg:6});cyl(.1,.04,x,top,z,cord);
   if(d.style==='paper'){ball(.42,x,y,z,glow('#fbf8f1','#fff1d8',.85),{sy:.88,seg:18});for(const dy of [-.18,0,.18])ring(Math.sqrt(.42*.42-(dy/.88)**2)+.004,.006,x,y+dy,z,solid('#e3dccb'),{rx:Math.PI/2});cyl(.07,.05,x,y+.38,z,solid('#e9e4d8'));}
   else if(d.style==='cage'){const metal=solid('#1b1d1f',{roughness:.45,metalness:.7});cyl(.24,.16,x,y+.34,z,metal,{rt:.07,seg:20});for(const [dy,r] of [[.25,.22],[.05,.22],[-.15,.2],[-.27,.1]])ring(r,.014,x,y+dy,z,metal,{rx:Math.PI/2});
    for(let i=0;i<6;i++){const a=i*Math.PI/3;box(.016,.5,.016,x+Math.cos(a)*.205,y,z+Math.sin(a)*.205,metal);}ball(.11,x,y,z,glow('#fff0d0','#ffb066',2.6),{sy:1.3});}
   else {cyl(.035,.09,x,y+.17,z,solid('#b08a4a',{roughness:.35,metalness:.7}));ball(.075,x,y,z,glow('#fff2d6','#ffbe7a',2.4),{sy:1.35});}});
  else if(d.kind==='floor-lamp')begin('floor-lamp',()=>{const [x,z]=d.at,metal=solid('#20232a',{roughness:.4,metalness:.6});
   if(d.style==='arc'){const r=.5,top=1.6;cyl(.22,.05,x,.025,z,solid('#1a1d24',{roughness:.35}));cyl(.025,top,x,top/2,z,metal,{seg:8});ring(r,.025,x-r,top,z,metal,{arc:Math.PI});cyl(.24,.2,x-2*r,top-.1,z,metal,{rt:.06,open:true});ball(.07,x-2*r,top-.18,z,glow('#fff4de',d.glow,2.4),{seg:10});cyl(.235,.005,x-2*r,top-.2,z,glow('#ffe7c4',d.glow,1.1,{side:THREE.DoubleSide}));}
   else {for(let i=0;i<3;i++){const a=i*Math.PI*2/3;box(.035,1.25,.035,x+Math.cos(a)*.22,.6,z+Math.sin(a)*.22,solid('#5a3b25',{roughness:.5}),{rz:Math.cos(a)*.18,rx:-Math.sin(a)*.18});}cyl(.022,.6,x,1.45,z,solid('#b08a4a',{roughness:.35,metalness:.7}),{seg:8});cyl(.3,.34,x,1.9,z,glow('#efe2c8',d.glow,.55,{side:THREE.DoubleSide}),{rt:.24,open:true,seg:20});ball(.06,x,1.86,z,glow('#fff4de',d.glow,2),{seg:8});}});
  else if(d.kind==='crates')begin('crates',()=>{const m=M({color:'#ffffff',map:art('crate',256,256),roughness:.85});for(const [dx,dz,y,s,ry] of d.stack)box(s,s,s,d.at[0]+dx,y+s/2,d.at[1]+dz,m,{ry});});
  else if(d.kind==='drum')begin('drum',()=>{const [x,z]=d.at,m=solid(P.accent,{roughness:.5,metalness:.4});cyl(.32,.92,x,.46,z,m,{seg:20});for(const y of [.3,.62])cyl(.335,.04,x,y,z,m,{seg:20});cyl(.3,.02,x,.93,z,solid('#2a2a2a',{roughness:.5,metalness:.5}),{seg:20});});
  else if(d.kind==='hazard')begin('hazard',()=>{const [x,z]=d.at,[w,depth]=d.size;plane(w,depth,x,.066,z,M({color:'#ffffff',map:art('hazard',256,384),alphaTest:.5,shadow:false}),{rx:-Math.PI/2});},{flat:true});
  else if(d.kind==='tool-wall')begin('tool-wall',()=>{const [x,y]=d.at,[w,h]=d.size,steel=solid('#3b3f44',{roughness:.4,metalness:.7}),grip=solid(P.accent,{roughness:.6}),yellow=solid(P.accent2||P.accent,{roughness:.6}),oak=solid('#3a2c1f'),Z=-7.86;
   box(w,h,.03,x,y,-7.905,M({color:'#ffffff',map:art('pegboard',512,256),roughness:.9}));for(const dy of [h/2,-h/2])box(w+.08,.06,.06,x,y+dy,-7.88,oak);
   for(let i=0;i<4;i++){const tx=x-w/2+.35+i*.2;box(.035,.42-i*.05,.02,tx,y+.3-i*.02,Z,steel);ring(.05,.014,tx,y+.53-i*.045,Z,steel);}
   box(.05,.5,.03,x-.35,y+.15,Z,grip);box(.22,.07,.05,x-.35,y+.42,Z,steel);box(.04,.55,.03,x-.05,y+.1,Z,solid('#6b4a2e'));box(.16,.09,.05,x-.05,y+.4,Z,steel);
   box(.6,.22,.012,x+.55,y+.25,Z,steel,{rz:.08});box(.14,.2,.03,x+.9,y+.3,Z,grip);
   for(let i=0;i<5;i++){const tx=x+.2+i*.12;box(.022,.2,.02,tx,y-.33,Z,steel);box(.045,.13,.04,tx,y-.18,Z,i%2?grip:yellow);}
   box(.9,.07,.05,x-.9,y-.45,Z,yellow);box(.05,.36,.03,x+1.35,y-.1,Z,steel,{rz:.25});box(.05,.36,.03,x+1.42,y-.1,Z,steel,{rz:-.25});
   box(w*.95,.04,.26,x,y-h/2-.18,-7.78,oak);for(let i=0;i<4;i++)cyl(.08,.18,x-w/2+.4+i*.32,y-h/2-.07,-7.78,i%2?grip:solid('#7f8a8f',{roughness:.5,metalness:.5}),{seg:12});});
  else if(d.kind==='beams'){const steel=d.style==='steel',m=solid(steel?'#1f2224':P.trim,steel?{roughness:.45,metalness:.65}:{roughness:.85});
   // On the walls' tops, with posts in the corners; nothing spans the open room, where it would hide the furniture.
   begin('beams',()=>{if(steel){box(22.6,.34,.06,0,WALL_TOP+.2,-8.05,m);for(const y of [WALL_TOP+.03,WALL_TOP+.37])box(22.6,.04,.24,0,y,-8.05,m);}else{box(22.7,.32,.36,0,WALL_TOP+.16,-7.95,m);for(const x of [-9.6,-4.8,0,4.8,9.6])box(.22,.26,1.35,x,5.42,-7.35,m);}});
   // The posts in the corners, each its own footprint.
   if(steel)for(const x of [-10.8,10.82])begin('beams',()=>{box(.24,5.32,.05,x,2.66,-7.82,m);for(const dx of [-.12,.12])box(.04,5.32,.26,x+dx,2.66,-7.82,m);});
   else for(const [x,z] of [[-10.8,-7.78],[10.8,-7.78],[-10.8,7.95]])begin('beams',()=>box(.3,WALL_TOP+.32,.3,x,(WALL_TOP+.32)/2,z,m));
   begin('beams',()=>{if(steel){box(.06,.34,16.4,WALL_X-.125,WALL_TOP+.2,0,m);for(const y of [WALL_TOP+.03,WALL_TOP+.37])box(.24,.04,16.4,WALL_X-.125,y,0,m);}else box(.36,.32,16.4,WALL_X-.1,WALL_TOP+.16,0,m);},{wall:true});}
  else if(d.kind==='canopy'){const glass=M({color:d.glass,transparent:true,opacity:.22,roughness:.1,metalness:.1,depthWrite:false,side:THREE.DoubleSide,shadow:false}),rib=solid(d.ribs,{roughness:.5});
   // Glass roofing that rises from the tops of the back and left walls toward the room, above every sightline to the boards.
   const back=Math.atan2(.88,1.3),left=Math.atan2(.83,1.25);
   begin('canopy',()=>{box(22.5,.03,1.57,0,5.41,-7.4,glass,{rx:-back});for(let x=-11;x<=11.05;x+=1.375)box(.06,.08,1.57,x,5.41,-7.4,rib,{rx:-back});box(22.5,.08,.08,0,5.85,-6.75,rib);});
   begin('canopy',()=>{box(1.5,.03,16.3,-10.42,5.38,0,glass,{rz:left});for(let z=-8;z<=8.05;z+=1.6)box(1.5,.08,.06,-10.42,5.38,z,rib,{rz:left});box(.08,.08,16.3,-9.8,5.8,0,rib);},{wall:true});}
  else if(d.kind==='vines')begin('vines',()=>{const L=d.colors.map(c=>solid(c,{roughness:.8}));for(const x of [-10.3,-8.6,-7,7.5,9,10.5])for(let i=0;i<7;i++)ball(.12,x+Math.sin(i*1.7)*.12,4.85-i*.2,-7.8,L[i%2],{sx:1.2,sy:.8,sz:.5,seg:8});
   for(const x of [-6.55,7.15])for(let i=0;i<10;i++)ball(.1,x+Math.sin(i*2.1)*.06,.9+i*.38,-7.72,L[(i+1)%2],{sy:.8,sz:.6,seg:8});});
  else if(d.kind==='planter')begin('planter',()=>{const [x,z]=d.at,[w,depth]=d.size,r=rng(seedOf(name+x)),L=['#5f8f4e','#77a65f'].map(c=>solid(c)),F=d.flowers.map(c=>solid(c,{roughness:.6}));box(w,.42,depth,x,.21,z,solid('#8a5a3a',{roughness:.8}));box(w-.08,.03,depth-.08,x,.42,z,solid('#4a3b2c'));
   for(let i=0;i<18;i++){const fx=x-w/2+.15+r()*(w-.3),fz=z-depth/2+.12+r()*(depth-.24);ball(.11,fx,.52+r()*.08,fz,pick(r,L),{sy:.8,seg:8});if(i%2)ball(.06,fx+.03,.66+r()*.06,fz,pick(r,F),{seg:8});}});
  else if(d.kind==='armchair')begin('armchair',()=>{const [x,z]=d.at,leather=solid(P.sofa,{roughness:.42}),dark=solid(P.sofaBack,{roughness:.45}),ry=-.55,o={ry};
   const at=(dx,y,dz)=>[x+dx*Math.cos(ry)+dz*Math.sin(ry),y,z-dx*Math.sin(ry)+dz*Math.cos(ry)];
   box(.9,.36,.85,...at(0,.34,0),leather,o);box(.18,.72,.85,...at(.4,.72,0),dark,o);for(const s of [-1,1])box(.86,.5,.16,...at(-.02,.56,s*.42),dark,o);box(.7,.12,.7,...at(-.06,.57,0),leather,o);for(const [dx,dz] of [[-.38,-.36],[-.38,.36],[.38,-.36],[.38,.36]])box(.06,.16,.06,...at(dx,.08,dz),solid('#2b2b2b'),o);});
  // The theme's game (GAMES in room-themes.js; static/off-time.js puts the players at it): a ping-pong table, a table
  // football with its eight rods, or a dartboard on the left wall with its throwing line on the floor.
  else if(d.kind==='ping-pong')begin('ping-pong',()=>{const {length:L,width:W,height:H}=GAMES['ping-pong'],[x,z]=d.at,ry=d.turn||0,o={ry},at=(dx,y,dz)=>[x+dx*Math.cos(ry)+dz*Math.sin(ry),y,z-dx*Math.sin(ry)+dz*Math.cos(ry)];
   const top=solid(d.top,{roughness:.5}),line=solid('#f4f2ea',{roughness:.6}),frame=solid(d.frame,{roughness:.45,metalness:.45});
   box(L,.05,W,...at(0,H-.025,0),top,o);for(const s of [-1,1]){box(L,.008,.03,...at(0,H+.004,s*(W/2-.015)),line,o);box(.03,.008,W,...at(s*(L/2-.015),H+.004,0),line,o);}box(L,.008,.014,...at(0,H+.004,0),line,o);
   box(.014,.15,W+.12,...at(0,H+.075,0),line,o);for(const s of [-1,1])box(.035,.19,.035,...at(0,H+.07,s*(W/2+.06)),frame,o);
   for(const sx of [-1,1]){for(const sz of [-1,1])box(.06,H-.05,.06,...at(sx*(L/2-.3),(H-.05)/2,sz*(W/2-.15)),frame,o);box(.05,.05,W-.3,...at(sx*(L/2-.3),.18,0),frame,o);}},{game:true});
  else if(d.kind==='table-football')begin('table-football',()=>{const {length:L,width:W,height:H}=GAMES['table-football'],[x,z]=d.at,ry=d.turn||0,o={ry},at=(dx,y,dz)=>[x+dx*Math.cos(ry)+dz*Math.sin(ry),y,z-dx*Math.sin(ry)+dz*Math.cos(ry)];
   const body=solid(d.body,{roughness:.5}),field=solid(d.field,{roughness:.85}),steel=solid('#c9ced3',{roughness:.3,metalness:.8}),grip=solid('#1d1d1f',{roughness:.6}),teams=d.teams.map(c=>solid(c,{roughness:.5}));
   box(L,.22,W,...at(0,H-.17,0),body,o);box(L-.06,.012,W-.06,...at(0,H-.054,0),field,o);for(const s of [-1,1]){box(L,.08,.035,...at(0,H-.02,s*(W/2-.0175)),body,o);box(.035,.08,W,...at(s*(L/2-.0175),H-.02,0),body,o);box(.04,.05,.22,...at(s*(L/2-.03),H-.03,0),grip,o);}
   for(const sx of [-1,1])for(const sz of [-1,1])box(.07,H-.28,.07,...at(sx*(L/2-.08),(H-.28)/2,sz*(W/2-.08)),body,o);
   // Rods from one goal to the other: keeper, defence, opposing attack, midfield, opposing midfield, attack, opposing
   // defence, opposing keeper; each team's handles are on its own side.
   [[0,1],[0,2],[1,3],[0,5],[1,5],[0,3],[1,2],[1,1]].forEach(([team,men],i)=>{const dx=-L/2+.13+i*(L-.26)/7,side=team?1:-1;box(.022,.022,W+.36,...at(dx,H+.01,side*.06),steel,o);box(.035,.035,.12,...at(dx,H+.01,side*(W/2+.2)),grip,o);
    for(let k=0;k<men;k++)box(.035,.12,.05,...at(dx,H-.02,men===1?0:-(W-.2)/2+k*(W-.2)/(men-1)),teams[team],o);});},{game:true});
  else if(d.kind==='dartboard'){const {radius:r,throw:distance}=GAMES.dartboard,[z,y]=d.at;
   begin('dartboard',()=>{box(.04,.62,.62,WALL_X+.03,y,z,solid(d.back,{roughness:.85}));cyl(r,.035,WALL_X+.068,y,z,M({color:'#ffffff',map:art('dartboard',256,256,{anisotropy}),roughness:.85}),{rz:-Math.PI/2,seg:32});ring(r,.008,WALL_X+.088,y,z,solid('#c9ced3',{roughness:.3,metalness:.7}),{ry:Math.PI/2});},{wall:true,game:true});
   begin('dartboard',()=>box(.05,.012,.7,WALL_X+.1+distance-.25,.066,z,solid(d.line,{roughness:.6,shadow:false})),{flat:true});}
  else throw Error(`Room theme ${name} lists an unknown decor kind: ${d.kind}`);
 }

 // One mesh per material and layer.
 for(const {material,layer:l,parts} of batches.values()){const mesh=new THREE.Mesh(mergeParts(parts),material);mesh.castShadow=material.userData.castShadow;mesh.receiveShadow=!material.transparent;mesh.userData.decor=true;mesh.name='decor';if(l==='game')mesh.userData.game=game.userData.game;(l==='game'?game:l==='left'?leftWall:group).add(mesh);}
 return {group,leftWall,game:game.parent?game:null,props,name,
  dispose(){group.parent?.remove(group);group.traverse(o=>{if(o.isMesh)o.geometry.dispose();});for(const m of materials.values())m.dispose();}};
}
