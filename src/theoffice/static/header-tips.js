// Icon-only header buttons name themselves in a tooltip. It shows once the pointer has rested on a button for the
// office's hover delay (or at once on keyboard focus), reads the button's live `data-tip`, and hides on leave, blur,
// Escape or a click that opens a dialog. Touch has no hover: a tap acts without a tooltip.
export function installHeaderTips(nav,{delay}){
 const tip=document.createElement('div');tip.className='header-tip';tip.id='header-tip';tip.setAttribute('role','tooltip');tip.hidden=true;document.body.append(tip);
 let timer=null,current=null;
 function place(button){
  tip.textContent=button.dataset.tip;tip.hidden=false;
  const b=button.getBoundingClientRect(),w=tip.offsetWidth;
  tip.style.left=Math.max(8,Math.min(innerWidth-w-8,b.left+b.width/2-w/2))+'px';tip.style.top=(b.bottom+8)+'px';
 }
 function show(button){current=button;button.setAttribute('aria-describedby',tip.id);place(button);}
 function hide(){clearTimeout(timer);timer=null;if(current)current.removeAttribute('aria-describedby');current=null;tip.hidden=true;}
 for(const button of nav.querySelectorAll('[data-tip]')){
  button.addEventListener('pointerenter',e=>{if(e.pointerType==='touch')return;hide();timer=setTimeout(()=>{timer=null;show(button);},delay);});
  button.addEventListener('pointerleave',hide);
  button.addEventListener('focus',()=>{if(button.matches(':focus-visible')){hide();show(button);}});
  button.addEventListener('blur',hide);
  // A toggle keeps its tooltip open to show its new state; a button that opens a dialog closes it.
  button.addEventListener('click',()=>{if(!button.hasAttribute('aria-pressed'))hide();});
 }
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&current)hide();});
 // A toggle renames itself while its tooltip is open (Sound on → Sound off): keep the visible text current.
 return {refresh(button){if(current===button)place(button);},get open(){return current;}};
}
