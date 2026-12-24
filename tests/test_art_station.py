"""The art station (art_station.py, engine.make_image): Ada makes original pictures with the endpoint's image model;
the office records them, shows them on the wall, refuses borrowed worlds and the customer's pictures, and switches the
quality path's requests from the drawing craft to the station when a model exists."""
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
import theoffice.art_station as art_station
import theoffice.quality_path as quality_path
from theoffice.collaboration_policy import allowed_tools
from theoffice.engine import Office
from test_engine import Fake

ORIGINAL = 'a small original pixel-art fighter craft, teal hull with rust panels, facing right, 16-bit'


def sheet(width=64, height=32, islands=((4, 4, 16, 16), (30, 8, 30, 20))):
    """A transparent PNG with opaque islands (x, y, w, h), as the image model returns a sprite sheet."""
    img = Image.new('RGBA', (width, height), (0, 0, 0, 0)); px = img.load()
    for n, (x, y, w, h) in enumerate(islands):
        for i in range(x, x + w):
            for j in range(y, y + h): px[i, j] = (200 - 40 * n, 50 + 60 * n, 50, 255)
    b = io.BytesIO(); img.save(b, format='PNG')
    return b.getvalue()


class Station(unittest.TestCase):
    def test_a_prompt_describes_an_original_thing(self):
        self.assertEqual(art_station.check_prompt('  ' + ORIGINAL + '\n'), ORIGINAL)
        for borrowed in ('an R-Type style fighter with pods and rust panels', 'a launch tower in the style of the reference photograph', 'Gradius enemies on a transparent sheet, 16-bit',
                         'a rocket like the reference, white and black roll pattern', 'a faithful recreation of the Saturn V on its pad'):
            with self.assertRaisesRegex(ValueError, 'original things'): art_station.check_prompt(borrowed)
        with self.assertRaisesRegex(ValueError, 'at least'): art_station.check_prompt('a ship')

    def test_the_options_are_checked(self):
        self.assertEqual(art_station.check_request('wide', 'medium', 256, 32), (256, 32))
        self.assertEqual(art_station.check_request('square', 'low', 0, 0), (0, 0))
        with self.assertRaisesRegex(ValueError, 'shape is one of'): art_station.check_request('huge', 'medium', 0, 0)
        with self.assertRaisesRegex(ValueError, 'quality is'): art_station.check_request('square', 'best', 0, 0)
        with self.assertRaisesRegex(ValueError, 'pixel_size is 0 or from 32 to 1024'): art_station.check_request('square', 'medium', 8, 0)
        with self.assertRaisesRegex(ValueError, 'colors is a whole number'): art_station.check_request('square', 'medium', 0, 'many')

    def test_the_model_of_an_endpoint(self):
        with patch.dict(os.environ, {art_station.ENV_MODEL: ''}):
            self.assertEqual(art_station.model_for(dict(models=['gpt-6.1-terra', 'gpt-image-2'])), 'gpt-image-2')
            self.assertEqual(art_station.model_for(dict(models=['qwen'])), '', 'a local server without an image model: the station is closed')
            self.assertEqual(art_station.model_for(dict(models=['qwen'], image_model='flux')), 'flux', 'an endpoint may name its own')
            self.assertEqual(art_station.model_for(None), '')
        with patch.dict(os.environ, {art_station.ENV_MODEL: 'gpt-image-2'}):
            self.assertEqual(art_station.model_for(dict(models=['qwen'])), 'gpt-image-2', 'the environment overrides')

    def test_islands_are_frames_in_reading_order(self):
        png = sheet(96, 64, ((4, 4, 16, 16), (30, 8, 30, 20), (70, 2, 10, 10), (6, 40, 20, 12), (50, 42, 8, 8)))
        picture = art_station.finish(png)
        frames = art_station.islands(picture.getchannel('A'))
        self.assertEqual(frames, [(4, 4, 16, 16), (30, 8, 30, 20), (70, 2, 10, 10), (6, 40, 20, 12), (50, 42, 8, 8)], 'rows top to bottom, left to right')
        self.assertEqual(art_station.islands(art_station.finish(sheet(32, 32, ((2, 2, 8, 8), (11, 2, 8, 8)))).getchannel('A')), [(2, 2, 17, 8)], 'islands within the gap are one sprite (a flame beside its ship)')
        self.assertEqual(art_station.islands(art_station.finish(sheet(32, 32, ((2, 2, 8, 8), (20, 20, 2, 2)))).getchannel('A')), [(2, 2, 8, 8)], 'specks are dropped')
        text = json.loads(art_station.atlas('assets/hero.png', frames[:2]))
        self.assertEqual([f['name'] for f in text['frames']], ['f00', 'f01']); self.assertEqual(text['frames'][1], dict(name='f01', x=30, y=8, w=30, h=20))
        self.assertIn('5 frames, from 8×8 to 30×20', art_station.frames_note(frames)); self.assertIn('no frame found', art_station.frames_note([]))

    def test_pixel_art_is_reduced_and_quantised_and_its_frames_scaled(self):
        png = sheet(128, 64, ((8, 8, 32, 32), (64, 8, 48, 40)))
        small = art_station.finish(png, pixel_size=64, colors=4)
        self.assertEqual(small.size, (64, 32)); self.assertLessEqual(len(small.convert('RGB').getcolors(10000)), 4)
        self.assertEqual(art_station.finish(png, pixel_size=512).size, (128, 64), 'never enlarged')
        self.assertEqual(art_station.scaled([(8, 8, 32, 32), (64, 8, 48, 40)], (128, 64), (64, 32)), [(4, 4, 16, 16), (32, 4, 24, 20)])


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Fake()); self.o.new_project('Moor game', brief='An original side-scrolling shooter over a moor, five worlds, played from index.html.'); self.o.project['path'] = quality_path.PATH
        self.o._start = lambda agent, prompt, kind, task_id=None, extra=None, defer=False: dict(id='run-kickoff', agent=agent['name'], kind=kind, status='running', task_id=task_id, cancel=False, trace=[], prompt=prompt, **(extra or {}))
        self.requests = []
        def backend(request):
            self.requests.append(request); return sheet(), {'total_tokens': 300}
        self.o.image_backend = backend
        self.env = patch.dict(os.environ, {art_station.ENV_MODEL: 'gpt-image-2'}); self.env.start()

    def tearDown(self):
        self.env.stop(); self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def run_of(self, agent, task=None, kind='task'):
        return dict(id=f'run-{agent}', agent=agent, kind=kind, task_id=task['id'] if task else None, task_version=task['version'] if task else None, cancel=False)

    def item(self, title, owner, file, context='Four enemies.'):
        t = self.o.create_task(title, owner, state='backlog', deliverable_type='application', context=context); t['item'] = dict(kind='enemy', file=file, unit=Path(file).stem)
        return t

    def design_task(self):
        t = self.o.create_task('Hero sheet', 'Ada', state='backlog', deliverable_type='design'); t['state'] = 'ongoing'
        return t

    def test_the_station_is_the_art_directors(self):
        t = self.design_task(); ada = self.run_of('Ada', t)
        self.assertIn('make_image', self.o.tools_for(self.o.agents['Ada'], ada))
        self.assertIn('make_image', allowed_tools(self.o.agents['Ada'], ada, t))
        self.assertIn('make_image', allowed_tools(self.o.agents['Ada'], ada, dict(t, item=dict(kind='enemy', file='assets/e.png'))), 'in her item runs too')
        self.assertNotIn('make_image', allowed_tools(self.o.agents['Ada'], self.run_of('Ada', t, 'review'), t), 'not when she reviews')
        self.assertNotIn('make_image', allowed_tools(self.o.agents['Theo'], self.run_of('Theo', kind='chat')))
        self.assertNotIn('make_image', allowed_tools(self.o.agents['Linus'], self.run_of('Linus')))
        self.assertNotIn('make_image', self.o.agents['Linus']['tools']); self.assertIn('make_image', self.o.agents['Ada']['tools'])

    def test_a_picture_is_made_recorded_shown_and_attached(self):
        t = self.design_task(); ada = self.run_of('Ada', t); make = self.o.tools_for(self.o.agents['Ada'], ada)['make_image']
        result = json.loads(make(ORIGINAL, 'design/hero.png', transparent=True, slice=True))
        self.assertEqual(self.requests[0], dict(prompt=ORIGINAL, size='1024x1024', transparent=True, quality='medium', source=None, model='gpt-image-2', local=False))
        self.assertEqual((result['path'], result['width'], result['height'], result['atlas'], result['images_made'], result['images_left']), ('design/hero.png', 64, 32, 'design/hero.json', 1, art_station.ROOM_CAP - 1))
        self.assertEqual(result['frames'], '2 frames, from 16×16 to 30×20'); self.assertEqual(result['first_frames'][0], dict(name='f00', x=4, y=4, w=16, h=16))
        self.assertTrue((self.o.workspace / 'design/hero.png').is_file()); self.assertEqual(json.loads((self.o.workspace / 'design/hero.json').read_text())['image'], 'design/hero.png')
        self.assertEqual([e['path'] for e in t['evidence'] if e['kind'] == 'file'], ['design/hero.png', 'design/hero.json'], 'written files of the design: the wall shows them')
        self.assertEqual(ada['created_files'], ['design/hero.png', 'design/hero.json']); self.assertEqual(ada['requested_media'], ['design/hero.png'], 'attached to her next turn')
        art = self.o.project['art']
        self.assertEqual((art['images'], art['tokens'], art['log'][0]['agent'], art['log'][0]['path'], art['log'][0]['prompt']), (1, 300, 'Ada', 'design/hero.png', ORIGINAL))
        self.assertTrue(any(e['agent'] == 'Ada' and 'Made an image at the art station: design/hero.png (64×32, 2 frames' in e['text'] for e in self.o.events))
        self.assertEqual([(d['title'], d['images']) for d in self.o.snapshot()['designs']], [('Hero sheet', ['design/hero.png'])], 'on the wall')
        # a variation takes one of the room's own images; pixel art is reduced
        result = json.loads(make('the same original fighter craft banking left, teal hull with rust panels', 'design/hero-bank.png', variation_of='design/hero.png', pixel_size=32))
        self.assertEqual(self.requests[1]['source'], (self.o.workspace / 'design/hero.png').read_bytes()); self.assertEqual((result['width'], result['height']), (32, 16))
        self.assertEqual(self.o.project['art']['log'][1]['variation_of'], 'design/hero.png')

    def test_what_the_station_refuses(self):
        t = self.design_task(); make = self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', t))['make_image']
        with self.assertRaisesRegex(ValueError, 'original things'): make('an R-Type style fighter with pods and rust panels', 'design/x.png')
        with self.assertRaisesRegex(ValueError, 'under assets/'): make(ORIGINAL, 'src/x.png')
        with self.assertRaisesRegex(ValueError, 'PNG'): make(ORIGINAL, 'design/x.jpg')
        with self.assertRaisesRegex(ValueError, 'shape is one of'): make(ORIGINAL, 'design/x.png', shape='huge')
        (self.o.workspace / 'dossier').mkdir(); (self.o.workspace / 'dossier/ref.png').write_bytes(sheet())
        with self.assertRaisesRegex(ValueError, 'never sent'): make(ORIGINAL, 'design/x.png', variation_of='dossier/ref.png')
        self.assertEqual(self.requests, [], 'nothing reached the model')
        self.o.project['art'] = dict(images=art_station.ROOM_CAP, tokens=0, log=[])
        with self.assertRaisesRegex(ValueError, 'budget of pictures is spent'): make(ORIGINAL, 'design/x.png')
        self.env.stop()
        with patch.dict(os.environ, {art_station.ENV_MODEL: ''}):
            self.assertEqual(self.o.art_model(), '')
            with self.assertRaisesRegex(ValueError, 'art station is closed'): make(ORIGINAL, 'design/x.png')
        self.env.start()

    def test_a_task_has_its_share_of_pictures(self):
        # Aurora · art 2, 21 December: one design task made 25 pictures in a run of seven million tokens before anything was built.
        t = self.design_task(); make = self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', t))['make_image']
        for n in range(art_station.DESIGN_TASK_CAP): make(ORIGINAL, f'design/frame-{n}.png')
        with self.assertRaisesRegex(ValueError, 'its 12 pictures, its share'): make(ORIGINAL, 'design/frame-more.png')
        other = self.design_task(); make_other = self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', other))['make_image']
        make_other(ORIGINAL, 'design/other.png')   # another task has its own share
        item = self.item('Drone sheet', 'Ada', 'assets/drone.png'); item['state'] = 'ongoing'; make_item = self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', item))['make_image']
        for n in range(art_station.ITEM_TASK_CAP): make_item(ORIGINAL, 'assets/drone.png')
        with self.assertRaisesRegex(ValueError, 'its 4 pictures'): make_item(ORIGINAL, 'assets/drone.png')

    def test_an_item_run_makes_only_its_own_file(self):
        t = self.item('Enemy sheet', 'Ada', 'assets/enemies.png'); t['state'] = 'ongoing'
        run = self.run_of('Ada', t); make = self.o.tools_for(self.o.agents['Ada'], run)['make_image']
        (self.o.workspace / 'assets').mkdir(); (self.o.workspace / 'assets/hero.png').write_bytes(sheet())
        with self.assertRaisesRegex(ValueError, 'did not make it'): make(ORIGINAL, 'assets/hero.png')
        json.loads(make(ORIGINAL, 'assets/enemies.png', transparent=True, slice=True))
        json.loads(make(ORIGINAL + ', second try with more panels', 'assets/enemies.png', transparent=True, slice=True))   # her own file she may make again
        self.assertEqual(self.o.project['art']['images'], 2)

    def test_the_quality_path_asks_for_pictures_when_the_station_is_open(self):
        item = self.item('Enemy sheet', 'Ada', 'assets/enemies.png')
        self.assertIn('THE ART STATION', self.o.item_request(item)); self.assertNotIn('HOW A DRAWN OBJECT GETS ITS DENSITY', self.o.item_request(item))
        linus = self.item('Enemy logic', 'Linus', 'src/content/enemies.js')
        self.assertIn('drawImage at an integer scale', self.o.item_request(linus))
        with self.o.lock: self.o._kickoff_theo()
        tools = next(t for t in self.o.tasks if t.get('discovery') == 'tools')
        self.assertIn('THE ART STATION is open in this room', tools['context'])
        self.assertIn('a thing the player sees', quality_path.PLAN_ART)
        with patch.dict(os.environ, {art_station.ENV_MODEL: ''}):
            self.assertIn('HOW A DRAWN OBJECT GETS ITS DENSITY', self.o.item_request(item), 'without a model: the drawing craft')
            self.assertNotIn('drawImage at an integer scale', self.o.item_request(linus))


if __name__ == '__main__':
    unittest.main()
