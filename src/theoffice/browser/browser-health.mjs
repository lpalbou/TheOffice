// Shared by browser QA and file rendering: a loaded page can still contain broken resources.
const bounded=value=>String(value??'').slice(0,700);
export function addError(report,message){const text=bounded(message);if(report.errors.length<40&&!report.errors.includes(text))report.errors.push(text);}
export async function observePageHealth(page,report,{site,ignoreOutsideFailures=false}={}){
 const relevant=url=>!ignoreOutsideFailures||url.startsWith(site+'/');
 page.on('pageerror',e=>addError(report,`${e.name||'Error'}: ${e.message}`));
 page.on('console',m=>{
  if(m.type()!=='error')return;
  const where=m.location()?.url,text=m.text();
  if(ignoreOutsideFailures&&(text.includes('ERR_BLOCKED_BY_CLIENT')||(where&&!relevant(where))))return;
  addError(report,where?`${text} (${where})`:text);
 });
 page.on('requestfailed',request=>{
  const reason=request.failure()?.errorText||'request failed';
  // A deliberate navigation/reload can cancel an old fetch; it is not a broken asset.
  if(reason.includes('ERR_ABORTED')||!relevant(request.url()))return;
  addError(report,`Resource failed: ${request.url()} · ${reason}`);
 });
 page.on('response',response=>{
  if(response.status()<400||!relevant(response.url()))return;
  if(new URL(response.url()).pathname==='/favicon.ico'&&response.request().resourceType()==='other')return;
  addError(report,`HTTP ${response.status()}: ${response.url()}`);
 });
 await page.exposeBinding('__atelierReportPolicyViolation',(_source,event)=>{
  if(event.disposition!=='enforce')return;
  addError(report,`Content policy blocked ${event.directive}: ${event.blocked} (${event.document})`);
 });
 await page.addInitScript(()=>{
  document.addEventListener('securitypolicyviolation',e=>{
   window.__atelierReportPolicyViolation({directive:e.effectiveDirective,blocked:e.blockedURI,document:location.href,disposition:e.disposition}).catch(()=>{});
  },true);
 });
}
export async function checkEmbeddedVisuals(page,report){
 // Off-screen eager images also matter. Lazy images that have not been requested are left for visual QA.
 try{
  const broken=await page.evaluate(()=>{
   const failures=[];
   for(const image of document.images)if((image.currentSrc||image.getAttribute('src'))&&image.complete&&!image.naturalWidth)
    failures.push('Image did not decode: '+(image.currentSrc||image.getAttribute('src')));
   for(const object of document.querySelectorAll('object[data]')){
    const src=object.getAttribute('data');
    if(object.type!=='image/svg+xml'&&!/\.svg(?:[?#]|$)/i.test(src))continue;
    try{if(object.getSVGDocument()?.documentElement?.localName!=='svg')failures.push('Embedded SVG did not load: '+src);}
    catch{failures.push('Embedded SVG is not accessible in this preview: '+src);}
   }
   return failures.slice(0,40);
  });
  for(const failure of broken)addError(report,failure);
 }catch(e){addError(report,'Could not inspect embedded visuals: '+e.message);}
}
