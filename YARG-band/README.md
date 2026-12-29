# Full band parts from a recording (trial, 2026-12-29)

Adds guitar, bass, keys, pro keys and vocals to a song the drum converter (../YARG-recordings) has already done.
Drums, beats and bars are taken over from there; nothing in that folder is changed.

    W=work/summerof69                                  # holds mix.wav, drums.flac and notes.pkl (copied from the drum converter's work folder)
    ../YARG-recordings/.venv/bin/audio-separator $W/mix.wav -m BS-Roformer-SW.ckpt --model_file_dir ../YARG-recordings/models --output_dir $W/stems --output_format WAV
    for k in notes pitch words bassline; do .venv/bin/python listen.py $W $k; done
    .venv/bin/python band.py $W "Bryan Adams" "Summer Of '69"      # writes "... (full band trial)" in YARG Songs
    .venv/bin/python check.py "SONG FOLDER" $W                     # YARG's loading rules
    .venv/bin/python tabband.py $W TAB.gp5 [--low-d]               # score against a tab

Libraries: audio-separator (BS-Roformer-SW), dettato (guitar/keys/bass notes), librosa pYIN (bass pitch), FCPE (sung pitch),
mlx-whisper large-v3-turbo (words), pyphen (syllables). Expert only. Lead vocal only, no harmonies.
On the five colours the frets follow the ups and downs of the tune; they are an arrangement, not the real fingering.
Keys = the separator's "piano" + "other" tracks, so other sounds can end up in it.

## Real Guitar, Rhythm and Bass (played on real instruments)

    .venv/bin/python realguitar.py $W TAB.gp5 SONGFOLDER --rhythm "Guitar 1" --lead "Guitar 2" --low-d

Writes realguitar-tab.json and realguitar.json into the song folder. Used for "Summer Of '69 (full band trial)".
The rhythm part follows the chords heard on the recording where the tab has them in another order, or has a riff while
the record's rhythm guitar keeps strumming. Lead plays the tab's second guitar and the main guitar's riffs.
The tab's "Guitar 3" (a solo over the ending) is left out: it could not be heard on the recording.
