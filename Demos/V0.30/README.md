# Hana V0.30 — playable examples

Two independent, original example games using only built-in TRE geometry. No downloaded images, music, fonts or other game assets are required. The examples use the [Hana MIT License](../../V0.30%20%28Hana%29/LICENSE).

Install the matching [Hana module](../../V0.30%20%28Hana%29/Compilations/) for your platform and Python version and keep it in that folder. From the repository root:

```bash
python Demos/V0.30/catch_the_light.py
python Demos/V0.30/crystal_circuit.py
```

| Game | Goal and controls | Engine features |
| --- | --- | --- |
| **Catch the Light** (2D) | Move the paddle with Left/Right or A/D. Catch 12 gold circles; avoid red circles. Three lives. R restarts after an end; Esc exits. | HUD shapes, HUD instancing, 2D particles, input and frame-rate-independent movement. |
| **Crystal Circuit** (3D) | Move with WASD or arrows, collect all six gold crystals while avoiding the two moving red spheres. Three lives. R restarts after an end; Esc exits. | Configurable spheres, persistent static instances, per-instance rotations, local model lights, 3D particles, camera, HUD. |

The HUDs and title bar show lives/collection progress. The game-state classes are separate from rendering so beginners can experiment with rules and controls.

For a quick deterministic check, append `--smoke` to either command. It validates game-state transitions, draws 12 frames, checks that the renderer submitted work and exits without interaction.
