'use strict';
const $=id=>document.getElementById(id);
function el(tag,txt,cls){const e=document.createElement(tag);if(txt!=null)e.textContent=txt;if(cls)e.className=cls;return e}
function opts(id,items){$(id).replaceChildren(...items.map(([v,t])=>new Option(t,v)))}
function selected(id){return $(id).selectedOptions[0]?.textContent}
const num=n=>n.toLocaleString('ko-KR'), pct=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—';
const flags={1:'Physical Review E',2:'Physica A',4:'통계물리 표현'};
const tracks={physics:'물리학',education:'물리교육',related:'인접 계열'};
const methods=['텍스트 벡터 없음','영어 제목·초록','영어 제목','한국어 제목·초록','한국어 제목'];
const hint='선에 마우스를 올리거나 선을 누르면 논문의 분류 근거를 확인할 수 있습니다.';
const offline=!!window.DATA;
const people=(offline&&Array.isArray(window.PERSON))?window.PERSON:[];
function person(){return $('focus').checked&&people.length&&$('personFilter')?.value!==''?people[+$('personFilter').value]:null}
function setupPrivate(){
 if(!people.length)return;
 const label=el('label','개인별 보기 · 비공개');label.id='personLabel';label.hidden=true;
 const input=el('select');input.id='personFilter';label.append(input);
 $('schoolLabel').after(label);input.onchange=update;
 opts('personFilter',[['','연구자·지도교수 전체'],...people.map((p,j)=>[j,p.name+(p.role?' · '+p.role:'')])]);
}
function source(file,embedded){
 if(offline)return Promise.resolve(embedded||{});
 return fetch('./'+file+'.json').then(r=>{if(!r.ok)throw new Error(file+' HTTP '+r.status);return r.json()});
}
let data,mds,clusterList,clusters,units,scope,rows,byYear,byTopic,yrList,kwRows,selectedUnit,events;
let barsTopic=null,dark=false,cols,palette,locked=null,lines,leftX,rightX,thickness,overlay,selectedButton;
function group(a,key){
 const g=new Map();
 for(const item of a){const k=key(item);if(!g.has(k))g.set(k,[]);g.get(k).push(item)}
 return g;
}
function styles(){
 const style=getComputedStyle(document.documentElement),prop=k=>style.getPropertyValue('--'+k).trim();
 cols=Object.fromEntries(['unsorted','pre','a','txtstat','ink','muted','rule','card','accent','early','late'].map(k=>[k,prop(k)]));
 palette=prop('topics').split(/\s+/);
}
function topicCol(id){return id<0?cols.unsorted:palette[id%palette.length]}
function lineCol(p){return p[2]&1?cols.pre:p[2]&2?cols.a:p[2]&4?cols.txtstat:topicCol(p[1])}
function getRange(a){let min=9999,max=-1;for(const p of a){min=Math.min(p[0],min);max=Math.max(p[0],max)}
 return Array.from({length:max-min+1},(_,j)=>min+j)}
function title(u){return u.school+(u.city&&!u.school.includes(u.city)&&data.units.some(v=>u.school===v.school&&u.city!==v.city)?' ('+u.city+')':'')+' · '+u.name}
function historyAt(u,y){
 const current=u.history.filter(h=>h.year===y);
 if(current.length)return current.map(h=>h.name).join(' / ');
 return '';
}
function unitOptions(){
 const list=data.units.filter(u=>$('track').value===''||u.track===$('track').value).sort((a,b)=>title(a).localeCompare(title(b),'ko'));
 opts('unit',[['','전국 전체'],...list.map(u=>[u.id,title(u)])]);
}
const exactPhysics='=물리학과';
const isPhysicsName=(u,year)=>u.track==='physics'&&historyAt(u,year).split(' / ').includes('물리학과');
function wordOptions(){
 const list=$('unit').value===''?data.units.filter(u=>!$('track').value||u.track===$('track').value):[units.get(+$('unit').value)];
 const words=[...new Set(list.flatMap(u=>u.events.map(e=>e.keyword)))].sort((a,b)=>a.localeCompare(b,'ko'));
 const exact=list.some(u=>u.track==='physics')?[[exactPhysics,'물리학과 (정확히 일치)']]:[];
 opts('nameword',[['','제한 없음'],...exact,...words.map(k=>[k,k+' 포함'])]);
}
function yearOptions(){
 let years=getRange($('focus').checked?data.focus:data.papers);
 opts('start',years.map(y=>[y,y+'년']));opts('end',years.map(y=>[y,y+'년']));$('end').value=years.at(-1);
}
function reset(){
 barsTopic=null; if(people.length)$('personFilter').value='';
 for(const id of ['keyword','mode','stat','grouping'])$(id).selectedIndex=0;
 $('partial').checked=true;$('track').value='physics';unitOptions();wordOptions();yearOptions();
}
function filter(){
 const cite=$('grouping').value==='cite';
 clusterList=cite?data.cclusters:data.clusters;
 clusters=new Map(clusterList.map(c=>[c.id,c]));
 $('clusterHeading').textContent=cite?'인용관계 군집':'주제 군집';
 const focused=$('focus').checked,track=$('track').value,
   unit=$('unit').value,keyword=$('keyword').value,nameword=$('nameword').value,
   mode=$('mode').value,flag=+$('stat').value,start=+$('start').value,
   end=Math.min(+$('end').value,$('partial').checked?Infinity:2025);
 for(const x of document.querySelectorAll('.forDept'))x.hidden=focused;
 if(people.length)$('personLabel').hidden=!focused;
 selectedUnit=!focused&&unit!==''?units.get(+unit):null;
 events=selectedUnit?.events.filter(e=>e.year>=start&&e.year<=end)||[];
 const allowed=person()?new Set(person().rows):null;
 scope=(focused?data.focus:data.papers).filter((p,idx)=>{
   if(allowed&&!allowed.has(idx))return false;
   if(!focused&&!p[4].some(id=>{
     const u=units.get(id);
     return (!track||track===u.track)&&(!selectedUnit||id===+unit)&&(!nameword||(nameword===exactPhysics
       ?isPhysicsName(u,p[0])
       :historyAt(u,p[0]).includes(nameword)))
   }))return false;
   return (mode==='all'||(mode==='abs'&&[1,3].includes(p[3]))||(mode==='title'&&[2,4].includes(p[3]))||(mode==='un'&&p[1]===-1))
      &&(flag===0||(flag===-1?!p[2]:(p[2]&flag)))&&p[0]>=start&&p[0]<=end;
 });
 rows=scope.filter(p=>keyword===''||p[5].includes(+keyword));
 if(cite)rows=rows.map(p=>[p[0],p[6]??-1,...p.slice(2)]);
 byYear=group(rows,p=>p[0]);byTopic=group(rows,p=>p[1]);yrList=getRange([...scope,...events.map(e=>[e.year])]);
 const years=getRange(rows);
 $('title').textContent=focused?(person()?selected('personFilter')+' · 비공개':'연구자 24명과 지도교수 표본'):selectedUnit?title(selectedUnit):'전국 · '+(tracks[track]||'전체 계열');
 const note=focused?'학과 소속 표본과 별도로 집계합니다.':selectedUnit
    ?[...new Set(selectedUnit.history.map(x=>x.name))].join(' → '):'여러 학과에 속한 논문은 한 번만 셉니다.';
 $('subtitle').textContent=[years.length?years[0]+'–'+years.at(-1)+'년':'집계할 논문 없음',note!==selectedUnit?.name?note:'',years.at(-1)===2026?'* 2026년 부분 자료':''].filter(Boolean).join('　·　');
 const filterNote=[start!==+$('start').options[0]?.value||end!==+$('end').options[$('end').length-1]?.value?start+'–'+end+'년':'',
   nameword&&!focused?(nameword===exactPhysics?'출판 연도에 ‘물리학과’로 기록된 물리 계열만 표시':'학과명에 '+nameword+' 포함'):'',mode!=='all'?selected('mode'):''].filter(Boolean);
 $('activeFilters').hidden=!filterNote.length;$('activeFilters').textContent=filterNote.join(' · ');
 $('metrics').replaceChildren();
 for(const [name,n,unit,cl] of [['논문',rows.length,'편'],['주제 군집',byTopic.size-Number(byTopic.has(-1)),'개'],['통계물리 관련',rows.filter(p=>p[2]).length,'편','green']]){
   const metric=el('div',null,cl);
   const value=el('dd');
   value.append(el('b',num(n)),' '+unit);
   metric.append(el('dt',name),value);
   $('metrics').append(metric);
 }
 for (let b of document.querySelectorAll('[data-flag]')){
   const mask=+b.dataset.flag;b.querySelector('b').textContent=num(rows.filter(p=>p[2]&mask).length);
   b.setAttribute('aria-pressed',String(flag===mask));
   b.title=flag===mask?'제한 해제':'이 기준에 해당하는 논문만 표시';
 }
 $('line').value=1;$('line').max=rows.length;$('pick').disabled=$('line').disabled=!rows.length;
}
function topics(){return clusterList.filter(c=>byTopic.has(c.id))}
function terms(c){return (c.terms||[]).slice(0,7).join(' · ')}
function yearText(y){return String(y)+(y===2026?'*':'')}
function makeTable(id,caption,h,body){
 const host=$(id),sc=el('div',null,'scroll');sc.tabIndex=0;sc.setAttribute('role','region');sc.setAttribute('aria-label',caption);
 const t=el('table'),cap=t.createCaption();cap.textContent=caption;cap.className='sr';
 const head=t.createTHead().insertRow();for(const title of h){const th=el('th',title);th.scope='col';head.append(th)}
 const b=t.createTBody();for(const row of body){const tr=b.insertRow(),k=el('th',row[0]);k.scope='row';tr.append(k);for(const cell of row.slice(1))tr.insertCell().textContent=cell}
 sc.append(t);host.replaceChildren(sc);
}
function chip(c){
 const e=el('button'),dot=el('i');e.type='button';
 e.setAttribute('aria-pressed',String(barsTopic===c.id));e.dataset.topic=c.id;
 e.title=terms(c);
 e.onclick=()=>{
   barsTopic=barsTopic===c.id?null:c.id;
   for(const x of document.querySelectorAll('[data-topic]'))x.setAttribute('aria-pressed',String(+x.dataset.topic===barsTopic));
   bars();
 };
 dot.style.setProperty('--c',topicCol(c.id));
 e.append(dot,c.name);return e;
}
function tables(){
 const list=topics();if(!byTopic.has(barsTopic))barsTopic=null;
 $('legend').replaceChildren(...list.map(chip));
 makeTable('topicTable','군집별 대표어 및 논문 수',['주제 군집','대표어','논문','비중','초록색'],
  list.map(c=>{const arr=byTopic.get(c.id);return [c.name,terms(c)||'—',num(arr.length),pct(arr.length,rows.length),num(arr.filter(p=>p[2]).length)]}));
 makeTable('mixTable','연도와 군집별 논문 수',['연도',...(selectedUnit?['기록된 학과명']:[]),'논문','초록색',...list.map(c=>c.name)],yrList.map(y=>{
    const a=byYear.get(y)||[],count=group(a,p=>p[1]);
    return [yearText(y),...(selectedUnit?[historyAt(selectedUnit,y)||'—']:[]),num(a.length),num(a.filter(p=>p[2]).length),...list.map(c=>num(count.get(c.id)?.length||0))]
 }));
 const eventBox=$('events');eventBox.replaceChildren();
 const history=selectedUnit?.events.filter(e=>$('partial').checked||e.year<=2025)||[];
 for(const [y,a] of group(history,e=>e.year)){
   const row=el('p',null,'eventrow');row.append(el('b',y+'년'+(events.includes(a[0])?'':' (기간 밖)')+'　'),a.map(e=>e.keyword+' ('+e.kind+')'+(e.name?' · '+e.name:'')+(e.note?' · '+e.note:'')).join(' · '));
   eventBox.append(row);
 }
 if(!history.length)eventBox.textContent=selectedUnit?'선택 기간에 표시할 학과명 키워드 기록이 없습니다.':$('focus').checked?'이 표본에는 학과명 이력을 붙이지 않았습니다.':'대학·학과를 선택하면 해당 학과의 키워드 이력을 함께 볼 수 있습니다.';
 const selectedWords=new Set($('keyword').value===''?data.keywords:[data.keywords[+$('keyword').value]]);
 if($('keyword').value==='')for(const e of history)selectedWords.add(e.keyword);
 const by=group(scope,p=>p[0]),ct=new Map();
 for(const p of scope)for(const k of p[5]){
    const word=data.keywords[k],rec=ct.get(word)||{total:0,first:9999,n:{}};
    rec.first=Math.min(rec.first,p[0]);rec.n[p[0]]=(rec.n[p[0]]||0)+1;rec.total++;ct.set(word,rec);
 }
 const words=[...selectedWords].sort((a,b)=>
   Number(history.some(e=>e.keyword===b))-Number(history.some(e=>e.keyword===a)) ||
   ((ct.get(b)?.total||0)-(ct.get(a)?.total||0)));
 $('kwNote').textContent=(selectedUnit?'학과명의 첫 기록과 이후 추가된 표현을 구별합니다. ':'')+'논문 첫 관측은 선택 기간 안에서 확인한 가장 이른 해입니다. 이보다 전에도 같은 연구를 했을 수 있습니다. 비중은 논문 내용 키워드로 좁히기 전의 '+num(scope.length)+'편을 기준으로 계산합니다.';
 makeTable('firstTable','키워드별 첫 관측과 논문 수',['키워드',...(selectedUnit?['학과명 기록']:[]),'논문 첫 관측','논문 수','비중'],words.map(w=>{
    const e=selectedUnit?.events.filter(e=>e.keyword===w&&($('partial').checked||e.year<=2025))||[];
    const k=ct.get(w),has=data.keywords.includes(w);
    return [w,...(selectedUnit?[e.map(r=>r.year+'년 · '+r.kind).join(' / ')||'—']:[]),
        k?k.first+'년':'—',has?num(k?.total||0):'미집계',has?pct(k?.total||0,scope.length):'—']
 }));
 makeTable('kwTable','연도별 키워드 비중',['연도','논문 수',...words],yrList.map(y=>{
    const n=by.get(y)?.length||0;
    return [yearText(y),num(n),...words.map(w=>!data.keywords.includes(w)?'—':pct(ct.get(w)?.n[y]||0,n))]
 }));
}
function ctx(id,W,H){
 const cv=$(id),dpr=Math.min(2.25,Math.max(2,window.devicePixelRatio||1));
 cv.width=Math.ceil(W*dpr);cv.height=Math.ceil(H*dpr);
 const q=cv.getContext('2d');q.scale(dpr,dpr);return q;
}
function trace(q,l){
 const dist=(rightX-leftX)*.47;
 q.moveTo(leftX,l.l);q.bezierCurveTo(leftX+dist,l.l,rightX-dist,l.r,rightX,l.r);
}
function drawLines(q,items,active=false){
 q.lineWidth=items.length===1?3:Math.max(.42,Math.min(4,thickness*(active?.99:.96)));
 q.globalAlpha=active?.91:.64;
 // Batch strokes of the same color. One independent Bézier subpath for EVERY work.
 const sorted=[...group(items,o=>lineCol(o.p))].sort((a,b)=>Boolean(a[1][0].p[2])-Boolean(b[1][0].p[2]));
 for(const [color,ls] of sorted){
   q.globalAlpha=active?.95:ls[0].p[2]?.94:.72;
   q.strokeStyle=color;q.beginPath();for(const l of ls)trace(q,l);q.stroke();
 }
 q.globalAlpha=1;
}
function describe(l){
 const [y,c,g,m,u,k]=l.p,parsed=Object.keys(flags).filter(bit=>bit&g).map(bit=>flags[bit]);
 return ['선 '+num(l.n)+' · '+yearText(y)+'년',clusters.get(c).name,methods[m],
      ...(parsed.length?[parsed.join(' · ')]:[]),...(k.length?[k.map(j=>data.keywords[j]).join(' · ')]:[])].join('  /  ');
}
function highlight(obj,sticky=false){
 if(sticky)locked=locked===obj?null:obj;
 else if(locked)return;
 if(sticky)obj=locked;
 overlay?.clearRect(0,0,$('overlay').width,$('overlay').height);
 document.querySelector('.infobar').classList.toggle('locked',Boolean(locked));
 $('canvas').style.opacity=obj?'.14':'1';$('clear').hidden=!locked;
 if(!obj){$('selection').textContent=rows.length?hint:'선택한 조건에 해당하는 논문이 없습니다.';$('paperView').textContent=''}
 if(obj){
   const items=obj.items||[obj];
   drawLines(overlay,items,true);
   $('selection').textContent=obj.label?obj.label+' · '+num(items.length)+'편 · 통계물리 관련 '+num(items.filter(l=>l.p[2]).length)+'편'+(obj.terms?'  /  '+obj.terms:''):describe(obj);
   if(!obj.items&&sticky){$('line').value=obj.n;$('paperView').textContent=describe(obj)}
 }
 if(selectedButton){selectedButton.classList.remove('sel');selectedButton.setAttribute('aria-pressed','false');selectedButton=null}
 if(locked?.button){selectedButton=locked.button;selectedButton.classList.add('sel');selectedButton.setAttribute('aria-pressed','true')}
}
function tip(e,txt){
 const t=$('tip');t.hidden=!txt;if(!txt)return;
 t.textContent=txt;
 const vy=e.clientY+20,y=vy+t.offsetHeight+10>innerHeight?e.clientY-t.offsetHeight-15:vy;
 t.style.left=Math.max(4,Math.min(innerWidth-t.offsetWidth-10,e.clientX+12))+'px';
 t.style.top=Math.max(4,y)+'px';
}
function clear(){locked=null;highlight(null);tip(null,'')}
function flow(){
 const host=$('map'),W=host.clientWidth,small=W<630,root=$('nodes');
 root.replaceChildren();lines=rows.map((p,j)=>({p,n:j+1}));
 const left=small?Math.min(58,W*.22):Math.min(130,W*.17),right=small?W*.355:Math.min(295,W*.34);
 leftX=left-1;rightX=W-right+1;
 const clusterOrder=new Map(topics().map((c,i)=>[c.id,i]));
 const ls=group(lines,o=>o.p[0]),rs=group(lines,o=>o.p[1]);
 function node(id,items,side){
   const y=side==='l',label=y?yearText(id):clusters.get(id).name;
   const button=el('button',null,'node '+side);button.type='button';button.style.width=(y?left:right)+'px';
   button.setAttribute('aria-pressed','false');button.setAttribute('aria-label',label+' '+num(items.length)+'편 강조');
   button.append(el('span',label),el('span',num(items.length),'count'));
   if(!y)button.style.setProperty('--c',topicCol(id));
   const obj={items,button,label,side,terms:y?'':terms(clusters.get(id))};
   button.title=label+' · '+num(items.length)+'편'+(obj.terms?' / '+obj.terms:'');
   button.addEventListener('click',()=>highlight(obj,true));
   button.onfocus=button.onpointerenter=()=>highlight(obj);button.onblur=button.onpointerleave=()=>highlight(null);
   root.append(button);return obj;
 }
 const lefts=[...ls.keys()].sort((a,b)=>a-b).map(y=>node(y,ls.get(y),'l'));
 const rights=topics().map(c=>node(c.id,rs.get(c.id),'r'));
 for(const a of [...lefts,...rights])a.min=a.button.offsetHeight;
 const order=o=>o.p[2]&1?1:o.p[2]&2?2:o.p[2]&4?3:0;
 const used=(set,t)=>set.reduce((s,a)=>s+Math.max(a.min,t*a.items.length)+4,0);
 const H=rows.length?Math.ceil(Math.max(260,Math.min(rows.length*2,420),used(lefts,0)*1.12,used(rights,0)*1.12)):95;
 let min=0,max=H/Math.max(1,rows.length);
 for(let j=0;j<24;j++){
   const m=(max+min)/2;
   if(Math.max(used(lefts,m),used(rights,m))>H)max=m;else min=m;
 }
 thickness=min;
 for(const side of [lefts,rights]){
    const pad=(H-used(side,min))/side.length;
    let start=0;
    for(const a of side){
      const {items,button}=a,t=items.length*min,h=Math.max(a.min,t),y=start+(4+pad+h)/2;
      button.style.top=(y-h/2)+'px';button.style.height=h+'px';
      const key=a.side==='l'?o=>clusterOrder.get(o.p[1]):o=>o.p[0];
      items.sort((a,b)=>key(a)-key(b)||order(a)-order(b)||a.n-b.n);
      items.forEach((v,i)=>{v[a.side]=y-t/2+min*(i+.5)});
      start+=4+pad+h;
    }
 }
 host.style.height=H+'px';
 const main=ctx('canvas',W,H);overlay=ctx('overlay',W,H);
 drawLines(main,lines);clear();
}
function nearest(e){
 const rect=$('canvas').getBoundingClientRect(),y=e.clientY-rect.top,x=(e.clientX-rect.left-leftX)/(rightX-leftX);
 if(x<0||x>1)return null;
 let a=0,b=1,t=.5;
 for(let i=0;i<14;i++){
    t=(a+b)/2;const d=1-t,val=3*d*d*t*.47+3*d*t*t*.53+t*t*t;
    if(val<x)a=t;else b=t;
 }
 const u=(3-2*t)*t*t;
 let best=null,d=9;
 for(const l of lines){
   const diff=Math.abs(l.l+(l.r-l.l)*u-y);if(diff<d){d=diff;best=l}
 }
 return best;
}
function svg(tag,attrs,txt){
 const e=document.createElementNS('http://www.w3.org/2000/svg',tag);
 for(const key in attrs)e.setAttribute(key,attrs[key]);
 if(txt!=null)e.textContent=txt;return e;
}
function bars(){
 const host=$('bars'),W=Math.max(host.clientWidth,yrList.length*48+65),left=55,top=38,bottom=244;
 host.replaceChildren();if(!yrList.length)return;
 const c=svg('svg',{width:W,height:280,role:'img','aria-label':'해마다 주제별 논문을 쌓은 그래프. 연도별 논문 수 표에서 값 확인 가능'});
 const share=$('scale').value==='share',max=Math.max(...[...byYear.values()].map(a=>a.length),1);
 const step=Math.max(1,Math.ceil(max/4)),peak=share?100:step*Math.ceil(max/step);
 const py=v=>bottom-v*(bottom-top)/peak,unit=(W-left-10)/yrList.length,
   txt=(x,y,v,coord='middle',cls='')=>c.append(svg('text',{x,y,'text-anchor':coord,'class':cls},v));
 for(let j=0;j<=peak;j+=share?25:step){
   const y=py(j);c.append(svg('line',{x1:left,x2:W-10,y1:y,y2:y,stroke:cols.rule}));
   txt(left-9,y+5,num(j)+(share?'%':''),'end');
 }
 const eventsByYear=group(events,e=>e.year),list=topics();
 for(const [i,y] of yrList.entries()){
    const items=byYear.get(y)||[],by=group(items,p=>p[1]),x=left+unit*(i+.5),w=Math.min(58,unit*.74);
    let val=0;
    for(const t of list){
       const n=by.get(t.id)?.length||0;if(!n)continue;
       const pos=py(val);val+=share?100*n/items.length:n;
       const bar=svg('rect',{x:x-w/2,y:py(val),width:w,height:pos-py(val)+.1,fill:topicCol(t.id),opacity:barsTopic===null||barsTopic===t.id?1:.15});
       bar.append(svg('title',{},y+'년 · '+t.name+' · '+num(n)+'편 ('+pct(n,items.length)+')'));c.append(bar);
    }
    const recorded=eventsByYear.get(y);
    if(recorded){
       const term=recorded[0].keyword+(recorded.length>1?' 외':'');
       if(!eventsByYear.has(y+1)&&!eventsByYear.has(y-1))
          txt(Math.min(x,W-45),15,term,'middle','event');
       c.append(svg('line',{x1:x,x2:x,y1:24,y2:bottom,'stroke-dasharray':'4 4',stroke:cols.ink}));
       const p=svg('circle',{cx:x,cy:24,r:5,fill:cols.ink});
       p.append(svg('title',{},recorded.map(e=>e.keyword+' · '+e.kind).join('\n')));c.append(p);
    }
    txt(x,267,yearText(y),'middle',recorded?'event':'');
 }
 host.append(c);
}
function update(){styles();filter();tables();flow();bars();centers()}
function start(d){
 setupPrivate();
 if(!d.cclusters)$('grouping').options[1].disabled=true;
 $('grouping').onchange=()=>{barsTopic=null;update()};
 data=d;units=new Map(data.units.map(u=>[u.id,{...u,events:[...u.events].sort((a,b)=>a.year-b.year),history:[...u.history].sort((a,b)=>a.year-b.year)}]));clusters=new Map(data.clusters.map(c=>[c.id,c]));
 const available=new Set(data.units.map(u=>u.track));
 opts('track',[['','전체 계열'],...Object.entries(tracks).filter(([id])=>available.has(id))]);
 opts('keyword',[['','모든 키워드'],...data.keywords.map((k,i)=>[i,k])]);
 const kangwon=data.units.find(u=>u.track==='physics'&&u.school.includes('강원대학교')&&(u.name.includes('반도체')||u.events.some(e=>e.keyword==='반도체')));
 reset();
 const params=new URLSearchParams(location.search), preset=params.get('track');
 if(available.has(preset)){
   $('track').value=preset;unitOptions();wordOptions();
   if(preset==='physics'&&params.get('exact')==='1')$('nameword').value=exactPhysics;
 }else if(kangwon){$('unit').value=kangwon.id;wordOptions()}
 $('track').onchange=()=>{unitOptions();wordOptions();update()};
 $('unit').onchange=()=>{
   const exact=$('nameword').value===exactPhysics;wordOptions();
   if(exact&&[...$('nameword').options].some(o=>o.value===exactPhysics))$('nameword').value=exactPhysics;
   update()
 };
 for(const id of ['stat','keyword','mode','nameword','partial'])$(id).onchange=update;
 $('start').onchange=()=>{if(+$('start').value>+$('end').value)$('end').value=$('start').value;update()};
 $('end').onchange=()=>{if(+$('start').value>+$('end').value)$('start').value=$('end').value;update()};
 $('dept').onchange=$('focus').onchange=()=>{yearOptions();update()};
 $('reset').onclick=()=>{reset();update()};
 $('scale').onchange=bars;
 $('more').onclick=()=>{const open=$('detailFilters').hidden;$('detailFilters').hidden=!open;$('more').setAttribute('aria-expanded',String(open))};
 for(let b of document.querySelectorAll('[data-flag]'))b.onclick=()=>{
   $('stat').value=$('stat').value===b.dataset.flag?'0':b.dataset.flag;update()
 };
 $('contrast').onclick=()=>{
    dark=!dark;document.documentElement.dataset.krdsMode=dark?'high-contrast':'light';
    $('contrast').setAttribute('aria-pressed',String(dark));update()
 };
 $('canvas').onpointermove=e=>{
   if(e.pointerType!=='mouse'||locked)return;
   const line=nearest(e);highlight(line);tip(e,line?describe(line):'');
 };
 $('canvas').onpointerleave=()=>{tip(null,'');highlight(null)};
 $('canvas').onclick=e=>{const line=nearest(e);highlight(line,true);tip(e,locked?describe(locked):'')};
 $('pick').onclick=()=>{if($('line').reportValidity()){clear();highlight(lines[+$('line').value-1],true)}};
 function clearSelection(){
   const returnTo=locked?.button||($('pick').closest('details').open?$('pick'):$('selection'));
   const restoreFocus=document.activeElement===$('clear');
   clear();
   if(restoreFocus)returnTo.focus();
 }
 $('clear').onclick=clearSelection;
 window.addEventListener('keydown',e=>{if(e.key==='Escape')clearSelection()});
 window.addEventListener('scroll',()=>tip(null,''),{passive:true});
 let timer;window.addEventListener('resize',()=>{clearTimeout(timer);timer=setTimeout(()=>{flow();bars();centers()},160)});
 $('loading').hidden=true;$('page').hidden=false;update();
 startSchoolTrends(d);
 document.fonts.ready.then(()=>{flow();bars();centers()});
}
$('retry').onclick=()=>location.reload();
source('data',window.DATA)
.then(start).catch(err=>{
 $('page').hidden=true;
 $('loading').hidden=false;
 $('loadMessage').textContent='논문 자료를 불러오지 못했습니다. 다시 불러오기를 선택해 주세요.';
 $('retry').hidden=false;
 console.error(err);
});
const near=(x,y)=>Math.hypot(x[0]-y[0],x[1]-y[1]);
const metric=x=>Number.isFinite(x)?(Math.abs(x)<.00005?0:x).toFixed(4):'—';
const coords=p=>p&&Number.isFinite(p[2])&&Number.isFinite(p[3]);
let series,mdsKey='',at=null;
function centers(){
 const focused=$('focus').checked,exact=!focused&&$('nameword').value===exactPhysics;
 const key=focused?'focus':selectedUnit?String(selectedUnit.id):exact?'exact':$('track').value||'all';
 const label=focused?'연구자 24명과 지도교수 표본':exact&&!selectedUnit?'전국 물리 계열':$('title').textContent;
 if(key!==mdsKey)at=null;
 mdsKey=key;
 series=(mds?.[key]||[]).filter(p=>($('partial').checked||p[0]<2026)&&
   (!exact||!selectedUnit||isPhysicsName(selectedUnit,p[0]))).sort((a,b)=>a[0]-b[0]);
 if(exact)series=series.map((row,i,arr)=>{
   const prev=arr[i-1];
   if(prev&&prev[0]===row[0]-1&&coords(prev)&&coords(row))return row;
   const copy=row.slice();copy[4]=null;return copy;
 });
 const pairs=series.filter(coords);
 const coverage=exact?(selectedUnit?
   '에서 학과명이 정확히 ‘물리학과’로 기록된 해만 표시합니다. 연속된 해가 아니면 화살표와 전년 대비 거리를 표시하지 않습니다. ':
   '에서 출판 연도에 학과명이 정확히 ‘물리학과’로 기록된 논문만 집계합니다. 연도마다 포함되는 학과가 달라질 수 있습니다. '):
   ' 전체의 궤적입니다. '+(person()?'개인별 궤적은 제공하지 않습니다. ':'');
 $('mdsContext').textContent=label+coverage+'인용 벡터가 있는 논문만 사용합니다. 2026년 포함 여부'+(!focused?'와 ‘물리학과’ 명칭 일치 조건을':'를')+' 반영하며, 연도 범위나 키워드 등 다른 필터는 적용하지 않습니다.';
 opts('atYear',pairs.map(p=>[p[0],p[0]+'년'+(p[0]===2026?'*':'')]));
 makeTable('mdsTable','64차원 인용 임베딩 분석 지표',['연도','논문 수','전년 대비 거리','시간축 투영'],series.map(p=>[yearText(p[0]),num(p[1]),metric(p[4]),metric(p[5])]));
 $('readout').hidden=!pairs.length;
 if(!pairs.length){$('mds').textContent=mds?'이 범위에는 궤적을 그릴 수 있는 연도별 중심이 없습니다.':'궤적을 불러오고 있습니다.';return}
 at=pairs.find(p=>p[0]===at)?.[0]??pairs.at(-1)[0];
 $('atYear').onchange=()=>plotMds(+$('atYear').value);
 plotMds(at);
}
function plotMds(year){
 const host=$('mds'),W=host.clientWidth,H=380,ps=series.filter(coords);
 const pick=ps.find(p=>p[0]===year);
 if(!pick)return;
 at=year;$('atYear').value=year;
 const read=$('numbers');read.replaceChildren();
 for(const [k,v] of [['인용 벡터가 있는 논문',num(pick[1])+'편'],['전년 대비 거리',metric(pick[4])],['시간축 투영',metric(pick[5])]])read.append(el('span',k),el('strong',v));
 const plot=svg('svg',{viewBox:'0 0 '+W+' '+H,role:'img','aria-label':'연도별 중심의 평면 좌표. 연도를 선택하면 해당 위치가 강조됩니다.'});
 const coord=j=>ps.map(p=>p[j]),X=coord(2),Y=coord(3);
 const mid=a=>(Math.max(...a)+Math.min(...a))/2,span=a=>Math.max(...a)-Math.min(...a);
 const mx=mid(X),my=mid(Y),factor=Math.min((W-106)/(span(X)||1e-9),(H-115)/(span(Y)||1e-9));
 const px=x=>W/2+factor*(x-mx),py=y=>H/2+factor*(my-y);
 function add(k,args,txt){let obj=svg(k,args,txt);plot.append(obj);return obj}
 function text(x,y,str,pos,col=cols.muted){
    const t=add('text',{x,y,'text-anchor':pos,'paint-order':'stroke','stroke-linejoin':'round',stroke:cols.card,'stroke-width':5,fill:col},str);
    if(col===cols.ink)t.style.fontWeight='700';
 }
 const stroke=(x1,y1,x2,y2,color,thick)=>add('line',{x1,y1,x2,y2,stroke:color,'stroke-width':thick});
 const xx=px(0),yy=py(0);
 if(xx>12&&xx<W-12)stroke(xx,34,xx,H-24,cols.rule,1);
 if(yy>30&&yy<H-32)stroke(12,yy,W-12,yy,cols.rule,1);
 text(5,16,'MDS 2','start');text(W-6,H-4,'MDS 1','end');
 const sy=ps[0][0],ey=ps.at(-1)[0];
 const rgb=s=>[1,3,5].map(j=>parseInt(s.slice(j,j+2),16));
 const l=rgb(cols.early),h=rgb(cols.late);
 const color=t=>'rgb('+l.map((c,j)=>Math.round(c+(h[j]-c)*t)).join(',')+')';
 for(let j=0;j<33;j++)add('rect',{x:W-123+j*2,y:6,width:2.1,height:8,fill:color(j/32)});
 text(W-127,16,sy,'end');text(W-53,16,yearText(ey),'start');
 const pts=ps.map(p=>[px(p[2]),py(p[3]),p[0],color((p[0]-sy)/Math.max(1,ey-sy))]);
 for(let i=1;i<pts.length;i++){
    const a=pts[i-1],b=pts[i];
    if(b[2]-a[2]!==1)continue;
    stroke(a[0],a[1],b[0],b[1],b[3],b[2]===year?3.5:2);
    const d=near(a,b);if(d<24)continue;
    const xx=a[0]+.57*(b[0]-a[0]),yy=a[1]+.57*(b[1]-a[1]);
    add('path',{d:'M-7 -5 L3 0 L-7 5 Z',fill:b[3],transform:'translate('+xx+' '+yy+') rotate('+(Math.atan2(b[1]-a[1],b[0]-a[0])*180/Math.PI)+')'});
 }
 for(const p of [...pts].sort((a,b)=>Number(a[2]===year)-Number(b[2]===year))){
    const sel=p[2]===year;
    if(sel)add('circle',{cx:p[0],cy:p[1],r:12,fill:cols.card,stroke:cols.ink,'stroke-width':1.6});
    add('circle',{cx:p[0],cy:p[1],r:sel?8:5,fill:p[3],stroke:sel?cols.card:cols.ink,'stroke-width':.9});
 }
 const placed=[];
 for(const yr of new Set([year,sy,ey,...pts.filter((p,i)=>i%Math.max(1,Math.ceil(pts.length/7))===0).map(p=>p[2])])){
    const p=pts.find(a=>a[2]===yr),chosen=yr===year;
    const positions=[[0,-24],[0,24],[40,0],[-40,0],[-34,-23],[34,-23],[-34,23],[34,23]].map(([dx,dy])=>[p[0]+dx,p[1]+dy]);
    const free=positions.find(([x,y])=>x>25&&x<W-25&&y>34&&y<H-26&&
      !placed.some(q=>Math.abs(q[0]-x)<54&&Math.abs(q[1]-y)<24)&&!pts.some(q=>Math.abs(q[0]-x)<29&&Math.abs(q[1]-y)<17));
    const pos=free||(chosen?positions[0]:null);
    if(!pos)continue;
    placed.push(pos);text(pos[0],pos[1]+5,yearText(yr),'middle',chosen?cols.ink:cols.muted);
 }
 for(const p of pts){
    const target=add('circle',{cx:p[0],cy:p[1],r:10,fill:'transparent',cursor:'pointer'});
    target.append(svg('title',{},yearText(p[2])+'년'));target.onclick=()=>plotMds(p[2]);
 }
 host.replaceChildren(plot);
}
source('mds',window.MDS)
.then(a=>{mds=a;if(data)centers()})
.catch(()=>{mds={};$('mds').textContent='연도별 좌표를 불러오지 못했습니다.'});
