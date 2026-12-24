// The workspace panel (room conversation, events, direct messages) folds to a thin rail beside the view. The chevron on
// its edge folds and unfolds it; the rail shows each section's icon and count, and a click on one unfolds the panel
// with that section open. The choice is remembered in localStorage (`office-workspace`: "collapsed" or "open"); without
// one the panel starts folded on a tablet. At phone width the panel is a bottom sheet that always starts folded to its
// rail and is not remembered.
const KEY='office-workspace';
const read=()=>{try{return localStorage.getItem(KEY)}catch{return null}};
const write=value=>{try{localStorage.setItem(KEY,value)}catch{}};
export function createWorkspacePanel(){
 const aside=document.getElementById('workspace'),toggle=document.getElementById('workspace-toggle'),rail=aside.querySelector('.workspace-rail');
 const phone=matchMedia('(max-width: 760px)'),tablet=matchMedia('(max-width: 1100px)');
 const initial=()=>phone.matches||(read()===null?tablet.matches:read()==='collapsed');
 let collapsed=initial();
 function apply(){
  aside.classList.toggle('collapsed',collapsed);rail.hidden=!collapsed;
  const label=collapsed?'Show the workspace':'Hide the workspace';toggle.title=label;toggle.setAttribute('aria-label',label);toggle.setAttribute('aria-expanded',String(!collapsed));
 }
 function set(value){collapsed=value;if(!phone.matches)write(value?'collapsed':'open');apply();}
 toggle.onclick=()=>set(!collapsed);
 for(const button of rail.querySelectorAll('[data-section]')){
  const section=document.getElementById(button.dataset.section),count=section.querySelector('summary small'),badge=button.querySelector('small'),name=button.dataset.name;
  const copy=()=>{badge.textContent=count.textContent;button.title=`${name} (${count.textContent})`;button.setAttribute('aria-label',button.title);};
  copy();new MutationObserver(copy).observe(count,{childList:true,characterData:true,subtree:true});
  button.onclick=()=>reveal(section.id,{remember:true});
 }
 // Opens one section; the panel unfolds for it except at phone width, where the sheet stays as the owner left it unless
 // they asked for the section themselves.
 function reveal(id,{remember=false}={}){
  const section=document.getElementById(id);section.open=true;
  if(collapsed&&(remember||!phone.matches)){if(remember)set(false);else{collapsed=false;apply();}}
  if(remember)section.querySelector('summary').focus({preventScroll:true});
 }
 phone.addEventListener('change',()=>{collapsed=initial();apply();});
 apply();
 return {reveal,get collapsed(){return collapsed},set};
}
