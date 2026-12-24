"""Fixture: a modular web app served as a preview site, embedded by an office-like page.

Prints one JSON line: {"office": <parent page URL>, "preview": <preview URL>}.
The iframe attributes are read from static/app.js so the test exercises exactly
what the office UI ships."""
import json
import re
import sys
import tempfile
import threading
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.preview import PreviewSites


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args): pass


HERE = Path(__file__).resolve().parents[1]
frame = re.search(r"const PREVIEW_FRAME='([^']+)';", (HERE / 'static/app.js').read_text())
if not frame: raise SystemExit('PREVIEW_FRAME is missing from static/app.js')

APP = {
    'index.html': '<!doctype html><title>Modular</title><link rel="icon" href="data:,"><div id="out">boot</div><script type="module" src="/js/main.js"></script>',
    'js/sprites.js': 'export const SPRITES={ship:[1,2,3]};',
    'js/extra.js': 'export const extra=42;',
    'data/level1.json': '{"stage":1}',
    'js/main.js': '''
import {SPRITES} from '/js/sprites.js';
const r={rootAbsoluteModule:SPRITES.ship.length===3};
const attempt=async(k,f)=>{try{r[k]=await f()}catch(e){r[k]='ERR '+(e.name||'')+': '+e.message}};
await attempt('dynamicImport',async()=>(await import('./extra.js')).extra===42);
await attempt('fetchOwnData',async()=>(await (await fetch('/data/level1.json')).json()).stage===1);
await attempt('localStorage',async()=>{localStorage.setItem('k','v');return localStorage.getItem('k')==='v'});
await attempt('indexedDB',async()=>await new Promise((ok,ko)=>{const q=indexedDB.open('t');q.onsuccess=()=>ok(true);q.onerror=()=>ko(q.error)}));
await attempt('worker',async()=>await new Promise((ok,ko)=>{const w=new Worker(URL.createObjectURL(new Blob(['postMessage(7)'],{type:'text/javascript'})));w.onmessage=e=>ok(e.data===7);w.onerror=ko}));
r.officeIsolated=(()=>{try{return parent.document.title?'OPEN':'OPEN'}catch(e){return 'isolated'}})();
r.externalFetchBlocked=await fetch('http://127.0.0.1:9/').then(()=>false,()=>true);
document.getElementById('out').textContent=JSON.stringify(r);
''',
}

with tempfile.TemporaryDirectory() as tmp:
    ws = Path(tmp) / 'project'
    for rel, text in APP.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True); (ws / rel).write_text(text)
    sites = PreviewSites()
    preview = sites.url(ws, 'index.html')
    office_dir = Path(tmp) / 'office'; office_dir.mkdir()
    (office_dir / 'index.html').write_text(f'<!doctype html><title>Office secret</title><link rel="icon" href="data:,"><iframe id="p" {frame.group(1)} src="{preview}"></iframe>')
    office = ThreadingHTTPServer(('127.0.0.1', 0), partial(Quiet, directory=str(office_dir)))
    sites.office_origins[:] = [f'http://127.0.0.1:{office.server_port}']  # only the office may request screenshots
    threading.Thread(target=office.serve_forever, daemon=True).start()
    print(json.dumps(dict(office=f'http://127.0.0.1:{office.server_port}/index.html', preview=preview)), flush=True)
    try: threading.Event().wait()
    except KeyboardInterrupt: pass
