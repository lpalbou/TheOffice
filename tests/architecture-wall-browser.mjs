import {useDock} from './office-views.mjs';
// The left wall: one framed panel per architecture diagram (front end) and one framed print per visual of each selected
// design (back end), drawn from the office state only, each drawn once per source; a null architecture leaves its
// section empty. The fixture's designs come from the office itself (an approved design's frozen copy: its presentation
// page and two images; a proposal: four images and a page the office has drawn). Design prints are grouped by design
// under a caption with the design's title and status, approved first; a page shows the office's picture of it, else a
// snapshot from a sandboxed preview frame, else its first picture, else its text; a document its title and first
// lines. Only current designs hang (0310): the fixture's superseded first take and retired fog study do not. Every
// current print hangs, never "+N more": fourteen and twenty prints shrink into more rows and columns, their captions
// with them, on the board; beyond 75 (the floor size) the last place is a "Previous designs" print that opens the
// Designs list. Clicking a panel frames it and opens the diagram (title, agreement, a way to Mara's document) or the
// print's file full size (an image, a page in the sandboxed preview frame, a document rendered) with Previous/Next
// through its design's prints; the dock frames each section, the designs with the Designs list beside them: the
// current designs, then a folded Previous designs with each one's status, reason, date and author, and Restore, which
// puts it back on the wall through the office. Teammates with `consulting` walk to their section, face
// it, say so, and walk back when `until` passes; the server's own moves win. The room's heading and status card are
// hidden while a workstation screen is open and come back with the office. Screenshots go to $SCREENSHOTS (default
// test-results/).
import {fetchState} from './light-routes.mjs';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const shots=process.env.SCREENSHOTS||'test-results';fs.mkdirSync(shots,{recursive:true});
const sandbox=fs.readFileSync('static/app.js','utf8').match(/const PREVIEW_FRAME='sandbox="([^"]+)"/)?.[1];assert(sandbox,'PREVIEW_FRAME is missing from static/app.js');
const server=spawn('.venv/bin/python',['tests/serve_fixture.py','--wall'],{stdio:['ignore','pipe','inherit']});
let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString().trim())));server.once('exit',c=>reject(Error('Fixture exited '+c)))});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:900}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.__officeSpatialTest={}});
 // Each poll's state passes through `edit`, so a check can change what the server reports.
 let edit=null;
 let latest=null;
 await page.route('**/api/state*',async route=>{const response=await fetchState(route),state=await response.json();if(edit)edit(state);latest=state;await route.fulfill({response,json:state});});
 const polled=async(n=2)=>{for(let i=0;i<n;i++)await page.waitForResponse(r=>r.url().includes('/api/state'));};
 await page.goto(`http://127.0.0.1:${port}`);await page.locator('.agent-label:visible').first().waitFor();
 const wall=()=>page.evaluate(()=>{const w=window.__officeSpatialTest.wall;return {panels:w.panels.map(p=>({kind:p.kind,title:p.title,tag:p.tag.text,path:p.path,name:p.name,previous:!!p.previous,more:p.more,state:w.entryOf(p)?.state,error:w.entryOf(p)?.error,source:w.entryOf(p)?.source,drawnTitle:w.entryOf(p)?.title,onWall:!!p.mesh?.parent,z:p.center.z,y:p.center.y,width:p.width,height:p.height})),meshes:w.group.children.filter(o=>o.userData.wallPanel?.mesh===o).length,captions:w.captions.map(c=>({title:c.title,tag:c.tag,row:c.row,prints:c.prints,y:c.mesh.position.y,z:c.mesh.position.z,width:c.width,height:c.height,compact:c.compact})),marks:w.group.children.filter(o=>o.userData.mark).map(o=>o.userData.mark),renders:w.stats.renders}});
 await page.waitForFunction(()=>{const w=window.__officeSpatialTest.wall;return w?.panels.length===11&&w.panels.every(p=>['drawn','failed'].includes(w.entryOf(p)?.state))},null,{timeout:30000});

// One panel per diagram (front end of the wall) and one print per visual of each design (back end, approved first, each
 // design's prints newest first, as the office lists them); every picture drawn, and nothing drawn again on later polls.
 const first=await wall(),prints=first.panels.filter(p=>p.kind==='designs');
 assert.deepEqual(first.panels.filter(p=>p.kind==='architecture').map(p=>[p.title,p.tag]),[['Modules and data flow','AGREED'],['A turn, step by step','AGREED'],['Game states','AGREED']]);
 const [brand,moor]=latest.designs.filter(d=>d.status==='current'),copy=brand.presentation.split('/design/')[0];
 assert.deepEqual([brand.title,brand.approved,moor.title,moor.approved],['Brand palette and type',true,'Moor biome art',false],'the office lists the approved design first');
 // The office lists the designs off the wall too, with their status; none of their files hangs.
 const gone=latest.designs.filter(d=>d.status!=='current');
 assert.deepEqual(gone.map(d=>[d.title,d.status,d.status_by]),[['Fog study','retired','Theo'],['Moor biome, first take','superseded','Office']]);
 assert(!first.panels.some(p=>p.path==='design/sheets/fog-study.svg'),'a retired design does not hang');
 assert.deepEqual(prints.map(p=>[p.title,p.tag,p.path]),[...brand.files.map(f=>['Brand palette and type','APPROVED V2',f.path]),...moor.files.map(f=>['Moor biome art','PROPOSAL',f.path])],'one print per visual, grouped by design');
 assert.deepEqual(prints.map(p=>p.name),['presentation.html','palette.svg','hero.png','biome.html','fog.png','trees.svg','hills.svg','sky.png']);
 assert(prints.slice(0,3).every(p=>p.path.startsWith(copy+'/')),'the approved design shows its frozen copy');
 assert(first.panels.every(p=>p.state==='drawn'&&p.onWall),JSON.stringify(first.panels));assert.equal(first.meshes,11);
 // A page shows the office's picture of it when there is one (the proposal's page), else a snapshot taken in a sandboxed
 // preview frame (the approved presentation, on its copy's site); an image is drawn from its own file.
 assert.deepEqual(prints.map(p=>p.source),['snapshot',copy+'/design/palette.svg',copy+'/design/hero.png','render','assets/biome/fog.png','assets/biome/trees.svg','assets/biome/hills.svg','assets/biome/sky.png']);
 // Each group's run of prints in a row sits under one caption with the design's title and status, as wide as its prints.
 assert.deepEqual(first.captions.map(c=>[c.title,c.tag,c.row,c.prints.map(x=>x.split('/').pop())]),[['Brand palette and type','APPROVED V2',0,['presentation.html','palette.svg','hero.png']],['Moor biome art','PROPOSAL',0,['biome.html']],['Moor biome art','PROPOSAL',1,['fog.png','trees.svg','hills.svg','sky.png']]]);
 for(const c of first.captions){const own=prints.filter(p=>c.prints.includes(p.path)&&first.captions.find(o=>o.row===c.row&&o.prints.includes(p.path))===c),edges=own.flatMap(p=>[p.z+p.width/2,p.z-p.width/2]);
  assert(own.every(p=>c.y>p.y+p.height/2),`the caption of ${c.title} is above its prints`);assert(Math.abs(c.width-(Math.max(...edges)-Math.min(...edges)))<1e-6&&Math.abs(c.z-(Math.max(...edges)+Math.min(...edges))/2)<1e-6,`the caption of ${c.title} spans its prints`);}
 assert.equal(new Set(prints.map(p=>p.y.toFixed(3))).size,2,'eight prints hang in two rows');
 assert(first.panels.filter(p=>p.kind==='architecture').every(p=>p.z>.5)&&prints.every(p=>p.z<-.5),'architecture at the front end, designs at the back end');
 assert(first.panels.every(p=>p.y-p.height/2>1.75&&p.y+p.height/2<4.6),'panels hang on the boards');
 assert.deepEqual(first.marks.sort(),Array(6).fill('good'),'agreed diagrams and the approved design\'s prints carry a mark; the proposal does not');
 assert(!first.panels.some(p=>p.previous),'every print is on the board');
 assert.equal(await page.locator('#architecture-count').innerText(),'3');assert.equal(await page.locator('#designs-count').innerText(),'2');
 // A drawn panel shows its picture, not an empty sheet: the picture area of each texture has dark ink in it.
 const ink=await page.evaluate(()=>{const w=window.__officeSpatialTest.wall;return w.panels.map(p=>{const c=w.entryOf(p).texture.image,m=p.kind==='architecture'?72:30,d=c.getContext('2d').getImageData(m,m,c.width-2*m,c.height-(p.kind==='architecture'?400:170)).data;let dark=0;for(let i=0;i<d.length;i+=4*97)if(d[i]+d[i+1]+d[i+2]<450)dark++;return dark;})});
 assert(ink.every(n=>n>20),'every panel has its picture: '+ink);
 const meshes=()=>page.evaluate(()=>window.__officeSpatialTest.wall.group.children.map(o=>o.uuid).join());const hung=await meshes();
 await polled(3);assert.equal((await wall()).renders,first.renders,'polls must not redraw unchanged panels');assert.equal(await meshes(),hung,'polls must not rebuild unchanged panels');
 // Taking one design down leaves the other prints as they were drawn.
 edit=s=>{s.designs=s.designs.filter(d=>d.approved);};await page.waitForFunction(()=>window.__officeSpatialTest.wall.panels.length===6);
 assert.equal((await wall()).renders,first.renders,'only a changed print is drawn again');
 edit=null;await page.waitForFunction(()=>window.__officeSpatialTest.wall.panels.length===11);
 await page.waitForFunction(()=>window.__officeSpatialTest.wall.panels.every(p=>window.__officeSpatialTest.wall.entryOf(p)?.state==='drawn'));
 await page.screenshot({path:`${shots}/wall-default.png`});
 // From the default camera the prints stay pictures, not specks: each is at least 22 px wide on the screen.
 const sized=await page.evaluate(()=>{const T=window.__officeSpatialTest,{camera}=T.camera,r=document.querySelector('#canvas-host canvas').getBoundingClientRect();
  return T.wall.panels.filter(p=>p.kind==='designs').map(p=>{const a=T.activeRoom.localToWorld(p.center.clone().setZ(p.center.z+p.width/2)).project(camera),b=T.activeRoom.localToWorld(p.center.clone().setZ(p.center.z-p.width/2)).project(camera);return Math.hypot((a.x-b.x)/2*r.width,(a.y-b.y)/2*r.height);});});
 assert(sized.every(w=>w>=22),'design prints are legible from the default camera: '+sized.map(w=>w.toFixed(1)));

 // The office's architecture steps read in the room as accented notes with their task.
 edit=s=>{s.events.push({id:'architecture-step',kind:'architecture',agent:'Office',task_id:46,time:new Date().toISOString(),text:'Linus, Ada and Riley each read the architecture and answer once.'});};
 const note=page.locator('#room-chat .feed-item.architecture[data-event-id="architecture-step"]');await note.waitFor();
 assert.equal(await note.locator('.checkin-label').innerText(),'ARCHITECTURE · #46');assert.match(await note.locator('.room-message').innerText(),/each read the architecture/);assert.equal(await note.locator('.name').count(),0,'the office itself is not a teammate');
 edit=null;

 // A null architecture and no designs leave both sections empty: no panel, no stand-in, no dock count.
 edit=s=>{s.architecture=null;s.designs=[];};await polled(2);
 const empty=await wall();assert.equal(empty.panels.length,0);assert.equal(empty.meshes,0);assert.deepEqual(empty.marks,[]);
 assert.equal(await page.evaluate(()=>window.__officeSpatialTest.wall.group.children.length),0,'nothing hangs on an empty wall');
 assert(!(await page.locator('#architecture-count').isVisible())&&!(await page.locator('#designs-count').isVisible()));
 edit=null;await page.waitForFunction(()=>window.__officeSpatialTest.wall.panels.length===11);

 // The dock frames each section: the camera looks at the wall (from the room, toward -x) and every panel is in view.
 const view=()=>page.evaluate(()=>{const T=window.__officeSpatialTest,{camera,controls}=T.camera,t=T.activeRoom.worldToLocal(controls.target.clone()),c=T.activeRoom.worldToLocal(camera.position.clone());
  const r=document.querySelector('#canvas-host canvas').getBoundingClientRect(),panels=T.wall.panels.map(p=>{const v=T.activeRoom.localToWorld(p.center.clone()).project(camera);return {kind:p.kind,title:p.title,name:p.name,path:p.path,x:r.left+(v.x+1)/2*r.width,y:r.top+(1-v.y)/2*r.height,inView:Math.abs(v.x)<.95&&Math.abs(v.y)<.95&&v.z<1}});
  return {target:t.toArray(),camera:c.toArray(),panels};});
 for(const [button,kind,z] of [['#architecture-view','architecture',4.05],['#designs-view','designs',-4.05]]){
  await page.locator(button).click();await page.waitForTimeout(1300);const v=await view();
  // The designs section sits left of the Designs list beside it: the camera looks past its centre toward the list.
  assert((kind==='designs'?v.target[2]<z-.3&&v.target[2]>z-3:Math.abs(v.target[2]-z)<.3)&&v.target[0]<-10.5,`${kind} view targets its section: ${v.target}`);assert(v.camera[0]>v.target[0]+3,'the camera faces the wall from the room');
  assert(v.panels.filter(p=>p.kind===kind).every(p=>p.inView),`${kind} panels in view`);assert.equal(await page.locator(button).getAttribute('class'),'active');
  assert.equal(await page.locator('.scene-heading').isVisible(),false,'the heading does not cover the wall');
 }
 await useDock(page,'#architecture-view');await page.waitForTimeout(1300);await page.screenshot({path:`${shots}/wall-framed.png`});

 // Hovering a panel names it; clicking it frames it and opens the full diagram with its agreement status.
 const point=async title=>{const p=(await view()).panels.find(p=>p.title===title);assert(p.inView,title+' is in view');assert.equal(await page.evaluate(({x,y})=>document.elementFromPoint(x,y)?.tagName,p),'CANVAS',title+' is not covered');return p;};
 let p=await point('A turn, step by step');await page.mouse.move(p.x,p.y);
 await page.waitForFunction(()=>{const l=document.querySelector('.wall-label');return l&&!l.hidden&&l.textContent.includes('A turn, step by step')});
 p=await point('Modules and data flow');await page.mouse.click(p.x,p.y);
 // The first click only brings the print up close (no window); the second click on the framed print opens it full size.
 await page.waitForTimeout(1000);assert.equal(await page.locator('#modal').evaluate(el=>el.open),false,'one click frames the print without a window');
 assert.match(await page.locator('#view-help').innerText(),/Click the print again/);
 {const framed=await view(),panel=await page.evaluate(()=>window.__officeSpatialTest.wall.panels[0].center.toArray());assert(Math.abs(framed.target[2]-panel[2])<.05,'the first click framed the print');}
 p=await point('Modules and data flow');await page.mouse.click(p.x,p.y);
 await page.locator('#modal[open].wall-modal').waitFor();assert.equal(await page.locator('#modal-title').innerText(),'Modules and data flow');
 assert.equal(await page.locator('.wall-detail .wall-mark').innerText(),'Agreed by Linus, Ada and Riley');
 await page.locator('.wall-detail-diagram svg').waitFor();assert.match(await page.locator('.wall-detail-diagram svg').textContent(),/Rules engine/);
 const box=await page.locator('#modal').boundingBox();assert(box.width>1300&&box.height>800,'the diagram window fills the viewport: '+JSON.stringify(box));
 await page.waitForTimeout(900);const framed=await view(),panel=await page.evaluate(()=>window.__officeSpatialTest.wall.panels[0].center.toArray());
 assert(Math.abs(framed.target[2]-panel[2])<.05&&Math.hypot(framed.camera[0]-panel[0],framed.camera[1]-panel[1])<4.5,'the camera is framed on the panel');
 await page.screenshot({path:`${shots}/wall-diagram.png`});
 await page.locator('#wall-next').click();await page.waitForFunction(()=>document.getElementById('modal-title').textContent==='A turn, step by step');
 // The architecture changed after the reviewers agreed: the wall and the window say so.
 edit=s=>{s.architecture.changed_at=new Date(Date.now()+60000).toISOString();};await polled(2);
 await page.waitForFunction(()=>window.__officeSpatialTest.wall.panels[0]?.tag.text==='CHANGED SINCE AGREEMENT');assert.deepEqual((await wall()).marks.sort(),['good','good','good','warn','warn','warn']);
 await page.locator('#wall-prev').click();await page.waitForFunction(()=>document.getElementById('modal-title').textContent==='Modules and data flow');
 assert.equal(await page.locator('.wall-detail .wall-mark').innerText(),'Changed since agreement');
 edit=null;await polled(2);
 // The document opens in the file window on Mara's workstation.
 await page.locator('#wall-open-doc').click();await page.waitForFunction(()=>document.getElementById('screen-file')?.dataset.path==='docs/architecture.md');
 assert.equal(await page.locator('#workstation-session .ws-title h2').textContent(),'Mara’s workstation');assert.equal(await page.locator('#modal').evaluate(d=>d.open),false);
 await page.locator('#screen-file .md-diagram svg').first().waitFor({timeout:15000});
 assert.equal(await page.locator('.scene-heading').isVisible(),false,'the heading is hidden while the workstation is open');
 await page.locator('#close-session').click();await page.waitForTimeout(1200);
 assert.equal(await page.locator('.scene-heading').isVisible(),true,'the heading is back with the office');

// A print opens its own file full size, with Previous/Next through its design's prints; the camera follows each one.
 await useDock(page,'#designs-view');await page.waitForTimeout(1300);await page.screenshot({path:`${shots}/wall-designs-framed.png`});
 const printAt=async name=>{const p=(await view()).panels.find(p=>p.kind==='designs'&&p.name===name);assert(p?.inView,name+' is in view');assert.equal(await page.evaluate(({x,y})=>document.elementFromPoint(x,y)?.tagName,p),'CANVAS',name+' is not covered');return p;};
 const opened=async(path,count)=>{await page.waitForFunction(path=>document.querySelector('.wall-detail')?.dataset.wallPath===path,path);assert.equal(await page.locator('.wall-detail-source').innerText(),path);if(count)assert.equal(await page.locator('.wall-detail-count').innerText(),count);};
 const framedOn=async path=>{await page.waitForTimeout(1000);const v=await view(),c=await page.evaluate(path=>window.__officeSpatialTest.wall.panels.find(p=>p.path===path).center.toArray(),path);assert(Math.abs(v.target[2]-c[2])<.05&&Math.abs(v.camera[2]-c[2])<.05&&v.camera[0]-c[0]<3.5,`the camera is framed on ${path}: ${v.target} ${v.camera}`);};
 p=await printAt('fog.png');await page.mouse.move(p.x,p.y);
 await page.waitForFunction(()=>{const l=document.querySelector('.wall-label');return l&&!l.hidden&&l.textContent.includes('Moor biome art · fog.png')});
 await page.mouse.click(p.x,p.y);await page.waitForTimeout(1000);assert.equal(await page.locator('#modal').evaluate(el=>el.open),false,'one click frames the print');
 p=await printAt('fog.png');await page.mouse.click(p.x,p.y);await page.locator('#modal[open].wall-modal').waitFor();
 assert.equal(await page.locator('#modal-title').innerText(),'Moor biome art');assert.equal(await page.locator('.wall-detail .wall-mark').innerText(),'Proposal');
 await opened('assets/biome/fog.png','Print 2 of 5');
 assert.match(await page.locator('.wall-detail-image img').getAttribute('src'),/^http:\/\/127\.0\.0\.1:\d+\/assets\/biome\/fog\.png$/);await page.waitForFunction(()=>document.querySelector('.wall-detail-image img')?.naturalWidth===240);
 assert.equal(await page.locator('.wall-detail-tab').getAttribute('href'),await page.locator('.wall-detail-image img').getAttribute('src'),'Open in new tab opens the same file');
 assert.deepEqual(await page.locator('[data-wall-view]').evaluateAll(b=>b.map(x=>x.dataset.wallView)),moor.files.map(f=>f.path),'the design\'s prints, one step away');
 await framedOn('assets/biome/fog.png');
 await page.locator('#wall-next').click();await opened('assets/biome/trees.svg','Print 3 of 5');assert.match(await page.locator('.wall-detail-image img').getAttribute('src'),/\/assets\/biome\/trees\.svg$/);await framedOn('assets/biome/trees.svg');
 await page.locator('#wall-prev').click();await opened('assets/biome/fog.png','Print 2 of 5');
 await page.locator('#wall-prev').click();await opened('design/biome.html','Print 1 of 5');
 let frame=page.locator('iframe.wall-detail-frame');assert.equal(await frame.getAttribute('sandbox'),sandbox);assert.match(await frame.getAttribute('src'),/^http:\/\/127\.0\.0\.1:\d+\/design\/biome\.html$/);
 assert.equal(await page.frameLocator('iframe.wall-detail-frame').locator('#biome-title').innerText(),'Moor biome');
 await page.locator('#wall-prev').click();await opened('assets/biome/sky.png','Print 5 of 5');
 await page.locator('[data-wall-view="assets/biome/hills.svg"]').click();await opened('assets/biome/hills.svg','Print 4 of 5');
 await page.keyboard.press('Escape');await useDock(page,'#designs-view');await page.waitForTimeout(1300);
 // The approved design's presentation opens from its frozen copy, on the copy's own preview site.
 p=await printAt('presentation.html');await page.mouse.click(p.x,p.y);await page.waitForTimeout(1000);p=await printAt('presentation.html');await page.mouse.click(p.x,p.y);await page.locator('#modal[open].wall-modal').waitFor();
 assert.equal(await page.locator('#modal-title').innerText(),'Brand palette and type');assert.equal(await page.locator('.wall-detail .wall-mark').innerText(),'Approved · v2');
 await opened(copy+'/design/presentation.html','Print 1 of 3');
 frame=page.locator('iframe.wall-detail-frame');assert.equal(await frame.getAttribute('sandbox'),sandbox);assert.equal(await frame.getAttribute('src'),latest.preview_sites[copy]+'/design/presentation.html');
 assert.equal(await page.frameLocator('iframe.wall-detail-frame').locator('#presentation-title').innerText(),'Brand palette and type');
 await page.waitForTimeout(500);await page.screenshot({path:`${shots}/wall-design.png`});
 await page.locator('#wall-next').click();await opened(copy+'/design/palette.svg','Print 2 of 3');assert.equal(await page.locator('.wall-detail-image img').getAttribute('src'),latest.preview_sites[copy]+'/design/palette.svg');
 await page.keyboard.press('Escape');

 // Fourteen prints: every one hangs, never "+N more": two rows of seven, smaller than the eight's, captions above each
 // run. A document print shows its title and first lines. With no snapshot to be had (the preview's capture bridge
 // withheld), a page shows the first picture it shows, else its title and text.
 const board=await page.evaluate(async()=>{const m=await import('/static/architecture-wall.js');return {prints:m.PRINTS,capacity:m.PRINT_CAPACITY,z:m.SECTIONS.designs.z};});
 const onBoard=(hung,captions,label)=>{
  for(const p of hung){assert(p.y-p.height/2>=board.prints.bottom-1e-6&&p.y+p.height/2<=board.prints.top+1e-6,`${label}: ${p.path} hangs within the board's height`);assert(Math.abs(p.z-board.z)+p.width/2<=board.prints.width/2+1e-6,`${label}: ${p.path} hangs within the board's length`);}
  for(const c of captions)assert(c.y+c.height/2<=board.prints.top+1e-6,`${label}: the caption of ${c.title} is on the board`);
  for(const a of hung)for(const b of hung)if(a!==b&&Math.abs(a.y-b.y)<a.height)assert(Math.abs(a.z-b.z)>=a.width-1e-6,`${label}: ${a.path} and ${b.path} do not overlap`);
  assert(hung.every(p=>p.width>=board.prints.floor-1e-6),`${label}: no print is smaller than the floor`);
 };
 const current=fields=>({status:'current',status_reason:'',status_at:null,status_by:null,previous_files:[],...fields});
 await page.route('**/__atelier/capture.js',route=>route.fulfill({contentType:'text/javascript',body:'void 0'}));
 const outside=current({id:'outside',task_id:null,version:null,title:'Ada’s work outside tasks',approved:false,state:null,presentation:'design/presentation.html',images:['design/hero.png','assets/biome/hills.svg','assets/biome/sky.png'],files:[
  {path:'design/notes.md',kind:'document',changed_at:'2026-11-10T09:00:00+00:00'},{path:'index.html',kind:'page',changed_at:'2026-11-10T08:59:00+00:00'},{path:'design/presentation.html',kind:'page',changed_at:'2026-11-10T08:58:00+00:00'},
  {path:'design/hero.png',kind:'image',changed_at:'2026-11-10T08:57:00+00:00'},{path:'assets/biome/hills.svg',kind:'image',changed_at:'2026-11-10T08:56:00+00:00'},{path:'assets/biome/sky.png',kind:'image',changed_at:'2026-11-10T08:55:00+00:00'}]});
 edit=s=>{s.designs.push(outside);};
 await page.waitForFunction(()=>{const w=window.__officeSpatialTest.wall;return w.panels.length===17&&w.panels.every(p=>['drawn','failed'].includes(w.entryOf(p)?.state))},null,{timeout:45000});
 await page.unroute('**/__atelier/capture.js');
 const fourteen=await wall(),hung14=fourteen.panels.filter(p=>p.kind==='designs');
 assert.deepEqual(hung14.map(p=>p.path),[...brand.files,...moor.files,...outside.files].map(f=>f.path),'all fourteen prints hang');
 assert(!hung14.some(p=>p.previous),'fourteen prints need no "Previous designs" print');
 assert.equal(new Set(hung14.map(p=>p.y.toFixed(3))).size,2);assert.equal(hung14.filter(p=>p.y===hung14[0].y).length,7,'two rows of seven');
 assert(hung14.every(p=>Math.abs(p.width-hung14[0].width)<1e-9)&&hung14[0].width<prints[0].width-.3,`fourteen prints are scaled down: ${hung14[0].width} < ${prints[0].width}`);
 onBoard(hung14,fourteen.captions,'fourteen prints');
 assert.deepEqual(fourteen.captions.map(c=>[c.title,c.row,c.prints.length,c.compact]),[['Brand palette and type',0,3,false],['Moor biome art',0,4,false],['Moor biome art',1,1,true],['Ada’s work outside tasks',1,6,false]],'a run of one small print shows its status as a dot');
 assert(hung14.every(p=>p.state==='drawn'),JSON.stringify(hung14.filter(p=>p.state!=='drawn')));
 assert.deepEqual(hung14.slice(8,11).map(p=>[p.name,p.source,p.drawnTitle]),[['notes.md','text','Moor notes'],['index.html','text','index.html'],['presentation.html','design/palette.svg','']]);
 const words=await page.evaluate(()=>{const w=window.__officeSpatialTest.wall,p=w.panels.find(p=>p.path==='design/notes.md'),c=w.entryOf(p).texture.image,d=c.getContext('2d').getImageData(30,30,c.width-60,120).data;let dark=0;for(let i=0;i<d.length;i+=4*13)if(d[i]+d[i+1]+d[i+2]<200)dark++;return dark;});
 assert(words>40,'the document print shows its title: '+words);
 await useDock(page,'#designs-view');await page.waitForTimeout(1300);await page.screenshot({path:`${shots}/wall-designs-14.png`});
 // In the Designs view every print is in view and clear of the list beside it.
 const clear=async label=>{for(const q of (await view()).panels.filter(q=>q.kind==='designs')){assert(q.inView,`${label}: ${q.path} is in view`);assert.equal(await page.evaluate(({x,y})=>document.elementFromPoint(x,y)?.tagName,q),'CANVAS',`${label}: ${q.path} is not covered`);}};
 await clear('fourteen prints');
 p=await printAt('notes.md');await page.mouse.click(p.x,p.y);await page.waitForTimeout(1000);p=await printAt('notes.md');await page.mouse.click(p.x,p.y);await page.locator('#modal[open].wall-modal').waitFor();
 await opened('design/notes.md','Print 1 of 6');await page.locator('.wall-detail-doc h1').waitFor();assert.equal(await page.locator('.wall-detail-doc h1').innerText(),'Moor notes');
 assert.equal(await page.locator('.wall-detail .wall-mark').innerText(),'Proposal');assert.equal(await page.locator('#wall-task').count(),0,'work outside tasks has no task to open');
 await page.locator('#wall-prev').click();await opened('assets/biome/sky.png','Print 6 of 6');
 await page.keyboard.press('Escape');

 // Twenty prints: three rows (seven, seven, six), smaller again, their captions narrower; all on the board, none
 // hidden, each still a picture in the Designs view.
 const sheets=current({id:'task:90',task_id:90,version:1,title:'Sketch sheets',approved:false,state:'review',presentation:null,images:[1,2,3,4,5,6].map(i=>`design/sheets/sheet-${i}.svg`),
  files:[1,2,3,4,5,6].map(i=>({path:`design/sheets/sheet-${i}.svg`,kind:'image',changed_at:`2026-11-10T08:4${i}:00+00:00`}))});
 edit=s=>{s.designs.push(outside,sheets);};
 await page.waitForFunction(()=>{const w=window.__officeSpatialTest.wall;return w.panels.length===23&&w.panels.every(p=>['drawn','failed'].includes(w.entryOf(p)?.state))},null,{timeout:45000});
 const twenty=await wall(),hung20=twenty.panels.filter(p=>p.kind==='designs');
 assert.deepEqual(hung20.map(p=>p.path),[...brand.files,...moor.files,...outside.files,...sheets.files].map(f=>f.path),'all twenty prints hang');
 assert(!hung20.some(p=>p.previous)&&hung20.every(p=>p.state==='drawn'),'twenty prints, every one drawn');
 assert.deepEqual([...new Set(hung20.map(p=>p.y.toFixed(3)))].map(y=>hung20.filter(p=>p.y.toFixed(3)===y).length),[7,7,6],'three rows');
 assert(hung20[0].width<hung14[0].width-.05,`twenty prints are smaller than fourteen: ${hung20[0].width}`);
 assert(twenty.captions.every(c=>c.height<fourteen.captions[0].height),'the captions shrink with the prints');
 onBoard(hung20,twenty.captions,'twenty prints');
 await useDock(page,'#designs-view');await page.waitForTimeout(1300);await clear('twenty prints');
 const shown=await page.evaluate(()=>{const T=window.__officeSpatialTest,{camera}=T.camera,r=document.querySelector('#canvas-host canvas').getBoundingClientRect();
  return T.wall.panels.filter(p=>p.kind==='designs').map(p=>{const a=T.activeRoom.localToWorld(p.center.clone().setZ(p.center.z+p.width/2)).project(camera),b=T.activeRoom.localToWorld(p.center.clone().setZ(p.center.z-p.width/2)).project(camera);return Math.hypot((a.x-b.x)/2*r.width,(a.y-b.y)/2*r.height);});});
 assert(shown.every(w=>w>=60),'twenty prints stay pictures in the Designs view: '+shown.map(w=>w.toFixed(0)));
 await page.screenshot({path:`${shots}/wall-designs-20.png`});

 // Beyond the floor (75 prints at a third of the size twelve had): the first 74 hang and the last place is the
 // "Previous designs" print, which opens the Designs list with Previous designs unfolded.
 assert.equal(board.capacity,75);
 const many=current({id:'task:91',task_id:91,version:1,title:'Many sketches',approved:false,state:'review',presentation:null,images:[],
  files:Array.from({length:56},(_,i)=>({path:`design/sheets/sheet-${i%6+1}.svg`,kind:'image',changed_at:`2026-11-10T08:4${i%6+1}:00+00:00`}))});
 edit=s=>{s.designs.push(outside,sheets,many);};
 await page.waitForFunction(()=>{const w=window.__officeSpatialTest.wall;return w.panels.length===78&&w.panels.every(p=>['drawn','failed'].includes(w.entryOf(p)?.state))},null,{timeout:45000});
 const full=await wall(),hungAll=full.panels.filter(p=>p.kind==='designs');
 assert.deepEqual([hungAll.filter(p=>!p.previous).length,hungAll.at(-1).previous,hungAll.at(-1).more,hungAll.at(-1).title,hungAll.at(-1).state],[74,true,2,'Previous designs','drawn']);
 onBoard(hungAll,full.captions,'76 prints');
 await page.waitForTimeout(1300);await page.screenshot({path:`${shots}/wall-designs-full.png`});
 assert.equal(await page.locator('#designs-list .dl-previous').evaluate(d=>d.open),false);
 const last=(await view()).panels.find(q=>q.kind==='designs'&&q.name==='Designs list');assert(last?.inView,'the Previous designs print is in view');
 await page.mouse.click(last.x,last.y);await page.waitForFunction(()=>document.querySelector('#designs-list .dl-previous')?.open===true);
 assert.equal(await page.locator('#designs-list').isVisible(),true);assert.equal(await page.locator('#modal').evaluate(el=>el.open),false,'it opens the list, not a window');
 await page.locator('#designs-list .dl-previous summary').click();
 await page.keyboard.press('Escape');edit=null;await page.waitForFunction(()=>window.__officeSpatialTest.wall.panels.length===11);
 await useDock(page,'#home-view');await page.waitForTimeout(1200);

 // The room's heading and status card cover the left of the view; they step aside while a workstation screen is open
 // from the office, and come back with it.
 assert.equal(await page.locator('.scene-heading').isVisible(),true);assert.equal(await page.locator('#project-activity').isVisible(),true);
 await page.getByRole('button',{name:/Talk to Ada/}).evaluate(e=>e.click());await page.locator('#visit-screen').click();await page.locator('#workstation-session').waitFor();await page.waitForTimeout(900);
 assert.equal(await page.locator('.scene-heading').isVisible(),false,'the heading is hidden behind the workstation screen');assert.equal(await page.locator('#project-activity').isVisible(),false,'the status card is hidden behind the workstation screen');
 await page.screenshot({path:`${shots}/wall-workstation-no-heading.png`});
 await page.locator('#close-session').click();await page.waitForTimeout(1200);
 assert.equal(await page.locator('.scene-heading').isVisible(),true,'the heading is back with the office');assert.equal(await page.locator('#project-activity').isVisible(),true);

 // Consulting: Mara goes to the architecture, Ada and Linus to the designs at the same time; each faces the wall and
 // says what they are doing; nobody overlaps; when `until` passes they walk back to their desks.
 const until=Date.now()+15000,consult={Mara:{kind:'architecture',path:'docs/architecture.md'},Ada:{kind:'design',path:'design/palette.svg'},Linus:{kind:'design',path:'design/hero.png'}},consulting=Object.keys(consult);
 edit=s=>{for(const a of s.agents)if(consult[a.name])a.consulting={...consult[a.name],until:new Date(until).toISOString()};};
 const figures=()=>page.evaluate(()=>Object.fromEntries([...window.__officeSpatialTest.figures].map(([n,f])=>[n,{x:f.g.position.x,z:f.g.position.z,heading:f.g.rotation.y,home:f.data.home,label:f.label.querySelector('small')?.textContent,phase:window.__officeSpatialTest.consultWalks.walks.get(n)?.phase}])));
 const facingWall=h=>Math.abs(Math.atan2(Math.sin(h+Math.PI/2),Math.cos(h+Math.PI/2)))<.25;
 await page.waitForFunction(names=>names.every(n=>{const T=window.__officeSpatialTest,h=T.figures.get(n).g.rotation.y;return T.consultWalks.walks.get(n)?.phase==='at'&&Math.abs(Math.atan2(Math.sin(h+Math.PI/2),Math.cos(h+Math.PI/2)))<.25}),consulting,{timeout:12000});
 const there=await figures();
 assert(there.Mara.x<-8&&there.Mara.z>3&&there.Mara.z<6,'Mara is at the architecture: '+JSON.stringify(there.Mara));
 for(const n of ['Ada','Linus'])assert(there[n].x<-8&&there[n].z<-3.5&&there[n].z>-7.5,`${n} is at the designs: `+JSON.stringify(there[n]));
 for(const n of consulting)assert(facingWall(there[n].heading),`${n} faces the wall`);
 assert(Math.hypot(there.Ada.x-there.Linus.x,there.Ada.z-there.Linus.z)>.9,'two teammates at one section do not overlap');
 assert.equal(there.Mara.label,'Consulting the architecture');assert.equal(there.Ada.label,'Looking at the designs');assert.equal(there.Linus.label,'Looking at the designs');
 assert(Math.hypot(there.Riley.x-there.Riley.home[0],there.Riley.z-there.Riley.home[1])<.2&&!there.Riley.phase,'a teammate who is not consulting stays at the desk');
 // Pictures of the scene: looking across the room at the wall, and the designs section from behind the visitors.
 await page.evaluate(()=>{const T=window.__officeSpatialTest,{camera,controls}=T.camera;camera.position.copy(T.activeRoom.localToWorld(camera.position.clone().set(4,9,4)));controls.target.copy(T.activeRoom.localToWorld(controls.target.clone().set(-9,1.5,0)));controls.update();});
 await page.waitForTimeout(200);await page.screenshot({path:`${shots}/wall-consulting.png`});
 await useDock(page,'#designs-view');await page.waitForTimeout(1300);await page.screenshot({path:`${shots}/wall-consulting-designs.png`});
 await useDock(page,'#home-view');
 // They stay until `until`, then walk back to their desks.
 await page.waitForTimeout(Math.max(0,until-Date.now()-1500));assert.equal(Object.values(await figures()).filter(f=>f.phase==='at').length,3,'still at the wall before until');
 await page.waitForFunction(names=>names.every(n=>{const T=window.__officeSpatialTest,f=T.figures.get(n);return !T.consultWalks.walks.has(n)&&Math.hypot(f.g.position.x-f.data.home[0],f.g.position.z-f.data.home[1])<.2}),consulting,{timeout:14000});
 assert(Date.now()>=until,'they leave the wall only when until has passed');
 const back=await figures();for(const n of consulting)assert(Math.hypot(back[n].x-back[n].home[0],back[n].z-back[n].home[1])<.2,`${n} is back at the desk: `+JSON.stringify(back[n]));
 await polled(1);assert.notEqual((await figures()).Mara.label,'Consulting the architecture');
 // The server wins: when it walks a consulting teammate somewhere, the figure follows the server, not the wall.
 edit=s=>{const r=s.agents.find(a=>a.name==='Riley');r.consulting={kind:'architecture',path:'docs/architecture.md',until:new Date(Date.now()+60000).toISOString()};};
 await page.waitForFunction(()=>window.__officeSpatialTest.consultWalks.walks.get('Riley')?.phase==='at',null,{timeout:12000});
 edit=s=>{const r=s.agents.find(a=>a.name==='Riley');Object.assign(r,{consulting:{kind:'architecture',path:'docs/architecture.md',until:new Date(Date.now()+60000).toISOString()},state:'walking',target:[2,2],x:2,z:2});};
 await page.waitForFunction(()=>{const f=window.__officeSpatialTest.figures.get('Riley');return !window.__officeSpatialTest.consultWalks.walks.has('Riley')&&Math.hypot(f.g.position.x-2,f.g.position.z-2)<.2},null,{timeout:12000});
 edit=null;

 // The Designs view: the dock's Designs entry frames the section with the list beside it: the current designs first,
 // then Previous designs, folded, with each superseded, retired or rejected design, why, when and by whom, and Restore.
 const list=page.locator('#designs-list');
 await useDock(page,'#architecture-view');await page.waitForTimeout(1300);assert.equal(await list.isVisible(),false,'the list belongs to the designs');
 await useDock(page,'#designs-view');await page.waitForTimeout(1300);
 assert.equal(await list.isVisible(),true);assert.equal(await list.locator('.dl-count').innerText(),'2 on the wall · 2 previous');
 assert.deepEqual(await list.locator('.dl-current .dl-title').allInnerTexts(),['Brand palette and type','Moor biome art']);
 assert.deepEqual(await list.locator('.dl-current .wall-mark').allInnerTexts(),['Approved · v2','Proposal']);
 assert.equal(await list.locator('.dl-previous').evaluate(d=>d.open),false,'Previous designs starts folded');
 assert.equal(await list.locator('.dl-previous summary').innerText(),'Previous designs (2)');
 await clear('the Designs view');
 const listed=await page.evaluate(()=>{const T=window.__officeSpatialTest,r=document.querySelector('#designs-list').getBoundingClientRect(),c=document.querySelector('#canvas-host canvas').getBoundingClientRect();return {left:r.left,right:c.right};});
 assert((await view()).panels.filter(q=>q.kind==='designs').every(q=>q.x<listed.left),'the wall makes room for the list');
 await list.locator('.dl-previous summary').click();
 const study=gone.find(d=>d.title==='Fog study'),take=gone.find(d=>d.title==='Moor biome, first take');
 const rows=await list.locator('.dl-previous li').evaluateAll(items=>items.map(li=>[li.dataset.designId,li.querySelector('.dl-title').textContent,li.querySelector('.dl-status').textContent,li.querySelector('.dl-reason')?.textContent,li.querySelector('small').textContent,!!li.querySelector('.dl-restore')]));
 assert.deepEqual(rows.map(r=>r.slice(0,4).concat(r[5])),[[study.id,'Fog study','Retired','The fog study fed the Moor biome art; nothing uses it now.',true],
  [take.id,'Moor biome, first take','Superseded',`Replaced by #${moor.task_id} “Moor biome art”, which wrote assets/biome/sky.png again`,true]]);
 assert.match(rows[0][4],new RegExp(`^#${study.task_id} · .+ · by Theo · 1 file: fog-study\\.svg$`));assert.match(rows[1][4],/· 1 file: sky\.png$/);
 await page.screenshot({path:`${shots}/designs-view-previous.png`});
 // A current design opens its first print full size.
 await list.locator('[data-open-design]').nth(1).click();await page.locator('#modal[open].wall-modal').waitFor();
 assert.equal(await page.locator('#modal-title').innerText(),'Moor biome art');await opened('design/biome.html','Print 1 of 5');
 await page.keyboard.press('Escape');assert.equal(await list.isVisible(),false,'the list steps aside while a print is up close');
 await useDock(page,'#designs-view');await page.waitForTimeout(1300);
 // Restore puts the retired study back on the wall, through the office.
 await list.locator(`[data-design-id="${study.id}"] .dl-restore`).click();
 await page.waitForFunction(()=>window.__officeSpatialTest.wall.panels.some(p=>p.path==='design/sheets/fog-study.svg'));
 await page.waitForFunction(()=>document.querySelector('#designs-list .dl-count')?.textContent==='3 on the wall · 1 previous');
 const restored=latest.designs.find(d=>d.id===study.id);assert.deepEqual([restored.status,restored.status_reason,restored.status_by],['current','Restored by the customer','You']);
 assert.equal(await page.locator('#designs-count').innerText(),'3');
 assert.deepEqual(await list.locator('.dl-previous li').evaluateAll(items=>items.map(li=>li.dataset.designId)),[take.id]);
 // Folding the list gives the section the whole view again.
 const before=await view();await list.locator('.dl-fold').click();await page.waitForTimeout(900);const after=await view();
 assert.equal(await list.locator('.dl-body').isVisible(),false);assert(after.target[2]>before.target[2]+.3,`the framing re-centres on the section: ${before.target[2]} → ${after.target[2]}`);
 await list.locator('.dl-fold').click();await page.waitForTimeout(900);
 assert.deepEqual(errors,[]);
 console.log('PASS: the left wall shows one panel per diagram and one print per current design visual (grouped under captions, approved first, pages as the office\'s picture, a frame snapshot or their first picture, documents as text, drawn once; superseded and retired designs off it), hangs fourteen, twenty and 74 prints scaled to the board with a "Previous designs" print beyond 75, stays empty without data, frames each section from the dock with the Designs list beside the designs (Previous designs folded, with reasons and Restore through the office), opens diagrams with their agreement and the document on Mara\'s workstation, opens each print\'s file full size with Previous/Next through its design, sends consulting teammates to the wall and back without overlap (the server\'s moves win), and hides the room heading behind a workstation screen.');
}finally{await browser?.close();server.kill()}
