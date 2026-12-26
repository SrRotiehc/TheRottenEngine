# Hana game ports

Each script uses the corresponding original game's asset folder as its working directory. Art, fonts, audio and models are external. Use the matching [V0.30 module](../../V0.30%20%28Hana%29/Compilations/) next to the script. Keep the original asset filenames and credits.

## BURN

Copy [BURN.py](BURN.py) into the BURN folder, then run `python BURN.py`. Move with WASD, sprint with left Shift, jump with Space and aim with the mouse. Walk into the weapon to pick it up. Hold the left mouse button to fire. Escape pauses or resumes the round. R restarts after a win or loss.

The script uses static grass and tree batches, pooled enemies with sensors, a capsule, timed spawns, a damage cone, flame particles, anchored sights and a scene reset. It retains the MysticKoko model credit and the font usage note in the script. Check the original licenses before distributing assets.

## zpace

Copy [zpace.py](zpace.py) into the zpace folder, then run `python zpace.py`. Press P to toggle piloting. Use W and S to accelerate and reverse, A and D to roll, and the mouse to steer. Escape exits.

The script updates flight before rendering. Star motion uses a native 2D particle pool. The cockpit shares one shake offset, rocks use billboards with local roll and the sun uses in-memory lighting settings. The script no longer creates or removes a lighting file.
