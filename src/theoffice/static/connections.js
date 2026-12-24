// The Connections dialog: this room's model first, then the shared endpoint pool.
//
// "This room's model" is the room's routing: the endpoint, model, reasoning and turn limit every teammate uses unless
// their profile says otherwise (the project's model configuration, saved through /api/settings with the project scope;
// with no project open, the installation's defaults for new rooms). Under it, one row per teammate with the routing the
// teammate actually runs on and a way into the teammate's profile, where an override is set.
//
// The endpoint pool lists every shared endpoint as a folded panel (folded when the dialog opens); a panel holds what an
// endpoint card always held: Refresh, Edit endpoint and the per-model input context. One compact form adds an endpoint
// below the pool; Edit moves that same form under the endpoint it edits, prefilled with everything the office reports
// (name, URL, whether a key is saved, simultaneous calls), and Cancel or "Add new instead" moves it back.
//
// While the dialog is open it follows the polled state: the panels, the teammate rows and, while it holds no unsaved
// change and no save or test is running, the room model form are rendered again when what they show changes. Open
// panels stay open across those renders (and across a return from a teammate's profile), and no poll ever renders the
// endpoint editor, so its draft survives.
import {modelSelectorMarkup,mountModelSelector} from './model-select.js';
import {contextSettings,bindContextSettings} from './context-settings.js';

const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const field=(label,id,value='',type='text')=>`<label class="field">${label}<input id="${id}" type="${type}" value="${esc(value)}"></label>`;

// What a teammate runs on, as the engine's run_config resolves it: every routing field the profile leaves empty comes
// from the room. `own` names the fields the profile sets.
export function agentRoute(agent,config){
 const endpointId=agent.endpoint_id||config.endpoint_id,endpoint=(config.endpoints||[]).find(e=>e.id===endpointId);
 const own=[agent.endpoint_id&&'endpoint',agent.model&&'model',agent.reasoning&&'reasoning',agent.turn_limit!=null&&'turn limit'].filter(Boolean);
 return {endpointId,endpoint,model:agent.model||config.model,reasoning:agent.reasoning||config.reasoning,turns:agent.turn_limit??config.turn_limit??50,own};
}

// The office reports whether it holds a key for the room's endpoint (has_key) and remembers an endpoint that refused
// discovery without one (auth_required, cleared when the endpoint is saved again). It reports nothing for the others.
export function keyHint(endpoint,config){
 const room=endpoint.id===config.endpoint_id;
 if(endpoint.has_key===true||(room&&config.has_key))return {kind:'set',text:'Key available',title:'A key is available for this endpoint. Keys entered in Connections are saved locally and restored after restarts.'};
 if(endpoint.auth_required)return {kind:'needed',text:'Needs a key',title:'This endpoint refused model discovery without a key. Edit the endpoint to enter one.'};
 if(endpoint.has_key===false)return {kind:'none',text:'No key',title:'The office holds no key for this endpoint; enter one with Edit endpoint if the server needs it.'};
 if(room)return {kind:'none',text:'No key',title:'The office holds no key for this endpoint.'};
 return {kind:'unknown',text:'Key unknown',title:'The office reports the key of the room’s endpoint only.'};
}

export function endpointPanel(endpoint,index,config,agents,open){
 const limit=endpoint.max_concurrent_requests??(config.endpoint_concurrency_version?null:1);
 const installation=config.scope==='installation',room=endpoint.id===config.endpoint_id,key=keyHint(endpoint,config),count=endpoint.models.length;
 const users=installation?[]:agents.filter(a=>agentRoute(a,config).endpointId===endpoint.id).map(a=>a.name);
 const usage=installation?(room?'New rooms start on this endpoint.':''):users.length?'Used in this room by '+users.join(', ')+'.':'No teammate in this room uses it.';
 return `<details class="endpoint-card" data-endpoint="${esc(endpoint.id)}"${open?' open':''}><summary><span class="endpoint-symbol">${String(index+1).padStart(2,'0')}</span><span class="endpoint-title"><b>${esc(endpoint.name)}</b><span class="endpoint-url">${esc(endpoint.base_url)}</span></span><span class="endpoint-facts">${room?`<span class="badge" data-room-default>${installation?'New-room default':'Room default'}</span>`:''}<span class="endpoint-concurrency" data-endpoint-queue="${esc(endpoint.id)}">${limit==null?'Endpoint managed':esc(limit)+' concurrent calls'}</span><span class="endpoint-count">${count?`${count} available model${count===1?'':'s'}`:'No models discovered'}</span><span class="endpoint-key" data-key="${key.kind}" title="${esc(key.title)}">${key.text}</span></span><i aria-hidden="true">⌄</i></summary><div class="endpoint-body"><div class="endpoint-bottom"><span class="hint">${esc(usage)}</span><div class="endpoint-actions"><button type="button" data-discover="${esc(endpoint.id)}">↻ Refresh</button><button type="button" data-edit-endpoint="${esc(endpoint.id)}">Edit endpoint</button></div></div>${contextSettings(endpoint,esc)}<p class="hint" id="endpoint-status-${esc(endpoint.id)}" role="status"></p></div></details>`;
}

export function roomAgentRows(agents,config){
 return agents.map(a=>{
  const r=agentRoute(a,config),unavailable=r.endpoint&&r.endpoint.models.length&&!r.endpoint.models.includes(r.model);
  const route=[r.endpoint?.name||'Endpoint missing from Connections',r.model,'reasoning '+r.reasoning,r.turns+' turns'].map(part=>`<span>${esc(part)}</span>`).join(' · ');
  return `<li class="room-agent" data-room-agent="${esc(a.name)}" data-own="${r.own.length?'true':'false'}"><i style="background:${esc(a.color)}" aria-hidden="true"></i><span class="room-agent-name"><b>${esc(a.name)}</b><small>${esc(a.role)}</small></span><span class="room-agent-route">${route}${unavailable?`<small class="room-agent-warning">${esc(r.endpoint.name)} does not offer this model</small>`:''}</span><span class="room-agent-source">${r.own.length?`<span class="badge">Own ${esc(r.own.join(', '))}</span>`:'Uses the room’s model'}</span><button type="button" data-agent-profile="${esc(a.name)}">${r.own.length?'Edit override…':'Override…'}</button></li>`;
 }).join('');
}

// Everything each part of the dialog shows, so a poll renders a part again only when its content changed. The pool
// leaves out the input context choices: a choice saves in place and its row keeps its "Saved" status.
function contentKeys(state){
 const c=state.config,endpoints=c.endpoints||[],agents=state.agents||[];
 return {
  pool:JSON.stringify([c.endpoint_concurrency_version,c.scope,c.endpoint_id,c.has_key,endpoints.map(e=>[e.id,e.name,e.base_url,e.models,e.auth_required,e.has_key,e.model_context_capacities,e.model_limits,e.learned_input_budgets,e.max_concurrent_requests]),agents.map(a=>[a.name,a.endpoint_id])]),
  agents:JSON.stringify([c.endpoint_id,c.model,c.reasoning,c.turn_limit,endpoints.map(e=>[e.id,e.name,e.models]),agents.map(a=>[a.name,a.role,a.color,a.endpoint_id,a.model,a.reasoning,a.turn_limit])]),
  room:JSON.stringify([c.endpoint_id,c.model,c.reasoning,c.turn_limit,endpoints.map(e=>[e.id,e.name,e.models,e.model_contexts,e.model_context_capacities,e.model_limits]),c.model_capabilities]),
 };
}

export function createConnections({getState,api,poll,openModal,toast,handle,modalEpoch,openProfile}){
 const $=id=>document.getElementById(id),openPanels=new Set();let view=null;
 // keep: the same dialog shown again (after a teammate's profile), so open panels stay open.
 // focus: 'room-model' or 'room-agents' scrolls there. discover: find the room endpoint's models when none are known,
 // as the model defaults always did when opened from the power unit, Room settings or the startup dialog.
 function show({keep=false,focus='',discover=false}={}){
  const state=getState();
  if(!state?.config)return toast('Connecting to the office. Connections will be available shortly.');
  if(state.project&&!state.config.scope)return toast('Project settings will be available after the server update.');
  if(!keep)openPanels.clear();
  const installation=state.config.scope==='installation',projectId=state.project?.id??'__installation__';
  openModal('Connections',`<section id="room-model" class="room-model" aria-labelledby="room-model-title"><div class="section-kicker">${installation?'NO ROOM OPEN':'THIS ROOM'}</div><h3 id="room-model-title">${installation?'Default for new rooms':'This room’s model'}</h3><p class="hint">${installation?'A new room starts with this model. Every teammate uses it unless their profile says otherwise.':'Every teammate uses this unless their profile says otherwise.'}</p><div id="room-model-form"></div>${installation?'':'<ul id="room-agents" class="room-agents" aria-label="Each teammate’s model"></ul>'}</section><section class="endpoint-pool" aria-label="Endpoint pool"><div class="connection-intro"><div><div class="section-kicker">ENDPOINT POOL</div><p>Shared across all rooms. Add or edit endpoints at any time, including while teams are working. Open an endpoint to refresh its models, edit it or choose each model’s input context.</p></div></div><div id="endpoint-list"></div><section id="endpoint-editor" class="endpoint-editor"></section></section>`,'SHARED CONNECTIONS');
  const epoch=modalEpoch(),editor=$('endpoint-editor'),list=$('endpoint-list'),form=$('room-model-form'),agentList=$('room-agents');
  const valid=()=>modalEpoch()===epoch&&editor.isConnected;
  let editorRevision=0,dirty=false,busy=0,editing='';const shown={};const pool=editor.parentElement;
  // The form sits under the card it edits, or below the pool when it adds; it is moved, never re-rendered, so a draft survives.
  const place=()=>{const card=editing&&[...list.querySelectorAll('details[data-endpoint]')].find(d=>d.dataset.endpoint===editing);if(card)card.after(editor);else pool.append(editor);};
  editor.addEventListener('input',()=>editorRevision++);
  for(const type of ['input','change'])form.addEventListener(type,()=>{dirty=true;});

  const mountRoom=(autoDiscover=false)=>{
   const c=getState().config;dirty=false;shown.room=contentKeys(getState()).room;
   form.innerHTML=modelSelectorMarkup('defaults')+`<div class="room-model-foot">${field('Maximum turns per run (1–1000)','turn-limit',c.turn_limit??50,'number')}<div class="actions"><button type="button" id="test-connection">Save & test</button><button type="button" id="save-connection" class="primary">${installation?'Save default for new rooms':'Save room model'}</button></div></div><p id="test-result" class="hint" role="status"></p>`;
   const selector=mountModelSelector({prefix:'defaults',getState,api,poll,endpointId:c.endpoint_id,model:c.model,reasoning:c.reasoning,autoDiscover});
   // The room's settings only: an agent's own endpoint, model, reasoning or turn limit is never sent here.
   const save=async()=>{busy++;try{await api('settings',{project_id:projectId,...selector.value(),turn_limit:Number($('turn-limit').value)});await poll();}finally{busy--;}if(!valid())return false;mountRoom();return true;};
   $('save-connection').onclick=handle(async()=>{if(!await save())return;$('test-result').textContent=installation?'Saved as the default for new rooms.':'Saved for this room. Each teammate uses it from their next run, except what their own profile sets.';toast(installation?'Default for new rooms saved':'Room model saved');});
   $('test-connection').onclick=handle(async()=>{if(!await save())return;const result=$('test-result'),live=()=>valid()&&result.isConnected;result.textContent='Testing…';busy++;try{const text=await api('test',{project_id:projectId});if(live())result.textContent=text;}catch(e){if(live())result.textContent=e.message;}finally{busy--;}});
  };

  const renderAgents=()=>{
   const s=getState();shown.agents=contentKeys(s).agents;if(!agentList)return;
   agentList.innerHTML=roomAgentRows(s.agents||[],s.config);
   agentList.querySelectorAll('[data-agent-profile]').forEach(b=>b.onclick=()=>openProfile(b.dataset.agentProfile));
  };

  const renderPool=()=>{
   const s=getState(),c=s.config,endpoints=c.endpoints||[];shown.pool=contentKeys(s).pool;
   if(list.contains(editor))pool.append(editor);
   list.innerHTML=endpoints.map((e,i)=>endpointPanel(e,i,c,s.agents||[],openPanels.has(e.id))).join('')||'<p class="hint">No saved endpoints yet. Add your first provider below.</p>';
   place();
   list.querySelectorAll('details[data-endpoint]').forEach(d=>d.addEventListener('toggle',()=>{if(d.open)openPanels.add(d.dataset.endpoint);else openPanels.delete(d.dataset.endpoint);}));
   bindContextSettings(list,endpoints,async data=>{const saved=await api('endpoint',data);if(Object.entries(data.model_contexts||{}).some(([model,value])=>saved.model_contexts?.[model]!==value))throw Error('The server has not loaded context presets yet. Please retry after the server update.');await poll();if(data.reset_budget_model)toast('Learned input budget reset.');},valid);
   list.querySelectorAll('[data-edit-endpoint]').forEach(b=>b.onclick=()=>{edit(getState().config.endpoints.find(e=>e.id===b.dataset.editEndpoint));editor.scrollIntoView({block:'nearest',behavior:'smooth'});});
   list.querySelectorAll('[data-discover]').forEach(b=>b.onclick=handle(async()=>{
    const id=b.dataset.discover,status=()=>$('endpoint-status-'+id);b.disabled=true;status().textContent='Discovering models…';
    try{const models=await api('models',{project_id:projectId,id});await poll();if(valid()&&status())status().textContent=`Discovered ${models.length} model${models.length===1?'':'s'}.`;}
    catch(err){if(valid()&&status())status().textContent=err.message;}
    finally{b.disabled=false;}
   }));
  };

  const syncQueues=()=>list.querySelectorAll('[data-endpoint-queue]').forEach(node=>{const e=getState().config.endpoints.find(e=>e.id===node.dataset.endpointQueue);if(!e)return;const q=e.inference_queue;node.textContent=q?`${q.active} slots in use · ${q.queued} queued · ${q.limit==null?'endpoint managed':'limit '+q.limit}`:(e.max_concurrent_requests==null?(getState().config.endpoint_concurrency_version?'Endpoint managed':'1 concurrent call'):e.max_concurrent_requests+' concurrent calls');});
  const edit=e=>{if(!valid())return;editorRevision++;editing=e?.id||'';editor.classList.toggle('editing',!!e);place();
   const c=getState().config,limit=e?(e.max_concurrent_requests??(c.endpoint_concurrency_version?null:1)):null,key=e&&keyHint(e,c);
   const token=!e?'Optional · saved locally':key.kind==='set'?'Key saved · leave blank to keep':key.kind==='needed'?'Required by this endpoint':key.kind==='none'?'No key saved · optional':'Leave blank to keep the current key';
   editor.innerHTML=`<div class="editor-heading"><div><div class="section-kicker">${e?'EDIT CONNECTION':'ADD A CONNECTION'}</div><h3>${e?esc(e.name):'OpenAI-compatible endpoint'}</h3></div>${e?'<button type="button" id="new-endpoint">＋ Add new instead</button>':''}</div>`+`<div class="editor-grid"><label class="field">Name<input id="endpoint-name" value="${esc(e?.name||'')}" placeholder="e.g. TheForge"></label><label class="field">Base URL<input id="endpoint-url" value="${esc(e?.base_url||'')}" placeholder="http://localhost:1234/v1"></label>`+`<label class="field">Token<input id="endpoint-token" type="password" autocomplete="off" placeholder="${esc(token)}" title="${esc(token)}"></label>`+`<label class="field">Simultaneous calls<span class="concurrency-choice"><select id="endpoint-concurrency-mode"><option value="managed">Endpoint managed</option><option value="limit">Limit to</option></select><input id="endpoint-concurrency" type="number" min="1" step="1" value="${limit??''}" aria-label="Simultaneous model calls"></span></label></div>`+`<div class="editor-foot"><p class="hint">One queue per endpoint, shared by its rooms and models; a new limit applies to waiting calls at once. Tokens stay on this machine.</p><div class="actions">${e?'<button type="button" id="cancel-endpoint">Cancel</button>':''}<button id="save-endpoint" class="primary">${e?'Save changes':'Add & discover models'}</button></div></div>`+`<p id="endpoint-save-status" class="hint" role="status">${c.endpoint_concurrency_version?'':'Backend update pending: the running server still uses its old capacity policy. Restart it when ready to load the new endpoint controls.'}</p>`;
   const mode=$('endpoint-concurrency-mode'),count=$('endpoint-concurrency');
   // The number is the setting (empty = endpoint managed); the choice shows it and switches it.
   const sync=()=>{const limited=count.value.trim()!=='';mode.value=limited?'limit':'managed';count.required=limited;count.classList.toggle('inactive',!limited);};
   mode.onchange=()=>{if(mode.value==='managed')count.value='';else{if(!count.value)count.value='1';count.focus();}sync();};count.addEventListener('input',sync);sync();
   if($('new-endpoint'))$('new-endpoint').onclick=()=>edit();if($('cancel-endpoint'))$('cancel-endpoint').onclick=()=>edit();
   $('save-endpoint').onclick=handle(async()=>{if(!$('endpoint-concurrency').reportValidity())return;const button=$('save-endpoint'),generation=editorRevision;const validSave=()=>valid()&&generation===editorRevision&&button.isConnected;button.disabled=true;let saved;try{$('endpoint-save-status').textContent='Saving connection…';const data={id:e?.id,name:$('endpoint-name').value,base_url:$('endpoint-url').value,max_concurrent_requests:$('endpoint-concurrency').value.trim()===''?null:Number($('endpoint-concurrency').value)};if($('endpoint-token').value)data.api_key=$('endpoint-token').value;const capacityOnly=e&&data.name===e.name&&data.base_url.replace(/\/$/,'')===e.base_url&&!data.api_key;saved=await api('endpoint',capacityOnly?{id:e.id,max_concurrent_requests:data.max_concurrent_requests}:data);if(saved.max_concurrent_requests!==data.max_concurrent_requests)throw Error('The server has not loaded the endpoint capacity update. Restart it before saving this setting.');openPanels.add(saved.id);await poll();if(!validSave())return;if(capacityOnly){$('endpoint-save-status').textContent=data.max_concurrent_requests==null?'Saved · endpoint-managed concurrency.':'Saved · '+data.max_concurrent_requests+' concurrent queries for this endpoint.';toast('Endpoint capacity saved.');return;}$('endpoint-save-status').textContent='Discovering available models…';await api('models',{project_id:projectId,id:saved.id});await poll();if(!validSave())return;edit();toast('Connection saved. Models are ready in agent profiles.');}catch(err){if(!validSave())return;if(saved){edit(saved);$('endpoint-save-status').textContent='Connection saved, but model discovery failed: '+err.message;}else $('endpoint-save-status').textContent=err.message;}finally{button.disabled=false;}});
  };

  view={epoch,valid,refresh(){if(!valid())return;const k=contentKeys(getState());if(k.pool!==shown.pool)renderPool();syncQueues();if(k.agents!==shown.agents)renderAgents();if(!dirty&&!busy&&k.room!==shown.room)mountRoom();}};
  mountRoom(discover);renderAgents();renderPool();syncQueues();edit();
  if(focus){$(focus)?.scrollIntoView({block:'start'});if(focus==='room-model')$('defaults-endpoint')?.focus({preventScroll:true});}
 }
 // Called after every applied poll: the open Connections dialog follows the office state.
 function refresh(){if(view?.valid())view.refresh();}
 return {show,refresh};
}
