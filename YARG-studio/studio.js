// What the three modes share: the list, the song and the spot you're at, the sound files, and switching between modes.
const Studio=(()=>{
const $=q=>document.getElementById(q),el=(t,x={},...k)=>{const e=Object.assign(document.createElement(t),x);e.append(...k);return e};
const keep=(k,v)=>{try{if(v===undefined)return JSON.parse(localStorage.getItem('practice.'+k));localStorage.setItem('practice.'+k,JSON.stringify(v))}catch{return null}};
const SPEEDS=[100,95,90,85,80,75,70,60,50,40,25],NAMES={drums:'Drums',bass:'Bass',guitar:'Guitar',rhythm:'Rhythm',keys:'Keys',vocals:'Vocals'};   // speeds: the same as in charts.py
const PADS=[['lcrash','Crash 1','#5fd37a','crash'],['rcrash','Crash 2','#5fd37a','crash'],['ride','Ride','#5aa9ff','ride'],['openhat','Hi-hat open','#ffe27a','hat'],['hat','Hi-hat closed','#f2c230','hat'],['tom1','High tom','#d9a520','tom'],['tom2','Mid tom','#3b7fd1','tom'],['snare','Snare','#ff6257','snare'],['tom3','Floor tom','#35a552','tom'],['kick','Kick','#ff9a3d','kick'],['pedal','Hi-hat pedal','#a9afbd','pedal']];
const mmss=s=>{s=Math.max(0,s);return Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0')},off=ms=>Math.abs(ms)<=8?'on time':Math.round(Math.abs(ms))+' ms '+(ms<0?'early':'late');
let sayT;function say(t,bad){const s=$('say');s.textContent=t;s.className=bad?'bad':'';clearTimeout(sayT);sayT=setTimeout(()=>s.textContent='',bad?8000:3000)}
async function api(path,q,body){const r=await fetch(path+(q?'?'+new URLSearchParams(q):''),body&&{method:'POST',headers:{'X-Studio':'1','Content-Type':'application/json'},body:JSON.stringify(body)}),j=await r.json();if(!r.ok)throw Error(j.error);return j}

// ---------- sound: one clock for all modes, and the tracks of the last song, so that switching doesn't load them again
let ac,have={key:'',m:new Map()};
const audio=()=>ac??=new AudioContext({latencyHint:'interactive'});
function noise(){const n=audio().createBuffer(1,ac.sampleRate,ac.sampleRate),d=n.getChannelData(0);for(let i=0;i<d.length;i++)d[i]=Math.random()*2-1;return n}
function sound(name,track,rate){const key=name+'|'+rate;if(have.key!==key)have={key,m:new Map()};const m=have.m;
 if(!m.has(track))m.set(track,(async()=>{const r=await fetch('/sound?'+new URLSearchParams({name,track,speed:String(rate)}));if(!r.ok)throw Error((await r.json()).error);return audio().decodeAudioData(await r.arrayBuffer())})().catch(e=>{m.delete(track);throw e}));return m.get(track)}

// ---------- modes. here: the song and the spot that go along to the next mode. v counts every move, so a mode you come back to only jumps when you moved elsewhere
let mode='',songs=[],here=null,v=0,left={},arrived=null,going=0,rate='1';const stamps={},M={};
function moved(){const s=M[mode]?.spot?.();if(!s)return;if(!arrived||arrived.name!==s.name||Math.abs(arrived.at-s.at)>.05){here=s;v++}left[mode]=v}
async function go(to,where){if(going||to===mode&&!where)return;going=1;try{moved();if(where){here=where;v++}
  const other=to==='edit'&&here&&here.name!==M.edit.name,same=to==='practice'&&here?.name===M.edit.name;
  if((other||same)&&M.edit.dirty()&&!await settle(other))return;
  M[mode]?.leave?.();mode=to;keep('mode',to);for(const k in M)$(k).hidden=k!==to;for(const b of $('modes').children){b.className=b.dataset.mode===to?'on':'';b.setAttribute('aria-pressed',b.dataset.mode===to)}list();
  await M[to].enter(here,left[to]===v,true);arrived=M[to].spot?.()}catch(e){say(e.message,1)}finally{going=0;list()}}
async function pick(name){if(going)return;if(mode==='edit'&&M.edit.dirty()&&name!==M.edit.name&&!await settle(true))return;going=1;here={name,at:0};v++;try{await M[mode].enter(here,false);arrived=M[mode].spot?.()}catch(e){say(e.message,1)}finally{going=0;list()}}
// unsaved changes in Edit: save them, go on without, or stay. -> may we go on?
function settle(other){$('u-text').textContent=other?`${M.edit.name} has changes that aren't saved yet. If you go on without saving, they're lost.`:'Practice plays the saved chart, and this song has changes that aren\'t saved yet. If you go on without saving, they stay in Edit.';
 return new Promise(done=>{const d=$('unsaved');let a='stay';for(const k of['save','leave','stay'])$('u-'+k).onclick=()=>{a=k;d.close()};d.onclose=async()=>{if(a==='save')await M.edit.save();done(a==='leave'||a==='save'&&!M.edit.dirty())};d.showModal()})}

// ---------- the list: lessons first when you practice, songs first when you edit
function list(){const q=$('find').value.toLowerCase(),L=$('list'),top=L.scrollTop,now=M[mode]?.name,order={practice:['lesson','song'],edit:['song','lesson','stops'],takes:['lesson','song','stops']}[mode]||[];let group='';const out=[];
 for(const k of order)for(const s of songs){if(s.kind!==k||q&&!(s.title+' '+s.group).toLowerCase().includes(q))continue;if(s.group!==group){group=s.group;out.push(el('h2',{textContent:group}))}
  const b=el('button',{title:s.title},s.title);if(mode!=='edit'&&s.steady)b.prepend(el('i',{textContent:Math.round(s.steady)}));if(mode==='edit'&&s.edited)b.append(el('i',{className:'edited',textContent:' • edited'}));b.classList.toggle('on',now===s.name);b.onclick=()=>{b.blur();pick(s.name)};out.push(b)}
 L.replaceChildren(...out);L.scrollTop=top}
function edited(name){const s=songs.find(s=>s.name===name);if(s)s.edited=true;list()}
async function start(){Object.assign(M,{practice:Practice,edit:Edit,takes:Takes});for(const b of $('modes').children)b.onclick=()=>{b.blur();go(b.dataset.mode)};$('find').oninput=list;
 for(const k of['p-speed','e-speed'])$(k).append(...SPEEDS.map(p=>el('option',{value:String(p/100),textContent:p+'%'})));
 addEventListener('beforeunload',e=>{if(M.edit.dirty())e.preventDefault()});songs=await api('/songs').then(j=>j.songs).catch(e=>(say(e.message,1),[]));const m=keep('mode');go(M[m]?m:'practice')}
return{el,keep,NAMES,PADS,mmss,off,say,api,audio,noise,sound,go,edited,start,stamps,get mode(){return mode},get rate(){return rate},set rate(r){rate=r}}})();
