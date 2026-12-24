import {spawn} from 'node:child_process';
import {chromium,webkit} from 'playwright';
import assert from 'node:assert/strict';
import {observePageHealth,checkEmbeddedVisuals} from '../src/theoffice/browser/browser-health.mjs';
const fixture=spawn('.venv/bin/python',['tests/serve_preview_health_fixture.py'],{stdio:['ignore','pipe','inherit']});
const run=(file,input)=>new Promise((resolve,reject)=>{const p=spawn('node',[file]);let out='',err='';p.stdout.on('data',b=>out+=b);p.stderr.on('data',b=>err+=b);p.on('exit',c=>c?reject(Error(err)):resolve(JSON.parse(out)));p.stdin.end(JSON.stringify(input));});
try{
 const urls=await new Promise((resolve,reject)=>{fixture.stdout.once('data',b=>resolve(JSON.parse(b.toString())));fixture.once('exit',()=>reject(Error('fixture exited')))});
 for(const [name,type,options] of [['Chrome',chromium,{channel:'chrome'}],['WebKit',webkit,{}]]){
  const browser=await type.launch({headless:true,...options});try{
   const page=await browser.newPage();await page.goto(urls.parent);
   const frame=await (await page.waitForSelector('#preview')).contentFrame();
   await frame.waitForFunction(()=>document.querySelector('object').getSVGDocument()?.querySelector('#painted'));
   assert.notEqual(new URL(frame.url()).origin,new URL(urls.parent).origin);
   assert.equal(await frame.evaluate(()=>{try{return Boolean(parent.document.body)}catch{return false}}),false);
   if(urls.reported){
    const report={errors:[]};await observePageHealth(page,report,{site:urls.preview});
    await frame.goto(urls.preview+'/reported/');await frame.waitForFunction(()=>document.querySelector('object').getSVGDocument()?.documentElement?.localName==='svg');
    await checkEmbeddedVisuals(frame,report);assert.deepEqual(report.errors,[]);
    await frame.locator('object').screenshot({path:`/tmp/office-repaired-palette-${name}.png`});
   }
   console.log('PASS',name,'local object SVG paints in the actual Office iframe sandbox; original saved palette loads; Office parent remains isolated');
  }finally{await browser.close();}
 }
 for(const [file,expected] of [['index.html',true],['missing.html',false],['policy.html',false],['console.html',false],['external.html',false]]){
  const report=await run('browser-check.mjs',{url:urls.preview+'/'+file,actions:[{action:'visible',selector:'h1'}]});
  assert.equal(report.passed,expected,JSON.stringify({file,report}));
  if(!expected)assert(report.errors.length,JSON.stringify(report));
  const rendered=await run('render-file.mjs',{mode:'page',url:urls.preview+'/'+file,width:1100,height:620,capture_path:'/tmp/office-health-'+file+'.png'});
  assert.equal(rendered.errors.length===0,expected,JSON.stringify({file,rendered}));
 }
 console.log('PASS browser QA and renderer detect CSP, missing images, failed requests and console-only errors; external object loads stay blocked');
}finally{fixture.kill();}
