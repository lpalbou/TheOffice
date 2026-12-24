import assert from 'node:assert/strict';
import {projectStatus} from '../src/theoffice/static/project-status.js';
import {customerIssue} from '../src/theoffice/static/customer-issue.js';
const state=(tasks=[],extra={})=>({agents:[],tasks,attention:[],project:{},...extra});
for(const task of [
 {state:'review',review:{status:'failed'}},
 {state:'review',review:{status:'changes_requested'}},
 {state:'backlog',error:'Provider timed out'},
 {state:'ongoing'},
 {state:'review',team_hold:'Architect follow-up'},
])assert.equal(projectStatus(state([task])).kind,'blocked',JSON.stringify(task));
assert.equal(projectStatus(state([{state:'todo'},{state:'backlog'}])).kind,'queued');
assert.equal(projectStatus(state([{state:'cancelled',error:'Historical failure'},{state:'done',review:{status:'blocked'}}])).kind,'idle');
const product={id:10,state:'done',delivery_id:'build-10'},project={delivery_id:'build-10',deliveries:[{id:'build-10',task_id:10}]};
assert.equal(projectStatus(state([product],{project})).kind,'accepted');
assert.equal(projectStatus(state([{...product,state:'cancelled'}],{project})).kind,'idle');
assert.equal(projectStatus(state([{...product,state:'todo'}],{project})).kind,'queued');
assert.equal(projectStatus(state([product,{id:20,state:'review',team_hold:'Unrelated blocker'}],{project})).kind,'blocked');
assert.equal(projectStatus(state([],{attention:[{id:'q1',kind:'question'}]})).kind,'customer');
const working=projectStatus(state([{state:'backlog',error:'Stopped'}],{agents:[{busy:true}],attention:[{id:'q1',kind:'question'}]}));assert.equal(working.kind,'working');assert.match(working.detail,/answer Theo/);assert.equal(working.held.length,1);
const gameplay=customerIssue({design_contract:{task_id:1},review:{status:'changes_requested',defects:['Score does not increase when an invader is hit']}});assert(!JSON.stringify(gameplay).includes('match your approved design'));assert.match(gameplay.title,/changes/);
assert.match(customerIssue({error:'Provider timed out'}).title,/stopped/);
console.log('PASS: failed, interrupted, queued, accepted, reopened, cancelled, unrelated blocker, concurrent attention, and truthful issue summaries.');

assert.equal(projectStatus(state([],{runs:[{kind:'orchestration',status:'running'}]})).coordination,true);
assert.equal(projectStatus(state([],{runs:[{kind:'orchestration',status:'failed'}]})).kind,'idle');

assert.equal(projectStatus(state([{state:'todo',orchestration_recovery:{status:'held',reason:'dependency'}}])).kind,'blocked');
assert.equal(projectStatus(state([],{project:{kickoff_run_id:'kick',orchestration_recovery:{kickoff_run_id:'kick',status:'failed',reason:'kickoff'}},runs:[{id:'kick',status:'failed'}]})).projectIssue,true);

assert.equal(projectStatus(state([product],{project:{...project,kickoff_run_id:'new',orchestration_recovery:{status:'failed',kickoff_run_id:'old'}},runs:[{id:'new',status:'completed'}]})).kind,'accepted');
assert.equal(projectStatus(state([{state:'todo',version:2,orchestration_recovery:{status:'held',task_version:1,reason:'dependency'}}])).kind,'queued');

// A question of the customer's delegate is advisory: it is shown on her raised hand and the team does not wait for it.
const advisory={id:'question:c',kind:'question',agent:'Cleo',advisory:true};
assert.equal(projectStatus(state([],{attention:[advisory]})).kind,'idle');
assert.doesNotMatch(projectStatus(state([],{agents:[{busy:true}],attention:[advisory]})).detail,/answer Theo|result for you/);
assert.equal(projectStatus(state([],{attention:[advisory,{id:'question:t',kind:'question',agent:'Theo'}]})).title,'Theo has a question for you');
