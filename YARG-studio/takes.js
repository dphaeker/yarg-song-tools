// My takes: everything you played here and, for lessons and songs with stops, in YARG. Also draws the result of a take for Practice.
const Takes=(()=>{const{el,mmss,off,say,api}=Studio,$=q=>document.getElementById('t-'+q);
const when=t=>new Date(t).toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}),pct=r=>Math.round(r*100)+'%';
let shown=[],name=null,open=null;

// ---------- one take
function result(box,r,buttons,note){const A=r.parts.filter(p=>p.kind==='alone'),D=Object.entries(r.drums).sort((a,b)=>a[1][0]-b[1][0]),names={hat:'Hi-hat',tom:'Toms'},plot=el('div',{className:'plot'},el('canvas'),el('div',{className:'tip',hidden:true}));
 const table=(head,rows)=>el('table',{},el('tr',{},...head.map(h=>el('th',{textContent:h}))),...rows.map(x=>el('tr',{},...x.map(t=>el('td',{},t)))));
 const link=t=>{if(!t.file||t.when===r.when)return when(t.when);const b=el('button',{textContent:when(t.when),title:'Open this take'});b.onclick=()=>show(t.file);return b};
 box.replaceChildren(el('div',{className:'top'},el('div',{className:'grade',textContent:r.grade}),el('div',{},el('h2',{textContent:r.says}),el('div',{className:'dim',textContent:`${r.hit} of ${r.notes} notes hit, ${r.extra} extra. ${Math.round(r.bpm*10)/10} BPM.`})),el('span',{className:'gap'}),...buttons),...(note?[note]:[]),
 el('h3',{textContent:'Every hit, early or late (ms)'}),el('div',{className:'key'},...[['With the sound','--with'],...(A.length?[['Alone','--alone']]:[])].map(([t,v])=>{const s=el('span',{textContent:t});s.style.setProperty('--c',`var(${v})`);return s})),plot,
 el('div',{className:'cols'},...(A.length?[el('div',{},el('h3',{textContent:'When the sound came back'}),table(['At','Alone for','You were','Your tempo'],A.map(p=>[mmss(p.start),p.bars+(p.bars===1?' bar':' bars')+(p.loud?', '+p.loud:''),off(p.land),p.err?`${Math.abs(p.pct).toFixed(1)}% too ${p.pct>0?'fast':'slow'}`:'steady'])))]:[]),
 ...(D.length?[el('div',{},el('h3',{textContent:'Each drum, with the sound'}),table(['Drum','Usually','Hits'],D.map(([k,[d,n]])=>[names[k]||k[0].toUpperCase()+k.slice(1),off(d),n])))]:[]),
 el('div',{},el('h3',{textContent:'Your takes of this'}),table(['When','Grade','Speed','Sound stops'],r.takes.map(t=>[link(t),t.grade,pct(t.rate),t.setup||''])))),el('p',{className:'dim',textContent:`Saved as MIDI: My playing (MIDI)/${r.midi}`}));last=[r,plot];chart(r,plot)}
let last=null;const redraw=()=>{if(last)chart(...last)};
function chart(r,box){const[k,tip]=box.children,q=k.getContext('2d'),css=getComputedStyle(document.documentElement),col=v=>css.getPropertyValue(v),W=box.clientWidth,H=box.clientHeight,d=devicePixelRatio,gaps=r.spans.filter(s=>s.kind==='alone');if(!W)return;k.width=W*d;k.height=H*d;q.setTransform(d,0,0,d,0,0);
 const P=r.points,x0=Math.min(...P.map(p=>p[0])),x1=Math.max(...P.map(p=>p[0]))+.01,top=Math.max(40,Math.min(300,[...P.map(p=>Math.abs(p[1]))].sort((a,b)=>a-b)[Math.floor(P.length*.985)]*1.15)),X=s=>46+(s-x0)/(x1-x0)*(W-56),Y=v=>12+(top+Math.max(-top,Math.min(top,v)))/(2*top)*(H-34);
 q.fillStyle='#d9592622';for(const z of gaps)q.fillRect(X(Math.max(x0,z.start)),12,X(Math.min(x1,z.end))-X(Math.max(x0,z.start)),H-34);q.font='12px -apple-system,sans-serif';q.textBaseline='middle';const st=top>150?100:top>70?50:20;
 for(let v=-Math.floor(top/st)*st;v<=top;v+=st){q.strokeStyle=v?'#2d323c':'#979eae';q.beginPath();q.moveTo(46,Y(v));q.lineTo(W-10,Y(v));q.stroke();q.fillStyle='#979eae';q.textAlign='right';q.fillText(v?Math.abs(v):'0',40,Y(v))}q.textAlign='left';q.fillText('early',50,20);q.fillText('late',50,H-32);q.textAlign='center';for(let i=0;i<=6;i++){const s=x0+(x1-x0)*i/6;q.fillText(mmss(s),Math.min(W-20,X(s)),H-9)}
 const al=s=>gaps.some(z=>s>=z.start-.01&&s<=z.end+.01);for(const p of P){q.globalAlpha=.8;q.fillStyle=al(p[0])?col('--alone'):col('--with');q.beginPath();q.arc(X(p[0]),Y(p[1]),3,0,7);q.fill()}q.globalAlpha=1;
 const near=e=>{let b=null,m=400;for(const p of P){const z=(X(p[0])-e.offsetX)**2+(Y(p[1])-e.offsetY)**2;if(z<m){m=z;b=p}}return b};
 k.onmousemove=e=>{const b=near(e);tip.hidden=!b;k.style.cursor=b?'pointer':'';if(b){tip.textContent=`${mmss(b[0])} ${b[2].replace(/\d/,'')}: ${off(b[1])}. Click to see it in Edit`;tip.style.left=Math.min(W-280,X(b[0])+10)+'px';tip.style.top=Math.max(0,Y(b[1])-30)+'px'}};k.onmouseleave=()=>tip.hidden=true;k.onclick=e=>{const b=near(e);if(b)Studio.go('edit',{name:r.name,at:b[0]})}}

// ---------- all of them
function list(){open=null;$('back').hidden=true;$('all').hidden=!name;const L=shown.filter(r=>!name||r.name===name);$('name').textContent=name?'My takes of '+(L[0]?.title||name):'My takes';
 if(!L.length)return $('box').replaceChildren(el('p',{className:'dim',textContent:name?'You haven\'t played this yet.':'Nothing here yet. Play something in Practice, and every take is kept here.'}));
 $('box').replaceChildren(el('table',{},el('tr',{},...['When','Song','Grade','Speed','Sound stops','How it went'].map(t=>el('th',{textContent:t}))),...L.map(r=>{const b=el('button',{textContent:when(r.when)}),q=el('tr',{className:'link'},el('td',{},b),...[r.title,r.grade,pct(r.rate),r.setup||'',r.says].map(t=>el('td',{textContent:t})));q.onclick=()=>show(r.file);return q})))}
async function show(file){try{const r=await api('/take',{file});if(Studio.mode!=='takes')await Studio.go('takes');name=r.name;open=r;$('name').textContent=r.title+', '+when(r.when);$('back').hidden=false;$('all').hidden=true;
 const again=el('button',{textContent:'Play this again'});again.onclick=()=>Studio.go('practice',{name:r.name,at:0});result($('box'),r,[again]);$('box').scrollTop=0}catch(e){say(e.message,1)}}
$('back').onclick=list;$('all').onclick=()=>{name=null;list()};
addEventListener('resize',()=>{if(Studio.mode==='practice'||open)redraw()});
// back to the take you were looking at, unless you played something since
async function enter(to,stay,other){const newest=shown[0]?.file;shown=(await api('/takes')).takes;name=other?null:to?.name||null;if(open&&other&&newest===shown[0]?.file)show(open.file);else list()}
return{result,redraw,enter,get name(){return name}}})();
