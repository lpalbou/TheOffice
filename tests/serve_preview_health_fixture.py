"""Preview resources, including an unchanged copy of the reported saved design."""
import json
import shutil
import sys
import tempfile
import threading
from functools import partial
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.preview import PreviewSites
HERE=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/'palette.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect id="painted" width="200" height="100" fill="#b9d6a3"/></svg>')
    (root/'index.html').write_text('<h1>Palette</h1><object data="palette.svg" type="image/svg+xml" width="200" height="100"></object>')
    (root/'missing.html').write_text('<h1>Missing image</h1><img src="missing.png">')
    (root/'policy.html').write_text('<meta http-equiv="Content-Security-Policy" content="object-src \'none\'"><h1>Palette</h1><object data="palette.svg" type="image/svg+xml"></object>')
    (root/'console.html').write_text('<h1>Console</h1><script>console.error("Broken renderer without thrown exception")</script>')
    (root/'external.html').write_text('<h1>External</h1><object data="https://example.invalid/palette.svg" type="image/svg+xml"></object>')
    snapshot=HERE/'projects/theforge-strata-a3f55a7a/accepted-builds/10-v0-08da4c6d/design'
    if snapshot.is_dir():shutil.copytree(snapshot,root/'reported')
    sites=PreviewSites();origin=sites.origin(root)
    class Parent(BaseHTTPRequestHandler):
        def do_GET(self):
            body=f'<style>iframe{{width:1280px;height:1000px;border:0}}</style><iframe id="preview" sandbox="allow-scripts allow-forms allow-same-origin allow-modals allow-pointer-lock allow-popups allow-downloads" src="{origin}/index.html"></iframe>'.encode()
            self.send_response(200);self.send_header('Content-Type','text/html');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Parent);server.daemon_threads=True
    threading.Thread(target=server.serve_forever,daemon=True).start()
    print(json.dumps(dict(preview=origin,parent=f'http://127.0.0.1:{server.server_port}',reported=(root/'reported').is_dir())),flush=True)
    try:threading.Event().wait()
    finally:sites.shutdown();server.shutdown();server.server_close()
