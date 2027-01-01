#!/bin/zsh
# Double-click to practice and to edit charts, in the browser (Chrome, because Safari can't hear a drum kit)
cd "${0:A:h}"; [[ -d "/Applications/Google Chrome.app" ]] && export BROWSER='open -a "Google Chrome" %s'
# The separate editor and course became this folder. Their names stay as links only while one of the old windows is still open.
for old in ../YARG-editor ../YARG-course; do [[ -L $old ]] && ! nc -z 127.0.0.1 8317 && ! nc -z 127.0.0.1 8318 && rm $old; done
exec .venv/bin/python app.py
