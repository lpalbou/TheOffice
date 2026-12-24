import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const browser=await chromium.launch({channel:'chrome'});
try{
 const page=await browser.newPage({viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:8780/');
 await page.locator('#project-activity.accepted').waitFor();
 assert.equal(await page.locator('.verification-blocked').count(),0);
 await page.locator('#project-activity').click();
 await page.getByRole('heading',{name:'Task result accepted'}).waitFor();
 const frame=page.locator('iframe[title="Accepted product"]');assert.match(await frame.getAttribute('src'),/accepted-builds/);
 await page.frameLocator('iframe[title="Accepted product"]').locator('canvas').waitFor();
 const href=await page.locator('#download-accepted').getAttribute('href');
 const archive=await page.request.get(new URL(href,page.url()).href);assert.equal(archive.status(),200);assert.equal(archive.headers()['content-type'],'application/zip');assert((await archive.body()).length>1000);
 await page.locator('#maximize-application').click();assert(await page.locator('#modal').evaluate(el=>el.classList.contains('application-maximized')));
 await page.locator('#maximize-application').click();
 await page.screenshot({path:'test-results/accepted-delivery.png'});
 await page.getByRole('button',{name:'Close dialog'}).click();
 await page.getByRole('button',{name:/Talk to Mara/}).click();await page.locator('#chat:not([hidden])').waitFor();assert.equal(await page.locator('#chat-name').innerText(),'Mara');assert.equal(await page.locator('#modal').evaluate(el=>el.open),false);
 await page.getByTitle('Close chat').click();await page.screenshot({path:'test-results/accepted-office.png'});
 assert.deepEqual(errors,[]);console.log('PASS: accepted banner, no stale highlights, saved preview, ZIP download, maximize/restore, Mara opens Mara chat, clean console.');
}finally{await browser.close();}
