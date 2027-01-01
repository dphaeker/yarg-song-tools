# YARG song tools

Scripts that turn recordings (MP3s) and Guitar Pro tabs into songs for [YARG](https://github.com/YARC-Official/YARG). They're made for playing along at home with a drum kit, guitar, bass and voice, using [this version of YARG](https://github.com/dphaeker/YARG/tree/drum-latest).

There's one [example song](example/README.md) to try, Rat Rod by Mr Smith, shared under CC BY 4.0. **No other songs, recordings, tabs or AI models are included.** Use music you have the right to use, and keep the songs you make from it to yourself.

## What's here

| Folder | What it does |
|---|---|
| [YARG-recordings](YARG-recordings/README.md) | MP3 to a YARG song with a drum part. Start here. |
| [YARG-band](YARG-band/README.md) | MP3 to a full band song with one command: drums, guitar, bass, keys and vocals, plus Real Guitar and Bass with strings and frets. Newer and less tested than the drums. |
| [YARG-studio](YARG-studio/README.md) | Practice and edit in your browser: play the songs on a drum kit with a grade for your timing, and fix the finished charts (drums, guitar and bass tab, vocals). |
| [YARG-drums](YARG-drums/README.md) | Guitar Pro tab to a YARG song, with a computer-played backing track. The other two use its chart writer. |

![The chart editor, showing the drums of the example song over the sound of the recording](YARG-studio/editor-drums.png)

*The chart editor, with the drums of the example song*

## How an MP3 becomes a song

1. The drums are separated from the band, and then into kick, snare, toms, hi-hat, ride and crash.
2. Two drum transcribers listen to the drums. A note counts when it can really be heard in the separated sound.
3. A beat tracker finds the beats and bars, so the chart follows the band's own tempo.
4. The notes are placed on the beat, limited to two hands and two feet, and written as a YARG chart, with the band and the drums as separate sound files.

It's all done on your own computer. The parts are the computer's best guess, so expect some mistakes, mostly in fills and soft hi-hats.

## Set up

Made on a Mac with Apple silicon and Python 3.13. Keep the three folders next to each other. You also need [ffmpeg](https://ffmpeg.org), and Xcode's command line tools for the Guitar Pro backing track.

    for d in YARG-drums YARG-recordings YARG-band; do
      python3.13 -m venv $d/.venv && $d/.venv/bin/pip install -r $d/requirements.txt
    done
    mkdir -p "YARG Songs"

Then make the example song, or use your own MP3:

    cd YARG-recordings
    export SSL_CERT_FILE=$(.venv/bin/python -m certifi)
    .venv/bin/python rec2yarg.py "../example/Mr Smith - Rat Rod.mp3" --artist "Mr Smith" --title "Rat Rod"

For the whole band instead of only the drums:

    cd ../YARG-band
    .venv/bin/python fullband.py "../example/Mr Smith - Rat Rod.mp3" --artist "Mr Smith" --title "Rat Rod"

The first run downloads the AI models, about 1 GB for the separation alone. After that it's about 3 minutes a song. Add the "YARG Songs" folder in YARG's settings and rescan.

## Credits

This builds on other people's work, which is downloaded during set up and isn't part of this repository:

- Separation: [audio-separator](https://github.com/nomadkaraoke/python-audio-separator), with the BS-Roformer-SW model and the MDX23C DrumSep model by aufr33 and jarredou
- Drum transcription: [ADTOF-pytorch](https://github.com/xavriley/ADTOF-pytorch) by xavriley, based on [ADTOF](https://github.com/MZehren/ADTOF), and [dettato](https://github.com/kobimusic/dettato)
- Beats: [Beat This!](https://github.com/CPJKU/beat_this)
- Singing: [Whisper](https://github.com/openai/whisper) through mlx-whisper, and FCPE for pitch
- Tabs and MIDI: [PyGuitarPro](https://github.com/Perlence/PyGuitarPro) and [mido](https://github.com/mido/mido)
- The Real Guitar chart format: [YARG Real Guitar](https://github.com/extralifemike/YARG) by extralifemike

**Some of the models are for non-commercial use only (ADTOF), or don't state a license.** That's fine for practicing at home, but don't sell charts made with them. Check each project's own terms.

## License

The scripts and the editor are under the [MIT license](LICENSE). The files in `example` are not: they're under CC BY 4.0, with credit to Mr Smith ([details](example/README.md)). The AI models and libraries have their own terms, see above.

Made by [dphaeker](https://github.com/dphaeker), with the help of Claude.
