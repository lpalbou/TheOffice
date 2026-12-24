// The office opens on its overview (every room at a glance), where the room dock is hidden: a test that uses the
// dock (＋ Task, Task board, Architecture, …) first enters the room, as a person clicks it. Both helpers end in the
// state they name and fail loudly otherwise.
const loaded=page=>page.waitForFunction(()=>window.officeLoaded===true);
const inOverview=page=>page.locator('#world').evaluate(w=>w.classList.contains('office-overview'));

// Enter a room from the overview by clicking its label: by default the room the office has open (the project switch
// names it). Inside a room already, nothing changes.
export async function openRoom(page,title){
 await loaded(page);
 if(await inOverview(page)){
  title??=(await page.locator('#project-switch .room-name').innerText()).trim();
  await page.locator('.room-label:visible',{hasText:title}).first().click();
 }
 await page.locator('#world:not(.office-overview)').waitFor({state:'attached'});
 await page.locator('.view-tools').waitFor({state:'visible'});
}

// Go to the overview with the dock's Office button; on the overview already, nothing changes.
export async function openOffice(page){
 await loaded(page);
 if(!await inOverview(page))await page.locator('#rooms-overview').click();
 await page.locator('#world.office-overview').waitFor({state:'attached'});
}

// Click a dock button (Room, Task board, ＋ Task, …): from the overview, enter the open room first.
export async function useDock(page,selector){await openRoom(page);await page.locator(selector).click();}
