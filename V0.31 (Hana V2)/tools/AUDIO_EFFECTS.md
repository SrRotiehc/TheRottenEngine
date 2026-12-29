# Per-playback audio effects

These optional controls affect a single active `Playback`, not the shared
`Sound` data or other voices. They work for ordinary stereo and spatial
playbacks. No new audio dependencies are needed.

```python
import tre as be

sound = be.loadSound("effect.wav")
voice = be.playSound(sound, loop=True)
be.setSoundPitch(voice, 0.75)
be.setSoundDistortion(voice, 0.4)

# Restore the original sound, retaining the current playback position:
be.setSoundPitch(voice)
be.setSoundDistortion(voice)
```

- `setSoundPitch(playback, pitch=1.0)`: changes the rate of playback from
  0.25× through 4×, using linear interpolation and a fixed-point fractional
  source cursor. This is conventional pitch **and speed** change, not
  duration-preserving pitch shifting. 2.0 plays twice as fast and one octave
  higher; 0.5 plays half as fast and one octave lower. `Sound.duration()` still
  reports the original decoded clip duration. Does not restart or jump the
  cursor. A muted playback also advances at the selected pitch; pausing
  freezes its cursor, and looping retains fractional overshoot.
- `setSoundDistortion(playback, amount=0.0)`: 0 leaves the signal untouched;
  1 applies strong rational soft saturation. Amount ramps over one mixer
  buffer, reducing abrupt gain jumps. Saturation occurs separately on each
  channel before spatial folding, panning, voice volume and master volume.
  The mixer still clamps the final combined output to its normal range.
- New plays default to pitch 1 and distortion 0; resetting one playback
  doesn't affect overlapping plays of the same clip. Setters work on paused
  voices. Invalid values raise ValueError; stopped, expired or stale Playback
  handles raise RuntimeError rather than modifying another voice.
- These setters affect ordinary decoded audio voices, not streamed video
  audio or microphone capture. There is no new seek or time-stretch API.
