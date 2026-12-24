import fs from 'node:fs'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs'
import {openRoom} from './office-views.mjs'
const label=process.argv[2]||'trial',folder=process.env.RECORD_SHOTS||'test-results'
fs.mkdirSync(folder,{recursive:true})
const run=async (browser,mode,width=1280) => {
 const server=spawn('.venv/bin/python',['-B','tests/codex-questions-server.py'])
 let page;const uploads=[],sends=[],errors=[],note={}
 server.stderr.on('data',s=>{if(!s.toString().includes('HTTP/1.'))process.stderr.write(s)})
 try{
  const port=await new Promise((ok,fail)=>{let timer=setTimeout(()=>fail(Error('No disposable server')),10000);server.stdout.once('data',v=>{clearTimeout(timer);ok(+v.toString().trim())});server.once('exit',()=>{clearTimeout(timer);fail(Error('Server ended'))})})
  assert(port>9000&&port<65536)
  const base='http://127.0.0.1:'+port
  page=await browser.newPage({viewport:{width,height:width<500?844:800},deviceScaleFactor:1})
  page.setDefaultTimeout(7500)
  page.on('pageerror',e=>errors.push(e.message))
  await page.route('**/*',async route=>{
   const req=route.request(),u=new URL(req.url())
   if(u.origin!==base)return route.abort()
   if(u.pathname==='/api/attachments')uploads.push(req.postDataJSON().project_id)
   if(u.pathname==='/api/customer-answer'){const b=req.postDataJSON();sends.push({id:b.id,project:b.project_id,text:b.answer,files:(b.attachment_ids||[]).length})}
   if(u.pathname==='/static/app.js'&&mode.startsWith('stale')){
    const response=await route.fetch();let code=await response.text()
    code+='\nwindow.switchSimulatedRoom=()=>{state.project.id="room-changed";state.project.title="Aurora Front"};window.alreadyAnswered=()=>{state.project.customer_questions.forEach(q=>q.answer="Answered elsewhere")};\n'
    return route.fulfill({response,body:code})
   }
   return route.continue()
  })
  await page.goto(base);await openRoom(page)
  const open=async()=>{await page.locator('.agent-label.needs-attention').first().evaluate(e=>e.click());await page.locator('#question-art').waitFor()}
  await open();const modal=page.locator('#modal'),a=page.locator('#question-art'),b=page.locator('#question-game')
  await modal.locator('input[type=file]').first().waitFor({state:'attached'})
  note.trays=[await a.locator('input[type=file]').count(),await b.locator('input[type=file]').count()]
  note.title=await page.locator('#modal-title').textContent()
  note.named=(await modal.innerText()).includes('Lunar Rivals')
  note.overflow=await modal.evaluate(e=>e.scrollWidth>e.clientWidth+2)
  if(mode==='display'||mode==='phone'){
   await page.screenshot({path:folder+'/questions-'+label+'-'+width+'.png'})
  }else{
   await a.locator('textarea').fill('Use the orbital reference.')
   await b.locator('textarea').fill('Around one in three.')
   if(mode==='stale-room'||mode==='stale-upload')await page.evaluate(()=>window.switchSimulatedRoom())
   if(mode==='stale-other')await page.evaluate(()=>window.alreadyAnswered())
   if(['cross','same','stale-upload'].includes(mode)){
    await a.locator('input[type=file]').setInputFiles({name:'orbital.txt',mimeType:'text/plain',buffer:Buffer.from('Reference for question one only.')})
    if(mode!=='stale-upload')await a.locator('.attachment-chip').waitFor()
    else await page.waitForFunction(()=>document.querySelector('#toast').innerText.includes('Reopen it'))
   }
   if(mode!=='stale-upload'){
    let card=mode==='same'?a:b
    await card.locator('.answer-question').click()
    if(mode.startsWith('stale'))await page.waitForFunction(()=>/Reopen it|no longer open/.test(document.querySelector('#toast').innerText))
    else await card.waitFor({state:'detached'})
    note.stillOpen=await modal.isVisible()
    let kept=mode==='same'?b:a
    note.remainingDraft=note.stillOpen&&await kept.locator('textarea').count()?await kept.locator('textarea').inputValue():null
    if(mode==='cross'&&note.remainingDraft==='Use the orbital reference.'){
     note.keptFiles=await kept.locator('.attachment-chip').count()
     await kept.locator('.answer-question').click()
     await modal.waitFor({state:'hidden'})
     note.finished=!(await modal.isVisible())
    }
   }
   note.toast=await page.locator('#toast').innerText()
  }
  return {mode,width,uploads,sends,note,errors}
 }finally{
  if(page){await page.unrouteAll({behavior:'wait'});await page.close()}
  if(server.exitCode===null){server.kill('SIGINT');await once(server,'exit')}
 }
}
const browser=await launchBrowser()
try{
 const rows=[]
 for(const mode of ['display','phone','cross','same','stale-room','stale-other','stale-upload']){
  const r=await run(browser,mode,mode==='phone'?390:1280)
  console.log(mode,r.note.trays,r.note.named,r.sends.map(v=>v.files),r.uploads.length,r.note.stillOpen,r.errors.length)
  assert.deepEqual(r.note.trays,[1,1])
  assert.equal(r.note.title,'Lunar Rivals')
  assert.equal(r.note.overflow,false)
  assert.deepEqual(r.errors,[])
  const sent=r.sends.map(v=>[v.id,v.files])
  assert.deepEqual(sent,mode==='cross'?[['game',0],['art',1]]:mode==='same'?[['art',1]]:[])
  assert.equal(r.uploads.length,['cross','same'].includes(mode)?1:0)
  for(const send of r.sends)assert.equal(send.project,r.uploads[0])
  if(mode==='cross'){
   assert.equal(r.note.remainingDraft,'Use the orbital reference.')
   assert.equal(r.note.keptFiles,1)
   assert.equal(r.note.finished,true)
  }
  if(mode==='same')assert.equal(r.note.remainingDraft,'Around one in three.')
  if(mode.startsWith('stale'))assert.match(r.note.toast,/Reopen it|no longer open/)
  rows.push(r)
  fs.writeFileSync(folder+'/questions-'+label+'.json',JSON.stringify(rows,null,2))
 }
}finally{await browser.close()}
