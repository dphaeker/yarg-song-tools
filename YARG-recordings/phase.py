"""Is bar line right? Downbeat votes and where crashes fall (beat 1..4)."""
import sys,pickle,collections,numpy as np
for W in sys.argv[1:]:
    raw=pickle.load(open(W+'/raw.pkl','rb')); b,n=pickle.load(open(W+'/notes.pkl','rb'))
    v=collections.Counter(int(np.argmin(abs(b-d)))%4+1 for d in raw['down'] if b[0]-.1<d<b[-1]); c=collections.Counter(i%16/4+1 for i,p,_ in n if p==49)
    print(W.split('/')[-1],'tracker downbeats on beat',sorted(v.items()),'crashes on',c.most_common(4),'first bar at %.2f'%b[0])
