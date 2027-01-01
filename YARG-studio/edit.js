// Edit: change the notes of a song. Every part of the chart, over the sound of its own instrument.
const Edit=(()=>{const{say,api}=Studio;
const $=q=>document.getElementById('e-'+q),c=$('c'),g=c.getContext('2d'),clone=x=>JSON.parse(JSON.stringify(x));
const PADS=Studio.PADS;
const COLORS=[['Orange','#ff9a3d',4],['Blue','#4d9dff',3],['Yellow','#f2c230',2],['Red','#ff5d52',1],['Green','#46c566',0]],STRINGS=['#ff6257','#f2c230','#4d9dff','#ff9a3d','#46c566','#b57bff'];
const H=1,P=2,SL=8,B=32,M=128,X=256,LINK=65536,NOTE=['C','C#','D','D#','E','F','F#','G','G#','A','A#','B'],TOP=30,LEFT=104;
let song=null,part='',items=[],sel=new Set(),undo={},redo={},saved={},view=0,zoom=170,cursor=0,loop=null,clip=null,nid=1,drag=null,typed='',typedAt=0,busy=0,crow=0,fresh=0,whole=null;
const KEYPAD={1:'kick',2:'snare',3:'hat',4:'openhat',5:'ride',6:'lcrash',7:'rcrash',8:'tom1',9:'tom2',0:'tom3','-':'pedal'};

// ---------- time
let T=[];const sec=t=>{let i=T.length-1;while(i&&T[i].tick>t)i--;return T[i].sec+(t-T[i].tick)*T[i].us/1e6/song.ppq},
tickAt=s=>{let a=0,b=T.length-1;while(a<b){const m=(a+b+1)>>1;T[m].sec<=s?a=m:b=m-1}return Math.max(0,T[a].tick+(s-T[a].sec)*1e6*song.ppq/T[a].us)};
const S=t=>{let a=0,b=T.length-1;while(a<b){const m=(a+b+1)>>1;T[m].tick<=t?a=m:b=m-1}return T[a].sec+(t-T[a].tick)*T[a].us/1e6/song.ppq};
function bars(){const out=[];let bar=1;song.sigs.forEach((s,i)=>{const beat=song.ppq*4/s[2],end=i+1<song.sigs.length?song.sigs[i+1][0]:song.end;for(let t=s[0],k=0;t<end;t+=beat,k++){const one=k%s[1]===0;out.push({t,s:S(t),bar:one?bar++:0})}});return out}
const step=()=>+$('snap').value,snapTo=t=>{const q=step();if(q===1)return Math.round(t);const b=song.beats;let a=0,z=b.length-1;while(a<z){const m=(a+z+1)>>1;b[m].t<=t?a=m:z=m-1}const o=b[a].t;return Math.round(o+Math.round((t-o)/q)*q)};
const x=s=>LEFT+(s-view)*zoom,sx=px=>(px-LEFT)/zoom+view;

// ---------- the part on screen: every note is {id, tick, len, row, ...}; row 0 is the top one
const P_=()=>song.parts[part],kind=()=>P_()?.kind;
function open(p){return p.kind==='tab'?p.events.flatMap(e=>e.n.map(n=>{const k=tickAt(e.t);return{id:nid++,tick:k,len:e.sus?tickAt(e.t+e.sus)-k:0,t:e.t,sus:e.sus,row:p.tuning.length-1-n.s,f:n.f,tech:n.t||0,...(n.slide!=null&&{slide:n.slide}),...(n.bend&&{bend:n.bend})}})):
 p.items.map(i=>p.kind==='drums'?{id:nid++,tick:i.tick,len:0,row:PADS.findIndex(q=>q[0]===i.pad),vel:i.vel}:p.kind==='lanes'?{id:nid++,tick:i.tick,len:i.len,row:4-i.lane}:{id:nid++,tick:i.tick,len:i.len,row:84-i.pitch,text:i.text})}
function out(p,list){if(p.kind==='tab'){const ev=new Map();for(const i of [...list].sort((a,b)=>a.tick-b.tick)){const t=i.t??+S(i.tick).toFixed(4);let e=ev.get(t);if(!e)ev.set(t,e={t,sus:0,n:[]});e.sus=Math.max(e.sus,i.sus??+(S(i.tick+i.len)-S(i.tick)).toFixed(4));e.n.push({s:p.tuning.length-1-i.row,f:i.f,...(i.tech&&{t:i.tech}),...(i.slide!=null&&{slide:i.slide}),...(i.bend&&{bend:i.bend})})}return[...ev.values()]}
 return list.map(i=>p.kind==='drums'?{tick:i.tick,pad:PADS[i.row][0],vel:i.vel}:p.kind==='lanes'?{tick:i.tick,len:i.len,lane:4-i.row}:{tick:i.tick,len:i.len,pitch:84-i.row,text:i.text})}
const rows=()=>({drums:PADS.length,lanes:5,tab:P_().tuning?.length,vocals:49})[kind()],pitch=i=>kind()==='tab'?P_().tuning[P_().tuning.length-1-i.row]+i.f:84-i.row;
let low=0,high=0;function fit(){low=0;high=rows()-1;if(kind()==='vocals'&&items.length){low=Math.max(0,Math.min(...items.map(i=>i.row))-3);high=Math.min(48,Math.max(...items.map(i=>i.row))+3)}}
const rh=()=>Math.min(({vocals:26,tab:88,lanes:88})[kind()]||58,(c.clientHeight-TOP-6)/(high-low+1)),y=r=>TOP+(r-low)*rh(),rowAt=py=>Math.max(low,Math.min(high,Math.floor((py-TOP)/rh())+low));
const picked=()=>items.filter(i=>sel.has(i.id)),state=()=>JSON.stringify(out(P_(),items).map(i=>JSON.stringify(i)).sort()),isDirty=k=>undo[k]?.length&&cur(k)!==saved[k],
cur=k=>{const p=song.parts[k];return JSON.stringify(out(p,p.live).map(i=>JSON.stringify(i)).sort())},dirty=()=>song?Object.keys(song.parts).filter(isDirty):[];
function keep(){(undo[part]??=[]).push(clone(items));if(undo[part].length>150)undo[part].shift();redo[part]=[]}
function put(list){items=song.parts[part].live=list;const ids=new Set(list.map(i=>i.id));sel=new Set([...sel].filter(i=>ids.has(i)));show()}
// after a change: no two notes on one spot, the ones just touched win, and lengths stop at the next note
function tidy(first=sel){const at=new Map();for(const i of [...items].sort((a,b)=>first.has(a.id)-first.has(b.id)))at.set(`${Math.round(i.tick)}/${kind()==='vocals'?'':i.row}`,i);
 let list=[...at.values()].sort((a,b)=>a.tick-b.tick||a.row-b.row);if(kind()==='tab')for(const i of list){const mate=list.find(j=>j!==i&&!first.has(j.id)&&first.has(i.id)&&Math.abs(j.tick-i.tick)<12);if(mate&&mate.tick!==i.tick){i.tick=mate.tick;if(mate.t!=null)i.t=mate.t;else delete i.t}}
 const last=new Map();for(const i of list){const k=kind()==='lanes'?i.row:0,b=last.get(k);if(b)for(const o of b)if(o.tick<i.tick&&o.tick+o.len>i.tick&&(first.has(o.id)||first.has(i.id))){o.len=Math.max(1,i.tick-o.tick-(kind()==='vocals'?1:0));if(kind()==='tab')delete o.sus}
  if(b&&b[0].tick===i.tick)b.push(i);else last.set(k,[i])}put(list)}
function edit(f){keep();const before=JSON.stringify(items);f();tidy();if(JSON.stringify(items)===before)undo[part].pop();show()}
const moved=(i,t)=>{if(i.tick===t)return;i.tick=t;delete i.t;delete i.sus;if(i.len)i.len=Math.round(i.len)};
function shift(i,d){const r=i.row+d;if(r<0||r>=rows())return;if(kind()==='tab'){const p=pitch(i),n=P_().tuning.length,f=p-P_().tuning[n-1-r];if(f<0||f>24)return say('That pitch can\'t be played on that string. Type another fret first.',1);if(items.some(j=>j!==i&&j.row===r&&Math.abs(j.tick-i.tick)<12))return say('There is already a note on that string.',1);i.f=f;i.row=r;i.tech&=~(SL|LINK);delete i.slide}else i.row=r}
function add(tick,row,f){const n={id:nid++,tick:Math.max(0,tick),len:0,row};const near=items.filter(i=>i.tick<=tick);if(kind()==='drums')n.vel=100;if(kind()==='lanes')n.len=60;if(kind()==='vocals'){n.len=Math.max(60,Math.min(480,step()));n.text='la'}
 if(kind()==='tab'){const p=near.filter(i=>i.row===row).pop();n.f=f??(p?p.f:0);n.tech=0}sel=new Set([n.id]);edit(()=>items.push(n));beep(n,0)}
// with the keyboard: a note at the playhead, on the marked row. It isn't selected, so the arrows go on to the next spot
const here=()=>S0(now()),under=()=>items.find(i=>i.row===crow&&Math.abs(i.tick-here())<12);
function key(row=crow,f){const t=here();crow=row;const old=under();if(old&&f==null)return beep(old,0);if(old)edit(()=>old.f=f);else{add(t,row,f);fresh=[...sel][0]}if(old){fresh=old.id;beep(old,0)}sel=new Set();if(!playing)cursor=S(t);show()}
// the measure the playhead is in: [first tick, tick after it]
function measure(t=here()){const b=song.beats.filter(q=>q.bar);let i=b.length-1;while(i&&b[i].t>t)i--;return[b[i].t,b[i+1]?.t??song.end]}
const within=(i,[a,z])=>i.tick>=a-10&&i.tick<z-10;
function unselect(){sel=new Set();whole=null;show()}
function remove(){sel.size||under()?del():say('There is no note at the blue box. Select one first.')}
// a measure selected as a whole is also copied and pasted as a whole, rests included
// (one line of it, or all; vocals are a single line whatever the pitch)
// again: the next measure that has notes there
function selectMeasure(all){const row=all||kind()==='vocals'?null:crow,on=i=>row===null||i.row===row,w=stretch(picked());let m=measure();
 if(whole&&w===whole.m&&whole.row===row&&m[0]===w[0]){const n=items.filter(i=>on(i)&&i.tick>=m[1]-10).sort((a,b)=>a.tick-b.tick)[0];if(!n)return say('No more notes after this measure'+(row===null?'.':' on this line.'));m=measure(n.tick+10)}
 const L=items.filter(i=>within(i,m)&&on(i));if(!L.length)return say(row===null||!items.some(i=>within(i,m))?'This measure has no notes.':'No notes on this line in this measure. Shift W selects all lines.');stop();sel=new Set(L.map(i=>i.id));whole={sel,n:sel.size,m,row};cursor=S(m[0]);seen();show()}
const stretch=s=>whole&&whole.sel===sel&&whole.n===s.length&&s.every(i=>within(i,whole.m)&&(whole.row===null||i.row===whole.row))?whole.m:loop?[S0(loop[0]),S0(loop[1])]:null;
function clearMeasure(){const m=measure();if(!items.some(i=>within(i,m)))return say('This measure has no notes.');edit(()=>items=items.filter(i=>!within(i,m)))}
// the marked line of the measure is emptied first (vocals are a single line whatever the pitch)
function fill(quarter){const m=measure(),k=kind(),one=under()||items.filter(i=>i.row===crow&&i.tick<=here()+12).pop()||items.find(i=>i.row===crow),gap=quarter===true?song.ppq:song.ppq/2;sel=new Set();
 edit(()=>{items=items.filter(i=>!within(i,m)||(k!=='vocals'&&i.row!==crow));for(let t=m[0];t<m[1]-10;t+=gap){const n={id:nid++,tick:t,len:0,row:crow};if(k==='drums')n.vel=100;if(k==='lanes')n.len=60;if(k==='vocals'){n.len=gap-1;n.text='la'}if(k==='tab'){n.f=one?one.f:0;n.tech=0}items.push(n);sel.add(n.id)}});sel=new Set();show()}
// from note to note
function choice(d){stop();const L=[...items].sort((a,b)=>Math.round(a.tick)-Math.round(b.tick)||a.row-b.row),c=here();let i;if(sel.size){const p=L.filter(q=>sel.has(q.id));i=L.indexOf(d>0?p[p.length-1]:p[0])+d}else if(under())i=L.indexOf(under());else if(d>0)i=L.findIndex(q=>q.tick>c-12);else{i=L.length-1;while(i>=0&&L[i].tick>c+12)i--}
 const n=L[i];if(!n||i<0)return say(d>0?'No more notes after this.':'No more notes before this.');sel=new Set([n.id]);crow=n.row;cursor=S(n.tick);seen();show();beep(n,0)}
function jump(d){if(playing)return;const[a,z]=measure();cursor=d>0?S(z):here()>a+12?S(a):S(measure(Math.max(0,a-20))[0]);cursor=Math.min(cursor,song.length);sel=new Set();seen();show()}
function openHelp(){const b=$('helpbox');b.showModal();b.scrollTop=0}
function walk(d){if(playing)return;cursor=Math.max(0,S(snapTo(tickAt(cursor)+d*Math.max(step(),60))));seen()}
function seen(){const px=x(cursor);if(px<LEFT+20||px>c.clientWidth-40)view=Math.max(-.2,cursor-(c.clientWidth-LEFT)*.3/zoom)}
function tech(flag){const s=picked();if(!s.length||kind()!=='tab')return;const on=!s.every(i=>i.tech&flag);edit(()=>{for(const i of s){if(flag===SL){const nx=items.filter(j=>j.row===i.row&&j.tick>i.tick+1).sort((a,b)=>a.tick-b.tick)[0];if(on){if(!nx||nx.f===i.f||nx.tick-i.tick>song.ppq*4){say('A slide needs a next note on the same string, with another fret.',1);continue}i.tech|=SL;i.slide=nx.f;nx.tech|=LINK;i.len=nx.tick-i.tick;delete i.sus}else{i.tech&=~SL;delete i.slide;if(nx)nx.tech&=~LINK}continue}
 if(on){if(flag===H)i.tech&=~P;if(flag===P)i.tech&=~H;i.tech|=flag;if(flag===B)i.bend=1}else{i.tech&=~flag;if(flag===B)delete i.bend}}})}
function loud(v){const s=picked().filter(i=>PADS[i.row][0]!=='pedal');if(kind()==='drums'&&s.length){const on=!s.every(i=>i.vel===v);edit(()=>s.forEach(i=>i.vel=on?v:100))}}
const del=()=>{const u=!sel.size&&under();if(sel.size||u)edit(()=>items=items.filter(i=>!sel.has(i.id)&&i!==u))};
function copy(){const s=picked();if(s.length){const w=stretch(s),line=whole&&w===whole.m?whole.row:null,from=w?w[0]:Math.min(...s.map(i=>i.tick));clip={kind:kind()+rows(),span:w?w[1]-w[0]:0,row:line,items:clone(s).map(i=>{i.tick=Math.round(i.tick-from);delete i.t;delete i.sus;return i})};say(`Copied ${s.length} note${s.length>1?'s':''}`)}}
const S0=s=>snapTo(tickAt(s));
function paste(){if(!clip)return;if(clip.kind!==kind()+rows())return say('Notes can only be pasted into the same kind of part.',1);const at=S0(now());sel=new Set();edit(()=>{if(clip.span)items=items.filter(i=>i.tick<at-10||i.tick>=at+clip.span-10||(clip.row!==null&&i.row!==clip.row));for(const i of clone(clip.items)){i.id=nid++;i.tick+=at;if(i.tick>=0){items.push(i);sel.add(i.id)}}})}
function back(from,to){if(!from[part]?.length)return;(to[part]??=[]).push(clone(items));put(from[part].pop())}

// ---------- sound
let ac,gains={},buf={},peaks={},src=[],tracks=[],t0=0,s0=0,playing=false,away=0,timer,next=0,rate=1,loadNo=0;
function audio(){if(ac)return;ac=Studio.audio();gains.chart=ac.createGain();gains.chart.connect(ac.destination);gains.noise=Studio.noise()}
// every track of the song has its own volume, mute and solo; volumes stay when you open another song
const mix={chart:{vol:.5}},NAMES={...Studio.NAMES,chart:'Chart notes'};
const heard=k=>!mix[k].mute&&(k==='chart'||mix[k].solo||!song.tracks.some(t=>mix[t].solo));
function levels(){for(const k of['chart',...song.tracks]){if(ac&&!gains[k]){gains[k]=ac.createGain();gains[k].connect(ac.destination)}if(ac)gains[k].gain.setTargetAtTime(heard(k)?mix[k].vol**2:0,ac.currentTime,.01)}
 for(const b of $('mix').querySelectorAll('.track')){const k=b.dataset.k,m=b.children[0],o=b.querySelector('.solo');b.classList.toggle('off',!heard(k));m.setAttribute('aria-pressed',!!mix[k].mute);if(o){o.classList.toggle('on',!!mix[k].solo);o.setAttribute('aria-pressed',!!mix[k].solo)}}const a=$('hearall');if(a)a.disabled=[...song.tracks,'chart'].every(heard)}
function mixer(){const bar=$('mix');bar.replaceChildren();const btn=(q,tip,f)=>{const b=document.createElement('button');b.textContent=q;b.title=tip;b.setAttribute('aria-label',tip);b.onclick=()=>{f();b.blur();levels()};return b};
 for(const k of[...song.tracks,'chart']){const m=mix[k]??={vol:.8};if(k!=='chart')m.mute=m.solo=false;const name=NAMES[k]||(k==='song'?(song.tracks.length>1?'Everything else':'Song'):k),s=document.createElement('span');s.className='track';s.dataset.k=k;s.append(btn(name,'Mute '+name,()=>m.mute=!m.mute));if(k!=='chart'&&song.tracks.length>1){const o=btn('S','Hear only '+name,()=>{m.solo=!m.solo;if(m.solo)m.mute=false});o.className='solo';s.append(o)}
  const v=document.createElement('input');v.type='range';v.min=0;v.max=1;v.step=.01;v.value=m.vol;v.setAttribute('aria-label','Volume of '+name);v.oninput=()=>{m.vol=+v.value;levels()};s.append(v);bar.append(s)}
 const a=btn('Hear all','Hear all the tracks again',()=>{for(const k of[...song.tracks,'chart'])mix[k].mute=mix[k].solo=false});a.id='e-hearall';bar.append(a);levels()}
async function sounds(){const n=++loadNo,was=playing;stop();rate=+$('speed').value;buf={};peaks={};busy=1;hint();audio();levels();const name=song.name,bad=[];
 await Promise.all(song.tracks.map(async k=>{try{const b=await Studio.sound(name,k,rate);if(n===loadNo){buf[k]=b;if(P_().track===k)wave()}}catch(e){bad.push(e.message)}}));
 if(n!==loadNo)return;if(bad.length)say('Some sound could not be opened. '+bad[0],1);busy=0;hint();if(was)play()}
// how fast it goes around here, evened out over a few beats: recorded bands aren't steady
let shownBpm={};
function bpm(s){const a=Math.max(0,s-2),b=Math.max(0,s)+2;return (tickAt(b)-tickAt(a))/song.ppq*60/(b-a)*rate}
function slower(d){const o=$('speed').options,i=Math.max(0,Math.min(o.length-1,$('speed').selectedIndex+d));if(!song||i===$('speed').selectedIndex)return;$('speed').selectedIndex=i;Studio.rate=$('speed').value;sounds()}
// the sound behind the notes: the track of the part on screen
function wave(){const w=buf[P_().track];peaks={};if(!w)return;if(!w.peaks){const d=w.getChannelData(0),k=w.sampleRate/200/rate,v=new Float32Array(Math.ceil(d.length/k));let top=.01;for(let i=0;i<v.length;i++){let m=0;for(let j=Math.floor(i*k);j<Math.min(d.length,(i+1)*k);j+=2)m=Math.max(m,Math.abs(d[j]));v[i]=m;top=Math.max(top,m)}w.peaks=v.map(z=>z/top)}peaks={v:w.peaks}}
const now=()=>playing?Math.max(s0,s0+(ac.currentTime-t0-(ac.outputLatency||0))*rate):cursor;
function play(from=cursor){if(!song||busy)return;if(!playing)away=0;audio();ac.resume();stopSrc();if(loop&&(from<loop[0]||from>=loop[1]-.02))from=loop[0];if(from>=song.length)from=0;t0=ac.currentTime+.08;s0=from;for(const k in buf){const n=ac.createBufferSource();n.buffer=buf[k];n.connect(gains[k]);n.start(t0,from/rate);tracks.push(n)}next=from-1e-4;playing=true;$('playing').textContent='■ Stop';clearInterval(timer);timer=setInterval(tick,25);tick()}
function stopSrc(){[...src,...tracks].forEach(n=>{try{n.stop()}catch{}});src=[];tracks=[]}
function stop(){if(!playing)return;cursor=now();playing=false;clearInterval(timer);stopSrc();$('playing').textContent='▶ Play'}
function tick(){const s=s0+(ac.currentTime-t0)*rate,to=Math.min(s+.12*rate,loop?loop[1]:1e9);for(const i of items){const q=i.t??S(i.tick);if(q>next&&q<=to)beep(i,t0+(q-s0)/rate)}next=Math.max(next,to);if(loop&&s>=loop[1])play(loop[0]);else if(s>song.length)stop()}
function beep(i,at){audio();ac.resume();at=Math.max(at||0,ac.currentTime);const o=ac.createGain();o.connect(gains.chart);src.length>400&&(src=src.slice(-200));
 const osc=(f,e,l,v,type)=>{const n=ac.createOscillator();n.type=type||'sine';n.frequency.setValueAtTime(f,at);if(e)n.frequency.exponentialRampToValueAtTime(e,at+l);o.gain.setValueAtTime(v,at);o.gain.exponentialRampToValueAtTime(.001,at+l);n.connect(o);n.start(at);n.stop(at+l);src.push(n)},
 noise=(f,l,v,type)=>{const n=ac.createBufferSource(),q=ac.createBiquadFilter();n.buffer=gains.noise;q.type=type||'highpass';q.frequency.value=f;o.gain.setValueAtTime(v,at);o.gain.exponentialRampToValueAtTime(.001,at+l);n.connect(q);q.connect(o);n.start(at,Math.random()*.4,l);src.push(n)};
 if(kind()==='drums'){const p=PADS[i.row][0],v=i.vel<40?.3:i.vel>110?1.2:.8;({kick:()=>osc(150,45,.16,v),snare:()=>noise(1500,.13,v*.8,'bandpass'),hat:()=>noise(8000,.05,v*.6),openhat:()=>noise(7000,.25,v*.5),pedal:()=>noise(5000,.04,v*.4),ride:()=>noise(6000,.35,v*.35),lcrash:()=>noise(3500,.6,v*.5),rcrash:()=>noise(3000,.6,v*.5),tom1:()=>osc(260,170,.2,v),tom2:()=>osc(190,120,.22,v),tom3:()=>osc(130,80,.26,v)})[p]()}
 else if(kind()==='lanes')osc([880,740,620,520,440][i.row],0,.08,.4,'triangle');else osc(440*2**((pitch(i)-69)/12),0,Math.max(.18,Math.min(2,(S(i.tick+i.len)-S(i.tick))/rate)),.5,'triangle')}

// ---------- drawing
function draw(){requestAnimationFrame(draw);if(!song||Studio.mode!=='edit')return;const d=devicePixelRatio,W=c.clientWidth,HH=c.clientHeight;if(c.width!==W*d||c.height!==HH*d){c.width=W*d;c.height=HH*d}g.setTransform(d,0,0,d,0,0);
 const t=now();if(playing&&!drag){const px=x(t),out=px>W*.7||px<LEFT;if(!out)away=0;if(out&&!away)view=Math.max(-.2,t-(W-LEFT)*.2/zoom)}$('follow').hidden=!(playing&&away);$('pos').textContent=`${Math.floor(t/60)}:${(t%60).toFixed(1).padStart(4,'0')}`;{const b=bpm(t);if(rate!==shownBpm.rate||Math.abs(b-shownBpm.b)>.7){shownBpm={rate,b:Math.round(b)};$('bpm').textContent=shownBpm.b+' BPM'}}
 g.fillStyle='#15171c';g.fillRect(0,0,W,HH);const a=sx(LEFT),z=sx(W),R=rh(),bottom=y(high+1);
 if(loop){g.fillStyle='#4aa8ff1c';g.fillRect(x(loop[0]),0,(loop[1]-loop[0])*zoom,HH)}
 if(peaks.v){g.fillStyle='#59657d66';const mid=(TOP+bottom)/2,h=(bottom-TOP)*.46;for(let px=LEFT;px<W;px++){const i=Math.floor(sx(px)*200),j=Math.max(i+1,Math.floor(sx(px+1)*200));let m=0;for(let k=Math.max(0,i);k<j&&k<peaks.v.length;k++)m=Math.max(m,peaks.v[k]);if(m)g.fillRect(px,mid-m*h,1,2*m*h)}}
 g.font='12px -apple-system,system-ui';g.textBaseline='middle';
 for(let r=low;r<=high+1;r++){const yy=y(r);if(kind()==='tab'){if(r<=high){g.fillStyle=STRINGS[(P_().tuning.length-1-r)%6]+'77';g.fillRect(LEFT,yy+R/2,W,1.5)}}else{if(kind()==='vocals'&&r<=high&&[1,3,6,8,10].includes((84-r)%12)){g.fillStyle='#0004';g.fillRect(LEFT,yy,W,R)}g.fillStyle='#2d323c';g.fillRect(LEFT,yy,W,1)}}
 if(!playing){const[m0,m1]=measure();g.fillStyle='#4aa8ff30';g.fillRect(x(S(m0)),0,(S(m1)-S(m0))*zoom,TOP)}let lastBar=-99;for(const b of song.beats){if(b.s<a-1||b.s>z)continue;const px=Math.round(x(b.s));if(!b.bar&&zoom<45)continue;g.fillStyle=b.bar?'#677086':'#363c48';g.fillRect(px,b.bar?0:TOP,1,bottom-(b.bar?0:TOP));if(b.bar&&px-lastBar>34){g.fillStyle='#979eae';g.fillText(b.bar,px+5,TOP/2);lastBar=px}
  const q=step();if(q>1&&q<480&&zoom>=110){g.fillStyle='#282d36';for(let k=q;k<song.ppq;k+=q)g.fillRect(Math.round(x(S(b.t+k))),TOP,1,bottom-TOP)}}
 for(const i of items){const s0=i.t??S(i.tick),s1=i.len?S(i.tick+i.len):s0;if(s1<a-.3||s0>z+.3)continue;const px=x(s0),yy=y(i.row),on=sel.has(i.id),w=(s1-s0)*zoom;g.globalAlpha=1;
  if(kind()==='drums'){const col=PADS[i.row][2],h=i.vel<40?.4:i.vel>110?.9:.68;g.fillStyle=col;g.beginPath();if(i.row<5){const r=R*h/2;g.moveTo(px,yy+R/2-r);g.lineTo(px+r*.8,yy+R/2);g.lineTo(px,yy+R/2+r);g.lineTo(px-r*.8,yy+R/2)}else g.roundRect(px-5,yy+R/2-R*h/2,10,R*h,3);g.closePath();g.fill();if(on){g.strokeStyle='#fff';g.lineWidth=2;g.stroke()}}
  else if(kind()==='tab'){const col=STRINGS[(P_().tuning.length-1-i.row)%6],m=yy+R/2;if(w>2){g.fillStyle=col+'88';g.fillRect(px,m-4,w,8)}const txt=i.tech&X?'X':String(i.f),bw=Math.max(20,g.measureText(txt).width+10);g.fillStyle=col;g.beginPath();g.roundRect(px-bw/2,m-11,bw,22,5);g.fill();if(on){g.strokeStyle='#fff';g.lineWidth=2.5;g.stroke()}g.fillStyle='#111';g.font='600 13px -apple-system,system-ui';g.textAlign='center';g.fillText(txt,px,m+.5);g.font='11px -apple-system,system-ui';g.fillStyle='#fff';const q=[i.tech&H&&'H',i.tech&P&&'P',i.tech&SL&&'slide',i.tech&B&&'bend',i.tech&M&&'PM'].filter(Boolean).join(' ');if(q)g.fillText(q,px,m-18);g.textAlign='left';g.font='12px -apple-system,system-ui'}
  else if(kind()==='lanes'){const col=COLORS[i.row][1];g.fillStyle=col+'88';if(w>10)g.fillRect(px,yy+R/2-4,w,8);g.fillStyle=col;g.beginPath();g.roundRect(px-5,yy+R*.18,10,R*.64,3);g.fill();if(on){g.strokeStyle='#fff';g.lineWidth=2;g.stroke()}}
  else{g.fillStyle=on?'#8fd0ff':'#4a90d9';g.beginPath();g.roundRect(px,yy+2,Math.max(4,w),R-4,4);g.fill();if(on){g.strokeStyle='#fff';g.lineWidth=2;g.stroke()}g.fillStyle='#fff';if(i.text!=='+')g.fillText(i.text,px+1,yy-7)}}
 if(drag?.box){g.strokeStyle='#fff';g.fillStyle='#ffffff18';g.lineWidth=1;const bx=x(drag.s),b=[Math.min(bx,drag.x),Math.min(drag.y0,drag.y),Math.abs(bx-drag.x),Math.abs(drag.y0-drag.y)];g.fillRect(...b);g.strokeRect(...b)}
 if(!sel.size){const u=kind()==='tab'?13:8,q=Math.min(R*.8,34);g.strokeStyle='#4aa8ff';g.lineWidth=2;g.strokeRect(x(S(here()))-u,y(crow)+R/2-q/2,2*u,q);g.fillStyle='#4aa8ff14';g.fillRect(LEFT,y(crow),W,R)}
 g.fillStyle='#fff';g.fillRect(x(t),0,1.5,HH);g.fillStyle='#1d2027';g.fillRect(0,0,LEFT,HH);g.fillStyle='#979eae';for(let r=low;r<=high;r++){const l=kind()==='drums'?PADS[r][1]:kind()==='lanes'?COLORS[r][0]:kind()==='tab'?NOTE[P_().tuning[P_().tuning.length-1-r]%12]+' string':NOTE[(84-r)%12]+(Math.floor((84-r)/12)-1);g.fillStyle=r===crow&&!sel.size?'#fff':'#979eae';if(R>=11||r%2===0)g.fillText(l,10,y(r)+R/2);const n=kind()==='drums'?Object.keys(KEYPAD).find(q=>KEYPAD[q]===PADS[r][0]):kind()==='lanes'?5-r:'';if(n!==''){g.fillStyle='#4aa8ff';g.fillText(n,LEFT-14,y(r)+R/2)}}g.fillStyle='#979eae';g.fillText('Bar',10,TOP/2)}

// ---------- mouse
const hit=(px,py)=>{for(let k=items.length-1;k>=0;k--){const i=items[k],yy=y(i.row);if(py<yy||py>yy+rh())continue;const a=x(i.t??S(i.tick)),b=i.len?x(S(i.tick+i.len)):a;const l=kind()==='vocals'?0:10;if(px>=a-l&&px<=Math.max(b,a+(l||4)))return{i,end:kind()!=='drums'&&px>Math.max(b-7,a+(l||4)/2)&&i.len>0}}};
const at=e=>{const r=c.getBoundingClientRect();return[e.clientX-r.left,e.clientY-r.top]};
c.onpointerdown=e=>{if(!song||e.button)return;document.activeElement?.blur();c.setPointerCapture(e.pointerId);const[px,py]=at(e);if(px<LEFT)return;if(py<TOP){drag={ruler:1,s:Math.max(0,sx(px)),x:px};return}const h=hit(px,py);
 if(h){if(e.shiftKey){sel.has(h.i.id)?sel.delete(h.i.id):sel.add(h.i.id);show();return}if(!sel.has(h.i.id))sel=new Set([h.i.id]);crow=h.i.row;if(!playing)cursor=S(h.i.tick);show();beep(h.i,0);drag={note:h.i,end:h.end,x:px,y:py,from:clone(items),grab:sx(px)-(h.i.t??S(h.i.tick)),row:h.i.row,moved:0}}else drag={box:1,s:sx(px),x0:px,y0:py,x:px,y:py,add:e.shiftKey?new Set(sel):new Set()}};
c.onpointermove=e=>{if(!song)return;const[px,py]=at(e);if(!drag){const h=px>=LEFT&&py>=TOP&&hit(px,py);c.style.cursor=h?(h.end?'ew-resize':'grab'):'default';return}
 if(drag.ruler){if(Math.abs(px-drag.x)>6){const a=S(S0(Math.min(drag.s,sx(px)))),b=S(S0(Math.max(drag.s,sx(px))));drag.did=1;loop=b-a>.05?[a,b]:null}return}
 if(drag.box){drag.x=px;drag.y=py;const a=Math.min(drag.s,sx(px)),b=Math.max(drag.s,sx(px)),r1=rowAt(Math.min(py,drag.y0)),r2=rowAt(Math.max(py,drag.y0));if(Math.abs(px-drag.x0)+Math.abs(py-drag.y0)>5){drag.did=1;sel=new Set(drag.add);for(const i of items){const s=i.t??S(i.tick);if(s>=a&&s<=b&&i.row>=r1&&i.row<=r2)sel.add(i.id)}hint()}return}
 if(!drag.moved&&Math.abs(px-drag.x)+Math.abs(py-drag.y)<4)return;drag.moved=1;const was=new Map(drag.from.map(i=>[i.id,i]));
 if(drag.end){const o=was.get(drag.note.id),d=snapTo(tickAt(sx(px)))-Math.round(o.tick+o.len);for(const i of items){const w=was.get(i.id);if(sel.has(i.id)||(kind()==='tab'&&picked().some(p=>Math.abs(p.tick-i.tick)<1))){i.len=Math.max(kind()==='tab'?0:20,Math.round(w.len+d));delete i.sus}}}
 else{const o=was.get(drag.note.id),t=snapTo(tickAt(Math.max(0,sx(px)-drag.grab))),far=Math.abs(px-drag.x)>4,dr=rowAt(py)-drag.row;for(const i of items)if(sel.has(i.id)){const w=was.get(i.id);for(const k of Object.keys(i))delete i[k];Object.assign(i,clone(w));if(far)moved(i,Math.max(0,Math.round(w.tick+t-o.tick)));const n=Math.abs(dr);if(kind()==='tab'){for(let q=0;q<n;q++)shift(i,Math.sign(dr))}else i.row=Math.max(0,Math.min(rows()-1,w.row+dr))}}};
c.onpointerup=e=>{const d=drag;drag=null;if(!d)return;if(d.ruler){if(!d.did){loop=null;const s=Math.max(0,sx(d.x));playing?play(s):cursor=s}else if(loop){playing?play(loop[0]):cursor=loop[0]}}
 else if(d.box){if(!d.did&&!e.shiftKey){sel=new Set();if(d.y0<y(high+1)){crow=rowAt(d.y0);if(!playing)cursor=S(S0(Math.max(0,sx(d.x0))))}}show()}else if(d.moved){const n=clone(items);if(JSON.stringify(n)!==JSON.stringify(d.from)){items=d.from;keep();items=n;tidy();const i=items.find(j=>j.id===d.note.id);if(i&&i.row!==d.row)beep(i,0)}}};
c.onpointercancel=()=>{if(drag?.from)put(drag.from);drag=null};
c.ondblclick=e=>{if(!song)return;const[px,py]=at(e);if(px<LEFT||py<TOP||py>y(high+1))return;const h=hit(px,py);if(h){if(kind()==='vocals')word();return}add(S0(sx(px)),rowAt(py))};
c.oncontextmenu=e=>{e.preventDefault();if(!song)return;const h=hit(...at(e));if(h){if(!sel.has(h.i.id))sel=new Set([h.i.id]);del()}};
c.addEventListener('wheel',e=>{if(!song)return;e.preventDefault();if(e.metaKey||e.ctrlKey){const[px]=at(e),s=sx(px);setZoom(zoom*Math.exp(-e.deltaY*.004));view=s-(px-LEFT)/zoom}else view+=(Math.abs(e.deltaX)>Math.abs(e.deltaY)?e.deltaX:e.deltaY)/zoom;view=Math.max(-.2,Math.min(song.length,view));if(playing&&!(e.metaKey||e.ctrlKey))away=1},{passive:false});
function setZoom(z){zoom=Math.max(30,Math.min(700,z));$('zoom').value=zoom}

// ---------- keys
addEventListener('keydown',e=>{if(!song||Studio.mode!=='edit'||document.querySelector('dialog[open]'))return;const k=e.key.toLowerCase(),cmd=e.metaKey||e.ctrlKey,typing=e.target.tagName==='INPUT'&&e.target.type!=='range';
 if(cmd&&k==='s'){e.preventDefault();return save()}if(typing)return;
 if(cmd){const f={z:()=>e.shiftKey?back(redo,undo):back(undo,redo),a:()=>{sel=new Set(items.filter(i=>{const s=i.t??S(i.tick);return!loop||(s>=loop[0]-.01&&s<loop[1]-.01)}).map(i=>i.id));show()},c:copy,x:()=>{copy();del()},v:paste}[k];if(f){e.preventDefault();f()}return}
 if(k===' '){e.preventDefault();e.target.blur?.();playing?stop():play();return}
 if(e.altKey)return;const f={delete:del,backspace:del,escape:()=>{sel=new Set();loop=null;show()},enter:()=>kind()==='vocals'&&word(),arrowleft:()=>e.shiftKey?jump(-1):nudge(-1),arrowright:()=>e.shiftKey?jump(1):nudge(1),s:()=>choice(e.shiftKey?-1:1),q:unselect,d:()=>key(),f:remove,w:()=>selectMeasure(e.shiftKey),e:()=>fill(e.shiftKey),r:clearMeasure,'?':()=>openHelp(),arrowup:()=>updown(-1),arrowdown:()=>updown(1),n:()=>key(),',':()=>slower(1),'<':()=>slower(1),'.':()=>slower(-1),'>':()=>slower(-1),'[':()=>snapStep(-1),']':()=>snapStep(1),h:()=>tech(H),p:()=>tech(P),l:()=>tech(SL),b:()=>tech(B),m:()=>tech(M),x:()=>tech(X),g:()=>loud(1),c:()=>loud(127)}[k];
 if(f){e.preventDefault();f();if(k.startsWith('arrow')&&!e.shiftKey&&sel.size===1)beep(picked()[0],0);return}
 if(kind()==='drums'&&KEYPAD[k])return key(PADS.findIndex(p=>p[0]===KEYPAD[k]));if(kind()==='lanes'&&/^[1-5]$/.test(k))return key(5-k);
 if(/^\d$/.test(k)&&kind()==='tab'&&!sel.size){const on=under(),more=on&&on.id===fresh&&e.timeStamp-typedAt<900;typed=(more?typed:'')+k;if(+typed>24)typed=k;typedAt=e.timeStamp;return key(crow,+typed)}
 if(/^\d$/.test(k)&&kind()==='tab'&&sel.size){typed=(e.timeStamp-typedAt<900?typed:'')+k;if(+typed>24)typed=k;typedAt=e.timeStamp;fret(+typed)}});
function updown(d){if(sel.size)return edit(()=>picked().forEach(i=>shift(i,d)));crow=Math.max(low,Math.min(high,crow+d))}
function snapStep(d){const s=$('snap');s.selectedIndex=Math.max(0,Math.min(s.options.length-1,s.selectedIndex+d));s.onchange({target:s});say('Snap: '+s.selectedOptions[0].text)}
const fret=f=>{edit(()=>picked().forEach(i=>i.f=f));picked().length&&beep(picked()[0],0)};
function nudge(d){const s=picked();if(!s.length)return walk(d);const q=step();edit(()=>s.forEach(i=>{const t=Math.round(i.tick)+d*(q===1?10:q);if(t>=0)moved(i,t)}))}
function word(){if(!sel.size&&under()){sel=new Set([under().id]);show()}const i=picked()[0];if(i)setTimeout(()=>{$('word')?.focus();$('word')?.select()},0)}

// ---------- the rest of the page
function show(){hint();const d=dirty();$('save').className=d.length?'dirty':'';$('save').disabled=!d.length;$('undo').disabled=!undo[part]?.length;$('redo').disabled=!redo[part]?.length;for(const b of $('parts').children)b.textContent=song.parts[b.dataset.k].title+(d.includes(b.dataset.k)?' •':'')}
function hint(){const t=$('tools');if(!song)return;const s=picked();t.replaceChildren();const text=q=>{const n=document.createElement('span');n.id='e-hint';n.textContent=q;t.append(n)},btn=(q,f,on)=>{const b=document.createElement('button'),[,name,k]=q.match(/^(.*?)(?: \((.)\))?$/);b.textContent=name;if(k){const d=document.createElement('kbd');d.textContent=k;b.append(d)}b.className=on?'on':'';b.onclick=()=>{f();b.blur()};t.append(b)};
 if(busy)return text('Getting the sound ready…');if(!s.length)return text(({drums:'Press 1 to 0 to add that drum at the playhead, or D on the marked row.',lanes:'Press 1 to 5 to add that color at the playhead, or D on the marked row.',tab:'Type a fret number to add a note at the playhead, on the marked string.',vocals:'Press D to add a note at the playhead, on the marked pitch.'})[kind()]+' Arrows move the mark. Drag along the bar numbers to loop a stretch.'+(song.tracks.length>1?'':' This song is one recording, without separate tracks.'));
 text(s.length>1?`${s.length} notes`:kind()==='drums'?PADS[s[0].row][1]:kind()==='lanes'?COLORS[s[0].row][0]:`${NOTE[pitch(s[0])%12]}${Math.floor(pitch(s[0])/12)-1}`);const all=f=>s.every(i=>i.tech&f);
 if(kind()==='tab'){const l=document.createElement('label');l.textContent='Fret ';const n=document.createElement('input');n.style.width='56px';n.inputMode='numeric';n.value=s.every(i=>i.f===s[0].f)?s[0].f:'';n.setAttribute('aria-label','Fret');n.onkeydown=e=>{if(e.key==='Enter')n.blur()};n.onchange=()=>{const v=+n.value;if(n.value!==''&&Number.isInteger(v)&&v>=0&&v<=24)fret(v);else hint()};l.append(n);t.append(l);
  btn('Hammer-on (H)',()=>tech(H),all(H));btn('Pull-off (P)',()=>tech(P),all(P));btn('Slide (L)',()=>tech(SL),all(SL));btn('Bend (B)',()=>tech(B),all(B));if(all(B)){const q=document.createElement('select');q.setAttribute('aria-label','How far to bend');for(const[v,n]of[[.5,'half step'],[1,'1 step'],[1.5,'1½ steps'],[2,'2 steps']])q.add(new Option(n,v,false,(s[0].bend||1)===v));q.onchange=()=>{edit(()=>picked().forEach(i=>i.bend=+q.value));q.blur()};t.append(q)}btn('Palm mute (M)',()=>tech(M),all(M));btn('Dead note (X)',()=>tech(X),all(X))}
 if(kind()==='drums'){btn('Ghost (G)',()=>loud(1),s.every(i=>i.vel<40));btn('Accent (C)',()=>loud(127),s.every(i=>i.vel>110))}
 if(kind()==='vocals'&&s.length===1){const l=document.createElement('label');l.textContent='Word ';const n=document.createElement('input');n.id='e-word';n.value=s[0].text;const id=s[0].id;n.onkeydown=e=>{if(e.key==='Enter')n.blur()};n.onchange=()=>{const i=items.find(j=>j.id===id);if(i&&n.value.trim()&&n.value!==i.text)edit(()=>i.text=n.value.trim())};l.append(n);t.append(l)}}
function use(j,same){const name=song?.name;song=j;Studio.stamps[j.name]=j.stamp;let s=0;T=j.tempos.map(([tick,us],i,a)=>{if(i)s+=(tick-a[i-1][0])*a[i-1][1]/1e6/j.ppq;return{tick,us,sec:s}});undo={};redo={};saved={};let end=0;for(const k in j.parts){const p=j.parts[k];p.live=open(p);for(const i of p.live)end=Math.max(end,i.tick+i.len);saved[k]=cur(k)}
 song.end=Math.max(end,T[T.length-1].tick)+song.ppq*16;song.length=S(song.end);song.beats=bars();if(!same||name!==j.name){cursor=0;view=-.2;loop=null}
 $('name').textContent=j.name;$('empty').hidden=true;$('parts').replaceChildren(...Object.keys(j.parts).map(k=>{const b=document.createElement('button');b.dataset.k=k;b.onclick=()=>{b.blur();choose(k)};return b}));
 const o=$('old');o.replaceChildren(new Option('Earlier copies',''),...[...j.backups].reverse().map((b,i,a)=>new Option((i===a.length-1?'Original, before ':'Before ')+b.replaceAll('.',':'),b)));o.disabled=!j.backups.length;const fresh=!same||name!==j.name;if(fresh){buf={};mixer()}choose(j.parts[part]?part:Object.keys(j.parts)[0],same);if(fresh)sounds()}
function choose(k,quiet){const was=part;part=k;items=song.parts[k].live;sel=new Set();fit();if(!quiet||was!==k)crow=kind()==='drums'?7:kind()==='tab'?rows()-1:kind()==='lanes'?4:Math.round((low+high)/2);for(const b of $('parts').children)b.className=b.dataset.k===k?'on':'';show();wave()}
async function pick(n){stop();const j=await api('/chart',{name:n});if(song?.name===n)use(j,1);else use(j)}
// a spot that came along from another mode: the nearest snap step, a third into the screen
function seek(s){stop();loop=null;sel=new Set();cursor=Math.max(0,S(snapTo(tickAt(s))));view=Math.max(-.2,cursor-(c.clientWidth-LEFT)*.3/zoom);show()}
async function enter(to,stay,other){$('speed').value=Studio.rate;if(!to)return;const same=song?.name===to.name;if(!same||Studio.stamps[song.name]!==song.stamp&&!dirty().length)await pick(to.name);else if(rate!==+Studio.rate)sounds();if(!stay||!same){if(other&&part!=='drums'&&song.parts.drums)choose('drums');seek(to.at)}}
let saving=0;async function save(){document.activeElement?.blur();const d=dirty();if(!d.length||saving)return;saving=1;$('save').disabled=true;const p={};for(const k of d)p[k]=out(song.parts[k],song.parts[k].live);const v=view,cu=now(),snap=JSON.stringify(p);try{const j=await api('/save',null,{name:song.name,stamp:song.stamp,parts:p});const later=dirty().some(k=>JSON.stringify(out(song.parts[k],song.parts[k].live))!==JSON.stringify(p[k]));
 if(later){song.stamp=Studio.stamps[j.name]=j.stamp;for(const k of d)saved[k]=JSON.stringify(p[k].map(i=>JSON.stringify(i)).sort());show()}else{const keepU=undo;use(j,1);view=v;if(!playing)cursor=cu;undo={}}say('Saved. Rescan songs in YARG to play it.');Studio.edited(song.name)}catch(e){say(e.message,1);show()}saving=0}
$('old').onchange=async e=>{const b=e.target.value;e.target.value='';e.target.blur();if(!b||!confirm('Bring back this copy? The song as it is now is kept as a copy too.'+(dirty().length?' Changes you haven\'t saved are lost.':'')))return;try{use(await api('/restore',null,{name:song.name,backup:b}),1);say('The earlier copy is back.')}catch(x){say(x.message,1)}};
$('follow').onclick=e=>{e.currentTarget.blur();away=0};$('play').onclick=e=>{e.currentTarget.blur();playing?stop():play()};for(const b of $('edit').querySelectorAll('[data-do]'))b.onclick=()=>{b.blur();if(song)({add:()=>key(),pick:()=>choice(1),none:unselect,del:remove,whole:()=>selectMeasure(),fill:()=>fill(),fill4:()=>fill(true),clear:clearMeasure,copy:()=>sel.size?copy():say('Select some notes first.'),paste:()=>clip?paste():say('Copy some notes first.')})[b.dataset.do]()};
$('undo').onclick=e=>{e.currentTarget.blur();back(undo,redo)};$('redo').onclick=e=>{e.currentTarget.blur();back(redo,undo)};$('save').onclick=save;$('help').onclick=()=>openHelp();$('speed').onchange=e=>{e.target.blur();Studio.rate=e.target.value;if(song)sounds()};$('snap').onchange=e=>{e.target.blur?.();try{localStorage.snap=e.target.value}catch{}};try{if(localStorage.snap)$('snap').value=localStorage.snap}catch{}$('zoom').oninput=e=>{const m=now();setZoom(+e.target.value);if(m>view&&m<sx(c.clientWidth))view=Math.max(-.2,m-3)};
$('save').disabled=$('undo').disabled=$('redo').disabled=$('old').disabled=true;draw();
return{enter,leave:stop,save,dirty:()=>dirty().length>0,spot:()=>song&&{name:song.name,at:now()},get name(){return song?.name}}})();
