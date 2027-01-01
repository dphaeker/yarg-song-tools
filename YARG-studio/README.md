# YARG Studio

One program for your YARG songs, with three modes. It runs in your browser, and only on your own computer.

- **Practice:** play a lesson or a song on your drum kit. The music and the click stop where you want to play alone, and every take gets a grade for your timing.
- **Edit:** fix the chart of a song: drums, guitar and bass tab, and vocals.
- **My takes:** everything you played, with the grade and every hit.

**To open it:** double-click `YARG Studio.command`. A Terminal window opens and stays open while you use it; close it when you're done.
Or from a terminal: `.venv/bin/python app.py ["SONGS FOLDER"]`

The song, the spot and the speed go along when you change modes. Stop where something sounds wrong, click Edit, and you're there. In a result, click a hit to see it in the chart. Practice always plays the saved chart; if you have changes that aren't saved, it asks first.

## Practice

Needs Chrome, because Safari can't hear a drum kit. Connect the kit with USB. The sound stops at the fills, after every 4 bars or at random, for 1, 2, 4 or 8 bars. Every take is graded, also when it's stopped halfway, and kept in `takes/` and as MIDI in `My playing (MIDI)`.

Lessons and songs with stops can also be played in YARG itself. My takes shows those too, if you played them to the end: YARG only keeps the hits then.

## Edit

![Editing drums: each drum has its own row, over the sound of the recording](editor-drums.png)

- Drums, with every cymbal, open and closed hi-hat and the pedal. The four color version is changed along with it.
- Real guitar (lead and rhythm) and real bass, as tab. The easier levels are changed along with Expert.
- Vocals: pitch, timing and words.
- Guitar, bass and keys with five colors. These are separate from the real guitar and bass, so a fix in one isn't made in the other.

Pro keys can't be edited yet.

![Editing real guitar as tab, with fret numbers on the strings](editor-guitar.png)

Behind the notes is the sound of that instrument, so you can see where it's played. Play it, slow it down (100% to 25%, with , and . or the Speed menu; the pitch stays the same) or loop a bar. All the song's tracks play together; each one, and the chart's own notes, can be muted, played alone (S) or made louder and softer.

- From the keyboard: arrows move the mark, D adds a note there. Faster still, press the number next to a drum or color, or type a fret on the marked string. This works while the song plays too. Notes land on the snap step, 1/8 to start with; [ and ] change it.
- Every button shows its key. Q unselects everything. S selects a note (again: the next one), D adds one and F deletes one. W selects the measure on the marked row (Shift W: on all rows; again: the next measure), E replaces the measure's notes on the marked row with 1/8 notes (Shift E: 1/4 notes; the other rows stay), and R deletes the notes of the measure on all rows (nothing after it moves, so the chart stays with the recording).
- With the mouse: double-click adds a note, dragging moves it, right-click deletes it.
- On tab, select notes and type a number to change their fret. ↑ and ↓ move a note to the next string and keep the pitch.
- To fix a bar and use it elsewhere: drag along the bar numbers to loop it, Cmd A, Cmd C, click another bar number, Cmd V.
- Help lists all the keys.

After saving, rescan songs in YARG.

Every save first puts the song's charts in `backups/SONG/`: the original and the last 29. "Earlier copies" brings one back. The song maker (`../YARG-band`) doesn't write over a song that was changed here.

## Lessons and songs with stops, for YARG

- `course.py`: makes the 25 lessons in `YARG Songs` (artist "Time Course").
- `gapsongs.py "Artist - Title" ...`: makes four versions of a song with a steady tempo (artist "Time Course Songs"). `steady.txt`, if it's there, lists songs that work.

YARG dev v14 and later hide the notes between the marks `[play_alone]` and `[play_together]` in the EVENTS track, and keep the built-in metronome silent in songs with `[own_click]`.

## Files

`app.py` is the server. `charts.py` opens and saves songs, `practice.py` and `grade.py` do the timing, `replay.py` reads what was played in YARG. The page is `index.html`, with `studio.js` for what the modes share and `practice.js`, `edit.js` and `takes.js` for the modes.

To test without touching your own songs: `app.py FOLDER --port 8399 --no-open --out FOLDER --backups FOLDER`. `testpage.js` is a made-up drummer: load it in the page's console, then `bot(1.5, 30)`. `testgrade.py FOLDER` checks the grader.

It needs ffmpeg, the libraries mido and numpy, which the drum converter (`../YARG-recordings`) already has, and the chart writer in `../YARG-drums`.
