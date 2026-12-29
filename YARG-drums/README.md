# gp2yarg: Guitar Pro drum tabs -> YARG songs

Turns a Guitar Pro file (.gp3, .gp4, .gp5, .gp) into a YARG song folder:
- `notes.mid`: the drum track as an Expert pro-drums chart (toms vs cymbals kept apart)
- `song.opus`: every other track rendered with macOS's built-in MIDI synth, without drums, to play along to
- `song.ini`: title, artist and length

## Convert
    cd YARG-drums
    .venv/bin/python gp2yarg.py --out "../YARG Songs" ~/GuitarPro/*.gp*

Songs land in the `--out` folder. In YARG, add that folder once (Settings > Songs > Add folder), then rescan after adding songs.

## Playability
Fan-made tabs often need more than two hands. The converter keeps the snare, kick and main cymbal and leaves out the
extra hits, moves hi-hat grooves written for the foot to the hi-hat, and lifts the hi-hat under the snare in sixteenths
too fast for one hand. It prints what it changed. `--as-written` keeps the tab's part as it is.

Options: `--as-written`, `--out FOLDER`, `--drum-track NAME` (if a file has several drum tracks), `--no-audio`.

Limits: Expert only; D.S./coda jumps are played straight through; .gpx (Guitar Pro 6) not supported yet; flams and grace notes are skipped.
