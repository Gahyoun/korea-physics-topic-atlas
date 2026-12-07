'use strict';

const kinds = {
  registered_record:'공시 학과·전공',
  registered_faculty:'공시 학부',
  program_without_record_id:'운영 자료 확인 트랙',
  common_or_unresolved:'공통·구성학과 미확정'
};
const common = 'common_or_unresolved';
let corpus, selectedProgram, selectedGroup, groupList;
const historyNames = u => u.history.flatMap(h=>[h.school,...h.names]).filter(Boolean).join(' ');
const programLabel = u => u.school + (u.city?' ('+u.city+')':'') + ' · '+(u.history.at(-1)?.names.join(' / ')||tracks[u.track]);
const groupLabel = g => g.kind===common ? kinds[common] : g.name+' · '+kinds[g.kind];
function programOptions(wanted) {
  const track=el('subTrack').value, text=el('searchSub').value.trim();
  const found=corpus.filter(u=>(track==='all' || u.track===track) && matches(u.search,text));
  options(el('subUnit'),found.map(u=>[u.id,programLabel(u)]),wanted);
  el('subUnit').disabled=!found.length;el('subGroup').disabled=!found.length;
  el('noUnits').hidden=!!found.length;el('constituentCard').hidden=!found.length;
  selectedProgram=found.find(u=>u.id===el('subUnit').value);
  if(!selectedProgram){el('subGroup').replaceChildren();return;}
  groupsForProgram();
}
function groupsForProgram(wanted) {
  const program=selectedProgram;
  const list=[...program.groups];
  if(!list.some(g=>g.kind===common))list.push({kind:common, name:'구성학과 미확정',rows:{},names_en:[]});
  groupList=list.sort((a,b)=>{
    if(a.kind===common || b.kind===common)return Number(a.kind===common)-Number(b.kind===common);
    const last=g=>Math.max(...Object.keys(g.rows).map(Number));
    return last(b)-last(a) || a.name.localeCompare(b.name,'ko');
  });
  const query=el('searchSub').value.trim();
  const hit=query && groupList.findIndex(g=>matches(g.name+' '+g.names_en.join(' '),query));
  const initial=wanted==null ? (typeof hit==='number' && hit>=0 ? hit : 0) : wanted;
  options(el('subGroup'),groupList.map((g,i)=>[i,groupLabel(g)]),initial);
  selectGroup();
}
function selectGroup() {
  selectedGroup=groupList[Number(el('subGroup').value)];
  const program=selectedProgram, group=selectedGroup, isCommon=group.kind===common;
  const historyByYear=new Map(program.history.map(h=>[h.year,h])), parallel=program.groups.find(g=>g.kind===common);
  const rows=new Map(), history=[];
  for(const year of db.years) {
    const historyItem=historyByYear.get(year), point=group.rows[year];
    const commonCount=historyItem ? parallel?.rows[year]?.n || 0 : null;
    if(!historyItem) {
      rows.set(year,{year,registered:false,statusText:'계보 미관측'});continue;
    }
    if(!point && !isCommon) {
      rows.set(year,{year,registered:false,commonCount,statusText:'해당 명칭·유형 미관측',censusSchool:historyItem.school});continue;
    }
    history.push({year,school:historyItem.school,names:[isCommon ? kinds[common] : group.name]});
    const counts=point?.counts || axes.map(()=>0), n=point?.n || 0, c=point?.c || 0;
    rows.set(year,{year,registered:true,n_total:n,n_classified:c,commonCount,censusSchool:historyItem.school,
      counts,shares:c ? point.shares : null, grouping:group.kind});
  }
  state.unit=program.id;
  units=new Map([[program.id,{...program,history,constituent:isCommon ? kinds[common] : group.name}]]);
  indexed.clear();indexed.set(program.id,rows);
  el('scopeName').textContent=programLabel(program)+'　·　'+tracks[program.track];
  el('subTitle').textContent=isCommon ? kinds[common] : group.name;
  el('subEnglish').textContent=[kinds[group.kind],...group.names_en].join(' · ');
  drawSubgroup();
}
function drawSubgroup() {
  state.axis=el('subAxis').value;
  series=buildSeries();plot();updateFocus(state.focus);
  el('subNote').textContent=(state.measure==='count' ? '각 논문을 대표 연구축에 1편씩 셉니다.' :
    '각 논문의 주제 가중치를 합산해 선택된 소속의 연도별 분류 논문 수로 나눕니다.')+
    ' 모든 행에 같은 세로 눈금을 적용합니다.';
  buildSubTable();
}
function buildSubTable() {
  const host=el('subTable');host.replaceChildren();const table=create('table'), caption=create('caption','선택된 세부 소속의 연도별 수치');
  caption.className='sr';table.append(caption);const head=create('thead'),tr=create('tr');
  ['연도','당시 대학','연도별 귀속 상태','선택 소속 논문','분류 논문','계보 내 공통·미확정 논문',...series.map(s=>s.axis.label)].forEach(label=>{
    const th=create('th',label);th.scope='col';tr.append(th);
  });head.append(tr);table.append(head);
  const body=create('tbody');
  for(const year of db.years) {
    const point=getRow(activeUnits()[0],year), tr=create('tr');
    const status=!point.registered ? point.statusText : point.n_total ? (partial(year)?'부분 연도':'관측') :
      selectedGroup.kind===common ? '공통·미확정 0편' : '직접 귀속 0편';
    const values=[yearLabel(year),point.censusSchool || '—',status,number(point.n_total),number(point.n_classified),number(point.commonCount),
      ...series.map(item=>formatted(getValue(item.axis,point)))];
    values.forEach((v,i)=>{const cell=create(i===0?'th':'td',v);if(!i)cell.scope='row';tr.append(cell);});body.append(tr);
  }
  table.append(body);host.append(table);
}
function initConstituents(payload) {
  db=payload;axes=payload.axes.map((axis,index)=>({...axis,index}));availableAxes=axes;
  corpus=payload.units.map(u=>({...u,search:[u.school,u.region,u.city,tracks[u.track],historyNames(u),
    ...u.groups.flatMap(g=>[g.name,...g.names_en])].filter(Boolean).join(' ')}))
    .sort((a,b)=>programLabel(a).localeCompare(programLabel(b),'ko') || a.id.localeCompare(b.id));
  state.start=db.years[0];state.end=db.years.at(-1);state.focus=db.years.at(-2);state.layout='lanes';
  options(el('subTrack'),Object.entries(tracks).filter(([key])=>key==='all' || corpus.some(u=>u.track===key)),'all');
  options(el('subAxis'),[['all','16개 연구축 전체'],...axes.map(axis=>[axis.id,axis.label])],'all');
  options(el('focusYear'),db.years.map(year=>[year,yearLabel(year)]),state.focus);
  const query=new URLSearchParams(location.search), requested=corpus.find(u=>u.id===query.get('unit'));
  const defaultUnit=requested || corpus.find(u=>u.school.startsWith('강원대') && u.city==='춘천시' && u.track==='physics') || corpus[0];
  el('loading').hidden=true;el('app').hidden=false;programOptions(defaultUnit.id);
  el('searchSub').oninput=()=>programOptions(selectedProgram?.id);
  el('subTrack').onchange=()=>programOptions(selectedProgram?.id);
  el('subUnit').onchange=()=>{selectedProgram=corpus.find(u=>u.id===el('subUnit').value);groupsForProgram();};
  el('subGroup').onchange=selectGroup;
  el('subAxis').onchange=drawSubgroup;
  document.querySelectorAll('input[name="measure"]').forEach(input=>input.onchange=()=>{state.measure=input.value;drawSubgroup();});
  el('focusYear').onchange=()=>updateFocus(Number(el('focusYear').value));
  let before=el('chart').clientWidth;
  new ResizeObserver(()=>{
    const width=el('chart').clientWidth;
    if(width && width!==before && selectedProgram){before=width;plot();updateFocus(state.focus);}
  }).observe(el('chart'));
}
fetch('constituents.json').then(resp=>{if(!resp.ok)throw new Error('HTTP '+resp.status);return resp.json();})
  .then(initConstituents).catch(error=>{el('app').hidden=true;el('loading').hidden=false;el('loading').textContent='세부 학과 자료를 불러오지 못했습니다. 잠시 후 새로고침해 주세요.';console.error(error);});
