"use strict";
const byId = (id) => document.getElementById(id);
const labels = ["키워드 빈도", "제목·초록 유사도", "참고문헌 유사도", "분야 내 참고문헌"];
const descriptions = [
  "키워드가 검출된 논문 비율(%)입니다. 한 논문이 여러 분야에 포함될 수 있습니다.",
  "영어 제목·초록이 분야 방향에 가까운 정도를 나타냅니다. 범위는 0–100입니다.",
  "논문의 참고문헌 구성이 분야 방향과 가까운 정도를 나타냅니다. 범위는 0–100입니다.",
  "해당 분야 키워드가 검출된 논문만을 대상으로 참고문헌 유사도를 비교합니다. 범위는 0–100입니다."
];
let dataset;
const histories = new Map();
const state = {unit: null, year: 2024, field: 3, metric: 2};
const fmt = new Intl.NumberFormat("ko-KR", {maximumFractionDigits:1});
const fmtScore = new Intl.NumberFormat("ko-KR", {minimumFractionDigits:1, maximumFractionDigits:1});
function element(tag,text) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
}
function option(value,label) { return new Option(label, String(value)); }
function norm(s) { return String(s).normalize("NFC").replace(/\s+/g,"").toLowerCase(); }
function schoolLabel(r) { return [r[2],r[3]].filter(Boolean).join(" · "); }
function score(value) { return fmtScore.format(value) + (state.metric===0 ? "%" : ""); }
function byYear(records,year) { return records.find(r=>r[1]===year); }
function nameKeys(row) { return row[6].split("|").filter(Boolean).map(f=>dataset.field_labels[dataset.fields.indexOf(f)]); }

function chooseSchools() {
  const query = norm(byId("search").value);
  const matching = [...histories.values()].filter(rows=>!query || rows.some(r=>norm([r[2],r[3],r[4]].join(" ")).includes(query)));
  matching.sort((a,b)=>schoolLabel(a.at(-1)).localeCompare(schoolLabel(b.at(-1)), "ko"));
  const select = byId("unit");
  select.replaceChildren(...matching.map(rows=>{
    const last=rows.at(-1);
    return option(last[0], [last[2],last[3],last[4]].filter(Boolean).join(" · "));
  }));
  if (!matching.some(rows=>rows[0][0]===state.unit)) state.unit=matching.length ? matching[0][0][0] : null;
  if (state.unit!==null) select.value=String(state.unit);
  byId("noResults").hidden=matching.length!==0;
  byId("view").hidden=matching.length===0;
  refresh();
}
function drawHeat(rows) {
  const table=byId("heat");
  const heading=element("tr");
  heading.append(element("th","분야 / 연도"));
  for (const y of dataset.years) {
    const th=element("th",y); th.scope="col"; heading.append(th);
  }
  table.tHead.replaceChildren(heading);
  const allRows=[];
  const stops=["#eff3f4","#dce9ee","#c6dce3","#a8ccd7","#7fb4c4","#5398ae","#2a7b96","#125f79","#104d63","#083749"];
  dataset.fields.forEach((field,fi)=>{
    const tr=element("tr"), th=element("th",dataset.field_labels[fi]); th.scope="row";tr.append(th);
    for (const year of dataset.years) {
      const row=byYear(rows,year), cell=row?.[7][fi][state.metric], td=element("td");
      if (cell && cell[0]!==null) {
        const [value,rank,n]=cell;
        const btn=element("button",fmtScore.format(value)); btn.type="button";
        const band=Math.max(0,Math.min(9,Math.floor(value/10)));
        btn.style.setProperty("--heat-color",stops[band]);
        btn.style.setProperty("--heat-ink",band>5?"#fff":"#152d36");
        const active=year===state.year && fi===state.field;
        btn.classList.toggle("selected",active);btn.setAttribute("aria-pressed",String(active));
        btn.id="cell-"+fi+"-"+year;
        btn.title=year+"년 "+dataset.field_labels[fi]+", "+score(value)+", "+fmt.format(rank)+"위 / "+n+"개";
        btn.setAttribute("aria-label",btn.title);
        btn.addEventListener("click",()=>{
          state.year=year;state.field=fi;refresh();
          byId(btn.id)?.focus({preventScroll:true});
        });
        td.append(btn);
      } else {
        const blank=element("span"); blank.className="missing"; blank.title="공개된 값 없음";
        const alt=element("span","공개된 값 없음"); alt.className="sr"; blank.append(alt); td.append(blank);
      }
      tr.append(td);
    }
    allRows.push(tr);
  });
  table.tBodies[0].replaceChildren(...allRows);
}
function drawNational(row) {
  const field=dataset.field_labels[state.field], tag=labels[state.metric];
  byId("rank-context").textContent=state.year+"년 · "+field+" · "+tag;
  byId("measure-label").textContent=tag;
  const peers=dataset.data.filter(r=>r[1]===state.year && r[7][state.field][state.metric][0]!==null);
  peers.sort((a,b)=>a[7][state.field][state.metric][1]-b[7][state.field][state.metric][1] || a[2].localeCompare(b[2],"ko"));
  const selected=row?.[7][state.field][state.metric];
  byId("selection").textContent=row && selected[0]!==null
    ? row[2]+" · "+row[4]+"　"+fmt.format(selected[1])+"위 / "+selected[2]+"개 학과 · "+score(selected[0])+(row[5]<10?" · 소표본 ("+row[5]+"편)":"")
    : row ? row[2]+" · "+row[4]+"의 선택 지표는 공개 기준을 충족하지 않거나 관측값이 없습니다." : "이 학과 계보는 선택한 연도에 등록된 명칭이 없습니다.";
  const body=byId("national").tBodies[0];
  const trList=peers.map(r=>{
    const [value,rank,n]=r[7][state.field][state.metric];
    const tr=element("tr"); tr.classList.toggle("active",r[0]===state.unit);
    const university=element("td"),btn=element("button",schoolLabel(r));
    btn.type="button";btn.setAttribute("aria-label",schoolLabel(r)+" "+r[4]+"의 연도별 연구 분야 보기");
    btn.addEventListener("click",()=>{
      state.unit=r[0]; byId("search").value=""; chooseSchools();
      byId("unit").focus();
    });
    university.append(btn);
    const size=element("td",r[5]+"편");
    if(r[5]<10) size.append(element("small","소표본"));
    tr.append(element("td",fmt.format(rank)+"위 / "+n+"개"),university,element("td",r[4]),element("td",score(value)),size);
    return tr;
  });
  if (!trList.length) {
    const empty=element("tr"),td=element("td","이 조건에서 공개할 수 있는 학과가 없습니다.");
    td.colSpan=5;empty.append(td);trList.push(empty);
  }
  body.replaceChildren(...trList);
}
function refresh() {
  if(state.unit===null || !dataset)return;
  const rows=histories.get(state.unit), row=byYear(rows,state.year);
  byId("year").value=String(state.year);byId("field").value=String(state.field);byId("metric").value=String(state.metric);
  const current=row || rows.at(-1), keywords=row ? nameKeys(row) : [];
  byId("heat-title").textContent=schoolLabel(current)+" 연도별 연구 분야";
  byId("dept-name").textContent=row ? state.year+"년 등록명　"+row[4]+(keywords.length?"　학과명 키워드　"+keywords.join(", "):"")
    : state.year+"년 등록명 없음 · 관측 기간 "+rows[0][1]+"–"+rows.at(-1)[1]+"년";
  byId("metric-description").textContent=descriptions[state.metric];
  drawHeat(rows);drawNational(row);
}
async function start() {
  try {
    const response=await fetch("public.json");
    if (!response.ok) throw Error("missing dataset");
    dataset=await response.json();
    for (const row of dataset.data) {
      if (!histories.has(row[0])) histories.set(row[0],[]);
      histories.get(row[0]).push(row);
    }
    for(const rows of histories.values())rows.sort((a,b)=>a[1]-b[1]);
    state.unit=dataset.data.find(r=>r[1]===2024 && r[2]==="강원대학교" && r[3]==="춘천시")?.[0] ?? dataset.data[0][0];
    byId("year").replaceChildren(...dataset.years.map(y=>option(y,y)));
    byId("field").replaceChildren(...dataset.field_labels.map((f,i)=>option(i,f)));
    byId("metric").replaceChildren(...labels.map((s,i)=>option(i,s)));
    chooseSchools();byId("content").hidden=false;byId("loading").hidden=true;
  } catch {
    byId("loading").textContent="연도별 자료를 불러오지 못했습니다. 페이지를 새로 고쳐 주세요.";
  }
}
byId("controls").addEventListener("submit", e=>e.preventDefault());
byId("search").addEventListener("input",chooseSchools);
for (const key of ["unit","year","field","metric"]) byId(key).addEventListener("change",e=>{
  state[key]=Number(e.target.value); refresh();
});
byId("contrast").addEventListener("click",e=>{
  const enabled=e.currentTarget.getAttribute("aria-pressed")!=="true";
  e.currentTarget.setAttribute("aria-pressed",String(enabled));
  document.documentElement.dataset.krdsMode=enabled?"high-contrast":"light";
});
start();
