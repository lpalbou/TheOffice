// Progressive task experiment history. Full records load only on request.
export function mountTaskExperiments(host, {projectId, taskId, fetcher=fetch}) {
 const panel=document.createElement('details'); panel.className='task-section';
 const title=document.createElement('summary');title.textContent='Experiment history · successes and failures';panel.append(title);
 const body=document.createElement('div');panel.append(body);host.append(panel);
 let offset=0, busy=false, loaded=false;
 async function read(params={}) {
  const response=await fetcher('/api/task-experiments?'+new URLSearchParams({project_id:projectId,task_id:String(taskId),...params}));
  const data=await response.json();if(!response.ok)throw new Error(data.error||'Could not read experiment history');return data;
 }
 async function load() {
  if(busy)return;busy=true;
  const loading=document.createElement('p');loading.textContent='Loading experiments…';body.append(loading);
  try {
   const data=await read({offset:String(offset),limit:'10'});loaded=true;
   if(!data.total){const empty=document.createElement('p');empty.textContent='No experiments recorded for this task yet.';body.append(empty);}
   for(const row of data.experiments){
    const item=document.createElement('details'),summary=document.createElement('summary');item.className='task-section';
    summary.textContent=`${row.time?new Date(row.time).toLocaleString():'Time not recorded'} · ${row.kind} · ${row.outcome} · ${row.agent||'Team'}`;item.append(summary);
    const description=document.createElement('p');description.textContent=row.summary||'Recorded observation';item.append(description);
    const button=document.createElement('button');button.type='button';button.textContent='Inspect exact experiment';item.append(button);
    button.onclick=async()=>{button.disabled=true;button.textContent='Loading…';try{const detail=await read({experiment_id:row.id});const pre=document.createElement('pre');pre.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-height:32rem;overflow:auto';pre.textContent=JSON.stringify(detail,null,2);item.append(pre);button.remove();}catch(error){button.textContent=error.message;button.disabled=false;}};
    body.append(item);
   }
   if(data.next_offset!==null&&data.next_offset!==undefined){offset=data.next_offset;const more=document.createElement('button');more.type='button';more.textContent='Older experiments';more.onclick=()=>{more.remove();load();};body.append(more);}
  }catch(error){const message=document.createElement('p');message.textContent=error.message;body.append(message);loaded=false;}
  finally{loading.remove();busy=false;}
 }
 panel.addEventListener('toggle',()=>{if(panel.open&&!loaded)load();});
 return panel;
}
