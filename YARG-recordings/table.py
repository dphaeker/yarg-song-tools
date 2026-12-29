"""One line a song from work/results.json; '!' marks doubtful values."""
import json
R=json.load(open('work/results.json'))
for n,r in sorted(R.items()):
    if 'error' in r: print('!!',n,r['error'][:80]); continue
    f=[]
    if r['bars_agree']<.8: f.append('bars %.2f'%r['bars_agree'])
    if r['missed_time'] and r['missed_time']>.08: f.append('missed %.2f'%r['missed_time'])
    if r['stumbles']>8: f.append('stumbles %d'%r['stumbles'])
    if max(r['backbeat'],r['on3'])<.6: f.append('backbeat %.2f'%r['backbeat'])
    if r['odd_bars']>6: f.append('odd bars %d'%r['odd_bars'])
    for k in('kick_ms','snare_ms'):
        if (r[k] or 0)>35: f.append('%s %d'%(k,r[k]))
    t=(r['triplet_beats']+r['swung16_beats'])/r['beats']; d=r['drums']
    print(('! ' if f else '  ')+n[:44].ljust(44),str(r['bpm']).rjust(4),'m%d'%r['meter'],'tri%3d%%'%(100*r['triplet_beats']/r['beats']),'sw%3d%%'%(100*r['swung16_beats']/r['beats']),'odd%2d'%r['odd_bars'],'K%d S%d H%d O%d C%d R%d T%d'%(d['K'],d['S'],d['hat'],d['open'],d['crash'],d['ride'],d['T1']+d['T2']+d['T3']),'; '.join(f))
