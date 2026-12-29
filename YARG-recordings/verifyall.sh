# verify.py on all songs, six at a time; prints how many passed and any that look wrong
mkdir -p log
sed "s#sorted(glob.glob('../YARG Songs/\*(from recording)'))#sorted(glob.glob('../YARG Songs/*(from recording)'))[int(__import__('sys').argv[1])::6]#" verify.py > log/v.py
P=(); for i in 0 1 2 3 4 5; do .venv/bin/python log/v.py $i > log/v$i 2>&1 < /dev/null & P+=($!); done; wait $P; cat log/v[0-5] | sort > log/verify; echo verified $(grep -c audio log/verify); grep Error log/verify
python3 - <<'E'
import re
for l in open('log/verify'):
    m=re.search(r'audio (\d+)/(\d+)s chart (\d+)s ini (\d+) LUFS (\S+) notes (\d+) 3\+hands (\d+)',l)
    if not m: continue
    a,b,c,i,L,n,h=m.groups(); a,b,c,i,L,n,h=int(a),int(b),int(c),int(i)/1000,float(L),int(n),int(h)
    if abs(a-b)>1 or abs(i-a)>2 or c>a+3 or not -12.5<L<-8 or h or n<400: print(l.strip())
E
