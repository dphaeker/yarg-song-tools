# re-chart work folders and print the check of each
P=(); for w in "$@"; do ( .venv/bin/python chart.py $w 2>&1 | grep -E "Error"; .venv/bin/python report.py $w 2>&1 | grep -v autocast | tail -1 ) & P+=($!); done; wait $P
