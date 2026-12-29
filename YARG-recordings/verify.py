"""Final check of every "(from recording)" song folder."""
import glob,subprocess,mido,collections,re,os
for d in sorted(glob.glob('../YARG Songs/*(from recording)')):
    dur=lambda f:float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',d+'/'+f],capture_output=True,text=True).stdout)
    e=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-i',d+'/song.opus','-i',d+'/drums.opus','-filter_complex','amix=inputs=2:normalize=0,ebur128','-f','null','-'],capture_output=True,text=True).stderr
    m=mido.MidiFile(d+'/notes.mid'); t=0;h=collections.defaultdict(set);n=0;tm=[x.tempo for x in m.tracks[0] if x.type=='set_tempo']
    for x in next(t for t in m.tracks if t.name=='PART ELITE_DRUMS'):
        t+=x.time
        if x.type=='note_on' and x.velocity and x.note>=74:
            n+=1
            if x.note>74: h[t].add(x.note)
    ini=open(d+'/song.ini').read()
    print(os.path.basename(d)[:-17].ljust(38),'audio %.0f/%.0fs chart %.0fs ini %s'%(dur('song.opus'),dur('drums.opus'),m.length,re.search(r'length = (\d+)',ini)[1]),'LUFS',re.findall(r'I:\s+(-?[\d.]+)',e)[-1],'notes',n,'3+hands',sum(len(v)>2 for v in h.values()),'bpm %.0f-%.0f'%(6e7/max(tm),6e7/min(tm)))
