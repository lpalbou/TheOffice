"""state.designs: what the left wall pins in its Designs section. Every one of Ada's tasks with the pictures, pages
and documents its runs wrote (and the page it published, unless another task wrote it), wherever they live, never what
it only read or rendered, each file under one design only (the latest task that wrote it); every approved design with
the files of its frozen copy; Ada's work outside tasks from her run traces; newest first, polled every second without
re-reading the work. Each design has a lifecycle status (0310): current, superseded (a newer design took every file it
showed), retired (Ada or Theo, with a reason) or rejected (the customer requested changes); the wall shows the current
ones and the customer restores the others."""
import itertools
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.designs as designs
from theoffice.designs import on_wall
from theoffice.engine import Office
from theoffice.collaboration_policy import allowed_tools, BOARD_AUDIT_EVERY
from test_engine import Fake, response, call

KEYS = {'id', 'task_id', 'version', 'title', 'approved', 'state', 'presentation', 'images', 'files', 'previous_files', 'status', 'status_reason', 'status_at', 'status_by'}
CURRENT = dict(previous_files=[], status='current', status_reason='', status_at=None, status_by=None)
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><rect width="8" height="8"/></svg>'


class Designs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Fake()); self.o.new_project('Moor game')
        # Each recorded write gets its own second, so "newest first" is decided by the order of the work.
        seconds = itertools.count()
        def clock():
            n = next(seconds)
            return f'2026-11-10T{10 + n // 3600:02}:{n // 60 % 60:02}:{n % 60:02}+00:00'
        self.clock = patch('theoffice.engine.now', side_effect=clock)
        self.clock.start()

    def tearDown(self):
        self.clock.stop(); self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def tools(self, agent, task=None, kind='task'):
        run = dict(id=f'run-{agent}-{task["id"] if task else kind}', agent=agent, kind=kind, task_id=task['id'] if task else None, cancel=False)
        return self.o.tools_for(self.o.agents[agent], run)

    def designs(self):
        return self.o.snapshot()['designs']

    def task(self, title, owner, state='ongoing', **fields):
        t = self.o.create_task(title, owner=owner, state='backlog', **fields); t['state'] = state
        return t

    def art_direction(self, state='ongoing'):
        """Ada's art-direction task as the Blue room's: a hero sheet and palette under assets/, notes under docs/,
        code and data beside them, and the page she published at the project root."""
        t = self.task('Art direction & hero', 'Ada', state, deliverable_type='application')
        ada = self.tools('Ada', t)
        ada['write_file']('assets/hero/hero_sheet.svg', SVG)
        ada['write_file']('assets/hero/hero_anim.json', '{"frames": 4}')
        ada['write_file']('docs/art-direction.md', '# Art direction\n\nAsh and ember.')
        ada['write_file']('assets/palette.svg', SVG)
        ada['write_file']('js/sprites.js', 'export const SP = {};')
        ada['write_file']('index.html', '<h1>Ashen Crossing</h1>')
        ada['edit_file']('assets/hero/hero_sheet.svg', pattern='width="8"', replacement='width="7"')
        ada['publish_preview']('index.html', 'Open it.')
        return t

    def test_an_ada_task_shows_every_picture_page_and_document_it_wrote_wherever_they_live(self):
        self.assertEqual(self.designs(), [])
        t = self.art_direction()
        [design] = self.designs()
        self.assertEqual(set(design), KEYS)
        self.assertEqual({k: design[k] for k in KEYS - {'files'}},
                         dict(id=f'task:{t["id"]}', task_id=t['id'], version=t['version'], title='Art direction & hero', approved=False, state='ongoing', presentation='index.html',
                              images=['assets/hero/hero_sheet.svg', 'assets/palette.svg'], **CURRENT))
        # Newest first: the hero sheet was edited last; code (.js) and data (.json) are not visuals.
        self.assertEqual([(f['path'], f['kind']) for f in design['files']],
                         [('assets/hero/hero_sheet.svg', 'image'), ('index.html', 'page'), ('assets/palette.svg', 'image'), ('docs/art-direction.md', 'document')])
        times = [f['changed_at'] for f in design['files']]
        self.assertEqual(times, sorted(times, reverse=True)); self.assertTrue(all(times))
        # design/presentation.html is the main page once she writes one, ahead of the page she published.
        self.tools('Ada', t)['write_file']('design/presentation.html', '<h1>Presentation</h1>')
        self.assertEqual(self.designs()[0]['presentation'], 'design/presentation.html')

    def test_a_missing_file_is_dropped(self):
        self.art_direction()
        os.remove(self.o.path('assets/palette.svg')); os.remove(self.o.path('docs/art-direction.md'))
        [design] = self.designs()
        self.assertEqual(design['images'], ['assets/hero/hero_sheet.svg'])
        self.assertNotIn('docs/art-direction.md', [f['path'] for f in design['files']])
        # A task whose every visual is gone is not on the wall at all.
        for rel in ('assets/hero/hero_sheet.svg', 'index.html'): os.remove(self.o.path(rel))
        self.assertEqual(self.designs(), [])

    def test_a_linus_task_is_not_a_design(self):
        t = self.task('Engine core', 'Linus')
        linus = self.tools('Linus', t)
        linus['write_file']('assets/enemy.svg', SVG); linus['write_file']('index.html', '<canvas></canvas>'); linus['publish_preview']('index.html', 'Play.')
        self.assertEqual(self.designs(), [])
        # Nor is what he writes outside a task (a message he answers) Ada's work.
        self.o.runs['linus-dm'] = dict(id='linus-dm', agent='Linus', kind='dm', task_id=None, status='completed', trace=[
            dict(kind='tool_call', name='write_file', arguments=dict(path='assets/boss.svg', content=SVG), tool_call_id='w'),
            dict(kind='tool_result', name='write_file', text='File written', tool_call_id='w', time='2026-11-10T11:00:00+00:00')])
        self.o.path('assets/boss.svg').write_text(SVG)
        self.assertEqual(self.designs(), [])

    def test_a_page_another_teammate_wrote_is_not_her_visual_even_when_she_published_it(self):
        # The Snake room's #24: Ada published the product's index.html (Linus's work) to show her audit. It is his page,
        # not her design; what she wrote is.
        self.tools('Linus', self.task('Engine core', 'Linus'))['write_file']('play.html', '<canvas></canvas>')
        t = self.task('Art direction', 'Ada')
        self.tools('Ada', t)['write_file']('assets/hero.svg', SVG)
        self.tools('Ada', t)['publish_preview']('play.html', 'The hero in the game.')
        [design] = self.designs()
        self.assertEqual(([f['path'] for f in design['files']], design['presentation']), (['assets/hero.svg'], None))
        # A page no task wrote (it came with the project) that she published is hers to show.
        self.o.path('design').mkdir(); self.o.path('design/board.html').write_text('<h1>Mood board</h1>')
        self.tools('Ada', t)['publish_preview']('design/board.html', 'The mood board.')
        [design] = self.designs()
        self.assertEqual((design['presentation'], [f['path'] for f in design['files'] if f['kind'] == 'page']), ('design/board.html', ['design/board.html']))
        self.assertTrue(design['files'][[f['path'] for f in design['files']].index('design/board.html')]['changed_at'], 'a page only published has its modification time')

    def test_a_file_she_only_read_or_rendered_is_not_her_visual(self):
        # Her audit task reads and renders the product's page and the architecture, and writes only its note.
        self.tools('Linus', self.task('Engine core', 'Linus'))['write_file']('index.html', '<canvas></canvas>')
        self.o.path('docs').mkdir(); self.o.path('docs/architecture.md').write_text('# Architecture')
        t = self.task('Independent visual audit', 'Ada', deliverable_type='design')
        ada = self.tools('Ada', t)
        ada['read_file']('index.html'); ada['read_file']('docs/architecture.md')
        image = '.qa/renders/' + 'b' * 40 + '.png'
        self.o.workspace.joinpath(image).parent.mkdir(parents=True); self.o.workspace.joinpath(image).write_bytes(b'png')
        t['evidence'].append(dict(kind='render', path='index.html', image=image, width=1100, height=620, time='2026-11-10T23:00:00+00:00', run_id='r', errors=[]))
        ada['write_file']('design/visual-audit.md', '# Audit\n\nThe dragon reads well.')
        ada['publish_preview']('index.html', 'The page I audited.')
        [design] = self.designs()
        self.assertEqual([(f['path'], f.get('render')) for f in design['files']], [('design/visual-audit.md', None)])

    def test_a_file_appears_under_one_design_only_the_latest_task_that_wrote_it(self):
        # The Snake room's #16 and #20 both wrote design/dragon-specimen.html: it is shown once, by #20, the later writer.
        sheet, hud = self.task('Create Dragon Snake visual specimen sheet', 'Ada', 'done', deliverable_type='design'), self.task('Create standalone dragon HUD asset specimen', 'Ada', 'done', deliverable_type='design')
        self.tools('Ada', sheet)['write_file']('design/dragon-specimen.html', '<h1>Specimen</h1>')
        self.tools('Ada', sheet)['write_file']('design/palette.svg', SVG)
        self.tools('Ada', hud)['write_file']('design/dragon-specimen.html', '<h1>HUD specimen</h1>')
        by = {d['task_id']: [f['path'] for f in d['files']] for d in self.designs()}
        self.assertEqual(by, {hud['id']: ['design/dragon-specimen.html'], sheet['id']: ['design/palette.svg']})
        # The earlier task writes it again: it is the latest writer now, and the file moves back to it.
        self.tools('Ada', sheet)['edit_file']('design/dragon-specimen.html', pattern='HUD specimen', replacement='Specimen sheet')
        by = {d['task_id']: [f['path'] for f in d['files']] for d in on_wall(self.designs())}
        self.assertEqual(by, {sheet['id']: ['design/dragon-specimen.html', 'design/palette.svg']})   # the HUD task, with nothing left, is not on the wall
        self.assertEqual({d['task_id']: d['status'] for d in self.designs()}, {sheet['id']: 'current', hud['id']: 'superseded'})   # it is a previous design (0310)
        # A teammate's later edit (Linus's #18 on the same file) does not take it off her wall.
        self.tools('Linus', self.task('Make the specimen more original', 'Linus'))['edit_file']('design/dragon-specimen.html', pattern='Specimen sheet', replacement='Original sheet')
        self.assertEqual([d['task_id'] for d in on_wall(self.designs())], [sheet['id']])
        # A page her tasks only published goes to the latest task that published it.
        self.o.path('design/board.html').write_text('<h1>Board</h1>')
        self.tools('Ada', sheet)['publish_preview']('design/board.html', 'Board.'); self.tools('Ada', hud)['publish_preview']('design/board.html', 'Board.')
        by = {d['task_id']: [f['path'] for f in d['files']] for d in on_wall(self.designs())}
        self.assertEqual((by[hud['id']], 'design/board.html' in by[sheet['id']]), (['design/board.html'], False))

    def test_the_latest_work_comes_first(self):
        hero, biome = self.task('Hero', 'Ada'), self.task('Biome', 'Ada')
        self.tools('Ada', hero)['write_file']('assets/hero.svg', SVG)
        self.tools('Ada', biome)['write_file']('assets/biome.svg', SVG)
        self.assertEqual([d['title'] for d in self.designs()], ['Biome', 'Hero'])
        self.tools('Ada', hero)['write_file']('assets/hero-walk.svg', SVG)
        self.assertEqual([d['title'] for d in self.designs()], ['Hero', 'Biome'])

    def test_a_cancelled_ada_task_is_not_a_design(self):
        t = self.art_direction(); t['state'] = 'cancelled'
        self.assertEqual(self.designs(), [])

    def test_an_approved_design_lists_the_files_of_its_copy(self):
        design = self.art_direction(); design['solution'] = 'Ash and ember, a hooded hero.'
        target = self.o.create_task('Implement the look', owner='Linus', state='backlog')
        self.o.attach_design_contract(design, target); design['state'] = 'done'
        root = target['design_contract']['preview'].rsplit('/', 1)[0]
        self.assertTrue(root.startswith('approved-designs/'), root)
        # Once: the task at the approved version is shown as its snapshot, not again as a proposal.
        [approved] = self.designs()
        self.assertEqual({k: approved[k] for k in KEYS - {'files'}},
                         dict(id='approved:' + root, task_id=design['id'], version=design['version'], title='Art direction & hero', approved=True, state='done',
                              presentation=root + '/index.html', images=[root + '/assets/hero/hero_sheet.svg', root + '/assets/palette.svg'], **CURRENT))
        self.assertEqual([f['path'] for f in approved['files']], [root + '/' + p for p in ('assets/hero/hero_sheet.svg', 'index.html', 'assets/palette.svg', 'docs/art-direction.md')])
        # The copy is what was approved: removing a live file leaves it on the wall.
        os.remove(self.o.path('assets/palette.svg'))
        self.assertIn(root + '/assets/palette.svg', self.designs()[0]['images'])
        # A new version of the task is a proposal again, after the approved design. Until it writes, its own approval holds
        # every file it showed: it is that snapshot, not a superseded design (0310).
        design['version'] += 1; design['state'] = 'ongoing'
        self.assertEqual([d['id'] for d in self.designs()], ['approved:' + root])
        self.tools('Ada', design)['write_file']('assets/biome/moor.svg', SVG)
        approved_again, proposal = self.designs()
        self.assertEqual(approved_again['files'], approved['files'])
        self.assertEqual((proposal['approved'], proposal['version'], proposal['images'][0]), (False, design['version'], 'assets/biome/moor.svg'))

    def test_an_approved_design_whose_task_recorded_no_file_shows_its_folder(self):
        # Designs approved before their files were recorded: the pictures of the approved page's folder.
        self.o.path('design/sprites').mkdir(parents=True); self.o.path('assets').mkdir()
        for rel in ('design/index.html', 'design/hero.svg', 'design/sprites/ship.svg', 'assets/app.svg'): self.o.path(rel).write_text(SVG)
        design = self.task('Visual direction', 'Ada', 'done', deliverable_type='document'); design.update(preview='design/index.html', solution='Neon hero.')
        target = self.o.create_task('Implement the look', owner='Linus', state='backlog')
        self.o.attach_design_contract(design, target)
        design['evidence'] = []; design['preview'] = ''
        root = target['design_contract']['preview'].rsplit('/design/', 1)[0]
        [approved] = self.designs()
        self.assertEqual((approved['presentation'], sorted(approved['images'])), (root + '/design/index.html', [root + '/design/hero.svg', root + '/design/sprites/ship.svg']))

    def test_ada_work_outside_tasks_comes_from_her_run_traces(self):
        # Ada answers the customer in chat by writing a specimen page, sprite code and a failed write: only the page is a visual.
        # She also tries to edit Linus's enemy sheet with a pattern that is not in it: a failed call changes nothing.
        # (Teammate DMs can no longer write files, 0170; chat with the customer still can.)
        self.tools('Linus', self.task('Enemies', 'Linus'))['write_file']('assets/enemy.svg', SVG)
        self.o.injected_llm.responses[:] = (response(calls=[call('write_file', path='design/specimen.html', content='<h1>Sprites</h1>')]),
                          response(calls=[call('write_file', path='/outside.svg', content=SVG)]),
                          response(calls=[call('edit_file', path='assets/enemy.svg', pattern='not in the file', replacement='x')]),
                          response(calls=[call('write_file', path='sprites.js', content='window.SP = {};')]),
                          response('The specimen is in design/specimen.html.'))
        task = self.art_direction('backlog')
        self.o.start_chat('Ada', 'Build the sprite specimen for #1.')
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not any(r['kind'] == 'chat' and r['status'] == 'completed' for r in self.o.runs.values()):
            self.o.tick(.2); time.sleep(.01)
        [run] = [r for r in self.o.runs.values() if r['kind'] == 'chat']
        self.assertEqual((run['agent'], run['status'], run.get('task_id')), ('Ada', 'completed', None))
        self.assertTrue(any(e.get('kind') == 'tool_result' and e['text'].startswith('ERROR:') and e['name'] == 'edit_file' for e in run['trace']), 'the failed edit is in the trace')
        outside, tasked = self.designs()
        self.assertEqual({k: outside[k] for k in ('task_id', 'version', 'title', 'approved', 'state', 'presentation', 'images')},
                         dict(task_id=None, version=None, title='Ada’s work outside tasks', approved=False, state=None, presentation='design/specimen.html', images=[]))
        self.assertEqual([f['path'] for f in outside['files']], ['design/specimen.html'])
        self.assertEqual(tasked['task_id'], task['id'])
        # A file a task of hers already shows stays with that task.
        self.tools('Ada', task)['edit_file']('design/specimen.html', pattern='Sprites', replacement='Sprite sheet')
        [only] = self.designs()
        self.assertIn('design/specimen.html', [f['path'] for f in only['files']])

    def test_a_page_carries_a_render_only_when_the_design_wrote_it(self):
        self.clock.stop()
        self.tools('Linus', self.task('Engine core', 'Linus'))['write_file']('index.html', '<canvas></canvas>')
        t = self.task('Presentation', 'Ada', deliverable_type='design')
        self.tools('Ada', t)['write_file']('design/presentation.html', '<h1>Look</h1>')
        from theoffice.engine import now
        for page, name in (('index.html', 'c'), ('design/presentation.html', 'd')):
            image = '.qa/renders/' + name * 40 + '.png'
            self.o.workspace.joinpath(image).parent.mkdir(parents=True, exist_ok=True); self.o.workspace.joinpath(image).write_bytes(b'png')
            t['evidence'].append(dict(kind='render', path=page, image=image, width=1100, height=620, time=now(), run_id='r', errors=[]))
        self.o.path('design/notes.html').write_text('<h1>Notes</h1>')   # a page no task wrote, that she publishes
        self.tools('Ada', t)['publish_preview']('design/notes.html', 'Notes.')
        t['evidence'].append(dict(kind='render', path='design/notes.html', image='.qa/renders/' + 'd' * 40 + '.png', width=1100, height=620, time=now(), run_id='r', errors=[]))
        [design] = self.designs()
        self.assertEqual({f['path']: f.get('render') for f in design['files']}, {'design/presentation.html': 'renders/' + 'd' * 40 + '.png', 'design/notes.html': None})
        self.clock.start()

    def test_a_page_carries_the_latest_render_that_is_not_older_than_the_file(self):
        self.clock.stop()
        t = self.task('Presentation', 'Ada', deliverable_type='document')
        self.tools('Ada', t)['write_file']('design/presentation.html', '<h1>Look</h1>')
        image = '.qa/renders/' + 'a' * 40 + '.png'
        self.o.workspace.joinpath(image).parent.mkdir(parents=True); self.o.workspace.joinpath(image).write_bytes(b'png')
        from theoffice.engine import now
        t['evidence'].append(dict(kind='render', path='design/presentation.html', image=image, width=1200, height=900, time=now(), run_id='r', errors=[]))
        [page] = self.designs()[0]['files']
        self.assertEqual(page['render'], 'renders/' + 'a' * 40 + '.png')
        # The page changed after the picture was taken: the picture no longer shows it.
        later = time.time() + 120; os.utime(self.o.path('design/presentation.html'), (later, later))
        self.assertNotIn('render', self.designs()[0]['files'][0])
        self.clock.start()

    def test_polls_read_the_recorded_work_again_only_when_it_grows(self):
        t = self.art_direction()
        self.designs()
        with patch('theoffice.designs.working_path', wraps=designs.working_path) as read:
            first = self.designs(); self.designs()
            self.assertEqual(read.call_count, 0, 'an unchanged task is not read again')
            self.tools('Ada', t)['write_file']('assets/biome/moor.svg', SVG)
            self.assertEqual(self.designs()[0]['images'][0], 'assets/biome/moor.svg')
            self.assertGreater(read.call_count, 0, 'a task whose work grew is read again')
        self.assertEqual(len(first[0]['images']), 2)


    # The lifecycle (0310): current, superseded, retired, rejected; the wall shows the current designs.
    def design_of(self, task):
        return next(d for d in self.designs() if d['task_id'] == task['id'] and not d['approved'])

    def test_a_newer_task_that_writes_the_same_paths_supersedes_the_older_design(self):
        sheet, hud = self.task('Specimen sheet', 'Ada', 'done', deliverable_type='design'), self.task('HUD specimen', 'Ada', 'done', deliverable_type='design')
        self.tools('Ada', sheet)['write_file']('design/specimen.html', '<h1>Specimen</h1>')
        self.tools('Ada', sheet)['write_file']('design/palette.svg', SVG)
        self.tools('Ada', hud)['write_file']('design/specimen.html', '<h1>HUD</h1>')
        # Partly replaced, it stays current with what is still its own.
        self.assertEqual((self.design_of(sheet)['status'], [f['path'] for f in self.design_of(sheet)['files']]), ('current', ['design/palette.svg']))
        # The HUD task writes the palette too: nothing of the sheet is left, so it is superseded, naming what replaced it.
        self.tools('Ada', hud)['write_file']('design/palette.svg', SVG)
        design, written = self.design_of(sheet), [e['time'] for e in hud['evidence'] if e.get('kind') == 'file']
        self.assertEqual({k: design[k] for k in ('status', 'status_reason', 'status_at', 'status_by', 'files')},
                         dict(status='superseded', status_reason=f'Replaced by #{hud["id"]} “HUD specimen”, which wrote design/palette.svg and 1 other file again',
                              status_at=max(written), status_by='Office', files=[]))
        self.assertEqual([(f['path'], f['status'], f['by_task'], f['status_reason']) for f in design['previous_files']],
                         [(path, 'superseded', hud['id'], f'Replaced by #{hud["id"]} “HUD specimen”, which wrote it again') for path in ('design/palette.svg', 'design/specimen.html')])
        self.assertEqual([d['task_id'] for d in on_wall(self.designs())], [hud['id']], 'the wall shows only current designs')

    def test_an_accepted_design_supersedes_a_proposal_that_delivers_the_same_files(self):
        first, second = self.task('Hero, first take', 'Ada', 'review', deliverable_type='design'), self.task('Hero, second take', 'Ada', 'review', deliverable_type='design')
        self.tools('Ada', first)['write_file']('design/hero.svg', SVG); self.tools('Ada', first)['write_file']('design/presentation.html', '<h1>Hero</h1>')
        self.tools('Ada', second)['write_file']('design/hero.svg', SVG)
        self.assertEqual([d['task_id'] for d in on_wall(self.designs())], [second['id'], first['id']])
        # The customer accepts the first take: its frozen copy delivers the hero, which replaces the second take's proposal.
        first.update(solution='The hero.', preview='design/presentation.html')
        implement = self.o.create_task('Implement the hero', owner='Linus', state='backlog')
        self.o.attach_design_contract(first, implement); first['state'] = 'done'
        root = implement['design_contract']['preview'].rsplit('/design/', 1)[0]
        approved, proposal = self.designs()
        self.assertEqual((approved['id'], approved['status']), ('approved:' + root, 'current'))
        self.assertEqual((proposal['task_id'], proposal['status'], proposal['status_reason'], proposal['status_at']),
                         (second['id'], 'superseded', f'Replaced by the approved design #{first["id"]} v{first["version"]} “Hero, first take”, which delivers design/hero.svg',
                          implement['design_contract']['approved_at']))
        # The second take works on: what it writes after the acceptance is its own again.
        self.tools('Ada', second)['edit_file']('design/hero.svg', pattern='width="8"', replacement='width="6"')
        self.assertEqual(self.design_of(second)['status'], 'current')
        # A newer acceptance of the same work replaces the older approved version (and takes the hero from the proposal again).
        first.update(version=first['version'] + 1, state='review')
        self.tools('Ada', first)['edit_file']('design/presentation.html', pattern='Hero', replacement='Hero, v2')
        again = self.o.create_task('Implement the hero v2', owner='Linus', state='backlog')
        self.o.attach_design_contract(first, again); first['state'] = 'done'
        newer = again['design_contract']['preview'].rsplit('/design/', 1)[0]
        by = {d['id']: d for d in self.designs()}
        self.assertEqual((by['approved:' + root]['status'], by['approved:' + root]['status_reason']),
                         ('superseded', f'Replaced by the approved design #{first["id"]} v{first["version"]} “Hero, first take”, which delivers design/hero.svg and 1 other file'))
        self.assertEqual([d['id'] for d in on_wall(self.designs())], ['approved:' + newer])
        self.assertEqual(by[f'task:{second["id"]}']['status'], 'superseded')

    def test_only_ada_and_theo_retire_a_design_and_always_with_a_reason(self):
        hero = self.task('Hero', 'Ada'); self.tools('Ada', hero)['write_file']('design/hero.svg', SVG)
        run = lambda name, kind, task=None: dict(id='r', agent=name, kind=kind, task_id=task['id'] if task else None)
        for name in ('Ada', 'Theo'):
            self.assertIn('retire_design', self.o.agents[name]['tools'])
            for kind in ('task', 'chat'): self.assertIn('retire_design', allowed_tools(self.o.agents[name], run(name, kind, hero)), (name, kind))
        self.assertIn('retire_design', allowed_tools(self.o.agents['Theo'], run('Theo', 'audit')), 'the board audit retires obsolete designs')
        for kind in ('review', 'dm', 'meeting', 'consultation', 'architecture_review', 'orchestration', 'peer_review'):
            self.assertNotIn('retire_design', allowed_tools(self.o.agents['Ada'], run('Ada', kind, hero)), kind)
        for name in ('Linus', 'Mara', 'Riley'):
            self.assertNotIn('retire_design', self.o.agents[name]['tools'], name)
            granted = dict(self.o.agents[name], tools=self.o.agents[name]['tools'] + ['retire_design'])   # even when granted in their profile
            self.assertNotIn('retire_design', allowed_tools(granted, run(name, 'task', hero)), name)
        with self.assertRaisesRegex(ValueError, 'Ada and Theo retire designs'): self.tools('Linus', hero)['retire_design']('It is obsolete now.', task_id=hero['id'])
        audit = self.tools('Theo', kind='audit')
        with self.assertRaisesRegex(ValueError, 'reason in a sentence'): audit['retire_design']('obsolete', task_id=hero['id'])
        with self.assertRaisesRegex(ValueError, 'Name one design'): audit['retire_design']('The second take replaced it.', task_id=hero['id'], path='design/hero.svg')
        with self.assertRaisesRegex(ValueError, 'has no design on the wall'): audit['retire_design']('The second take replaced it.', task_id=99)
        self.assertEqual(self.designs()[0]['status'], 'current', 'a refused retirement changes nothing')
        result = audit['retire_design']('The first hero study; the second take replaced it.', task_id=hero['id'])
        self.assertEqual(result, f'Retired #{hero["id"]} “Hero” (1 print): it leaves the wall and is listed under Previous designs with your reason; the customer can restore it.')
        [design] = self.designs()
        self.assertEqual({k: design[k] for k in ('status', 'status_reason', 'status_by')}, dict(status='retired', status_reason='The first hero study; the second take replaced it.', status_by='Theo'))
        self.assertTrue(design['status_at'])
        self.assertEqual(([f['path'] for f in design['files']], on_wall(self.designs())), (['design/hero.svg'], []), 'its prints stay listed with it, off the wall')
        event = self.o.events[-1]
        self.assertEqual((event['agent'], event['kind'], event['task_id'], event['text']), ('Theo', 'design', hero['id'], f'Retired the design #{hero["id"]} “Hero”: The first hero study; the second take replaced it.'))
        with self.assertRaisesRegex(ValueError, r'already off the wall: retired \(The first hero study'): self.tools('Ada', hero)['retire_design']('Retire it once more.', task_id=hero['id'])
        self.assertEqual(self.o.project['design_status'][f'task:{hero["id"]}']['by'], 'Theo')
        # The record survives a restart: it is saved with the room.
        self.assertEqual(json.loads(self.o.workspace.joinpath('.office.json').read_text())['project']['design_status'][f'task:{hero["id"]}']['status'], 'retired')
        # The design's own work writing again is a new version of it: current again.
        self.tools('Ada', hero)['write_file']('design/hero-walk.svg', SVG)
        self.assertEqual(self.designs()[0]['status'], 'current')

    def test_retiring_one_print_takes_only_that_file_off_the_wall(self):
        t = self.art_direction()
        ada = self.tools('Ada', t)
        ada['retire_design']('The palette moved to the style guide.', path='assets/palette.svg')
        [design] = self.designs()
        self.assertEqual((design['status'], [f['path'] for f in design['files']]), ('current', ['assets/hero/hero_sheet.svg', 'index.html', 'docs/art-direction.md']))
        self.assertEqual([(f['path'], f['status'], f['status_reason'], f['status_by']) for f in design['previous_files']],
                         [('assets/palette.svg', 'retired', 'The palette moved to the style guide.', 'Ada')])
        self.assertNotIn('assets/palette.svg', design['images'])
        with self.assertRaisesRegex(ValueError, 'assets/palette.svg is not a print on the wall'): ada['retire_design']('Retire the palette again.', path='assets/palette.svg')
        # Every print retired: the design is retired, by the latest reason.
        for path in ('assets/hero/hero_sheet.svg', 'index.html', 'docs/art-direction.md'): ada['retire_design'](f'{path} is no longer used.', path=path)
        [design] = self.designs()
        self.assertEqual((design['status'], design['files'], design['status_reason'], design['status_by']),
                         ('retired', [], 'docs/art-direction.md: docs/art-direction.md is no longer used.', 'Ada'))
        # A file written again is current again (a new version of it).
        ada['write_file']('assets/palette.svg', SVG)
        [design] = self.designs()
        self.assertEqual((design['status'], [f['path'] for f in design['files']]), ('current', ['assets/palette.svg']))

    def test_the_customer_requesting_changes_rejects_the_design_until_ada_revises_it(self):
        t = self.task('Moor biome', 'Ada', 'review', deliverable_type='design'); self.tools('Ada', t)['write_file']('design/moor.svg', SVG)
        # QA's change request and the team's own recovery are not the customer's: the design stays current.
        self.o.request_changes(t['id'], 'The fog layer is missing.', author='Riley'); t['state'] = 'review'
        self.o.request_changes(t['id'], 'Retry with the fog.', author='Theo', internal_recovery=True); t['state'] = 'review'
        self.assertEqual(self.designs()[0]['status'], 'current')
        self.o.request_changes(t['id'], 'Too dark: I want a dawn palette.')
        [design] = self.designs()
        self.assertEqual({k: design[k] for k in ('status', 'status_reason', 'status_by')}, dict(status='rejected', status_reason='Too dark: I want a dawn palette.', status_by='You'))
        self.assertEqual(on_wall(self.designs()), [])
        # A Linus task sent back is no design.
        game = self.task('Game loop', 'Linus', 'review'); self.o.request_changes(game['id'], 'The snake is too fast.')
        self.assertNotIn(f'task:{game["id"]}', self.o.project['design_status'])
        # Ada's revision writes again: the new version is a proposal on the wall.
        self.tools('Ada', t)['edit_file']('design/moor.svg', pattern='width="8"', replacement='width="7"')
        self.assertEqual(self.designs()[0]['status'], 'current')

    def test_the_customer_restores_a_design(self):
        hero = self.task('Hero', 'Ada'); self.tools('Ada', hero)['write_file']('design/hero.svg', SVG); self.tools('Ada', hero)['write_file']('design/hero-walk.svg', SVG)
        theo = self.tools('Theo', kind='audit')
        theo['retire_design']('Replaced by the new direction.', task_id=hero['id'])
        with self.assertRaisesRegex(ValueError, 'action "restore"'): self.o.update_design(dict(task_id=hero['id'], action='retire'))
        self.assertEqual(self.o.update_design(dict(task_id=hero['id'], action='restore')), dict(restored=[f'task:{hero["id"]}']))
        [design] = self.designs()
        self.assertEqual((design['status'], design['status_reason'], design['status_by'], len(design['files'])), ('current', 'Restored by the customer', 'You', 2))
        self.assertEqual((self.o.events[-1]['agent'], self.o.events[-1]['text']), ('You', 'Restored the design “Hero”: it is back on the wall.'))
        with self.assertRaisesRegex(ValueError, 'already on the wall'): self.o.update_design(dict(task_id=hero['id'], action='restore'))
        # One retired print comes back on its own.
        theo['retire_design']('The walk cycle is not used.', path='design/hero-walk.svg')
        with self.assertRaisesRegex(ValueError, 'design/hero.svg is not a retired print'): self.o.update_design(dict(path='design/hero.svg', action='restore'))
        self.o.update_design(dict(path='design/hero-walk.svg', action='restore'))
        self.assertEqual([f['path'] for f in self.designs()[0]['files']], ['design/hero-walk.svg', 'design/hero.svg'])
        # Restoring a design brings back the prints retired from it too.
        theo['retire_design']('The walk cycle is not used.', path='design/hero-walk.svg'); theo['retire_design']('Replaced by the new direction.', task_id=hero['id'])
        self.o.update_design(dict(design=f'task:{hero["id"]}', action='restore'))
        self.assertEqual(([f['path'] for f in self.designs()[0]['files']], self.designs()[0]['previous_files']), (['design/hero-walk.svg', 'design/hero.svg'], []))
        # Rejected: the customer changes their mind (by the design's id, as the Designs view sends it).
        hero['state'] = 'review'; self.o.request_changes(hero['id'], 'Not this hero.')
        self.assertEqual(self.designs()[0]['status'], 'rejected')
        self.o.update_design(dict(design=f'task:{hero["id"]}', action='restore'))
        self.assertEqual(self.designs()[0]['status'], 'current')
        # Superseded: the restored design takes its files back (one file, one design); the newer design, left with none,
        # is superseded in turn, until a design writes them again.
        sheet, hud = self.task('Specimen sheet', 'Ada'), self.task('HUD specimen', 'Ada')
        self.tools('Ada', sheet)['write_file']('design/specimen.html', '<h1>Specimen</h1>'); self.tools('Ada', hud)['write_file']('design/specimen.html', '<h1>HUD</h1>')
        self.assertEqual(self.design_of(sheet)['status'], 'superseded')
        self.o.update_design(dict(design=f'task:{sheet["id"]}', action='restore'))
        self.assertEqual((self.design_of(sheet)['status'], [f['path'] for f in self.design_of(sheet)['files']]), ('current', ['design/specimen.html']))
        self.assertEqual((self.design_of(hud)['status'], self.design_of(hud)['status_reason']),
                         ('superseded', f'Replaced by #{sheet["id"]} “Specimen sheet”, which was restored with design/specimen.html'))
        self.tools('Ada', hud)['edit_file']('design/specimen.html', pattern='HUD', replacement='HUD v2')
        self.assertEqual((self.design_of(sheet)['status'], self.design_of(hud)['status']), ('superseded', 'current'))
        with self.assertRaisesRegex(ValueError, 'task_id is a task number'): self.o.update_design(dict(task_id='hero', action='restore'))
        with self.assertRaisesRegex(ValueError, 'no such design'): self.o.update_design(dict(design='task:99', action='restore'))

    def test_saved_rooms_give_ada_and_theo_the_retire_tool(self):
        path = self.o.workspace / '.office.json'
        data = json.loads(path.read_text())
        data.pop('design_lifecycle_version')
        for agent in data['agents'].values(): agent['tools'] = [t for t in agent['tools'] if t != 'retire_design']
        path.write_text(json.dumps(data))
        reopened = Office(self.tmp.name); reopened.open_project(self.o.project['id'])
        try:
            self.assertEqual({n: 'retire_design' in a['tools'] for n, a in reopened.agents.items()}, dict(Theo=True, Ada=True, Linus=False, Mara=False, Riley=False, Cleo=False))
            # A profile the customer changed afterwards is kept: the grant happens once.
            reopened.agents['Ada']['tools'].remove('retire_design'); reopened._save()
            again = Office(self.tmp.name); again.open_project(self.o.project['id'])
            self.assertNotIn('retire_design', again.agents['Ada']['tools']); again.pool.shutdown(wait=True); again.preview_sites.shutdown()
        finally:
            reopened.pool.shutdown(wait=True); reopened.preview_sites.shutdown()

    def test_theo_board_audit_and_a_design_review_ask_to_retire_obsolete_designs(self):
        self.assertEqual(self.o.design_review_note(), '', 'no designs, no note')
        old, new = self.task('Hero, first take', 'Ada', 'done', deliverable_type='design'), self.task('Hero, second take', 'Ada', 'done', deliverable_type='design')
        self.tools('Ada', old)['write_file']('design/hero-a.svg', SVG); self.tools('Ada', new)['write_file']('design/hero-b.svg', SVG)
        self.tools('Ada', new)['write_file']('design/specimen.html', '<h1>Specimen</h1>'); self.tools('Ada', old)['write_file']('design/specimen.html', '<h1>Old</h1>')
        note = self.o.design_review_note()
        self.assertIn(f'Designs on the wall: #{old["id"]} “Hero, first take” (done): design/specimen.html, design/hero-a.svg; #{new["id"]} “Hero, second take” (done): design/hero-b.svg.', note)
        self.assertIn('with retire_design(task_id=N, reason="…"), or one print with retire_design(path="…", reason="…")', note)
        self.assertIn('the customer reads your reason under Previous designs and can restore it', note)
        self.tools('Ada', new)['retire_design']('The second take was not chosen.', task_id=new['id'])
        self.assertIn('1 earlier design is already off the wall (superseded, retired or rejected).', self.o.design_review_note())
        # Theo's board audit carries it.
        self.clock.stop()   # the audit compares real times
        self.o.create_task('Build the loader', owner='Linus', state='todo')
        self.o.audit_board()   # the first call arms the interval
        self.o.runs['finished'] = dict(id='finished', agent='Ada', kind='task', status='completed', finished=datetime.now(timezone.utc).isoformat(timespec='seconds'), trace=[])
        self.o.project['board_audit_at'] = time.time() - BOARD_AUDIT_EVERY - 1
        self.o.audit_board()
        [audit] = [r for r in self.o.runs.values() if r['kind'] == 'audit']
        self.assertIn('DELIVERY DASHBOARD REVIEW', audit['trace'][0]['text']); self.assertIn(self.o.design_review_note(), audit['trace'][0]['text'])
        # A customer asking Ada or Theo to review the designs gets the same note; other messages and teammates do not.
        self.o.start_chat('Ada', 'Could you review the designs and retire the old ones?')
        self.o.start_chat('Linus', 'Review the designs, please.')
        self.o.start_chat('Mara', 'Clean up the old designs.')
        prompts = {r['agent']: r['trace'][0]['text'] for r in self.o.runs.values() if r['kind'] == 'chat'}
        self.assertIn('DESIGN REVIEW. ' + self.o.design_review_note(), prompts['Ada'])
        self.assertNotIn('DESIGN REVIEW', prompts['Linus']); self.assertNotIn('DESIGN REVIEW', prompts['Mara'])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and any(r['status'] in ('queued', 'running') for r in self.o.runs.values()): self.o.tick(.05); time.sleep(.01)
        self.o.start_chat('Theo', 'The hero needs more contrast.')
        self.assertNotIn('DESIGN REVIEW', [r for r in self.o.runs.values() if r['agent'] == 'Theo' and r['kind'] == 'chat'][-1]['trace'][0]['text'])
        self.assertTrue(designs.asks_review('Please tidy up the designs.') and not designs.asks_review('Review the code.') and not designs.asks_review('Design the hero.'))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and any(r['status'] in ('queued', 'running') for r in self.o.runs.values()): self.o.tick(.05); time.sleep(.01)
        self.clock.start()


if __name__ == '__main__':
    unittest.main()
