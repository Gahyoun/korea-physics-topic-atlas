'use strict';

const el = id => document.getElementById(id);
const create = (tag, text) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  return node;
};
const svg = (tag, attrs = {}) => {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
};
const tracks = {all: '전체 계열', physics: '물리 계열', education: '물리교육 계열', related: '인접 계열'};
const dashes = ['', '9 4', '2 3', '10 3 2 3', '5 3 2 3'];
const state = {view:'topics', track:'physics', unit:'nat:physics', compare:[], axis:'top', layout:'lanes',
  measure:'count', start:2014, end:2026, focus:2025};
const supplemental = [
  ['stat_venue','통계물리 · 두 학술지',['PRE','Physical Review E','Physica A','저널','학술지']],
  ['stat_text','통계물리 · 논문 표현',['statistical physics','통계물리','표현']],
  ['stat_union','통계물리 · 두 기준 합집합',['statistical physics','PRE','Physica A','합집합']]
];
let db, axes, units, series = [], snapshots = [], availableAxes = [];
const indexed = new Map();
const squish = value => String(value).normalize('NFKC').replace(/\s+/g,'').toLowerCase();
const matches = (hay,query) => squish(hay).includes(squish(query));
const currentYears = () => db.years.filter(year => year >= state.start && year <= state.end);
const partial = year => year === db.metadata.partial_year;
const yearLabel = year => String(year) + (partial(year) ? '*' : '');
const number = value => value == null ? '—' : value.toLocaleString('ko-KR');
const formatted = value => value == null ? '—' : state.measure === 'share' ? (value*100).toFixed(1)+'%' : number(value)+'편';
const latest = unit => unit.history.at(-1)?.names.join(' / ') || '명칭 미상';
const entityLabel = unit => unit.national ? '전국 · '+tracks[unit.track] :
  unit.school + (unit.city ? ' ('+unit.city+')' : '') + ' · '+latest(unit);
const labelAt = (unit,year) => {
  if (unit.national) return entityLabel(unit);
  if (unit.constituent) return unit.school+' · '+unit.constituent;
  const item = unit.history.find(entry => entry.year === year);
  return item ? (item.school || unit.school)+' · '+item.names.join(' / ') : unit.school+' · 편제 미관측';
};
const activeUnits = () => (state.view === 'topics' ? [state.unit] : state.compare).map(id=>units.get(id)).filter(Boolean);
const getRow = (unit, year) => indexed.get(unit.id)?.get(year);
function options(select, items, wanted) {
  const frag = document.createDocumentFragment();
  items.forEach(([value,label]) => { const option = create('option',label); option.value = value; frag.append(option); });
  select.replaceChildren(frag);
  if (items.some(([value])=>String(value)===String(wanted))) select.value = wanted;
}
function getValue(axis, row) {
  if (!row?.registered) return null;
  if (axis.extra) {
    const value = row[axis.id];
    if (value == null || (state.measure === 'share' && !row.n_total)) return null;
    return state.measure === 'share' ? value/row.n_total : value;
  }
  return (state.measure === 'share' ? row.shares : row.counts)?.[axis.index] ?? null;
}
function obsStatus(axis,row,value) {
  if (!row?.registered) return row?.statusText || '편제 미관측';
  if (value == null) return '분모 없음';
  if (row.n_total === 0) return '귀속 논문 0편';
  if (!axis.extra && row.n_classified === 0) return '분류 논문 0편';
  return partial(row.year) ? '부분 연도' : '관측';
}
function national(track) { return 'nat:'+track; }
function candidateUnits() {
  const query = el('entitySearch').value.trim();
  return [...units.values()].filter(unit => (state.track === 'all' || unit.track === state.track) &&
    matches(unit.search,query));
}
function populateUnits() {
  const eligible = candidateUnits(), selected = el('unit').value;
  options(el('unit'),eligible.map(unit=>[unit.id,entityLabel(unit)]), state.view==='topics' ? state.unit : selected);
  el('emptySearch').hidden = eligible.length > 0;
  if (state.view === 'topics') state.unit = el('unit').value;
  el('unit').disabled = !eligible.length;
  el('add').disabled = !eligible.length || state.compare.length>=5 || state.compare.includes(el('unit').value);
}
function chooseComparison() {
  const group = [...units.values()].filter(unit=> !unit.national && (state.track==='all' || unit.track===state.track));
  const priority = [group.find(unit => unit.school.startsWith('강원대') && unit.city?.includes('춘천')),
    group.find(unit=>unit.school==='서울대학교'), ...group];
  return [...new Set([state.unit || national(state.track), ...priority.filter(Boolean).map(unit=>unit.id)])].slice(0,3);
}
function populateAxes() {
  const query = el('axisSearch').value.trim(), filter = axis => matches([axis.id,axis.label,...axis.keywords].join(' '),query);
  availableAxes = axes.filter(filter);
  const list = availableAxes.map(axis=>[axis.id,(axis.extra?'보조 · ':'')+axis.label]);
  if (state.view === 'topics' && list.length) {
    if (!query) list.unshift(['top','주요 6개 축 · 해당 기간 대표축 논문 수 기준'],['all','모든 연구축과 보조 지표']);
    else list.unshift(['filtered','검색한 축 전체 ('+availableAxes.length+'개)']);
  }
  options(el('axis'),list,state.axis);
  state.axis = el('axis').value;
  el('axis').disabled = !list.length;
}
function selectAxes(unit) {
  if (state.axis==='top' && unit) {
    const ranked = axes.filter(axis=>!axis.extra).map(axis=>[axis,currentYears().reduce((sum,y)=>sum+(getRow(unit,y)?.counts?.[axis.index] || 0),0)]);
    return ranked.sort((a,b)=>b[1]-a[1] || a[0].index-b[0].index).slice(0,6).map(item=>item[0]);
  }
  if (state.axis==='all' || state.axis==='filtered') return availableAxes;
  return axes.filter(axis=>axis.id===state.axis);
}
function buildSeries() {
  const selected = activeUnits(), topics = selectAxes(selected[0]);
  return selected.flatMap((unit,j)=>topics.map(axis=>({
    unit, axis, color:axis.color, dash:state.view==='departments' ? dashes[j] : '',
    marker:state.view==='departments' ? j : 0,
    name:state.view==='departments' ? entityLabel(unit) : axis.label,
    values:currentYears().map(year=>getValue(axis,getRow(unit,year)))
  })));
}
function formatRange(a,b) { return a===b ? String(a) : a+'–'+b; }
function showHistory() {
  const host = el('histories'); host.replaceChildren();
  const list = activeUnits().filter(unit=>!unit.national);
  if (!list.length) { host.append(create('p','개별 학과를 선택하면 공시된 대학명과 학과명의 변화를 볼 수 있습니다.')); return; }
  list.forEach(unit=>{
    const p=create('p'), b=create('strong',entityLabel(unit)); p.append(b); host.append(p);
    const ranges=[];
    unit.history.forEach(item=>{
      const name=(item.school || unit.school)+' · '+item.names.join(' / '), prior=ranges.at(-1);
      if (prior && prior.end+1===item.year && prior.name===name) prior.end=item.year;
      else ranges.push({start:item.year,end:item.year,name});
    });
    const ul=create('ul');
    ranges.forEach(r=>ul.append(create('li',formatRange(r.start,r.end)+'년 · '+r.name)));
    host.append(ul);
  });
}
function showTray() {
  const compare = state.view==='departments';
  el('add').hidden=!compare; el('selectionTray').hidden=!compare;
  el('selectionTray').replaceChildren();
  if (!compare) return;
  state.compare.forEach(id=>{
    const unit=units.get(id), button=create('button',entityLabel(unit)+' ×');
    button.type='button'; button.setAttribute('aria-label',entityLabel(unit)+' 비교에서 제거');
    button.onclick=()=>{state.compare=state.compare.filter(other=>other!==id); render(); el('add').focus();};
    el('selectionTray').append(button);
  });
  const note=create('span',state.compare.length+'/5개'); note.className='stamp'; el('selectionTray').append(note);
  el('add').disabled=state.compare.length>=5 || !el('unit').value || state.compare.includes(el('unit').value);
}
function titleBlock() {
  const selected=activeUnits(), unit=selected[0], comparisons=state.view==='departments', topic=series[0]?.axis;
  el('context').textContent=tracks[state.track]+'　·　'+formatRange(state.start,state.end)+'년';
  el('chartTitle').textContent=comparisons ? (topic?.label || '주제축 선택')+' 비교' : unit ? entityLabel(unit) : '학과 선택';
  if (comparisons) el('descrip').textContent='선택한 '+selected.length+'개 집단의 같은 주제축을 비교합니다.';
  else if (!unit) el('descrip').textContent='대학·학과 검색 조건을 조정해 주세요.';
  else if (unit.national) {
    const n=[...units.values()].filter(u=>!u.national && (unit.track==='all' || u.track===unit.track)).length;
    el('descrip').textContent=n+'개 공시 계보에서 확인된 논문을 OpenAlex 논문 ID별로 한 번씩 집계합니다.';
  } else {
    const region=[unit.region,unit.city].filter(Boolean).join(' ');
    el('descrip').textContent=(region?region+' · ':'')+'공시 명칭 이력 '+unit.history.length+'개 연도';
  }
  const extra=series.some(s=>s.axis.extra);
  el('metricNote').textContent=(state.measure==='count' ? '논문 수는 각 논문에서 비중이 가장 큰 대표축에 1편씩 배정합니다.' :
    '연구축 비중은 논문별 주제 가중치 합을 해당 연도 분류 논문 수로 나눈 값입니다.')+
    (extra ? ' 초록색 보조 지표는 확인된 논문 수이며, 비중은 전체 귀속 논문을 분모로 씁니다.' : '')+
    (state.layout==='lanes' ? ' 모든 행의 세로 눈금은 같습니다.' : ' 모든 선의 세로 눈금은 같습니다.');
}
const swatch = color => { const sw=create('span'); sw.className='sw'; sw.style.setProperty('--line',color); sw.setAttribute('aria-hidden','true'); return sw; };
function axisFocus(id) { state.axis=id; populateAxes(); render(); }
function legend() {
  const host=el('plotLegend'); host.replaceChildren();
  for (let i=0;i<series.length;i++) {
    const item=series[i], btn=create('button'); btn.type='button';
    if (state.view==='topics') {
      btn.append(swatch(item.color),document.createTextNode(item.name));
      btn.title=item.axis.keywords.join(' · ');
      btn.setAttribute('aria-label',item.name+' 한 축만 보기');
      btn.onclick=()=>axisFocus(item.axis.id);
    } else {
      const icon=svg('svg',{class:'legend-line',viewBox:'0 0 32 9','aria-hidden':'true'});
      icon.append(svg('path',{d:'M0,5H32',stroke:item.color,'stroke-width':2,'stroke-dasharray':item.dash}));
      btn.append(icon,document.createTextNode(item.name));
      btn.setAttribute('aria-label',item.name+'의 여러 주제축 보기');
      btn.onclick=()=>{state.view='topics';state.unit=item.unit.id;state.axis='top';el('entitySearch').value='';el('axisSearch').value='';refreshControls();};
    }
    host.append(btn);
  }
}
function svgText(host,x,y,text,anchor='middle') {
  const label=svg('text',{x,y,class:'axis-tick','text-anchor':anchor});
  label.textContent=text; host.append(label);
}
function niceMax(max) {
  if (!(max>0)) return state.measure==='share' ? .05 : 1;
  const scale=10**Math.floor(Math.log10(max)), ratio=max/scale;
  const rounded = [1,1.25,1.5,2,2.5,3,4,5,6,7.5,8,9,10].find(n=>n>=ratio);
  return state.measure==='share' ? Math.min(1,rounded*scale) : Math.ceil(rounded*scale);
}
function marker(host,x,y,item,r=2.6) {
  const attrs={fill:item.color,stroke:'var(--card)','stroke-width':.6};
  switch (item.marker) {
    case 1: host.append(svg('rect',{...attrs,x:x-r,y:y-r,width:2*r,height:2*r})); break;
    case 2: host.append(svg('path',{...attrs,d:'M'+x+','+(y-r*1.4)+'l'+(r*1.4)+','+(r*1.4)+'l'+(-r*1.4)+','+(r*1.4)+'l'+(-r*1.4)+','+(-r*1.4)+'Z'})); break;
    case 3: host.append(svg('path',{...attrs,d:'M'+x+','+(y-r*1.4)+'l'+(r*1.4)+','+(r*2.4)+'h'+(-r*2.8)+'Z'})); break;
    case 4: host.append(svg('circle',{cx:x,cy:y,r,fill:'var(--card)',stroke:item.color,'stroke-width':1.7})); break;
    default: host.append(svg('circle',{...attrs,cx:x,cy:y,r}));
  }
}
function plot() {
  const host=el('chart'); host.replaceChildren();
  if (!series.length) {
    const note=create('p', el('axis').disabled ? '검색 조건에 맞는 주제축이 없습니다.' :
      state.view==='departments' ? '비교할 학과를 추가하세요.' : '학과를 선택하면 연도별 변화가 표시됩니다.');
    note.className='chart-empty';host.append(note);return;
  }
  const years=currentYears(), inner=create('div');inner.className='chart-inner';host.append(inner);
  const head=create('div');head.className='axis-head'; const cap=create('div',state.measure==='count'?'논문 수 (편)':'비중 (%)');
  const hsvg=svg('svg',{height:28,'aria-hidden':'true'});head.append(cap,hsvg);inner.append(head);
  const width=Math.max(300,Math.round(hsvg.getBoundingClientRect().width)), left=26,right=width-29;
  const x=i=>years.length===1 ? (left+right)/2 : left+i*(right-left)/(years.length-1);
  const axisMax=niceMax(Math.max(0,...series.flatMap(item=>item.values.filter(Number.isFinite))));
  hsvg.setAttribute('viewBox','0 0 '+width+' 28');
  years.forEach((y,i)=>{ if (years.length<=8 || width>=580 || i%2===0 || i===years.length-1) svgText(hsvg,x(i),19,yearLabel(y)); });
  const events=new Map();
  for(const unit of activeUnits().filter(u=>!u.national)) {
    let prev;
    for(const current of unit.history) {
      if(prev && prev.year===current.year-1 && years.includes(current.year)) {
        const names=h=>[...h.names].sort().join(' / ');
        if(names(prev)!==names(current) || prev.school!==current.school) {
          const text=(prev.school||unit.school)+' · '+names(prev)+' → '+(current.school||unit.school)+' · '+names(current);
          if(!events.has(current.year))events.set(current.year,[]);
          events.get(current.year).push(text);
        }
      }
      prev=current;
    }
  }
  if(events.size){
    const strip=create('div');strip.className='axis-head';
    const label=create('div','공시 명칭 변화');strip.append(label);
    const lane=create('div');lane.className='event-lane';strip.append(lane);
    years.forEach((year,i)=>{
      if(!events.has(year))return;
      const btn=create('button','◆');btn.type='button';btn.className='event-point';
      btn.style.left=(100*x(i)/width)+'%';btn.title=year+'년 · '+events.get(year).join(' / ');
      btn.setAttribute('aria-label',btn.title);btn.onclick=()=>{updateFocus(year);if(el('historyDetails'))el('historyDetails').open=true;el('message').textContent=btn.title;};
      lane.append(btn);
    });inner.append(strip);
  }
  const overlay=state.layout==='overlay', bands=overlay ? [series] : series.map(s=>[s]);
  for (const band of bands) {
    const lane=create('div');lane.className='lane';
    const name=create('div');name.className='lane-name';
    const txt=create('div');txt.append(create('span',overlay?'공통 눈금':band[0].name));
    const maxLabel=state.measure==='share' ? (axisMax*100).toLocaleString('ko-KR',{maximumFractionDigits:1})+'%' : number(axisMax)+'편';
    txt.append(create('small','0 – '+maxLabel));
    if (!overlay) name.append(swatch(band[0].color)); name.append(txt);
    const h=overlay ? 266 : 69, base=h-8, top=10;
    const graph=svg('svg',{viewBox:'0 0 '+width+' '+h,height:h,role:'img',tabindex:'0',
      'aria-label':(overlay?'겹쳐 보기':band[0].name)+', 연간 변화. 좌우 방향키로 연도 확인.', 'aria-describedby':'chartHelp'});
    lane.append(name,graph);inner.append(lane);
    const yPos=v=>base-(v/axisMax)*(base-top);
    const pi=years.findIndex(partial);
    if (pi>=0) {
      const xp=years.length===1 ? 0 : (x(pi)+x(Math.max(0,pi-1)))/2;
      graph.append(svg('rect',{x:xp,y:0,width:width-xp,height:h,class:'partial-band'}));
    }
    years.forEach((y,i)=>graph.append(svg('line',{x1:x(i),x2:x(i),y1:0,y2:base,class:'gridline'})));
    graph.append(svg('line',{x1:left,x2:right,y1:base,y2:base,class:'baseline'}));
    if (overlay) {
      [axisMax/2,axisMax].forEach(value=>{
        graph.append(svg('line',{x1:left,x2:right,y1:yPos(value),y2:yPos(value),class:'gridline','stroke-dasharray':'3 5'}));
        const label=state.measure==='share'?(value*100).toLocaleString('ko-KR',{maximumFractionDigits:1})+'%':number(value);
        svgText(graph,left,yPos(value)+13,label,'start');
      });
    }
    for (const item of band) {
      const runs=[]; let run=[];
      item.values.forEach((v,i)=>{
        if (Number.isFinite(v)) run.push([x(i),yPos(v)]);
        else if (run.length) {runs.push(run);run=[];}
      });
      if (run.length) runs.push(run);
      for (const points of runs) {
        const path=points.map(([xp,yp],i)=>(i?'L':'M')+xp+','+yp).join('');
        if (!overlay && points.length>1) {
          graph.append(svg('path',{d:path+'L'+points.at(-1)[0]+','+base+'L'+points[0][0]+','+base+'Z',fill:item.color,'fill-opacity':.09}));
        }
        if (points.length>1) graph.append(svg('path',{d:path,stroke:item.color,'stroke-width':2,fill:'none','stroke-dasharray':item.dash,'stroke-linejoin':'round'}));
        points.forEach(([xp,yp])=>marker(graph,xp,yp,item));
      }
    }
    const focusLine=svg('line',{x1:0,x2:0,y1:0,y2:base,class:'yearcursor'});
    graph.append(focusLine);
    graph._cursor=year=>{const i=years.indexOf(year); focusLine.setAttribute('x1',x(i));focusLine.setAttribute('x2',x(i));};
    const locate=event=>{
      if(years.length===1)return 0;
      const rect=graph.getBoundingClientRect(), at=(event.clientX-rect.left)*width/rect.width;
      return Math.min(years.length-1,Math.max(0,Math.round((at-left)*(years.length-1)/(right-left))));
    };
    const describe=i=>yearLabel(years[i])+'년\n'+band.map(item=> {
      const row=getRow(item.unit,years[i]), v=item.values[i];
      return item.name+'　'+(v==null?obsStatus(item.axis,row,v):formatted(v));
    }).join('\n');
    graph.onpointermove=event=>{if(event.pointerType==='touch')return;const i=locate(event);tooltip(describe(i),event.clientX,event.clientY);};
    graph.onpointerleave=hideTooltip;graph.onblur=hideTooltip;
    graph.onclick=event=>{const i=locate(event);updateFocus(years[i],band);};
    graph.onkeydown=event=>{
      if (event.key==='Escape') {hideTooltip();return;}
      if (!['ArrowRight','ArrowLeft','Home','End'].includes(event.key)) return;
      event.preventDefault();let i=years.indexOf(state.focus);
      if(event.key==='Home') i=0;else if(event.key==='End') i=years.length-1;
      else i+=event.key==='ArrowRight'?1:-1;
      i=Math.min(years.length-1,Math.max(0,i));updateFocus(years[i],band);
      const rect=graph.getBoundingClientRect();tooltip(describe(i),rect.left+x(i),rect.top);
    };
  }
}
function hideTooltip() {el('tooltip').hidden=true;}
function tooltip(text,x,y) {
  const node=el('tooltip');node.textContent=text;node.hidden=false;
  const rect=node.getBoundingClientRect();node.style.left=Math.max(5,Math.min(x+12,innerWidth-rect.width-5))+'px';
  node.style.top=Math.max(5,Math.min(y+13,innerHeight-rect.height-5))+'px';
}
function updateFocus(year,band=[]) {
  state.focus=year; el('focusYear').value=year;
  el('chart').querySelectorAll('svg[tabindex]').forEach(node=>node._cursor(year));
  const statuses=activeUnits().map(unit=>{
    const row=getRow(unit,year), name=unit.national?entityLabel(unit):labelAt(unit,year);
    return name+'　'+(!row?.registered ? (row?.statusText || '편제 미관측') : '귀속 '+number(row.n_total)+'편 · 분류 '+number(row.n_classified)+'편');
  });
  const points=band.map(s=>{
    const row=getRow(s.unit,year),value=getValue(s.axis,row);
    return s.name+' '+(value==null?obsStatus(s.axis,row,value):formatted(value));
  });
  el('readout').textContent=[...statuses,...points].join('　/　')+(partial(year)?'　(부분 연도)':'');
}
const headers=['연도','집단','당시 공시 명칭','주제축·보조 지표','표시값','대표축·보조 편수','축 가중치 합','비중 분모','귀속 논문','분류 논문','초록 사용','제목만 사용','상태'];
function buildTable() {
  snapshots=[];
  for (const year of currentYears()) for (const item of series) {
    const row=getRow(item.unit,year), a=item.axis, v=getValue(a,row), reg=row?.registered;
    snapshots.push([year,entityLabel(item.unit),labelAt(item.unit,year),a.label,v,
      reg?(a.extra?row[a.id]:row.counts?.[a.index]):null,reg&&!a.extra?row.mass?.[a.index]:null,
      reg?(a.extra?row.n_total:row.n_classified):null,reg?row.n_total:null,reg?row.n_classified:null,
      reg?row.n_abstract:null,reg?row.n_title_only:null,obsStatus(a,row,v)]);
  }
  const host=el('dataTable'); host.replaceChildren();const table=create('table'),head=create('thead'),tr=create('tr');
  const caption=create('caption','선택한 주제축의 연도별 관측값과 집계 분모');caption.className='sr';table.append(caption);
  headers.forEach(text=>{const th=create('th',text);th.scope='col';tr.append(th);});head.append(tr);table.append(head);
  const body=create('tbody');
  for(const row of snapshots) {
    const tr=create('tr');
    row.forEach((value,i)=>{
      let label=value;
      if(i===0)label=yearLabel(value);else if(i===4)label=formatted(value);else if(i===6 && value!=null)label=value.toFixed(3);
      const cell=create(i===0?'th':'td',label??'—');if(i===0)cell.scope='row';tr.append(cell);
    });body.append(tr);
  }
  table.append(body);host.append(table);el('csv').disabled=!snapshots.length;
}
function downloadTable() {
  const header=[...headers];header[4]=state.measure==='share' ? '표시 비중 (0–1)' : '표시 논문 수';
  const esc=value=>'"'+String(value??'').replaceAll('"','""')+'"';
  const content='\ufeff'+[header,...snapshots].map(row=>row.map(esc).join(',')).join('\r\n');
  const url=URL.createObjectURL(new Blob([content],{type:'text/csv;charset=utf-8'}));
  const a=create('a');a.href=url;a.download='physics-axes-'+state.start+'-'+state.end+'-'+state.measure+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function render() {
  hideTooltip(); series=buildSeries();showTray();titleBlock();legend();plot();showHistory();buildTable();updateFocus(state.focus);
}
function refreshControls() {
  for(const key of ['view','layout','measure']) document.querySelector('input[name="'+key+'"][value="'+state[key]+'"]').checked=true;
  el('track').value=state.track;populateUnits();populateAxes();render();
}
function init(data) {
  db=data; axes=db.axes.map((axis,index)=>({...axis,index}));
  supplemental.forEach(([id,label,keywords])=>axes.push({id,label,keywords,color:db.metadata.stat_color||'#077654',extra:true}));
  units=new Map();
  for (const track of Object.keys(tracks)) {
    if(!db.national[track])continue;
    const unit={id:national(track),track,national:true,history:[],search:'전국 '+tracks[track]};
    units.set(unit.id,unit);indexed.set(unit.id,new Map(db.national[track].map(row=>[row.year,row])));
  }
  for (const u of [...db.units].sort((a,b)=>a.school.localeCompare(b.school,'ko') || String(a.city).localeCompare(String(b.city),'ko') || a.id.localeCompare(b.id))) {
    const unit={...u,search:[u.school,u.region,u.city,tracks[u.track],...u.history.flatMap(h=>[h.school,...h.names])].filter(Boolean).join(' ')};
    units.set(unit.id,unit);indexed.set(unit.id,new Map(db.annual[unit.id].map(row=>[row.year,row])));
  }
  const query=new URLSearchParams(location.search);
  if(tracks[query.get('track')] && db.national[query.get('track')]) state.track=query.get('track');
  state.unit=national(state.track);
  if(units.has(query.get('unit'))){state.unit=query.get('unit');state.track=units.get(state.unit).track;}
  if(axes.some(a=>a.id===query.get('axis'))||query.get('axis')==='all')state.axis=query.get('axis');
  if(query.get('view')==='departments')state.view='departments';
  if(query.get('measure')==='share')state.measure='share';
  if(query.get('layout')==='overlay')state.layout='overlay';
  state.start=db.years[0];state.end=db.years.at(-1);state.focus=db.years.at(-2);
  options(el('track'),Object.entries(tracks).filter(([k])=>db.national[k]),state.track);
  const yearItems=db.years.map(year=>[year,yearLabel(year)]);
  options(el('start'),yearItems,state.start);options(el('end'),yearItems,state.end);options(el('focusYear'),yearItems,state.focus);
  state.compare=chooseComparison();
  if(state.view==='departments' && state.axis==='top')state.axis=axes[0].id;
  el('loading').hidden=true;el('app').hidden=false;
  el('methodText').textContent=db.metadata.fit_through_year+'년까지의 영문 텍스트에서 비음수 행렬 분해(NMF)로 얻은 '+db.axes.length+'개 축에 매년 논문의 제목·초록을 투영합니다. 사용할 수 있는 초록이 없으면 제목을 사용합니다. 대표축은 논문별 최대 가중치로 정하며, 분류된 각 논문의 주제 가중치 합은 1입니다. 전국 집계는 소속이 겹친 논문을 한 번만 셉니다. 2026년 12월 6일 수집분이며, 연결된 논문의 마지막 출판일은 '+db.metadata.source_max_publication_date+'입니다.';
  refreshControls();
  el('track').onchange=()=>{state.track=el('track').value;state.unit=national(state.track);el('entitySearch').value='';state.compare=chooseComparison();refreshControls();};
  el('entitySearch').oninput=()=>{populateUnits();render();};
  el('unit').onchange=()=>{if(state.view==='topics')state.unit=el('unit').value;render();};
  el('add').onclick=()=>{const id=el('unit').value;if(id && !state.compare.includes(id) && state.compare.length<5){state.compare.push(id);render();}};
  document.querySelectorAll('input[name="view"]').forEach(input=>input.onchange=()=>{
    state.view=input.value;
    if(state.view==='departments') {
      if (!state.compare.includes(state.unit) && state.unit) state.compare=chooseComparison();
      if(!axes.some(a=>a.id===state.axis)) state.axis=(series[0]?.axis || axes[0]).id;
    } else if(!state.unit)state.unit=state.compare[0]||national(state.track);
    refreshControls();
  });
  for(const key of ['layout','measure']) document.querySelectorAll('input[name="'+key+'"]').forEach(input=>input.onchange=()=>{state[key]=input.value;render();});
  el('axisSearch').oninput=()=>{state.axis='';populateAxes();render();};
  el('axis').onchange=()=>{state.axis=el('axis').value;render();};
  for(const key of ['start','end']) el(key).onchange=()=>{
    state[key]=Number(el(key).value);
    if(state.start>state.end){if(key==='start')state.end=state.start;else state.start=state.end;}
    el('start').value=state.start;el('end').value=state.end;
    state.focus=Math.min(state.end,Math.max(state.start,state.focus));
    options(el('focusYear'),currentYears().map(y=>[y,yearLabel(y)]),state.focus);render();
  };
  el('focusYear').onchange=()=>updateFocus(Number(el('focusYear').value));
  el('csv').onclick=downloadTable;
  let prev=el('chart').clientWidth;
  new ResizeObserver(()=>{const width=el('chart').clientWidth;if(width!==prev){prev=width;plot();updateFocus(state.focus);}}).observe(el('chart'));
}
el('contrast').onclick=()=>{
  const dark=document.documentElement.dataset.krdsMode!=='high-contrast';
  document.documentElement.dataset.krdsMode=dark?'high-contrast':'light';
  el('contrast').setAttribute('aria-pressed',String(dark));
};
if (!document.body.hasAttribute('data-constituents')) fetch('data.json').then(resp=>{if(!resp.ok)throw new Error('HTTP '+resp.status);return resp.json();})
  .then(init).catch(error=>{el('app').hidden=true;el('loading').hidden=false;el('loading').textContent='그래프 자료를 불러오지 못했습니다. 잠시 후 새로고침해 주세요.';console.error(error);});
