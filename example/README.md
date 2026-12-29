# Example song: Rat Rod

A short instrumental rock song with a steady beat, to try the MP3 workflow with.

- `Mr Smith - Rat Rod.mp3` is the original recording, unchanged.
- `Mr Smith - Rat Rod (from recording)` is the YARG song with drums only.
- `Mr Smith - Rat Rod (full band)` adds guitar and bass, also for real guitar and bass. The song has no singing.

To play them, copy the folders into your YARG songs folder and rescan.

To make them yourself, from the `YARG-recordings` folder (drums only) or the `YARG-band` folder (full band):

    .venv/bin/python rec2yarg.py "../example/Mr Smith - Rat Rod.mp3" --artist "Mr Smith" --title "Rat Rod"
    .venv/bin/python fullband.py "../example/Mr Smith - Rat Rod.mp3" --artist "Mr Smith" --title "Rat Rod"

## Credit and license

"[Rat Rod](https://freemusicarchive.org/music/mr-smith/fredson-drive/rat-rod)" by Mr Smith, from the album Fredson Drive, is licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).

**Changes in the YARG songs:** the recording was separated into a track for the drums (and in the full band version for guitar and bass) and a track with everything else, made louder, limited and converted to Opus. The charts were made from it by computer. The artist has not endorsed this project.

You may share and change these files too, as long as you keep this credit.
