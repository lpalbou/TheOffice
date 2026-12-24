// A modular web app must run inside the office preview exactly as on any web host.
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
const server=spawn('.venv/bin/python',['tests/preview_sites_fixture.py'],{stdio:['ignore','pipe','inherit']});
let browser;
try{
 const urls=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(JSON.parse(b.toString())));server.once('exit',c=>reject(Error('Fixture exited '+c)))});
 browser=await chromium.launch({channel:'chrome',headless:true});
 const page=await browser.newPage();const problems=[];
 page.on('console',m=>{if(m.type()==='error')problems.push(m.text())});
 await page.goto(urls.office);
 const frame=await (await page.waitForSelector('#p')).contentFrame();
 await frame.waitForFunction(()=>document.getElementById('out')?.textContent!=='boot',null,{timeout:10000});
 const result=JSON.parse(await frame.textContent('#out'));
 assert.deepEqual(result,{rootAbsoluteModule:true,dynamicImport:true,fetchOwnData:true,localStorage:true,indexedDB:true,worker:true,officeIsolated:'isolated',externalFetchBlocked:true});
 // The only console errors allowed are the deliberate external fetch refusal.
 assert.deepEqual(problems.filter(p=>!/127\.0\.0\.1:9\/|connect-src/.test(p)),[]);
 // The capture bridge still answers the office (feedback screenshots).
 const captured=await page.evaluate(()=>new Promise(resolve=>{addEventListener('message',e=>{if(e.data?.type==='atelier:captured')resolve(Boolean(e.data.image))});document.getElementById('p').contentWindow.postMessage({type:'atelier:capture',id:'x'},'*')}));
 assert.equal(captured,true);
 // Any other page that frames the preview gets nothing back.
 const stranger=await browser.newPage();await stranger.setContent(`<iframe id=p src="${urls.preview}"></iframe>`);await stranger.waitForTimeout(800);
 const leaked=await stranger.evaluate(()=>new Promise(resolve=>{addEventListener('message',e=>{if(e.data?.type==='atelier:captured')resolve(true)});document.getElementById('p').contentWindow.postMessage({type:'atelier:capture',id:'y'},'*');setTimeout(()=>resolve(false),2500)}));
 assert.equal(leaked,false,'a non-office page must not receive screenshots');
 console.log('PASS: modular app in the office iframe: root-absolute ES modules, dynamic import, fetch of own data, storage, IndexedDB, workers; office page isolated; external network refused; capture bridge answers only the office.');
}finally{await browser?.close();server.kill()}
