// The task board's columns (app.js builds the board). Two things live here:
// - `columnLayout`: how a column's post-its fit. A column shows its post-its at full size (3 by 6) while they fit; past
//   that they get smaller, down to MIN_SCALE, before the board pages; a column whose bottom holds the team-notes card
//   has less height.
// - `createBoardPanel`: a click on a column in the board view (its name sign or its area) lists that column's tasks in
//   a compact panel beside the board: id, title, owner with their colour, state badge and dependency hints, with the
//   count. A click on an entry opens the task; × or Escape closes the panel, and so does leaving the board view.
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

export const COLUMN_LABELS=['Backlog','To do','In progress','Review','Done','Cancelled'];
const STATE_LABELS={backlog:'Backlog',todo:'To do',ongoing:'In progress',review:'Review',done:'Done',cancelled:'Cancelled'};
// A full-size post-it is 0.59 × 0.37 m in a 0.65 × 0.43 m cell; a column is 2 m wide inside its dividers.
export const POSTIT={w:.59,h:.37,cellW:.65,cellH:.43},COLUMN_WIDTH=2,MIN_SCALE=.5;
const SCALES=[];for(let s=1;s>=MIN_SCALE-1e-9;s-=.05)SCALES.push(Math.round(s*100)/100);
const capacity=(s,height)=>Math.floor(COLUMN_WIDTH/(POSTIT.cellW*s)+1e-9)*Math.floor(height/(POSTIT.cellH*s)+1e-9);
// The largest scale at which `count` post-its fit in `height` metres, its grid and how many go on one page.
export function columnLayout(count,height){
 const scale=SCALES.find(s=>capacity(s,height)>=count)??MIN_SCALE,cols=Math.floor(COLUMN_WIDTH/(POSTIT.cellW*scale)+1e-9),rows=Math.floor(height/(POSTIT.cellH*scale)+1e-9);
 return {scale,cols,rows,perPage:Math.max(1,cols*rows)};
}
// Where post-it `i` of a page sits in its column: x from the column's centre, y from the top of the post-it area.
export function postitPlace(layout,i){const {scale,cols}=layout,col=i%cols,row=Math.floor(i/cols);return {dx:(col-(cols-1)/2)*POSTIT.cellW*scale,dy:-(row+.5)*POSTIT.cellH*scale};}

export function columnTasks(state,index){const key=state?.columns?.[index];return key?(state.tasks||[]).filter(t=>t.state===key):[];}
export function columnTitle(state,index){const n=columnTasks(state,index).length;return `${COLUMN_LABELS[index]} · ${n} task${n===1?'':'s'} · Click to list them`;}
const countText=n=>n?`${n} task${n===1?'':'s'}`:'No tasks';

// What a task waits for and what waits for it, from the board itself.
function dependencyHints(task,tasks){
 const byId=new Map(tasks.map(t=>[t.id,t])),needs=(task.dependencies||[]).map(id=>{const d=byId.get(id),state=d?.state;return `<span class="bc-dep ${state==='done'?'done':state==='cancelled'?'cancelled':'open'}" title="${esc(d?`#${id} ${d.title} · ${STATE_LABELS[state]||state}`:`#${id}`)}">#${id}${state==='done'?' ✓':state==='cancelled'?' ✕':''}</span>`;});
 const unblocks=tasks.filter(t=>(t.dependencies||[]).includes(task.id)&&t.state!=='cancelled').map(t=>`#${t.id}`);
 return [needs.length?`<span class="bc-deps">needs ${needs.join(' ')}</span>`:'',unblocks.length?`<span class="bc-deps">needed by ${esc(unblocks.join(' '))}</span>`:''].join('');
}

export function createBoardPanel({host,color=()=>'#bdc9bc',openTask,active=()=>true}){
 const panel=document.createElement('section');panel.id='board-column';panel.className='board-column';panel.hidden=true;panel.setAttribute('aria-labelledby','board-column-title');
 panel.innerHTML='<div class="board-column-head"><h2 id="board-column-title"></h2><span class="board-column-count"></span><button type="button" class="board-column-close" aria-label="Close the column list" title="Close (Esc)">×</button></div><ol class="board-column-list"></ol><p class="hint" hidden></p>';
 host.append(panel);
 const list=panel.querySelector('ol'),empty=panel.querySelector('.hint');
 let column=null,key='',state=null,watching=false;
 function render(){
  const tasks=columnTasks(state,column),next=JSON.stringify([column,tasks.map(t=>[t.id,t.title,t.owner,t.state,t.customer_status?.label,t.dependencies]),(state.tasks||[]).map(t=>[t.id,t.state,t.dependencies])]);
  if(next===key)return;key=next;const scroll=list.scrollTop;
  panel.querySelector('h2').textContent=COLUMN_LABELS[column];panel.querySelector('.board-column-count').textContent=countText(tasks.length);panel.dataset.column=String(column);panel.dataset.count=String(tasks.length);
  list.innerHTML=tasks.map(t=>`<li><button type="button" data-task="${t.id}"><span class="bc-line"><span class="bc-id">#${t.id}</span><span class="bc-title">${esc(t.title)}</span></span><span class="bc-meta"><span class="bc-owner" style="--owner:${esc(color(t.owner))}">${esc(t.owner)}</span><span class="bc-state" data-state="${esc(t.state)}">${esc(t.customer_status?.label||STATE_LABELS[t.state]||t.state)}</span>${dependencyHints(t,state.tasks||[])}</span></button></li>`).join('');
  list.hidden=!tasks.length;empty.hidden=!!tasks.length;empty.textContent='Nothing in '+COLUMN_LABELS[column]+'.';list.scrollTop=scroll;
 }
 // Leaving the board view closes the panel, whatever took the view away.
 function watch(){if(panel.hidden){watching=false;return;}if(!active())close();requestAnimationFrame(watch);}
 function open(index,current){
  state=current;if(column!==index)list.scrollTop=0;column=index;key='';panel.classList.toggle('left',index>=3);panel.hidden=false;render();
  if(!watching){watching=true;requestAnimationFrame(watch);}
 }
 function close(){if(panel.hidden)return;panel.hidden=true;column=null;key='';}
 function sync(current){state=current;if(!panel.hidden&&column!==null)render();}
 panel.querySelector('.board-column-close').onclick=close;
 list.addEventListener('click',e=>{const b=e.target.closest('[data-task]');if(b)openTask(Number(b.dataset.task));});
 document.addEventListener('keydown',e=>{if(e.key!=='Escape'||e.defaultPrevented||panel.hidden||document.querySelector('dialog[open]'))return;e.preventDefault();close();});
 return {open,close,sync,panel,get column(){return panel.hidden?null:column;}};
}
