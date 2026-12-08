import {hasField,fieldLabel,matchingUnits,includesMedicalCollege,stemMajors} from './stemm-fields.js';
import {enableMapFullscreen} from "./stemm-fullscreen.js";
import {axisColor,colorSwatch,unassignedColor} from "./stemm-palette.js";
const dataBase=new URL('./stemm-data/galaxy/',import.meta.url);
const kindNames={all:'모든 유형',journal_conf:'저널·학술대회 함께',journal:'학술지',conference:'학술대회',other:'기타 출처',unknown:'출처 유형 미상'};
const nf=new Intl.NumberFormat('ko-KR');
const key=s=>String(s??'').normalize('NFKC').toLowerCase().replace(/\s+/g,'');
const number=n=>nf.format(n);
async function load(file,signal){
  const res=await fetch(new URL(file,dataBase),{signal});
  if(!res.ok)throw new Error('논문 데이터를 불러오지 못했습니다.');
  return res.json();
}
function el(tag,text,cl){
  const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cl)node.className=cl;return node;
}
export function createGalaxy(host){
  host.innerHTML=`<fieldset class="gy-scope"><legend>소속 범위</legend><div><button type="button" data-scope="stem" aria-pressed="false">STEM</button><button type="button" data-scope="medicine" aria-pressed="false">의과대학</button><button type="button" data-scope="all" aria-pressed="true">STEMM</button></div></fieldset>
    <p class="gy-universe"></p>
    <p class="atlas-related" data-med-clusters hidden><a href="medicine/clusters/">의대 논문의 인용 군집과 교실·진료과 비교</a></p>
    <div class="gy-filters"><label>출판물 유형<select aria-label="출판물 유형" data-kind></select></label><label>학교·캠퍼스<select aria-label="학교·캠퍼스" data-campus><option value="">전체 캠퍼스</option></select></label><label>학과<select aria-label="학과" data-unit><option value="">전체 학과</option></select></label><label>인용 연구축<select aria-label="인용 연구축" data-axis><option value="">전체 연구축</option></select></label><label class="gy-query">논문·학교·학과 검색<input type="search" placeholder="논문 제목, 학교·학과명, OpenAlex ID"></label></div>
    <div class="gy-board"><div class="gy-left"><div class="gy-bar"><strong class="gy-year"></strong><div class="gy-tools"><button type="button" data-tool="minus" aria-label="은하 축소">−</button><output>100%</output><button type="button" data-tool="plus" aria-label="은하 확대">+</button><button type="button" data-tool="reset">전체 맞춤</button><button type="button" data-tool="wide" aria-pressed="false">지도 크게</button></div></div>
    <div class="gy-view"><canvas tabindex="0" aria-label="논문 인용 은하 지도"></canvas><div class="gy-tip" hidden></div><div class="gy-empty" hidden></div><div class="gy-load" role="status" hidden></div></div>
    <div class="gy-caption"><i></i> 논문 한 편 <span>색은 인용 연구축입니다. 확대하거나 점을 눌러 논문과 이웃을 확인하세요.</span></div></div>
    <aside><h2>선택한 논문</h2><div class="gy-detail"></div></aside></div>
    <section class="gy-results" id="papers"><h2>논문 목록</h2><p class="gy-count" aria-live="polite"></p><div class="gy-list"></div><div class="gy-pager"><button type="button" data-page="prev">이전</button><span></span><button type="button" data-page="next">다음</button></div></section>`;
  const $=s=>host.querySelector(s);
  const search=$('input'),axes=$('[data-axis]'),kind=$('[data-kind]'),campus=$('[data-campus]'),unit=$('[data-unit]'),canvas=$('canvas'),ctx=canvas.getContext('2d'),view=$('.gy-view');
  const detail=$('.gy-detail'),tip=$('.gy-tip'),loadMsg=$('.gy-load'),list=$('.gy-list');
  const rawChoice=el('select'),rawField=el('label','원소속 공시 코드');
  rawChoice.setAttribute('aria-label','원소속 공시 코드');rawChoice.dataset.rawCampus='';
  rawField.append(rawChoice);rawField.hidden=true;campus.parentElement.after(rawField);
  const originNote=el('p',undefined,'gy-universe');originNote.hidden=true;$('.gy-filters').after(originNote);
  let data=null,titles=[],labels=new Map(),match=[],selected=null,visible=[],unitMatches=new Set(),page=0;
  let width=0,height=0,zoom=1,tx=0,ty=0,pending=0,token=0,pinch=null,drag=null;
  let bins=new Map(),labelPoints=[];
  let scope="all",type="all",scopeRows=[],sourceKinds=[],unitBook=[],primary=[],population=[];
  let campusLabels=new Map(),directory,unitSearch=[],primarySet=new Set(),observedRaw=new Set();
  const bibliography=new Map();
  let scrollToPapers=location.hash==="#papers";
  let medicalGraph=null, axisColors=new Map(), axisMethod='m1', aggregateCampuses=null;
  let institutionCatalog, periodSchools;
  let papersFilter={axis:'',campus:'',dept:'',source:''};
  const campusContains=(selected,code)=>!selected||selected===code||directory.mergers.get(code)?.id===selected||aggregateCampuses?.get(selected)?.codes.includes(code);
  const scopeButtons=[...host.querySelectorAll('[data-scope]')];
  const pointers=new Map();
  const fire=(name,detail)=>host.dispatchEvent(new CustomEvent(name,{bubbles:true,detail}));
  for(const [id,name] of Object.entries(kindNames))kind.add(new Option(name,id));
  for(const btn of scopeButtons)btn.onclick=()=>fire('galaxyfilter',{scope:btn.dataset.scope,type});
  kind.onchange=()=>fire('galaxyfilter',{scope,type:kind.value});
  let fieldRegistry, selection={}, fieldUnits=null;
  function currentUnitIds(i){
    const ids=scope==='medicine'?scopeRows[i]:data.papers[i][5];
    return fieldUnits?ids.filter(id=>fieldUnits.has(id)):ids;
  }
  function selectFieldUnits(){
    if(scope!=='stem'&&!hasField(selection))return null;
    const matching=new Set([...matchingUnits(fieldRegistry,data.year,selection,scope==='stem'?stemMajors:undefined)]
      .map(id=>fieldRegistry.units[id].join('\t')));
    const visible=new Set(), includeCollege=includesMedicalCollege(selection);
    unitBook.forEach(([code,,dept],id)=>{
      const collegeOnly=scope==='medicine' && dept==='의과대학 (단과대만 확인)';
      if(matching.has(code+'\t'+dept) || (collegeOnly && includeCollege))visible.add(id);
    });
    return visible;
  }
  function peersFor(i){
    const neighbors=scope==='medicine'?(medicalGraph?.adjacency.get(i)||[]):(data.papers[i][6]||[]);
    const peers=[];
    for(const edge of neighbors)if(primarySet.has(edge[0])){
      peers.push(edge);
      if(peers.length===3)break;
    }
    return peers;
  }
  async function acquireMedicalGraph(sample,year,signal) {
    if(medicalGraph?.year===year&&medicalGraph?.sample===sample)return medicalGraph;
    try {
      const network=await load('medicine-edges-'+sample+'-'+year+'.json',signal);
      if(network.year!==year||network.sample!==sample||!Array.isArray(network.edges))throw Error('연도별 이웃 자료 불일치');
      const adjacency=new Map();
      for(const [a,b,w] of network.edges){
        if(!adjacency.has(a))adjacency.set(a,[]);
        if(!adjacency.has(b))adjacency.set(b,[]);
        adjacency.get(a).push([b,w]);adjacency.get(b).push([a,w]);
      }
      for(const peers of adjacency.values())peers.sort((a,b)=>b[1]-a[1]||a[0]-b[0]);
      return {year,sample,adjacency};
    }catch(error){
      if(signal?.aborted)throw error;
      return null;
    }
  }
  function saveOptions(select,items,initial,selection){
    const options=document.createDocumentFragment();options.append(new Option(initial,''));
    for(const [value,text] of items)options.append(new Option(text,String(value)));
    if(selection && !items.some(([value])=>String(value)===selection)){
      const title=select===campus?aggregateCampuses?.get(selection)?.name||campusLabels.get(selection)||directory.names.get(selection)?.school:
        select===axes?labels.get(Number(selection)):selection;
      options.append(new Option((title||selection)+' · 이 조건에서 0편',selection));
    }
    select.replaceChildren(options);select.value=selection||'';
  }
  function useControls(){
    scopeButtons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scope===scope)));
    kind.value=type;
    const medLink=$('[data-med-clusters]');
    medLink.hidden=scope!=='medicine';
    const destination=new URL('medicine/clusters/',document.baseURI);
    if(type==='journal'||type==='conference')destination.searchParams.set('version',type);
    medLink.querySelector('a').href=destination;
  }
  function rowsForScope(frame,scopes){
    if(!scopes||scopes.year!==frame.year||!scopes.papers||!Array.isArray(scopes.units))throw Error('소속·출처 범위가 연도와 일치하지 않습니다.');
    const allUnits=frame.units.slice(),frameUnit=new Map(allUnits.map(([code,,dept],i)=>[code+'\t'+dept,i]));
    const lookup=scopes.units.map(([code,dept])=>{
      const tag=code+'\t'+dept;
      if(!frameUnit.has(tag)){
        frameUnit.set(tag,allUnits.length);
        allUnits.push([code,directory.rawName(code),dept]);
      }
      return frameUnit.get(tag);
    });
    const medical=[],kinds=[];
    for(const [wid] of frame.papers) {
      const record=scopes.papers[wid];
      if(!record||!['journal','conference','other','unknown'].includes(record[0]))throw Error('검증된 출처 유형 연결 누락');
      const ids=record.slice(1).map(i=>lookup[i]);
      if(ids.some(i=>i===undefined))throw Error('의과대학 소속을 연결할 수 없습니다.');
      medical.push([...new Set(ids)]);kinds.push(record[0]);
    }
    return [medical,kinds,allUnits];
  }
  function loadCampusNames(){
    const names=new Map(unitBook.map(([code,name])=>[code,directory.name(code,name)]));
    observedRaw=new Set(names.keys());
    const titleById=new Map([...names].map(([code,name])=>[directory.mergers.get(code)?.id||code,name]));
    const freq=new Map();
    for(const name of titleById.values())freq.set(name,(freq.get(name)||0)+1);
    campusLabels=new Map([...titleById].map(([id,name])=>[id,freq.get(name)>1?[name,directory.names.get(id)?.branch,id].filter(Boolean).join(' · '):name]));
    for(const [code,name] of names)if(!campusLabels.has(code))campusLabels.set(code,name);
    unitSearch=unitBook.map(([code,,dept])=>[key(campusLabels.get(code)+' '+dept),key(code+' '+dept)]);
  }
  function scopePopulation() {
    useControls();population=[];fieldUnits=selectFieldUnits();
    const campusCodes=new Set(),observedAxes=new Set();
    for(const [i,p] of data.papers.entries()) {
      const ids=currentUnitIds(i);
      if((scope==='medicine'||fieldUnits)&&!ids.length)continue;
      const paperKind=sourceKinds[i];
      if(type==='journal_conf'){
        if(paperKind!=='journal'&&paperKind!=='conference')continue;
      }else if(type!=='all'&&paperKind!==type)continue;
      population.push(i);if(p[1]>0)observedAxes.add(p[1]);
      for(const j of ids)campusCodes.add(unitBook[j][0]);
    }
    const available=[...new Set([...campusCodes].map(code=>directory.mergers.get(code)?.id||code))];
    const campusChoices=available.map(code=>[code,campusLabels.get(code)]);
    for(const [id,record] of aggregateCampuses||[])if(record.codes.some(c=>campusCodes.has(c)))campusChoices.push([id,record.name]);
    campusChoices.sort((a,b)=>a[1].localeCompare(b[1],'ko'));
    const old=papersFilter.campus,source=papersFilter.source||'',merger=directory.mergers.get(old);
    if(merger && old!==merger.id){
      papersFilter.campus=merger.id;
      if(!source && observedRaw.has(old))papersFilter.source=old;
    }
    if(old&&!merger&&!observedRaw.has(old)&&!directory.names.has(old)&&!aggregateCampuses?.has(old)){
      papersFilter.campus='';papersFilter.source='';papersFilter.dept='';
    }
    const chosen=directory.mergers.get(papersFilter.campus);
    if(papersFilter.source&&(!chosen?.codes.includes(papersFilter.source)||!observedRaw.has(papersFilter.source)))papersFilter.source='';
    if(chosen&&papersFilter.dept&&!papersFilter.source&&observedRaw.has(old))papersFilter.source=old;
    if(old!==papersFilter.campus||source!==(papersFilter.source||''))syncPaperFilters('replace');
    saveOptions(campus,campusChoices,'전체 캠퍼스',papersFilter.campus);
    const label={
      stem:'출판 연도에 자연과학·공학 계열 학과가 참여한 고유 논문입니다.',
      medicine:'전국 표본 중 해당 연도 공시와 저자 소속에서 의과대학·의학과·의예과·의학부 소속을 확인한 논문입니다. 세부 학과를 특정할 수 없는 의과대학 주소는 ‘단과대만 확인’으로 표시합니다.',
      all:'자연과학·공학·의학·보건 계열을 포함한 전체 표본입니다.'
    }[scope];
    $('.gy-universe').textContent=label+' '+[fieldLabel(selection),data.year+'년'].filter(Boolean).join(' · ')+' '+kindNames[type]+' '+number(population.length)+'편 · '+number(campusCodes.size)+'개 캠퍼스. 지도 위치와 이웃은 전국 인용망에서 계산했습니다.';
    $('.gy-caption span').textContent=(axisMethod==='m2'?'색과 목록은 제목·초록 키워드 연구축입니다.':'색과 목록은 인용 연구축입니다.')+' 점을 누르면 논문과 이웃을 확인할 수 있습니다.';
    fire('galaxycounts',{papers:population.length,campuses:campusCodes.size,axes:observedAxes.size,year:data.year});
    campusFilter();
  }
  function campusFilter(){
    const merger=directory.mergers.get(campus.value),codes=merger?.codes.filter(code=>observedRaw.has(code))||[];
    const transition=codes.some(c=>merger.retiredCodes.includes(c));
    rawField.hidden=!transition;
    originNote.hidden=!transition;
    if(transition){
      const ref=el('a','대학 통합 연혁');ref.href=merger.source;
      originNote.replaceChildren(document.createTextNode(merger.effectiveDate+' 통합을 반영해 학교 전체는 원소속 코드 간 중복 논문을 한 번 셉니다. 학과는 원소속 코드를 골라 조회합니다. '),ref);
    }
    const originLabel=code=>directory.origin(code)||directory.rawName(code)+' · '+code;
    const nextSource=codes.includes(papersFilter.source)?papersFilter.source:'';
    saveOptions(rawChoice,codes.map(c=>[c,originLabel(c)]),'학교 전체 · 고유 논문',nextSource);
    const names=new Set();
    for(const i of population)for(const j of currentUnitIds(i)) {
      const [code,,name]=unitBook[j];
      if(campusContains(campus.value,code)&&(!rawChoice.value||rawChoice.value===code))names.add(name);
    }
    unit.disabled=transition&&!rawChoice.value;
    saveOptions(unit,unit.disabled?[]:[...names].sort((a,b)=>a.localeCompare(b,'ko')).map(name=>[name,name]),unit.disabled?'원소속 코드를 고른 뒤 학과 선택':'전체 학과',unit.disabled?'':papersFilter.dept);
    departmentFilter();
  }
  function departmentFilter(){
    const code=campus.value,dept=unit.value,axisCounts=new Map(),centers=new Map();
    primary=population.filter(i=>!code&&!dept||currentUnitIds(i).some(j=>{
      const u=unitBook[j];return campusContains(code,u[0])&&(!rawChoice.value||u[0]===rawChoice.value)&&(!dept||u[2]===dept);
    }));
    primarySet=new Set(primary);
    let plotted=0;
    for(const i of primary){
      const p=data.papers[i],axis=p[1];axisCounts.set(axis,(axisCounts.get(axis)||0)+1);
      if(!drawable(p))continue;
      plotted++;
      if(axis<=0)continue;
      if(!centers.has(axis))centers.set(axis,[0,0,0]);
      const c=centers.get(axis);c[0]++;c[1]+=p[2];c[2]+=p[3];
    }
    labelPoints=[...centers].sort((a,b)=>b[1][0]-a[1][0]).map(([k,a])=>[k,a[1]/a[0],a[2]/a[0]]);
    const ordered=[...axisCounts].sort((a,b)=>b[1]-a[1]||a[0]-b[0]);
    saveOptions(axes,ordered.map(([k,n])=>[k,(labels.get(k)||(k===0?'연구축 미배정':'연구축 '+k))+' · '+number(n)+'편']),'전체 연구축',papersFilter.axis);
    $('.gy-year').textContent=data.year+'년 · '+number(plotted)+'편 배치 / 전체 '+number(primary.length)+'편';
    select(null);filter();
  }
  function syncPaperFilters(historyMode='push'){fire('galaxypapers',{...papersFilter,historyMode});}
  campus.onchange=()=>{papersFilter={campus:campus.value,dept:'',axis:'',source:''};campusFilter();syncPaperFilters();};
  rawChoice.onchange=()=>{papersFilter.source=rawChoice.value;papersFilter.dept='';papersFilter.axis='';campusFilter();syncPaperFilters();};
  unit.onchange=()=>{papersFilter.dept=unit.value;papersFilter.axis='';departmentFilter();syncPaperFilters();};
  function loadBibliography(frame,wid,container,valid){
    const shard=Number(wid.slice(-2))%16,file='bibliography/'+frame.year+'-'+shard+'.json';
    if(!bibliography.has(file)){
      const promise=load(file).catch(err=>{bibliography.delete(file);throw err;});
      bibliography.set(file,promise);
      if(bibliography.size>24)bibliography.delete(bibliography.keys().next().value);
    }
    container.textContent='서지정보 조회 중…';
    bibliography.get(file).then(records=>{
      if(!valid())return;
      const [doi,source]=records[wid]||[];
      container.replaceChildren(el('span',(source||'게재처 미확인')+' · '+kindNames[sourceKinds[selected]]));
      let url;
      try{url=doi&&new URL(doi);}catch{/* Missing or malformed DOI. */}
      if(url&&url.protocol==='https:'&&/^(?:dx\.)?doi\.org$/i.test(url.hostname)){
        const a=el('a',url.pathname.slice(1));a.href=url.href;a.target='_blank';a.rel='noopener';a.setAttribute('aria-label','DOI '+a.textContent);container.append(a);
      }else container.append(el('span','DOI 미확인'));
    }).catch(()=>{if(valid())container.textContent='서지정보를 불러오지 못했습니다.';});
  }
  const drawable=p=>p[2]!==null && p[3]!==null;
  const color = k => axisColors.get(k) || unassignedColor;
  const screen=p=>[width/2+tx+(p[2]-.5)*side()*zoom,height/2+ty+(p[3]-.5)*side()*zoom];
  const side=()=>Math.max(5,Math.min(width-22,height-22));
  function paint(){
    pending=0;if(!ctx||!width)return;
    ctx.clearRect(0,0,width,height);bins=new Map();if(!data)return;
    const n=Math.max(1,visible.length),r=Math.min(4.2,(n>10000?1.3:1.8)*Math.pow(zoom,.36));
    const filtering=search.value.trim()||axes.value;
    function dot(i,faded){
      const p=data.papers[i];if(!drawable(p))return;
      const [x,y]=screen(p);if(x < -4 || y < -4 || x>width+4 || y>height+4)return;
      ctx.fillStyle=faded?'#c2cede':color(p[1]);
      ctx.globalAlpha=faded?.17:.78;ctx.fillRect(x-r/2,y-r/2,r,r);
      if(faded)return;
      const cell=Math.floor(x/16)+','+Math.floor(y/16);
      if(!bins.has(cell))bins.set(cell,[]);bins.get(cell).push([i,x,y]);
    }
    if(filtering)for(const i of primary)if(!match[i])dot(i,true);
    for(const i of visible)dot(i,false);
    ctx.globalAlpha=1;
    if(selected!==null && drawable(data.papers[selected])){
      const p=data.papers[selected],[x,y]=screen(p);
      for(const [other] of peersFor(selected)){
        if(!data.papers[other]||!drawable(data.papers[other]))continue;
        const [a,b]=screen(data.papers[other]);ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(a,b);ctx.strokeStyle='#435d89ab';ctx.lineWidth=1.5;ctx.stroke();
        ctx.beginPath();ctx.arc(a,b,3,0,2*Math.PI);ctx.fillStyle=color(data.papers[other][1]);ctx.fill();
      }
      ctx.beginPath();ctx.arc(x,y,6,0,2*Math.PI);ctx.fillStyle=color(p[1]);ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=2;ctx.stroke();ctx.beginPath();ctx.arc(x,y,8,0,2*Math.PI);ctx.strokeStyle='#344a75';ctx.lineWidth=1;ctx.stroke();
    } else if(!filtering){
      const occupied=[];ctx.font='bold 12px PretendardGOV, sans-serif';
      for(const [axis,x,y] of labelPoints){
        const [a,b]=screen([0,axis,x,y]);if(a<35||a>width-35||b<10||b>height-16)continue;
        const label=labels.get(axis)||String(axis), abbr=label.length>28?label.slice(0,26)+'…':label;
        const size=ctx.measureText(abbr).width;
        if(occupied.some(q=>Math.abs(a-q[0])<(size+q[2])/2+7&&Math.abs(b-q[1])<21))continue;
        ctx.textAlign='center';ctx.lineJoin='round';ctx.lineWidth=3.8;ctx.strokeStyle='#fbfcfff5';ctx.strokeText(abbr,a,b);
        ctx.fillStyle='#384962';ctx.fillText(abbr,a,b);occupied.push([a,b,size]);
        if(occupied.length>=Math.min(30,Math.round(6*zoom)))break;
      }
    }
    $('.gy-tools output').textContent=Math.round(zoom*100)+'%';
  }
  function draw(){if(!pending)pending=requestAnimationFrame(paint);}
  function resize(){
    const rect=view.getBoundingClientRect();width=rect.width;height=rect.height;
    const dpr=Math.min(devicePixelRatio||1,2);canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
    ctx?.setTransform(dpr,0,0,dpr,0,0);draw();
  }
  function reset(){zoom=1;tx=ty=0;tip.hidden=true;draw();}
  function scale(z,x=width/2,y=height/2){
    const next=Math.min(64,Math.max(.7,z)),q=next/zoom;
    tx=x-width/2-(x-width/2-tx)*q;ty=y-height/2-(y-height/2-ty)*q;zoom=next;tip.hidden=true;draw();
  }
  function title(i){return titles[i]||('제목 미제공 · '+data.papers[i][0]);}
  function select(i,center=false){
    selected=i;detail.replaceChildren();tip.hidden=true;
    if(i===null){detail.append(el('p','지도에서 점을 선택하거나 아래 목록에서 논문을 찾으세요.'));draw();return;}
    const p=data.papers[i],a=el('a',title(i));a.href='https://openalex.org/'+p[0];a.target='_blank';a.rel='noopener';
    const badge=axisBadge(p[1],'p');badge.append(' · '+data.year+'년');detail.append(a,badge);
    const source=el('div',undefined,'gy-source');
    detail.append(source);
    const frame=data,version=token;
    loadBibliography(frame,p[0],source,()=>data===frame && version===token && selected===i && source.isConnected);
    const schools=currentUnitIds(i).map(v=>unitBook[v]).filter(Boolean).map(u=>campusLabels.get(u[0])+' – '+u[2]+(directory.origin(u[0])?' ('+directory.origin(u[0])+')':''));
    if(schools.length)detail.append(el('p',schools.join(' · '),'gy-aff'));
    const peers=peersFor(i);
    detail.append(el('h3','같은 해의 이웃 논문'),el('p',scope==='medicine'?'의과대학 소속 논문 간에 관측한 같은 해의 연결 중 선택한 출판물 유형·계열·캠퍼스·학과에서 가중치가 큰 이웃을 최대 3편 표시합니다.':'전국망에서 제공하는 같은 해 상위 이웃 최대 3편 중 현재 출판물 유형·계열·캠퍼스·학과에 해당하는 논문입니다.','gy-peer-note'));
    if(!drawable(p))detail.append(el('p','좌표를 계산할 연결 근거가 부족합니다.'));
    if(scope==='medicine'&&!medicalGraph){
      const retry=el('button','의과대학 이웃 자료 다시 불러오기');retry.type='button';
      retry.onclick=async()=>{
        retry.disabled=true;
        const net=await acquireMedicalGraph(frame.sample,frame.year);
        if(data===frame&&selected===i&&scope==='medicine'&&token===version){
          medicalGraph=net;select(i);
        }
      };
      detail.append(el('p','의과대학 이웃 자료를 불러오지 못했습니다.'),retry);
    }else if(!peers.length)detail.append(el('p','제공된 이웃 중 조건에 맞는 논문이 없습니다.'));
    for(const [j,w] of peers){const b=el('button',title(j)+' · '+Number(w).toFixed(2));b.type='button';b.onclick=()=>select(j,true);detail.append(b);}
    if(center && drawable(p)){zoom=Math.max(zoom,4);tx=-(p[2]-.5)*side()*zoom;ty=-(p[3]-.5)*side()*zoom;}
    draw();
  }
  function axisBadge(id,tag){
    const badge=el(tag),shade=color(id);badge.title=shade;
    badge.append(colorSwatch(shade),id?'축 '+id+' · '+labels.get(id):'연구축 미배정');
    return badge;
  }
  function renderList(){
    list.replaceChildren();const start=page*12,end=Math.min(visible.length,start+12);
    for(const i of visible.slice(start,end)){
      const b=el('button',title(i));b.type='button';b.onclick=()=>select(i,true);
      const row=el('div');row.append(b,axisBadge(data.papers[i][1],'small'));list.append(row);
    }
    const plotted=visible.reduce((v,i)=>v+Number(drawable(data.papers[i])),0);
    $('.gy-count').textContent=number(visible.length)+'편 · 좌표가 있는 논문 '+number(plotted)+'편';
    const empty=$('.gy-empty');
    empty.hidden=plotted>0;
    if(!plotted)empty.textContent=visible.length?'조건에 맞는 '+number(visible.length)+'편의 지도 좌표가 없습니다. 아래 논문 목록에서 확인할 수 있습니다.':'조건에 맞는 논문이 없습니다.';
    $('[data-page="prev"]').disabled=page===0;$('[data-page="next"]').disabled=end>=visible.length;
    $('.gy-pager span').textContent=visible.length?(start+1)+'–'+end:'검색 결과 없음';
  }
  function filter(){
    if(!data)return;
    page=0;const q=key(search.value),axis=axes.value;
    unitMatches=new Set(unitSearch.flatMap((names,i)=>names.some(n=>n.includes(q))?[i]:[]));
    match=new Uint8Array(data.papers.length);
    visible=[];
    for(const i of primary){
      const p=data.papers[i];
      if((!axis||String(p[1])===axis)&&(!q||key(p[0]).includes(q)||key(title(i)).includes(q)||currentUnitIds(i).some(j=>unitMatches.has(j)))){
        visible.push(i);match[i]=1;
      }
    }
    if(selected!==null&&!match[selected])select(null);
    renderList();draw();
  }
  function hit(x,y){
    let best=null,dist=64;const col=Math.floor(x/16),row=Math.floor(y/16);
    for(let dx=-1;dx<=1;dx++)for(let dy=-1;dy<=1;dy++)for(const [i,c,r] of bins.get((col+dx)+','+(row+dy))||[]){
      const d=(c-x)**2+(r-y)**2;if(d<dist){dist=d;best=i;}
    }
    return best;
  }
  const pos=e=>{const r=canvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];};
  canvas.addEventListener('wheel',e=>{e.preventDefault();const [x,y]=pos(e);scale(zoom*Math.exp(-Math.max(-120,Math.min(120,e.deltaY))*.005),x,y);},{passive:false});
  canvas.onpointerdown=e=>{
    if(e.button!==0)return;const p=pos(e);canvas.setPointerCapture(e.pointerId);pointers.set(e.pointerId,p);
    if(pointers.size===1)drag={p,tx,ty,moved:false};
    if(pointers.size===2){const [a,b]=[...pointers.values()];pinch={d:Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1])),z:zoom,x:((a[0]+b[0])/2-width/2-tx)/zoom,y:((a[1]+b[1])/2-height/2-ty)/zoom};drag=null;}
  };
  canvas.onpointermove=e=>{
    if(!data)return;const p=pos(e),[x,y]=p;
    if(pointers.has(e.pointerId)){
      pointers.set(e.pointerId,p);tip.hidden=true;
      if(pinch&&pointers.size===2){
        const [a,b]=[...pointers.values()];zoom=Math.min(64,Math.max(.7,pinch.z*Math.hypot(a[0]-b[0],a[1]-b[1])/pinch.d));
        tx=(a[0]+b[0])/2-width/2-pinch.x*zoom;ty=(a[1]+b[1])/2-height/2-pinch.y*zoom;
      }else if(drag){if(Math.hypot(x-drag.p[0],y-drag.p[1])>3)drag.moved=true;tx=drag.tx+x-drag.p[0];ty=drag.ty+y-drag.p[1];}
      draw();return;
    }
    const i=hit(x,y);tip.hidden=i===null;
    if(i!==null){tip.textContent=title(i);tip.style.left=Math.max(3,Math.min(width-tip.offsetWidth-5,x+10))+'px';tip.style.top=Math.max(3,Math.min(height-tip.offsetHeight-3,y+10))+'px';}
  };
  function up(e){
    if(!pointers.has(e.pointerId))return;
    if(e.type==='pointerup'&&drag&&!drag.moved&&!pinch&&data){const i=hit(...pos(e));if(i!==null)select(i);}
    pointers.delete(e.pointerId);pinch=null;drag=null;
    if(pointers.size){const p=[...pointers.values()][0];drag={p,tx,ty,moved:true};}
  }
  canvas.onpointerup=up;canvas.onpointercancel=up;canvas.onpointerleave=()=>tip.hidden=true;
  canvas.onkeydown=e=>{
    if(e.key==='+'||e.key==='=')scale(zoom*1.6);else if(e.key==='-')scale(zoom/1.6);else if(e.key==='Home')reset();
    else if(['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)){tx+=({ArrowLeft:50,ArrowRight:-50}[e.key]||0);ty+=({ArrowUp:50,ArrowDown:-50}[e.key]||0);draw();}
    else return;e.preventDefault();
  };
  $('[data-tool="plus"]').onclick=()=>scale(zoom*1.6);$('[data-tool="minus"]').onclick=()=>scale(zoom/1.6);$('[data-tool="reset"]').onclick=reset;
  enableMapFullscreen(host.closest("main") || host, $('[data-tool="wide"]'), "인용 은하 지도");
  search.oninput=filter;axes.onchange=()=>{papersFilter.axis=axes.value;filter();syncPaperFilters();};
  for(const b of host.querySelectorAll('[data-page]'))b.onclick=()=>{page+=(b.dataset.page==='next'?1:-1);renderList();};
  const observer=new ResizeObserver(resize);observer.observe(view);
  function message(s){loadMsg.textContent=s;loadMsg.hidden=false;}
  return {
    setLoading(){message('인용 은하 지도를 불러오는 중입니다.');},
    setError(txt){message(txt);},
    async update({manifest,sample,method='m1',year,papers={axis:'',campus:'',dept:'',source:''},scope:nextScope='all',type:nextType='all',directory:nextDirectory,selection:nextSelection={},fieldRegistry:registry,lineages,signal}){
      const seq=++token;
      selection=nextSelection;fieldRegistry=registry;
      papersFilter={...papers,dept:lineages.at(papers.source||papers.campus,papers.dept,year)};
      if(papersFilter.dept!==papers.dept)syncPaperFilters("replace");
      scope=nextScope;
      type=Object.hasOwn(kindNames,nextType)?nextType:'all';useControls();
      const medicalTask=scope==='medicine'?acquireMedicalGraph(sample,year,signal):null;
      if(data&&data.year===year&&data.sample===sample&&method===axisMethod){
        const net=await medicalTask;
        if(seq!==token||signal?.aborted)return;
        if(scope==='medicine')medicalGraph=net;
        loadMsg.hidden=true;reset();scopePopulation();return;
      }
      const [frame,scopes,net,keyword,institutions,universities]=await Promise.all([
        load(sample+'-'+year+'.json',signal),load('scopes-'+year+'.json',signal),
        medicalTask,
        method==='m2'?load('keyword-axes-'+sample+'-'+year+'.json',signal):null,
        institutionCatalog||load('../trend-institutions.json',signal),
        periodSchools||load('../periods/schools.json',signal)
      ]);
      const chunks=await Promise.all(frame.titleChunks.map(c=>load(c.file,signal)));
      if(seq!==token||signal?.aborted)return;
      if(keyword){
        if(keyword.year!==year||keyword.sample!==sample||keyword.axes.length!==frame.papers.length)
          throw Error('키워드 연구축과 논문 수가 일치하지 않습니다.');
        frame.papers.forEach((p,i)=>{p[1]=keyword.axes[i];});
      }
      institutionCatalog=institutions;periodSchools=universities;
      aggregateCampuses=new Map();
      for(const g of institutions.institutions){
        aggregateCampuses.set(g.code,{name:g.school+' · 학교 전체',codes:g.sourceCodes});
        for(const c of g.campuses)aggregateCampuses.set(c.code,{name:g.school+' · '+c.name+'캠퍼스',codes:c.sourceCodes});
      }
      for(const g of universities){
        const codes=g.years[year];
        if(codes?.length){
          const name=nextDirectory.rawName(codes[0],g.school).split('(')[0].trim();
          aggregateCampuses.set(g.code,{name:name+' · 학교 전체',codes});
        }
      }
      directory=nextDirectory;
      const [medical,kinds,allUnits]=rowsForScope(frame,scopes);
      const nextTitles=Array(frame.papers.length);
      frame.titleChunks.forEach((c,i)=>{if(chunks[i].length!==c.end-c.start)throw Error('제목 수 불일치');chunks[i].forEach((s,j)=>nextTitles[c.start+j]=s);});
      medicalGraph=net;data=frame;titles=nextTitles;scopeRows=medical;sourceKinds=kinds;unitBook=allUnits;
      axisMethod=method;
      const caption=method==='m2'?'키워드 연구축':'인용 연구축';
      axes.parentElement.firstChild.textContent=caption;axes.setAttribute('aria-label',caption);
      const m=manifest.models[method+'-'+sample];labels=new Map(m.axes.map(a=>[a.id,a.label]));axisColors=new Map(m.axes.map(a=>[a.id,axisColor(method,sample,a.id)]));loadCampusNames(data);
      loadMsg.hidden=true;reset();scopePopulation();resize();
      if(scrollToPapers){scrollToPapers=false;requestAnimationFrame(()=>$('.gy-results').scrollIntoView());}
    }
  };
}
