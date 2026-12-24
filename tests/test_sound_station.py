"""The sound station: a deterministic synthesizer the art director plays through make_sound; music from a mood or a score, effects from recipes,
WAV files with their recipe beside them, a fingerprint the ear in the browser can compare, caps per room and per task."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import theoffice.collaboration_policy as collaboration_policy
import theoffice.sound_station as sound_station
from theoffice.engine import Office, now


class Fake:
    def generate(self, *a, **k): raise AssertionError('no model call expected')


class Synth(unittest.TestCase):
    def test_a_mood_makes_a_deterministic_loop_and_two_moods_differ(self):
        a, recipe = sound_station.make('music', mood='calm', seconds=8, seed=3)
        b, _ = sound_station.make('music', mood='calm', seconds=8, seed=3)
        c, other = sound_station.make('music', mood='driving', seconds=8, seed=3)
        self.assertTrue(np.array_equal(a, b), 'the same recipe is the same clip')
        self.assertEqual((recipe['kind'], recipe['mood'], recipe['scale'], recipe['layers']), ('music', 'calm', 'major', ['bass', 'lead', 'pad']))
        self.assertGreater(abs(recipe['seconds'] - 8), -1); self.assertLess(abs(recipe['seconds'] - 8), 4, 'whole bars near the length asked')
        fa, fc = sound_station.fingerprint(a), sound_station.fingerprint(c)
        self.assertEqual(len(fa['bands']), 8); self.assertGreater(fa['rms_mean'], 0.02); self.assertEqual(fa['silent_share'], 0.0)
        self.assertGreater(sound_station.distance(fa, fc), sound_station.CLOSE, 'driving and calm do not sound the same'); self.assertEqual(sound_station.distance(fa, fa), 0.0)
        self.assertEqual(sound_station.distance(dict(fingerprint=fa['bands'], rms_mean=fa['rms_mean']), fa), 0.0, 'the ear\'s record and the station\'s compare')
        self.assertEqual(other['tempo'] >= 128, True)

    def test_effects_have_recipes_and_knobs(self):
        shot, r = sound_station.make('effect', effect_name='shot'); boom, _ = sound_station.make('effect', effect_name='explosion')
        self.assertEqual((r['kind'], r['effect'], r['seconds']), ('effect', 'shot', 0.18)); self.assertLess(len(shot), len(boom))
        high, hr = sound_station.make('effect', effect_name='shot', pitch=2.0); self.assertEqual(hr['pitch'], 2.0)
        self.assertGreater(sound_station.distance(sound_station.fingerprint(shot), sound_station.fingerprint(boom)), 0.2)
        with self.assertRaisesRegex(ValueError, 'effect names an event'): sound_station.make('effect', effect_name='laser')
        with self.assertRaisesRegex(ValueError, 'seconds is between'): sound_station.make('effect', effect_name='shot', seconds=200)
        quiet, qr = sound_station.make('effect', effect_name='explosion', noise=0); self.assertGreater(sound_station.fingerprint(quiet)['rms_mean'], 0.01, 'a noise recipe keeps its noise'); self.assertEqual(qr['noise'], 0.3)
        with self.assertRaisesRegex(ValueError, 'key is one of'): sound_station.make('music', mood='calm', key='H')
        with self.assertRaisesRegex(ValueError, 'tempo is between'): sound_station.make('music', mood='calm', tempo=1)
        long, lr = sound_station.make('music', mood='calm', seconds=90, seed=1); again, _ = sound_station.make('music', base=lr); self.assertTrue(np.array_equal(long, again), 'a 90-second loop replays')
        self.assertLessEqual(lr['seconds'], sound_station.MAX_SECONDS)
        with self.assertRaisesRegex(ValueError, 'mood is one of'): sound_station.make('music', mood='epic')
        with self.assertRaisesRegex(ValueError, 'kind is'): sound_station.make('picture')

    def test_a_score_is_played_as_written_and_a_wav_round_trips(self):
        score = dict(tempo=120, layers=[dict(wave='square', level=0.4, notes=[[60, 1], [64, 1], [67, 1], [0, 1]]), dict(wave='sine', level=0.3, notes=[[48, 4]])])
        signal, recipe = sound_station.make('music', score=score)
        self.assertEqual((recipe['tempo'], recipe['seconds'], recipe['layers']), (120, 2.0, 2))
        data = sound_station.to_wav(signal); back, rate = sound_station.from_wav(data)
        self.assertEqual(rate, sound_station.RATE); self.assertEqual(len(back), len(signal)); self.assertLess(float(np.abs(back - signal).max()), 0.001)
        with self.assertRaisesRegex(ValueError, 'wave is one of'): sound_station.make('music', score=dict(tempo=100, layers=[dict(wave='organ', notes=[[60, 1]])]))
        with self.assertRaisesRegex(ValueError, 'score is JSON'): sound_station.make('music', score=[1, 2])
        with self.assertRaisesRegex(ValueError, 'score is JSON'): sound_station.make('music', score=dict(layers=[dict(notes=[[60, -1]])]))
        cut, cr = sound_station.make('music', score=dict(tempo=120, layers=[dict(wave='sine', notes=[[60, 64]])]), seconds=2); self.assertEqual((cr['seconds'], len(cut)), (2.0, 2 * sound_station.RATE), 'a long note is cut at the clip, never synthesized in full')
        replay, rr = sound_station.make('music', base=recipe); self.assertTrue(np.array_equal(replay, signal), 'a score replays at its length')

    def test_a_variation_keeps_the_recipe_but_for_what_changes(self):
        base, recipe = sound_station.make('music', mood='tense', seconds=8, seed=5, key='D')
        again, r2 = sound_station.make('music', base=recipe)
        self.assertTrue(np.array_equal(base, again)); self.assertEqual(r2['key'], 'D')
        other, r3 = sound_station.make('music', seed=9, base=recipe)
        self.assertEqual((r3['mood'], r3['key'], r3['seed']), ('tense', 'D', 9)); self.assertFalse(np.array_equal(base, other))
        rekeyed, r4 = sound_station.make('music', key='C', base=recipe); self.assertEqual(r4['key'], 'C', 'a value given overrides the base, C included')


class Station(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Office(self.tmp.name, llm=Fake()); self.o.new_project('Moor game', brief='An original side-scrolling shooter over a moor, five worlds, played from index.html.')
        self.o._start = lambda agent, prompt, kind, task_id=None, extra=None, defer=False: dict(id='run-kickoff', agent=agent['name'], kind=kind, status='running', task_id=task_id, cancel=False, trace=[], prompt=prompt, created=now())

    def tearDown(self):
        self.o.pool.shutdown(wait=True); self.o.preview_sites.shutdown(); self.tmp.cleanup()

    def run_of(self, agent, task=None, kind='task'):
        return dict(id=f'run-{agent}', agent=agent, kind=kind, task_id=task['id'] if task else None, task_version=task['version'] if task else None, cancel=False)

    def item(self, title, owner, file, kind='music'):
        t = self.o.create_task(title, owner, state='backlog', deliverable_type='application', context='Sound.'); t['item'] = dict(kind=kind, file=file, unit=Path(file).stem); t['state'] = 'ongoing'
        return t

    def test_the_station_is_the_art_directors_and_writes_under_assets_sound(self):
        t = self.item('Frostline theme', 'Ada', 'assets/sound/frostline.wav')
        tools = self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', t)); self.assertIn('make_sound', tools)
        from theoffice.collaboration_policy import allowed_tools
        self.assertNotIn('make_sound', allowed_tools(self.o.agents['Linus'], self.run_of('Linus'))); self.assertIn('make_sound', allowed_tools(self.o.agents['Ada'], self.run_of('Ada', t), t))
        self.assertIn('make_sound', self.o.agents['Ada']['tools']); self.assertNotIn('make_sound', self.o.agents['Linus']['tools'])
        self.assertIn('make_sound', collaboration_policy.WRITE_TOOLS)
        make = tools['make_sound']
        with self.assertRaisesRegex(ValueError, 'WAV files'): make('music', 'assets/sound/frostline.mp3', mood='calm')
        with self.assertRaisesRegex(ValueError, 'assets/sound/'): make('music', 'assets/frostline.wav', mood='calm')
        said = json.loads(make('music', 'assets/sound/frostline.wav', mood='calm', seconds=6, seed=2))
        self.assertEqual(said['path'], 'assets/sound/frostline.wav'); self.assertEqual(said['recipe']['mood'], 'calm'); self.assertEqual(len(said['fingerprint']['bands']), 8)
        self.assertTrue((self.o.workspace / 'assets/sound/frostline.wav').is_file()); side = json.loads((self.o.workspace / 'assets/sound/frostline.json').read_text())
        self.assertEqual(side['recipe']['seed'], 2); self.assertEqual(side['fingerprint'], said['fingerprint'])
        bank = self.o.project['sound']; self.assertEqual(bank['clips'], 1); self.assertEqual(bank['log'][0]['path'], 'assets/sound/frostline.wav')
        self.assertTrue(any('Made a clip at the sound station: assets/sound/frostline.wav (music' in e['text'] for e in self.o.events))
        self.assertIn('assets/sound/frostline.wav', t['evidence'][0]['path'])

    def test_a_clip_too_close_to_another_is_said_and_a_task_has_its_share(self):
        t = self.item('Themes', 'Ada', 'assets/sound/a.wav'); run = self.run_of('Ada', t); make = self.o.tools_for(self.o.agents['Ada'], run)['make_sound']
        json.loads(make('music', 'assets/sound/a.wav', mood='calm', seconds=6, seed=1))
        run['created_files'].append('assets/sound/b.wav')
        twin = json.loads(make('music', 'assets/sound/b.wav', mood='calm', seconds=6, seed=1))
        self.assertIn('sounds the same as assets/sound/a.wav', twin.get('warning', ''), 'the same recipe twice: two stages that must differ would not')
        varied = json.loads(make('music', 'assets/sound/c.wav', variation_of='assets/sound/a.wav', seed=4))
        self.assertEqual((varied['recipe']['mood'], varied['recipe']['seed']), ('calm', 4))
        with self.assertRaisesRegex(ValueError, 'variation_of takes'): make('music', 'assets/sound/d.wav', variation_of='design/x.png')
        (self.o.workspace / 'assets/sound/alien.wav').write_bytes(sound_station.to_wav(sound_station.make('effect', effect_name='ui')[0]))
        with self.assertRaisesRegex(ValueError, 'no readable recipe'): make('music', 'assets/sound/d.wav', variation_of='assets/sound/alien.wav')
        self.assertNotIn('warning', json.loads(make('effect', 'assets/sound/fx-shot.wav', effect='shot')), 'an effect is never close to a music loop')
        self.assertEqual(sound_station.read_recipe(self.o.workspace / 'assets/sound/alien.wav'), None)
        for n in range(sound_station.ITEM_TASK_CAP - 4): make('effect', f'assets/sound/fx{n}.wav', effect='shot', seed=n)
        with self.assertRaisesRegex(ValueError, 'its 8 clips, its share'): make('effect', 'assets/sound/more.wav', effect='hit')
        self.o.project['sound']['clips'] = sound_station.ROOM_CAP
        other = self.o.tools_for(self.o.agents['Ada'], self.run_of('Ada', self.item('Other', 'Ada', 'assets/sound/z.wav')))['make_sound']
        with self.assertRaisesRegex(ValueError, 'budget of sound is spent'): other('effect', 'assets/sound/z.wav', effect='ui')


if __name__ == '__main__':
    unittest.main()
