# Chart editor

A small editor for fixing the songs in "YARG Songs" by ear and by eye. It runs in your browser, and only on your own computer.

![Editing drums: each drum has its own row, over the sound of the recording](editor-drums.png)

**To open it:** double-click `Edit charts.command`. A Terminal window opens and stays open while you edit; close it when you're done.
Or from a terminal: `../YARG-recordings/.venv/bin/python editor.py ["SONGS FOLDER"]`

## What it edits

- Drums, with every cymbal, open and closed hi-hat and the pedal. The four color version is changed along with it.
- Real guitar (lead and rhythm) and real bass, as tab. The easier levels are changed along with Expert.
- Vocals: pitch, timing and words.
- Guitar, bass and keys with five colors. These are separate from the real guitar and bass, so a fix in one isn't made in the other.

Pro keys can't be edited yet.

![Editing real guitar as tab, with fret numbers on the strings](editor-guitar.png)

## Using it

Behind the notes is the sound of that instrument, so you can see where it's played. Play it, slow it down (100% to 25%, with , and . or the Speed menu; the pitch stays the same) or loop a bar. The BPM at the playhead, at that speed, is next to the time. All the
song's tracks play together (scrolling doesn't stop them; "Go to playing spot" brings you back); each one, and the chart's own notes, can be muted, played alone (S) or made louder and softer.

- From the keyboard: arrows move the mark, D adds a note there. Faster still, press the number next to a drum or color, or type a
  fret on the marked string. This works while the song plays too. Notes land on the snap step, 1/8 to start with; [ and ] change it.
- Every button shows its key. Q unselects everything. S selects a note (again: the next one), D adds one and F deletes one. W selects the measure on the marked row (Shift W: on all rows; again: the next measure), E replaces the measure's notes on the marked row with 1/8 notes (Shift E: 1/4 notes; the other rows stay), and R deletes the notes of the measure on all rows
  (nothing after it moves, so the chart stays with the recording).
- With the mouse: double-click adds a note, dragging moves it, right-click deletes it.
- On tab, select notes and type a number to change their fret. ↑ and ↓ move a note to the next string and keep the pitch.
- To fix a bar and use it elsewhere: drag along the bar numbers to loop it, Cmd A, Cmd C, click another bar number, Cmd V.
- Help in the editor lists all the keys.

After saving, rescan songs in YARG.

## Copies

Every save first puts the song's charts in `backups/SONG/`: the original and the last 29. "Earlier copies" in the editor brings one back.
The song maker (`../YARG-band`) doesn't write over a song that was changed here.

It needs ffmpeg, and the library mido, which the drum converter (`../YARG-recordings`) already has.
