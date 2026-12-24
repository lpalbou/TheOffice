// Runs inside the preview, capturing its current viewport rather than reloading it.
// Only the office may ask: the preview server fills OFFICE with the office's own origins,
// so another page that frames this preview cannot read its pixels.
const OFFICE=/*__OFFICE_ORIGINS__*/[];
// The keyboard. A page often listens on a single element (a game on its canvas), and a click on one of the office's own
// controls (the list, Maximize, Full screen) takes the keyboard out of the preview. Focusing the frame from outside
// only reaches the page's body, where such a page hears nothing. So the office asks, and the page restores what it had
// focused itself; a page that has focused nothing yet gets its first element that asks for keys.
let lastFocus=null;
addEventListener('focusin',event=>{const target=event.composedPath?.()[0]||event.target;if(target instanceof Element&&target!==document.body)lastFocus=target;},true);
// Only the office's request itself brings focus into this window. Everything that follows it (the retries, the wait for a
// late canvas) acts only while this window still has focus: once you click or type somewhere else in the office, nothing
// here may pull the keyboard back. Without that rule a page with a busy interface took 28 of 29 characters typed in the
// office's terminal during the seconds after it loaded.
function takeKeyboard(asked=false){
 if(asked)window.focus();else if(!document.hasFocus())return false;
 for(const target of [lastFocus,document.querySelector('[autofocus]'),document.querySelector('canvas[tabindex]:not([tabindex^="-"])')]){
  if(!target?.isConnected)continue;
  target.focus({preventScroll:true});
  if(document.activeElement===target)return true;
 }
 return false;
}
// When the keyboard comes from the office page, the browser focuses this window a moment after the request arrives and
// puts the focus back on the body (WebKit, the engine of Safari, does). The request therefore stays open for a second:
// it is applied again when the window receives focus, and twice more by the clock if the body is still what is focused.
let keyboardWanted=0;
const keyboardLost=()=>performance.now()<keyboardWanted&&document.hasFocus()&&(!document.activeElement||document.activeElement===document.body);
addEventListener('focus',()=>{if(keyboardLost())takeKeyboard();});
let waiting=null;
function requestKeyboard(){
 keyboardWanted=performance.now()+1000;waiting?.disconnect();waiting=null;
 const found=takeKeyboard(true);
 for(const delay of [60,250])setTimeout(()=>{if(keyboardLost())takeKeyboard();},delay);
 if(found)return;
 // Nothing to focus yet: a page that builds its interface after loading (a game that first fetches its assets) adds
 // its canvas later. Wait for it, for a few seconds, only while the page has focused nothing itself and still has focus.
 const watch=waiting=new MutationObserver(()=>{
  const idle=!document.activeElement||document.activeElement===document.body;
  if(!idle||!document.hasFocus()||takeKeyboard()){watch.disconnect();if(waiting===watch)waiting=null;}
 });
 watch.observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['tabindex','autofocus']});
 setTimeout(()=>{watch.disconnect();if(waiting===watch)waiting=null;},8000);
}
addEventListener('message',async event=>{
 if(event.source!==parent||!OFFICE.includes(event.origin))return;
 if(event.data?.type==='atelier:focus'){requestKeyboard();return;}
 if(event.data?.type!=='atelier:capture')return;
 const id=event.data.id,reply=message=>parent.postMessage(message,event.origin);
 try{const canvas=await html2canvas(document.body,{backgroundColor:null,x:scrollX,y:scrollY,width:innerWidth,height:innerHeight,windowWidth:innerWidth,windowHeight:innerHeight,scale:1,logging:false,useCORS:false});reply({type:'atelier:captured',id,image:canvas.toDataURL('image/png'),viewport:{width:innerWidth,height:innerHeight,scrollX,scrollY},url:location.href});}
 catch(error){reply({type:'atelier:captured',id,error:String(error)});}
});
