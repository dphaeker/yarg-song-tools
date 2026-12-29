#!/bin/zsh
# Makes full band versions of all songs in "YARG Songs", two at a time, in the background.
# Usage: run-all.sh MP3-FOLDER [FOLDER WITH THE "(from recording)" SONGS]      Can be stopped and started again.
MP3=${1:?give the folder with the MP3s}; MP3=${MP3:A}; SRC=${2:-${0:h}/../YARG Songs}; SRC=${SRC:A}
cd ${0:h}; mkdir -p work
for p in 0 1; do nohup caffeinate -i nice -n 5 .venv/bin/python allsongs.py "../YARG Songs" "$MP3" --source "$SRC" --part $p/2 > work/batch$p.out 2>&1 & done
