// The page polls a light office state (0350, light_state.py): runs without traces, teammates without histories, the
// newest events, and /api/state answers 304 when the page already has the current state. A test that rewrites the
// state it serves:
// - fetches the office's state with fetchState(route): the whole body, never a 304 (the page's If-None-Match is not
//   forwarded, so the test always has a state to edit);
// - passes the state it serves through the function serveLight(page) returns when it adds runs with traces or
//   teammates with histories: they become light records, and the routes serveLight installs answer /api/run and
//   /api/history with the full ones, as the office does. Other runs and teammates go to the office.
export function fetchState(route){const headers={...route.request().headers()};delete headers['if-none-match'];return route.fetch({headers});}
export async function serveLight(page){
 const runs=new Map(),histories=new Map();
 // A run is answered whole, whatever `after` asks: a test may rewrite a trace between polls, which the office never
 // does (it only appends), and a whole run is always a valid answer.
 await page.route(url=>url.pathname==='/api/run',route=>{
  const run=runs.get(new URL(route.request().url()).searchParams.get('id'));
  return run?route.fulfill({json:run}):route.fallback();
 });
 await page.route(url=>url.pathname==='/api/history',route=>{
  const url=new URL(route.request().url()),name=url.searchParams.get('agent'),history=histories.get(name);
  if(!history)return route.fallback();
  const after=Math.max(0,Math.min(Number(url.searchParams.get('after')||0),history.length));
  return route.fulfill({json:{agent:name,total:history.length,after,entries:history.slice(after)}});
 });
 return state=>{
  for(const run of state.runs||[])if(Array.isArray(run.trace)){runs.set(run.id,{...run,trace_length:run.trace.length});run.trace_length=run.trace.length;delete run.trace;}
  for(const agent of state.agents||[])if(Array.isArray(agent.history)){
   const history=agent.history;histories.set(agent.name,history);delete agent.history;
   Object.assign(agent,{history_length:history.length,history_tail:history.slice(-2),queued_entries:history.filter(h=>h.queued&&h.id).map(h=>h.id)});
  }
  return state;
 };
}
