import {useDock} from './office-views.mjs';
import {fetchState} from './light-routes.mjs';
import {chromium} from 'playwright';import {spawn} from 'node:child_process';import assert from 'node:assert/strict';import fs from 'node:fs';
// The acceptance test (UAT) dialog: what the team did, the result to try with its checklist, one decision that stays in view,
// the checklist sent with the feedback, the explain link, the confirmation, and Theo's questions in the same look.
const server=spawn('.venv/bin/python',['tests/serve_fixture.py']);let b;
const criteria=['Clicking Try me changes its label to Works','The confirmation is readable on a phone-sized screen','Nothing else on the page moves when you click'];
const solution='Summary of the work.\n\n'+['Added a **Try me** button to the page','The button confirms with a visible *Works* label','Kept the page to a single file: `index.html`','Checked keyboard focus on the button','Added a high-contrast style for the label','Wrote the release note','Tidied the markup','Removed an unused stylesheet','Renamed the entry file','Kept the old URL working','Made the label readable at 200% zoom'].map(x=>'- '+x).join('\n')+'\n\nSome closing prose the customer does not need.';
// Every listed element is on screen and not clipped by a scrolling ancestor or covered by another element.
const inView=(p,selectors)=>p.evaluate(selectors=>selectors.map(sel=>{const el=document.querySelector(sel);if(!el)return sel+': missing';const r=el.getBoundingClientRect();if(!r.width||!r.height)return sel+': not shown';if(r.top<0||r.left<0||r.bottom>innerHeight||r.right>innerWidth)return sel+': outside the viewport';for(let a=el.parentElement;a;a=a.parentElement){const s=getComputedStyle(a);if(/auto|scroll|hidden|clip/.test(s.overflowX+s.overflowY)){const q=a.getBoundingClientRect();if(r.top<q.top-.5||r.bottom>q.bottom+.5)return sel+': scrolled out of '+(a.id||a.className);}}const hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return el.contains(hit)||hit?.contains(el)?null:sel+': covered by '+(hit?.id||hit?.className);}).filter(Boolean),selectors);
const decisionInView=async(p,label,extra)=>assert.deepEqual(await inView(p,['#uat-question','.uat-switch','#customer-explain',...extra]),[],label);
try{
 const port=await new Promise(r=>server.stdout.once('data',x=>r(Number(x.toString()))));const base=`http://127.0.0.1:${port}`;
 b=await chromium.launch({channel:'chrome',headless:true});const p=await b.newPage({viewport:{width:1440,height:900}});p.setDefaultTimeout(15000);const errors=[];p.on('pageerror',e=>errors.push(e.message));
 let question={id:'q-colour',question:'Which colour should the confirmation use?',choices:['Green','Amber'],created:'2026-11-10T10:00:00Z'},answered=null;
 await p.route('**/api/state',async route=>{const r=await fetchState(route),d=await r.json(),t=d.tasks.find(t=>t.id===46);if(t?.state==='review'){t.acceptance_criteria=criteria;t.solution=solution;t.review={...t.review,coverage_gaps:['Sound on mobile Safari was not checked']};}if(question){d.project.customer_questions=[question];d.attention=[{id:'question:'+question.id,kind:'question',agent:'Theo',message:question.question,question_id:question.id},...d.attention];}await route.fulfill({response:r,json:d});});
 await p.route('**/api/customer-answer',async route=>{answered=route.request().postDataJSON();question=null;await route.fulfill({json:{ok:true,result:null}});});
 await p.goto(base);await p.locator('.agent-label.needs-attention').waitFor();await p.locator('.agent-label.needs-attention .attention-wave').waitFor();
 // Theo's question, in the acceptance test's look, beside the result waiting for a test: a choice fills the answer and
 // the attachment control sits beside Send to Theo.
 await p.locator('#project-activity.customer').waitFor();await p.locator('#project-activity').click();await p.locator('.theo-asks').waitFor();assert.equal(await p.locator('#modal-eyebrow').textContent(),'A QUESTION FROM THEO');
 await p.getByRole('button',{name:'See the result'}).waitFor();await p.getByRole('heading',{name:'Which colour should the confirmation use?'}).waitFor();await p.getByRole('button',{name:'Amber'}).click();
 assert.equal(await p.locator('.theo-answer textarea').inputValue(),'Amber');assert.equal(await p.getByRole('button',{name:'Amber'}).getAttribute('aria-pressed'),'true');assert.equal(await p.locator('.theo-answer .uat-send .attachment-tray').count(),1);
 await p.getByRole('button',{name:'Send to Theo'}).click();await p.waitForFunction(()=>!document.getElementById('modal').open);assert.deepEqual({id:answered.id,answer:answered.answer},{id:'q-colour',answer:'Amber'});
 await p.locator('.agent-label.needs-attention small',{hasText:'1 item for you'}).waitFor();
 await p.locator('#project-activity').click();await p.locator('.uat').waitFor();
 // The header names the test, the task and Theo's one line; the result runs at once; no team-details detour.
 assert.equal(await p.locator('#modal-eyebrow').textContent(),'ACCEPTANCE TEST · first version');assert.equal(await p.locator('#modal-title').textContent(),'Review sample');
 assert.match(await p.locator('.uat-theo').innerText(),/Theo · The team has a result for you to try\. Test it, then decide\.$/);
 await p.getByRole('heading',{name:'Does this do what you wanted?'}).waitFor();await p.frameLocator('iframe[title="Result to review"]').getByRole('button',{name:'Try me'}).waitFor();
 assert.equal(await p.getByRole('link',{name:'Open in new tab ↗'}).getAttribute('href'),await p.locator('iframe[title="Result to review"]').getAttribute('src'));
 assert.equal(await p.getByRole('button',{name:'View team details'}).count(),0);
 // Full screen gives the result the whole window; Escape comes back to the test instead of closing it.
 const frame=p.locator('iframe[title="Result to review"]'),framed=(await frame.boundingBox()).height;await p.getByRole('button',{name:'Full screen'}).click();
 assert.ok((await frame.boundingBox()).height>framed+150,'Full screen enlarges the result');assert.equal(await p.locator('#uat-decision').isVisible(),false);
 await p.keyboard.press('Escape');assert.equal(await p.locator('#modal').evaluate(m=>m.open&&!m.classList.contains('application-maximized')),true);await p.getByRole('button',{name:'Full screen'}).waitFor();await p.locator('#uat-decision').waitFor();
 // What the team did: the note's bullets only, clamped with Show more, then QA's known limits.
 const note=p.locator('#uat-note');assert.equal(await note.locator('li').count(),11);assert.doesNotMatch(await note.innerText(),/Summary of the work|closing prose/);assert.equal(await note.locator('strong').first().innerText(),'Try me');
 const clamped=await note.evaluate(n=>n.clientHeight);await p.getByRole('button',{name:'Show more'}).click();assert.ok(await note.evaluate(n=>n.clientHeight)>clamped+40,'Show more expands the note');await p.getByRole('button',{name:'Show less'}).click();
 assert.match(await p.locator('.uat-limits').innerText(),/Known limits[\s\S]*Sound on mobile Safari was not checked/);
 // Nothing is decided for the customer: no action until a choice is made.
 assert.equal(await p.locator('#customer-accept').isVisible(),false);assert.equal(await p.locator('#customer-send').isVisible(),false);await decisionInView(p,'1440×900, before choosing',[]);
 // The explain link asks Theo, closes the test and opens his chat.
 const asked=p.waitForRequest(r=>r.url().endsWith('/api/chat')&&r.method()==='POST');await p.getByRole('button',{name:'Theo, explain what I’m deciding'}).click();const explain=(await asked).postDataJSON();
 assert.equal(explain.agent,'Theo');assert.match(explain.message,/decision you need on task #46 \(Review sample\)/);await p.locator('#chat:not([hidden])').waitFor();assert.equal(await p.locator('#chat-name').innerText(),'Theo');assert.equal(await p.locator('#modal').evaluate(m=>m.open),false);
 await p.getByTitle('Close chat').click();await useDock(p,'#find-task');await p.locator('#task-search').fill('Review sample');await p.getByRole('button',{name:/#46 Review sample/}).click();await p.locator('.uat').waitFor();
 // Ticks are kept while switching between the two choices; the decision stays in view at both sizes, also with the left side scrolled.
 await p.locator('[data-criterion="0"]').check();await p.locator('[data-criterion="2"]').check();assert.equal(await p.locator('#uat-try-count').innerText(),'2 of 3 confirmed');
 await p.getByRole('radio',{name:'Accept'}).check();await decisionInView(p,'1440×900, Accept',['#customer-accept']);
 await p.getByRole('radio',{name:'Request changes'}).check();assert.equal(await p.locator('#customer-accept').isVisible(),false);assert.equal(await p.locator('#customer-send').isDisabled(),true,'Send waits for a description');
 const changeControls=['#customer-feedback','#uat-change .attach-button','#customer-send'];await decisionInView(p,'1440×900, Request changes',changeControls);
 await p.locator('.uat-test').evaluate(el=>el.scrollTop=el.scrollHeight);await decisionInView(p,'1440×900, left side scrolled',changeControls);
 await p.setViewportSize({width:1280,height:800});await decisionInView(p,'1280×800, Request changes',changeControls);
 await p.getByRole('radio',{name:'Accept'}).check();await decisionInView(p,'1280×800, Accept',['#customer-accept']);await p.getByRole('radio',{name:'Request changes'}).check();
 assert.deepEqual(await p.locator('[data-criterion]').evaluateAll(x=>x.map(b=>b.checked)),[true,false,true]);
 // Attach files sits inside the request, beside Send; what was ticked travels with the description.
 await p.locator('#customer-feedback').fill('Make the confirmation easier to see');fs.mkdirSync('test-results',{recursive:true});fs.writeFileSync('test-results/phone-notes.txt','Seen on an iPhone 13, Safari.\n');
 assert.equal(await p.locator('#modal .attachment-tray').count(),1);await p.locator('#uat-change .uat-send input[type=file]').setInputFiles('test-results/phone-notes.txt');await p.locator('#uat-change .attachment-chip').filter({hasText:'phone-notes.txt'}).waitFor();
 await decisionInView(p,'1280×800, with an attachment',[...changeControls,'#uat-change .attachment-chip']);
 let releaseFeedback,feedbackRequests=0;
 await p.route('**/api/changes',async route=>{feedbackRequests++;await new Promise(resolve=>releaseFeedback=resolve);await route.continue();});
 await p.getByRole('button',{name:'Send to the team'}).click();
 await p.locator('#customer-send .room-spin').waitFor();await p.waitForTimeout(1500);
 assert(await p.locator('#customer-send').isDisabled());
 await p.locator('#customer-send').evaluate(e=>{e.click();e.onclick(new MouseEvent('click'));});
 assert.equal(feedbackRequests,1);releaseFeedback();
 await p.getByText('Sent. Theo is planning the next cycle.').waitFor();assert.equal(await p.locator('#modal').evaluate(m=>m.open),true);
 await p.waitForFunction(()=>!document.getElementById('modal').open,{},{timeout:4000});
 const s=await(await p.request.get(base+'/api/state')).json(),feedback=s.tasks.find(t=>t.id===46).revisions.at(-1).feedback;
 assert.ok(feedback.startsWith('Make the confirmation easier to see\n\nAcceptance checklist:\n'),feedback);
 for(const line of ['- Confirmed: '+criteria[0],'- Not confirmed: '+criteria[1],'- Confirmed: '+criteria[2]])assert.ok(feedback.split('\n').includes(line),line+' in '+feedback);
 assert.match(feedback,/\n\nAttachments in shared dossier: dossier\/\S+ \(phone-notes\.txt\)$/);
 await p.locator('#project-activity:not(.customer)').waitFor();
 assert.deepEqual(errors,[]);console.log('PASS: acceptance test with what the team did and its known limits, the result and its checklist, a decision in view at 1440×900 and 1280×800, the checklist and attachment sent with the feedback, the explain link and the confirmation; Theo’s question with choices in the same look.');
}finally{await b?.close();server.kill();}
