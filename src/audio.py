"""Music and sound effects.

Tkinter cannot play sound, so this uses pygame's mixer (only the mixer: no pygame window is ever opened).
If pygame is missing or there is no audio device, every method does nothing and the game runs silently.

Music files are assets/music/<name>.ogg: menu, results and one per circuit theme (see THEMES in src/core/tracks.py).
Effects are assets/sounds/<name>.wav. The gallop loop has a mixer channel of its own so it can start and stop cleanly.
Nitro voice lines are assets/voice/<rider>.wav (johnny, gyro, diego, hotpants). They play on a second reserved
channel and the music is turned down while one is speaking. A missing file is simply silent.
"""
import functools, os, sys
from src.paths import MUSIC, SOUNDS, VOICE

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')

# Music volumes (0..1) are matched to the loudness of each file (mean level measured with ffmpeg volumedetect,
# aimed at about -24 dB), so no track is louder than another and the effects stay on top.
# Tweak MUSIC_LEVEL / SFX_LEVEL to make everything quieter or louder in one go.
MUSIC_VOLUME = {'menu': 0.43, 'coastal': 0.60, 'desert': 0.31, 'mountain': 0.58, 'palm_night': 0.31, 'results': 0.67}
SFX_VOLUME = {'menu_move': 1.0, 'menu_confirm': 0.6, 'countdown': 0.8, 'go': 0.7, 'checkpoint': 1.0,
              'nitro': 0.9, 'nitro_pickup': 1.0, 'refuel': 1.0, 'gallop': 1.0}
MUSIC_LEVEL = 1.0
SFX_LEVEL = 1.0
GALLOP_RIDING, GALLOP_BOOST = 0.8, 1.0       # channel volume while riding, and while a nitro boost is running
FADE_MS = 700                                # music fades in over this long when a track starts
GALLOP_CHANNEL = 0                           # reserved for the hoofbeat loop
VOICE_CHANNEL = 1                            # reserved for nitro voice lines
VOICE_LEVEL = 1.0
DUCK = 0.35                                  # music volume multiplier while a voice line plays


def _quiet(fn):
    """A sound problem must never crash the game: swallow it, remember it, say so once on stderr."""
    @functools.wraps(fn)
    def run(self, *args, **kwargs):
        if self.mixer is None:
            return None
        try:
            return fn(self, *args, **kwargs)
        except Exception as e:
            if self.last_error is None:
                print(f'audio: {e}', file=sys.stderr)
            self.last_error = repr(e)
            return None
    return run


class Audio:
    def __init__(self, mixer=None):
        """mixer is pygame.mixer; pass a stand-in to test without a sound card."""
        self.mixer = None
        self.reason = ''                 # why there is no sound, if there is none
        self.last_error = None
        self.music_name = None
        self.muted = False
        self.sounds = {}
        self.riding = None               # (riding, boost) as last sent to the gallop channel
        self.channel = None
        self.voice_channel = None
        self.ducked = False
        try:
            if mixer is None:
                import pygame
                mixer = pygame.mixer
            mixer.init(44100, -16, 2, 1024)
            mixer.set_num_channels(16)
            mixer.set_reserved(2)
            self.channel = mixer.Channel(GALLOP_CHANNEL)
            self.voice_channel = mixer.Channel(VOICE_CHANNEL)
            self.mixer = mixer
        except Exception as e:           # no pygame installed, or no audio device
            self.reason = f'{type(e).__name__}: {e}'
            self.mixer = None

    @property
    def enabled(self):
        return self.mixer is not None

    # ---------------------------------------------------------------- music
    def _music_volume(self, name):
        if self.muted:
            return 0.0
        return MUSIC_VOLUME.get(name, 0.4) * MUSIC_LEVEL * (DUCK if self.ducked else 1.0)

    @_quiet
    def play_music(self, name, restart=False, loop=True):
        """Start a track. The same track keeps playing unless restart is set (so menus do not restart the menu music)."""
        if name == self.music_name and not restart and self.mixer.music.get_busy():
            return
        path = os.path.join(MUSIC, name + '.ogg')
        if not os.path.exists(path):
            self.music_name = None
            return
        music = self.mixer.music
        music.unpause()                                   # a track started while the game was paused must not stay paused
        music.load(path)
        music.set_volume(self._music_volume(name))
        music.play(-1 if loop else 0, fade_ms=FADE_MS)    # a fade-in does not block; music.fadeout() does, so it is not used
        self.music_name = name

    @_quiet
    def stop_music(self):
        self.mixer.music.stop()
        self.music_name = None

    # ---------------------------------------------------------------- effects
    def _sound(self, name):
        if name not in self.sounds:
            path = os.path.join(SOUNDS, name + '.wav')
            self.sounds[name] = self.mixer.Sound(path) if os.path.exists(path) else None
        return self.sounds[name]

    @_quiet
    def sfx(self, name):
        if self.muted:
            return
        sound = self._sound(name)
        if sound is not None:
            sound.set_volume(SFX_VOLUME.get(name, 1.0) * SFX_LEVEL)
            sound.play()

    @_quiet
    def gallop(self, riding, boost=False):
        """Call every frame: loops the hoofbeats while the player rides, stops when they stand still. Only acts on a change."""
        state = (bool(riding) and not self.muted, bool(boost))
        if state == self.riding:
            return
        self.riding = state
        if not state[0]:
            self.channel.fadeout(120)
            return
        sound = self._sound('gallop')
        if sound is None:
            return
        sound.set_volume(SFX_VOLUME['gallop'] * SFX_LEVEL)
        if not self.channel.get_busy():
            self.channel.play(sound, loops=-1, fade_ms=100)
        self.channel.set_volume(GALLOP_BOOST if state[1] else GALLOP_RIDING)

    # ---------------------------------------------------------------- voice lines
    def _voice_path(self, rider):
        """assets/voice/<rider>.wav, also accepting 'Hot Pants.wav', 'hot_pants.wav' and the like."""
        if not os.path.isdir(VOICE):
            return None
        for name in sorted(os.listdir(VOICE)):
            stem, ext = os.path.splitext(name)
            if ext.lower() == '.wav' and ''.join(c for c in stem.lower() if c.isalnum()) == rider:
                return os.path.join(VOICE, name)
        return None

    @_quiet
    def voice(self, rider):
        """Speak a rider's nitro line. A newer line replaces an older one."""
        if self.muted:
            return
        key = 'voice:' + rider
        if key not in self.sounds:
            path = self._voice_path(rider)
            if path is None:
                return                   # not cached, so a file added later is picked up
            self.sounds[key] = self.mixer.Sound(path)
        self.sounds[key].set_volume(VOICE_LEVEL)
        self.voice_channel.play(self.sounds[key])
        self.ducked = True
        self.mixer.music.set_volume(self._music_volume(self.music_name))

    @_quiet
    def update(self):
        """Call every frame: brings the music back up when the voice line has ended."""
        if self.ducked and not self.voice_channel.get_busy():
            self.ducked = False
            self.mixer.music.set_volume(self._music_volume(self.music_name))

    @_quiet
    def stop_voice(self):
        self.voice_channel.stop()
        if self.ducked:
            self.ducked = False
            self.mixer.music.set_volume(self._music_volume(self.music_name))

    # ---------------------------------------------------------------- global controls
    @_quiet
    def pause(self):
        self.mixer.music.pause()
        self.mixer.pause()

    @_quiet
    def resume(self):
        self.mixer.music.unpause()
        self.mixer.unpause()

    @_quiet
    def toggle_mute(self):
        self.muted = not self.muted
        self.mixer.music.set_volume(self._music_volume(self.music_name))
        if self.muted:
            self.channel.stop()
            self.stop_voice()
            self.riding = None           # the next gallop() call starts it again after unmuting
        else:
            self.sfx('menu_move')        # a blip to show the sound is back
        return self.muted

    @_quiet
    def shutdown(self):
        self.mixer.quit()
        self.mixer = None
