"use strict";
const id = name => document.getElementById(name);
const inks = ["#2563a2","#ad5024","#70469c"];
const track = {physics:"물리학계열",education:"물리교육",related:"인접계열"};
const el = (tag,attrs,label) => {
  const v = document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,val] of Object.entries(attrs)) v.setAttribute(k,val);
  if(label!=null)v.textContent=label;
  return v;
};
function tableRow(cells) {
  const tr=document.createElement("tr");
  cells.forEach((v,i)=>{const td=document.createElement(i?"td":"th");if(!i)td.scope="row";td.textContent=v;tr.append(td);});
  return tr;
}
function render(d) {
  const key=id("dept").value, scores=key ? d.scores[key] : d.national;
  const valid=scores.filter(x=>x!=null).length;
  id("status").textContent = key ? valid+"개 연도에서 주성분 점수를 계산했습니다." : "2014~2026년 모두 비교 가능한 물리학계열 "+d.balanced+"개 학과에 같은 가중치를 준 평균입니다.";
  const rows=scores.map((s,i)=>tableRow([d.years[i],...[0,1,2].map(k=>s?s[k].toFixed(3):"—")]));
  id("values").replaceChildren(...rows);
  const max=Math.max(.025,...scores.filter(Boolean).flat().map(Math.abs))*1.1;
  const x=i=>60+66*i, y=v=>141-v/max*115;
  const svg=id("chart");svg.replaceChildren();
  for(const f of [-1,-.5,0,.5,1]){
    svg.append(el("line",{x1:53,x2:860,y1:y(f*max),y2:y(f*max),stroke:f?"#e4e8eb":"#6c7d87"}));
    svg.append(el("text",{x:49,y:y(f*max)+4,"text-anchor":"end",fill:"#495f6e","font-size":12},(f*max).toFixed(2)));
  }
  d.years.forEach((a,i)=>{svg.append(el("text",{x:x(i),y:283,"text-anchor":"middle","font-size":12},a));});
  inks.forEach((color,k)=>scores.forEach((row,i)=>{
    if(!row)return;
    if(i&&scores[i-1])svg.append(el("line",{x1:x(i-1),y1:y(scores[i-1][k]),x2:x(i),y2:y(row[k]),stroke:color,"stroke-width":2.1,"stroke-dasharray":d.years[i]===2026?"5 4":"none"}));
    const dot=el("circle",{cx:x(i),cy:y(row[k]),r:3.4,fill:color});
    dot.append(el("title",{},d.years[i]+"년 · 주성분 "+(k+1)+" · "+row[k].toFixed(3)));svg.append(dot);
  }));
}
fetch("time-modes.json").then(r=>{if(!r.ok)throw Error(r.status);return r.json();}).then(d=>{
  for(const u of d.units.slice().sort((a,b)=>a.school.localeCompare(b.school,"ko"))){
    id("dept").add(new Option(u.school+" · "+u.name+" ("+track[u.track]+")",u.id));
  }
  id("loadings").replaceChildren(...d.modes.map(m=>tableRow([m.id,(100*m.variance).toFixed(1)+"%",m.minus.join(" / "),m.plus.join(" / ")])));
  id("fit").textContent="2014~2025년에 연간 5편 이상 분류된 해가 3번 이상인 물리학계열 "+d.fit_units+"개 학과, "+d.fit_years+"개 학과·연도를 사용했다. 세 방향은 학과 내 연도별 구성 분산의 "+(100*d.modes.reduce((v,m)=>v+m.variance,0)).toFixed(1)+"%를 담는다.";
  id("dept").addEventListener("change",()=>render(d));render(d);
}).catch(()=>{id("status").textContent="자료를 불러오지 못했습니다. 아래 CSV에서 결과를 확인할 수 있습니다.";});
