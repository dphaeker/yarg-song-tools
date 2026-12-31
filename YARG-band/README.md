# Full band parts from a recording

One command turns an MP3 into a YARG song with drums, guitar, bass, keys and vocals, plus Real Guitar and Real Bass charts
with strings and frets. No tab is needed:

    cd YARG-band
    .venv/bin/python fullband.py "song.mp3" --artist "Artist" --title "Title"

It writes "Artist - Title" into YARG Songs. An instrument that hardly plays gets no part, and its sound stays in
the backing track. The slow results are kept, so running it again is quick.

## How it works

1. The drum converter (../YARG-recordings) makes the drums, beats and bars, and separates the instruments.
2. listen.py hears the notes of guitar, bass and keys, the sung pitch, and the words.
3. band.py puts them on the beat and writes the five-fret, pro keys and vocal parts.
4. fingering.py works out strings and frets: shapes a hand can hold, little hand movement, low frets and open strings first.
   It notices drop D and other lowered tunings from the lowest notes. Where a melody runs above the chords, lead gets the
   melody and rhythm the chords; elsewhere both play everything.
5. techniques.py listens to how the pitch moves and how sharply notes are picked, and adds bends, slides, hammer-ons and
   pull-offs.

## Many songs at once

    ./run-all.sh MP3-FOLDER

This makes a full band version, named without "(from recording)", of every "(from recording)" song in YARG Songs that doesn't have one, two at a time in the
background. Existing songs aren't changed. It can be stopped and started again, and work/allsongs.log shows how far it is.

After changing the drum converter, `newdrums.py "../YARG Songs/SONG" WORK-NAME OUT-FOLDER` makes a copy of a finished song
with its drums written again; `--from 84` keeps the drums before measure 84, for a song that was partly corrected by hand.

After changing how vocals or bass are written, `allsongs.py "../YARG Songs" MP3-FOLDER --renew` writes both again in the added songs,
a few seconds each, without listening again.

## What to expect

Compared with a tab of one song: 94% of the rhythm guitar's picks were found at the right time (87% of the chord notes right),
and 80% of the bass notes (97% of those with the right note).
The bass has been improved since: against the tabs of nine songs it agreed on 78% of the notes before and 83% now, and on
American Idiot 74% and 94%. A tab can be wrong too, so 100% isn't the goal.

- Bends, slides, hammer-ons and pull-offs are only written when they are clearly heard, so many are missed, above all in fast
  solos. Compared with the tabs of five songs, 15 of 17 bends agreed. Hammer-ons and pull-offs vary: 95% agreed on one song,
  about half on the others. Few slides are written, too few to judge how reliable they are. On bass there are only slides, because hammer-ons couldn't be told from picked notes.
- Two guitars playing chords at the same time can't be told apart. Solos and heavily distorted chords are the least reliable.
- Expert is what was heard; the easier Real Guitar levels are thinned out from it. Five-fret and vocals are Expert only.
- Lead vocal only, no harmonies.

## Step by step

    W=../YARG-recordings/work/NAME                     # the drum converter's work folder for the song
    for k in notes pitch words bassline; do .venv/bin/python listen.py $W $k; done
    .venv/bin/python band.py $W "Artist" "Title"       # writes "... (full band trial)" in YARG Songs
    .venv/bin/python fingering.py $W "SONG FOLDER"     # Real Guitar and Bass from the recording
    .venv/bin/python check.py "SONG FOLDER" $W         # YARG's loading rules
    .venv/bin/python tabband.py $W TAB.gp5 [--low-d]   # score against a tab

Libraries: audio-separator (BS-Roformer-SW), dettato (guitar/keys/bass notes), librosa pYIN (bass pitch), FCPE (sung pitch),
mlx-whisper large-v3-turbo (words), pyphen (syllables). Expert only. Lead vocal only, no harmonies.
On the five colours the frets follow the ups and downs of the tune; they are an arrangement, not the real fingering.
Keys = the separator's "piano" + "other" tracks, so other sounds can end up in it.

## Real Guitar, Rhythm and Bass from a tab instead

With a good Guitar Pro tab, lead and rhythm are separate and slides and bends are included.

    .venv/bin/python realguitar.py $W TAB.gp5 SONGFOLDER --rhythm "Guitar 1" --lead "Guitar 2" --low-d

Writes realguitar-tab.json and realguitar.json into the song folder. Used for "Summer Of '69 (full band trial)".
The rhythm part follows the chords heard on the recording where the tab has them in another order, or has a riff while
the record's rhythm guitar keeps strumming. Lead plays the tab's second guitar and the main guitar's riffs.
The tab's "Guitar 3" (a solo over the ending) is left out: it could not be heard on the recording.
