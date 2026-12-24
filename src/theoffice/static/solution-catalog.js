// Published artifacts have different purposes. A runnable test is not the customer's application.
export function verificationProgram(task){
 const command=String(task.program?.command||'').toLowerCase(),title=String(task.title||'').toLowerCase();
 if(/(?:^|\s)(?:pytest|unittest|(?:cargo|npm|pnpm|yarn)\s+test)(?:\s|$)/.test(command))return true;
 if(/(?:^|\s)-m\s+(?:unittest|pytest|probes(?:\.|\s)|tests(?:\.|\s))/.test(command))return true;
 if(/(?:^|[\s/])(?:test_[\w.-]+|[\w.-]+_test|(?:probe|check|verify)[\w.-]*)\.(?:py|sh|js|mjs)(?:\s|$)/.test(command))return true;
 if(/(?:^|\s)(?:probes|tests)\//.test(command))return true;
 if(/(?:^|\s)--mock(?:\s|$)/.test(command))return true;
 if(/reply with exactly:\s*pong/i.test(command)&&/proof|smoke|mock.fallback/.test(title+' '+String(task.program?.instructions||'').toLowerCase()))return true;
 return false;
}
export function artifactKind(task){
 if(['design','document'].includes(task.deliverable_type))return 'documents';
 if(task.integration_candidate&&!verificationProgram(task))return 'solutions';
 if(task.audience==='internal'||task.accepted_by==='team'||(!task.preview&&verificationProgram(task)))return 'internal';
 return 'solutions';
}
const recent=t=>Date.parse(t.modified||t.created)||0;
const listed=t=>(t.preview||t.program)&&!t.escalation_for&&!t.peer_review&&t.state!=='cancelled'&&!t.superseded_by;
const internalAudience=t=>t.audience==='internal'||t.accepted_by==='team';
// What an application is opened by: its page, or its command when it has no page.
const entryOf=t=>t.preview?'page:'+t.preview:t.program?'program:'+String(t.program.command||''):'';

// The application's working copy: the live files, under the one task that stands for them.
// The team builds the product in increments it accepts itself, and every increment republishes the same entry (here
// index.html). The list used to offer that one live page many times over, under the titles of finished tasks filed as
// internal tools and of documents that borrowed the page to get a browser, and to offer nothing at all while the task
// Theo names as the integration had published nothing. It is one thing and it is listed once, as what it is.
// The entry is the named integration task's when it has published; otherwise the entry of the solution the customer
// was last given (the product as they know it); otherwise the entry at least two application
// tasks have published (a component preview or a helper program is published once); otherwise the page of the only
// finished application task that has one, unless an open task is publishing another page (then that spike is not the
// product). A page a design task publishes, or one under design/, is a design even when an application task shows it.
// The task standing for the entry is the named one, else the open task on it, else the latest finished one.
export function workingCopy(tasks,customerEntry=''){
 const designs=new Set(tasks.filter(t=>t.deliverable_type==='design'&&t.preview).map(t=>t.preview));
 const builds=tasks.filter(t=>listed(t)&&!['design','document'].includes(t.deliverable_type)&&!verificationProgram(t)&&!(t.preview&&(designs.has(t.preview)||t.preview.startsWith('design/'))));
 const named=builds.find(t=>t.integration_candidate),count=new Map();
 for(const t of builds)count.set(entryOf(t),(count.get(entryOf(t))||0)+1);
 const shared=[...count.keys()].filter(e=>count.get(e)>1).sort((a,b)=>count.get(b)-count.get(a)||b.startsWith('page:')-a.startsWith('page:'))[0];
 const pages=[...new Set(builds.filter(t=>t.state==='done'&&t.preview).map(entryOf))];
 const other=builds.some(t=>t.state!=='done'&&t.preview&&entryOf(t)!==pages[0]);
 const entry=named?entryOf(named):customerEntry||shared||(pages.length===1&&!other?pages[0]:'');
 if(!entry)return null;
 const on=builds.filter(t=>entryOf(t)===entry).sort((a,b)=>recent(b)-recent(a)||b.id-a.id);
 return {entry,task:named||on.find(t=>t.state!=='done')||on[0]};
}
export function solutionCatalog(tasks){
 const all=tasks.filter(listed),ordered=[...all].sort((a,b)=>recent(b)-recent(a)||b.id-a.id);
 // What the customer was given or is asked to accept keeps its own entry and title.
 const customer=ordered.filter(t=>artifactKind(t)==='solutions'&&!internalAudience(t));
 const copy=workingCopy(all,customer.length?entryOf(customer[0]):'');
 // No working copy beside a solution of the customer's that is itself open on that entry (it shows the live files), or
 // when the only task on the entry is the solution they accepted (it shows the build they accepted).
 const live=copy&&!customer.includes(copy.task)&&!customer.some(t=>t.state!=='done'&&entryOf(t)===copy.entry)?copy.task:null;
 // The same files under another task's name: earlier increments on the application's entry or on the entry of a
 // solution of the customer's, and documents that published such a page as their own. Never a design.
 const entries=new Set([...(copy?[copy.entry]:[]),...customer.map(entryOf)]),pages=new Set([...entries].filter(e=>e.startsWith('page:')).map(e=>e.slice(5)));
 const folded=t=>t!==live&&!customer.includes(t)&&t.deliverable_type!=='design'&&(entries.has(entryOf(t))||pages.has(t.preview));
 // Feedback on the working copy goes to work in progress. Sent to the finished increment that stands for it, it would
 // reopen that increment and block the task built on it: so the named integration task takes it even before it has
 // published, else an open application task that depends on the increment.
 const open=t=>!['done','cancelled'].includes(t.state)&&!t.escalation_for&&!t.peer_review&&!t.superseded_by;
 const feedbackTask=t=>t!==live||t.state!=='done'?t:tasks.find(x=>x.integration_candidate&&open(x))||tasks.find(x=>open(x)&&!['design','document'].includes(x.deliverable_type)&&(x.dependencies||[]).includes(t.id))||t;
 const kind=t=>t===live?'solutions':artifactKind(t);
 const label=t=>t===live?'Working copy':artifactLabel(t);
 const title=t=>t===live?'The application · live files, the team may be editing them':`#${t.id} · ${t.title}${t.state==='done'?'':' (work in progress)'}`;
 const rest=ordered.filter(t=>!customer.includes(t)&&!folded(t)&&t!==live);
 return {all,live,kind,label,title,feedbackTask,solutions:[...customer,...(live?[live]:[])],documents:rest.filter(t=>artifactKind(t)==='documents'),internal:rest.filter(t=>artifactKind(t)!=='documents')};
}
export function artifactLabel(task){
 const kind=artifactKind(task);return kind==='internal'?'Internal tool':kind==='documents'?(task.deliverable_type==='design'?'Design':'Document'):task.delivery_scope==='final'?'Final solution':'Solution';
}
