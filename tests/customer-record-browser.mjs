// The customer record: the desk of Cleo, the customer's delegate (static/workstation-views.js delegateDesk), on the
// browser fixture. The files are real attachments of the fixture's room, given through the office's own route; her
// record, her questions and her verdicts are served as the engine saves them (customer_delegate.py).
// without her   a room of five has the four views as before, opening on Session, and no customer record anywhere;
// no record     her screen opens on "Customer record" and says plainly that she has no record in this room yet;
// record        her questions in order with the time asked, the customer's answer with its time and the files that
//               came with it; the files with name, size and type, pictures as thumbnails that open at full size in the
//               file window under their own name, a document as a link that opens there, any other file as a
//               download; what she recorded, with prohibitions and open points marked; her verdicts, newest first;
// updates       a question she asks while the view is open appears as "Not answered yet"; Answer opens the form every
//               customer question has, on that question; the answer sent there shows in the record at the next poll.
// Screenshots go to RECORD_SHOTS (default test-results).
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs';
import {openRoom} from './office-views.mjs';
import {fetchState} from './light-routes.mjs';

const shots=process.env.RECORD_SHOTS||'test-results';mkdirSync(shots,{recursive:true});
const PIXEL='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';
const base64=text=>Buffer.from(text).toString('base64');
const server=spawn('.venv/bin/python',['tests/serve_fixture.py'],{stdio:['ignore','pipe','inherit']});
let browser;
try{
 const port=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(Number(b.toString().trim())));server.once('exit',()=>reject(Error('Fixture exited')));}),base=`http://127.0.0.1:${port}`;
 browser=await launchBrowser();
 const errors=[];
 // Each part serves the fixture's state through `edit`, as a room in that situation reports it.
 const open=async edit=>{
  const page=await browser.newPage({viewport:{width:1440,height:1000}});page.setDefaultTimeout(10000);page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/api/state*',async route=>{const response=await fetchState(route),state=await response.json();edit(state);await route.fulfill({response,json:state});});
  await page.goto(base);await openRoom(page);return page;
 };
 const screen=async(page,name)=>{
  await page.locator('.agent-label').filter({hasText:name}).first().evaluate(e=>e.click());
  await page.waitForFunction(n=>!document.querySelector('#chat').hidden&&document.querySelector('#chat-name').textContent===n,name);
  // The screen is pinned to the monitor while the camera flies to it and is hidden on the frames where it cannot be
  // drawn, so its text is read once the camera has arrived.
  await page.locator('#visit-screen').click();await page.locator('#workstation-session').waitFor();await page.waitForTimeout(1300);
 };
 const tabs=page=>page.locator('[data-screen-tab]').allInnerTexts(),active=page=>page.locator('[data-screen-tab].active').innerText();

 // without her: a room of five looks as it did.
 let page=await open(state=>{state.agents=state.agents.filter(a=>a.name!=='Cleo');state.attention=[];});
 assert.equal(await page.locator('.agent-label').count(),5);
 await screen(page,'Theo');
 assert.deepEqual(await tabs(page),['Session','Inputs','Desk','Ships']);assert.equal(await active(page),'Session');
 assert.equal(await page.locator('[data-screen-tab="desk"]').getAttribute('title'),'Project board');
 await page.locator('[data-screen-tab="desk"]').click();await page.locator('#screen-desk.desk-manager .ws-board').waitFor();
 await page.locator('#close-session').click();await page.waitForTimeout(1300);
 await screen(page,'Linus');
 assert.deepEqual(await tabs(page),['Session','Inputs','Desk','Ships']);assert.equal(await active(page),'Session');
 await page.locator('[data-screen-tab="desk"]').click();await page.locator('#screen-desk.desk-engineer #desk-ide').waitFor();
 assert.equal(await page.getByText('Customer record').count(),0,'a room without her has no customer record');
 await page.unrouteAll({behavior:'wait'});await page.close();

 // no record: her screen opens on the customer record and says so.
 page=await open(state=>{state.attention=[];});
 assert.equal(await page.locator('.agent-label').count(),6);
 await screen(page,'Cleo');
 assert.deepEqual(await tabs(page),['Session','Inputs','Customer record','Ships']);assert.equal(await active(page),'Customer record');
 const desk=()=>page.locator('#screen-desk.desk-delegate');
 await desk().locator('.ws-desk-head').waitFor();
 assert.match(await desk().innerText(),/Customer record\s+nothing recorded yet\s+Cleo has no record in this room yet\./);
 assert.equal(await desk().locator('.ws-card').count(),0);
 await page.screenshot({path:`${shots}/customer-record-empty.png`});
 await page.unrouteAll({behavior:'wait'});await page.close();

 // record: the files are given through the office, the rest is served as the engine saves it.
 const project=(await(await fetch(base+'/api/state')).json()).project.id;
 const give=async(name,data)=>{const r=await(await fetch(base+'/api/attachments',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_id:project,name,data})})).json();assert(r.ok,JSON.stringify(r));return r.result;};
 const picture=await give('Mood, harbour at dusk.png',PIXEL),notes=await give('Opening hours.md',base64('# Opening hours\n\nThe shop opens at nine.\n')),contract=await give('Contract.docx',base64('PK\u0003\u0004 a document'));
 const at=minutes=>new Date(Date.now()-minutes*60000).toISOString();
 const asked=[
  {id:'q-mood',question:'Do you have reference pictures for the mood you want?',choices:[],created:at(50),delegate:true,advisory:true,answered:at(40),
   answer:`Yes, this one\nAttachments in shared dossier: ${picture.path} (${picture.name})\nKeep it calm.`},
  {id:'q-hours',question:'Should the page show the opening hours of every shop?',choices:['Every shop','Only the main shop'],created:at(5),delegate:true,advisory:true}];
 const verdict=(stage,minutes,course,enough,extra={})=>({stage,time:at(minutes),course,enough,observed:`I looked at the ${stage==='design'?'design':'build'} as the customer would and went through its ordinary path from the first screen.`,quotes:['a calm page for a harbour shop'],changes:[],keep:[],unknown:[],...extra});
 const intent={revision:2,time:at(55),first_minutes:'The customer opens the page, sees the harbour at dusk and finds the opening hours without scrolling.',
  words:[{quote:'No advertising anywhere',source:'the brief',prohibition:true},{quote:'a calm page for a harbour shop',source:'the brief'}],
  conditions:['The opening hours are on the first screen.','The page reads well on a phone.'],disappoint:['A page that looks like a template.'],open_points:['Whether every shop is listed.'],
  answers:[{question:asked[0].question,answer:asked[0].answer,time:asked[0].answered,question_id:'q-mood'},
           {question:'',answer:'The shop sign must stay green.',time:at(30),source:'message to Theo'},{question:'',answer:'There is no map anywhere. I want one.',time:at(20),source:'message to Cleo',entry:'m1'}],
  verdicts:[verdict('design',45,'on course','unknown',{keep:['The quiet palette.'],unknown:['Nothing is built yet.']}),
   verdict('verdict',30,'off course','not yet',{round:0,changes:['Put the opening hours on the first screen.','Calm the header.'],
    blocker:{what:'The opening hours cannot be reached.',quote:'a calm page for a harbour shop',evidence:'The Hours link opened an empty page twice.'}}),
   verdict('verdict',12,'on course','enough',{round:2,keep:['The hours on the first screen.']})]};
 let questions=[asked[0]],verdicts=intent.verdicts;const sent=[];
 page=await open(state=>{
  state.project.intent={...intent,verdicts};state.project.customer_questions=[...(state.project.customer_questions||[]),...questions];
  state.attention=[...state.attention,...questions.filter(q=>!q.answer).map(q=>({id:'question:'+q.id,kind:'question',agent:'Cleo',message:q.question,question_id:q.id,advisory:true}))];
 });
 await page.route('**/api/customer-answer',async route=>{
  const body=route.request().postDataJSON(),q=questions.find(q=>q.id===body.id);sent.push(body);Object.assign(q,{answer:body.answer,answered:new Date().toISOString()});
  await route.fulfill({json:{ok:true,result:{id:q.id,answer:q.answer,delivered:true,waiting:null}}});
 });
 await screen(page,'Cleo');await desk().locator('.ws-card').first().waitFor();
 assert.equal(await active(page),'Customer record');
 assert.match(await desk().locator('.ws-desk-head').innerText(),/^Customer record\s+1 question · 3 files · 3 verdicts$/);
 const card=label=>desk().locator('.ws-card').filter({has:page.locator('header .ws-label',{hasText:label})});
 // Questions and answers: the question, when it was asked, the answer and its time, and the file that came with it.
 const qa=card('Questions and answers');
 assert.match(await qa.locator('header').first().innerText(),/1 question · 1 answered/);
 const first=qa.locator('.ws-entries>li').first();
 assert.match(await first.innerText(),/^Question 1\s+asked \S+[\s\S]*Do you have reference pictures for the mood you want\?[\s\S]*THE CUSTOMER ANSWERED\s+\S+[\s\S]*Yes, this one\s+Keep it calm\.\s+With 1 file: Mood, harbour at dusk\.png$/i);
 assert.doesNotMatch(await first.innerText(),/Attachments in shared dossier|dossier\//,'the office\'s line about the files is not shown as the customer\'s words');
 assert.equal(await first.locator('.cr-with a').getAttribute('data-open-file'),picture.path);
 // Files: name, size and type; the picture is a thumbnail served by the room's preview site.
 const files=card('Files given by the customer');
 assert.match(await files.locator('header').innerText(),/3 files/);
 const thumb=files.locator('a.ws-thumb');assert.equal(await thumb.count(),1);
 assert.match(await thumb.innerText(),/^Mood, harbour at dusk\.png\s+\d+ B · PNG image$/);
 await page.waitForFunction(()=>document.querySelector('#screen-desk .cr-files .ws-thumb img')?.naturalWidth>0);
 const rows=await files.locator('.ws-files li').allInnerTexts();
 assert.match(rows[0],/^Opening hours\.md\s*\d+ B · Markdown document\s*Download ↓$/);assert.match(rows[1],/^Contract\.docx\s*\d+ B · Word document\s*Download ↓$/);
 assert.equal(await files.locator('.ws-files li').nth(1).locator('[data-open-file]').count(),0,'a file the window cannot show is a download only');
 assert.equal(await files.locator('.ws-files li').nth(1).locator('a[download]').getAttribute('href'),`/api/attachment?project_id=${encodeURIComponent(project)}&id=${contract.id}`);
 assert.equal((await fetch(base+await files.locator('.ws-files li').nth(1).locator('a[download]').getAttribute('href'))).status,200);
 // What you wrote: the customer's messages outside her questions, to her and to the team, newest first; an answer to a question is not repeated here.
 const wrote=card('What you wrote');
 assert.match(await wrote.locator('header').first().innerText(),/2 messages · newest first/);
 assert.deepEqual(await wrote.locator('.ws-entries>li').allInnerTexts().then(list=>list.map(x=>x.replace(/\s+/g,' ').replace(/ \S*\d\d:\d\d\S*( [AP]M)?/,''))),['to Cleo There is no map anywhere. I want one.','to Theo The shop sign must stay green.']);
 // What she recorded: prohibitions first and marked, the open points marked provisional, the revision.
 const record=card('What she recorded');
 assert.match(await record.locator('header').first().innerText(),/revision 2 · \S+/);
 assert.deepEqual(await record.locator('.cr-words li').allInnerTexts().then(list=>list.map(x=>x.replace(/\s+/g,' '))),['MUST NOT BE DONE “No advertising anywhere” the brief','“a calm page for a harbour shop” the brief']);
 assert.match(await record.innerText(),/THEIR FIRST TEN MINUTES, IF THEY ARE DELIGHTED\s+The customer opens the page[\s\S]*CONDITIONS OF SUCCESS\s+The opening hours are on the first screen\.\s+The page reads well on a phone\.\s+WHAT WOULD DISAPPOINT THEM\s+A page that looks like a template\.\s+LEFT OPEN BY THEIR WORDS\s*PROVISIONAL\s+Whether every shop is listed\.\s+Provisional: not a requirement/);
 // Her verdicts, newest first: stage, course, enough, and the blocker of the base.
 const heads=()=>card('Her verdicts').locator('.cr-verdicts>li>header').evaluateAll(list=>list.map(h=>[...h.children].filter(e=>!e.matches('.ws-meta')).map(e=>e.textContent).join(' · ')));
 assert.deepEqual(await heads(),['Round 2 · On course · Enough','Base · Off course · Not enough yet','First design · On course · Enough: unknown']);
 const baseVerdict=card('Her verdicts').locator('.cr-verdicts>li').nth(1);
 assert.match(await baseVerdict.locator('.cr-blocker').innerText(),/BLOCKER\s+The opening hours cannot be reached\.\s+The customer said: “a calm page for a harbour shop”\s+She observed: The Hours link opened an empty page twice\./);
 assert.match(await baseVerdict.innerText(),/WHAT SHE OBSERVED[\s\S]*HER CHANGES, THE MOST IMPORTANT FIRST\s+Put the opening hours on the first screen\.\s+Calm the header\./);
 assert.match(await card('Her verdicts').locator('.cr-verdicts>li').first().innerText(),/She asks for no change\.\s+KEEP\s+The hours on the first screen\./);
 await page.screenshot({path:`${shots}/customer-record.png`});
 // A picture opens at full size in the file window, under the name the customer gave it; a document opens there too.
 await thumb.click();await page.waitForFunction(()=>document.querySelector('#screen-file .ws-window-media img')?.naturalWidth>0);
 assert.equal(await page.locator('#screen-file .ws-window-path').innerText(),'Mood, harbour at dusk.png');assert.equal(await page.locator('#screen-file').getAttribute('data-path'),picture.path);
 await page.locator('#screen-file .ws-window-close').click();assert.equal(await page.locator('#screen-file').count(),0);
 await files.locator('.ws-files li').first().locator('[data-open-file]').click();await page.locator('#screen-file .ws-window-doc h1',{hasText:'Opening hours'}).waitFor();
 assert.equal(await page.locator('#screen-file .ws-window-path').innerText(),'Opening hours.md');assert.equal(await page.locator('#screen-file').getAttribute('data-path'),notes.path);
 await page.keyboard.press('Escape');assert.equal(await page.locator('#screen-file').count(),0);

 // updates: she asks a second question while the view is open, and it is answered from here in the usual form.
 questions=[asked[0],asked[1]];
 const second=qa.locator('.ws-entries>li').nth(1);await second.waitFor();
 assert.match(await second.innerText(),/^Question 2\s+asked \S+[\s\S]*Should the page show the opening hours of every shop\?\s+Every shop\s+Only the main shop\s+No reply yet\. You can still answer\.\s+Answer$/);
 assert.match(await qa.locator('header').first().innerText(),/2 questions · 1 answered/);
 await page.screenshot({path:`${shots}/customer-record-question-open.png`});
 await second.locator('[data-answer-question="q-hours"]').click();
 await page.waitForFunction(()=>document.querySelector('#modal').open&&document.activeElement===document.querySelector('#question-q-hours textarea'));
 const form=page.locator('#question-q-hours');
 assert.match(await page.locator('#modal .uat-card').filter({has:form}).innerText(),/CLEO \/ Interaction checks\s+Should the page show the opening hours of every shop\?/);
 await form.locator('.question-choice',{hasText:'Only the main shop'}).click();await page.screenshot({path:`${shots}/customer-record-answer-form.png`});await form.locator('.answer-question').click();
 await page.waitForFunction(()=>!document.querySelector('#modal').open);
 assert.deepEqual(sent.map(b=>[b.id,b.answer,b.project_id]),[['q-hours','Only the main shop',project]]);
 await second.locator('.cr-answer:not(.waiting)').waitFor();
 assert.match(await second.innerText(),/THE CUSTOMER ANSWERED\s+\S+[\s\S]*Only the main shop$/);assert.equal(await desk().locator('[data-answer-question]').count(),0);
 assert.match(await qa.locator('header').first().innerText(),/2 questions · 2 answered/);
 // A verdict she gives meanwhile comes first.
 verdicts=[...intent.verdicts,verdict('verdict',0,'on course','not yet',{round:3,changes:['Show the harbour picture larger.']})];
 await page.waitForFunction(()=>document.querySelectorAll('#screen-desk .cr-verdicts>li').length===4);
 assert.equal((await heads())[0],'Round 3 · On course · Not enough yet');
 assert.match(await desk().locator('.ws-desk-head').innerText(),/^Customer record\s+2 questions · 3 files · 4 verdicts$/);
 await page.screenshot({path:`${shots}/customer-record-updated.png`});
 assert.deepEqual(errors,[]);
 console.log('PASS customer record: a room of five unchanged, no record said plainly, questions and answers with their files, files with thumbnails and the file window, what she recorded, verdicts newest first, a question answered from the record, live updates');
}finally{for(const context of browser?.contexts()||[])for(const tab of context.pages())await tab.unrouteAll({behavior:'wait'});await browser?.close();server.kill();}
