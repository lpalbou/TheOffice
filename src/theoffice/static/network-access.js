// One explicit control for creation and room settings. Research is a separate capability.
export function networkAccessMarkup(id,enabled=false){
 return `<section class="network-access" aria-label="Room network access"><div class="network-access-heading"><div><h3>Program network access</h3><p>For this room’s programs, tests, builds and agent commands</p></div><button type="button" id="${id}" class="network-switch" role="switch" aria-label="Program network access" aria-checked="${enabled}" aria-describedby="${id}-detail"><span class="network-switch-state">${enabled?'ON':'OFF'}</span><span class="network-switch-track" aria-hidden="true"><span></span></span></button></div><p id="${id}-detail" class="network-access-detail" aria-live="polite"></p><p class="network-research"><strong>Web research is available in either mode.</strong> Teammates can search the internet and read URLs even when this switch is OFF.</p></section>`;
}
export function mountNetworkAccess(id){
 const button=document.getElementById(id),detail=document.getElementById(id+'-detail');
 function render(){const on=button.getAttribute('aria-checked')==='true';button.querySelector('.network-switch-state').textContent=on?'ON':'OFF';detail.textContent=on?'ON — Programs, tests, builds and agent commands can reach local services, the LAN and the internet. File sandboxing stays enabled; Office API and preview ports remain blocked.':'OFF — Programs, tests, builds and agent commands run without network access. They cannot contact local services, the LAN or the internet.';}
 button.onclick=()=>{button.setAttribute('aria-checked',String(button.getAttribute('aria-checked')!=='true'));render();};render();
 return {get enabled(){return button.getAttribute('aria-checked')==='true';}};
}
