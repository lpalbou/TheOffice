// One way to start the browser for QA (browser-check.mjs), file rendering (render-file.mjs) and the diagram check
// (check-diagrams.mjs): the installed Google Chrome when there is one, otherwise the Chromium that
// `npx playwright install chromium` downloads. A machine without Google Chrome otherwise leaves every browser tool
// failing at launch, and no web result can pass QA.
import {chromium} from 'playwright';

const MISSING=/is not found at|Executable doesn't exist|Failed to launch/i;

export async function launchBrowser(options={}){
 const base={headless:true,...options};
 try{return await chromium.launch({channel:'chrome',...base});}
 catch(error){
  if(!MISSING.test(String(error?.message)))throw error;
  try{return await chromium.launch({channel:'chromium',...base});}
  catch(fallback){
   throw new Error('No browser to run: Google Chrome is not installed and the bundled Chromium is missing. Install Google Chrome, '+
    'or run "npx playwright install chromium" in the office folder. ('+String(fallback?.message).split('\n')[0]+')');
  }
 }
}
