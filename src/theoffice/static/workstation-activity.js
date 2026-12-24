// Select only evidence recorded on this run; never substitute current files.
export function workstationActivity(run){
 const activity=recordedActivity(run);
 if(!run)return activity;
 const trace=Array.isArray(run.trace)?run.trace:[];
 // The agent's own words are the Session entries just above the Now entry; only the current tool request is repeated.
 const callIndex=trace.findLastIndex(e=>e.kind==='tool_call'),call=callIndex>=0?trace[callIndex]:null;
 return {...activity,
  toolRequest:call&&activity.kind!=='narrative'?{name:call.name,arguments:call.arguments}:null,
  computing:['running','queued'].includes(run.status),phase:run.activity||'Computing',step:run.steps||0};
}
function recordedActivity(run){
 if(!run)return {kind:'empty'};
 const trace=Array.isArray(run.trace)?run.trace:[];
 const pending=[],pairs=new Map(),terminal=['completed','failed','cancelled','stopped','interrupted'].includes(run.status);for(const e of trace){if(e.kind==='tool_call'){const group={call:e};pending.push(group);pairs.set(e,group)}else if(e.kind==='tool_result'){const i=pending.findIndex(g=>g.call.name===e.name&&(e.tool_call_id?g.call.tool_call_id===e.tool_call_id:!g.call.tool_call_id));const group=i<0?{}:pending.splice(i,1)[0];group.result=e;pairs.set(e,group)}}
 for(let i=trace.length-1;i>=0;i--){const entry=trace[i];
  if(['incomplete_model_turn','rejected_tool_calls'].includes(entry.kind))return {kind:'diagnostic',entry};
  if(entry.kind==='checkin')return {kind:'checkin',entry};
  if(['response','provider_reasoning'].includes(entry.kind)&&typeof entry.text==='string'&&entry.text.trim())return {kind:'narrative',label:entry.kind==='provider_reasoning'?'Provider reasoning':'Response',text:entry.text};
  if(!['tool_call','tool_result'].includes(entry.kind))continue;
  const {call,result}=pairs.get(entry)||{};
  const name=entry.name,path=call?.arguments?.path||'',error=typeof result?.text==='string'&&result.text.startsWith('ERROR:')?result.text:null;
  if(error)return {kind:'error',name,path,text:error};
  if(name==='browser_test'){let report;try{report=JSON.parse(result?.text)}catch{}const frame=run.browser_view,matching=result?!!report?.screenshot&&report.screenshot===frame?.image:frame?.status==='running';return {kind:'browser',frame:matching?frame:null,pending:!result&&!terminal,report:result?.text||null};}
  if(name==='write_file'){const content=call?.arguments?.content;return typeof content==='string'?{kind:'file',action:result?'Wrote':terminal?'Write requested':'Writing',path,text:content}:{kind:'waiting',text:'The recorded write does not include file content.'};}
  if(name==='edit_file'){const args=call?.arguments||{},lines=(v,mark)=>String(v??'').split('\n').map(l=>mark+l).join('\n');const change=typeof args.diff==='string'&&args.diff?args.diff:args.pattern?lines(args.pattern,'-')+'\n'+lines(args.replacement,'+'):args.start_line?`@@ lines ${args.start_line}-${args.end_line} @@\n`+lines(args.replacement,'+'):'';return {kind:'file',action:result?'Edited':terminal?'Edit requested':'Editing',path,text:change,codePath:path+'.diff'}}
  if(name==='read_file'){if(result&&typeof result.text==='string')return {kind:'file',action:'Read',path,text:result.text,readResult:true};return {kind:'waiting',text:terminal?'No file result was recorded.':path?'Reading '+path+' · awaiting the recorded result.':'Waiting for the recorded file result.'};}
  return {kind:'tool',name,pending:!result&&!terminal,missing:!result&&terminal,text:result?.text??null};
 }
 return run.error?{kind:'error',name:'Run',text:run.error}:{kind:'empty'};
}
