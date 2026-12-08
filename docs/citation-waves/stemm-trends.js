import {hasField,fieldLabel,matchingUnits,fieldSeries} from './stemm-fields.js';
import {paperListURL,yearPaperLink} from './stemm-paper-links.js';
import {axisColor} from "./stemm-palette.js";
const DATA_URL = new URL("./stemm-data/", import.meta.url);
const DISPLAY_ROWS = 12;
const FORMAT = new Intl.NumberFormat("ko-KR");
const number = value => FORMAT.format(value);
const papers = value => value == null ? "—" : number(value) + "편";
const shareFormat = new Intl.NumberFormat("ko-KR", {maximumFractionDigits:2});
const smallShareFormat = new Intl.NumberFormat("ko-KR", {maximumSignificantDigits:2});
function percent(value, unit = "%") {
  if (value == null) return "—";
  return (Math.abs(value) < 0.01 ? smallShareFormat : shareFormat).format(value) + unit;
}
const textKey = value => String(value ?? "").normalize("NFKC").toLocaleLowerCase().replace(/\s/g, "");

function element(type, className, text) {
  const node = document.createElement(type);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function option(value, label) {
  return new Option(label, value);
}

function field(caption, control) {
  const label = element("label", "st-field");
  control.setAttribute("aria-label", caption);
  label.append(element("span", "st-field-label", caption), control);
  return label;
}

function svgElement(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

function annualSeries(annual, years) {
  const map = new Map(annual.map(observation => [observation.year, observation]));
  return years.map(year => {
    const observation = map.get(year);
    if (!observation) return null;
    return { ...observation, values: new Map(observation.counts.map(([id, count]) => [Number(id), count])) };
  });
}

function unavailable(observation) {
  if (!observation) return "공시 없음";
  if (!observation.papers) return "소속 논문 미관측";
  return "연구축 배정 없음";
}

function schoolName(school, year) {
  return school?.yearNames?.find(entry => entry.year === year)?.school;
}

function readSchoolName(school, year) {
  if (school.campuses) return schoolName(school,year);
  if (school.institution) return schoolName(school.institution,year) + " · " + school.name + "캠퍼스";
  const entry=school.yearNames.find(r=>r.year===year);
  return [entry?.school, entry?.branch, school.code].filter(Boolean).join(" · ");
}

function publicSchoolNames(school, year) {
  const entry=school?.yearNames?.find(y=>y.year===year);
  if(!entry)return "";
  if(entry.sourceRows?.length) {
    return entry.sourceRows.map(r=>[r.school,r.schoolEn,r.branch,r.code].filter(Boolean).join(" · ")).join(" / ");
  }
  return [entry.school,entry.schoolEn,entry.branch].filter(Boolean).join(" · ");
}

function niceCeiling(max) {
  if (!(max > 0)) return 1;
  const unit = 10 ** Math.floor(Math.log10(max));
  return Math.ceil(max / unit * 2) / 2 * unit;
}

function fitYearLabels(labels) {
  const selected = labels.querySelector(".st-this-year");
  const candidates = labels.querySelectorAll("span:not([data-minor])");
  const priority = new Set([selected, labels.firstElementChild, labels.lastElementChild, ...candidates]);
  const kept = [];
  for (const tick of priority) {
    if (!tick) continue;
    const box = tick.getBoundingClientRect();
    const crowded = kept.some(other => box.left < other.right + 4 && box.right + 4 > other.left);
    tick.toggleAttribute("data-crowded", crowded);
    if (!crowded) kept.push(box);
  }
}

function sparkline(points, selected, maximum, color) {
  const width = 440, height = 42, top = 3, bottom = height - 3;
  const x = index => 3 + index / Math.max(1, points.length - 1) * (width - 6);
  const y = value => bottom - (bottom - top) * value / maximum;
  const svg = svgElement("svg", {
    viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: "none", "aria-hidden": "true",
    class: "st-spark", focusable: "false"
  });
  svg.style.setProperty("--st-line", color);
  for (let i = 0; i < points.length; i++) {
    svg.append(svgElement("line", { x1:x(i), x2:x(i), y1:0, y2:height, class:i === selected ? "st-grid-selected" : "st-grid" }));
  }
  svg.append(svgElement("line", { x1:3, x2:width-3, y1:bottom, y2:bottom, class:"st-baseline" }));
  let run = [];
  function finish() {
    if (!run.length) return;
    const path = run.map(([i, count], j) => (j ? "L" : "M") + x(i).toFixed(2) + "," + y(count).toFixed(2)).join(" ");
    svg.append(svgElement("path", { d:`${path} L${x(run.at(-1)[0])},${bottom} L${x(run[0][0])},${bottom} Z`, class:"st-area" }));
    svg.append(svgElement("path", { d:path, class:"st-line", "vector-effect":"non-scaling-stroke" }));
    if (run.length === 1) svg.append(svgElement("circle",{cx:x(run[0][0]),cy:y(run[0][1]),r:2,class:"st-point"}));
    run = [];
  }
  for (const [i, count] of points.entries()) {
    if (count == null) finish();
    else run.push([i, count]);
  }
  finish();
  if (points[selected] != null) {
    svg.append(svgElement("circle",{cx:x(selected),cy:y(points[selected]),r:3,class:"st-point"}));
  }
  return svg;
}

function summaryTable(years, counts, observations, names, selected, paperHref, shares) {
  const box = element("div","st-detail");
  const scroll = element("div","st-table-scroll");
  scroll.tabIndex=0;
  scroll.setAttribute("role","region");
  scroll.setAttribute("aria-label",shares?"연도별 비중과 편수 표":"연도별 편수 표");
  const table = element("table","st-table");
  const header = table.createTHead().insertRow();
  const appendCell = (row, text, tag, scope, current = false) => {
    const cell = element(tag, current ? "st-current-col" : "", text);
    if (scope) cell.scope=scope;
    row.append(cell);
  };
  appendCell(header,"연도","th","col");
  for (const [i, year] of years.entries()) {
    appendCell(header,String(year),"th","col",i===selected);
    if (names[i]) header.lastElementChild.title=names[i];
  }
  const body=table.createTBody();
  const rows = [
    ["연구축 논문",counts.map((p,i)=>p==null?unavailable(observations[i]):number(p))],
    ["배정 논문",observations.map(o=>o?number(o.assigned):"—")],
    ["소속 논문",observations.map(o=>o?number(o.papers):"—")]
  ];
  if(shares) rows.unshift(["선택 범위 내 비중",shares.map(value=>percent(value))]);
  for (const [label, values] of rows) {
    const row=body.insertRow();
    appendCell(row,label,"th","row");
    values.forEach((value,i)=>{
      appendCell(row,value,"td",null,i===selected);
      if(label==="연구축 논문" && counts[i]>0)row.lastElementChild.replaceChildren(yearPaperLink(years[i],counts[i],paperHref(years[i])));
    });
  }
  scroll.append(table);
  box.append(scroll);
  return box;
}

export function createTrends(root, {dataBase = DATA_URL} = {}) {
  let manifest, model, selectedYear, method, sample;
  let catalog, institutions, retired, mergerEvents, indexedYear, updateEpoch=0;
  let selection={}, fieldRegistry, fieldCounts, allowed=new Map(), annualDepartments=new Map();
  let schoolCode = "", department = "", schoolData = null;
  let searchOptions = [], schoolByCode = new Map();
  let search = "", order = "year", showAll = false, request = 0, schoolError = false;
  let nationalScale = "share";
  let graphState = null, currentLabelMap = new Map(), tooltipOwner = null;
  const expanded = new Set();
  const cache = new Map();
  const folder = new URL(dataBase, document.baseURI);
  const form = element("div","st-scopes");
  const schoolInput = element("input","st-input");
  schoolInput.type="search"; schoolInput.autocomplete="off";
  schoolInput.placeholder="학교명 입력 또는 전국";
  const datalist=element("datalist");
  datalist.id="stemm-trend-schools";
  schoolInput.setAttribute("list",datalist.id);
  const campusSelect=element("select","st-input");
  const campusField=field("캠퍼스",campusSelect);
  campusField.hidden=true;
  const deptSelect=element("select","st-input");
  deptSelect.append(option("","캠퍼스 전체"));
  deptSelect.disabled=true;
  const resetScope=element("button","st-reset","전국으로");
  resetScope.type="button"; resetScope.disabled=true;
  const scopeMessage=element("span","st-scope-status");
  scopeMessage.setAttribute("role","status");
  form.append(field("대학·캠퍼스",schoolInput),datalist,campusField,field("학과",deptSelect),resetScope,scopeMessage);

  const head=element("div","st-data-head");
  const scopeTitle=element("h2","st-title","연구축별 추이");
  const stats=element("p","st-stats");
  const transitionNote=element("p","st-transition");
  transitionNote.hidden=true;
  head.append(scopeTitle,stats,transitionNote);
  const axisInput=element("input","st-input");
  axisInput.type="search"; axisInput.placeholder="연구축 이름 또는 번호";
  axisInput.autocomplete="off";
  const sortSelect=element("select","st-input");
  sortSelect.append(option("year","선택 연도 편수순"),option("total","관측 기간 누적순"),option("delta","전년 대비 증가순"),option("name","이름순"));
  const options=element("div","st-tools");
  const controls=element("div","st-tool-fields");
  const scaleSelect=element("select","st-input");
  scaleSelect.append(option("share","선택 범위 내 비중 (%)"),option("count","절대 편수 (편)"));
  const scaleField=field("그래프 단위",scaleSelect);
  controls.append(scaleField,field("연구축 검색",axisInput),field("목록 정렬",sortSelect));
  const visibleCount=element("p","st-results");
  visibleCount.setAttribute("role","status");
  options.append(controls,visibleCount);
  const guide=element("p","st-scale");
  const axisHead=element("div","st-head-row");
  const labels=element("div","st-years");
  new ResizeObserver(()=>fitYearLabels(labels)).observe(labels);
  const chartBody=element("div","st-rows");
  const chartWrap=element("div","st-chart");
  chartWrap.append(axisHead,chartBody);
  const more=element("button","st-more");more.type="button";
  const clear=element("button","st-reset","검색 지우기");clear.type="button"; clear.hidden=true;
  controls.append(clear);
  const tooltip=element("div","st-tooltip");tooltip.hidden=true;tooltip.setAttribute("role","tooltip");
  root.classList.add("st-view");
  root.replaceChildren(form,head,options,guide,chartWrap,more,tooltip);
  const closeTooltip=()=>{tooltip.hidden=true;tooltipOwner=null;};
  function showPoint(event, chart, points, counts) {
    if (!graphState || event.pointerType === "touch") return;
    const bounds=chart.getBoundingClientRect();
    if (!bounds.width) return;
    const fraction=Math.max(0,Math.min(1,(event.clientX-bounds.left)/bounds.width));
    const index=Math.round(fraction*(graphState.years.length-1));
    const value=points[index], obs=graphState.observations[index];
    const line=graphState.names[index];
    const year=graphState.years[index];
    const display=value==null?unavailable(obs):graphState.share?percent(value):papers(value);
    tooltip.replaceChildren(element("strong",null,year+"년 · "+display));
    if(graphState.share && value!=null) tooltip.append(element("span",null,"연구축 "+papers(counts[index])+" / 선택 범위 "+papers(obs.papers)));
    if (line) tooltip.append(element("span",null,line));
    tooltip.hidden=false;tooltipOwner=chart;
    const tip=tooltip.getBoundingClientRect();
    tooltip.style.left=Math.max(8,Math.min(innerWidth-tip.width-8,event.clientX+12))+"px";
    tooltip.style.top=Math.max(8,event.clientY-tip.height-12)+"px";
  }
  function load(path) {
    if (!cache.has(path)) {
      cache.set(path,fetch(new URL(path,folder)).then(r=>{
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      }).catch(error=>{cache.delete(path);throw error;}));
    }
    return cache.get(path);
  }
  function activeName(s,year) {
    return (retired.get(s.code)??Infinity)>year && s.yearNames.find(y=>y.year===year);
  }
  function scopeCodes(s,year,includePredecessors) {
    if(!s)return null;
    if(!activeName(s,year))return new Set();
    const codes=new Set(s.sourceCodes||[s.code]);
    if(includePredecessors)for(const e of mergerEvents){
      if(e.successorCodes.length===1 && e.successorCodes[0]===s.code && year>=e.effectiveYear){
        for(const code of e.retiredCodes)codes.add(code);
      }
    }
    return codes;
  }
  function eligibleSchool(s,year) {
    if(!hasField(selection))return true;
    const map=annualDepartments.get(year);
    return [...scopeCodes(s,year,true)].some(code=>map.has(code));
  }
  function indexSchools(year) {
    const sourceCodes=new Set(institutions.flatMap(g=>g.sourceCodes));
    const schools=[...catalog.filter(s=>!sourceCodes.has(s.code)),...institutions];
    searchOptions=[];
    schoolByCode=new Map();
    for (const school of schools) {
      if(!activeName(school,year))continue;
      for (const s of [school,...(school.campuses||[])]) {
        const entry=activeName(s,year);
        if(!entry)continue;
        if(s!==school)s.institution=school;
        schoolByCode.set(s.code,s);
        if(!eligibleSchool(s,year))continue;
        const aliases=[entry.school,entry.schoolEn,readSchoolName(s,year)];
        const codes=s.institution?(entry.sourceRows||[]).map(r=>r.code):s.campuses?[]:[s.code];
        if(s.institution){
          const parent=schoolName(school,year);
          aliases.push(s.name,s.name+"캠퍼스",parent+" "+s.name,parent+" "+s.name+"캠퍼스",parent.replace(/대학교$/,"대")+" "+s.name);
          for(const r of entry.sourceRows||[])aliases.push(r.school,r.schoolEn,[r.school,r.branch].filter(Boolean).join(" "));
        }
        searchOptions.push({s,entry,codes,aliases:[...new Set(aliases.filter(Boolean).map(textKey))]});
      }
    }
    searchOptions.sort((a,b)=>readSchoolName(a.s,year).localeCompare(readSchoolName(b.s,year),"ko"));
    indexedYear=year;
  }
  function matchesSchoolInput(value) {
    const query=textKey(value);
    if(!query)return searchOptions.filter(({s})=>!s.institution);
    if(/^\d{1,7}$/.test(query))return searchOptions.filter(({codes})=>codes.includes(query.padStart(7,"0")));
    const found=searchOptions.filter(({aliases})=>aliases.some(a=>a.includes(query)));
    // A shared university name should suggest the institution once.
    const groupCodes=new Set(found.filter(({s})=>s.campuses).map(({s})=>s.code));
    return found.filter(({s})=>!s.institution||!groupCodes.has(s.institution.code));
  }
  function fillSchools(value="") {
    const items=document.createDocumentFragment();
    currentLabelMap=new Map();
    for (const {s,entry,codes} of matchesSchoolInput(value)) {
      const title=readSchoolName(s,selectedYear);
      currentLabelMap.set(title,s.code);
      const o=element("option");
      o.value=title;
      o.label=[entry.schoolEn,...(s.institution?[entry.school,...codes]:[])].filter(Boolean).join(" · ")||title;
      items.append(o);
    }
    datalist.replaceChildren(items);
  }
  function fillCampuses(school) {
    const group=school?.institution || (school?.campuses ? school : null);
    campusField.hidden=!group;
    if(!group)return;
    campusSelect.replaceChildren(option(group.code,"학교 전체"),...group.campuses.filter(c=>schoolByCode.has(c.code)).map(c=>option(c.code,c.name+"캠퍼스")));
    campusSelect.value=school.code;
  }
  let lineages;
  function fillDepartments(preferred=department) {
    preferred=lineages?.at(schoolCode,preferred,selectedYear)??preferred;
    const scope=scopeCodes(schoolByCode.get(schoolCode),selectedYear,false);
    const ds=(schoolData?.departments||[]).filter(d=>d.annual.some(a=>a.year===selectedYear) &&
      (!hasField(selection)||[...scope].some(code=>annualDepartments.get(selectedYear).get(code)?.has(d.dept))));
    department=ds.some(d=>d.dept===preferred)?preferred:"";
    const fragment=document.createDocumentFragment();fragment.append(option("",schoolByCode.get(schoolCode)?.campuses?"학교 전체 학과":"캠퍼스 전체"));
    for(const d of ds) fragment.append(option(d.dept,d.dept));
    deptSelect.replaceChildren(fragment);
    deptSelect.value=department;deptSelect.disabled=ds.length===0;
  }
  function selectTyped(submit = false) {
    const name=schoolInput.value.trim();
    fillSchools(name);
    if (!name) { if(schoolCode) chooseSchool("");else scopeMessage.textContent="";return; }
    const exact=currentLabelMap.get(name);
    if (exact) { if(exact!==schoolCode) chooseSchool(exact);return; }
    const match=matchesSchoolInput(name);
    if (submit && match.length===1) {
      chooseSchool(match[0].s.code);
    } else if (submit) {
      if(schoolCode && !match.length)chooseSchool("");
      scopeMessage.textContent=match.length?number(match.length)+"개 항목이 일치합니다. 목록에서 대학이나 캠퍼스를 선택하세요.":selectedYear+"년에 일치하는 대학이 없습니다.";
    }
  }
  function reportScope(historyMode) {
    root.dispatchEvent(new CustomEvent("trendscope",{detail:{campus:schoolCode,dept:department,historyMode}}));
  }
  function chooseSchool(code, preferred="", historyMode="push") {
    schoolCode=code;department="";schoolData=null;showAll=false;expanded.clear();
    resetScope.disabled=!code;scopeMessage.textContent="";
    const selected=schoolByCode.get(code);
    schoolInput.value=selected?readSchoolName(selected,selectedYear):"";
    fillSchools();fillCampuses(selected);fillDepartments();
    if(historyMode)reportScope(historyMode);
    return refresh(preferred);
  }
  async function refresh(preferred=department) {
    const epoch=++request;
    schoolError=false;closeTooltip();
    if (!schoolCode) {
      schoolData=null;fillDepartments();render();
      return;
    }
    schoolData=null;deptSelect.disabled=true;
    chartWrap.setAttribute("aria-busy","true");
    render();
    try {
      const value=await load(`schools/${encodeURIComponent(schoolCode)}-${method}-${sample}.json`);
      if(epoch!==request)return;
      schoolData=value;fillDepartments(preferred);
      if(preferred!==department)reportScope("replace");
    } catch {
      if(epoch!==request)return;
      schoolError=true;schoolData=null;fillDepartments();
    }
    render();
  }
  function noSeries(message,retry=false) {
    graphState=null;axisHead.replaceChildren();
    const block=element("div","st-empty",message);
    if(retry) {
      const btn=element("button","st-reset","다시 불러오기");btn.type="button";btn.addEventListener("click",()=>refresh());
      block.append(btn);
    }
    chartBody.replaceChildren(block);more.hidden=true;visibleCount.textContent="";
  }
  function render() {
    if (!model) return;
    closeTooltip();
    const school=schoolByCode.get(schoolCode);
    const scope=schoolCode?(department?"department":"school"):"national";
    const share=scope==="national" && nationalScale==="share";
    scaleField.hidden=scope!=="national";
    scaleSelect.value=nationalScale;
    sortSelect.options[0].text=share?"선택 연도 비중순":"선택 연도 편수순";
    sortSelect.options[1].text=share?"기간 합산 비중순":"관측 기간 누적순";
    const activeDept=schoolData?.departments.find(d=>d.dept===department);
    const path=lineages?.path(schoolCode,department);
    const nameAt=y=>lineages?.at(schoolCode,department,y)??department;
    let series=scope==="national"?model.annual:scope==="school"?schoolData?.annual:activeDept?.annual;
    if(activeDept && path){
      const byName=new Map(schoolData.departments.map(d=>[d.dept,d.annual]));
      series=path.flatMap(([start,end,name])=>(byName.get(name)||[]).filter(r=>start<=r.year&&r.year<=end));
    }
    const event=mergerEvents?.find(e=>e.successorCodes.length===1&&e.successorCodes[0]===schoolCode);
    const unions=event?.annualUnions?.[method+'-'+sample]||{};
    if(series&&!hasField(selection)&&scope==="school"&&Object.keys(unions).length){
      const byYear=new Map(series.map(o=>[o.year,o]));
      for(const union of Object.values(unions))byYear.set(union.year,union);
      series=[...byYear.values()];
    }
    let campusCount=scope==='national'?manifest.campuses:(school?.sourceCodes?.length||1);
    if(series && hasField(selection)){
      const filtered=fieldSeries(fieldRegistry,fieldCounts,allowed,y=>scopeCodes(school,y,!department),nameAt);
      series=filtered.annual;campusCount=filtered.campuses;
    }
    const union=!hasField(selection)&&unions[selectedYear];
    transitionNote.hidden=!union;
    if(union){
      const breakdown=union.bySource.map(({code,papers:n})=>(event.retiredCodes.includes(code)?"경과공시 ":"승계교 ")+code+" "+number(n)+"편").join(", ");
      transitionNote.replaceChildren(document.createTextNode("학교 전체는 "+breakdown+" 중 중복 "+number(union.duplicatePapers)+"편을 한 번만 세어 "+number(union.papers)+"편입니다. 학과 선택은 승계교 공시 코드 "+schoolCode+" 기준입니다. "));
      const sourceLink=element("a",null,"원소속 코드별 학과·논문 보기");
      sourceLink.href=paperListURL(selectedYear,method,sample,'',schoolCode,'');
      const historyLink=element("a",null,"대학 통합 연혁");historyLink.href=event.source;
      transitionNote.append(sourceLink,document.createTextNode(" · "),historyLink);
    }
    const title=school?.institution?readSchoolName(school,selectedYear):schoolName(school,selectedYear);
    const scopeLabel=[schoolCode?title||schoolCode:"전국",fieldLabel(selection),department].filter(Boolean).join(" · ");
    scopeTitle.textContent=scopeLabel+" 연구축별 추이";
    if(school)scopeTitle.title=[publicSchoolNames(school,selectedYear),activeDept?.annual.find(a=>a.year===selectedYear)?.deptEn].filter(Boolean).join(" · ");
    else scopeTitle.removeAttribute("title");
    if(!series) {
      document.getElementById("atlas-axes").textContent="—";
      stats.textContent="";guide.textContent="";
      chartWrap.setAttribute("aria-busy",String(!schoolError));
      noSeries(schoolError?"선택한 학교의 집계를 불러오지 못했습니다.":"선택한 학교의 집계를 불러오는 중입니다.",schoolError);
      return;
    }
    chartWrap.removeAttribute("aria-busy");
    const years=manifest.years;
    const selected=years.indexOf(selectedYear);
    const observations=annualSeries(series,years).map((o,i)=>school && !activeName(school,years[i])?null:o);
    const names=years.map((y,i)=>{
      if(!school || !activeName(school,y))return "";
      return [publicSchoolNames(school,y),nameAt(y),observations[i]?.deptEn??(path?schoolData.departments.find(d=>d.dept===nameAt(y))?.annual.find(a=>a.year===y)?.deptEn:null),unions[y]?(department?"승계교 공시 "+schoolCode:"통합 학교 전체 · 원공시 간 중복 제외"):""].filter(Boolean).join(" · ");
    });
    const obs=observations[selected];
    const observedAxes=obs ? obs.counts.filter(([,count])=>count>0).length : null;
    const totals=[campusCount,observations.reduce((sum,o)=>sum+(o?.papers||0),0),
      observedAxes];
    ['atlas-campuses','atlas-total','atlas-axes'].forEach((id,i)=>{
      const target=document.getElementById(id);
      if(target)target.textContent=totals[i]==null?"—":number(totals[i]);
    });
    stats.replaceChildren(element("strong",null,selectedYear+"년"),document.createTextNode(" · "+
      (obs?"소속 논문 "+papers(obs.papers)+" · 연구축 배정 "+papers(obs.assigned)+" · 미배정 "+papers(obs.papers-obs.assigned)
        +" · 전체 기간 고정축 "+number(model.axes.length)+"개 중 "+number(observedAxes)+"개 관측":"해당 연도 공시 없음")));
    guide.textContent="";
    graphState={years,observations,names,share};
    labels.replaceChildren();
    for(const [i,y] of years.entries()) {
      const tick=element("span",i===selected?"st-this-year":"",String(y));
      if(i!==selected && i!==0 && i!==years.length-1 && i%3!==0)tick.setAttribute("data-minor","");
      if (i>0 && i<years.length-1) tick.style.left=`clamp(2ch, ${i/(years.length-1)*100}%, calc(100% - 2ch))`;
      labels.append(tick);
    }
    axisHead.replaceChildren(element("span",null,"연구축"),labels,element("span",null,selectedYear+"년"),element("span",null,"전년 대비"),element("span"));
    fitYearLabels(labels);
    if(observations.every(o=>!o||!o.assigned)) {
      noSeries("이 범위에서는 연구축이 배정된 논문이 관측되지 않았습니다.");
      return;
    }
    const q=textKey(search);
    const rows=[];
    for(const axis of model.axes) {
      if(q && !textKey([axis.id,axis.label].join(" ")).includes(q) && !textKey(axis.label).includes(q))continue;
      const counts=observations.map(o=>(share?o?.papers:o?.assigned)?(o.values.get(Number(axis.id))||0):null);
      const total=counts.reduce((sum,n)=>sum+(n||0),0);
      if((scope!=="national" || hasField(selection)) && !total) continue;
      const points=share?counts.map((n,i)=>n==null?null:100*n/observations[i].papers):counts;
      const previous=selected>0?points[selected-1]:null, current=points[selected];
      rows.push({axis,counts,points,total,current,delta:current!=null&&previous!=null?current-previous:null});
    }
    const peak=rows.reduce((max,row)=>Math.max(max,...row.points),0);
    const maximum=share?niceCeiling(peak):Math.max(10,niceCeiling(peak));
    if(rows.length) guide.textContent=share
      ? "각 연도에 선택한 범위의 전체 논문(미배정 포함) 중 이 연구축에 배정된 비율입니다. 검색에 맞는 모든 연구축에 같은 세로 눈금 0–"+percent(maximum)+"를 적용합니다. 전년 대비 변화는 퍼센트포인트(%p)입니다."
      : "선택 범위의 전체 연도와 검색에 맞는 연구축에 같은 세로 눈금 0–"+number(maximum)+"편을 적용했습니다.";
    if(path && rows.length)guide.append(" 학과 명칭 이력은 "+lineages.describe(path)+"입니다.");
    if(rows.length) guide.append(" 선의 연도를 누르면 논문 목록을, 행을 펼치면 연도별 수치를 볼 수 있습니다.");
    if(order==="name") rows.sort((a,b)=>a.axis.label.localeCompare(b.axis.label)||a.axis.id-b.axis.id);
    else {
      const key=order==="year"?"current":order;
      rows.sort((a,b)=>(b[key]??-Infinity)-(a[key]??-Infinity)||b.total-a.total||a.axis.id-b.axis.id);
    }
    const visible=showAll?rows:rows.slice(0,DISPLAY_ROWS);
    visibleCount.textContent=number(rows.length)+"개 연구축 중 "+number(visible.length)+"개 표시";
    clear.hidden=!search;
    const fragment=document.createDocumentFragment();
    if(!visible.length) fragment.append(element("div","st-empty","일치하는 연구축이 없습니다."));
    for(const {axis,counts,points,current,delta} of visible) {
      const id=String(axis.id),color=axisColor(method,sample,axis.id);
      const details=element("details","st-row");details.open=expanded.has(id);
      const summary=element("summary","st-summary");
      const label=element("span","st-axis-name");
      const title=element("span","st-axis-label",axis.label);title.title=axis.label;
      label.append(element("span","st-axis-id","축 "+id),title);
      const chart=sparkline(points,selected,maximum,color);
      const paperHref=y=>paperListURL(y,method,sample,axis.id,schoolCode,nameAt(y),department&&unions[y]?schoolCode:'',selection);
      chart.addEventListener("click",e=>{
        const bounds=chart.getBoundingClientRect();
        const i=Math.max(0,Math.min(years.length-1,Math.round((e.clientX-bounds.left)/bounds.width*(years.length-1))));
        if(counts[i]>0){e.preventDefault();location.assign(paperHref(years[i]));}
      });
      chart.addEventListener("pointermove",event=>showPoint(event,chart,points,counts));
      chart.addEventListener("pointerleave",()=>{if(tooltipOwner===chart)closeTooltip();});
      const currentText=share?percent(current):papers(current);
      const count=element("strong","st-count",currentText);
      if(current==null)count.title=unavailable(obs);
      const deltaText=delta==null?"—":(delta>0?"+":"")+(share?percent(delta,"%p"):papers(delta));
      const diff=element("span","st-diff"+(delta>0?" st-up":delta<0?" st-down":""),deltaText);
      const chevron=element("span","st-chevron");chevron.setAttribute("aria-hidden","true");
      summary.append(label,chart,count,diff,chevron);
      summary.setAttribute("aria-label",`축 ${id} ${axis.label}, ${selectedYear}년 ${current==null?unavailable(obs):currentText}, 전년 대비 ${deltaText}. 연도별 표`);
      details.append(summary);
      const addTable=()=>{if(details.childElementCount===1) details.append(summaryTable(years,counts,observations,names,selected,paperHref,share?points:null));};
      if(details.open)addTable();
      details.addEventListener("toggle",()=>{
        if(!details.isConnected)return;
        if(details.open){expanded.add(id);addTable();}else expanded.delete(id);
      });
      fragment.append(details);
    }
    chartBody.replaceChildren(fragment);
    more.hidden=rows.length<=DISPLAY_ROWS;
    more.textContent=showAll?"상위 "+DISPLAY_ROWS+"개만 보기":"연구축 "+number(rows.length)+"개 전체 보기";
    more.setAttribute("aria-expanded",String(showAll));
  }
  schoolInput.addEventListener("input",()=>selectTyped());
  schoolInput.addEventListener("change",()=>selectTyped(true));
  schoolInput.addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();selectTyped(true);}});
  resetScope.addEventListener("click",()=>chooseSchool(""));
  campusSelect.addEventListener("change",()=>chooseSchool(campusSelect.value));
  deptSelect.addEventListener("change",()=>{department=deptSelect.value;showAll=false;expanded.clear();reportScope("push");render();});
  axisInput.addEventListener("input",()=>{search=axisInput.value.trim();showAll=false;render();});
  sortSelect.addEventListener("change",()=>{order=sortSelect.value;render();});
  scaleSelect.addEventListener("change",()=>{
    nationalScale=scaleSelect.value;
    root.dispatchEvent(new CustomEvent("trendscale",{detail:nationalScale}));
    render();
  });
  clear.addEventListener("click",()=>{axisInput.value="";search="";showAll=false;render();axisInput.focus();});
  more.addEventListener("click",()=>{showAll=!showAll;render();});
  root.addEventListener("keydown",event=>{if(event.key==="Escape")closeTooltip();});
  function resolveSchool(value) {
    if(!value)return "";
    if(schoolByCode.has(value))return value;
    const query=textKey(value);
    const matches=matchesSchoolInput(value);
    if(matches.length!==1)return "";
    const {s,aliases,codes}=matches[0];
    return aliases.includes(query) || (/^\d{1,7}$/.test(query)&&codes.includes(query.padStart(7,"0"))) ? s.code : "";
  }
  return {
    loading() {
      document.getElementById("atlas-axes").textContent="…";
      ++request; ++updateEpoch;
      chartWrap.setAttribute("aria-busy","true");
      stats.textContent="";guide.textContent="";transitionNote.hidden=true;
      noSeries("선택한 범위의 집계를 불러오는 중입니다.");
    },
    failed() {
      document.getElementById("atlas-axes").textContent="—";
      chartWrap.removeAttribute("aria-busy");
      noSeries("선택한 범위의 자료를 불러오지 못했습니다.");
    },
    async update(state) {
      const epoch=++updateEpoch;
      nationalScale=state.scale==="count"?"count":"share";
      const changed=method!==state.method || sample!==state.sample || manifest!==state.manifest;
      const fieldChanged=fieldLabel(selection)!==fieldLabel(state.selection||{});
      lineages=state.lineages;selection=state.selection||{};fieldRegistry=state.fieldRegistry;fieldCounts=state.counts;
      if(fieldChanged){
        allowed=new Map();annualDepartments=new Map();
        if(hasField(selection))for(const y of state.manifest.years){
          const ids=matchingUnits(fieldRegistry,y,selection),map=new Map();
          for(const id of ids){
            const [code,dept]=fieldRegistry.units[id];
            if(!map.has(code))map.set(code,new Set());
            map.get(code).add(dept);
          }
          allowed.set(y,ids);annualDepartments.set(y,map);
        }
      }
      const yearChanged=selectedYear!==Number(state.year);
      method=state.method;sample=state.sample;manifest=state.manifest;selectedYear=Number(state.year);
      model=manifest.models[method+"-"+sample];
      if(!model || !manifest.years.includes(selectedYear)) {
        ++request;graphState=null;stats.textContent="";guide.textContent="";
        noSeries("선택한 조건의 집계를 찾을 수 없습니다."); return;
      }
      if(!catalog){
        schoolInput.disabled=true;
        const [source,index,history]=await Promise.all([load("schools.json"),load("trend-institutions.json"),load("school-lifecycle.json")]);
        if(epoch!==updateEpoch)return;
        catalog=source;institutions=index.institutions;mergerEvents=history.events;
        retired=new Map(history.events.flatMap(event=>event.retiredCodes.map(code=>[code,event.effectiveYear])));
        schoolInput.disabled=false;
      }
      if(fieldChanged||indexedYear!==selectedYear)indexSchools(selectedYear);
      const requested=state.campus??schoolCode, code=resolveSchool(requested), dept=code?(state.dept??department):"";
      if(changed||fieldChanged||yearChanged||code!==schoolCode||dept!==department||(code&&!schoolData)){
        const result=chooseSchool(code,dept,null);
        if(requested!==code || (!code&&state.dept)) {
          root.dispatchEvent(new CustomEvent("trendscope",{detail:{campus:code,dept,historyMode:"replace"}}));
          if(requested && !code)scopeMessage.textContent=selectedYear+"년 명부에서 일치하는 학교를 찾을 수 없어 전국을 표시합니다.";
        }
        await result;
      } else {
        fillSchools();render();
        if(requested!==code || (!code&&state.dept))reportScope("replace");
      }
    }
  };
}
