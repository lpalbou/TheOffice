"""Previews run any web code the team writes: one loopback origin per site."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.preview import PreviewSites, site_for


def get(url):
    with urlopen(url, timeout=5) as r:
        return r.status, r.headers, r.read()  # case-insensitive header access


def frozen_clock(clock):
    """Site use is measured on preview.py's monotonic clock; tests move it by hand."""
    return patch('theoffice.preview.time', SimpleNamespace(monotonic=lambda: clock[0]))


class SiteMapping(unittest.TestCase):
    def test_workspace_and_snapshot_sites(self):
        ws = Path('/w')
        self.assertEqual(site_for(ws, 'index.html'), (ws, 'index.html'))
        self.assertEqual(site_for(ws, 'src/js/main.js'), (ws, 'src/js/main.js'))
        self.assertEqual(site_for(ws, 'accepted-builds/3-v2-ab/index.html'), (ws / 'accepted-builds/3-v2-ab', 'index.html'))
        self.assertEqual(site_for(ws, 'approved-designs/d-v1-x/design/p.html'), (ws / 'approved-designs/d-v1-x', 'design/p.html'))

    def test_paths_cannot_leave_or_reach_hidden_files(self):
        for bad in ('../x.html', '/etc/passwd', '.office.json', 'a/../../b', 'a/.qa/x.png', 'accepted-builds/k', ''):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                site_for(Path('/w'), bad)


class SiteServing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = Path(self.tmp.name)
        self.ws = root / 'ws'
        (self.ws / 'js').mkdir(parents=True)
        (self.ws / 'index.html').write_text('<script type="module" src="/js/main.js"></script>')
        (self.ws / 'js/main.js').write_text('export const site="live";')
        (self.ws / 'js/mod.mjs').write_text('export default 1;')
        (self.ws / 'game.wasm').write_bytes(b'\0asm')
        (self.ws / '.secret').write_text('no')
        snap = self.ws / 'accepted-builds/1-v1-aa'
        (snap / 'js').mkdir(parents=True)
        (snap / 'index.html').write_text('<p>saved</p>')
        (snap / 'js/main.js').write_text('export const site="saved";')
        self.sites = PreviewSites()

    def tearDown(self):
        self.sites.shutdown(); self.tmp.cleanup()

    def test_each_site_is_its_own_origin_and_stable(self):
        live, saved = self.sites.origin(self.ws), self.sites.origin(self.ws / 'accepted-builds/1-v1-aa')
        self.assertNotEqual(live, saved)
        self.assertEqual(live, self.sites.origin(self.ws))
        self.assertRegex(live, r'^http://127\.0\.0\.1:\d+$')

    def test_root_absolute_paths_resolve_inside_their_own_site(self):
        live = self.sites.url(self.ws, 'index.html').rsplit('/', 1)[0]
        saved = self.sites.url(self.ws, 'accepted-builds/1-v1-aa/index.html').rsplit('/', 1)[0]
        self.assertEqual(get(live + '/js/main.js')[2], b'export const site="live";')
        self.assertEqual(get(saved + '/js/main.js')[2], b'export const site="saved";')

    def test_html_gets_capture_bridge_at_entry_and_directory_root(self):
        origin = self.sites.origin(self.ws)
        for path in ('/index.html', '/'):
            status, headers, body = get(origin + path)
            self.assertEqual(status, 200)
            self.assertIn(b'/__atelier/capture.js', body, path)
            self.assertTrue(headers['Content-Type'].startswith('text/html'))
        self.assertEqual(get(origin + '/__atelier/capture.js')[0], 200)

    def test_policy_lets_the_app_use_its_own_origin(self):
        _, headers, _ = get(self.sites.origin(self.ws) + '/index.html')
        csp = headers['Content-Security-Policy']
        self.assertIn("connect-src 'self'", csp)
        self.assertIn("object-src 'self'", csp)
        self.assertNotIn('sandbox', csp)
        self.assertIn("blob: data:", csp)

    def test_cross_origin_reads_follow_the_cors_mode(self):
        # `any` (the default) lets every page and tool read a site; `office` lets only the office page
        # (the 3D wall draws design images on WebGL textures, which needs an untainted canvas); `off` lets none.
        self.sites.office_origins[:] = ['http://127.0.0.1:8780']
        url = self.sites.origin(self.ws) + '/index.html'
        def allow(origin, method='GET'):
            req = Request(url, headers={'Origin': origin} if origin else {}, method=method)
            try:
                with urlopen(req, timeout=5) as r: return r.status, r.headers['Access-Control-Allow-Origin'], r.headers['Vary']
            except HTTPError as err: return err.code, None, None
        self.assertEqual(self.sites.cors, 'any')
        self.assertEqual(allow('http://any.example'), (200, '*', None)); self.assertEqual(allow(None)[1], '*')
        self.assertEqual(allow('http://any.example', 'OPTIONS')[0], 204)
        for server in self.sites._servers.values(): server.cors = 'office'
        self.assertEqual(allow('http://127.0.0.1:8780'), (200, 'http://127.0.0.1:8780', 'Origin'))
        self.assertEqual(allow('http://evil.example'), (200, None, None)); self.assertEqual(allow(None)[1], None)
        self.assertEqual(allow('http://evil.example', 'OPTIONS')[0], 403)
        for server in self.sites._servers.values(): server.cors = 'off'
        self.assertEqual(allow('http://127.0.0.1:8780')[1], None)
        with self.assertRaisesRegex(ValueError, 'OFFICE_PREVIEW_CORS'): PreviewSites(cors='everyone')

    def test_a_hosted_office_binds_a_fixed_port_range_and_tells_browsers_the_proxy_origin(self):
        # Behind a reverse proxy the sites take the lowest free port of a small range the proxy forwards,
        # and the UI is given the proxy's origin for each site; QA on the host keeps the loopback origin.
        with tempfile.TemporaryDirectory() as root:
            a, b, c = (Path(root, n) for n in 'abc')
            for d in (a, b, c): d.mkdir()
            hosted = PreviewSites(ports='18800-18801', public_origin='https://athena.example:{port}', public_port_shift=-10000)
            try:
                first, second = hosted.origin(a), hosted.origin(b)
                self.assertEqual([int(o.rsplit(':', 1)[1]) for o in (first, second)], [18800, 18801])
                self.assertEqual(hosted.public(first), 'https://athena.example:8800')
                with self.assertRaisesRegex(OSError, 'No free preview port left in 18800-18801'): hosted.origin(c)
                self.assertEqual(hosted.url(a, 'index.html'), first + '/')   # local, for the browser runner on the host
            finally: hosted.shutdown()
            self.assertEqual(PreviewSites().public('http://127.0.0.1:5'), 'http://127.0.0.1:5')   # not hosted: the site's own origin
            for bad in ('18800', '70000-70001', '9000-8000'):
                with self.assertRaisesRegex(ValueError, 'OFFICE_PREVIEW_PORTS'): PreviewSites(ports=bad)
            with self.assertRaisesRegex(ValueError, 'must contain {port}'): PreviewSites(public_origin='https://athena.example')

    def test_module_and_binary_mime_types(self):
        origin = self.sites.origin(self.ws)
        self.assertEqual(get(origin + '/js/main.js')[1]['Content-Type'], 'text/javascript')
        self.assertEqual(get(origin + '/js/mod.mjs')[1]['Content-Type'], 'text/javascript')
        self.assertEqual(get(origin + '/game.wasm')[1]['Content-Type'], 'application/wasm')

    def test_head_and_get_agree_and_charset_is_the_pages_own(self):
        origin = self.sites.origin(self.ws)
        _, got, body = get(origin + '/index.html')
        with urlopen(Request(origin + '/index.html', method='HEAD'), timeout=5) as r:
            self.assertEqual(int(r.headers['Content-Length']), len(body))
        self.assertEqual(got['Content-Type'], 'text/html; charset=utf-8')  # undeclared: the web default
        (self.ws / 'latin.html').write_bytes('<meta charset="iso-8859-1"><p>caf\xe9</p>'.encode('latin-1'))
        self.assertEqual(get(origin + '/latin.html')[1]['Content-Type'], 'text/html')  # the page's own declaration wins

    def test_index_htm_directory_gets_the_capture_bridge(self):
        (self.ws / 'docs').mkdir(); (self.ws / 'docs/index.htm').write_text('<p>docs</p>')
        self.assertIn(b'/__atelier/capture.js', get(self.sites.origin(self.ws) + '/docs/')[2])

    def test_single_page_app_deep_links_load_the_entry_but_missing_files_404(self):
        origin = self.sites.origin(self.ws)
        page = Request(origin + '/levels/3', headers={'Accept': 'text/html'})
        with urlopen(page, timeout=5) as r: self.assertIn(b'/js/main.js', r.read())
        for missing in (Request(origin + '/levels/3'), Request(origin + '/js/missing.js', headers={'Accept': 'text/html'})):
            with self.subTest(url=missing.full_url), self.assertRaises(HTTPError) as err: urlopen(missing, timeout=5)
            self.assertEqual(err.exception.code, 404)

    def test_nested_app_deep_links_load_the_nearest_index(self):
        (self.ws / 'game').mkdir(); (self.ws / 'game/index.html').write_text('<p>GAME</p>')
        page = Request(self.sites.origin(self.ws) + '/game/level/2', headers={'Accept': 'text/html'})
        with urlopen(page, timeout=5) as r: self.assertIn(b'GAME', r.read())

    def test_snapshots_read_the_customer_dossier_without_copying_it(self):
        (self.ws / 'dossier').mkdir(); (self.ws / 'dossier/logo.svg').write_text('<svg id="brand"/>')
        saved = self.sites.origin(self.ws / 'accepted-builds/1-v1-aa')
        self.assertEqual(get(saved + '/dossier/logo.svg')[2], b'<svg id="brand"/>')
        self.assertFalse((self.ws / 'accepted-builds/1-v1-aa/dossier').exists())

    def test_service_workers_are_refused(self):
        with self.assertRaises(HTTPError) as err:
            urlopen(Request(self.sites.origin(self.ws) + '/js/main.js', headers={'Service-Worker': 'script'}), timeout=5)
        self.assertEqual(err.exception.code, 403)

    def test_null_byte_is_a_404_not_a_dropped_connection(self):
        with self.assertRaises(HTTPError) as err: get(self.sites.origin(self.ws) + '/index%00.html')
        self.assertEqual(err.exception.code, 404)

    def test_sites_keep_their_port_across_restarts_and_stay_bounded(self):
        state = Path(self.tmp.name) / 'ports.json'
        first = PreviewSites(state_file=state)
        live = first.origin(self.ws); first.shutdown()
        busy = PreviewSites(state_file=state, max_sites=1)
        self.assertEqual(busy.origin(self.ws), live)
        saved = busy.origin(self.ws / 'accepted-builds/1-v1-aa')
        self.assertEqual(len(busy._servers), 2)  # sites in use are never stopped, even over the cap
        busy.shutdown()
        idle = PreviewSites(state_file=state, max_sites=1, idle_seconds=0)
        idle.origin(self.ws); self.assertEqual(idle.origin(self.ws / 'accepted-builds/1-v1-aa'), saved)
        self.assertEqual(len(idle._servers), 1)
        self.assertEqual(idle.origin(self.ws), live)  # an idle site restarts on its remembered port
        self.assertNotEqual(saved, live)
        idle.shutdown()

    def test_the_site_asked_for_is_never_the_one_stopped(self):
        clock = [1000.0]; sites = PreviewSites(max_sites=1, idle_seconds=60); self.addCleanup(sites.shutdown)
        with frozen_clock(clock):
            sites.origin(self.ws, touch=False); sites.origin(self.ws / 'accepted-builds/1-v1-aa', touch=False)
            clock[0] += 100   # both idle; the listing asks for the live site again
            live = sites.origin(self.ws, touch=False)
        self.assertEqual(get(live + '/js/main.js')[2], b'export const site="live";')
        self.assertEqual(list(sites._servers), [self.ws.resolve()])

    def test_hidden_and_escaping_paths_are_not_served(self):
        origin = self.sites.origin(self.ws)
        for path in ('/.secret', '/%2e%2e/ws/index.html', '/js/../../ws/.secret'):
            with self.subTest(path=path), self.assertRaises(HTTPError) as err:
                get(origin + path)
            self.assertEqual(err.exception.code, 404)


class OfficePreviews(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name); self.o.new_project('Previewable')
        self.o.path('index.html').write_text('<p>live</p>')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_the_ui_site_map_carries_the_public_origin(self):
        self.o.preview_sites.public_origin = 'https://athena.example:{port}'; self.o.preview_sites.public_port_shift = 0
        try:
            sites = self.o.preview_site_map()
            self.assertTrue(sites[''].startswith('https://athena.example:'), sites)
        finally: self.o.preview_sites.public_origin = ''

    def test_snapshot_publishes_site_map_instead_of_shared_port(self):
        t = self.o.create_task('App', state='backlog'); t['preview'] = 'index.html'
        t['presentation'] = dict(preview='accepted-builds/1-v1-aa/index.html')
        state = self.o.snapshot()
        self.assertNotIn('preview_port', state)
        sites = state['preview_sites']
        self.assertEqual(set(sites), {'', 'accepted-builds/1-v1-aa'})
        self.assertNotEqual(sites[''], sites['accepted-builds/1-v1-aa'])
        # An index.html entry opens as its folder, as hosts serve it to client-side routers.
        self.assertEqual(self.o.preview_url('index.html'), sites[''] + '/')
        self.assertEqual(self.o.preview_url('accepted-builds/1-v1-aa/index.html'), sites['accepted-builds/1-v1-aa'] + '/')
        self.assertEqual(self.o.preview_url('game/play.html'), sites[''] + '/game/play.html')
        self.assertEqual(get(self.o.preview_url('index.html'))[2].split(b'<script')[0], b'<p>live</p>')

    def test_fresh_presentation_runs_its_snapshot_not_the_live_workspace(self):
        # The UI opens a just-created snapshot before its next state poll, so the
        # presentation itself must carry the snapshot site's URL.
        (self.o.path('js')).mkdir(); self.o.path('js/app.js').write_text('export const v="accepted";')
        t = self.o.create_task('Game', state='backlog')
        t.update(state='review', preview='index.html', review={'status': 'complete', 'verdict': 'pass', 'source_files': self.o.source_manifest()})
        shown = self.o.prepare_presentation(t['id'])
        self.o.path('js/app.js').write_text('export const v="later edit";')
        url = shown['preview_url']
        self.assertEqual(url, self.o.preview_url(shown['preview']))
        self.assertEqual(get(url.rsplit('/', 1)[0] + '/js/app.js')[2], b'export const v="accepted";')
        self.assertNotIn('preview_url', t['presentation'])

    def test_qa_browser_runs_a_modular_app_at_its_site_root(self):
        # The real runner (browser-check.mjs) against a root entry with root-absolute
        # module and stylesheet imports: the shape every project now has.
        self.o.path('css').mkdir(); self.o.path('css/a.css').write_text('body{background:rgb(1, 2, 3)}')
        self.o.path('js').mkdir(); self.o.path('js/dep.js').write_text("export const v='ok';")
        self.o.path('js/main.js').write_text("import {v} from '/js/dep.js'; document.body.dataset.v=v;")
        self.o.path('index.html').write_text('<link rel="stylesheet" href="/css/a.css"><body><script type="module" src="/js/main.js"></script></body>')
        t = self.o.create_task('App', owner='Riley', state='backlog'); t['preview'] = 'index.html'
        run = dict(id='qa1', kind='review', task_id=t['id'], task_version=t['version'], agent='Riley', cancel=False, trace=[])
        browser_test = self.o.tools_for(self.o.agents['Riley'], run)['browser_test']
        report = json.loads(browser_test([
            {'action': 'wait', 'ms': 300},
            {'action': 'assert', 'expression': 'getComputedStyle(document.body).backgroundColor', 'expected': 'rgb(1, 2, 3)'},
            {'action': 'assert', 'expression': 'document.body.dataset.v', 'expected': 'ok'},
        ]))
        self.assertTrue(report['passed'], report)
        refused=json.loads(browser_test([
            {'action':'assert','expression':"fetch('http://127.0.0.1:9/').then(()=>'reached',()=>'refused')",'expected':'refused'},
        ]))
        self.assertTrue(refused['steps'][0]['passed'],refused)
        self.assertFalse(refused['passed'], 'An expected refusal proves isolation, not a clean presentation.')
        self.assertTrue(any('connect-src' in e for e in refused['errors']),refused)


    def test_approved_design_runs_as_a_faithful_site(self):
        self.o.path('design').mkdir(); self.o.path('assets').mkdir()
        self.o.path('design/style.css').write_text('body{color:red}'); self.o.path('assets/logo.svg').write_text('<svg/>')
        self.o.path('design/presentation.html').write_text('<link rel="stylesheet" href="/design/style.css"><img src="/assets/logo.svg">')
        design = self.o.create_task('Design', state='backlog'); design.update(preview='design/presentation.html', solution='Approved look')
        game = self.o.create_task('Game', state='backlog')
        self.o.attach_design_contract(design, game)
        ref = game['design_contract']['preview']
        self.assertTrue(ref.startswith('approved-designs/') and ref.endswith('/design/presentation.html'), ref)
        self.o.path('design/style.css').write_text('body{color:blue}')
        site = self.o.preview_url(ref).rsplit('/design/', 1)[0]
        self.assertEqual(get(site + '/design/style.css')[2], b'body{color:red}')
        self.assertEqual(get(site + '/assets/logo.svg')[2], b'<svg/>')

    def test_listing_a_site_is_not_use_but_serving_or_linking_it_is(self):
        self.o.preview_sites.shutdown(); self.o.preview_sites = sites = PreviewSites(max_sites=1, idle_seconds=60)
        keys = listed, served, linked = 'accepted-builds/1-v1-aa', 'accepted-builds/2-v1-bb', 'accepted-builds/3-v1-cc'
        for i, key in enumerate(keys):
            self.o.path(key).mkdir(parents=True); self.o.path(key + '/index.html').write_text(f'<p>{i}</p>')
            self.o.create_task(f'Result {i}', state='backlog')['presentation'] = dict(preview=key + '/index.html')
        clock = [1000.0]
        with frozen_clock(clock):
            first = self.o.preview_site_map()
            self.assertEqual(set(first), {'', *keys})
            clock[0] += 50; self.o.preview_site_map()          # the UI polls every second: listing is not use
            get(first[served] + '/')                            # a page loads from this site
            self.o.preview_url(linked + '/index.html')          # a URL is handed out for this one
            clock[0] += 20                                      # listed: idle 70 s; served and linked: 20 s
            self.o.preview_url('index.html')                    # real use; over the cap, idle sites stop
        ws = self.o.workspace.resolve()
        self.assertEqual({'' if r == ws else r.relative_to(ws).as_posix() for r in sites._servers}, {'', served, linked})

    def test_one_bad_stored_path_does_not_blank_the_office(self):
        good = self.o.create_task('Good', state='backlog'); good['preview'] = 'index.html'
        bad = self.o.create_task('Legacy', state='backlog'); bad['preview'] = 'accepted-builds/x'
        good['input_paths'] = ['approved-designs/d-v1-x/design/p.html']
        sites = self.o.snapshot()['preview_sites']
        self.assertEqual(set(sites), {'', 'approved-designs/d-v1-x'})

    def test_rooms_share_one_site_registry(self):
        from theoffice.engine import OfficeRooms
        rooms = OfficeRooms(self.tmp.name)
        other = rooms.room(rooms.create('Second')['id'])
        self.assertIs(other.preview_sites, rooms.base.preview_sites)
        rooms.shutdown()


if __name__ == '__main__':
    unittest.main()
