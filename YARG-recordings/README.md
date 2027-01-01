# rec2yarg: a recording -> a YARG song

    cd YARG-recordings
    export SSL_CERT_FILE=$(.venv/bin/python -m certifi)
    .venv/bin/python rec2yarg.py "My Old School.mp3" --artist "Steely Dan" --title "My Old School"

Runs entirely on this Mac, about 3 minutes a song. The song lands in "YARG Songs" with the band (song.opus) and
the original drums (drums.opus) apart; turn "Drums" down in YARG's volume settings to play without the original drummer.

Python libraries: audio-separator (models BS-Roformer-SW and MDX23C DrumSep), ADTOF-pytorch, dettato, Beat This!
Some models are non-commercial or have no stated licence: fine for practising, not for selling charts.

Which cymbal and which tom a hit is, `learned.py` decides, if there is a trained model in `model.nosync/` (two files, not part of this
repository: without them the rules described below do it all, and `RULES_ONLY=1` switches back to the rules). It mixes decision trees, a small
network that hears each hit and reads the song in order, and the rules. Trained on 112 songs; on songs the models had not seen, cymbals on the
right pad went from 74 to 78% (78 songs better, 13 worse), toms on the right pad from 34 to 52%, and kicks and snares stayed at 95%.

Known limits: 4/4 or 3/4 only, soft off-beat hi-hats are filled in by rule (only where something rings), open hi-hat, crash and ride get mixed up,
fills are approximate, nothing faster than sixteenths (or six to a beat). Each beat is written straight, as triplets
(shuffle) or as six (swung sixteenths), whichever fits the hits. A very light shuffle is written straight.
A song is counted at one speed throughout; when the beat tracker switches to half or double, the faster count wins.

Cymbals that ring into each other (riding a crash or an open hi-hat) are written as quarters unless something new is heard on the
off-beats. Which cymbal it is gets decided over a few beats, together with the 25 hits of the song that sound most alike. Against tabs of
13 songs and two charts corrected by hand, that is the right cymbal 90% of the time. A rule that dropped extra eighths on one of these songs
made nine others worse, so test a change on many songs. While a crash is ridden, kicks between the beats used to get a crash of their own:
one that dies away faster than the crashes around it is now left out. On songs the rule wasn't tuned on, that removes 85 of 154 wrong ones and 4 of about 200 right ones. ../YARG-band/newdrums.py puts newly written drums into a finished full band song.

A hi-hat is only written as open if nothing else is hit in the next .22 s; before that, the next drum passed for a ringing hi-hat and
hundreds were wrong. Open ones in faster playing are therefore written as closed. Toms are sorted into up to three groups by the pitches
in the song itself (the right tom 2 times in 3 against tabs). Soft toms in fills still get missed.
Where the drummer plays the eighths on a tom like a hi-hat, `tomgroove.py` judges the whole passage at once (needs the trained model).

A whole folder of "Artist - Title.mp3": run prepare.py FOLDER 0/2 and 1/2 side by side (slow part, about 80 s a song,
safe to restart), then finish.py FOLDER --again (writes the songs, about 12 min for 150). table.py lists the results
with ! for doubtful ones; verify.py checks the finished folders; report.py WORK --bars prints every bar.
Songs in HAVE (prepare.py) are skipped: better versions from separate tracks exist. work/old/songs holds replaced versions.

Checked against 50 bars of the printed score of My Old School (the score is not included).

If the song comes as separate tracks, no separation is needed: pass the other tracks and `--drums "drum track.wav"`.

Volume: every song is levelled to -10 LUFS (TARGET_LUFS). YARG's "Normalize Audio" setting turns that back down.

tabcheck.py scores charts against the tab versions in YARG Songs, or in the folder TABS=... names (right + extra - missing); tryset.py re-charts ten such
songs with other settings into a separate folder, so a change to the converter can be judged before songs are rebuilt.
After a rebuild: zsh verifyall.sh (checks every finished song, about a minute).
