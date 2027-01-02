#!/bin/zsh
# Makes full band versions of all "(from recording)" songs, two at a time, in the background (on a Mac). It can be stopped and started again.
#   run-all.sh SONGS-FOLDER MP3-FOLDER
here=${0:A:h}; songs=${1:?give the folder with the songs}; mp3s=${2:?give the folder with the MP3s}
export CONVERTER=${CONVERTER:-$here/../../band-practice-studio/converter}
mkdir -p "$CONVERTER/work"
for part in 0 1; do
  nohup caffeinate -i nice -n 5 "$CONVERTER/.venv/bin/python" "$here/allsongs.py" "$songs" "$mp3s" --part $part/2 > "$CONVERTER/work/allsongs$part.txt" 2>&1 &
done
echo "Working on it. How far it is: $CONVERTER/work/allsongs.log"
