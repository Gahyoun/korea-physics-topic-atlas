import {fieldLabel} from './stemm-fields.js';
import {axisColor} from './stemm-palette.js';
import {paperListURL,yearPaperLink} from './stemm-paper-links.js';

const format = new Intl.NumberFormat("ko-KR",{maximumFractionDigits:1});
const num = n => Number.isFinite(n) ? format.format(n) : "—";
const prob = n => Number.isFinite(n) ? Number(n.toPrecision(3)).toString() : "—";
const key = str => String(str??"").normalize("NFKC").toLocaleLowerCase().replace(/\s/g,"");
const windowLabel = end => (end-2)+"–"+end;
const labels = {school:"대학",department:"학과"};
const PAGE_SIZE=16;

function el(tag,value,cls){
  const n=document.createElement(tag);
  if(value!=null)n.textContent=value;
  if(cls)n.className=cls;
  return n;
}
function selectField(form,caption,options){
  const label=el("label",caption),sel=el("select");
  sel.setAttribute("aria-label",caption);
  options.forEach(([v,t])=>sel.add(new Option(t,v)));
  label.append(sel);form.append(label);return sel;
}
function table(headers, rows){
  const t=el("table"),r=t.createTHead().insertRow();
  for(const header of headers){const cell=el("th",header);cell.scope="col";r.append(cell);}
  const body=t.createTBody();
  for(const values of rows){
    const row=body.insertRow();
    values.forEach((v,j)=>{const cell=el(j===0?"th":"td");if(v instanceof Node)cell.append(v);else cell.textContent=v;if(!j)cell.scope="row";row.append(cell);});
  }
  const wrap=el("div",null,"sp-scroll");wrap.append(t);return wrap;
}
function sparkline(years,annual,windows,maximum){
  const ns="http://www.w3.org/2000/svg",make=(tag,props)=>{
    const s=document.createElementNS(ns,tag);
    for(const [k,v] of Object.entries(props))s.setAttribute(k,v);return s;
  };
  const plot=make("svg",{viewBox:"0 0 220 76",class:"sp-spark","aria-hidden":"true",preserveAspectRatio:"none"});
  const bottom=72, top=5, x=i=>4+i*212/Math.max(1,years.length-1), y=v=>bottom-(bottom-top)*v/maximum;
  const relevant=new Set(windows.flatMap(w=>[w.end-2,w.end-1,w.end]));
  for(const [i,year] of years.entries())if(relevant.has(year))plot.append(make("rect",{x:x(i)-6,y:top,width:12,height:bottom-top,class:"sp-shade"}));
  plot.append(make("path",{d:`M4 ${bottom} H216`,class:"sp-base"}));
  const observed=annual.filter(Number.isFinite), peak=observed.length?Math.max(...observed):null;
  let segment=[];
  function drawSegment(){
    if(!segment.length)return;
    const line=segment.map(([i,n],j)=>(j?"L":"M")+x(i)+" "+y(n)).join(" ");
    plot.append(make("path",{d:line+` L${x(segment.at(-1)[0])} ${bottom} H${x(segment[0][0])} Z`,class:"sp-area"}));
    plot.append(make("path",{d:line,class:"sp-line"}));
    segment=[];
  }
  annual.forEach((n,i)=>{if(Number.isFinite(n))segment.push([i,n]);else drawSegment();});
  drawSegment();
  for(const [i,n] of annual.entries())if(Number.isFinite(n))plot.append(make("circle",{cx:x(i),cy:y(n),r:n===peak?3:1.8,class:"sp-point"}));
  const chart=el("span",null,"sp-chart");
  chart.append(plot,el("small",peak===null?"관측값 없음":"연간 최고 "+num(peak)+"편 · "+years.filter((_,i)=>annual[i]===peak).join("·")+"년"));
  return chart;
}

export function createPeriods(root){
  root.classList.add("sp-view");
  const heading=el("h2","보정 후 관측된 특화 시기"),summary=el("p",null,"sp-summary");
  const form=el("div",null,"sp-controls");
  const level=selectField(form,"집계 단위",[["school","대학 전체"],["department","학과"],["all","대학·학과 함께 보기"]]);
  const span=selectField(form,"종료 연도",[["all","전체 기간"],["year","선택한 연도에 끝나는 창"]]);
  const unitField=el("label","대학·학과 검색"),unit=el("input");unit.type="search";unit.placeholder="대학명, 학과명, 공시 코드";unitField.append(unit);form.append(unitField);
  const axis=selectField(form,"연구축",[["","모든 연구축"]]);
  const order=selectField(form,"정렬",[["excess","초과 편수순"],["q","보정 q값순"],["time","최근 구간순"]]);
  const scale=selectField(form,"그래프 눈금",[["page","현재 페이지 공통"],["filtered","필터 결과 전체 공통"]]);
  const state=el("p",null,"sp-count");state.setAttribute("role","status");
  const note=el("p",null,"sp-note");
  const list=el("div",null,"sp-list");
  const controls=el("div",null,"sp-pager"),prev=el("button","이전"),next=el("button","다음"),position=el("span");
  for(const b of [prev,next])b.type="button";controls.append(prev,position,next);
  const download=el("a","선택한 모형의 전체 특화 구간 JSON");download.download="";
  const info=el("details"),caption=el("summary","특화 시기의 기준과 검정 수");info.append(caption);
  const explanation=el("p","해당 단위가 여섯 해 모두 공시되고 직전·현재 3년에 각각 연구축에 배정된 소속 논문이 한 편 이상 있어야 비교합니다. 두 기간 모두 다른 소속에서도 같은 축의 논문이 관측되어야 합니다. 모형별 모든 적격 비교에 BY 보정을 적용해 q ≤ 0.05, 편수 증가, 양의 초과 편수를 모두 충족한 창을 이웃한 종료 연도끼리 묶었습니다.");
  const tests=el("div");info.append(explanation,tests,download);
  root.replaceChildren(heading,summary,form,state,note,list,controls,info);
  let data, year, page=0, years=[], previousModel='',downloadURL,lineages;
  const schoolLabels=new Map();
  const expanded=new Set();
  const detailID = a => [a.level,a.code,a.dept,a.axis,a.startEnd].join("|");
  const description = a => [a.school,a.level==="school"?(data.selection?"선택 계열":"학교 전체"):a.dept].join(" · ");
  const getPeak=(a)=>span.value==="year"?a.windows.find(w=>w.end===year):a.peak;

  function render(){
    if(!data)return;
    const terms=unit.value.trim().split(/\s+/).map(key);
    const matches=data.periods.filter(a=>(level.value==="all"||a.level===level.value)&&
      (!axis.value||String(a.axis)===axis.value)&&terms.every(term=>schoolLabels.get(a).includes(term))&&
      (span.value!=="year"||a.windows.some(w=>w.end===year)));
    matches.sort((a,b)=>{
      const x=getPeak(a),y=getPeak(b);
      if(order.value==="q")return x.q-y.q||y.excess-x.excess;
      if(order.value==="time")return b.endEnd-a.endEnd||y.excess-x.excess;
      return y.excess-x.excess||x.q-y.q;
    });
    const pages=Math.max(1,Math.ceil(matches.length/PAGE_SIZE));
    page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page===pages-1;
    controls.hidden=pages<2;position.textContent=(page+1)+" / "+pages;
    state.textContent=span.value==="year"?year+"년 종료 창을 포함한 "+num(matches.length)+"개 구간":"2014–2025년 "+num(matches.length)+"개 구간";
    const visible=matches.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE);
    const scaleRows=scale.value==="page"?visible:matches;
    let maximum=10;
    for(const a of scaleRows)for(const n of a.annual)if(Number.isFinite(n)&&n>maximum)maximum=n;
    const scope=scale.value==="page"?"현재 페이지":"필터 결과 전체";
    const range=matches.length?scope+"의 곡선은 같은 세로 눈금(0–"+num(maximum)+"편)으로 연도별 논문 수를 표시합니다. ":"";
    note.textContent=(data.selection?"선택한 계열 중 하나 이상에 해당하는 논문으로 관측 편수, 같은 계열의 다른 소속 기대 편수, BY 보정값을 다시 계산했습니다. ":"")+range+"한 대학에서 여러 저자·학과·캠퍼스가 함께 쓴 논문은 대학 전체에서 한 편으로 셉니다. 여러 학과가 함께 쓴 논문은 각 참여 학과의 행에 한 편씩 표시됩니다. 오른쪽은 3년간 관측 편수에서 기대 편수를 뺀 값입니다. 행을 펼쳐 연도별 편수를 누르면 해당 논문을 볼 수 있습니다.";
    const rows=document.createDocumentFragment();
    if(!matches.length)rows.append(el("p","이 조건에서 기준을 충족한 특화 구간이 없습니다.","sp-empty"));
    for(const a of visible){
      const w=getPeak(a),id=detailID(a),details=el("details"),item=el("summary",null,"sp-item");
      details.open=expanded.has(id);
      const name=el("span",null,"sp-name");name.append(el("strong",description(a)),el("small",a.axisLabel+" · 연구축 "+a.axis));
      const time=el("span",null,"sp-time");time.append(el("strong",a.startEnd===a.endEnd?String(a.startEnd):a.startEnd+"–"+a.endEnd),el("small","종료 연도 · "+a.windows.length+"개 창"));
      const delta=el("span",null,"sp-value");delta.append(el("small",windowLabel(w.end)+" 누적 초과"),el("strong","+"+num(w.excess)+"편"),el("small","연평균 +"+num(w.excess/3)+"편 · BY q "+prob(w.q)));
      if(w.prior===0)delta.append(el("small","직전 3년 해당 축 0편"));
      const series=sparkline(years,a.annual,a.windows,maximum);
      series.style.setProperty('--sp-axis',axisColor(data.method,data.sample,a.axis));
      item.append(name,series,time,delta,el("span","⌄","sp-chevron"));details.append(item);
      function addDetail(){
        if(details.childElementCount>1)return;
        const body=el("div",null,"sp-detail");
        body.append(el("p",labels[a.level]+" · "+[a.school,a.branch,a.code,a.dept].filter(Boolean).join(" · ")));
        const history=lineages.path(a.code,a.dept);
        if(history)body.append(el("p","학과 명칭 이력 · "+lineages.describe(history)));
        body.append(table(["직전 3년","현재 3년","직전 (편)","관측 (편)","기대 (편)","초과 (편)","BY q"],a.windows.map(w=>[windowLabel(w.end-3),windowLabel(w.end),num(w.prior),num(w.observed),num(w.expected),num(w.excess),prob(w.q)])));
        body.append(el("p","기대 편수는 해당 소속의 직전 연구축 편수에 다른 소속의 같은 축 증가율을 곱한 값입니다. 소속 전체 논문이 빠르게 늘거나 직전 연구축 편수가 0에 가까우면 초과 편수가 커질 수 있습니다."));
        body.append(table(["현재 기간","직전 소속 전체 (편)","현재 소속 전체 (편)","직전 타 소속 동일 축 (편)","현재 타 소속 동일 축 (편)","Fisher 조건부 기대 (편)","관측 − 조건부 기대 (편)"],a.windows.map(w=>[windowLabel(w.end),num(w.unitPapersPrior),num(w.unitPapersCurrent),num(w.otherPrior),num(w.otherCurrent),num(w.conditionalExpected),num(w.observed-w.conditionalExpected)])));
        body.append(el("p","Fisher 조건부 기대는 두 기간의 소속 연구축 논문 합계를 각 기간의 전국 동일 축 논문 수에 비례해 배분한 값입니다."));
        body.append(table(["연도",...years],[[a.axisLabel+" (편)",...a.annual.map((v,i)=>v>0?
          yearPaperLink(years[i],v,paperListURL(years[i],data.method,data.sample,a.axis,a.code,lineages.at(a.code,a.dept,years[i]),a.level==="department"&&/^\d{7}$/.test(a.code)?a.code:'',data.selection)):num(v))]]));
        details.append(body);
      }
      if(details.open)addDetail();
      details.ontoggle=()=>{if(!details.isConnected)return;if(details.open){expanded.add(id);addDetail();}else expanded.delete(id);};
      rows.append(details);
    }
    list.replaceChildren(rows);
  }
  function reset(){page=0;expanded.clear();render();}
  unit.oninput=reset;for(const s of [level,span,axis,order])s.onchange=reset;
  scale.onchange=render;
  prev.onclick=()=>{page--;render();};next.onclick=()=>{page++;render();};
  return {
    update({report,year:chosen,url,lineages:history}){
      lineages=history;
      const model=report.method+"-"+report.sample;
      if(year!=null && chosen!==year)span.value="year";
      const changed=report!==data;year=chosen;data=report;years=report.years;
      span.options[1].textContent=year+"년 종료 창";
      if(changed){
        const chosenAxis=axis.value;axis.replaceChildren(new Option("모든 연구축",""));
        const axes=new Map();schoolLabels.clear();
        for(const a of data.periods){
          axes.set(a.axis,a.axisLabel);
          schoolLabels.set(a,key([a.school,a.dept,a.branch,a.code,...(lineages.path(a.code,a.dept)||[]).map(s=>s[2])].filter(Boolean).join(" ")));
        }
        [...axes].sort((a,b)=>a[1].localeCompare(b[1],'ko')).forEach(([id,name])=>axis.add(new Option(name+" · "+id,String(id))));
        if([...axis.options].some(o=>o.value===chosenAxis)&&model.split("-")[0]===previousModel.split("-")[0])axis.value=chosenAxis;
        previousModel=model;
      }
      const a=data.byLevel.school,b=data.byLevel.department;
      summary.textContent="대학 "+num(a.units)+"곳과 학과 "+num(b.units)+"개의 적격 비교 "+num(data.eligibleTests)+"건에서 대학 "+num(a.periods)+"개, 학과 "+num(b.periods)+"개 특화 구간을 찾았습니다.";
      tests.replaceChildren(table(["단위","대상 수","적격 검정 수","유의한 창","연속 구간"],Object.entries(data.byLevel).map(([k,v])=>[labels[k],num(v.units),num(v.eligibleTests),num(v.significantWindows),num(v.periods)])));
      if(data.selection){
        summary.textContent=fieldLabel(data.selection)+" · "+summary.textContent;
      }
      if(changed){
        if(downloadURL)URL.revokeObjectURL(downloadURL);
        downloadURL=data.selection?URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'})):null;
        download.href=downloadURL||url;download.download=data.selection?'selected-field-periods.json':'';
      }
      root.hidden=false;reset();
    },
    hide(){root.hidden=true;}
  };
}
