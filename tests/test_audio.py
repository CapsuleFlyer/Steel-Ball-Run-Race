"""Audio module: no sound card needed (a stand-in mixer records what would be played)."""
import glob, os, re, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))   # repo root, so `src` imports
from src import audio
from src.audio import Audio, MUSIC_VOLUME, SFX_VOLUME
from src.core.tracks import THEMES
from src.paths import MUSIC, SOUNDS, ROOT


class FakeSound:
    def __init__(self, path, log): self.path, self.log, self.volume = path, log, 1.0
    def set_volume(self, v): self.volume = v
    def play(self): self.log.append(('sfx', os.path.basename(self.path), self.volume))


class FakeChannel:
    def __init__(self, log): self.log, self.busy, self.volume = log, False, 1.0
    def play(self, sound, loops=0, fade_ms=0): self.busy = True; self.log.append(('gallop_play', loops))
    def stop(self): self.busy = False; self.log.append(('gallop_stop',))
    def fadeout(self, ms): self.busy = False; self.log.append(('gallop_fadeout',))
    def get_busy(self): return self.busy
    def set_volume(self, v): self.volume = v; self.log.append(('gallop_volume', v))


class FakeMusic:
    def __init__(self, log): self.log, self.busy, self.volume = log, False, None
    def load(self, path): self.log.append(('load', os.path.basename(path)))
    def play(self, loops=0, fade_ms=0): self.busy = True; self.log.append(('play', loops, fade_ms))
    def stop(self): self.busy = False
    def set_volume(self, v): self.volume = v; self.log.append(('music_volume', v))
    def get_busy(self): return self.busy
    def pause(self): self.log.append(('music_pause',))
    def unpause(self): self.log.append(('music_unpause',))


class FakeMixer:
    def __init__(self, fail_init=False):
        self.log, self.fail_init, self.reserved = [], fail_init, None
        self.music = FakeMusic(self.log); self.channels = {}
    def init(self, *a):
        if self.fail_init: raise RuntimeError('no audio device')
    def set_num_channels(self, n): pass
    def set_reserved(self, n): self.reserved = n
    def Channel(self, i): return self.channels.setdefault(i, FakeChannel(self.log))
    def Sound(self, path): return FakeSound(path, self.log)
    def pause(self): self.log.append(('pause',))
    def unpause(self): self.log.append(('unpause',))
    def quit(self): self.log.append(('quit',))
    def names(self, kind): return [e[1] for e in self.log if e[0] == kind]


def make():
    mixer = FakeMixer(); return Audio(mixer), mixer


class FilesTests(unittest.TestCase):
    def test_every_theme_has_music_and_so_do_menu_and_results(self):
        for name in list(THEMES) + ['menu', 'results']:
            self.assertTrue(os.path.exists(os.path.join(MUSIC, name + '.ogg')), name)
            self.assertIn(name, MUSIC_VOLUME)

    def test_every_effect_has_a_file_and_a_volume(self):
        for name in SFX_VOLUME: self.assertTrue(os.path.exists(os.path.join(SOUNDS, name + '.wav')), name)
        for path in glob.glob(os.path.join(SOUNDS, '*.wav')): self.assertIn(os.path.basename(path)[:-4], SFX_VOLUME)

    def test_game_only_asks_for_effects_that_exist(self):
        with open(os.path.join(ROOT, 'src', 'game.py'), encoding='utf-8') as f: code = f.read()
        used = set(re.findall(r"audio\.sfx\('(\w+)'\)", code))
        self.assertTrue(used); self.assertLessEqual(used, set(SFX_VOLUME))
        for name in re.findall(r"audio\.play_music\('(\w+)'", code): self.assertIn(name, MUSIC_VOLUME)


class MusicTests(unittest.TestCase):
    def test_a_track_loops_and_gets_its_own_volume(self):
        a, m = make(); a.play_music('desert')
        self.assertEqual(m.names('load'), ['desert.ogg']); self.assertIn(('play', -1, audio.FADE_MS), m.log)
        self.assertAlmostEqual(m.music.volume, MUSIC_VOLUME['desert'] * audio.MUSIC_LEVEL)

    def test_same_track_is_not_restarted_unless_asked(self):
        a, m = make(); a.play_music('menu'); a.play_music('menu'); a.play_music('menu')
        self.assertEqual(m.names('load'), ['menu.ogg'])
        a.play_music('menu', restart=True); self.assertEqual(m.names('load'), ['menu.ogg', 'menu.ogg'])

    def test_a_new_track_replaces_the_old_one(self):
        a, m = make(); a.play_music('menu'); a.play_music('coastal'); a.play_music('results')
        self.assertEqual(m.names('load'), ['menu.ogg', 'coastal.ogg', 'results.ogg'])

    def test_a_track_started_while_paused_is_unpaused_first(self):
        a, m = make(); a.pause(); a.play_music('menu')
        self.assertLess(m.log.index(('music_unpause',)), m.log.index(('load', 'menu.ogg')))

    def test_missing_file_is_ignored(self):
        a, m = make(); a.play_music('no_such_track'); self.assertEqual(m.names('load'), []); self.assertIsNone(a.last_error)


class EffectTests(unittest.TestCase):
    def test_effect_plays_at_its_volume(self):
        a, m = make(); a.sfx('menu_confirm')
        self.assertEqual(m.log[-1], ('sfx', 'menu_confirm.wav', SFX_VOLUME['menu_confirm'] * audio.SFX_LEVEL))

    def test_unknown_effect_is_ignored(self):
        a, m = make(); a.sfx('nope'); self.assertEqual(m.names('sfx'), []); self.assertIsNone(a.last_error)

    def test_gallop_is_looped_on_the_reserved_channel_and_only_acts_on_changes(self):
        a, m = make(); self.assertEqual(m.reserved, 2)
        for _ in range(100): a.gallop(True)                     # called every frame
        self.assertEqual([e for e in m.log if e[0] == 'gallop_play'], [('gallop_play', -1)])
        a.gallop(True, boost=True); self.assertEqual(m.channels[0].volume, audio.GALLOP_BOOST)
        a.gallop(False); a.gallop(False)
        self.assertEqual(len([e for e in m.log if e[0] == 'gallop_fadeout']), 1)
        a.gallop(True); self.assertEqual(len([e for e in m.log if e[0] == 'gallop_play']), 2)


class ControlTests(unittest.TestCase):
    def test_mute_silences_music_effects_and_hoofbeats_and_unmute_brings_them_back(self):
        a, m = make(); a.play_music('menu'); a.gallop(True)
        a.toggle_mute(); self.assertTrue(a.muted); self.assertEqual(m.music.volume, 0.0)
        n = len(m.names('sfx')); a.sfx('go'); a.gallop(True); self.assertEqual(len(m.names('sfx')), n)
        a.toggle_mute(); self.assertFalse(a.muted); self.assertAlmostEqual(m.music.volume, MUSIC_VOLUME['menu'])
        self.assertEqual(m.names('sfx')[-1], 'menu_move.wav')                      # the "sound is back" blip
        plays = len([e for e in m.log if e[0] == 'gallop_play']); a.gallop(True)
        self.assertEqual(len([e for e in m.log if e[0] == 'gallop_play']), plays + 1)

    def test_a_track_started_while_muted_stays_silent(self):
        a, m = make(); a.toggle_mute(); a.play_music('coastal'); self.assertEqual(m.music.volume, 0.0)

    def test_pause_and_resume_cover_music_and_effects(self):
        a, m = make(); a.pause(); a.resume()
        self.assertEqual([e[0] for e in m.log], ['music_pause', 'pause', 'music_unpause', 'unpause'])

    def test_shutdown_quits_the_mixer_and_later_calls_are_harmless(self):
        a, m = make(); a.shutdown(); self.assertIn(('quit',), m.log); self.assertFalse(a.enabled)
        a.sfx('go'); a.play_music('menu'); a.gallop(True)


class FallbackTests(unittest.TestCase):
    def test_no_audio_device_means_silence_not_a_crash(self):
        a = Audio(FakeMixer(fail_init=True)); self.assertFalse(a.enabled); self.assertIn('no audio device', a.reason)
        a.play_music('menu'); a.sfx('go'); a.gallop(True); a.pause(); a.resume(); a.toggle_mute(); a.shutdown()

    def test_a_failing_mixer_call_never_reaches_the_game(self):
        a, m = make()
        def boom(*args, **kw): raise RuntimeError('device lost')
        m.music.load = boom; a.play_music('menu'); self.assertIn('device lost', a.last_error)
        m.Sound = boom; a.sfx('go')


if __name__ == '__main__':
    unittest.main()
