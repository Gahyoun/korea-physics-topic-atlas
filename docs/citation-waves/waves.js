'use strict';

(async function start() {
  const $ = id => document.getElementById(id);
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const fmt = n => n.toLocaleString('ko-KR');
  const ns = 'http://www.w3.org/2000/svg';
  function svg(name, attrs) {
    const node = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    return node;
  }
  let d;
  try {
    const response = await fetch('waves.json');
    if (!response.ok) throw Error();
    d = await response.json();
  } catch {
    $('loading').textContent = '시계열을 읽지 못했습니다. 새로고침하거나 전국 그림과 CSV를 이용해 주세요.';
    return;
  }
  const lookup = new Map(d.clusters.map(c => [c.id, c]));
  const schools = new Map(d.schools.map(s => [s.school, s]));
  const topicIndex = new Map(d.topics.map((id, i) => [id, i]));
  const national = new Map(d.national.rows.map(r => [r.year, r]));
  const stat = d.clusters.filter(c => c.is_stat_physics);
  const params = new URLSearchParams(location.search);
  const view = () => document.querySelector('input[name=mode]:checked').value;
  let focus = params.get('focus') || '', all = false;
  let visible = [], positions = [], years = [], activeYear = Number(params.get('year')) || 2025;
  const setOptions = (select, options) => select.replaceChildren(...options.map(([v, t]) => new Option(t, v)));
  setOptions($('school'), [['national', '전국'], ...Array.from(schools.keys(), s => [s, s])]);
  setOptions($('topic'), d.clusters.map(c => [c.id, c.label]));
  if (params.get('view') === 'field') document.querySelector('[name=mode][value=field]').checked = true;
  if (schools.has(params.get('school'))) $('school').value = params.get('school');
  if (lookup.has(params.get('topic'))) $('topic').value = params.get('topic');
  if (['lq','count','share'].includes(params.get('metric'))) $('metric').value = params.get('metric');
  $('partial').checked = params.get('partial') === '1';
  $('statShortcut').hidden = stat.length === 0;
  function syncUrl() {
    const p = new URLSearchParams();
    p.set('view', view());
    if (view() === 'field') p.set('topic', $('topic').value);
    else if ($('school').value !== 'national') p.set('school', $('school').value);
    if ($('metric').value !== 'share') p.set('metric', $('metric').value);
    if ($('partial').checked) p.set('partial','1');
    if (focus) p.set('focus', focus);
    p.set('year', activeYear);
    history.replaceState(null, '', '?' + p + location.hash);
  }
  function datum(row, id, metric) {
    if (row.total == null) return {value:null, n:null, total:null};
    const missing = id === 'missing';
    const k = missing ? row.missing : row.counts[topicIndex.get(id)];
    let value = k;
    if (metric === 'share') value = row.total ? 100 * k / row.total : null;
    if (metric === 'lq') {
      const n = national.get(row.year);
      const otherCount = missing ? 0 : n.counts[topicIndex.get(id)] - k;
      const otherBase = n.classified - row.classified;
      value = !missing && row.classified >= 10 && otherCount > 0 && otherBase > 0
        ? (k / row.classified) / (otherCount / otherBase) : null;
    }
    return {value, n:k, total:row.total, classified:row.classified};
  }
  const unit = () => ({count:'편',share:'%',lq:'배'})[$('metric').value];
  const display = v => v == null ? '—' : ($('metric').value === 'count' ? fmt(v) : v.toFixed(1)) + unit();
  function series() {
    const forSchool = view() === 'school';
    const id = $('topic').value;
    const sd = schools.get($('school').value) || d.national;
    const metric = $('metric').value;
    const dims = forSchool ? d.clusters.concat(metric === 'lq' ? [] : [d.unclassified]) : d.schools;
    const lines = dims.map(item => {
      const topic = forSchool ? item : lookup.get(id);
      const source = forSchool ? sd : item;
      const values = source.rows.slice(0,years.length).map(row => datum(row, topic.id, metric));
      const sum = values.reduce((s,v,i) => s + (years[i]<=2025 ? (v.n || 0) : 0), 0);
      return {key:forSchool?topic.id:item.school,label:forSchool?topic.label:item.school,color:topic.color,
        stroke:topic.stroke,stat:topic.is_stat_physics,values,sum};
    }).sort((a,b) => b.sum-a.sum || a.label.localeCompare(b.label,'ko'));
    if (all) return lines;
    const top = new Set(lines.filter(l => l.key !== 'missing').slice(0,8).map(l => l.key));
    if (focus) top.add(focus);
    if (forSchool) for (const c of stat) top.add(c.id);
    return lines.filter(l => top.has(l.key));
  }
  function nicest(v) {
    if (!(v>0)) return 1;
    const scale = 10 ** Math.floor(Math.log10(v));
    return [1,1.25,1.5,2,2.5,3,4,5,6,8,10].map(i=>i*scale).find(t=>t>=v) || 10*scale;
  }
  function yearX(i) { return 6+(988*i/(years.length-1)); }
  function curve(run) {
    let path = 'M '+run[0][0]+','+run[0][1];
    for (let i=1; i<run.length; i++) {
      const [x,y]=run[i],[xp,yp]=run[i-1], m=(x+xp)/2;
      path+=' C '+m+','+yp+' '+m+','+y+' '+x+','+y;
    }
    return path;
  }
  function drawLane(l, max) {
    const graph=svg('svg',{viewBox:'0 0 1000 56',preserveAspectRatio:'none','aria-hidden':'true'});
    const base=51,point=(i,v)=>[yearX(i),base-43*v/max];
    graph.append(svg('line',{x1:6,x2:994,y1:base,y2:base,stroke:'#d0d9e7','vector-effect':'non-scaling-stroke'}));
    for(let j=0;j<years.length;j++) {
      const x=yearX(j);
      graph.append(svg('line',{x1:x,x2:x,y1:4,y2:base,stroke:'#e1e7f1','stroke-width':.7,'vector-effect':'non-scaling-stroke'}));
    }
    let run=[];
    function close() {
      if (!run.length) return;
      const path=curve(run), last=run[run.length-1];
      graph.append(svg('path',{d:path+' L '+last[0]+','+base+' L '+run[0][0]+','+base+' Z',fill:l.color}));
      graph.append(svg('path',{d:path,fill:'none',stroke:l.stroke,'stroke-width':2,'vector-effect':'non-scaling-stroke'}));
      if(run.length===1) graph.append(svg('circle',{cx:run[0][0],cy:run[0][1],r:2.9,fill:l.stroke}));
      run=[];
    }
    l.values.forEach((v,i)=>{
      if(v.value==null){close();return;}
      const p=point(i,v.value);
      if(years[i]===2026){
        close();
        if(i && l.values[i-1].value!=null) graph.append(svg('path',{d:curve([point(i-1,l.values[i-1].value),p]),fill:'none',stroke:l.stroke,'stroke-width':2,'stroke-dasharray':'4 3','vector-effect':'non-scaling-stroke'}));
        graph.append(svg('circle',{cx:p[0],cy:p[1],r:3,fill:'white',stroke:l.stroke,'stroke-width':1.5}));
      }else run.push(p);
    });
    close();
    const cursor=svg('line',{y1:2,y2:53,stroke:'#4c5a73','stroke-width':1,'stroke-dasharray':'2 3','vector-effect':'non-scaling-stroke'});
    graph.append(cursor);
    function read(e){
      const b=graph.getBoundingClientRect(), ix=Math.round((1000*(e.clientX-b.left)/b.width-6)/988*(years.length-1));
      const y=years[Math.max(0,Math.min(ix,years.length-1))];
      if(y!==activeYear) selectYear(y);
    }
    graph.addEventListener('pointermove',e=>{if(e.pointerType==='mouse')read(e)});
    graph.addEventListener('pointerdown',read);
    return {graph,cursor};
  }
  function selectYear(y) {
    activeYear=Number(y);$('year').value=String(y);
    const i=years.indexOf(activeYear);if(i<0)return;
    $('value-heading').textContent=activeYear+'년';
    for(const [l,cursor,host] of positions){
      const v=l.values[i], x=yearX(i);
      cursor.setAttribute('x1',x);cursor.setAttribute('x2',x);
      host.replaceChildren(el('span',display(v.value)));
      const denom=$('metric').value==='lq'?v.classified:v.total;
      if(v.n!=null)host.append(el('span',fmt(v.n)+'/'+fmt(denom)+'편','small'));
    }
  }
  function fillTable() {
    if (!$('tableSection').open) return;
    const table=$('chartTable');table.replaceChildren();
    table.createCaption().textContent=$('chart-title').textContent+' · '+unit();
    const head=table.createTHead().insertRow();
    for (const col of ['분야·학교',...years.map(y=>String(y)+(y===2026?'*':''))]) {
      const th=el('th',col);th.scope='col';head.append(th);
    }
    const body=table.createTBody();
    for(const l of visible){
      const tr=body.insertRow(), th=el('th',l.label);th.scope='row';tr.append(th);
      for(const v of l.values) tr.insertCell().textContent=display(v.value);
    }
  }
  function render(save=false) {
    const forSchool=view()==='school', nat=$('school').value==='national';
    $('schoolLabel').hidden=!forSchool;$('topicLabel').hidden=forSchool;
    const lq=$('metric').querySelector('[value=lq]');lq.disabled=forSchool&&nat;
    if (lq.disabled&&$('metric').value==='lq') $('metric').value='share';
    years=d.years.filter(y=>y<=2025||$('partial').checked);
    activeYear=years.includes(activeYear)?activeYear:years[years.length-1];
    setOptions($('year'),years.map(y=>[String(y),String(y)+(y===2026?' (부분)':'')]));
    visible=series();positions=[];
    const max=nicest(Math.max(0,...visible.flatMap(l=>l.values.map(v=>v.value||0))));
    const title=forSchool?(nat?'전국':$('school').value)+' · 연구 분야별 추이':lookup.get($('topic').value).label+' · 대학별 추이';
    $('chart-title').textContent=title;
    $('chart-summary').textContent='공통 세로 눈금 0–'+display(max)+' · '+(all?'전체 목록':forSchool?'완전연도 누적 편수 상위 8개와 통계물리 군집':'이 분야 누적 편수 상위 8개 대학')+' · '+visible.length+'개 시계열';
    $('showAll').textContent=all?'주요 목록 보기':'목록 전체 보기';$('showAll').setAttribute('aria-pressed',String(all));
    const host=$('chart');host.replaceChildren();
    const axes=el('div',undefined,'year-line');axes.append(el('span',forSchool?'인용 군집':'대학'));
    const ticks=el('div');ticks.style.cssText='position:relative;height:22px;';
    years.forEach((y,i)=>{
      if(i===0||i===years.length-1||(y%2===0&&i<years.length-2)){
        const t=el('span',i===0?String(y):String(y).slice(2)+(y===2026?'*':''));
        t.style.cssText='position:absolute;left:'+yearX(i)/10+'%;transform:translateX('+(i===0?'0':i===years.length-1?'-100%':'-50%')+')';ticks.append(t);
      }
    });
    const yr=el('span');yr.id='value-heading';yr.style.textAlign='right';axes.append(ticks,yr);host.append(axes);
    for(const l of visible){
      const row=el('div',undefined,'wave-row'),label=el('div',undefined,'row-name');
      const dot=el('i');dot.style.background=l.color;label.append(dot,document.createTextNode(l.label));
      const {graph,cursor}=drawLane(l,max), value=el('div',undefined,'value');
      row.append(label,graph,value);host.append(row);positions.push([l,cursor,value]);
    }
    $('chart-note').textContent=($('metric').value==='lq'?'특화도는 분류된 논문 중 해당 분야의 비중을 같은 해 해당 학교를 제외한 전국 비중으로 나눈 값이다. 학교에서 분류된 논문이 10편 미만이거나 비교 분모가 없으면 비운다. ':'비중은 군집 논문 수를 분류 유보를 포함한 해당 학교·연도의 전체 논문 수로 나눈 값이다. ')+
      '공란은 값이 없는 해이고, 0은 관측된 0편이다. 2026년을 선택하면 부분연도 값을 점선으로 연결한다.';
    selectYear(activeYear);fillTable();if(save)syncUrl();
  }
  for(const c of document.querySelectorAll('input[name=mode], #school, #topic, #metric, #partial')) c.addEventListener('change',()=>{focus='';render(true)});
  $('showAll').onclick=()=>{all=!all;render()};
  $('year').onchange=()=>{selectYear($('year').value);syncUrl()};
  $('statShortcut').onclick=()=>{
    const old=view()==='field' ? stat.findIndex(c=>c.id===$('topic').value) : -1;
    document.querySelector('[name=mode][value=field]').checked=true;
    $('topic').value=stat[(old+1)%stat.length].id;all=false;focus='';render(true);
  };
  $('tableSection').addEventListener('toggle',fillTable);
  $('loading').hidden=true;$('interactive').hidden=false;
  render();
})();
