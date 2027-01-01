// Practice: play a song on the kit. The music and the click stop where you want to play alone, and every take gets a grade.
const Practice=(()=>{const{el,keep,mmss,off,say,api,PADS}=Studio;
const $=q=>document.getElementById('p-'+q),c=$('c'),g=c.getContext('2d');
const ROW=Object.fromEntries(PADS.map((p,i)=>[p[0],i])),GROUP=Object.fromEntries(PADS.map(p=>[p[0],p[3]])),SEND={lcrash:'crash',rcrash:'crash',openhat:'hat'},NAMES=Studio.NAMES;
const ROLAND={35:'kick',36:'kick',37:'snare',38:'snare',40:'snare',42:'hat',22:'hat',44:'pedal',46:'openhat',26:'openhat',49:'lcrash',55:'lcrash',57:'rcrash',52:'rcrash',48:'tom1',50:'tom1',45:'tom2',47:'tom2',41:'tom3',43:'tom3',58:'tom3',39:'tom3',51:'ride',53:'ride',59:'ride'};
const KEYS={f:'snare',j:'hat',d:'kick',k:'ride',l:'lcrash',r:'tom1',t:'tom2',y:'tom3'},LEFT=112,TOP=30;
const median=a=>{const b=[...a].sort((x,y)=>x-y),n=b.length;return n?n%2?b[n>>1]:(b[n/2-1]+b[n/2])/2:0};
let song=null,rate=1,busy=0,result=null,stopped=null;
// ---------- the song
async function pick(name){stop(true);const n=++loadNo,same=song?.name===name;busy=1;buttons();$('hint').textContent='Opening…';let s;try{s=await api('/practice',{name})}catch(e){if(n===loadNo){busy=0;$('hint').textContent='';close(name,e.message)}return}
 if(n!==loadNo)return;song=s;Studio.stamps[name]=s.stamp;stopped=null;
 song.length=song.bars.at(-1);song.notes=song.notes.map(([s,p])=>({s,p,row:ROW[p]}));if(!same){result=null;from=0}from=Math.min(from,Math.max(0,song.bars.length-3));hits=[];$('from').max=song.bars.length-1;$('empty').hidden=true;$('result').hidden=true;$('last').hidden=!result;$('name').textContent=song.lesson?.title||name;
 const L=!!song.lesson,loose=(song.high-song.low)/song.bpm>.015;$('stops').hidden=L;$('clickbox').hidden=L;$('tempo').textContent='';$('tempo').title=loose?'The band itself speeds up and slows down in this song':'';mixer();plan();put();$('speed').value=Studio.rate;sounds()}
// a song without drums can be edited, but not practiced
function close(name,why){song=null;result=null;$('name').textContent=name;$('tempo').textContent='';$('result').hidden=true;$('last').hidden=true;$('empty').hidden=false;$('empty').firstChild.textContent=why;buttons()}
function put(){$('from').value=from+1;const f=x=>Math.round(x*rate*10)/10;$('tempo').textContent=song?f(song.bpm)+' BPM'+((song.high-song.low)/song.bpm>.015?` (not steady: ${f(song.low)} to ${f(song.high)})`:''):''}

// ---------- where the sound stops. spans: what the whole song looks like from the starting bar on
let from=0,spans=[],gaps=[];
function plan(){if(!song)return;const B=song.bars,n=B.length-1;gaps=[];spans=[];
 if(song.lesson){spans=song.lesson.spans.filter(s=>s.end>B[from]+.01).map(s=>s.start<B[from]-.01?{...s,start:B[from],bars:B.filter(b=>b>=B[from]-.01&&b<s.end-.01).length}:{...s});gaps=spans.filter(s=>s.kind==='alone').map(s=>({...s,how:song.hidden.some(h=>h[0]<=s.start+.01&&h[1]>=s.end-.01)?'hide':'move',music:0,click:0}));
  for(const h of song.hidden)if(!gaps.some(z=>z.how==='hide'&&z.start<h[1]-.01&&z.end>h[0]+.01)&&h[1]>B[from])gaps.push({start:Math.max(h[0],B[from]),end:h[1],how:'hide',thin:1,music:1,click:1});gaps.sort((a,b)=>a.start-b.start);return}
 const w=$('when').value,len=+$('long').value,what=$('what').value,cnt=new Array(n).fill(0);let k=0;for(const i of song.notes){while(k<n-1&&i.s>=B[k+1]-.005)k++;cnt[k]++}
 const ok=a=>a+len<n&&cnt.slice(a,a+len+1).every(q=>q>=3);let at=[];if(w==='fills')at=song.stops[len].filter(z=>z[0]>=from+1);else if(w!=='never')for(let a=from+4;a+len<n;){if(ok(a)){at.push([a,a+len]);a+=len+(w==='regular'?4:2+Math.floor(Math.random()*5))}else a++}
 const silent=what!=='music'||$('click').value==='off',music=what==='click',kind=!music&&silent?'alone':'thin';let p=from;
 for(const[a,z]of at){if(a>p)spans.push({kind:'click',start:B[p],end:B[a],bars:a-p});const s={kind,start:B[a],end:B[z],bars:z-a};spans.push(s);gaps.push({...s,how:$('notes').value,music,click:what==='music'});p=z}if(p<n)spans.push({kind:'click',start:B[p],end:B[n],bars:n-p})}
const gapAt=s=>gaps.find(z=>s>=z.start-.02&&s<z.end-.02);

// ---------- sound
let ac,bus={},buf={},src=[],playing=false,t0=0,s0=0,timer,loadNo=0,nextClick=0,wake=null;const mix=keep('mix')||{};
function audio(){if(ac)return;ac=Studio.audio();for(const k of['music','click','synth']){bus[k]=ac.createGain();bus[k].connect(ac.destination)}bus.noise=Studio.noise()}
const vol=k=>{const m=mix[k]??={vol:.8};return m.mute?0:m.vol**2};
function levels(){if(!ac||!song)return;for(const k of song.tracks){if(!bus['t_'+k]){bus['t_'+k]=ac.createGain();bus['t_'+k].connect(bus.music)}bus['t_'+k].gain.setTargetAtTime(vol(k),ac.currentTime,.01)}keep('mix',mix)}
function label(k){return song.lesson?{song:'Click',bass:'Bass and keys'}[k]||k:NAMES[k]||(k==='song'?(song.tracks.length>1?'Everything else':'Song'):k)}
function mixer(){const m=$('mix');m.replaceChildren();for(const k of song.tracks){const q=mix[k]??={vol:.8},b=el('button',{textContent:label(k),title:'Turn on or off'}),s=el('span',{className:'track'},b),v=el('input',{type:'range',min:0,max:1,step:.01});v.value=q.vol;v.setAttribute('aria-label','Volume of '+label(k));const f=()=>{s.classList.toggle('off',!!q.mute);b.setAttribute('aria-pressed',!q.mute);levels()};b.onclick=()=>{q.mute=!q.mute;b.blur();f()};v.oninput=()=>{q.vol=+v.value;f()};if(song.lesson&&k==='song')q.mute=false;s.append(v);m.append(s);f()}}
async function sounds(){const n=loadNo;busy=1;buttons();rate=+$('speed').value;put();buf={};audio();levels();$('hint').textContent='Loading the sound…';const bad=[],name=song.name;
 await Promise.all(song.tracks.map(async k=>{try{const b=await Studio.sound(name,k,rate);if(n===loadNo)buf[k]=b}catch(e){bad.push(e.message)}}));
 if(n!==loadNo)return;busy=0;buttons();$('hint').textContent='';if(bad.length)say('Some sound could not be opened. '+bad[0],1)}
const at=s=>t0+(s-s0)/rate,now=()=>playing?s0+(heardAt()-t0)*rate:song.bars[from];
// which moment of the sound comes out of the speakers right now, or came out at the time of a hit (performance clock, ms)
function heardAt(p=performance.now()){const o=ac.getOutputTimestamp?.();return o&&o.performanceTime>0?o.contextTime+(p-o.performanceTime)/1000:ac.currentTime-(ac.outputLatency||0)+(p-performance.now())/1000}
function tone(t,high,v){const o=ac.createOscillator(),q=ac.createGain();o.frequency.value=high?1760:1175;q.gain.setValueAtTime(v*(high?.8:.55),t);q.gain.exponentialRampToValueAtTime(.001,t+.035);o.connect(q);q.connect(bus.click);o.start(t);o.stop(t+.04);src.push(o)}
async function play(){if(!song||busy||playing)return;stopped=null;audio();await ac.resume();plan();hits=[];drift=[];used=new Set();result=null;$('result').hidden=true;const B=song.bars,i=song.beats.findIndex(b=>b[1]===from),beat=(song.beats[i+1]?.[0]??song.beats[i][0]+.5)-song.beats[i][0],len=b=>song.beats.filter(q=>q[1]===b).length,count=song.lesson&&!from?0:Math.max(len(from),len(from+1))||4;
 s0=B[from];t0=ac.currentTime+.25+count*beat/rate;for(let k=0;k<count;k++)tone(t0-(count-k)*beat/rate,k===0,$('clickvol').value**2);
 for(const k in buf){const n=ac.createBufferSource();n.buffer=buf[k];n.connect(bus['t_'+k]);n.start(t0,s0/rate);src.push(n)}
 const G=bus.music.gain;G.cancelScheduledValues(0);G.setValueAtTime(1,ac.currentTime);if(!song.lesson)for(const z of gaps)if(!z.music){const a=at(z.start)-.02,b=at(z.end)-.015;G.setValueAtTime(1,a-.01);G.linearRampToValueAtTime(0,a);G.setValueAtTime(0,b);G.linearRampToValueAtTime(1,b+.01)}
 nextClick=i;playing=true;buttons();timer=setInterval(tick,40);tick();try{wake=await navigator.wakeLock?.request('screen')}catch{}}
function tick(){const t=ac.currentTime;if(!song.lesson)for(;nextClick<song.beats.length&&at(song.beats[nextClick][0])<t+1.3;nextClick++){const[s,b,one]=song.beats[nextClick],z=gapAt(s),m=$('click').value;if(z&&!z.click)continue;const q=song.beats.findIndex(x=>x[1]===b);if(m==='off'||m==='1'&&!one||m==='24'&&(nextClick-q)%2===0)continue;if(at(s)>=t)tone(at(s),one,$('clickvol').value**2)}
 if(src.length>600)src=src.slice(-300);if(now()>song.length+.3)stop()}
function stop(quiet){if(!playing)return;const end=now();stopped=end<song.length-1?Math.max(end,song.bars[from]):null;playing=false;clearInterval(timer);for(const n of src)try{n.stop()}catch{}src=[];bus.music.gain.cancelScheduledValues(0);bus.music.gain.setValueAtTime(1,ac.currentTime);wake?.release?.();wake=null;buttons();$('cover').hidden=true;if(!quiet)grade(end)}
function buttons(){$('play').disabled=!song||!!busy;$('play').firstChild.textContent=playing?'■ Stop':'▶ Play';for(const i of['speed','from','when','long','what','notes','click'])$(i).disabled=playing||!!busy;$('long').disabled=$('what').disabled=$('notes').disabled=playing||$('when').value==='never'}
function drum(p,v){audio();const t=ac.currentTime,o=ac.createGain();o.connect(bus.synth);v=.3+v*.7;const osc=(f,e,l)=>{const n=ac.createOscillator();n.frequency.setValueAtTime(f,t);n.frequency.exponentialRampToValueAtTime(e,t+l);o.gain.setValueAtTime(v,t);o.gain.exponentialRampToValueAtTime(.001,t+l);n.connect(o);n.start(t);n.stop(t+l)},noise=(f,l,w)=>{const n=ac.createBufferSource(),q=ac.createBiquadFilter();n.buffer=bus.noise;q.type='highpass';q.frequency.value=f;o.gain.setValueAtTime(v*w,t);o.gain.exponentialRampToValueAtTime(.001,t+l);n.connect(q);q.connect(o);n.start(t,Math.random()*.4,l)};
 ({kick:()=>osc(150,45,.16),snare:()=>noise(1500,.13,.8),hat:()=>noise(8000,.05,.6),crash:()=>noise(3300,.6,.5),ride:()=>noise(6000,.35,.35),tom:()=>p==='tom1'?osc(260,170,.2):p==='tom2'?osc(190,120,.22):osc(130,80,.26),pedal:()=>noise(5000,.04,.4)})[GROUP[p]]()}

// ---------- hits
let hits=[],drift=[],used=new Set(),flash={},learn='',map=keep('pads')||{},delay=keep('delay');
function hit(p,v,when){flash[p]=performance.now();if($('synth').checked)drum(p,v);if(!playing||p==='pedal')return;const raw=s0+(heardAt(when)-t0)*rate,s=raw-(delay||0)/1000*rate,q=GROUP[p];if(s<s0-.25)return;for(let i=hits.length-1;i>=0&&i>hits.length-5;i--)if(GROUP[hits[i].p]===q&&(q!=='tom'||hits[i].p===p)&&Math.abs(hits[i].s-s)<.025*rate)return;
 const z=gapAt(s),h={s,p,v,row:ROW[p],gap:z},d=drift.length>2?median(drift.slice(-9)):0;let best=null;let a=0,b=song.notes.length;while(a<b){const m=(a+b)>>1;song.notes[m].s<s-d-.16*rate?a=m+1:b=m}
 for(;a<song.notes.length&&song.notes[a].s<s-d+.16*rate;a++){const n=song.notes[a];if(GROUP[n.p]===q&&!used.has(n)&&(!best||Math.abs(n.s-s+d)<Math.abs(best.s-s+d)))best=n}
 if(best){used.add(best);h.err=(s-best.s)/rate*1000;h.note=best;drift.push(s-best.s)}hits.push(h)}
// how far off you were when the sound came back: the hits around the end of the gap, compared with those before it
function landing(z){if(z.land!==undefined)return z.land;const beat=60/song.bpm,E=hits.filter(h=>h.err!=null),a=E.filter(h=>h.note.s>z.end-1.6*beat&&h.note.s<z.end+.1),b=E.filter(h=>h.note.s>z.start-8*beat&&h.note.s<z.start-.01);return z.land=a.length>1?median(a.map(h=>h.err))-(b.length>4?median(b.map(h=>h.err)):0):null}
function midi(e){const[a,n,v]=e.data;if((a&0xf0)!==0x90||!v)return;if(learn){map[n]=learn;keep('pads',map);say('Pad '+n+' is now '+PADS[ROW[learn]][1]);learn='';pads()}const p=map[n]||ROLAND[n];$('heard').textContent=`The last pad sent note ${n}: ${p?PADS[ROW[p]][1]:'not a drum yet. Click a drum above and hit it again'}.`;if(p)hit(p,v/127,e.timeStamp||performance.now());else if(!$('padbox').open&&Studio.mode==='practice')say(`This pad sends note ${n}, which isn't a drum yet. Open Pads to choose one.`)}
async function connect(){const k=$('kit');if(!navigator.requestMIDIAccess){k.textContent="This browser can't hear drums. Open this page in Chrome.";return}try{const m=await navigator.requestMIDIAccess(),f=()=>{const all=[...m.inputs.values()].filter(x=>x.state==='connected'),kit=all.filter(x=>/^td|drum|roland/i.test(x.name+' '+x.manufacturer)),i=kit.length?kit:all,n=[...new Set(i.map(x=>x.name))].slice(0,2).join(', ');for(const x of all)x.onmidimessage=i.includes(x)?midi:null;k.classList.toggle('ok',!!kit.length);k.textContent=kit.length?n:'No drum kit. Connect it with USB and turn it on.'+(n?` (Listening to ${n}.)`:'')};m.onstatechange=f;f()}catch{k.textContent='Chrome may not use MIDI here. Click the icon left of the address to allow it.'}}
function pads(){$('pads').replaceChildren(...PADS.map(p=>{const b=el('button',{textContent:p[1],className:learn===p[0]?'on':''});b.onclick=()=>{learn=learn===p[0]?'':p[0];pads()};return b}));$('delay').value=Math.round(delay||0)}

// ---------- the grade
async function grade(end){const last=Math.max(...hits.map(h=>h.s),0);if(hits.length<12)return say('Stopped. Play at least a few bars to get a grade.');const S=spans.filter(s=>s.start<end-.05),setup=song.lesson?'':[$('when'),$('long'),$('what')].slice(0,$('when').value==='never'?1:3).map(x=>x.selectedOptions[0].textContent).join(', ');$('hint').textContent='Grading…';
 try{const r=await api('/take',null,{name:song.name,rate,setup,spans:S,hits:hits.map(h=>[h.s,SEND[h.p]||h.p,h.v])});if(r.name!==song?.name)return;r.spans=S;if(delay==null){delay=Math.round(r.lag);keep('delay',delay);r.first=true}result=r;song.takes=r.takes;if(!playing)results()}catch(e){say(e.message,1)}finally{$('hint').textContent=''}}
function results(){const r=result,box=$('result');if(!r)return;box.hidden=false;$('last').hidden=true;
 let zero=null;if(!r.first&&Math.abs(r.lag)>10){zero=el('p',{className:'dim'},`All your hits together were ${off(r.lag)}. The grade leaves that out, because it's often the delay of the computer. `);const b=el('button',{textContent:'Use this as on time'});b.onclick=()=>{delay=Math.round((delay||0)+r.lag);keep('delay',delay);r.lag=0;zero.textContent='Saved.'};zero.append(b)}
 if(r.first)zero=el('p',{className:'dim',textContent:`This was your first take, so I measured the delay of the sound: ${Math.round(delay)} ms. From now on your hits are shown without it.`});
 const again=el('button',{textContent:'Play again'});again.onclick=play;const back=el('button',{textContent:'Back to the notes'});back.onclick=()=>{box.hidden=true;$('last').hidden=false};Takes.result(box,r,[again,back],zero);if(Studio.mode==='practice')again.focus()}

// ---------- drawing
let zoomS=150;
function size(k,q){const d=devicePixelRatio,W=k.clientWidth,H=k.clientHeight;if(k.width!==Math.round(W*d)||k.height!==Math.round(H*d)){k.width=Math.round(W*d);k.height=Math.round(H*d)}q.setTransform(d,0,0,d,0,0);return[W,H]}
function draw(){requestAnimationFrame(draw);if(!song||Studio.mode!=='practice')return;const[W,H]=size(c,g),s=now(),z=playing?gaps.find(q=>s>=q.start&&s<q.end):null,z2=z&&z.how!=='move'?z:null;$('cover').hidden=!(z2&&z2.how==='hide');
 const head=LEFT+Math.round((W-LEFT)*.28),rh=(H-TOP-6)/PADS.length;let zoom=zoomS/rate,view=s,px=head;
 if(z2){view=z2.start;px=LEFT+50;zoom=Math.min(zoom,(W-LEFT-90)/(z2.end-z2.start+60/song.bpm))}   // while you're alone the notes stand still: a moving line would be as good as a click
 const X=t=>px+(t-view)*zoom,a=view-(px-LEFT)/zoom-.1,b=view+(W-px)/zoom+.1;g.fillStyle='#15171c';g.fillRect(0,0,W,H);g.font='13px -apple-system,sans-serif';g.textBaseline='middle';
 for(const q of gaps){if(q.end<a||q.start>b)continue;const l=Math.max(LEFT,X(q.start)),w=X(q.end)-l;g.fillStyle=q.thin?'#ffffff0a':'#d9592626';g.fillRect(l,TOP,w,H-TOP);g.fillStyle=q.thin?'#ffffff14':'#d9592666';g.fillRect(l,0,w,TOP)}
 for(const[t,n,one]of song.beats){if(t<a||t>b)continue;const x=X(t);if(x<LEFT)continue;g.fillStyle=one?'#5b6785':'#262a33';g.fillRect(x,one?0:TOP,1,H);if(one){g.fillStyle='#979eae';g.textAlign='left';g.fillText(n+1,x+6,TOP/2)}}
 for(const q of gaps){if(q.end<a||q.start>b||q.thin)continue;const l=Math.max(LEFT,X(q.start));g.fillStyle='#ffd2bd';if(playing&&s>q.end+60/song.bpm*.6){const L=landing(q);if(L!=null){g.textAlign='right';g.font='600 14px -apple-system,sans-serif';g.fillText(off(L),X(q.end)-10,TOP/2);g.font='13px -apple-system,sans-serif';continue}}g.textAlign='left';if(X(q.end)-l>110)g.fillText('You alone',l+34,TOP/2)}
 PADS.forEach((p,i)=>{g.fillStyle='#262a33';g.fillRect(0,TOP+i*rh,W,1)});
 for(const i of song.notes){if(i.s<a||i.s>b)continue;const x=X(i.s),y=TOP+(i.row+.5)*rh;if(x<LEFT-8)continue;g.globalAlpha=!z2&&i.s<s-.02&&playing?.35:1;g.fillStyle=PADS[i.row][2];const r=Math.min(11,rh*.34);g.beginPath();if(i.row<5||i.row===10){g.moveTo(x,y-r);g.lineTo(x+r*.8,y);g.lineTo(x,y+r);g.lineTo(x-r*.8,y)}else g.roundRect(x-4.5,y-r,9,2*r,3);g.fill()}g.globalAlpha=1;
 if(!z2)for(let i=hits.length-1;i>=0;i--){const h=hits[i];if(h.s<a)break;if(h.gap&&h.gap===z)continue;const x=X(h.s),y=TOP+(h.row+.5)*rh;if(x<LEFT)continue;g.strokeStyle=h.err==null?'#979eae':'#fff';g.lineWidth=2;g.beginPath();g.arc(x,y,Math.min(13,rh*.42),0,7);g.stroke()}
 if(!z2){g.fillStyle='#fff';g.fillRect(px-1,0,2,H)}
 g.fillStyle='#15171c';g.fillRect(0,0,LEFT,H);const t=performance.now();PADS.forEach((p,i)=>{const f=Math.max(0,1-(t-(flash[p[0]]||-1e9))/180);if(f){g.globalAlpha=f*.5;g.fillStyle=p[2];g.fillRect(0,TOP+i*rh,LEFT,rh);g.globalAlpha=1}g.fillStyle='#b9c0cf';g.textAlign='left';g.fillText(p[1],12,TOP+(i+.5)*rh)});
 const bar=Math.max(0,song.bars.findLastIndex(q=>q<=s+.001));$('pos').textContent=z2?'':s<s0-.05&&playing?'Get ready':`${mmss(s)}  bar ${Math.min(bar+1,song.bars.length-1)}`;meter(z)}
function meter(z){const k=$('meter'),q=k.getContext('2d'),[W,H]=size(k,q);q.clearRect(0,0,W,H);q.fillStyle='#2d323c';q.fillRect(0,H/2-1,W,2);q.fillStyle='#979eae';q.fillRect(W/2-1,3,2,H-6);if(z&&(z.kind==='alone'||z.how!=='move')){$('late').textContent='';return}const E=hits.filter(h=>h.err!=null&&!h.gap).slice(-10);E.forEach((h,i)=>{q.globalAlpha=.15+.85*(i+1)/E.length;q.fillStyle=Math.abs(h.err)<=15?'#46c566':'#f2c230';q.fillRect(W/2+Math.max(-1,Math.min(1,h.err/80))*(W/2-4)-1.5,5,3,H-10)});q.globalAlpha=1;$('late').textContent=playing&&E.length>3?off(median(E.map(h=>h.err))):playing?'':'Early on the left, late on the right'}

// ---------- buttons
for(const k of['when','long','what','notes','click','clickvol']){const v=keep(k);if(v!=null)$(k).value=v;$(k).addEventListener('change',()=>{keep(k,$(k).value);$(k).blur();plan();buttons()})}
$('speed').onchange=()=>{$('speed').blur();Studio.rate=$('speed').value;if(song){++loadNo;sounds()}};$('from').onchange=()=>{go(+$('from').value-1);$('from').blur()};$('play').onclick=()=>{$('play').blur();playing?stop():play()};$('last').onclick=results;
function go(b){if(!song||playing)return;from=Math.max(0,Math.min(song.bars.length-3,Math.round(b)||0));hits=[];stopped=null;$('result').hidden=true;if(result)$('last').hidden=false;plan();put()}
c.onclick=e=>{if(!song||playing||e.offsetY>TOP||e.offsetX<LEFT)return;const px=LEFT+Math.round((c.clientWidth-LEFT)*.28),s=song.bars[from]+(e.offsetX-px)/(zoomS/rate);go(song.bars.findLastIndex(b=>b<=s))};
c.onwheel=e=>{if(!playing&&Math.abs(e.deltaY+e.deltaX)>8)go(from+Math.sign(e.deltaY+e.deltaX))};
$('helpopen').onclick=()=>$('helpbox').showModal();$('padsopen').onclick=()=>{pads();$('padbox').showModal()};$('padbox').onclose=()=>learn='';$('padreset').onclick=()=>{map={};keep('pads',map);say('The Roland pads are back.')};$('delay').onchange=()=>{delay=Math.round(+$('delay').value)||0;keep('delay',delay)};$('synth').checked=!!keep('synth');$('synth').onchange=()=>keep('synth',$('synth').checked);
addEventListener('keydown',e=>{if(Studio.mode!=='practice'||e.altKey||e.metaKey||e.ctrlKey||e.target.matches('input:not([type=range]):not([type=checkbox]),select')||document.querySelector('dialog[open]')&&!KEYS[e.key])return;if(e.code==='Space'){e.preventDefault();if(!e.repeat)playing?stop():play()}else if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();go(from+(e.key==='ArrowRight'?1:-1))}else if(KEYS[e.key]&&!e.repeat)hit(KEYS[e.key],.8,e.timeStamp)});
addEventListener('pagehide',()=>stop(true));
// a spot that came along from another mode: start at its bar
async function enter(to,stay){if(result&&!$('result').hidden)Takes.redraw();if(!to){$('speed').value=Studio.rate;return}const same=song?.name===to.name;if(!same||Studio.stamps[song.name]!==song.stamp)await pick(to.name);else if(rate!==+Studio.rate){$('speed').value=Studio.rate;++loadNo;sounds()}if(song&&!(stay&&same)&&(to.at>.1||same))go(song.bars.findLastIndex(b=>b<=to.at+.06))}
buttons();connect();draw();
return{enter,leave:()=>stop(),spot:()=>song&&{name:song.name,at:playing?now():stopped??song.bars[from]},get name(){return song?.name},
 inside:{audio,play,midi,now,hit,get bus(){return bus},get ac(){return ac},get playing(){return playing},get song(){return song},get s0(){return s0},get t0(){return t0},get gaps(){return gaps},get rate(){return rate}}}})();   // inside: for testpage.js
