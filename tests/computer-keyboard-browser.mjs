// The keyboard and full screen of the Project computer, in every browser engine this machine has: Chromium always,
// WebKit (the engine of Safari) when Playwright's build of it is installed. The rules under test:
//   - the application hears the keyboard after loading and after each office control took it;
//   - the office never takes the keyboard from you: not from the terminal, the feedback comment, the list used with
//     the keyboard, a dialog, or anything focused when a page reloads by itself.
// WebKit is the engine where the difference shows: it resets a page's focus when focus enters its frame, and it does
// not focus a clicked button.
import {launchBrowser} from '../src/theoffice/browser/browser-launch.mjs';
import {useDock} from './office-views.mjs';
import {webkit} from 'playwright';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';

const engines=[['Chromium',()=>launchBrowser()]];
try{const probe=await webkit.launch();await probe.close();engines.push(['WebKit',()=>webkit.launch()]);}
catch{console.log('SKIP WebKit: its Playwright build is not installed (npx playwright install webkit)');}

async function check(name,launch){
 const server=spawn('.venv/bin/python',['tests/serve_terminal_fixture.py'],{stdio:['ignore','pipe','inherit']});let browser;
 try{
  const info=await new Promise((resolve,reject)=>{server.stdout.once('data',b=>resolve(JSON.parse(b.toString())));server.once('exit',()=>reject(Error('fixture exited')))}),base=`http://127.0.0.1:${info.port}`;
  browser=await launch();const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>window.__officeSpatialTest={});await page.goto(base);
  const app=page.frameLocator('#table-app'),heard=()=>app.locator('output').innerText(),active=()=>page.evaluate(()=>document.activeElement?.id||document.activeElement?.tagName);
  const press=async(...keys)=>{for(const key of keys){await page.keyboard.press(key);await page.waitForTimeout(70);}};
  // A person picks in the list with the mouse (a press on the list, then a choice); `byKeyboard` leaves the press out.
  const pick=async(id,byKeyboard=false)=>{if(!byKeyboard)await page.locator('#table-task').dispatchEvent('pointerdown');await page.locator('#table-task').selectOption(String(id));};
  const choose=async(id,ready,byKeyboard=false)=>{await pick(id,byKeyboard);await app.locator(ready).waitFor();await page.waitForTimeout(350);};
  const terminalText=lane=>page.evaluate(({pid,lane})=>{const e=window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:${lane}`);if(!e)return '';let text='';for(let n=0;n<e.term.buffer.active.length;n++)text+=e.term.buffer.active.getLine(n).translateToString(true)+'\n';return text;},{pid:info.project,lane});
  await useDock(page,'#shared-table');await page.locator('#resize-table').click();

  // 1. A page that listens on its canvas only.
  await choose(info.game,'canvas');await press('ArrowUp');assert.match(await heard(),/ArrowUp/,'keys reach the canvas after the list was used, with no click in the page');
  await page.locator('#resize-table').click();await page.waitForTimeout(200);await press('z');assert.match(await heard(),/z/,'after Restore');
  await page.locator('#resize-table').click();await page.waitForTimeout(200);await press('x');assert.match(await heard(),/x/,'after Maximize');
  await app.locator('#start').click();await page.waitForTimeout(150);await press('a');assert.match(await heard(),/a/,'after the page\'s own button');
  await page.locator('#table-task').focus();await press('q');assert.doesNotMatch(await heard(),/q/,'a key typed in the list stays in the list');
  await page.locator('#table-reset').click();await app.locator('canvas').waitFor();await page.waitForTimeout(350);await press('ArrowLeft');assert.match(await heard(),/ArrowLeft/,'after Relaunch');
  assert.equal(await page.locator('#table-open').getAttribute('href'),await page.locator('#table-app').getAttribute('src'),'Open in new tab is the application');

  // 2. Full screen is the application frame alone, and it hears the keyboard there and after leaving.
  await page.locator('#table-fullscreen').click();await page.waitForFunction(()=>(document.fullscreenElement||document.webkitFullscreenElement)?.id==='table-app');await page.waitForTimeout(250);
  assert.deepEqual(await page.locator('#table-app').evaluate(e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width===innerWidth,r.height===innerHeight];}),[0,0,true,true],'nothing of the office stays on screen');
  await press('ArrowRight');assert.match(await heard(),/ArrowRight/,'keys in full screen');
  await page.evaluate(()=>(document.exitFullscreen||document.webkitExitFullscreen).call(document));await page.waitForFunction(()=>!(document.fullscreenElement||document.webkitFullscreenElement));await page.waitForTimeout(250);
  await press('c');assert.match(await heard(),/c/,'keys after leaving full screen');

  // 3. Feedback keeps what you type, and the application gets the keyboard back when the form closes.
  await page.locator('#table-comment').click();await page.locator('#table-message').waitFor();await page.locator('#table-message').click();
  await page.keyboard.type('make the ship faster 12',{delay:25});assert.equal(await page.locator('#table-message').inputValue(),'make the ship faster 12','every character of the comment is kept');
  await page.locator('#resize-table').click();await page.waitForTimeout(150);await page.locator('#resize-table').click();await page.waitForTimeout(150);await press('j');assert.doesNotMatch(await heard(),/j/,'office controls do not hand the keyboard to the application while the feedback form is open');
  await page.locator('#cancel-table-feedback').click();await page.waitForTimeout(250);await press('k');assert.match(await heard(),/k/,'keys return to the application after Keep testing');

  // 4. A page whose interface changes constantly and listens on the window: it hears keys, and it never takes yours.
  await choose(info.ticker,'#t');await press('m');assert.match(await heard(),/m/,'a page that listens on the window hears keys');
  await page.locator('[data-computer-tab=expert]').click();await page.locator('.computer-expert-host .xterm-helper-textarea').waitFor({state:'attached'});
  await page.waitForFunction(pid=>window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:expert`),info.project);await page.waitForTimeout(600);
  await page.locator('.computer-expert-host .xterm-helper-textarea').focus();await page.keyboard.type("printf 'KEPT_%s\\n' abcdefghijklmnopqrstuvwxyz",{delay:20});await page.keyboard.press('Enter');
  await page.waitForFunction(({pid})=>{const e=window.__officeSpatialTest.terminals.get(`office-terminal:${pid}:expert`);let t='';for(let n=0;n<e.term.buffer.active.length;n++)t+=e.term.buffer.active.getLine(n).translateToString(true);return t.includes('KEPT_abcdefghijklmnopqrstuvwxyz');},{pid:info.project},{timeout:15000}).catch(async()=>assert.fail('characters typed in the terminal were lost: '+(await terminalText('expert')).trim().split('\n').slice(-3).join(' | ')));
  await page.locator('[data-computer-tab=solution]').click();await page.waitForTimeout(300);

  // 5. A page with a field of its own: its caret comes back where it was.
  await choose(info.form,'#name');await app.locator('#name').click();await page.keyboard.type('ab');await page.locator('#resize-table').click();await page.waitForTimeout(200);await page.locator('#resize-table').click();await page.waitForTimeout(200);
  await page.keyboard.type('c');assert.equal(await app.locator('#name').inputValue(),'abc','the page\'s own field keeps the caret after office controls');

  // 6. A page that builds its canvas after loading.
  await pick(info.late);await app.locator('#o').waitFor({state:'attached'});await app.locator('canvas').waitFor({timeout:8000});await page.waitForTimeout(350);await press('n');assert.match(await heard(),/n/,'a canvas added after load still gets the keyboard');

  // 7. A page that reloads itself does not take the keyboard from the office, and keeps it when it had it.
  await pick(info.reloader);await page.waitForFunction(()=>document.querySelector('#table-app').src.endsWith('reloader.html'));await app.locator('canvas').waitFor();await page.locator('#table-close').focus();await page.waitForTimeout(2600);
  assert.equal(await active(),'table-close','a focused office button keeps focus across the page\'s own reloads');
  await page.evaluate(()=>{const d=document.createElement('dialog');d.id='probe-dialog';d.innerHTML='<input type="checkbox" id="probe-check">';document.body.append(d);d.showModal();document.querySelector('#probe-check').focus();});
  await page.waitForTimeout(2300);assert.equal(await active(),'probe-check','a dialog keeps the keyboard');await page.keyboard.press('Space');assert.equal(await page.locator('#probe-check').isChecked(),true);
  await page.evaluate(()=>document.querySelector('#probe-dialog').remove());
  await page.locator('#resize-table').click();await page.locator('#resize-table').click();await app.locator('canvas').waitFor();await page.waitForTimeout(1300);await app.locator('canvas').waitFor();await page.waitForTimeout(300);await press('r');
  assert.match(await heard(),/r/,'the application keeps the keyboard across its own reloads');

  // 8. Choosing in the list with the keyboard leaves the keyboard in the list.
  await page.locator('#table-task').focus();await page.keyboard.press('Shift');await choose(info.game,'canvas',true);assert.equal(await active(),'table-task','the list keeps focus when it was used with the keyboard');

  assert.deepEqual(errors,[]);console.log('PASS '+name+': application hears the keyboard after load, office controls, Relaunch and full screen; typing in the terminal, the comment, the list and a dialog is never taken');
 }finally{server.kill();await browser?.close();}
}
for(const [name,launch] of engines)await check(name,launch);
