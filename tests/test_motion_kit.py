"""The motion kit and the eye for motion: install_kit copies the office's runtime into the product; browser_test's frames step captures frames and
motion_summary says what moved; a still scene reads 0, an animated one does not."""
import json
import subprocess
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageDraw

import theoffice.collaboration_policy as collaboration_policy
from theoffice.browser_actions import motion_summary
from theoffice.engine import Office, now

ROOT = Path(__file__).resolve().parents[1]


class Fake:
    def generate(self, *a, **k): raise AssertionError('no model call expected')


class Eye(unittest.TestCase):
    def frames(self, root, moving):
        paths = []
        for i in range(6):
            im = Image.new('RGB', (320, 180), 'black'); d = ImageDraw.Draw(im)
            d.rectangle([20, 20, 120, 80], fill='gray')                                    # a still thing
            if moving: d.rectangle([160 + i * 20, 100, 200 + i * 20, 140], fill='white')  # a thing that moves right, bottom half
            p = root / f'f{i:02d}.png'; im.save(p); paths.append(p)
        return paths

    def test_a_still_scene_reads_zero_and_a_moving_one_names_its_regions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            still = motion_summary(self.frames(root / 'a', False)) if (root / 'a').mkdir() is None else None
            self.assertEqual((still['frames'], still['change_max'], still['still'], still['regions'], still['measured']), (6, 0.0, True, [], True))
            (root / 'b').mkdir(); moving = motion_summary(self.frames(root / 'b', True))
            self.assertEqual(moving['frames'], 6); self.assertGreater(moving['change_max'], 0.005); self.assertFalse(moving['still'])
            self.assertEqual(moving['moments'], [1, 2, 3, 4, 5]); self.assertTrue(all(r.startswith('r3') or r.startswith('r4') for r in moving['regions']), moving['regions'])
            self.assertEqual(motion_summary([root / 'missing.png']), dict(frames=0, measured=False, change_mean=0.0, change_max=0.0, drift=0.0, moments=[], regions=[], still=None))
            (root / 'c').mkdir(); dot = []
            for i in range(6):
                im = Image.new('RGB', (1280, 720), 'black'); d = ImageDraw.Draw(im)
                if i % 2: d.rectangle([600, 300, 610, 310], fill='white')
                q = root / 'c' / f'f{i:02d}.png'; im.save(q); dot.append(q)
            blink = motion_summary(dot); self.assertFalse(blink['still'], 'a blinking 10-pixel dot is motion'); self.assertEqual(blink['regions'], ['r2c2'])
            (root / 'd').mkdir(); fade = []
            for i in range(6):
                v = 32 + i * 8; q = root / 'd' / f'f{i:02d}.png'; Image.new('RGB', (320, 180), (v, v, v)).save(q); fade.append(q)
            slow = motion_summary(fade); self.assertFalse(slow['still'], 'a slow fade drifts'); self.assertGreater(slow['drift'], 0.5)

    def test_the_runner_captures_frames_over_a_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'project'; root.mkdir()
            (root / 'moving.html').write_text('<html><body style="margin:0"><canvas id="c" width="320" height="180"></canvas><script>const c=document.getElementById("c").getContext("2d");let x=0;'
                                              '(function f(){c.fillStyle="#000";c.fillRect(0,0,320,180);c.fillStyle="#fff";c.fillRect(x%280,80,40,40);x+=6;requestAnimationFrame(f)})();</script></body></html>')
            (root / 'still.html').write_text('<html><body style="margin:0"><canvas id="c" width="320" height="180"></canvas><script>const c=document.getElementById("c").getContext("2d");c.fillStyle="#000";c.fillRect(0,0,320,180);c.fillStyle="#fff";c.fillRect(100,80,40,40);</script></body></html>')
            server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(root)))
            thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
            try:
                def watch(page):
                    capture = root / f'{page}.png'
                    proc = subprocess.run(['node', str(ROOT / 'src/theoffice/browser/browser-check.mjs')], input=json.dumps({'url': f'http://127.0.0.1:{server.server_port}/{page}.html', 'actions': [{'action': 'frames', 'ms': 1200, 'every': 200}], 'capture_path': str(capture)}), text=True, capture_output=True, check=True)
                    step = json.loads(proc.stdout)['steps'][0]; self.assertTrue(step['passed'], step)
                    self.assertGreaterEqual(len(step['frames']), 4); files = [capture.parent / name for name in step['frames']]
                    self.assertTrue(all(f.is_file() for f in files)); return motion_summary(files)
                moving = watch('moving'); still = watch('still')
                self.assertFalse(moving['still']); self.assertGreater(moving['change_max'], 0.001); self.assertTrue(moving['regions']); self.assertTrue(moving['measured'])
                self.assertTrue(still['still'], still)
            finally:
                server.shutdown(); server.server_close()


class Kit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Fake()); self.o.new_project('Moor game', brief='An original side-scrolling shooter over a moor, five worlds, played from index.html.')
        self.o._start = lambda agent, prompt, kind, task_id=None, extra=None, defer=False: dict(id='run-kickoff', agent=agent['name'], kind=kind, status='running', task_id=task_id, cancel=False, trace=[], prompt=prompt, created=now())

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def run_of(self, agent, task=None, kind='task'):
        return dict(id=f'run-{agent}', agent=agent, kind=kind, task_id=task['id'] if task else None, task_version=task['version'] if task else None, cancel=False)

    def test_the_kit_is_installed_by_builders_and_recorded(self):
        t = self.o.create_task('Launch sequence', 'Linus', state='backlog', deliverable_type='application', context='Motion.'); t['item'] = dict(kind='core', file='src/launch.js', unit='launch'); t['state'] = 'ongoing'
        run = self.run_of('Linus', t); tools = self.o.tools_for(self.o.agents['Linus'], run); self.assertIn('install_kit', tools)
        said = json.loads(tools['install_kit']('motion', 'src/motion.js'))
        self.assertEqual((said['path'], said['kit']), ('src/motion.js', 'motion')); self.assertIn('Motion.tween(target, {x: 100, alpha: 0}, ms, ease, done)', said['api']); self.assertIn('SEQUENCE', said['api']); self.assertIn('seq.start() restarts', said['api'])
        self.assertEqual((self.o.workspace / 'src/motion.js').read_text(encoding='utf-8'), (ROOT / 'src/theoffice/kits/motion.js').read_text(encoding='utf-8'))
        self.assertIn('src/motion.js', run['created_files']); self.assertEqual(t['evidence'][0]['path'], 'src/motion.js')
        self.assertTrue(any('Installed the motion kit at src/motion.js' in e['text'] for e in self.o.events))
        with self.assertRaisesRegex(ValueError, 'The kits are: motion'): tools['install_kit']('physics')
        with self.assertRaisesRegex(ValueError, r'new \.js file'): tools['install_kit']('motion', 'src/motion.txt')
        (self.o.workspace / 'src/game.js').write_text('const game = 1;\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'never replaces a product file'): tools['install_kit']('motion', 'src/game.js')
        self.assertEqual((self.o.workspace / 'src/game.js').read_text(encoding='utf-8'), 'const game = 1;\n'); json.loads(tools['install_kit']('motion', 'src/motion.js'))   # the same kit again is fine
        with self.assertRaisesRegex(ValueError, 'under src/'): tools['install_kit']('motion', 'node_modules/motion.js')
        from theoffice.collaboration_policy import allowed_tools
        self.assertNotIn('install_kit', allowed_tools(self.o.agents['Riley'], self.run_of('Riley'))); self.assertNotIn('install_kit', allowed_tools(self.o.agents['Theo'], self.run_of('Theo', kind='audit')))
        self.assertIn('install_kit', allowed_tools(self.o.agents['Mara'], self.run_of('Mara'))); self.assertIn('install_kit', collaboration_policy.WRITE_TOOLS)

    def test_the_kit_runs_under_node_and_advances_by_its_clock(self):
        script = ("require(%r); const M=globalThis.Motion; const o={x:0}; M.tween(o,{x:100},1000,'linear'); M.tick(500); const a=o.x; M.tick(500); const b=o.x;"
                  "M.particles.burst(10,10,'explosion'); const n=M.particles.count; M.shake(300,8); M.tick(16); const sh=M.state().shaking;"
                  "const q=new M.Sequence({phases:[{name:'countdown',ms:1000},{name:'launch',ms:1000}]}); M.tick(1200); const ph=q.phase.name; M.tick(1000); const done=q.done; M.tick(0); const z=M.now; M.slowmo(0.25,400); M.tick(400); const ts=M.timeScale; const o2={x:0}; M.tween(o2,{x:10},100); M.tween(o2,{x:-10},100); M.tick(100); const newer=o2.x;"
                  "console.log(JSON.stringify({a,b,n,sh,ph,done,z,ts,newer,state:M.state()}))") % str(ROOT / 'src/theoffice/kits/motion.js')
        out = json.loads(subprocess.run(['node', '-e', script], capture_output=True, text=True, check=True).stdout)
        self.assertEqual((out['a'], out['b']), (50, 100)); self.assertEqual(out['n'], 40); self.assertTrue(out['sh'])
        self.assertEqual((out['ph'], out['done']), ('launch', True)); self.assertEqual(out['state']['sequences'][0]['done'], True)
        self.assertEqual(out['z'], 3016, 'tick(0) advances nothing (a tick is at most a second)'); self.assertEqual(out['ts'], 1, 'slowmo ends after its real milliseconds'); self.assertEqual(out['newer'], -10, 'the newer tween wins')
        self.assertLess((ROOT / 'src/theoffice/kits/motion.js').stat().st_size, 20000, 'the kit stays small')


if __name__ == '__main__':
    unittest.main()
