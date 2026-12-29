# re-chart from the saved analysis: recheck.sh "Artist" "Title"
.venv/bin/python rec2yarg.py x --artist "$1" --title "$2" 2>&1 | grep -E "claps|volume|note:|Error"
