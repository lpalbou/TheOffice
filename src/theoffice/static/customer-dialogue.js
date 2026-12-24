// Customer-facing decisions: no rendering or 3D dependencies.
// The acceptance test is one screen for every result; these are its words per kind of result.
export function decisionBrief(task){
 const design=task.owner==='Ada'&&['design','document'].includes(task.deliverable_type);
 const final=task.delivery_scope==='final';
 const change='What should change? Describe what you saw and what you expected.';
 if(design)return {scopeLabel:'DESIGN PROPOSAL',acceptLabel:'Approve this design',title:'Does this look like the experience you want?',intro:'Ada has a visual proposal for you. Look through it, then decide.',change,acceptNote:'This approves the visual direction only: a copy is kept as the approved design, and the team builds and tests the application from it.',placeholder:'For example: make it brighter, simplify the screen, or use a more playful style.'};
 if(task.deliverable_type==='application')return final?
  {scopeLabel:'FINAL SOLUTION PROPOSAL',acceptLabel:'Accept final solution',title:'Is this the final solution you asked for?',intro:'Theo is proposing the integrated final solution for your project. Test it against the product acceptance criteria before accepting.',change,acceptNote:'This is final project acceptance. A frozen copy of the final solution is saved for you.',placeholder:'Describe any unmet requirement or behavior that prevents final acceptance.'}:
  {scopeLabel:'TASK RESULT · INTERMEDIATE',acceptLabel:'Accept task result',title:'Does this do what you wanted?',intro:'Theo is asking you to review this task result. This approval completes one task; final project acceptance is a separate decision.',change,acceptNote:'This accepts this task result only. A frozen copy is saved; the project is not declared finished.',placeholder:'Describe what this task result is missing or what should change.'};
 return {scopeLabel:'TASK RESULT',acceptLabel:'Accept task result',title:'Is this useful for what you’re trying to do?',intro:'The team has a result for you to look at. Check it, then decide.',change,acceptNote:'Your acceptance is recorded; the team finishes this task.',placeholder:'Tell us what is missing or what you would prefer.'};
}

export function deliveryReceipt(delivery,tasks=[]){
 const final=delivery.delivery_scope==='final',task=tasks.find(t=>t.id===delivery.task_id),remaining=tasks.filter(t=>!['done','cancelled'].includes(t.state));
 return {final,title:final?'Final solution accepted':'Task result accepted',eyebrow:final?'FINAL PROJECT ACCEPTANCE':'TASK APPROVAL RECORDED',
  taskTitle:delivery.task_title||task?.title||'Accepted task result',
  intro:final?'You accepted the final solution. Its frozen build is saved for you.':`You accepted task #${delivery.task_id}. This records acceptance of that result only.`,
  status:final?'Final solution accepted':'Task result accepted',
  progress:remaining.length?`${remaining.length} project task${remaining.length===1?' remains':'s remain'} open.`:final?'All project tasks are complete.':'Final project acceptance has not been requested.',
  packageTitle:final?'Your final solution':'Saved task result',downloadLabel:final?'Download final solution ↓':'Download task result ↓'};
}

// The result being tested is the task's current revision: change requests are numbered from 1, as the
// engine numbers them, so 0 means the first version and the customer's feedback becomes revision N+1.
export function decisionRevision(task){return (task.revisions||[]).length}

// The delivery note shortened to its bullet list (nested items and their continuation lines kept, code
// fences skipped). A note without bullets is shown whole.
export function deliveryPoints(text){
 const source=String(text||'').trim(),points=[];let fence=false,item=false;
 for(const line of source.split('\n')){
  if(/^\s*(```|~~~)/.test(line)){fence=!fence;item=false;continue}
  if(fence)continue;
  if(/^\s*([-*+]|\d+[.)])\s+\S/.test(line)){points.push(line);item=true;continue}
  if(item&&/^\s{2,}\S/.test(line)){points.push(line);continue}
  item=false;
 }
 return points.length?points.join('\n'):source;
}

// What the customer ticked while testing travels with the feedback, one line per acceptance criterion; the
// closing newline keeps the office's attachment line out of the last list item.
export function acceptanceFeedback(text,checks=[]){
 const body=String(text||'').trim();
 if(!checks.length)return body;
 return body+'\n\nAcceptance checklist:\n'+checks.map(c=>`- ${c.confirmed?'Confirmed':'Not confirmed'}: ${c.text}`).join('\n')+'\n';
}
