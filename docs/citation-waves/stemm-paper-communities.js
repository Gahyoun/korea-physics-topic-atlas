import {clusterColor} from './stemm-palette.js';
import annualColors from './stemm-data/cluster-colors/annual.js';
const at = id => document.getElementById(id);
const years = Array.from({length:36}, (_,i) => 1990+i);
const methods = {m1:'인용 기반', m2:'제목·초록 키워드 기반'};
const samples = {with_conf:'학술대회 포함', without_conf:'학술대회 제외'};
const targets = [...document.querySelectorAll('[data-state]')].map(a => [a,new URL(a.href)]);
const modelName = key => {
  const [method,sample] = key.split('-');
  return methods[method] && samples[sample] ? `${methods[method]} · ${samples[sample]}` : key;
};
const number = (n, digits=0) => Number.isFinite(n) ? n.toLocaleString('ko-KR',{maximumFractionDigits:digits}) : '—';
const decimal = n => Number.isFinite(n) ? n.toFixed(3) : '—';
const escape = text => String(text).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const rate = (n,d) => Number.isFinite(n) && d>0 ? `${number(100*n/d,1)}%` : '—';
const csv = (method,sample,year) => `../stemm-data/paper-communities/${method}-${sample}-${year}.csv.gz`;
const table = (caption,head,body) => `<div class="pc-scroll" role="region" tabindex="0" aria-label="${escape(caption)}"><table><caption>${escape(caption)}</caption><thead><tr>${head.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`;
const row = (heading,cells) => `<tr><th scope="row">${heading}</th>${cells.map(s=>`<td>${s}</td>`).join('')}</tr>`;
let annual, fixed, state;
function readState() {
  const p=new URLSearchParams(location.search);
  const year=Number(p.get('year'));
  return {year:years.includes(year)?year:2025,method:Object.hasOwn(methods,p.get('method'))?p.get('method'):'m1',
    sample:Object.hasOwn(samples,p.get('sample'))?p.get('sample'):'with_conf'};
}
function params(s) {
  const q=new URLSearchParams();
  if(s.year!==2025)q.set('year',s.year);
  if(s.method!=='m1')q.set('method',s.method);
  if(s.sample!=='with_conf')q.set('sample',s.sample);
  return q;
}
function updateState(next,push=false) {
  state=next;
  const url=new URL(location.href);
  url.search=params(state);
  if(push && url.href!==location.href)history.pushState(null,'',url);
  at('pc-method').value=state.method;
  at('pc-year').value=String(state.year);
  document.querySelector(`[name=pc-sample][value="${state.sample}"]`).checked=true;
  for(const [a,url] of targets){
    const q=params(state);
    if(state.year<2014)q.delete('year');
    url.search=q;a.href=url;
  }
  if(annual)renderAnnual();
  if(fixed)renderFixed();
}
function pickYear(year) {
  updateState({...state,year:Number(year)},true);
  at('pc-year').focus({preventScroll:true});
}
function timeChart(rows) {
  const width=880,height=180,xMin=55,xMax=856,yTop=15,yBase=146;
  const ymax=Math.max(1,...rows.flatMap(r=>[r.baseline.communities,r.selected?.communities||0]));
  const step=ymax>5 ? Math.ceil(ymax/4/(10**Math.floor(Math.log10(ymax/4))))*10**Math.floor(Math.log10(ymax/4)) : 1;
  const ceiling=step*Math.ceil(ymax/step);
  const x=year=>xMin+(xMax-xMin)*(year-years[0])/(years.at(-1)-years[0]);
  const y=n=>yBase-(yBase-yTop)*n/ceiling;
  let grid='';
  for(let value=0;value<=ceiling;value+=step)grid+=`<line class="pc-grid" x1="${xMin}" x2="${xMax}" y1="${y(value)}" y2="${y(value)}"/><text x="${xMin-8}" y="${y(value)+4}" text-anchor="end">${number(value)}</text>`;
  const base=rows.map((r,i)=>`${!i||rows[i-1].year+1!==r.year?'M':'L'}${x(r.year)},${y(r.baseline.communities)}`).join(' ');
  const marks=rows.map(r=>`<circle class="pc-mark-base" cx="${x(r.year)}" cy="${y(r.baseline.communities)}" r="2.3"/>`+
    (r.selected?`<circle class="pc-mark-select" cx="${x(r.year)}" cy="${y(r.selected.communities)}" r="3.7"/>`:'')).join('');
  const yearActions=rows.map(r=>{
    const tip=`${r.year}년 · 기준 ${r.baseline.communities}개 · ${r.selected ? `선택 γ=${r.gamma}에서 ${r.selected.communities}개` : '안정점 후보 없음'}`;
    return `<rect class="pc-year-hit" data-chart-year="${r.year}" x="${x(r.year)-10}" y="${yTop-5}" width="20" height="${yBase-yTop+9}"><title>${tip}</title></rect>`;
  }).join('');
  const ticks=years.filter(year=>year%5===0).map(year=>`<text x="${x(year)}" y="170" text-anchor="middle">${year}</text>`).join('');
  return `<figure class="pc-chart"><figcaption>출판 연도별 군집 수 <span><i class="pc-key-base"></i>기준 γ=1 <i class="pc-key-select"></i>선택 γ</span></figcaption>
    <div class="pc-chart-scroll"><svg viewBox="0 0 ${width} ${height}" role="img" aria-label="연도별 군집 수. 모든 연도의 수치는 아래 표에서 확인할 수 있습니다.">${grid}<line class="pc-now" x1="${x(state.year)}" x2="${x(state.year)}" y1="${yTop-4}" y2="${yBase}"/><path class="pc-base-line" d="${base}"/>${marks}${ticks}${yearActions}</svg></div>
    <p>보라색 점은 안정점 선택 기준을 충족한 해에 표시한다. 곡선의 연도를 선택하면 해당 연도의 표를 볼 수 있다.</p></figure>`;
}
function showClusterLegend(details, record) {
  const select = details.querySelector('select');
  const list = details.querySelector('.pc-cluster-list');
  const frame = [record.method, record.sample, record.year].join('-');
  function draw() {
    if (!details.open) return;
    const [strip, counts] = annualColors[frame + '/' + select.value];
    const entries = counts.flatMap((count, id) => {
      if (!count) return [];
      const shade = clusterColor(strip, id);
      return [row(`<i class="atlas-cluster-swatch" style="background-color:${shade}" aria-hidden="true"></i>군집 ${id}`, [number(count), shade.toUpperCase()])];
    });
    list.innerHTML = entries.length
      ? table(record.year + '년 ' + select.selectedOptions[0].text + ' · 군집 ' + number(entries.length) + '개', ['군집 번호', '배정 논문 (편)', '화면 색상 (HEX)'], entries.join(''))
      : '<p>이 분할에서 배정 기준을 충족한 군집은 0개입니다.</p>';
  }
  details.ontoggle = draw;
  select.onchange = draw;
}
function renderAnnual() {
  const target=at('pc-annual');
  const rows=annual.rows.filter(r=>r.method===state.method&&r.sample===state.sample).sort((a,b)=>a.year-b.year);
  const r=rows.find(row=>row.year===state.year);
  if(!r){target.innerHTML='<p>선택한 연도의 집계가 제공되지 않습니다.</p>';return;}
  const unit=state.method==='m1'?'논문':'키워드';
  const names=methods[state.method]+' · '+samples[state.sample];
  const pooled=fixed?.variants[state.method+'-'+state.sample];
  const occupied=new Map(pooled?.coverage.map(t=>[t.year,t.observedAxes]));
  const supported=rows.filter(t=>t.selected);
  const yearSummary=`<p>${rows.length}개 연도 중 <strong>${supported.length}개 연도</strong>에서 기준을 충족한 안정점이 관측됐다. 매년 독립적으로 분할했으므로 같은 번호의 군집도 연도에 따라 연구 주제가 다를 수 있다.</p>`;
  const overview=`${r.year}년 ${names} 표본은 ${number(r.works)}편이다. ${unit} ${number(r.nodes)}${unit==='논문'?'편':'개'} 가운데 ${number(r.connected)}${unit==='논문'?'편':'개'}에 연결이 있었고, 그래프에 ${number(r.edges)}개의 연결이 생겼다.`;
  const candidates=r.candidates||[];
  const summary=r.selected?`선택된 해상도는 <strong>γ=${number(r.gamma,2)}</strong>이다. 전체 안정점 후보는 ${candidates.map(g=>'γ='+number(g,2)).join(', ')}이다.`:
    '<strong>내부 안정점 후보가 없었다.</strong> 이 연도는 기준 γ=1에서 읽을 수 있다.';
  const small=r.selected&&r.selected.assigned===0?' 선택 해상도에서 공개 배정 기준을 충족한 논문은 0편이다.':
    r.selected&&r.both===0?' 두 분할에 공통으로 배정된 논문이 없어 ARI를 계산할 수 없다.':'';
  const idf=state.method==='m1' ? annual.idf?.find(item=>item.year===r.year) : null;
  const weighting=idf?`<details><summary>${r.year}년 참고문헌 가중치의 분모</summary><p>학술대회를 포함한 국내 STEMM 원표본 ${number(idf.frame)}편 중 참고문헌 ID가 있는 ${number(idf.citingWorks)}편을 분모로 삼았다. 이 논문들이 인용한 서로 다른 문헌은 ${number(idf.referenceIds)}편이다. 가장 자주 인용된 문헌은 ${number(idf.maxDf)}편(${rate(idf.maxDf,idf.citingWorks)})에 등장해 가중치 ${decimal(idf.idfAtMaxDf)}를 받았다. 1편만 인용한 문헌의 가중치는 ${decimal(idf.singletonIdf)}다.</p></details>`:'';
  function assignment(title, fit,both,ari) {
    return row(title,[String(fit.seed),number(fit.communities),`${number(fit.assigned)}편 (${rate(fit.assigned,r.works)})`,number(both),decimal(ari)]);
  }
  let assignments=assignment('기준 γ=1',r.baseline,null,null);
  if(r.selected)assignments+=assignment(`선택 γ=${number(r.gamma,2)}`,r.selected,r.both,r.ari);
  if(r.equal)assignments+=assignment('균등 인용 가중치 · γ=1',r.equal,r.equal.both,r.equal.ari);
  const omega=table(`${r.year}년 해상도별 반복 분할`,['해상도 γ','불일치도 Ω','잭나이프 표준오차','판정'],
    annual.gammas.map((g,i)=>row(number(g,2),[decimal(r.omega[i]),decimal(r.errors[i]),[g===1?'기준':'',g===r.gamma?'선택':candidates.includes(g)?'후보':''].filter(Boolean).join(' · ')||'—'])).join(''));
  const full=table('연도별 고정축 관측 수와 연도별 독립 분할',['연도','표본 (편)','관측된 고정축','그해 군집 (γ=1)','기준 배정 (편)','선택 γ','그해 군집 (선택 γ)','선택 배정 (편)','공통 배정 (편)','ARI','논문별 배정'],
    [...rows].reverse().map(t=>row(`<button type="button" data-pick-year="${t.year}">${t.year}</button>`,[number(t.works),number(occupied.get(t.year)),number(t.baseline.communities),number(t.baseline.assigned),number(t.gamma,2),number(t.selected?.communities),number(t.selected?.assigned),number(t.both),decimal(t.ari),`<a href="${csv(t.method,t.sample,t.year)}" download aria-label="${t.year}년 논문별 배정 CSV.gz">CSV.gz ↓</a>`])).join(''));
  target.innerHTML=`${yearSummary}${timeChart(rows)}<h3>${r.year}년 기준 분할과 안정점</h3><p>${overview} ${summary}${small}</p>
    ${table(`${r.year}년 기준 분할과 비교`,['분할','대표 실행 시드','배정된 군집 (개)','배정 논문 (전체 대비)','기준과 공통 배정 (편)','기준과 ARI'],assignments)}
    <p class="pc-files"><a href="${csv(r.method,r.sample,r.year)}" download>${r.year}년 논문별 배정 CSV.gz ↓</a> <span>0은 미배정, 선택값의 빈칸은 안정점 부재를 뜻한다.</span></p>
    <details class="pc-clusters"><summary>${r.year}년 논문 군집별 색상과 편수</summary>
      <label>분할 <select aria-label="논문 군집 분할"><option value="baseline">기준 γ=1</option>${r.selected?`<option value="selected">선택 γ=${number(r.gamma,2)}</option>`:''}${r.equal?'<option value="equal">균등 인용 가중치 · γ=1</option>':''}</select></label>
      <div class="pc-cluster-list"></div><a href="../stemm-data/cluster-colors/cluster-colors.csv.gz" download>전체 군집 색상표 CSV.gz ↓</a></details>
    <details><summary>${r.year}년 해상도별 불일치도 Ω · ${number(annual.runs)}회 반복</summary>${omega}</details>
    ${weighting}
    <details><summary>전체 ${rows.length}개 연도 수치와 논문별 배정 파일</summary>${full}</details>`;
  showClusterLegend(target.querySelector('.pc-clusters'),r);
  target.setAttribute('aria-busy','false');
}
function renderFixed() {
  const key=`${state.method}-${state.sample}`,data=fixed.variants[key],target=at('pc-fixed');
  if(!data){target.textContent='선택한 모형의 공통축 검증을 찾을 수 없습니다.';return;}
  const cover=data.coverage.find(r=>r.year===state.year);
  const range=(values,digits)=> Array.isArray(values)&&values.length>=3?`${number(values[1],digits)} (${number(values[0],digits)}–${number(values[2],digits)})`:'—';
  function perturb(label,measurement) {
    return row(label,[range(measurement.axes,1),range(measurement.ari,3),range(measurement.assignedJaccard,3),range(measurement.axisJaccard,3)]);
  }
  const perturbTable=table('공통 연구축의 재현성 · 중앙값 (최솟값–최댓값)',['변경 조건','연구축 수','공통 배정 ARI','배정 논문 Jaccard','연구축 Jaccard'],perturb('초깃값 변경 · 5회',data.seed)+perturb('연결 10% 제거 · 3회',data.edgeDrop));
  const resolutionTable=table('해상도별 공통축과 배정률',['해상도 γ','공통 연구축 (개)','배정 논문 (편)','원표본 (편)','배정률'],data.resolutions.map(r=>row(number(r.gamma,2),[number(r.axes),number(r.assigned),number(r.papers),rate(r.assigned,r.papers)])).join(''));
  const comparisonRows=(fixed.comparisons||[]).filter(x=>x.first===key||x.second===key);
  const compared=comparisonRows.length?`<details><summary>다른 분류·학술대회 조건과의 일치도</summary>${table('공통 논문에서의 모형 간 일치도',['비교 조건','양쪽에 배정 (편)','ARI','정규화 상호정보량 (NMI)'],comparisonRows.map(r=>row(escape(modelName(r.first===key?r.second:r.first)),[number(r.both),decimal(r.ari),decimal(r.nmi)])).join(''))}</details>`:'';
  const reasons=cover?Object.entries(cover.reasons||{}).map(([k,c])=>row(escape(fixed.reasons[k]||k),[number(c)])).join(''):'';
  const coverage=cover?`<p><strong>${state.year}년에는 전체 기간 고정축 ${number(data.resolutions.find(r=>r.gamma===2).axes)}개 중 ${number(cover.observedAxes)}개가 관측됐다.</strong> 원표본 ${number(cover.papers)}편 가운데 ${number(cover.assigned)}편 (${rate(cover.assigned,cover.papers)})이 공통 연구축에 배정됐다. 미배정은 ${number(cover.papers-cover.assigned)}편이다.</p>`:'';
  target.innerHTML=`<h3>${escape(modelName(key))} · 공통축 γ=2</h3>${coverage}${perturbTable}<p class="pc-note">괄호 밖은 반복 간 중앙값, 괄호 안은 최솟값과 최댓값이다. ARI는 양쪽에 배정된 논문에서, 배정 논문 Jaccard는 배정 여부 자체에서 일치도를 센다. 연구축 Jaccard는 각 원래 축과 가장 많이 겹치는 재분석 축을 짝지은 뒤 얻은 중앙값이다. 연결 제거는 같은 초깃값을 쓴 전체 연결망과 비교했다.</p>
    ${reasons?`<details><summary>${state.year}년 미배정 사유</summary>${table('사유별 미배정 논문 수',['미배정 사유','논문 (편)'],reasons)}</details>`:''}
    <details><summary>해상도에 따른 공통 연구축 수와 배정률</summary>${resolutionTable}</details>${compared}
    <p class="pc-files"><a href="../stemm-data/paper-robustness.json" download>공통 연구축 검증 JSON ↓</a> <a href="../stemm-data/paper-communities.json" download>연도별 논문 군집 JSON ↓</a></p>`;
  target.setAttribute('aria-busy','false');
}
async function read(name,store,target,render){
  try {
    const response=await fetch(`../stemm-data/${name}.json`);
    if(!response.ok)throw new Error(String(response.status));
    store(await response.json()); render();
  } catch {
    at(target).innerHTML='<p role="alert">집계를 불러오지 못했습니다. 페이지를 다시 열어 주세요.</p>';
    at(target).setAttribute('aria-busy','false');
  }
}
at('pc-year').innerHTML=[...years].reverse().map(y=>`<option value="${y}">${y}년</option>`).join('');
updateState(readState());
for(const input of [at('pc-year'),at('pc-method'),...document.querySelectorAll('[name=pc-sample]')]){
  input.addEventListener('change',()=>updateState({year:Number(at('pc-year').value),method:at('pc-method').value,sample:document.querySelector('[name=pc-sample]:checked').value},true));
}
at('pc-annual').addEventListener('click',event=>{
  const t=event.target.closest('[data-pick-year],[data-chart-year]');
  if(t)pickYear(t.dataset.pickYear||t.dataset.chartYear);
});
window.addEventListener('popstate',()=>updateState(readState()));
read('paper-communities',data=>{annual=data;},'pc-annual',renderAnnual);
read('paper-robustness',data=>{fixed=data;},'pc-fixed',()=>{
  renderFixed();
  if(annual)renderAnnual();
});
