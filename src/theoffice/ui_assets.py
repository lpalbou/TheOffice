"""Keep an HTML page and its complete ES module graph on the same revision."""
import hashlib
import json
import re
from pathlib import Path


def render_index(static: Path) -> bytes:
    text = (static / 'index.html').read_text()
    paths = sorted(p for p in static.rglob('*') if p.suffix in ('.js', '.css'))
    urls = {}
    for path in paths:
        url = '/static/' + path.relative_to(static).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        urls[url] = url + '?v=' + digest
    imports = {url: versioned for url, versioned in urls.items() if url.endswith('.js')}
    imports['three'] = urls['/static/vendor/three.module.js']
    tag = '<script type="importmap">' + json.dumps({'imports': imports}, separators=(',', ':')) + '</script>'
    text = re.sub(r'<script type="importmap">.*?</script>', lambda _: tag, text, flags=re.S)
    text = re.sub(r'(src|href)="(/static/[^"?]+)(?:\?[^\"]*)?"',
                  lambda m: m[1] + '="' + urls.get(m[2], m[2]) + '"', text)
    return text.encode()
