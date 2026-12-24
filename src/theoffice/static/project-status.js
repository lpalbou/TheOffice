// Execution truth, independent from room animation.
import {roomSummary,isPaused,pausedDetail} from './room-pause.js';
export function projectStatus(state){
 const active=state.agents.filter(a=>a.busy||a.target||a.partner);
 const pending=state.tasks.filter(t=>!['done','cancelled'].includes(t.state));
 const recoveryHeld=t=>['held','failed'].includes(t.orchestration_recovery?.status)&&t.orchestration_recovery.task_version===t.version;
 const held=pending.filter(t=>recoveryHeld(t)||t.team_hold||['blocked','failed','changes_requested'].includes(t.review?.status)||(['backlog','review'].includes(t.state)&&t.error)||(!active.length&&t.state==='ongoing'));
 const attention=(state.attention||[]).filter(i=>!i.advisory);   // a question of the customer's delegate is advisory: the team does not wait for it
 const question=attention.some(i=>i.kind==='question');
 const kickoff=state.project?.kickoff_run_id&&state.runs?.find(r=>r.id===state.project.kickoff_run_id);
 const startupRecovery=state.project?.orchestration_recovery;
 const currentStartupRecovery=startupRecovery?.kickoff_run_id===kickoff?.id&&!!kickoff;
 const projectIssue=!!kickoff&&['failed','interrupted','stopped'].includes(kickoff.status)&&(!state.tasks.length||(currentStartupRecovery&&['held','failed'].includes(startupRecovery.status)));
 const startupError=(currentStartupRecovery&&startupRecovery.error)||kickoff?.error||'';
 const startupTimeout=/timed?\s*out|timeout/i.test(startupError);
 const startupDetail=startupTimeout?'The model service took too long to respond. Open for the recovery status and restart options.':'The team could not finish starting this project. Open for the recorded problem and next step.';
 const recoveryDetail='Nothing is needed from you. Open to see what happened and what the team is doing.';
 const recovery=state.meetings?.find(m=>['verification_recovery','orchestration_recovery'].includes(m.kind));
 const candidate=state.project?.deliveries?.find(d=>d.id===state.project.delivery_id);
 const delivery=candidate&&state.tasks.some(t=>t.id===candidate.task_id&&t.state==='done'&&t.delivery_id===candidate.id)?candidate:null;
 // A paused room says so first: nothing new starts there until the owner resumes it.
 if(isPaused(roomSummary(state,state.project?.id)))return {kind:'paused',title:'This room is paused',detail:pausedDetail(state.agents.filter(a=>a.busy).length),held,active,delivery,paused:true};
 if(recovery)return {kind:'working',title:'The team is resolving an issue',detail:`${recovery.a} and ${recovery.b} ${recovery.status==='waiting'?'are scheduled to meet':recovery.status==='arriving'?'are heading to the meeting table':'are meeting'} to agree on a repair and how to check it.`,held,active,delivery,recovery};
 if(state.runs?.some(r=>r.kind==='orchestration'&&['queued','running'].includes(r.status)))return {kind:'working',title:'Theo is getting the team back on track',detail:'He is checking the stalled handoff and choosing the next team action.',held,active,delivery,coordination:true};
 if(active.length)return {kind:'working',title:`${active.length} teammate${active.length===1?' is':'s are'} working`,detail:question?'Work under way finishes; nothing new starts until you answer Theo.':attention.length?'The team is working, and Theo has a result for you.':held.length?'Work continues; the team is also handling a problem.':'The team is progressing on your project.',held,active,delivery};
 if(attention.length)return {kind:'customer',title:question?'Theo has a question for you':'Theo has a result for you',detail:question?'The team waits for your answer. Look for his raised hand.':'Look for his raised hand and highlighted nameplate.',held,active,delivery};
 if(projectIssue||held.length)return {kind:'blocked',title:projectIssue?'The project could not start':'The team is handling a problem',detail:projectIssue?startupDetail:recoveryDetail,held,active,delivery,projectIssue,startupError,startupTimeout};
 if(delivery&&!pending.length)return {kind:'accepted',title:delivery.delivery_scope==='final'?'✓ Final solution accepted':'✓ Task result accepted',detail:delivery.delivery_scope==='final'?'Your final solution is saved. Open it or download it.':'Your task result is saved. Final project acceptance has not been requested.',delivery,held,active};
 return {kind:pending.length?'queued':'idle',title:pending.length?'Work is waiting in the team’s queue':'The team is available',detail:pending.length?'No agents are running right now. Open the task board to see the waiting work.':'There is no active work or pending customer decision.',held,active,delivery};
}
