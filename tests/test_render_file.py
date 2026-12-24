"""render_file: any teammate can look at what a project file renders to, and the model sees the picture."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
import theoffice.engine as engine
from theoffice.engine import Office, TOOL_META
from theoffice.collaboration_policy import allowed_tools, WRITE_TOOLS

TEXT_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="200" viewBox="0 0 400 200">'
            '<rect width="400" height="200" fill="#ffffff"/>{text}</svg>')
LABEL = '<text x="20" y="120" font-size="64" font-family="sans-serif" fill="#000000">Palette</text>'


def pixels(picture):
    return getattr(picture, 'get_flattened_data', picture.getdata)()


def dark_pixels(picture):
    return sum(1 for r, g, b in pixels(picture) if r + g + b < 150)


def near(pixel, expected, tolerance=12):
    return all(abs(a - b) <= tolerance for a, b in zip(pixel, expected))


class RenderFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name); self.o.new_project('Renders')
        self.task = self.o.create_task('Palette', owner='Ada', state='backlog')
        with self.o.lock: self.run = self.o._start(self.o.agents['Ada'], 'Draw the palette.', 'task', self.task['id'], defer=True)
        self.tools = self.o.tools_for(self.o.agents['Ada'], self.run)

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def write(self, rel, content):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content) if isinstance(content, bytes) else p.write_text(content)
        return p

    def render(self, rel, **kwargs):
        return json.loads(self.tools['render_file'](rel, **kwargs))

    def picture(self, rel):
        return Image.open(self.o.workspace / rel).convert('RGB')

    def test_svg_text_is_drawn_attached_and_recorded(self):
        self.write('design/palette.svg', TEXT_SVG.format(text=LABEL))
        out = self.render('design/palette.svg')
        image = out['rendered']
        self.assertRegex(image, r'^\.qa/renders/[0-9a-f]{40}\.png$')
        self.assertEqual((out['path'], out['width'], out['height'], out['intrinsic_size']), ('design/palette.svg', 1100, 620, [400, 200]))
        self.assertIn('look at it before claiming it is correct', out['note'])
        self.assertNotIn('errors', out)
        picture = self.picture(image)
        self.assertEqual(picture.size, (1100, 620))
        self.assertGreater(dark_pixels(picture), 500)   # the label's glyphs are drawn
        # Attached to the model's next turn, through the office-owned path the run resolves.
        self.assertEqual(self.run['requested_media'], [image])
        self.assertEqual(self.o.media_path(image), self.o.workspace / image)
        evidence = self.task['evidence'][-1]
        self.assertEqual(set(evidence), {'kind', 'path', 'image', 'width', 'height', 'time', 'run_id', 'errors'})
        self.assertEqual({k: evidence[k] for k in ('kind', 'path', 'image', 'width', 'height', 'run_id', 'errors')},
                         dict(kind='render', path='design/palette.svg', image=image, width=1100, height=620, run_id=self.run['id'], errors=[]))
        # Control: the same drawing without its label has no dark pixels, so the check above sees text.
        self.write('design/blank.svg', TEXT_SVG.format(text=''))
        self.assertEqual(dark_pixels(self.picture(self.render('design/blank.svg')['rendered'])), 0)

    def test_a_redrawn_file_replaces_its_older_picture(self):
        svg = self.write('design/palette.svg', TEXT_SVG.format(text=LABEL))
        first = self.render('design/palette.svg')['rendered']
        svg.write_text(TEXT_SVG.format(text=LABEL.replace('Palette', 'Swatches')))
        os.utime(svg, ns=(time.time_ns(), svg.stat().st_mtime_ns + 2_000_000_000))
        second = self.render('design/palette.svg')['rendered']
        self.assertNotEqual(first, second)
        self.assertEqual(self.run['requested_media'], [second])
        narrow = self.render('design/palette.svg', width=400, height=300)['rendered']
        self.assertEqual(self.run['requested_media'], [second, narrow])   # another viewport is another view
        self.assertEqual(self.picture(narrow).size, (400, 300))
        self.assertEqual([e['image'] for e in self.task['evidence'] if e['kind'] == 'render'], [first, second, narrow])

    def test_html_module_page_renders_through_its_preview_origin(self):
        self.write('index.html', '<!doctype html><body style="margin:0"><div id="stage" style="height:100vh"></div>'
                                 '<script type="module" src="/js/main.js"></script></body>')
        self.write('js/main.js', 'import {paint} from "./paint.js"; paint([10, 200, 30]);')
        self.write('js/paint.js', 'export const paint = ([r, g, b]) => { document.getElementById("stage").style.background = `rgb(${r},${g},${b})`; };')
        out = self.render('index.html')
        self.assertNotIn('errors', out); self.assertNotIn('not_loaded', out); self.assertNotIn('The content is', out['note'])
        self.assertTrue(near(self.picture(out['rendered']).getpixel((550, 310)), (10, 200, 30)))
        # A saved snapshot is its own site: its root-absolute module is its own copy, not the live one.
        self.write('accepted-builds/1-v1-aa/index.html', self.o.path('index.html').read_text())
        self.write('accepted-builds/1-v1-aa/js/main.js', 'import {paint} from "./paint.js"; paint([20, 40, 220]);')
        self.write('accepted-builds/1-v1-aa/js/paint.js', self.o.path('js/paint.js').read_text())
        snapshot = self.render('accepted-builds/1-v1-aa/index.html')
        self.assertTrue(near(self.picture(snapshot['rendered']).getpixel((550, 310)), (20, 40, 220)))
        # The page's picture changes name when a module it loads changes, so evidence never points at a newer drawing.
        self.write('js/main.js', 'import {paint} from "./paint.js"; paint([200, 30, 10]);')
        again = self.render('index.html')
        self.assertNotEqual(again['rendered'], out['rendered'])
        self.assertTrue(near(self.picture(again['rendered']).getpixel((550, 310)), (200, 30, 10)))

    def test_a_page_is_rendered_with_the_options_in_its_address(self):
        # Ten turns went to "File not found: design/presentation.html?plate=howto&static=1": a page has options, as browser_test's page takes them.
        self.write('design/presentation.html', '<!doctype html><body style="margin:0"><div id="stage" style="height:100vh"></div><script>'
                                               'document.getElementById("stage").style.background=new URLSearchParams(location.search).get("plate")==="howto"?"rgb(10,200,30)":"rgb(200,30,10)";</script></body>')
        plain = self.render('design/presentation.html'); howto = self.render('design/presentation.html?plate=howto&static=1')
        self.assertTrue(near(self.picture(plain['rendered']).getpixel((550, 310)), (200, 30, 10)))
        self.assertTrue(near(self.picture(howto['rendered']).getpixel((550, 310)), (10, 200, 30)))
        self.assertNotEqual(plain['rendered'], howto['rendered'], 'each address has its own picture')
        self.assertEqual(howto['path'], 'design/presentation.html')
        with self.assertRaisesRegex(ValueError, 'File not found: design/missing.html. Check the path with list_files.'): self.render('design/missing.html?plate=howto')

    def test_a_page_that_throws_reports_the_error_and_still_attaches_its_picture(self):
        self.write('broken.html', '<!doctype html><body style="margin:0"><div id="stage" style="height:100vh"></div>'
                                  '<link rel="stylesheet" href="https://example.invalid/theme.css">'
                                  '<script type="module" src="js/start.js"></script><script src="js/missing.js"></script></body>')
        self.write('js/start.js', 'document.getElementById("stage").style.background = "rgb(240, 200, 20)";\n'
                                  'throw new Error("palette.json could not be parsed");')
        out = self.render('broken.html')
        self.assertTrue(any('palette.json could not be parsed' in e for e in out['errors']), out)
        self.assertTrue(any('404' in e and '/js/missing.js' in e for e in out['errors']), out)
        self.assertEqual(out['not_loaded'], ['https://example.invalid/theme.css'])
        self.assertIn('errors', out['note'])
        self.assertTrue(near(self.picture(out['rendered']).getpixel((550, 310)), (240, 200, 20)))
        self.assertEqual(self.run['requested_media'], [out['rendered']])
        self.assertTrue(any('palette.json could not be parsed' in e for e in self.task['evidence'][-1]['errors']))

    def test_markdown_renders_headings_as_the_workstation_shows_them(self):
        self.write('docs/guide.md', '# Palette guide\n\nUse **amber** for actions.\n\n## Usage\n\n##Not a heading\n\n'
                                    '<script>document.title = "ran"</script>\n')
        out = self.render('docs/guide.md')
        self.assertEqual(out['headings'], ['h1 Palette guide', 'h2 Usage'])
        self.assertNotIn('errors', out)
        picture = self.picture(out['rendered'])
        # The workstation's Markdown viewer: light text on its dark editor background (static/style.css).
        self.assertTrue(near(picture.getpixel((1090, 610)), (0x0b, 0x15, 0x1d)))
        self.assertGreater(sum(1 for r, g, b in pixels(picture) if r + g + b > 600), 100)
        self.assertEqual(self.run['requested_media'], [out['rendered']])
        self.assertNotIn('The content is', out['note'])
        # A long document scrolls in the viewer: the result says the picture shows only its top.
        self.write('docs/long.md', '# Long\n\n' + '\n\n'.join(f'Paragraph {i}.' for i in range(120)))
        long = self.render('docs/long.md')
        self.assertRegex(long['note'], r'The content is \d+×\d+ px; this picture shows the top-left 1100×620')
        self.assertGreater(int(long['note'].split('The content is ')[1].split('×')[1].split(' ')[0]), 3000)

    def test_images_are_attached_as_they_are(self):
        Image.new('RGB', (64, 32), (255, 0, 0)).save(self.o.path('sprite.png'))
        out = self.render('sprite.png')
        self.assertEqual((out['rendered'], out['width'], out['height']), ('sprite.png', 64, 32))
        self.assertEqual(self.run['requested_media'], ['sprite.png'])
        self.assertFalse((self.o.workspace / '.qa' / 'renders').exists())   # no browser for an image
        self.assertEqual(self.task['evidence'][-1]['image'], 'sprite.png')
        self.write('broken.png', b'not an image')
        with self.assertRaisesRegex(ValueError, 'broken.png is not a readable PNG image'):
            self.render('broken.png')

    def test_plain_errors_for_missing_unsupported_and_outside_files(self):
        with self.assertRaisesRegex(ValueError, r'File not found: design/missing\.svg'):
            self.render('design/missing.svg')
        self.write('notes.txt', 'plain text')
        with self.assertRaises(ValueError) as err:
            self.render('notes.txt')
        for name in ('.svg', '.html', '.md', '.png', '.txt', 'read_file'):
            self.assertIn(name, str(err.exception))
        self.write('design/palette.svg', TEXT_SVG.format(text=LABEL))
        with self.assertRaisesRegex(ValueError, 'width must be a whole number of pixels from 240 to 2560'):
            self.render('design/palette.svg', width=10)
        for rel in ('../outside.svg', '.office.json', '.qa/renders/x.png'):
            with self.subTest(rel=rel), self.assertRaises(ValueError):
                self.render(rel)
        self.assertNotIn('requested_media', self.run)
        self.assertFalse(any(e['kind'] == 'render' for e in self.task.get('evidence', [])))


class RenderInRuns(unittest.TestCase):
    """Through a real run: the next model turn receives the picture, and rendering never holds the office lock."""

    def test_the_next_turn_sees_the_picture_and_the_office_stays_responsive(self):
        class Model:
            calls = []
            def generate(self, *args, **kwargs):
                self.calls.append(dict(media=list(kwargs.get('media', [])), tools=[t.__name__ for t in kwargs.get('tools', [])]))
                calls = [{'name': 'render_file', 'arguments': {'path': 'design/palette.svg'}, 'call_id': 'look'}] if len(self.calls) == 1 else []
                return SimpleNamespace(content='' if calls else 'The labels are clear.', tool_calls=calls, finish_reason='stop', metadata={})

        model = Model()
        with tempfile.TemporaryDirectory() as tmp:
            office = Office(tmp, llm=model); office.new_project('Look')
            try:
                office.path('design').mkdir(); office.path('design/palette.svg').write_text(TEXT_SVG.format(text=LABEL))
                task = office.create_task('Palette', owner='Ada', state='backlog')
                responsive = []
                def probe():
                    deadline = time.time() + 15
                    while time.time() < deadline and not responsive:
                        run = next((r for r in list(office.runs.values()) if r.get('activity') == 'Looking at a rendered file'), None)
                        if run:
                            got = office.lock.acquire(timeout=0.5); responsive.append(got)
                            if got: office.lock.release()
                        time.sleep(0.005)
                watcher = threading.Thread(target=probe); watcher.start()
                with office.lock: run = office._start(office.agents['Ada'], 'Draw the palette, then look at it.', 'task', task['id'])
                office.pool.shutdown(wait=True); watcher.join()
                self.assertEqual(run['status'], 'completed', run.get('error'))
                self.assertIn('render_file', model.calls[0]['tools'])
                rendered = run['requested_media'][0]
                self.assertEqual(model.calls[0]['media'], [])
                self.assertEqual(model.calls[1]['media'], [str(office.workspace / rendered)])
                self.assertTrue((office.workspace / rendered).is_file())
                self.assertEqual(responsive, [True], 'render_file must run without holding the office state lock')
            finally:
                office.pool.shutdown(wait=True); office.preview_sites.shutdown()


class RenderPolicy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name); self.o.new_project('Policy')

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def test_every_teammate_looks_in_task_review_peer_review_dm_and_consultation_runs_only(self):
        self.assertIn('render_file', TOOL_META); self.assertNotIn('render_file', WRITE_TOOLS)
        for name in ('Theo', 'Ada', 'Linus', 'Mara', 'Riley'):
            agent = self.o.agents[name]
            self.assertIn('render_file', agent['tools'], name)
            # A DM (0170) or a consultation (0330) may be answered by looking at the file it is about.
            for kind in ('task', 'review', 'peer_review', 'dm', 'consultation'):
                self.assertIn('render_file', allowed_tools(agent, dict(kind=kind)), (name, kind))
            for run in (dict(kind='meeting'), dict(kind='chat'), dict(kind='orchestration')):
                self.assertNotIn('render_file', allowed_tools(agent, run), (name, run))
        self.assertIn('render_file', allowed_tools(self.o.agents['Theo'], dict(kind='task'), dict(feedback_for=1)))
        self.assertIn('render_file', self.o.tools_for(self.o.agents['Riley'], {}))

    def test_saved_projects_gain_render_file_where_reading_was_granted(self):
        path = self.o.workspace / '.office.json'
        data = json.loads(path.read_text())
        data.pop('render_tools_version')
        for agent in data['agents'].values(): agent['tools'] = [t for t in agent['tools'] if t != 'render_file']
        data['agents']['Mara']['tools'].remove('read_file')   # a profile without reading gains no looking either
        path.write_text(json.dumps(data))
        reopened = Office(self.tmp.name); reopened.open_project(self.o.project['id'])
        try:
            for name in ('Theo', 'Ada', 'Linus', 'Riley'):
                tools = reopened.agents[name]['tools']
                self.assertEqual(tools[tools.index('read_file') + 1], 'render_file', name)
            self.assertNotIn('render_file', reopened.agents['Mara']['tools'])
            reopened._save()
            self.assertEqual(json.loads(path.read_text())['render_tools_version'], 1)
        finally:
            reopened.pool.shutdown(wait=True)


if __name__ == '__main__':
    unittest.main()
