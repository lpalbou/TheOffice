"""Preview hosting: every preview site is served at the root of its own origin.

A *site* is a directory the human or QA can open as a running web app: the live
project workspace, or one saved snapshot (an accepted build or an approved
design). Each site gets its own loopback port, so the team's static web code
runs as it would on any static web host:

- ES modules, workers, WebAssembly and root-absolute paths (`/js/main.js`)
  resolve inside the site, never inside another project or another saved build;
- fetch/XHR to the site's own files work; single-page-app deep links load the
  nearest `index.html`;
- per-origin storage (localStorage, IndexedDB) belongs to one site. Cookies are
  scoped by browsers to the host, not the port, so all previews share one cookie
  jar; the office ignores cookies (see server.py).

The office UI/API runs on a different port, so a preview is cross-origin to it
and cannot read or mutate office state. That is what makes it safe for the
office UI to embed previews with `allow-same-origin`: a sandboxed frame can only
escape its sandbox when it shares an origin with its parent. Build steps and
server-side code are not run here.
"""
import io
import json
import os
import random
import re
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlparse

from theoffice.workfiles import SNAPSHOT_DIRS

HERE = Path(__file__).resolve().parent
BRIDGE = '<script src="/__atelier/html2canvas.js"></script><script src="/__atelier/capture.js"></script>'
CAPTURE = HERE / 'static/preview-capture.js'
HTML2CANVAS = HERE / 'static/vendor/html2canvas.min.js'
ORIGINS_SLOT = '/*__OFFICE_ORIGINS__*/[]'
DECLARED_CHARSET = re.compile(rb'<meta[^>]+charset', re.I)


class PreviewServer(ThreadingHTTPServer):
    # Module graphs, assets and polling can arrive in one browser burst.
    request_queue_size = 128
    daemon_threads = True
    office_origins = ()   # pages allowed to ask this site for a screenshot
    cors = 'any'          # who may read this site's bytes cross-origin: any | office | off (see docs/configuration.md)
    last_used = 0.0       # monotonic time of the last request served
    mounts = {}           # first path segment -> directory served when the site lacks it


class PreviewHandler(SimpleHTTPRequestHandler):
    """Serve one directory as a web site, with the office capture bridge in HTML pages."""
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      '.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm',
                      '.json': 'application/json', '.map': 'application/json',
                      '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json',
                      '.webmanifest': 'application/manifest+json'}

    def send_head(self):
        """Resolve a request (GET and HEAD alike) to a file; HTML pages get the capture bridge."""
        self.server.last_used = time.monotonic()   # a site is in use when something loads from it
        if self.headers.get('Service-Worker') == 'script':
            # Preview origins are loopback ports that can be reassigned, and an installed
            # worker would keep answering for its scope with stale or foreign pages.
            self.send_error(403, 'Service workers are not installed in office previews'); return None
        route = urlparse(self.path).path
        if route == '/__atelier/capture.js':
            origins = json.dumps(list(getattr(self.server, 'office_origins', ())))
            return self._page(CAPTURE.read_text().replace(ORIGINS_SLOT, origins).encode(), 'text/javascript; charset=utf-8')
        if route == '/__atelier/html2canvas.js': return self._page(HTML2CANVAS.read_bytes(), 'text/javascript; charset=utf-8')
        p = Path(self.translate_path(self.path))
        if p.is_dir() and route.endswith('/'):
            p = next((p / name for name in ('index.html', 'index.htm') if (p / name).is_file()), p)
        if not p.exists() and self._client_route(route):
            # Single-page apps route on the client: a deep link loads the nearest
            # index.html above it, as on a static host configured for SPAs.
            p = self._nearest_index(route) or p
        if p.is_file() and p.suffix.lower() in ('.html', '.htm'):
            body = p.read_bytes()
            # The page's own encoding (BOM or <meta charset>) wins; otherwise UTF-8, the
            # web default for authored files. The appended bridge is plain ASCII.
            declared = body.startswith((b'\xef\xbb\xbf', b'\xff\xfe', b'\xfe\xff')) or DECLARED_CHARSET.search(body[:1024])
            return self._page(body + BRIDGE.encode(), 'text/html' if declared else 'text/html; charset=utf-8')
        return super().send_head()

    def _client_route(self, route):
        last = route.rstrip('/').rsplit('/', 1)[-1]
        navigating = self.headers.get('Sec-Fetch-Mode') == 'navigate' or 'text/html' in self.headers.get('Accept', '')
        return navigating and '.' not in last

    def _nearest_index(self, route):
        root = Path(self.directory).resolve()
        parts = [p for p in unquote(route).strip('/').split('/') if p]
        for depth in range(len(parts), -1, -1):
            candidate = Path(self.translate_path('/' + '/'.join(parts[:depth]) + '/')) / 'index.html'
            if candidate.is_file() and candidate.resolve().is_relative_to(root): return candidate
        return None

    def _page(self, body, content_type):
        self.send_response(200); self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body))); self.end_headers()
        return io.BytesIO(body)

    def translate_path(self, path):
        raw = unquote(urlparse(path).path)
        root = Path(self.directory).resolve()
        parts = raw.strip('/').split('/')
        if '\x00' in raw or any(p.startswith('.') for p in parts): return str(root / '__not_found__')
        mount = getattr(self.server, 'mounts', {}).get(parts[0]) if parts else None
        if mount is not None and not (root / parts[0]).exists():
            root, parts = Path(mount).resolve(), parts[1:]
        candidate = (root / '/'.join(parts)).resolve()
        if not candidate.is_relative_to(root) or any(p.startswith('.') for p in candidate.relative_to(root).parts):
            return str(root / '__not_found__')
        return str(candidate)

    def end_headers(self):
        # Local SVG/document embeds belong to this isolated preview site, like its scripts.
        # Cross-origin object/embed loads remain blocked; Office is a separate origin.
        self.send_header('Content-Security-Policy', "connect-src 'self' blob: data:; object-src 'self'; base-uri 'self'")
        self.send_header('Cache-Control', 'no-store')
        allowed = self._cors_origin()
        if allowed:
            self.send_header('Access-Control-Allow-Origin', allowed)
            if allowed != '*': self.send_header('Vary', 'Origin')
        super().end_headers()

    def _cors_origin(self):
        """The Access-Control-Allow-Origin value for this request, or None. `any` serves every page
        (the default, for testing tools and pages on other ports); `office` serves only the office
        page (images drawn on the 3D wall need it); `off` serves none. Pages never get credentials."""
        mode = getattr(self.server, 'cors', 'any')
        if mode == 'any': return '*'
        origin = self.headers.get('Origin')
        if mode == 'office' and origin and origin in getattr(self.server, 'office_origins', ()): return origin
        return None

    def do_OPTIONS(self):
        """CORS preflight: allowed exactly when a plain request from that page would be."""
        allowed = self._cors_origin()
        self.send_response(204 if allowed else 403)
        if allowed:
            self.send_header('Access-Control-Allow-Methods', 'GET, HEAD, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', self.headers.get('Access-Control-Request-Headers') or '*')
            self.send_header('Access-Control-Max-Age', '600')
        self.send_header('Content-Length', '0'); self.end_headers()

    def list_directory(self, path): self.send_error(404)

    def log_message(self, *args): pass


def site_for(workspace, path):
    """Split a project-relative path into (site root, path inside that site).

    `accepted-builds/<key>/...` and `approved-designs/<key>/...` are their own
    sites; everything else belongs to the live workspace site."""
    parts = PurePosixPath(str(path)).parts
    if not parts or parts[0] in ('/', '..') or any(p in ('', '.', '..') or p.startswith('.') for p in parts):
        raise ValueError('Preview paths are project-relative and cannot leave the project.')
    workspace = Path(workspace)
    if parts[0] in SNAPSHOT_DIRS:
        if len(parts) < 3: raise ValueError('A saved snapshot path must name a file inside the snapshot.')
        return workspace / parts[0] / parts[1], '/'.join(parts[2:])
    return workspace, '/'.join(parts)


def entry_path(inner):
    """URL path for an entry: an index.html is opened as its folder, as hosts serve it."""
    folder, _, name = inner.rpartition('/')
    return quote(folder + '/' if folder else '') if name == 'index.html' else quote(inner)


class PreviewSites:
    """One loopback HTTP server per site directory, started on first use.

    Each site keeps its port across office restarts when it can (`state_file`), so its
    origin, and the browser storage the human built up while testing, stays the same.
    A port a site has ever used is never handed to another site, so no site inherits
    another's storage. Servers idle for `idle_seconds` are stopped once more than
    `max_sites` run; a site in use is never stopped."""

    CORS_MODES = ('any', 'office', 'off')

    def __init__(self, host='127.0.0.1', state_file=None, max_sites=64, idle_seconds=900, cors=None, ports=None, public_origin=None, public_port_shift=0):
        self.host = host
        self.cors = cors or os.getenv('OFFICE_PREVIEW_CORS', 'any')
        if self.cors not in self.CORS_MODES: raise ValueError(f'OFFICE_PREVIEW_CORS must be one of {", ".join(self.CORS_MODES)}, not {self.cors!r}.')
        # Sites normally take random loopback ports. A hosted office (behind a reverse proxy) binds them
        # in a fixed range the proxy forwards, and tells browsers the proxy's origin for each site:
        # `public_origin` is a template with {port}, `public_port_shift` maps a local port to its public one.
        self.ports = self._port_range(ports if ports is not None else os.getenv('OFFICE_PREVIEW_PORTS', ''))
        self.public_origin = public_origin if public_origin is not None else os.getenv('OFFICE_PUBLIC_PREVIEW_ORIGIN', '')
        self.public_port_shift = int(public_port_shift or os.getenv('OFFICE_PUBLIC_PREVIEW_PORT_SHIFT', '0'))
        if self.public_origin and '{port}' not in self.public_origin: raise ValueError('OFFICE_PUBLIC_PREVIEW_ORIGIN must contain {port}, e.g. https://host:{port}.')
        self.state_file = Path(state_file) if state_file else None
        self.max_sites = max_sites
        self.idle_seconds = idle_seconds
        self.office_origins = []   # filled by the office server once its port is known
        self._lock = threading.Lock()
        self._servers = {}
        self._used = {}
        self._ports, self._retired = {}, set()
        if self.state_file and self.state_file.is_file():
            try:
                saved = json.loads(self.state_file.read_text())
                self._ports = {str(k): int(v) for k, v in saved.get('sites', {}).items()}
                self._retired = {int(p) for p in saved.get('retired', [])}
            except (ValueError, TypeError, AttributeError): self._ports, self._retired = {}, set()
            # A deleted site's port stays reserved: its browser storage must not reappear elsewhere.
            for root in [r for r in self._ports if not Path(r).is_dir()]:
                self._retired.add(self._ports.pop(root))

    def _save(self):
        if not self.state_file: return
        tmp = self.state_file.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(sites=self._ports, retired=sorted(self._retired)), indent=1)); tmp.replace(self.state_file)

    @staticmethod
    def _port_range(spec):
        """(low, high) from 'low-high', or None for random loopback ports."""
        if isinstance(spec, tuple): return spec
        if not spec: return None
        try: low, high = (int(x) for x in str(spec).split('-', 1))
        except ValueError: raise ValueError('OFFICE_PREVIEW_PORTS must be low-high, e.g. 18800-18831.')
        if not 1024 <= low <= high <= 65535: raise ValueError('OFFICE_PREVIEW_PORTS must be an increasing range above 1024.')
        return low, high

    def _bind(self, root):
        handler = partial(PreviewHandler, directory=str(root))
        remembered = self._ports.get(str(root))
        if remembered and (not self.ports or self.ports[0] <= remembered <= self.ports[1]):
            try: return PreviewServer((self.host, remembered), handler)
            except OSError: self._retired.add(remembered)   # taken elsewhere now; never reuse it
        reserved = set(self._ports.values()) | self._retired
        if self.ports:
            # A fixed range is small and forwarded port by port: take the lowest free one, and say so when none is left.
            for port in range(self.ports[0], self.ports[1] + 1):
                if port in reserved: continue
                try: return PreviewServer((self.host, port), handler)
                except OSError: continue
            raise OSError(f'No free preview port left in {self.ports[0]}-{self.ports[1]}: every port is held by a site or retired. Widen OFFICE_PREVIEW_PORTS.')
        for _ in range(200):
            port = random.randint(20000, 60999)
            if port in reserved: continue
            try: return PreviewServer((self.host, port), handler)
            except OSError: continue
        raise OSError('No free loopback port for a preview site.')

    def public(self, origin):
        """The origin browsers use for a site: the proxy's when the office is hosted, else the site's own."""
        if not self.public_origin: return origin
        port = int(origin.rsplit(':', 1)[1])
        return self.public_origin.format(port=port + self.public_port_shift)

    def origin(self, root, touch=True):
        """The site's origin, starting its server if needed. `touch=False` for listings rebuilt
        every poll: only a built URL or a served request counts as use. The site asked for is
        never the one stopped to make room: its origin is returned running."""
        root = Path(root).resolve()
        with self._lock:
            server = self._servers.get(root)
            if server is None:
                server = self._bind(root)
                server.office_origins = self.office_origins; server.cors = self.cors
                if root.parent.name in SNAPSHOT_DIRS:
                    # Customer attachments stay in the project dossier, not in saved copies
                    # (those are downloaded and shared); snapshots read them from there.
                    server.mounts = {'dossier': root.parent.parent / 'dossier'}
                threading.Thread(target=server.serve_forever, kwargs=dict(poll_interval=0.1), daemon=True, name=f'preview:{root.name}').start()
                self._servers[root] = server
                if self._ports.get(str(root)) != server.server_port:
                    self._ports[str(root)] = server.server_port; self._save()
            now = time.monotonic()
            if touch: self._used[root] = now
            else: self._used.setdefault(root, now)
            if len(self._servers) > self.max_sites:
                last = {r: max(t, self._servers[r].last_used) for r, t in self._used.items()}
                for idle in [r for r, t in sorted(last.items(), key=lambda x: x[1]) if r != root and now - t > self.idle_seconds]:
                    if len(self._servers) <= self.max_sites: break
                    self._used.pop(idle); self._stop(self._servers.pop(idle))
            return f'http://{self.host}:{server.server_port}'

    @staticmethod
    def _stop(server):
        server.shutdown(); server.server_close()

    def url(self, workspace, path):
        root, inner = site_for(workspace, path)
        return self.origin(root) + '/' + entry_path(inner)

    def shutdown(self):
        with self._lock:
            servers, self._servers, self._used = list(self._servers.values()), {}, {}
        for server in servers:
            self._stop(server)
