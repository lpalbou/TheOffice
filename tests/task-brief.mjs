import assert from 'node:assert/strict';
import {taskBrief,taskNextStep,taskRequirements,ownedPaths,ownsPath} from '../src/theoffice/static/task-brief.js';
import {decisionBrief,decisionRevision,deliveryPoints,acceptanceFeedback} from '../src/theoffice/static/customer-dialogue.js';
const task={id:3,context:'Build a shooter with score and lives',problem:'Support keyboard controls',review_instructions:'Check start and retry',dependencies:[1,99],solution:'Older work',review:{status:'blocked',summary:'Game over needs checking'}};
const html=taskBrief(task,[{id:1,title:'Design <approved>',state:'review'}],[{task_id:3,kind:'task',status:'completed',result:'Added playable game'},{task_id:3,agent:'Riley',status:'running',activity:'Checking gameplay'}]);
for(const text of ['Build a shooter','keyboard controls','Check start and retry','Added playable game','Checking gameplay','Game over needs checking','Design &lt;approved&gt;','Task #99 is unavailable'])assert.ok(html.includes(text),text);
assert.ok(!html.includes('Older work'));
assert.ok(!taskBrief({id:2},[],[]).includes('What this work is for'));
const long=taskBrief({id:4,context:'Word '.repeat(300)},[],[]);assert.ok(long.includes('Read full note'));
console.log('Task brief tests passed');

assert.match(taskNextStep({id:3,state:'todo',owner:'Linus',dependencies:[1]},[{id:1,title:'Design',state:'review'}],[]).message,/Waiting for #1 Design/);
assert.equal(taskNextStep({id:3,state:'review',review:{status:'pending'}},[],[]).owner,'Riley');

assert.equal(taskNextStep({id:3,state:'done',dependencies:[1],revisions:[{status:'implementing'}]},[],[{task_id:3,status:'running'}]),null);
assert.equal(taskNextStep({id:3,state:'todo',version:2},[],[{task_id:3,task_version:1,status:'running',agent:'Ada'}]),null);
assert.ok(!taskBrief({id:3,state:'cancelled'},[],[{task_id:3,status:'running',agent:'Ada',activity:'Writing'}]).includes('Happening now'));
const reviewed={id:1,state:'review',audience:'internal',review:{status:'complete',verdict:'pass',source_files:{}}};
assert.equal(taskNextStep({id:3,state:'todo',dependencies:[1]},[reviewed],[]),null);
assert.equal(taskNextStep({id:3,state:'todo',dependencies:[1]},[{id:1,state:'cancelled',superseded_by:2},{id:2,state:'done'}],[]),null);
assert.match(taskNextStep({id:3,state:'todo',dependencies:[99]},[],[]).message,/unavailable task #99/);
assert.ok(taskBrief({id:3,version:2},[],[{task_id:3,task_version:1,kind:'task',status:'completed',result:'Prior',finished:'2026-01-01'}]).includes('Version 1'));
assert.ok(taskBrief({id:3,context:'**Bold**'},[],[],s=>`<strong>${s}</strong>`).includes('<strong>**Bold**</strong>'));

assert.match(taskBrief({id:1,state:'cancelled',review:{status:'blocked',text:'Earlier gap'}}),/Earlier review findings/);
const requirements=taskBrief({id:9,acceptance_criteria:['Keep every sentence <safe>','A '.repeat(700)+'END'],input_paths:['index.html','docs/report one.md','../private']},[],[],undefined,{fileURL:p=>'http://127.0.0.1:8123/'+p.split('/').map(encodeURIComponent).join('/')});
assert.match(requirements,/Acceptance criteria/);assert.match(requirements,/Keep every sentence &lt;safe&gt;/);assert.match(requirements,/END/);assert.match(requirements,/Input files/);assert.match(requirements,/http:\/\/127\.0\.0\.1:8123\/docs\/report%20one\.md/);assert(!requirements.includes('../private"'));assert(!taskRequirements({input_paths:['a.md']},{fileURL:()=>'javascript:alert(1)'}).includes('href'));assert.match(taskRequirements({input_paths:['accepted-builds/k/index.html']},{fileURL:p=>p.startsWith('accepted-builds/k/')?'http://127.0.0.1:9001/'+p.slice(18):'x'}),/http:\/\/127\.0\.0\.1:9001\/index\.html/);assert(!taskRequirements({input_paths:['a.md']},{fileURL:()=>{throw Error('no site')}}).includes('href'));assert(!taskBrief({id:10}).includes('Acceptance criteria'));
// Owned paths: shown when declared, escaped, nothing when not declared; folder ownership covers files inside, not prefix siblings.
assert.match(taskRequirements({owned_paths:['src/game.js','js/levels/']}),/<p class="brief-owns"><b>Owns:<\/b> <code>src\/game\.js<\/code>, <code>js\/levels\/<\/code><\/p>/);
assert.match(taskRequirements({owned_paths:['<b>x</b>.js']}),/&lt;b&gt;x&lt;\/b&gt;\.js/);
for(const task of [{},{owned_paths:[]},{owned_paths:'src/'},{owned_paths:[' ',7]}])assert.equal(taskRequirements(task).includes('Owns'),false,JSON.stringify(task));
assert.deepEqual(ownedPaths({owned_paths:['a.js',' ',3,'b/']}),['a.js','b/']);
assert.equal(ownsPath(['js/levels/'],'js/levels/one.js'),true);assert.equal(ownsPath(['js/levels'],'js/levels/deep/two.js'),true);assert.equal(ownsPath(['js/levels/'],'js/levelsX.js'),false);assert.equal(ownsPath(['src/game.js'],'src/game.js'),true);assert.equal(ownsPath([],'src/game.js'),false);
console.log('Task ownership tests passed');
// 0160: a dependency in review whose QA could not finish twice, with Mara's escalation owning this version's verdict
// (engine.py dependency_ready: review_recovery escalated for the task's version), is delivered, verification pending:
// work that builds on it starts. Another version's escalation, a requeued review and the architecture stay closed.
const escalated={id:1,title:'Level data',state:'review',version:3,review:{status:'failed'},review_recovery:{status:'escalated',task_version:3}};
const after=dep=>taskNextStep({id:3,state:'todo',owner:'Linus',dependencies:[1]},[dep],[]);
assert.equal(after(escalated),null);
for(const dep of [{...escalated,review_recovery:{status:'escalated',task_version:2}},{...escalated,review_recovery:{status:'requeued',task_version:3}},{...escalated,architecture_document:'docs/architecture.md'},{...escalated,state:'ongoing'},{...escalated,peer_review:true}])
 assert.match(after(dep)?.message||'',/Waiting for #1 Level data/,JSON.stringify(dep));
// A customer's design by Ada waits for the customer, under the design type as under the document type older tasks used.
const passed={status:'complete',verdict:'pass',source_files:{}};
for(const deliverable_type of ['design','document'])assert.match(after({id:1,title:'Look',state:'review',owner:'Ada',audience:'customer',deliverable_type,review:passed})?.message||'',/Waiting for #1 Look/,deliverable_type);
assert.equal(after({id:1,title:'Look',state:'review',owner:'Ada',audience:'internal',deliverable_type:'design',review:passed}),null);
console.log('Dependency readiness tests passed');
// Ada's design work is presented to the customer as a visual proposal, under the design type and the legacy document type.
for(const deliverable_type of ['design','document'])assert.equal(decisionBrief({owner:'Ada',deliverable_type}).title,'Does this look like the experience you want?',deliverable_type);
assert.equal(decisionBrief({owner:'Ada',deliverable_type:'application'}).title,'Does this do what you wanted?');
assert.equal(decisionBrief({owner:'Mara',deliverable_type:'design'}).acceptNote,'Your acceptance is recorded; the team finishes this task.');
// Accepting an application with a result saves a frozen build; accepting Ada's design approves the direction only.
assert.equal(decisionBrief({owner:'Linus',deliverable_type:'application',preview:'index.html'}).acceptNote,'This accepts this task result only. A frozen copy is saved; the project is not declared finished.');
assert.match(decisionBrief({owner:'Ada',deliverable_type:'design'}).acceptNote,/visual direction only/);
// The result under test is revision N (change requests are numbered from 1); the first result is revision 0.
assert.equal(decisionRevision({}),0);assert.equal(decisionRevision({revisions:[{number:1},{number:2}]}),2);
// The delivery note shortened to its bullet list: prose and fenced code dropped, nested items and continuations kept.
assert.equal(deliveryPoints('Intro prose.\n\n- One\n  continued\n  - Nested\n2. Two\n\n```\n- not a point\n```\nOutro.'),'- One\n  continued\n  - Nested\n2. Two');
assert.equal(deliveryPoints('  Just a sentence.  '),'Just a sentence.');assert.equal(deliveryPoints(undefined),'');
// What the customer ticked travels with the feedback as one line per criterion.
assert.equal(acceptanceFeedback(' Too small ',[{text:'Shows Works',confirmed:true},{text:'Readable on a phone',confirmed:false}]),'Too small\n\nAcceptance checklist:\n- Confirmed: Shows Works\n- Not confirmed: Readable on a phone\n');
assert.equal(acceptanceFeedback('Too small'),'Too small');
console.log('Customer decision tests passed');
