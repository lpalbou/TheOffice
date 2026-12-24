import assert from 'node:assert/strict';
import {solutionCatalog,artifactKind} from '../src/theoffice/static/solution-catalog.js';
import {decisionBrief,deliveryReceipt} from '../src/theoffice/static/customer-dialogue.js';
const tasks=[{id:1,title:'Harness',state:'done',audience:'customer',deliverable_type:'application',program:{command:'python3 -m harness'}},{id:2,title:'Design',state:'done',deliverable_type:'design',preview:'design/index.html'},{id:5,title:'Implement UI',state:'review',audience:'customer',deliverable_type:'application',program:{command:'python3 -m unittest discover -s tests -v'}},{id:23,title:'Extract API source evidence',state:'done',audience:'internal',deliverable_type:'application',program:{command:'python3 probes/provider_source_evidence.py'}},{id:24,title:'Unicode widths',state:'done',deliverable_type:'design',preview:'design/unicode.html'}];
let c=solutionCatalog(tasks);assert.deepEqual(c.solutions.map(t=>t.id),[1]);assert.deepEqual(c.internal.map(t=>t.id),[23,5]);assert.deepEqual(c.documents.map(t=>t.id),[24,2]);assert.equal(solutionCatalog(tasks.slice(1)).solutions.length,0);
assert.equal(artifactKind({title:'CLI proof',program:{command:'python3 -m harness --print "Reply with exactly: PONG"',instructions:'Mock-fallback proof'}}),'internal');
assert.equal(artifactKind({...tasks[0],program:{command:'python3 -m harness --print "help me"'}}),'solutions');
assert.equal(artifactKind({...tasks[0],audience:'internal',accepted_by:'team',integration_candidate:true}),'solutions');
assert.equal(artifactKind({...tasks[3],integration_candidate:true}),'internal');
// A room whose increments are all accepted by the team (the usual case): the application's live files are listed once,
// as a working copy, not many times under the titles of finished increments and of documents that borrowed the page.
const inc=(id,more)=>({id,title:'Increment '+id,state:'done',audience:'internal',accepted_by:'team',deliverable_type:'application',created:`2026-01-01T00:${String(id).padStart(2,'0')}:00Z`,...more});
const room=[inc(3,{preview:'index.html',program:{command:'python3 -m http.server 8000'}}),inc(10,{preview:'index.html'}),inc(12,{preview:'index.html',program:{command:'python3 -m http.server 8000'}}),
 inc(13,{preview:'src/ui/preview.html'}),inc(14,{program:{command:'node src/content/registry.mjs'}}),inc(15,{program:{command:'node probes/check-audio.mjs'}}),
 inc(16,{deliverable_type:'document',preview:'index.html'}),inc(19,{deliverable_type:'design',preview:'design/board.html'})];
c=solutionCatalog(room);assert.equal(c.live?.id,12,'the latest increment on the shared entry stands for the live files');assert.deepEqual(c.solutions.map(t=>t.id),[12]);
assert.equal(c.label(c.live),'Working copy');assert.match(c.title(c.live),/live files/);assert.equal(c.kind(c.live),'solutions');assert(!/Increment/.test(c.title(c.live)),'a finished task title would claim an accepted build');
assert.deepEqual(c.internal.map(t=>t.id).sort((a,b)=>a-b),[13,14,15],'earlier increments of the same page are not listed again');assert.deepEqual(c.documents.map(t=>t.id),[19],'a document that borrowed the application page is not a second copy of it');
// An open task on that entry stands for it even when a finished increment is newer.
c=solutionCatalog([...room,inc(11,{state:'review',preview:'index.html'})]);assert.equal(c.live.id,11);
// The task Theo names as the integration decides the entry, even against a majority; before it publishes, the shared entry stands.
c=solutionCatalog([...room,inc(18,{state:'ongoing',preview:'app/index.html',integration_candidate:true})]);assert.equal(c.live.id,18);assert.equal(c.label(c.live),'Working copy');assert(c.internal.some(t=>t.id===12));
const unpublished=inc(18,{state:'ongoing',integration_candidate:true});
c=solutionCatalog([...room,unpublished]);assert.equal(c.live.id,12);
// Feedback on the working copy reaches work in progress, never a finished increment when open work exists.
assert.equal(c.feedbackTask(c.live).id,18,'the named integration task takes it before it has published');
c=solutionCatalog([...room,inc(22,{state:'todo',deliverable_type:'document',dependencies:[12]}),inc(21,{state:'todo',dependencies:[12]})]);assert.equal(c.feedbackTask(c.live).id,21,'else the open application task built on the increment');
c=solutionCatalog(room);assert.equal(c.feedbackTask(c.live).id,12,'with no open work it stays on the increment');assert.equal(c.feedbackTask(room[4]).id,14,'another entry keeps its own task');
c=solutionCatalog([...room,inc(11,{state:'review',preview:'index.html'})]);assert.equal(c.feedbackTask(c.live).id,11);
// A solution the customer was given keeps its own entry and title; the copies of the same live files are folded behind it too.
c=solutionCatalog([...room,{id:30,title:'Final solution: Arcade',state:'review',audience:'customer',deliverable_type:'application',delivery_scope:'final',preview:'index.html',created:'2026-01-01T00:40:00Z'}]);
assert.equal(c.live,null);assert.deepEqual(c.solutions.map(t=>t.id),[30]);assert.equal(c.label(c.solutions[0]),'Final solution');assert.match(c.title(c.solutions[0]),/#30 · Final solution: Arcade \(work in progress\)/);
assert(!c.internal.some(t=>[3,10,12].includes(t.id))&&!c.documents.some(t=>t.id===16),'increments and borrowed-page documents do not come back beside the final solution');assert.deepEqual(c.documents.map(t=>t.id),[19]);
// After you accepted a solution, the product is the entry you were given: a harness page two internal tasks share is not it.
const accepted={id:60,title:'Snake',state:'done',audience:'customer',accepted_by:'customer',delivery_id:'60-v2',deliverable_type:'application',preview:'index.html',created:'2026-01-01T00:50:00Z'};
c=solutionCatalog([accepted,inc(61,{preview:'tools/qa-harness.html'}),inc(62,{preview:'tools/qa-harness.html'}),inc(63,{deliverable_type:'document',preview:'index.html'})]);
assert.equal(c.live,null,'the accepted solution alone stands for its entry');assert.deepEqual(c.solutions.map(t=>t.id),[60]);assert.deepEqual(c.internal.map(t=>t.id).sort(),[61,62]);assert.equal(c.documents.length,0);
// Work that continues on that entry after acceptance is listed beside the accepted build, as the working copy.
c=solutionCatalog([accepted,inc(64,{state:'ongoing',preview:'index.html',created:'2026-01-01T00:55:00Z'}),inc(65,{preview:'index.html',created:'2026-01-01T00:52:00Z'})]);
assert.deepEqual(c.solutions.map(t=>t.id),[60,64]);assert.equal(c.live.id,64);assert.equal(c.internal.length,0);
// An open solution of yours on the entry shows the live files itself: no working copy beside it, even with a named integration task there.
c=solutionCatalog([...room,inc(18,{state:'ongoing',preview:'index.html',integration_candidate:true}),{id:30,title:'Final solution: Arcade',state:'review',audience:'customer',deliverable_type:'application',delivery_scope:'final',preview:'index.html',created:'2026-01-01T00:40:00Z'}]);
assert.equal(c.live,null);assert.deepEqual(c.solutions.map(t=>t.id),[30]);
// Increments on the entry you accepted stay folded when the team's integration has moved to another entry.
c=solutionCatalog([accepted,inc(3,{preview:'index.html'}),inc(10,{preview:'index.html'}),inc(18,{state:'ongoing',preview:'app/index.html',integration_candidate:true})]);
assert.equal(c.live.id,18);assert.deepEqual(c.solutions.map(t=>t.id),[60,18]);assert.equal(c.internal.length,0,'copies of the accepted entry do not come back');
// A design that shows your solution's page is still listed as a design.
assert(solutionCatalog([accepted,inc(66,{deliverable_type:'design',preview:'index.html'})]).documents.some(t=>t.id===66));
// An unfinished page nobody named is not yet the application.
assert.equal(solutionCatalog([inc(70,{state:'ongoing',preview:'index.html'})]).live,null);
// A design is never folded and never the application, even when an application task shows its page.
c=solutionCatalog([inc(40,{preview:'index.html'}),inc(41,{preview:'index.html'}),inc(42,{deliverable_type:'design',preview:'index.html'})]);assert.equal(c.live,null,'a page a design task publishes is a design');assert(c.documents.some(t=>t.id===42));
c=solutionCatalog([inc(43,{deliverable_type:'design',preview:'design/specimen.html'}),inc(44,{preview:'design/specimen.html'}),inc(45,{preview:'design/specimen.html'}),inc(46,{program:{command:'python3 -m harness'}})]);
assert.equal(c.live,null,'pages under design/ are not the product of a terminal program');assert(c.documents.some(t=>t.id===43));
// One finished page is the application, unless open work is publishing another page; two finished pages are ambiguous.
assert.equal(solutionCatalog([inc(40,{preview:'index.html'})]).live.id,40);assert.equal(solutionCatalog([inc(40,{preview:'index.html'}),inc(41,{preview:'demo.html'})]).live,null);
assert.equal(solutionCatalog([inc(47,{preview:'spike/try.html'}),inc(48,{state:'ongoing',preview:'index.html'})]).live,null,'a finished spike is not the product while the product page is in work');
// Probes are never the application, finished or shared.
const probe={program:{command:'node probes/check-audio.mjs'}};assert.equal(solutionCatalog([inc(15,probe)]).solutions.length,0);assert.equal(solutionCatalog([inc(15,probe),inc(16,probe)]).live,null);
assert.equal(solutionCatalog([inc(50,{preview:'tests/harness.html',program:{command:'python3 -m pytest'}}),inc(51,{preview:'tests/harness.html',program:{command:'python3 -m pytest'}})]).live,null);
// A program without a page: the command two increments share is the application; a shared page wins over a shared command.
assert.equal(solutionCatalog([inc(20,{program:{command:'python3 -m ledger'}}),inc(21,{program:{command:'python3 -m ledger'}}),inc(22,{program:{command:'node tools/seed.mjs'}})]).live.id,21);
assert.equal(solutionCatalog([inc(20,{program:{command:'python3 -m ledger'}}),inc(21,{program:{command:'python3 -m ledger'}}),inc(23,{preview:'index.html'}),inc(24,{preview:'index.html'})]).live.id,24);
const partial=decisionBrief(tasks[0]),final=decisionBrief({...tasks[0],delivery_scope:'final'});assert.equal(partial.acceptLabel,'Accept task result');assert.equal(final.acceptLabel,'Accept final solution');assert.equal(final.scopeLabel,'FINAL SOLUTION PROPOSAL');
const receipt=deliveryReceipt({task_id:41,title:'Entire project'},[{id:41,title:'Smoke proof',state:'done'},{id:5,state:'todo'}]);assert.equal(receipt.title,'Task result accepted');assert.equal(receipt.taskTitle,'Smoke proof');assert.match(receipt.progress,/1 project task remains/);assert(!receipt.final);
assert.equal(deliveryReceipt({task_id:1,delivery_scope:'final'},[]).title,'Final solution accepted');
console.log('PASS solution catalog hides internal verification from customer solutions; latest actual solution wins; the live files of the application are listed once, as a working copy; task and final acceptance are explicit');
