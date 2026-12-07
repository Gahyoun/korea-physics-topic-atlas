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
  async function loadJson(path) {
    const response = await fetch(path);
    if (!response.ok) throw Error(path);
    return response.json();
  }
  let d, nameHistory, groups;
  try {
    [d, nameHistory, groups] = await Promise.all([
      loadJson('waves.json'), loadJson('school-names.json').catch(() => null), loadJson('kps-fields.json')
    ]);
  } catch {
    $('loading').textContent = '시계열을 읽지 못했습니다. 새로고침하거나 전국 그림과 CSV를 이용해 주세요.';
    return;
  }
  const lookup = new Map(d.clusters.map(c => [c.id, c]));
  const schools = new Map(d.schools.map(s => [s.school, s]));
  const topicIndex = new Map(d.topics.map((id, i) => [id, i]));
  const national = new Map(d.national.rows.map(r => [r.year, r]));
  const divisions = new Map(groups.map(g => [g.id, g]));
  const statPrimary = new Set(divisions.get('stat').clusters);
  const statColors = {C41:['#B2D4BD','#50816B'], C09:['#BADED1','#43846F'],
    C40:['#BCDCB8','#597D47'], C56:['#B0DAD4','#427F77']};
  const papers = window.createPaperList();
  const params = new URLSearchParams(location.search);
  const view = () => document.querySelector('input[name=mode]:checked').value;
  let focus = params.get('focus') || '', all = params.get('all') === '1';
  let candidates = [], visible = [], lanes = new Map(), years = [], activeYear = Number(params.get('year')) || 2025;
  const setOptions = (select, options) => select.replaceChildren(...options.map(([v, t]) => new Option(t, v)));
  setOptions($('school'), [['national', '전국'], ...Array.from(schools.keys(), s => [s, s])]);
  setOptions($('division'), [['all','전체 분야'], ...groups.map(g => [g.id,g.label])]);
  function groupTopics() {
    const group = divisions.get($('division').value);
    if (!group) return d.topics;
    if (!$('secondary').checked) return group.clusters;
    const also = groups.flatMap(g => g.assignments.filter(a => a.secondary.includes(group.id)).map(a => a.cluster));
    return [...new Set([...group.clusters, ...also])];
  }
  function setTopics(preferred) {
    const ids = groupTopics();
    setOptions($('topic'), [['group','분야 전체'], ...ids.map(id => [id, lookup.get(id).label])]);
    $('topic').value = ids.includes(preferred) ? preferred : 'group';
  }
  const defaultFieldView = !params.has('view') && !params.has('school') && !params.has('focus');
  const startInField = params.get('view') === 'field' || defaultFieldView;
  const initialDivision = divisions.has(params.get('division')) || params.get('division')==='all'
    ? params.get('division')
    : groups.find(g => g.clusters.includes(params.get('topic')))?.id || (startInField ? groups[0].id : 'all');
  $('secondary').checked = params.get('secondary') !== '0';
  $('division').value = initialDivision;
  setTopics(params.get('topic'));
  if (startInField) document.querySelector('[name=mode][value=field]').checked = true;
  const picker = window.createSchoolSearch({
    select: $('school'), schools: Array.from(schools.keys()), history: nameHistory || {}
  });
  const queriedSchool = picker.resolve(params.get('school') || '');
  if (queriedSchool && schools.has(queriedSchool)) $('school').value = queriedSchool;
  const requestedSort = params.get('sort') || params.get('metric');
  const initialSort = requestedSort === 'lq' ? 'excess' : requestedSort;
  if (['period','excess','count','share'].includes(initialSort)) $('sortBy').value = initialSort;
  let direction = params.get('dir') === 'asc' ? 'asc' : 'desc';
  $('partial').checked = params.get('partial') === '1';
  function syncUrl() {
    const p = new URLSearchParams();
    p.set('view', view());
    if (view() === 'field') p.set('topic', $('topic').value);
    if ($('school').value !== 'national') p.set('school', $('school').value);
    if (!$('secondary').checked) p.set('secondary','0');
    if ($('division').value !== 'all' || fieldMode()) p.set('division', $('division').value);
    if ($('sortBy').value !== 'period') p.set('sort', $('sortBy').value);
    if (direction === 'asc') p.set('dir','asc');
    if (all) p.set('all','1');
    if ($('partial').checked) p.set('partial','1');
    if (focus) p.set('focus', focus);
    p.set('year', activeYear);
    history.replaceState(null, '', '?' + p + location.hash);
  }
  const fieldMode = () => view() === 'field';
  const orderBy = () => $('sortBy').value;
  const rightMetric = () => orderBy() === 'period' ? 'count' : orderBy();
  const metricNames = {count:'논문 수', share:'전국 분야 기여율', excess:'초과 편수'};
  const pretty = (v,key) => v == null ? '—' : key==='count' ? fmt(v)+'편' : key==='share' ?
    v.toFixed(1)+'%' : (v>0?'+':'')+v.toFixed(1)+'편';

  function counts(row, ids) {
    return ids.reduce((n,id)=>n+(id==='missing'?row.missing:row.counts[topicIndex.get(id)]),0);
  }
  function datum(row,previous,ids) {
    const blank={count:null,share:null,excess:null,nationalCount:null,expected:null};
    if(row.total==null || !ids.length) return blank;
    const count=counts(row,ids), nationalCount=counts(national.get(row.year),ids);
    let expected=null;
    if(previous?.total!=null && row.year<=2025) {
      const prior=counts(previous,ids);
      const otherNow=nationalCount-count;
      const otherPrior=counts(national.get(previous.year),ids)-prior;
      if(otherPrior>0) expected=prior*otherNow/otherPrior;
    }
    return {count,nationalCount,share:nationalCount?100*count/nationalCount:null,
      expected,excess:expected==null?null:count-expected};
  }
  function series() {
    const sd = schools.get($('school').value);
    const topic = lookup.get($('topic').value);
    const group = divisions.get($('division').value);
    const ids = groupTopics();
    if (!ids.length) return [];
    const units = fieldMode() ? (sd ? [sd] : d.schools) :
      ids.map(id => lookup.get(id)).concat(group ? [] : [d.unclassified]);
    return units.map(unit => {
      const source = fieldMode() ? unit : sd || d.national;
      const clusterIds = fieldMode() ? topic ? [topic.id] : ids : [unit.id];
      const style = fieldMode() ? topic || (group?.id === 'stat' ? lookup.get('C14') : lookup.get(ids[0])) : unit;
      const green = (statPrimary.has(style?.id) || group?.id==='stat') && statColors[style?.id];
      const values = source.rows.slice(0,years.length).map((row,i) => datum(row,source.rows[i-1],clusterIds));
      const sum = values.reduce((n,v,i) => n + (years[i] <= 2025 ? v.count || 0 : 0),0);
      return {key:fieldMode()?unit.school:unit.id, label:fieldMode()?unit.school:unit.label,
        color:green?.[0] || style?.color || '#AEC2DA', stroke:green?.[1] || style?.stroke || '#476A91', stat:statPrimary.has(style?.id),
        clusterIds, school:source.school || 'national', values, sum};
    });
  }
  function rankedLines() {
    const i=years.indexOf(activeYear);
    const schoolList=fieldMode() && $('school').value === 'national';
    const key=rightMetric();
    const score = l => orderBy() === 'period' && !fieldMode() ? l.sum : l.values[i][key];
    function compare(a,b,descending) {
      const x=score(a), y=score(b);
      if ((x==null)!==(y==null)) return x==null ? 1 : -1;
      return (x!=null && x!==y ? (descending?y-x:x-y) : a.label.localeCompare(b.label,'ko'));
    }
    let items = schoolList ? candidates.filter(l => l.values[i].count>0) : candidates;
    if (!all) {
      const eligible = items.filter(l => l.key !== 'missing' && (!schoolList || score(l)!=null));
      const top = [...eligible].sort((a,b)=>compare(a,b,true)).slice(0,fieldMode()?10:8);
      const include = new Set(top.map(l=>l.key));
      if (!fieldMode()) for (const l of eligible) if(l.stat || l.key===focus) include.add(l.key);
      items = items.filter(l=>include.has(l.key));
    }
    return [...items].sort((a,b)=>compare(a,b,direction==='desc'));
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
  function drawLane(l) {
    const peak=Math.max(0,...l.values.map(v=>v.count || 0));
    const height=Math.max(40,peak+11), base=height-5;
    const graph=svg('svg',{viewBox:'0 0 1000 '+height,preserveAspectRatio:'none','aria-hidden':'true'});
    graph.style.height=height+'px';
    const point=(i,count)=>[yearX(i),base-count];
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
      if(v.count==null){close();return;}
      const p=point(i,v.count);
      if(years[i]===2026){
        close();
        if(i && l.values[i-1].count!=null) graph.append(svg('path',{d:curve([point(i-1,l.values[i-1].count),p]),fill:'none',stroke:l.stroke,'stroke-width':2,'stroke-dasharray':'4 3','vector-effect':'non-scaling-stroke'}));
        graph.append(svg('circle',{cx:p[0],cy:p[1],r:3,fill:'white',stroke:l.stroke,'stroke-width':1.5}));
      }else run.push(p);
    });
    close();
    const cursor=svg('line',{y1:2,y2:base+2,stroke:'#4c5a73','stroke-width':1,'stroke-dasharray':'2 3','vector-effect':'non-scaling-stroke'});
    graph.append(cursor);
    function pointerYear(e) {
      const b=graph.getBoundingClientRect();
      const ix=Math.round((1000*(e.clientX-b.left)/b.width-6)/988*(years.length-1));
      return years[Math.max(0,Math.min(ix,years.length-1))];
    }
    graph.addEventListener('pointermove',e=>{
      if(e.pointerType!=='mouse') return;
      const y=pointerYear(e);
      if(y!==activeYear) selectYear(y);
      const row=document.elementFromPoint(e.clientX,e.clientY)?.closest('.wave-row');
      const current=lanes.get(row?.dataset.key);
      if(current?.row.isConnected) showNames(current.line.school,current.graph,e.clientX,e.clientY);
    });
    graph.addEventListener('click',e=>{
      const y=pointerYear(e);
      if (y!==activeYear) selectYear(y);
      syncUrl();
      openPapers(l,y,lanes.get(l.key)?.button);
    });
    graph.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') leaveNames(e); });
    return {graph,cursor};
  }
  const tip = $('nameTip');
  let tipAnchor = null;

  function nameDetails(school, year) {
    const row = schools.get(school)?.rows.find(r => r.year === year);
    const entries = nameHistory?.[school]?.[year] || [];
    if (entries.length) return entries.map(entry => {
      const campus = entry.campus ? ' (' + entry.campus + ')' : '';
      return entry.school + campus + ' · ' + entry.departments.join(', ');
    });
    if (!row?.registered) return ['이 해에는 물리학계열 학과 등록명을 확인할 수 없습니다.'];
    return ['당시 교명 자료를 확인할 수 없습니다. 학과명 · ' + row.labels.join(', ')];
  }
  function writeNames(host, school, year) {
    const key = school + '/' + year;
    if (host.dataset.key === key) return;
    host.dataset.key = key;
    const header = el('strong', school + ' 계보 · ' + year + '년 공시 명칭');
    const list = el('ul');
    for (const line of nameDetails(school, year)) list.append(el('li', line));
    host.replaceChildren(header, list);
  }
  function updateYearNames() {
    const host = $('schoolYearNames'), school = $('school').value;
    host.hidden = !schools.has(school);
    if (!host.hidden) writeNames(host, school, activeYear);
    if (!tip.hidden && tipAnchor?.isConnected) writeNames(tip, tip.dataset.school, activeYear);
  }
  function hideNames() {
    if (tipAnchor?.getAttribute('aria-describedby') === 'nameTip') tipAnchor.removeAttribute('aria-describedby');
    tipAnchor = null; tip.hidden = true;
  }
  function showNames(school, anchor, clientX, clientY) {
    if (!schools.has(school)) { hideNames(); return; }
    if (tipAnchor !== anchor) hideNames();
    tipAnchor = anchor;
    tip.dataset.school = school;
    if (!anchor.hasAttribute('aria-hidden')) anchor.setAttribute('aria-describedby', 'nameTip');
    writeNames(tip, school, activeYear);
    tip.hidden = false;
    const rect = anchor.getBoundingClientRect(), edge = 8;
    let x = clientX ?? rect.left, y = clientY ?? rect.bottom;
    if (anchor.closest('#schoolMatches') && innerWidth > 680) {
      const list = $('schoolMatches').getBoundingClientRect();
      if (list.right + tip.offsetWidth + 20 < innerWidth) {
        x = list.right;
        y = rect.top - 14;
      }
    }
    tip.style.left = Math.max(edge, Math.min(x + 12, innerWidth - tip.offsetWidth - edge)) + 'px';
    const below = y + 14;
    tip.style.top = (below + tip.offsetHeight <= innerHeight - edge ? below
      : Math.max(edge, y - tip.offsetHeight - 12)) + 'px';
  }
  function leaveNames(e) {
    const next = e.relatedTarget;
    if (!(next instanceof Node) || (!tip.contains(next) && !tipAnchor?.contains(next))) hideNames();
  }
  const nameTarget = event => event.target.closest('[data-school]');
  document.addEventListener('pointerover', e => {
    const target = nameTarget(e);
    if (e.pointerType === 'mouse' && target && target !== tip) showNames(target.dataset.school, target, e.clientX, e.clientY);
  });
  document.addEventListener('pointerout', e => {
    if (e.pointerType === 'mouse' && (nameTarget(e) || tip.contains(e.target))) leaveNames(e);
  });
  document.addEventListener('focusin', e => {
    const target = nameTarget(e);
    if (target && target !== tip) showNames(target.dataset.school, target);
    else hideNames();
  });
  document.addEventListener('focusout', e => { if (nameTarget(e)) leaveNames(e); });
  document.addEventListener('pointerdown', e => {
    const target = nameTarget(e);
    if (target && target !== tip) showNames(target.dataset.school, target, e.clientX, e.clientY);
    else if (!tip.contains(e.target) && !e.target.closest('.wave-row svg')) hideNames();
  });
  $('schoolMatches').addEventListener('click', hideNames);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') hideNames(); }, true);
  window.addEventListener('resize', hideNames);
  window.addEventListener('scroll', hideNames, {capture:true, passive:true});

  function openPapers(l,year,trigger) {
    hideNames();
    const theme = divisions.get($('division').value)?.label || '전체 분야';
    const field = lookup.get($('topic').value)?.label || theme;
    papers.open({year,school:l.school,clusterIds:l.clusterIds,label:fieldMode()?field:l.label,
      expected:l.values[years.indexOf(year)].count,trigger:trigger?.isConnected ? trigger : $('year')});
  }
  function makeLane(l) {
    const row=el('div',undefined,'wave-row'), label=el('div',undefined,'row-name');
    row.dataset.key=l.key;
    const dot=el('i');dot.style.background=l.color;label.append(dot);
    if (!fieldMode()) label.append(document.createTextNode(l.label));
    else {
      const name=el('button',l.label,'school-name');name.type='button';name.dataset.school=l.key;
      label.append(name);
    }
    const {graph,cursor}=drawLane(l);
    const value=el('div',undefined,'value'), button=el('button');
    button.type='button';button.onclick=()=>openPapers(l,activeYear,button);
    value.append(button);row.append(label,graph,value);
    return {line:l,row,graph,cursor,button};
  }
  function selectYear(y) {
    activeYear=Number(y);$('year').value=String(y);
    const i=years.indexOf(activeYear);if(i<0)return;
    const next=rankedLines(), key=rightMetric(), host=$('chartRows');
    const changed=visible.length!==next.length || next.some((l,j)=>l!==visible[j]);
    visible=next;
    if(changed) {
      const keep=new Set(next.map(l=>l.key));
      for(const child of Array.from(host.children)) if(!keep.has(child.dataset.key)) child.remove();
      next.forEach((l,j)=>{
        if(!lanes.has(l.key)) lanes.set(l.key,makeLane(l));
        const node=lanes.get(l.key).row;
        if(host.children[j]!==node) host.insertBefore(node,host.children[j] || null);
      });
      fillTable();
    }
    $('value-heading').textContent=activeYear+'년 · '+metricNames[key];
    if (!groupTopics().length && !visible.length) host.replaceChildren();
    const isSingle=fieldMode() && $('school').value!=='national';
    const choice = isSingle?'선택 대학':fieldMode()? (all?'논문 1편 이상인 전체 학교':'선택 연도 상위 10개교'):
      (all?'전체 인용 군집':$('division').value==='all'?'상위 8개 군집과 통계물리 군집':'선택 분야의 주요 군집');
    $('chart-summary').textContent='높이 1px = 논문 1편 · '+choice+' · '+visible.length+(fieldMode()?'개교':'개 시계열');
    const noGroup=!groupTopics().length;
    $('emptyChart').hidden=!!visible.length && !noGroup;
    $('emptyChart').textContent=noGroup?'이 표본에는 이 분야를 대표하는 인용 군집이 없습니다.':
      '선택한 연도와 기준에 해당하는 학교가 없습니다.';
    updateYearNames();
    for(const l of visible){
      const {cursor,button}=lanes.get(l.key),v=l.values[i], x=yearX(i);
      cursor.setAttribute('x1',x);cursor.setAttribute('x2',x);
      const text=pretty(v[key],key);
      button.replaceChildren(el('span',text));
      if (v.count!=null && l.school!=='national') {
        const detail=key==='excess' ? '관측 '+fmt(v.count)+'편'+(v.expected==null?'':' · 기대 '+v.expected.toFixed(1)+'편')
          : fmt(v.count)+'/'+fmt(v.nationalCount)+'편';
        button.append(el('span',detail,'small'));
      }
      button.setAttribute('aria-label',l.label+' '+activeYear+'년 '+text+' · 논문 목록 보기');
    }
  }
  function fillTable() {
    if (!$('tableSection').open) return;
    const table=$('chartTable');table.replaceChildren();
    table.createCaption().textContent=$('chart-title').textContent+' · '+'논문 수 (편)';
    const head=table.createTHead().insertRow();
    for (const col of ['분야·학교',...years.map(y=>String(y)+(y===2026?'*':''))]) {
      const th=el('th',col);th.scope='col';head.append(th);
    }
    const body=table.createTBody();
    for(const l of visible){
      const tr=body.insertRow(), th=el('th',l.label);th.scope='row';tr.append(th);
      for(const v of l.values) tr.insertCell().textContent=pretty(v.count,'count');
    }
  }
  function render(save=false) {
    const forSchool=view()==='school', nat=$('school').value==='national';
    hideNames();
    picker.sync();
    $('topicLabel').hidden=forSchool;
    $('secondaryLabel').hidden=$('division').value==='all';
    for (const key of ['share','excess']) {
      const opt=$('sortBy').querySelector('[value='+key+']');
      opt.disabled=forSchool && nat;
      if(opt.disabled && orderBy()===key) $('sortBy').value='count';
    }
    $('sortBy').options[0].textContent=forSchool?'누적 편수 (기본)':'해당 연도 편수 (기본)';
    $('sortDirection').dataset.direction=direction;
    $('sortDirection').textContent=direction==='asc'?'↑ 작은 값부터':'↓ 큰 값부터';
    years=d.years.filter(y=>y<=2025||$('partial').checked);
    activeYear=years.includes(activeYear)?activeYear:years[years.length-1];
    setOptions($('year'),years.map(y=>[String(y),String(y)+(y===2026?' (부분)':'')]));
    candidates=series();visible=[];lanes=new Map();
    const fieldLabel = lookup.get($('topic').value)?.label || divisions.get($('division').value)?.label || '전체 분야';
    const title=forSchool?(nat?'전국':$('school').value)+' · 연구 분야별 추이':
      fieldLabel+' · '+(nat?'대학별 추이':$('school').value);
    const heading = $('chart-title');
    heading.textContent = title;
    if (!nat) {
      const school = $('school').value;
      const schoolButton = el('button', school, 'school-name');
      schoolButton.type = 'button';
      schoolButton.dataset.school = school;
      if (forSchool) heading.replaceChildren(schoolButton, ' · 연구 분야별 추이');
      else heading.replaceChildren(fieldLabel + ' · ', schoolButton);
    }
    $('showAll').hidden=!forSchool && !nat;
    $('showAll').textContent=fieldMode()?(all?'상위 10개교 보기':'논문 있는 학교 전체 보기'):(all?'주요 군집 보기':'전체 군집 보기');
    $('showAll').setAttribute('aria-pressed',String(all));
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
    const rows=el('div'); rows.id='chartRows';host.append(rows);
    const none=el('p',undefined,'caption');none.id='emptyChart';host.append(none);
    const fieldGuide=!forSchool&&nat?' 상위 10개교는 선택 연도의 해당 분야 논문 수 또는 선택한 정렬 지표로 고른다.':'';
    const rightGuide=orderBy()==='excess'?' 특화 초과 편수는 학교의 해당 분야 실제 편수에서 기대 편수를 뺀 값이다. 기대값은 직전 연도 같은 학교·분야 편수에 다른 대학의 해당 분야 편수 증가배율을 곱해 구한다. 다른 대학의 전년도 편수가 0이면 —, 전년도에 논문이 있었고 올해 0편이면 기대 0편이다. 첫해·부분연도·학교 미관측 값은 —로 표시한다.':
      !forSchool||!nat?' 오른쪽 분수는 학교의 해당 분야 편수 / 전국의 같은 분야 고유 논문 수다. 대학 간 공동 논문은 각 대학에 한 번씩 포함된다.':'';
    $('chart-note').textContent='모든 대학에서 논문 1편은 같은 높이다. 미관측 연도는 선을 끊고 2026년 부분 자료는 점선으로 표시한다.'+fieldGuide+rightGuide;
    selectYear(activeYear);fillTable();if(save)syncUrl();
  }
  for(const c of document.querySelectorAll('input[name=mode], #school, #topic, #partial')) c.addEventListener('change',()=>{focus='';render(true)});
  $('division').onchange=()=>{setTopics();focus='';render(true);};
  $('secondary').onchange=()=>{setTopics($('topic').value);render(true);};
  $('sortBy').onchange=()=>render(true);
  $('sortDirection').onclick=()=>{direction=direction==='desc'?'asc':'desc';render(true);};
  $('showAll').onclick=()=>{all=!all;render(true);};
  $('year').onchange=()=>{selectYear($('year').value);syncUrl();};
  $('tableSection').addEventListener('toggle',fillTable);
  $('loading').hidden=true;$('interactive').hidden=false;
  render();
})();
