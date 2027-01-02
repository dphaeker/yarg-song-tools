# YARG song tools

Scripts for people who make **many** songs with the MP3 converter of [Band Practice Studio](https://github.com/dphaeker/band-practice-studio), or who want to make the converter itself better.

**Looking for the converter, or the program to practice with?** They used to be here, and now they're in [Band Practice Studio](https://github.com/dphaeker/band-practice-studio). It turns an MP3 or a Guitar Pro tab into a song with drums, guitar, bass, keys and vocals, and lets you practice and edit it in your browser. Its songs also work in [YARG](https://github.com/YARC-Official/YARG). If you only want to add a few songs, that's all you need.

## Set up

1. Put Band Practice Studio next to this folder, and set up its converter as [its README](https://github.com/dphaeker/band-practice-studio/tree/main/converter) explains:

       some folder/
         band-practice-studio/
         yarg-song-tools/

   Is it somewhere else? Then set `CONVERTER` to its `converter` folder.
2. The scripts run with the converter's own Python. To keep the commands below short:

       alias py=../band-practice-studio/converter/.venv/bin/python

Made and tested on a Mac with Apple silicon.

## Many songs at once

The recordings need names like `Artist - Title.mp3`.

| Command | What it does |
|---|---|
| `py scripts/prepare.py MP3S` | The slow part: takes every recording in the folder MP3S apart and listens to the drums. About 80 seconds a song. |
| `py scripts/finish.py MP3S --out SONGS` | Writes a song with drums of each of them in the folder SONGS, named "(from recording)", and checks it. |
| `py scripts/table.py` | One line for each of those songs, with a ! for the doubtful ones. |
| `py scripts/verify.py SONGS` | A last check of the finished songs: length, loudness, and no more than two hands at a time. |
| `scripts/run-all.sh SONGS MP3S` | Adds guitar, bass, keys and vocals: a full band version of each "(from recording)" song, two at a time in the background. |
| `py scripts/allsongs.py SONGS MP3S --renew` | After a change to the converter: writes the vocals and bass of those songs again, in seconds. |
| `py scripts/newdrums.py SONG WORKNAME OUT` | After a change to the drum converter: a copy of a full band song with its drums written again. |

All of them can be stopped and started again, and songs that you changed in the studio are never written over.

## Making the drum converter better

What was heard of a song stays in the converter's `work` folder, in a folder for each song. So a change can be tried on many songs without listening to them again.

| Command | What it does |
|---|---|
| `py scripts/chart.py WORKFOLDER...` | Writes the drum notes again from what was heard, and checks them. |
| `py scripts/report.py --bars WORKFOLDER` | The timing against the sound, the bar lines and the number of notes, and every bar as text. |
| `py scripts/stumbles.py WORKFOLDER...` | Where the beat tracker stumbles. |
| `py scripts/barlines.py WORKFOLDER...` | Whether the bar lines are in the right place. |
| `py scripts/tryset.py OUT cymbals.NO_RIDE=-15 WORKNAME...` | Tries another setting on some songs. The notes go into the folder OUT. |
| `py scripts/tabcheck.py TABS OUT` | Scores those notes against the same songs made from a tab: right + extra - missing, for each kind of drum. |

Test a change on many songs: a rule that fixed one song has often made several others worse. Tabs have mistakes too, so a perfect score isn't the goal.

## Example song

There's one [example song](example/README.md) to try, Rat Rod by Mr Smith, shared under CC BY 4.0. **No other songs, recordings, tabs or AI models are included.** Use music you have the right to use, and keep the songs you make from it to yourself.

## Credits

The separation, transcription and beat tracking are other people's work, which the converter downloads during its set up. [Band Practice Studio](https://github.com/dphaeker/band-practice-studio) lists all of it, with the licenses. **Some of the AI models are for non-commercial use only, or don't state a license.** That's fine for practicing at home, but don't sell charts made with them.

## License

The scripts are under the [MIT license](LICENSE). The files in `example` are not: they're under CC BY 4.0, with credit to Mr Smith ([details](example/README.md)).

Made by [dphaeker](https://github.com/dphaeker), with the help of Claude.
