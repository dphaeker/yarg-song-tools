"""Show where the beat tracking stumbles."""
import sys,pickle,numpy as np
for W in sys.argv[1:]:
    b,n=pickle.load(open(W+'/notes.pkl','rb')); d=np.diff(b); m=np.median(d); bad=[i for i in range(len(d)) if abs(d[i]/m-1)>.12]
    raw=np.array(pickle.load(open(W+'/raw.pkl','rb'))['beats'])
    print(W,'median %.3f'%m,'beats',len(b),'odd:',[(i,'bar %d.%d'%(i//4+1,i%4+1),round(b[i],2),round(d[i]/m,2)) for i in bad][:40])
