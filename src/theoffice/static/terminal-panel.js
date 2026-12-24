// Owner sessions are bound to a project at creation, independent of the selected room.
const sessions=new Map();
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const keyFor=(projectId,lane)=>`office-terminal:${projectId}:${lane}`;
const remembered=key=>{try{return sessionStorage.getItem(key)}catch{return null}};
const remember=(key,id)=>{try{id?sessionStorage.setItem(key,id):sessionStorage.removeItem(key)}catch{}};
async function request(projectId,action,data={}){
 const r=await fetch('/api/terminal',{signal:AbortSignal.timeout(12000),method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_id:projectId,action,...data})});
 const j=await r.json();if(!r.ok||!j.ok){const error=Error(j.error||`Terminal HTTP ${r.status}`);error.status=r.status;throw error;}return j.result;
}
async function metadata(projectId,id){
 const r=await fetch('/api/terminal-session?'+new URLSearchParams({project_id:projectId,id}),{signal:AbortSignal.timeout(10000)});
 if(r.status===404)return null;const j=await r.json();if(!r.ok)throw Error(j.error||'Terminal unavailable.');return j;
}
function status(entry,text){entry.status.textContent=text;}
function fit(entry){
 if(!entry.node.isConnected||!entry.node.offsetWidth||entry.node.closest('[hidden]'))return;
 entry.fit.fit();const {cols,rows}=entry.term;
 if(entry.size===`${cols}:${rows}`)return;entry.size=`${cols}:${rows}`;
 request(entry.projectId,'resize',{id:entry.id,cols,rows}).catch(e=>status(entry,e.message));
}
async function stream(entry){
 while(!entry.disposed){
  try{
   const r=await fetch('/api/terminal-output?'+new URLSearchParams({project_id:entry.projectId,id:entry.id,after:entry.cursor}),{signal:entry.abort.signal});
   if(r.status===404){entry.running=false;entry.term.options.disableStdin=true;status(entry,'Session ended with the server. Start a new session.');remember(entry.key,null);return;}
   if(!r.ok)throw Error('Terminal connection unavailable.');
   const reader=r.body.pipeThrough(new TextDecoderStream()).getReader();let pending='';
   try{while(true){const {value,done}=await reader.read();if(done)break;pending+=value;
    let at;while((at=pending.indexOf('\n'))>=0){if(entry.disposed)return;const p=JSON.parse(pending.slice(0,at));pending=pending.slice(at+1);
     if(p.gap){entry.term.reset();entry.term.writeln('\x1b[33m[Older output exceeded the replay buffer.]\x1b[0m');}
     if(p.data){const raw=Uint8Array.from(atob(p.data),c=>c.charCodeAt(0));await new Promise(resolve=>{const done=()=>{entry.abort.signal.removeEventListener('abort',done);resolve();};entry.abort.signal.addEventListener('abort',done,{once:true});entry.term.write(raw,done);});}
     entry.cursor=p.next;
     if(!p.running){entry.running=false;entry.term.options.disableStdin=true;status(entry,`Shell ended${p.exit_code===null?'':` · exit ${p.exit_code}`}. Start a new session to continue.`);}
     else if(!entry.inputError)status(entry,'Connected · live workspace');
    }
   }}finally{await reader.cancel().catch(()=>{});}
   if(!entry.running)return;
  }catch(e){if(!entry.inputError)status(entry,'Reconnecting… '+e.message);}
  await delay(1500);
 }
}
async function flush(entry){
 if(entry.sending||!entry.running)return;
 entry.sending=true;
 try{while(entry.queue.length){
  const data=entry.queue[0],sequence=entry.sequence+1;let result,error;
  for(let attempt=0;attempt<3;attempt++){
   try{result=await request(entry.projectId,'input',{id:entry.id,data,sequence});break;}
   catch(e){error=e;await delay(300*(attempt+1));}
  }
  if(!result){entry.inputError=true;entry.term.options.disableStdin=true;status(entry,`Input acknowledgement lost: ${error.message} Use Reconnect to retry safely.`);return;}
  entry.sequence=result.sequence;entry.queue.shift();entry.inputError=false;entry.term.options.disableStdin=false;
 }}finally{entry.sending=false;}
}
function enqueue(entry,data){
 // Bound paste packets while preserving surrogate pairs and UTF-8 byte boundaries.
 let chunk='',bytes=0;for(const char of data){const n=new TextEncoder().encode(char).length;if(bytes+n>32000){entry.queue.push(chunk);chunk='';bytes=0;}chunk+=char;bytes+=n;}
 if(chunk){const last=entry.queue.length-1;if(last>=(entry.sending||entry.inputError?1:0)&&new TextEncoder().encode(entry.queue[last]+chunk).length<=32000)entry.queue[last]+=chunk;else entry.queue.push(chunk);}clearTimeout(entry.inputTimer);entry.inputTimer=setTimeout(()=>flush(entry),8);
}
async function make(key,projectId,meta){
 const {Terminal,FitAddon}=await import('./vendor/terminal.js');
 const node=document.createElement('section');node.className='owner-terminal';
 node.innerHTML='<div class="terminal-tools"><span role="status"></span><button data-terminal="interrupt">Ctrl-C</button><button data-terminal="clear">Clear</button><button data-terminal="reconnect">Reconnect</button><button data-terminal="end">End session</button></div><div class="terminal-canvas"></div>';
 const term=new Terminal({cursorBlink:true,fontFamily:'Menlo, Consolas, monospace',fontSize:14,scrollback:10000,allowProposedApi:false,theme:{background:'#101a20',foreground:'#e4ebe5',cursor:'#bbd5a3'}}),fitAddon=new FitAddon();term.loadAddon(fitAddon);
 const entry={key,projectId,id:meta.id,node,term,fit:fitAddon,status:node.querySelector('[role=status]'),sequence:meta.sequence,cursor:0,running:meta.running,queue:[],sending:false,abort:new AbortController()};
 term.open(node.querySelector('.terminal-canvas'));
 term.onData(data=>enqueue(entry,data));
 term.attachCustomKeyEventHandler(e=>{if(e.type==='keydown'&&(e.ctrlKey||e.metaKey)&&e.shiftKey&&e.code==='KeyC'){navigator.clipboard.writeText(term.getSelection()).catch(()=>{});return false;}return true;});
 node.querySelector('[data-terminal=interrupt]').onclick=()=>enqueue(entry,'\x03');
 node.querySelector('[data-terminal=clear]').onclick=()=>term.clear();
 node.querySelector('[data-terminal=reconnect]').onclick=()=>{entry.inputError=false;entry.term.options.disableStdin=false;flush(entry);term.focus();};
 node.querySelector('[data-terminal=end]').onclick=async()=>{try{await request(projectId,'close',{id:entry.id});entry.running=false;entry.term.options.disableStdin=true;status(entry,'Session ended. Start a new session to continue.');remember(key,null);}catch(e){status(entry,e.message);}};
 entry.observer=new ResizeObserver(()=>fit(entry));entry.observer.observe(node.querySelector('.terminal-canvas'));
 status(entry,'Connecting…');stream(entry);return entry;
}
// A solution never launches just because its tab is displayed. Expert opens only on an explicit tab click.
async function attach(host,{projectId,lane='expert',taskId,args='',start=false,restart=false}){
 const key=keyFor(projectId,lane);let entry=sessions.get(key);
 if(restart&&entry){try{await request(projectId,'close',{id:entry.id});}catch(e){if(e.status!==404)throw e;}entry.disposed=true;entry.abort.abort();entry.observer.disconnect();entry.term.dispose();entry.node.remove();sessions.delete(key);remember(key,null);entry=null;}
 if(!entry){
  let meta=null,id=remembered(key);
  if(id){meta=await metadata(projectId,id);if(!meta)remember(key,null);}
  if(!meta){if(!start)return null;meta=await request(projectId,'create',{mode:lane==='expert'?'expert':'solution',task_id:taskId,args});remember(key,meta.id);}
  entry=await make(key,projectId,meta);sessions.set(key,entry);
 }
 if(!host.isConnected)return entry;
 host.replaceChildren(entry.node);requestAnimationFrame(()=>{fit(entry);entry.term.focus();});return entry;
}
// Serialize attach/restart for a lane, including rapid repeated tab clicks while loading xterm.
const opening=new Map();
export function attachTerminal(host,options){
 const key=keyFor(options.projectId,options.lane||'expert'),previous=opening.get(key)||Promise.resolve();
 const pending=previous.catch(()=>{}).then(()=>attach(host,options));opening.set(key,pending);
 pending.finally(()=>{if(opening.get(key)===pending)opening.delete(key);}).catch(()=>{});return pending;
}
if(window.__officeSpatialTest)window.__officeSpatialTest.terminals=sessions;
