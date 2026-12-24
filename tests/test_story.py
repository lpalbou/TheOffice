"""Stories on the quality path (story.py): a book's kind, cast, discovery, bible, chapters written from the story so far,
illustrations from the cast sheet, a first reader's check; and the art station's local generator (art_station.py)."""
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
import theoffice.story as story
from theoffice.engine import Office
from test_engine import Fake

BRIEF = 'An illustrated novel of 60 to 120 pages: on a drowned coast a century from now, the keeper of the last manned lighthouse receives letters from her future. Read from index.html offline.'
CHAPTER_1 = """---
title: The Tide Brings Paper
summary: Ines Halloran, keeper of the Carrow light, finds the first letter in a sealed tin on the morning tide. It is in her own hand and dated nine years ahead. She hides it from the relief boat.
facts:
- Ines Halloran, 41, keeper of the Carrow light since 2131
- The relief boat comes on the first Tuesday of each month
- The letters arrive in green glass tins
threads:
- Who writes the letters
image: Ines on the wet rocks at dawn, a green tin in both hands, the lighthouse dark behind her, the sky the colour of pewter.
caption: The first tin, the first Tuesday.
---

The tide came in the way it always did, which was the only thing about that morning that was usual.

Ines Halloran went down the forty-one steps with the lamp still warm in her mind and the kettle not yet on.

***

By noon the tin was dry on the sill.
"""
CHAPTER_2 = """---
title: Nine Years Ahead
summary: Ines reads the letter three times. It tells her the relief boat will be late in March, and it is. She begins a ledger of what the letters know.
facts:
- The relief boat was eleven days late in March 2140
- Ines keeps the ledger in the lamp-room logbook
threads:
- Who writes the letters
- Whether to tell Tomas Reyne
image: Ines at the lamp-room desk by lamplight, the logbook open, the storm glass fogged.
caption: A ledger of what the sea knew.
---

She read it a third time standing up.
"""


class Kind(unittest.TestCase):
    def test_the_kind_is_said_or_guessed(self):
        self.assertEqual(story.kind(dict(kind='story', brief='a game')), 'story', 'what the project says wins')
        self.assertEqual(story.kind(dict(brief=BRIEF)), 'story', 'guessed from the brief')
        self.assertEqual(story.kind(dict(brief='A side-scrolling shooter in five worlds.')), '')
        self.assertTrue(story.is_story(dict(kind='Story')))

    def test_the_cast(self):
        book = dict(kind='story'); game = dict(kind='')
        mara = dict(name='Mara', role='Architect & research', personality='Calm.')
        self.assertEqual(story.role_of(book, mara), 'Author & story architect'); self.assertEqual(story.role_of(game, mara), 'Architect & research')
        self.assertTrue(story.personality_of(book, mara).startswith('Calm. In this room you are the author')); self.assertEqual(story.personality_of(game, mara), 'Calm.')
        cleo = dict(name='Cleo', role='Delegate', personality='Direct.')
        self.assertEqual(story.role_of(book, cleo), 'Delegate', 'the delegate is not cast')

    def test_front_matter_and_the_story_so_far(self):
        meta = story.front_matter(CHAPTER_1)
        self.assertEqual(meta['title'], 'The Tide Brings Paper'); self.assertEqual(len(meta['facts']), 3); self.assertEqual(meta['threads'], ['Who writes the letters'])
        self.assertTrue(meta['image'].startswith('Ines on the wet rocks')); self.assertEqual(meta['caption'], 'The first tin, the first Tuesday.'); self.assertGreater(meta['words'], 30)
        self.assertEqual(story.front_matter('No front matter here, just prose.')['title'], ''); self.assertEqual(story.front_matter('')['words'], 0)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / story.CHAPTER_DIR; folder.mkdir(parents=True)
            (folder / '02-nine-years-ahead.md').write_text(CHAPTER_2); (folder / '01-the-tide-brings-paper.md').write_text(CHAPTER_1); (folder / 'notes.txt').write_text('not a chapter')
            found = story.chapters(tmp)
            self.assertEqual([c['title'] for c in found], ['The Tide Brings Paper', 'Nine Years Ahead'], 'in file order, text files left out')
            so_far = story.so_far(tmp, before='content/chapter/03-the-relief-boat.md')
            self.assertIn('01-the-tide-brings-paper.md — The Tide Brings Paper', so_far); self.assertIn('Facts: Ines Halloran, 41', so_far); self.assertIn('Open: Who writes the letters; Whether to tell Tomas Reyne', so_far)
            self.assertNotIn('Nine Years Ahead', story.so_far(tmp, before='content/chapter/02-nine-years-ahead.md'), 'only the chapters before this one')
            self.assertEqual(story.so_far(tmp, before='content/chapter/01-the-tide-brings-paper.md'), story.NO_CHAPTERS)
            self.assertEqual(story.cast_sheet(tmp), 'assets/cast.png', 'the first candidate when none exists')
            (Path(tmp) / 'design').mkdir(); (Path(tmp) / 'design/cast.png').write_bytes(b'x'); self.assertEqual(story.cast_sheet(tmp), 'design/cast.png')
            add = story.illustration_item_add(tmp, dict(file='assets/ch-02.png')); self.assertIn('content/chapter/02-nine-years-ahead.md', add); self.assertIn('variation_of the cast sheet (design/cast.png)', add)

    def test_a_written_chapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / '04.md'; p.write_text(CHAPTER_1.replace('By noon the tin was dry on the sill.', 'word ' * 900))
            self.assertTrue(story.chapter_written(p)); self.assertFalse(story.chapter_written(Path(tmp) / '05.md'), 'no file')
            p.write_text(CHAPTER_1); self.assertFalse(story.chapter_written(p), 'too short to be a chapter')
            p.write_text(CHAPTER_1.replace('caption: The first tin, the first Tuesday.', '').replace('By noon the tin was dry on the sill.', 'word ' * 900)); self.assertFalse(story.chapter_written(p), 'no caption')

    def test_the_texts_format(self):
        self.assertIn('a chapter of 1200 to 1800 words', story.architecture_add()); self.assertIn('{chapters:[{title,words}],words,pages}', story.architecture_add())
        self.assertIn('window.__book() returns {chapters:[{title,words}],words,pages}', story.DISCOVERY['tools']['context'].replace('{{', '{').replace('}}', '}'))
        self.assertTrue(story.plan_add(0).startswith('ROUND 1 OF A BOOK')); self.assertTrue(story.plan_add(3).startswith('THE CHAPTERS IN ORDER'))


class Room(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Fake()); self.o.new_project('Carrow Light', brief=BRIEF, kind='story'); self.o.project['path'] = quality_path.PATH
        self.o._start = lambda agent, prompt, kind, task_id=None, extra=None, defer=False: dict(id='run-k', agent=agent['name'], kind=kind, status='running', task_id=task_id, cancel=False, trace=[], prompt=prompt, **(extra or {}))

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def write(self, rel, text):
        p = self.o.path(rel); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)

    def test_a_book_room_reads_as_a_book(self):
        self.assertEqual(self.o.project['kind'], 'story')
        with self.o.lock: self.o._kickoff_theo()
        found = {t['discovery']: t for t in self.o.tasks if t.get('discovery')}
        self.assertIn('the comparable books', found['sota']['context']); self.assertIn('A comparison set of three to six books', found['sota']['acceptance_criteria'][1])
        self.assertIn('window.__book() returns {chapters:[{title,words}],words,pages}', found['tools']['context']); self.assertIn('a page is 300 words', found['tools']['context'])
        self.assertIn('THE DESIGN BAR', found['design']['context']); self.assertIn('the cast recognisable in every picture', found['design']['context'])
        self.assertIn('THE STORY BIBLE', self.o.architecture_spec(['It reads'])); self.assertNotIn('THE PROPOSAL (quality path). Read', self.o.architecture_spec(['It reads']))
        self.assertIn('THE CAST SHEET', self.o.design_spec(['It shows']))
        self.o.project['initialization'] = dict(started='2026-12-20T22:00:00+00:00')
        architecture = self.o.create_architecture_task('Theo', acceptance_criteria=['It reads']); design = self.o.create_first_design('Theo', acceptance_criteria=['It shows'])
        self.assertIn(architecture['id'], design['dependencies'], 'a book\'s design waits for the bible'); self.assertIn('docs/architecture.md', design['input_paths'])
        prompt = [r for r in [self.o._start(self.o.agents['Mara'], 'x', 'chat')]][0]   # the stub: the system prompt itself is built at run time; the cast is read through story.role_of
        self.assertEqual(story.role_of(self.o.project, self.o.agents['Mara']), 'Author & story architect')

    def test_a_chapter_item_carries_the_story_so_far_and_an_illustration_its_chapter(self):
        self.write('content/chapter/01-the-tide-brings-paper.md', CHAPTER_1); self.write('content/chapter/02-nine-years-ahead.md', CHAPTER_2)
        t = self.o.create_task('Chapter 3: The Relief Boat', 'Mara', state='backlog', deliverable_type='application', context='Chapter 3 as outlined.')
        t['item'] = dict(kind='chapter', file='content/chapter/03-the-relief-boat.md', unit='03-the-relief-boat')
        request = self.o.item_request(t)
        self.assertIn('THIS ITEM IS A CHAPTER OF THE BOOK', request); self.assertIn('THE STORY SO FAR', request); self.assertIn('Nine Years Ahead', request); self.assertIn('Tomas Reyne', request)
        self.assertNotIn('HOW A DRAWN OBJECT', request)
        pic = self.o.create_task('Illustration 2', 'Ada', state='backlog', deliverable_type='application', context='The picture of chapter 2.')
        pic['item'] = dict(kind='illustration', file='assets/ch-02.png', unit='ch-02')
        request = self.o.item_request(pic)
        self.assertIn("THIS ITEM IS A CHAPTER'S ILLUSTRATION", request); self.assertIn('content/chapter/02-nine-years-ahead.md', request); self.assertIn('variation_of the cast sheet (assets/cast.png)', request)
        first = self.o.create_task('Chapter 1', 'Mara', state='backlog', deliverable_type='application', context='Chapter 1.')
        first['item'] = dict(kind='chapter', file='content/chapter/01-the-tide-brings-paper.md', unit='01')
        self.assertIn(story.NO_CHAPTERS, self.o.item_request(first), 'the first chapter has no story so far')
        self.assertTrue(story.CHECK.startswith('THIS PRODUCT IS A BOOK')); self.assertIn('CONTINUITY is a defect of severity high', story.CHECK)
        rewrite = self.o.create_task('Chapter 2 revised', 'Mara', state='backlog', deliverable_type='application', context='Revise chapter 2.')
        rewrite['item'] = dict(kind='core', file='content/chapter/02-nine-years-ahead.md', core=True)
        self.assertIn('THE STORY SO FAR', self.o.item_request(rewrite), 'a rewrite of a chapter is a chapter item by its file'); self.assertIn('The Tide Brings Paper', self.o.item_request(rewrite))
        plate = self.o.create_task('Plate 1 final', 'Ada', state='backlog', deliverable_type='application', context='The final plate.')
        plate['item'] = dict(kind='core', file='assets/ch-01.png', core=True)
        self.assertIn("THIS ITEM IS A CHAPTER'S ILLUSTRATION", self.o.item_request(plate))
        chapter = self.o.create_task('Chapter 4', 'Mara', state='backlog', deliverable_type='application', context='Chapter 4.')
        chapter['item'] = dict(kind='chapter', file='content/chapter/04-the-relief-boat.md', unit='04')
        picture = self.o.create_task('Plate 4', 'Ada', state='backlog', deliverable_type='application', context='The plate.', dependencies=[chapter['id']])
        picture['item'] = dict(kind='illustration', file='assets/ch-04.png', unit='ch-04')
        self.assertFalse(self.o._dependencies_ready(picture), 'no chapter file yet')
        self.write('content/chapter/04-the-relief-boat.md', CHAPTER_2)
        self.assertTrue(self.o._dependencies_ready(picture), 'the chapter is on disk: the picture may start before the chapter is done')


class Local(unittest.TestCase):
    def test_the_machine_s_generator(self):
        calls = []
        def run(command, **kw):
            calls.append(command); out = command[command.index('--output') + 1]
            Image.new('RGBA', (64, 48), (255, 0, 255, 255)).save(out)
            return type('Done', (), dict(returncode=0, stderr='', stdout=''))()
        png, usage = art_station.local_generate('AbstractFramework/z-image-turbo-8bit', 'an original lighthouse at dusk', '1536x1024', transparent=True, seed=5, cli='/opt/mlxgen', run=run)
        self.assertEqual(usage, dict(total_tokens=0, local=True)); self.assertEqual(calls[0][:4], ['/opt/mlxgen', 'generate', '--model', 'AbstractFramework/z-image-turbo-8bit'])
        self.assertIn('--width', calls[0]); self.assertEqual(calls[0][calls[0].index('--width') + 1], '1536'); self.assertEqual(calls[0][calls[0].index('--seed') + 1], '5')
        self.assertTrue(calls[0][calls[0].index('--prompt') + 1].endswith(art_station.MAGENTA_PROMPT), 'a transparent picture is asked on magenta')
        keyed = art_station.key_out(Image.open(io.BytesIO(png)))
        self.assertEqual(keyed.getpixel((10, 10))[3], 0, 'the magenta background is keyed out')
        mixed = Image.new('RGBA', (4, 1), (255, 0, 255, 255)); mixed.putpixel((0, 0), (40, 90, 120, 255))
        self.assertEqual(art_station.key_out(mixed).getpixel((0, 0))[3], 255, 'a real colour stays')
        def failing(command, **kw): return type('Done', (), dict(returncode=1, stderr='no such model', stdout=''))()
        with self.assertRaisesRegex(ValueError, 'generator failed: no such model'): art_station.local_generate('m', 'an original lighthouse at dusk', '1024x1024', run=failing)

    def test_the_station_opens_on_the_local_generator_and_the_tool_asks_for_it(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {art_station.ENV_MODEL: '', art_station.LOCAL_ENV: 'AbstractFramework/z-image-turbo-8bit'}):
            o = Office(tmp, llm=Fake()); o.new_project('Carrow Light', brief=BRIEF, kind='story')
            try:
                self.assertEqual(o.art_model(), 'local:AbstractFramework/z-image-turbo-8bit', 'no endpoint model: the machine\'s own')
                requests = []
                def backend(request):
                    requests.append(request); b = io.BytesIO(); Image.new('RGBA', (32, 32), (255, 0, 255, 255)).save(b, format='PNG'); return b.getvalue(), dict(total_tokens=0, local=True)
                o.image_backend = backend
                t = o.create_task('Cast sheet', 'Ada', state='backlog', deliverable_type='design'); t['state'] = 'ongoing'
                run = dict(id='run-ada', agent='Ada', kind='task', task_id=t['id'], task_version=t['version'], cancel=False)
                make = o.tools_for(o.agents['Ada'], run)['make_image']
                result = json.loads(make('the four people of the Carrow light standing in a row, full figure, oil painting', 'design/cast.png', shape='wide', transparent=True))
                self.assertEqual((requests[0]['local'], requests[0]['model']), (True, 'AbstractFramework/z-image-turbo-8bit'))
                self.assertEqual(Image.open(o.workspace / 'design/cast.png').getpixel((5, 5))[3], 0, 'keyed out after the local generator')
                self.assertEqual(o.project['art']['log'][0]['backend'], 'local'); self.assertEqual(o.project['art']['tokens'], 0)
            finally:
                o.pool.shutdown(wait=True); o.preview_sites.shutdown()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {art_station.ENV_MODEL: 'gpt-image-2', art_station.LOCAL_ENV: ''}):
            o = Office(tmp, llm=Fake()); o.new_project('Carrow Light', brief=BRIEF)
            try:
                t = o.create_task('Cast sheet', 'Ada', state='backlog', deliverable_type='design'); t['state'] = 'ongoing'
                run = dict(id='run-ada', agent='Ada', kind='task', task_id=t['id'], task_version=t['version'], cancel=False)
                with self.assertRaisesRegex(ValueError, 'this office has none'): o.tools_for(o.agents['Ada'], run)['make_image']('the four people of the Carrow light standing in a row, oil painting', 'design/cast.png', local=True)
            finally:
                o.pool.shutdown(wait=True); o.preview_sites.shutdown()


if __name__ == '__main__':
    unittest.main()


class WordRule(unittest.TestCase):
    def test_a_word_is_a_cjk_character_or_a_run_with_a_letter_or_digit(self):
        # The chapter contract's section 2, shared with the AbstractOffice room package (2026-12-23): their adversarial pass found the old rule counted a
        # whole Chinese chapter as one word and bare marks as words. English prose counts are unchanged (the 16 chapters of The Carrow Light kept their figures).
        for text, expected in (("The council met on 4 March 2026.", 7), ("a well-known writer's note", 4), ("- -- '' * ``` ok", 1), ("议会投票通过了预算", 9), ("東京で会議があった", 9),
                               ("의회가 예산을 통과시켰다", 3), ("GDP 增长 5%", 4), ("_ __ a_b", 1), ("", 0)):
            self.assertEqual(len(story.WORD.findall(text)), expected, text)
        self.assertEqual(story.front_matter('---\ntitle: T\nsummary: S\n---\nOne two three-four five\'s.')['words'], 4)

    def test_a_byte_order_mark_and_an_empty_list_marker_are_read_as_the_contract_says(self):
        # Two of the sibling office's probes (contract section 2): a BOM before the first fence, and `facts: []` or `facts: none`.
        meta = story.front_matter('\ufeff---\ntitle: T\nsummary: S\nfacts: []\nthreads: none\nimage: I\ncaption: C\n---\nBody words here.')
        self.assertEqual((meta['title'], meta['facts'], meta['threads'], meta['words']), ('T', [], [], 3))
        meta = story.front_matter('---\ntitle: T\nfacts: the tin is red\n- the key is lost\n---\nx')
        self.assertEqual(meta['facts'], ['the tin is red', 'the key is lost'])
        self.assertEqual(story.front_matter('---\ntitle: T\nno closing fence\n')['title'], '', 'an unclosed front matter is all body')

