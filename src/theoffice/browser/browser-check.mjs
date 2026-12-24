// Bounded browser QA. Expressions execute only inside the isolated project page, never in Node or a shell.
import {writeFile,rename,readFile} from 'node:fs/promises';
import {realpathSync} from 'node:fs';
import {resolve,relative,isAbsolute,sep} from 'node:path';
import {launchBrowser} from './browser-launch.mjs';
import {observePageHealth,checkEmbeddedVisuals,addError} from './browser-health.mjs';
let input='';for await(const chunk of process.stdin)input+=chunk;
// Every preview site runs at the root of its own origin (preview.py), so the origin IS the
// project scope: any path on it may load (modules, data, root-absolute assets); nothing else may.
const request=JSON.parse(input), {url,capture_path}=request, origin=new URL(url).origin;
// origin "file" opens the entry as a double-clicked file (file://). The same scope applies: a file:// request loads only
// when its real path (links resolved) is inside the project folder and no part of it is hidden; nothing else on disk.
const fileRoot=request.file_root?realpathSync(request.file_root):'';
const inside=(root,path)=>{
 if(!root)return false;
 try{path=realpathSync(path)}catch{}   // a missing file stays in scope and fails as it would on disk
 const rel=relative(root,path);
 return !!rel&&!rel.startsWith('..')&&!isAbsolute(rel)&&!rel.split(sep).some(p=>p.startsWith('.'));
};
const inProject=u=>!!fileRoot&&u.protocol==='file:'&&!u.host&&inside(fileRoot,resolve(decodeURIComponent(u.pathname)));
// upload gives the page a project file (the office resolved it inside upload_root) or the latest captured download.
const uploadRoot=request.upload_root?realpathSync(request.upload_root):'';
const TEXT_LIMIT=20000, interactions=['click','fill','press','hold','play','drag','upload','download'];
const sameSite=u=>fileRoot?inProject(u):u.origin===origin;
const allowed=['init','click','fill','press','wait','visible','text','count','reload','viewport','media','hold','repeat','play','evaluate','assert','storage','visibility','drag','upload','download','print','listen','frames'];
let actions=request.actions, coerced=false, inputError='';
if(!Array.isArray(actions)||actions.length>30)inputError='Use an array of at most 30 action objects.';
else actions=actions.map((a,i)=>{
 if(typeof a==='string'){try{a=JSON.parse(a);coerced=true}catch{inputError=`Action ${i+1} must be an object, not a command string. Example: {"action":"count","selector":"svg","value":5}.`;return null}}
 if(!a||typeof a!=='object'||Array.isArray(a)||!allowed.includes(a.action))inputError=`Action ${i+1} must be an object with a valid action field. Example: {"action":"count","selector":"svg","value":5}.`;
 if(a&&typeof a==='object'&&['assert','storage'].includes(a.action)){
  a={...a};
  if(Object.hasOwn(a,'expected_value')){
   if(Object.hasOwn(a,'expected')&&JSON.stringify(a.expected)!==JSON.stringify(a.expected_value))inputError=`Action ${i+1}: expected and expected_value conflict. Send only expected.`;
   else {a.expected=a.expected_value;delete a.expected_value;}
  }
  if(a.action==='assert'&&!Object.hasOwn(a,'expected'))inputError=`Action ${i+1}: assert requires expected. Example: {"action":"assert","expression":"document.title","expected":"My game"}. Use evaluate to inspect a value without asserting.`;
 }
 return a;
});
if(inputError){process.stdout.write(JSON.stringify({steps:[],errors:[inputError],passed:false,error_kind:'invalid_arguments'}));process.exit(0)}
// The ear hears without a click; the page's own gesture rules still apply to what it starts. No file-access flag: the file origin must stay the one a double-click gives,
// so what breaks from disk (fetch, modules) is reported; the ear counts file-origin media as audible instead of routing them (see the tap).
const browser=await launchBrowser({args:['--autoplay-policy=no-user-gesture-required',...String(process.env.OFFICE_BROWSER_ARGS||'').split(' ').filter(Boolean)]});
const report={steps:[],errors:[],passed:false,origin:fileRoot?'file':'site',...(coerced?{warnings:['#FALLBACK browser_test decoded JSON-encoded action objects; send objects directly.']}: {})};
const EXPRESSION_MS=Number(process.env.OFFICE_EXPRESSION_MS)||60000, TOTAL_MS=Number(process.env.OFFICE_TEST_MS)||1200000, began=Date.now();   // one expression: a minute; a whole test: twenty
let stuck=false;
try{
 const context=await browser.newContext({viewport:{width:1280,height:800}});
 // QA sees what the human sees: the human's preview may load https libraries, fonts and media
 // (no script/style restriction), while connections stay limited to the site by its CSP.
 const subresource=['script','stylesheet','font','image','media'];
 const refused=[];   // requests outside the project, aborted here; a step that caused one can say so
 await context.route('**/*',route=>{const r=route.request(),u=new URL(r.url());if(sameSite(u)||(u.protocol==='https:'&&subresource.includes(r.resourceType())))return route.continue();refused.push(u.origin==='null'?u.protocol+'//'+u.pathname:u.origin);return route.abort();});
 const page=await context.newPage();
 const capture=async()=>{if(capture_path){const data=await page.screenshot({type:'png',timeout:5000});await writeFile(capture_path+'.tmp',data);await rename(capture_path+'.tmp',capture_path);}};page.setDefaultTimeout(3000);
 await observePageHealth(page,report,{site:origin});
 // Files the page downloaded: kept in the browser's temporary folder (never the project), readable by later steps.
 const downloads=[];
 await page.exposeFunction('officeDownload',n=>{const d=n?downloads[n-1]:downloads.at(-1);return d?{name:d.name,bytes:d.bytes,text:d.text,truncated:d.truncated,binary:d.binary}:null;});
 // QA gates must be enabled before the application reads them. Scripts execute
 // in the isolated browser document, never in this Node process, and survive reload.

 // THE EAR. Every AudioContext the page makes is tapped at its destination: an analyser per context samples loudness (RMS) and eight
 // frequency bands every 50 ms into a ring buffer, and the `listen` step reads the last window. Sound stops being "not observed".
 await page.addInitScript({content:`(()=>{const S=window.__officeSound={contexts:[],samples:[],max:6000};
  const bands=8;const tap=(ctx)=>{try{if(ctx.__officeTap)return;const an=ctx.createAnalyser();an.fftSize=2048;an.smoothingTimeConstant=0;ctx.__officeTap=an;S.contexts.push(ctx);
   const td=new Float32Array(an.fftSize),fd=new Uint8Array(an.frequencyBinCount);
   setInterval(()=>{try{an.getFloatTimeDomainData(td);let sum=0;for(let i=0;i<td.length;i++)sum+=td[i]*td[i];const rms=Math.sqrt(sum/td.length);
    an.getByteFrequencyData(fd);const b=new Array(bands).fill(0);const nyq=ctx.sampleRate/2,lo=60,hi=Math.min(16000,nyq);for(let k=0;k<bands;k++){const f0=lo*Math.pow(hi/lo,k/bands),f1=lo*Math.pow(hi/lo,(k+1)/bands);const j0=Math.max(0,Math.floor(f0/nyq*fd.length)),j1=Math.max(j0+1,Math.floor(f1/nyq*fd.length));let s=0;for(let j=j0;j<j1;j++)s+=fd[j];b[k]=Math.round(s/(j1-j0));}
    S.samples.push({t:performance.now(),rms,b,state:ctx.state});if(S.samples.length>S.max)S.samples.splice(0,S.samples.length-S.max);}catch(e){}},50);}catch(e){}};
  const C=window.AudioContext||window.webkitAudioContext;if(!C)return;
  // Media elements (an <audio> voice pool playing generated clips) are heard too: each is routed once through a tap context on its first play.
  // Media elements (an <audio> voice pool playing generated clips) are heard too. On http each is routed once through a tap context on its first play.
  // From a file origin a media element is opaque to Web Audio: routed, it reads exact zeros and is muted (a room was told four rounds running that its
  // offline audio was silent). Such elements are not routed: they are counted as audible while they play unmuted with volume, with their source names.
  S.media={plays:0,tapped:0,unrouted:0};S.mediaEls=[];S.mediaSamples=[];const play=HTMLMediaElement.prototype.play;let mediaCtx=null;
  const opaque=(el)=>{try{const u=new URL(el.currentSrc||el.src||'',location.href);return location.protocol==='file:'||u.protocol==='file:';}catch(e){return location.protocol==='file:';}};
  HTMLMediaElement.prototype.play=function(...a){S.media.plays++;try{if(!this.__officeTapped){this.__officeTapped=true;
    if(opaque(this)){S.mediaEls.push(this);S.media.unrouted++;}
    else{mediaCtx=mediaCtx||new C();tap(mediaCtx);const src=mediaCtx.createMediaElementSource(this);src.connect(mediaCtx.__officeTap);src.connect(mediaCtx.destination);S.media.tapped++;}}}catch(e){}return play.apply(this,a);};
  setInterval(()=>{try{if(!S.mediaEls.length)return;const aud=S.mediaEls.filter(m=>!m.paused&&!m.ended&&!m.muted&&m.volume>0&&m.readyState>=2);
    S.mediaSamples.push({t:performance.now(),n:aud.length,srcs:aud.map(m=>String(m.currentSrc||m.src||'').split('/').pop())});if(S.mediaSamples.length>S.max)S.mediaSamples.splice(0,S.mediaSamples.length-S.max);}catch(e){}},50);
  const connect=AudioNode.prototype.connect;AudioNode.prototype.connect=function(dest,...rest){const out=connect.call(this,dest,...rest);try{if(dest&&dest.context&&dest===dest.context.destination){tap(dest.context);connect.call(this,dest.context.__officeTap);}}catch(e){}return out;};
  S.read=(ms)=>{const now=performance.now();const w=S.samples.filter(s=>now-s.t<=ms);const states={};S.contexts.forEach(c=>{states[c.state]=(states[c.state]||0)+1;});
   const mw=S.mediaSamples.filter(s=>now-s.t<=ms);const audible=mw.length?mw.filter(s=>s.n>0).length/mw.length:0;const playing=[...new Set(mw.flatMap(s=>s.srcs))].slice(0,12);
   const media={...S.media,audible_share:+audible.toFixed(2),playing};
   const mediaNote=S.media.unrouted?(audible>0?((playing.length||S.media.unrouted)+' media element(s) play audibly from disk ('+playing.join(', ')+'); a file origin is not routed, so rms and the fingerprint cover only Web Audio'):'media elements from disk were started but none played audibly in this window'):'';
   if(!w.length)return {contexts:S.contexts.length,states,media,samples:0,note:[S.contexts.length?'contexts exist but nothing reached a destination in this window':'no AudioContext was connected to an output',mediaNote].filter(Boolean).join('; ')};
   const r=w.map(s=>s.rms);const mean=r.reduce((a,x)=>a+x,0)/r.length;const max=Math.max(...r);const silent=r.filter(x=>x<0.002).length/r.length;
   const sorted=[...r].sort((a,b)=>a-b);const med=sorted[Math.floor(sorted.length/2)]||0;let events=0;for(let i=1;i<r.length;i++)if(r[i]>Math.max(0.01,2.5*med)&&r[i]>r[i-1]*1.8)events++;
   const bandsMean=new Array(bands).fill(0);w.forEach(s=>s.b.forEach((v,k)=>bandsMean[k]+=v));const fp=bandsMean.map(v=>Math.round(v/w.length));
   return {contexts:S.contexts.length,states,media,samples:w.length,window_ms:Math.round(now-w[0].t),rms_mean:+mean.toFixed(4),rms_max:+max.toFixed(4),silent_share:+silent.toFixed(2),events,fingerprint:fp,...(mediaNote?{note:mediaNote}:{})};};})();`});
 let preparation=0;
 for(const a of actions){
  if(a.action!=='init')break;
  if(typeof a.expression!=='string'||!a.expression.trim()||a.expression.length>12000)throw Error('Provide a nonempty init expression of at most 12000 characters');
  await page.addInitScript({content:a.expression});
  report.steps.push({...a,passed:true,preparation:true});preparation++;
 }
 if(actions.slice(preparation).some(a=>a.action==='init'))throw Error('Init actions must come before all interactions and assertions');
 await page.goto(url,{waitUntil:'domcontentloaded',timeout:10000});
 await capture();
 // The screen the entry opened on, as text: a reader of several visits said she 'landed in combat' when her own first visit had read the title (Aurora art 3, 22 December).
 try{await page.waitForTimeout(300);report.first_screen=await page.evaluate(()=>((document.body&&document.body.innerText)||'').replace(/\s+/g,' ').trim().slice(0,300));}catch(e){report.first_screen='';}
 // Several keys at once, joined by +: a shooter is played by moving while firing, and a reviewer who can hold one key
 // at a time cannot beat a boss. The keys go down in order and come up in reverse.
 const holdKeys=async a=>{const keys=String(a.key)==='+'?['+']:String(a.key).split('+').map(k=>k.trim()).filter(Boolean);
  for(const k of keys)await page.keyboard.down(k);await page.waitForTimeout(Math.min(5000,Math.max(0,Number(a.ms)||0)));for(const k of [...keys].reverse())await page.keyboard.up(k);};
 const simple=async s=>{const at=s.role?page.getByRole(s.role,{name:s.name,exact:true}):s.selector?page.locator(s.selector):null;
  if(s.action==='click')await at.click();else if(s.action==='press')await page.keyboard.press(s.key);else if(s.action==='hold')await holdKeys(s);else await page.waitForTimeout(Math.min(5000,Math.max(0,Number(s.ms)||0)));};
 // A tester's expression runs in the page. One that never returns (a loop whose condition never changes) blocks the page for
 // good and nothing can interrupt it: a check stood still for two hours on one. It is given EXPRESSION_MS, then the step fails
 // with the reason, nothing more touches the page, and the browser is closed.
 const ask=async expression=>{
  let timer;const late=new Promise((_,reject)=>{timer=setTimeout(()=>{stuck=true;reject(Error(`The expression did not return within ${EXPRESSION_MS/1000} s and the page no longer answers, so the test stopped here: it most likely loops without end (a loop whose condition never becomes false). Nothing after it ran. To advance a product by its own clock, step it a bounded number of times, or use the play action with step.`));},EXPRESSION_MS);});
  try{return await Promise.race([page.evaluate(expression),late]);}finally{clearTimeout(timer);}
 };
 const list=actions.slice(preparation);
 for(let i=0;i<list.length;i++){
  const a=list[i];
  if(Date.now()-began>TOTAL_MS){addError(report,`The test ran for ${Math.round(TOTAL_MS/60000)} minutes: the last ${list.length-i} action(s) were not run. Split it into shorter tests.`);break;}
  try{
   const loc=a.role?page.getByRole(a.role,{name:a.name,exact:true}):a.selector?page.locator(a.selector):null;
   switch(a.action){
    case 'click':await loc.click();break;
    case 'fill':await loc.fill(String(a.value));break;
    case 'press':await page.keyboard.press(a.key);break;
    case 'wait':await page.waitForTimeout(Math.min(5000,Math.max(0,Number(a.ms)||0)));break;
    case 'reload':await page.reload({waitUntil:'domcontentloaded'});break;
    case 'viewport':{const width=Number(a.width),height=Number(a.height);if(!Number.isInteger(width)||!Number.isInteger(height)||width<240||width>2560||height<200||height>1600)throw Error('Viewport must be 240–2560 × 200–1600');await page.setViewportSize({width,height});break;}
    case 'frames':{
     // The eye: N frames over ms (default 3000, at most 15000; every 250 ms by default, at least 100): the office measures what changed between them.
     const total=Math.min(15000,Math.max(500,Number(a.ms)||3000)),every=Math.min(total,Math.max(100,Number(a.every)||250,total/60));/* at most 60 frames: the window is honoured, the cadence gives */const files=[];const t0=Date.now();let k=0;
     while(Date.now()-t0<total&&k<60){const file=capture_path?capture_path.replace(/\.png$/,'')+`-s${report.steps.length}-f${String(k).padStart(2,'0')}.png`:null;/* one name per step: two frames steps in a call overwrote each other (Reed Run measurement, 23 December) */if(file){await page.screenshot({path:file,type:'png',timeout:5000});files.push(file.split('/').pop());}k++;const left=t0+k*every-Date.now();if(left>0)await page.waitForTimeout(left);}
     a.frames=files;a.frames_ms=Date.now()-t0;
     break;}
    case 'listen':{
     // Listen for ms (default 3000, at most 15000): what the page's audio graph sent to its outputs meanwhile.
     const ms=Math.min(15000,Math.max(500,Number(a.ms)||3000));await page.waitForTimeout(ms);
     a.sound=await page.evaluate(m=>window.__officeSound?window.__officeSound.read(m):{contexts:0,note:'no ear in this page'},ms);
     break;}
    case 'print':{
     // The page printed as the Print command prints it: Chromium's PDF of the whole document, kept beside the frame; page count from the PDF's page objects.
     await page.emulateMedia({media:'print'});
     const laid=await page.evaluate(()=>({figures:[...document.querySelectorAll('figure')].filter(f=>f.getClientRects().length).length,height:document.documentElement.scrollHeight,title:document.title}));
     const pdf=await page.pdf({format:'A4',printBackground:true,preferCSSPageSize:true,timeout:60000});
     await page.emulateMedia({media:null});
     const pages=(pdf.toString('latin1').match(/\/Type\s*\/Page(?![s\w])/g)||[]).length;
     if(capture_path){const file=capture_path.replace(/\.png$/,'')+'.pdf';await writeFile(file,pdf);a.file=file.split('/').pop();}
     a.pdf={pages,bytes:pdf.length,figures_in_print_layout:laid.figures,print_layout_height_px:laid.height};
     if(!pages)throw Error('The page printed to a PDF with no pages');
     break;}
    case 'media':if(!['reduce','no-preference'].includes(a.reducedMotion))throw Error('Use reducedMotion reduce or no-preference');else await page.emulateMedia({reducedMotion:a.reducedMotion});break;
    case 'hold':await holdKeys(a);break;
    // Play adaptively inside one page. Each browser_test starts on a fresh page, so a script cannot look and then act
    // across calls: a blind sequence either beats the boss or does not. repeat runs the previous `last` steps again, up
    // to `times` rounds, until `until` (an expression about the page) is true; the step fails if it never is.
    case 'repeat':{
     const last=Math.max(1,Math.min(6,Number(a.last)||1)),times=Math.max(1,Math.min(60,Number(a.times)||1)),again=list.slice(Math.max(0,i-last),i);
     if(again.length<last||again.some(s=>!['press','hold','wait','click'].includes(s.action)))throw Error(`repeat runs the previous ${last} press, hold, wait or click step(s) again: put them just before it`);
     if(a.until!==undefined&&(typeof a.until!=='string'||!a.until.trim()||a.until.length>12000))throw Error('until is a JavaScript expression about the page, for example "game.boss.hp<=0"');
     const started=Date.now();let rounds=0,reached=a.until?Boolean(await ask(a.until)):false;
     while(!reached&&rounds<times&&Date.now()-started<120000){for(const s of again)await simple(s);rounds++;if(a.until)reached=Boolean(await ask(a.until));}
     a.rounds=rounds;if(a.until){a.reached=reached;if(!reached)throw Error(`The condition was still false after ${rounds} more round(s)`);}
     break;}
    // Play by looking. At every step the page says which keys to hold now (`expression` returns key names joined by +,
    // or '' for none), the keyboard follows with real key events, and it goes on until `until` is true. A tester
    // finishes a game this way without knowing the route: follow, dodge, fire, from what the product's state shows.
    case 'play':{
     if(typeof a.expression!=='string'||!a.expression.trim()||a.expression.length>12000)throw Error('play needs expression: JavaScript about the page that returns the keys to hold now, joined by +, for example "(()=>{const s=window.__state();return (s.player.y>s.boss.y?\'ArrowUp\':\'ArrowDown\')+\'+Space\'})()"');
     if(typeof a.until!=='string'||!a.until.trim()||a.until.length>12000)throw Error('play needs until: a JavaScript expression about the page that is true when the play is over, for example "window.__state().screen===\'ending\'"');
     // With `step`, an expression that advances the product by its own clock ("__step(30)"), nothing waits: the keys
     // are held, the product is stepped, and a game of ten minutes is played in seconds, by the same rules.
     if(a.step!==undefined&&(typeof a.step!=='string'||!a.step.trim()||a.step.length>2000))throw Error('play step: a short JavaScript expression that advances the product by its own clock, for example "__step(30)"');
     // Stepped play looks often and each look costs a few milliseconds: a campaign of ten minutes at 10 ticks a look is 36,000 looks.
     const every=Math.max(30,Math.min(1000,Number(a.ms)||120)),most=Math.max(1,Math.min(a.step?60000:3000,Number(a.times)||(a.step?20000:1500))),started=Date.now();
     let held=[],steps=0,pressed=0,reached=Boolean(await ask(a.until));
     try{
      while(!reached&&steps<most&&Date.now()-started<300000){
       const want=String(await ask(a.expression)??'').split('+').map(k=>k.trim()).filter(Boolean);
       for(const k of held.filter(k=>!want.includes(k)))await page.keyboard.up(k);
       for(const k of want.filter(k=>!held.includes(k))){await page.keyboard.down(k);pressed++;}
       held=want;if(a.step)await ask(a.step);else await page.waitForTimeout(every);steps++;reached=Boolean(await ask(a.until));
      }
     }finally{if(!stuck)for(const k of [...held].reverse())await page.keyboard.up(k).catch(()=>{});}
     a.steps=steps;a.elapsed_ms=Date.now()-started;a.reached=reached;a.keys_pressed=pressed;if(!pressed)a.passive=true;   // it watched: nothing was done to the page
     if(!reached)throw Error(`The condition was still false after ${steps} step(s), ${Math.round((Date.now()-started)/1000)} s of play`);
     break;}
    case 'evaluate':case 'assert':{if(typeof a.expression!=='string'||a.expression.length>12000)throw Error('Provide a bounded browser expression');const actual=await ask(a.expression);a.actual=actual;if(a.action==='assert'&&JSON.stringify(actual)!==JSON.stringify(a.expected))throw Error(`Expected ${JSON.stringify(a.expected)}; actual ${JSON.stringify(actual)}`);break;}
    case 'storage':{const actual=await page.evaluate(key=>localStorage.getItem(key),String(a.key));a.actual=actual;if(Object.hasOwn(a,'expected')&&actual!==a.expected)throw Error(`Expected storage ${a.expected}; actual ${actual}`);break;}
    case 'visibility':{if(!['hidden','visible'].includes(a.value))throw Error('Use hidden or visible');await page.evaluate(value=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>value==='hidden'});Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>value});document.dispatchEvent(new Event('visibilitychange'));},a.value);a.simulated=true;break;}
    case 'drag':{
     // Real mouse events in steps: HTML5 drag and drop (dragstart/dragover/drop) and pointer-event drags both respond.
     if(!loc||typeof a.to!=='string'||!a.to)throw Error('drag needs selector (what to drag) and to (the drop target selector)');
     const share={before:.25,center:.5,after:.75}[a.position??'center'];if(share===undefined)throw Error('position is before, after or center');
     const target=page.locator(a.to).first();await loc.scrollIntoViewIfNeeded();
     if(await loc.evaluate((e,t)=>e===t||e.contains(t),await target.elementHandle({timeout:3000})))throw Error(`The drop target ${a.to} is the dragged element itself (its first match); name another element to drop onto`);
     const from=await loc.boundingBox(),onto=await target.boundingBox();if(!from||!onto)throw Error(`${from?'Drop target '+a.to:'Dragged element'} is not visible`);
     const x0=from.x+from.width/2,y0=from.y+from.height/2,x1=onto.x+onto.width/2,y1=onto.y+onto.height*share;
     await page.mouse.move(x0,y0);await page.mouse.down();await page.mouse.move(x0+4,y0+4);
     for(let i=1;i<=12;i++)await page.mouse.move(x0+(x1-x0)*i/12,y0+(y1-y0)*i/12);
     await page.waitForTimeout(50);await page.mouse.up();break;}
    case 'upload':{
     if(!loc)throw Error('upload needs selector: the file input, or the button that opens the file picker');
     let files;
     if(a.path==='@download'){const d=downloads.at(-1);if(!d)throw Error('No file has been downloaded yet: run a download step before upload with path @download');files={name:d.name,mimeType:d.mime,buffer:d.buffer};}
     else if(typeof a.file==='string'&&inside(uploadRoot,a.file))files=a.file;
     else throw Error('upload path must be a project file');
     if(await loc.evaluate(e=>e.tagName==='INPUT'&&e.type==='file'))await loc.setInputFiles(files);
     else{const [chooser]=await Promise.all([page.waitForEvent('filechooser',{timeout:3000}),loc.click()]);await chooser.setFiles(files);}
     a.uploaded=a.path==='@download'?downloads.at(-1).name:a.path;delete a.file;break;}
    case 'download':{
     if(!loc)throw Error('download needs selector (or role+name): what to click to start the download');
     const seen=refused.length,[d]=await Promise.all([page.waitForEvent('download',{timeout:5000}).catch(()=>null),loc.click()]);
     if(!d)throw Error(refused.length>seen?`The click requested ${[...new Set(refused.slice(seen))].join(', ')}, outside the project, which was refused; no download started`:'No download started within 5 s after the click');
     const u=new URL(d.url());
     // A link download bypasses request routing: the same scope applies here (page-made blob/data, the site, project files).
     if(!['blob:','data:'].includes(u.protocol)&&!sameSite(u)){await d.cancel();throw Error(`Download from ${u.origin==='null'?u.protocol:u.origin} is outside the project and was refused`);}
     const failure=await d.failure();if(failure)throw Error('Download failed: '+failure);
     const buffer=await readFile(await d.path()),binary=buffer.includes(0),text=binary?'':buffer.toString('utf8');
     const entry={name:d.suggestedFilename(),bytes:buffer.length,binary,text:text.slice(0,TEXT_LIMIT),truncated:text.length>TEXT_LIMIT,buffer,mime:binary?'application/octet-stream':'text/plain'};
     downloads.push(entry);
     a.download={name:entry.name,bytes:entry.bytes,...(binary?{binary:true}:{text:text.slice(0,2000),...(text.length>2000?{text_shown:2000}:{})})};
     if(Object.hasOwn(a,'value')&&!entry.text.includes(String(a.value)))throw Error(`The download ${entry.name} does not contain ${JSON.stringify(String(a.value))}`);
     break;}
    case 'visible':await loc.waitFor({state:'visible'});break;
    case 'text':{const actual=await loc.innerText();if(!actual.includes(String(a.value)))throw Error(`Expected ${a.value}; actual: ${actual}`);break;}
    case 'count':{const actual=await loc.count();if(actual!==a.value)throw Error(`Expected count ${a.value}; actual ${actual}`);break;}
    default:throw Error('Unknown action: '+a.action);
   }
   report.steps.push({...a,passed:true});await capture();
  }catch(e){delete a.file;report.steps.push({...a,passed:false,error:e.message});if(!stuck)await capture();break;}
 }
 if(!stuck){   // a page stuck in an expression answers nothing: what was measured before it is the report
  try{await page.waitForLoadState('load',{timeout:3000});}catch{addError(report,'Page resources did not finish loading within 3 seconds.');}
  await checkEmbeddedVisuals(page,report);await capture();
  report.pageText=await page.locator('body').innerText();
 }
 report.passed=report.steps.length===actions.length&&report.steps.every(s=>s.passed)&&!report.errors.length;
 report.limits='Browser actions and page-expression assertions, with screenshots. Init scripts run before application scripts on navigation/reload; registration and scenario setup are preparation, not behavioral verification. Visibility actions simulate the browser event; they do not establish OS background-tab scheduling. Passing scripts are not exhaustive coverage or a subjective visual-quality verdict.';
}catch(e){report.errors.push(e.message)}finally{await Promise.race([browser.close().catch(()=>{}),new Promise(done=>setTimeout(done,5000))]);}
report.passed=report.passed&&!report.errors.length;
report.coverage={browser_interaction:report.steps.some(s=>s.passed&&interactions.includes(s.action)),assertion:report.steps.some(s=>s.passed&&['assert','text','count','visible'].includes(s.action))};
if(report.passed&&(!report.coverage.browser_interaction||!report.coverage.assertion))report.review_hint='These checks passed. For application QA, the final passing browser_test must include click/drag/upload/download/fill/press/hold plus assert/text/count/visible before finish_review(pass). Use {"action":"press","key":"Enter"} for real keyboard input; evaluate with dispatchEvent does not count as a browser interaction. Document previews only require an assertion.';
process.stdout.write(JSON.stringify(report),()=>{if(stuck)process.exit(0);});   // a browser that would not close does not keep the test alive
