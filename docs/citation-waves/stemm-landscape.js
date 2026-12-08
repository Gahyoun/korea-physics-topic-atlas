import {enableMapFullscreen} from "./stemm-fullscreen.js";
import {clusterColor} from "./stemm-palette.js";
import landscapeColors from "./stemm-data/cluster-colors/landscape.js";
// The full cosine matrix includes pairs omitted by mutual-nearest-neighbor thresholding.
import {createCurriculumComparison} from './stemm-curriculum-comparison.js';
const fmt = new Intl.NumberFormat("ko-KR");
const dec = x => Number.isFinite(x) ? x.toFixed(3) : "—";
const gammaText = x => Number(x).toLocaleString("en-US",{minimumFractionDigits:1,maximumFractionDigits:2});
const label = n => n.school + " – " + n.dept + (n.branch && n.branch !== "본교" ? " (" + n.branch + ")" : "")+(n.schoolOrigin?" ("+n.schoolOrigin+")":"");
const searchable = v => String(v ?? "").normalize("NFKC").toLocaleLowerCase().replace(/\s/g, "");
const heatStops = [[252,253,255],[207,231,246],[125,183,217],[76,106,171],[76,47,130]];
const ramp = Array.from({length:256},(_,k) => {
  const t = k * 4 / 255, i = Math.min(3, Math.floor(t));
  return heatStops[i].map((c,j) => Math.round(c+(heatStops[i+1][j]-c)*(t-i)));
});
const html = (tag,text,cls) => {
  const node=document.createElement(tag);
  if(text != null) node.textContent=text;
  if(cls) node.className=cls;
  return node;
};
const svg = (tag, attrs={}, text) => {
  const node=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
  if(text!=null)node.textContent=text;
  return node;
};
const option = (select,value,text) => select.add(new Option(text,String(value)));
function table(headers, rows) {
  const t=html("table"),r=t.createTHead().insertRow();
  headers.forEach(h=>{const cell=html("th",h);cell.scope="col";r.append(cell);});
  const body=t.createTBody();
  for(const row of rows){const tr=body.insertRow();row.forEach(c=>tr.insertCell().textContent=c);}
  return t;
}
function buildMatrix(nodes) {
  const n=nodes.length, matrix=new Float32Array(n*n), postings=new Map();
  for(const node of nodes) {
    const norm=Math.sqrt(node.axes.reduce((sum,[,c])=>sum+c*c,0));
    if(!norm) continue;
    matrix[node.id*n+node.id]=1;
    for(const [axis,c] of node.axes) {
      if(!postings.has(axis))postings.set(axis,[]);
      postings.get(axis).push([node.id,c/norm]);
    }
  }
  for(const items of postings.values()) {
    for(let i=1;i<items.length;i++){
      const [a,wa]=items[i],start=a*n;
      for(let j=0;j<i;j++) {
        const [b,wb]=items[j];
        matrix[start+b]+=wa*wb;
      }
    }
  }
  for(let a=1;a<n;a++)for(let b=0;b<a;b++){
    const ab=a*n+b;
    matrix[b*n+a]=matrix[ab]=Math.min(1,matrix[ab]);
  }
  return matrix;
}
function makeGroups(part,nodes) {
  const groups=new Map();
  for(const n of nodes) {
    const id=part.membership[n.id];
    if(!groups.has(id))groups.set(id,{id,ids:[],votes:new Map(),fields:new Map()});
    const g=groups.get(id);g.ids.push(n.id);
    g.votes.set(n.dept,(g.votes.get(n.dept)||0)+1);
    g.fields.set(n.field,(g.fields.get(n.field)||0)+1);
  }
  const ranked=[...groups.values()].filter(g=>g.id>=0).sort((a,b)=>b.ids.length-a.ids.length||a.id-b.id);
  const counts = (a,b) => b[1]-a[1] || a[0].localeCompare(b[0],"ko");
  for(const g of groups.values()){
    const n=g.ids.length, votes=[...g.votes].sort(counts), [dept,top]=votes[0];
    const display=([name,v])=>name+" "+v+"/"+n+" ("+(100*v/n).toFixed(1)+"%)";
    if(part.displayOrigin){
      g.short=part.originLabel;g.label=g.short+" · "+n+"개 학과";
    }else if(g.id<0){
      g.short="고립 학과";g.label=g.short+" · "+n+"개 학과";
    }else if(part.gamma===0){
      const index=ranked.indexOf(g);
      g.short=index===0?"최대 연결성분":"연결성분 "+(index+1);
      g.label=g.short+" · "+n+"개 학과";
    }else if(2*top>n){
      g.short=dept+" "+top+"/"+n;
      g.label="다수 학과명 · "+display(votes[0]);
    }else{
      const typical=votes.slice(0,3), leadingField=[...g.fields].sort(counts)[0];
      g.short="혼합 · "+typical.slice(0,2).map(([name])=>name).join("·");
      g.label="혼합 · 구성 예 "+typical.map(display).join(", ")+" · 최다 계열 "+display(leadingField);
      g.sub=dept+" "+top+"/"+n+" ("+(100*top/n).toFixed(1)+"%)";
    }
  }
  return groups;
}
const groupOrder = (a,b) => (a.id<0)-(b.id<0)||b.ids.length-a.ids.length||a.id-b.id;
function preparePartitions(stable,nodes,scope,keepOrder=false) {
  const ordered=[...stable];if(!keepOrder)ordered.sort((a,b)=>a.gamma-b.gamma);
  const parts=ordered.map(p=>({...p,groups:makeGroups(p,nodes)}));
  parts.forEach((p,t)=>{
    p.order=[...p.groups.values()].sort(groupOrder);
    if(t){
      const old=parts[t-1];
      const centroids=new Map(p.order.map(g=>[g.id,g.ids.reduce((sum,id)=>sum+old.groups.get(old.membership[id]).center,0)/g.ids.length]));
      p.order.sort((a,b)=>(a.id<0)-(b.id<0)||centroids.get(a.id)-centroids.get(b.id)||groupOrder(a,b));
    }
    let count=0;
    const strip=landscapeColors[scope+"/"+p.gamma];
    for(const [i,g] of p.order.entries()){
      g.center=count+g.ids.length/2;count+=g.ids.length;g.ordinal=i;g.color=p.displayOrigin?"#909bad":clusterColor(strip,g.id);
    }
  });
  return parts;
}
function transitions(a,b) {
  const groups=new Map();
  a.membership.forEach((from,i)=>{
    const to=b.membership[i],key=from+"/"+to;
    if(!groups.has(key))groups.set(key,{from,to,n:0});
    groups.get(key).n++;
  });
  return Array.from(groups.values()).sort((p,q)=>a.groups.get(p.from).ordinal-a.groups.get(q.from).ordinal||b.groups.get(p.to).ordinal-b.groups.get(q.to).ordinal);
}
const groupName = (part,id) => {
  const g=part.groups.get(id);
  return g.id<0||part.gamma===0?g.label:"군집 "+g.id+" · "+g.label;
};
let memberPanelCount=0;
function createMemberPanel(readout){
  const panel=html("div",null,"ls-members-panel"), heading=html("h3"), summary=html("p"), list=html("div",null,"ls-members-list");
  const close=html("button","닫기"), header=html("header");
  panel.id="ls-members-"+(++memberPanelCount);heading.id=panel.id+"-title";panel.hidden=true;
  panel.setAttribute("role","dialog");panel.setAttribute("aria-labelledby",heading.id);
  close.type="button";close.setAttribute("aria-label","군집 학과 명단 닫기");
  list.tabIndex=0;list.setAttribute("role","region");list.setAttribute("aria-label","학교·캠퍼스별 학과 전체 명단");
  header.append(heading,close);panel.append(header,summary,list);readout.closest("section").append(panel);
  let anchor=null,pinned=false,timer=0,returningFocus=false;
  const events=new AbortController(),opts={signal:events.signal};
  function position(){
    if(!anchor)return;
    const r=anchor.getBoundingClientRect(),box=panel.getBoundingClientRect(),w=document.documentElement.clientWidth,h=window.innerHeight,edge=8;
    const left=r.right+edge+box.width<=w-edge?r.right+edge:r.left-edge-box.width;
    panel.style.left=Math.max(edge,Math.min(w-box.width-edge,left))+"px";
    panel.style.top=Math.max(edge,Math.min(h-box.height-edge,r.top))+"px";
  }
  function hide(restore=false){
    clearTimeout(timer);if(!anchor)return;
    const old=anchor;anchor=null;pinned=false;panel.hidden=true;old.setAttribute("aria-expanded","false");
    if(restore&&old.isConnected){returningFocus=true;old.focus({preventScroll:true});returningFocus=false;}
  }
  function delayHide(){clearTimeout(timer);if(!pinned)timer=setTimeout(()=>hide(),230);}
  function show(target,part,group,nodes,pin=false){
    if(returningFocus||(pinned&&!pin))return;
    clearTimeout(timer);
    if(anchor!==target){
      hide();anchor=target;
      const members=group.ids.map(id=>nodes[id]).sort((a,b)=>a.school.localeCompare(b.school,"ko")||String(a.branch||"").localeCompare(String(b.branch||""),"ko")||String(a.schoolCode||"").localeCompare(String(b.schoolCode||""))||a.dept.localeCompare(b.dept,"ko")||a.id-b.id);
      const campuses=new Map(),schools=new Set();
      for(const n of members){
        schools.add(n.school);
        const key=JSON.stringify([n.school,n.schoolCode,n.branch]);
        if(!campuses.has(key))campuses.set(key,{node:n,depts:[]});
        campuses.get(key).depts.push(n.dept);
      }
      heading.textContent=part.displayOrigin?part.originLabel:group.id<0?"고립 학과":"군집 "+group.id+" · "+group.short;
      summary.textContent="γ "+gammaText(part.gamma)+" · 학교 "+fmt.format(schools.size)+"곳 · 캠퍼스 "+fmt.format(campuses.size)+"곳 · 학과 "+fmt.format(members.length)+"개";
      const rows=document.createDocumentFragment();
      for(const {node,depts} of campuses.values()){
        const h=html("h4",node.school+" · "+(node.branch||"캠퍼스 미공시")+(node.schoolOrigin?" ("+node.schoolOrigin+")":node.schoolCode?" ("+node.schoolCode+")":"")),ul=html("ul");
        depts.forEach(d=>ul.append(html("li",d)));rows.append(h,ul);
      }
      list.replaceChildren(rows);list.scrollTop=0;panel.hidden=false;anchor.setAttribute("aria-expanded","true");
      readout.textContent=heading.textContent+" · "+summary.textContent;position();
    }
    if(pin){pinned=true;close.focus({preventScroll:true});}
  }
  function bind(target,part,group,nodes){
    target.setAttribute("aria-controls",panel.id);target.setAttribute("aria-haspopup","dialog");target.setAttribute("aria-expanded","false");
    target.addEventListener("pointerenter",e=>{if(e.pointerType!=="touch")show(target,part,group,nodes);});
    target.addEventListener("pointerleave",delayHide);
    target.addEventListener("focus",()=>show(target,part,group,nodes));
    target.addEventListener("blur",e=>{if(!pinned&&!panel.contains(e.relatedTarget))delayHide();});
    target.addEventListener("click",()=>{if(pinned&&anchor===target)hide(true);else show(target,part,group,nodes,true);});
    target.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();show(target,part,group,nodes,true);}});
  }
  panel.addEventListener("pointerenter",()=>clearTimeout(timer));
  panel.addEventListener("pointerleave",delayHide);
  panel.addEventListener("focusin",()=>{clearTimeout(timer);pinned=true;});
  close.addEventListener("click",()=>hide(true));
  document.addEventListener("keydown",e=>{
    if(!anchor)return;
    if(e.key==="Escape"){e.preventDefault();hide(pinned||panel.contains(document.activeElement));}
    else if(pinned&&e.key==="Tab"){
      e.preventDefault();(document.activeElement===close?list:close).focus({preventScroll:true});
    }
  },opts);
  document.addEventListener("pointerdown",e=>{if(anchor&&!panel.contains(e.target)&&!anchor.contains(e.target))hide();},opts);
  window.addEventListener("resize",position,opts);
  document.addEventListener("scroll",e=>{if(anchor&&!panel.contains(e.target))position();},{...opts,capture:true});
  return {bind,hide,destroy(){hide();events.abort();panel.remove();}};
}
const markup=`
  <p data-ref="status" class="ls-status" role="status">자료를 불러오는 중입니다.</p>
  <div data-ref="body" hidden>
    <section aria-label="학과 유사도 행렬">
      <div class="ls-heading"><h2>학과 유사도 행렬</h2><button type="button" data-ref="csv">현재 행렬 CSV ↓</button></div>
      <p class="ls-desc" data-ref="coverage"></p>
      <div class="ls-tools">
        <label>학과 정렬 기준<select data-ref="partition"></select></label>
        <label>행 검색<input type="search" data-ref="rowQuery" placeholder="학교 또는 학과"></label>
        <label>열 검색<input type="search" data-ref="colQuery" placeholder="학교 또는 학과"></label>
        <label>축당 표시 수<select data-ref="limit"><option value="0">전체</option><option value="100">100개</option><option value="40">40개</option><option value="15">15개</option><option value="5">5개</option></select></label>
      </div>
      <div class="ls-matrix-layout"><div class="ls-matrix-figure">
        <div class="ls-gradient-key"><span>연구축 편수 코사인 유사도</span><i></i><span>0</span><span>1</span></div>
        <div class="ls-matrix-wrap"><canvas tabindex="0" data-ref="heat" aria-label="학과 쌍 유사도. 화살표로 칸을 선택하세요. 행과 열의 학과 선택 목록으로도 같은 수치를 확인할 수 있습니다."></canvas><div data-ref="tip" role="tooltip" class="ls-tip" hidden></div></div>
        <p class="ls-small" data-ref="window"></p>
      </div><div class="ls-pair">
        <h3>학과 쌍 비교</h3>
        <label>행 학과<select data-ref="rowSelect"></select></label>
        <label>열 학과<select data-ref="colSelect"></select></label>
        <div class="ls-pair-result" aria-live="polite"><strong data-ref="similarity"></strong><span data-ref="pairText"></span></div>
        <p class="ls-small" data-ref="shared"></p>
        <div data-ref="sliders" class="ls-sliders" hidden>
          <label>행 시작점<input type="range" min="0" data-ref="rowStart"></label>
          <label>열 시작점<input type="range" min="0" data-ref="colStart"></label>
        </div>
      </div></div>
    </section>
    <section aria-label="해상도별 분할 안정성"><h2>해상도에 따른 군집 안정성</h2><p data-ref="stabilityHint" class="ls-desc"></p>
      <p data-ref="optimumNote" class="ls-optimum"></p>
      <svg data-ref="curve" class="ls-curve" role="img" aria-label="감마별 앙상블 불일치 Ω와 추정 표준오차"></svg>
      <details><summary>모든 해상도의 Ω와 표준오차</summary><div data-ref="curveTable" class="ls-table" role="region" aria-label="해상도별 전체 측정값" tabindex="0"></div></details>
    </section>
    <section aria-labelledby="community-branches"><h2 id="community-branches">안정적인 커뮤니티별 분기</h2>
      <p class="ls-desc" data-ref="flowHint"></p><div class="ls-flow-scroll" tabindex="0" role="region" aria-label="해상도별 군집 그림. 가로로 스크롤할 수 있습니다"><svg data-ref="flow" role="group" aria-label="인접한 두 해상도에서 같은 학과가 속한 군집을 잇는 흐름"></svg></div>
      <p data-ref="flowRead" class="ls-flow-read" aria-live="polite"></p>
      <details data-ref="flowDetails"><summary>해상도별 군집과 연결 학과 수</summary>
        <label class="ls-detail-filter">조회할 해상도<select data-ref="flowPair"></select></label>
        <div data-ref="flowTable" class="ls-table"></div><div class="ls-pages"><button type="button" data-ref="prev">이전</button><span data-ref="page"></span><button type="button" data-ref="next">다음</button></div>
      </details>
    </section>
    <section id="curriculum-comparison" aria-labelledby="ls-curriculum-heading">
      <h2 id="ls-curriculum-heading">교육과정 군집·단과대 소속과의 일치도</h2>
      <div data-ref="comparison"></div>
    </section>
  </div>`;
export function createLandscape(root) {
  root.classList.add("stemm-landscape");root.innerHTML=markup;
  const u=Object.fromEntries([...root.querySelectorAll("[data-ref]")].map(n=>[n.dataset.ref,n]));
  const fullscreenMaps = [[u.heat, "학과 유사도 행렬"], [u.flow, "학과 군집 흐름"]].map(([map, title]) => {
    const section = map.closest("section");
    const button = html("button", "전체화면");
    section.querySelector("h2").after(button);
    return enableMapFullscreen(section, button, title);
  });
  const members=createMemberPanel(u.flowRead);
  const scopeLabel=html("label","비교할 학과 범위");
  const scopeSelect=html("select");scopeSelect.setAttribute("aria-label","비교할 학과 범위");
  scopeSelect.append(new Option("STEMM · 자연과학·공학·의학보건","all"),new Option("STEM · 자연과학·공학","stem"));
  scopeLabel.append(scopeSelect);
  const filters=root.closest("main")?.querySelector(".atlas-filters");
  if(filters)filters.prepend(scopeLabel);else root.prepend(scopeLabel);
  scopeSelect.onchange=()=>root.dispatchEvent(new CustomEvent("landscapefilter",{detail:{scope:scopeSelect.value}}));
  const comparison=createCurriculumComparison(u.comparison,table);
  const counters=["atlas-campuses","atlas-total","atlas-axes"].map(id=>document.getElementById(id));
  ["비교 학과","연결 학과","고립 학과"].forEach((caption,i)=>{
    if(!counters[i])return;
    const group=counters[i].closest("dl>div");
    group.querySelector("dt").textContent=caption;group.querySelector("small").textContent="개";
  });
  const ctx=u.heat.getContext("2d");
  let frame,result,parts=[],part,axisNames=new Map(),matrix,terms=[],ordered=[],rows=[],cols=[];
  let row=0,col=0,top=0,left=0,viewRows=[],viewCols=[],geom,flowPairs=[],page=0;
  let drawId=0;
  const cancelDraw=()=>{cancelAnimationFrame(drawId);drawId=0;};
  const requestDraw=()=>{cancelDraw();drawId=requestAnimationFrame(draw);};
  const value=(a,b)=>matrix[a*frame.nodes.length+b];
  function refreshCoverage(){
    const isolates=part.membership.filter(x=>x<0).length;
    const source=result.fieldName|| (result.scope==="stem"?"자연과학·공학 계열":"STEMM 공시 학과 "+fmt.format(frame.registered)+"개");
    u.coverage.textContent=frame.year+"년 · "+source+" 중 연구축에 논문 10편 이상이 배정된 "+fmt.format(frame.nodes.length)+"개 학과를 비교합니다. 각 칸은 두 학과의 연구축별 편수 벡터 간 코사인 유사도입니다. 원래 분석망에서 이웃이 없는 "+fmt.format(isolates)+"개 학과도 포함합니다.";
  }
  function selector(select,ids,pick){
    const frag=document.createDocumentFragment();
    ids.forEach(id=>frag.append(new Option(label(frame.nodes[id]),String(id))));
    select.replaceChildren(frag);select.value=String(pick);select.disabled=!ids.length;
  }
  function seekVisible() {
    const limit=Number(u.limit.value);
    function start(idx,old,max){
      if(!limit||max<=limit)return 0;
      return Math.max(0,Math.min(max-limit,idx<old||idx>=old+limit?idx-Math.floor(limit/2):old));
    }
    top=start(rows.indexOf(row),top,rows.length);left=start(cols.indexOf(col),left,cols.length);
  }
  function filtersChart(reset=false) {
    const r=searchable(u.rowQuery.value),c=searchable(u.colQuery.value);
    rows=ordered.filter(i=>terms[i].includes(r));cols=ordered.filter(i=>terms[i].includes(c));
    if(!rows.includes(row))row=rows[0];
    if(!cols.includes(col))col=cols[0];
    if(reset){top=0;left=0;}
    selector(u.rowSelect,rows,row);selector(u.colSelect,cols,col);seekVisible();redrawHeat();
  }
  function redrawHeat(){
    const limit=Number(u.limit.value);
    viewRows=limit?rows.slice(top,top+limit):rows;
    viewCols=limit?cols.slice(left,left+limit):cols;
    for(const [input,offset,n] of [[u.rowStart,top,rows.length],[u.colStart,left,cols.length]]){
      input.max=String(Math.max(0,n-limit));input.value=String(offset);input.disabled=!limit||n<=limit;
    }
    u.sliders.hidden=!limit||limit>=Math.max(rows.length,cols.length);
    const displayed=(name,arr,start,v)=>name+" "+(arr.length?fmt.format(start+1)+"–"+fmt.format(start+v.length)+" / ":"")+fmt.format(arr.length)+"개";
    u.window.textContent=displayed("행",rows,top,viewRows)+" · "+displayed("열",cols,left,viewCols)+" · 같은 색 띠의 연속 구간은 같은 군집입니다.";
    u.csv.disabled=!rows.length||!cols.length;
    pairInfo();requestDraw();
  }
  function pairInfo(){
    if(row==null || col==null){u.similarity.textContent="—";u.pairText.textContent="조건에 맞는 학과 쌍이 없습니다.";u.shared.textContent="";return;}
    const a=frame.nodes[row],b=frame.nodes[col];
    u.similarity.textContent=dec(value(row,col));
    u.pairText.textContent=label(a)+" ↔ "+label(b);
    const bAxes=new Map(b.axes);
    const common=a.axes.filter(([k])=>bAxes.has(k)).sort(([x,xc],[y,yc])=>yc*bAxes.get(y)-xc*bAxes.get(x)||x-y);
    u.shared.textContent=common.length?"공유 연구축 "+fmt.format(common.length)+"개 · 두 학과의 편수 곱이 큰 순서로 "+common.slice(0,3).map(([k,v])=>(axisNames.get(k)||"연구축 "+k)+" ("+v+"편·"+bAxes.get(k)+"편)").join(", "):"두 학과에서 함께 관측된 연구축이 없습니다.";
  }
  function draw(){
    if(!frame||u.body.hidden)return;
    u.tip.hidden=true;
    const width=Math.max(2,u.heat.clientWidth),height=Math.max(2,u.heat.clientHeight),dpr=Math.min(2,window.devicePixelRatio||1);
    const side=9,x=side,y=side,w=width-side-1,h=height-side-1;
    geom={x,y,w,h};u.heat.width=Math.round(width*dpr);u.heat.height=Math.round(height*dpr);ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,width,height);
    if(!viewRows.length||!viewCols.length){ctx.fillStyle="#506078";ctx.font="14px sans-serif";ctx.textAlign="center";ctx.fillText("조건에 맞는 학과가 없습니다.",width/2,height/2);return;}
    const off=document.createElement("canvas");off.width=viewCols.length;off.height=viewRows.length;
    const oc=off.getContext("2d"),img=oc.createImageData(off.width,off.height),buf=img.data;
    let p=0;
    for(const a of viewRows)for(const b of viewCols){
      const rgb=ramp[Math.round(value(a,b)*255)];
      buf[p++]=rgb[0];buf[p++]=rgb[1];buf[p++]=rgb[2];buf[p++]=255;
    }
    oc.putImageData(img,0,0);
    ctx.imageSmoothingEnabled=false;ctx.drawImage(off,x,y,w,h);
    function strip(ids,horizontal){
      const step=(horizontal?w:h)/ids.length;
      let start=0;
      for(let i=1;i<=ids.length;i++){
        const g=part.groups.get(part.membership[ids[start]]);
        if(i<ids.length&&part.membership[ids[i]]===g.id)continue;
        ctx.fillStyle=g.color;
        if(horizontal)ctx.fillRect(x+start*step,0,(i-start)*step,5);
        else ctx.fillRect(0,y+start*step,5,(i-start)*step);
        start=i;
      }
    }
    strip(viewCols,true);strip(viewRows,false);
    const i=viewRows.indexOf(row),j=viewCols.indexOf(col);
    if(i>=0 && j>=0){
      const cw=w/viewCols.length,ch=h/viewRows.length;
      ctx.lineWidth=1.2;ctx.strokeStyle="#30436a";
      ctx.strokeRect(x+j*cw,y+i*ch,Math.max(cw,2.6),Math.max(ch,2.6));
    }
  }
  function hit(e){
    if(!geom||!viewRows.length||!viewCols.length)return null;
    const rect=u.heat.getBoundingClientRect(),x=e.clientX-rect.left,y=e.clientY-rect.top;
    const i=Math.floor((y-geom.y)/geom.h*viewRows.length),j=Math.floor((x-geom.x)/geom.w*viewCols.length);
    if(i<0||j<0||i>=viewRows.length||j>=viewCols.length)return null;
    return {a:viewRows[i],b:viewCols[j],x,y};
  }
  function selectPair(a,b){
    row=a;col=b;u.rowSelect.value=String(row);u.colSelect.value=String(col);
    seekVisible();redrawHeat();
  }
  u.heat.onpointermove=e=>{
    const pt=hit(e);
    if(!pt||e.pointerType==="touch"){u.tip.hidden=true;return;}
    u.tip.textContent=label(frame.nodes[pt.a])+" ↔ "+label(frame.nodes[pt.b])+" · "+dec(value(pt.a,pt.b));u.tip.hidden=false;
    const wrap=u.heat.parentElement;
    u.tip.style.left=Math.max(3,Math.min(wrap.clientWidth-u.tip.offsetWidth-4,pt.x+9))+"px";
    u.tip.style.top=Math.max(3,Math.min(wrap.clientHeight-u.tip.offsetHeight-4,pt.y+14))+"px";
  };
  u.heat.onpointerleave=()=>u.tip.hidden=true;
  u.heat.onclick=e=>{const p=hit(e);if(p)selectPair(p.a,p.b);};
  u.heat.onkeydown=e=>{
    const steps={ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1]};
    if(!steps[e.key]||!rows.length||!cols.length)return;
    e.preventDefault();const [di,dj]=steps[e.key];
    selectPair(rows[Math.max(0,Math.min(rows.length-1,rows.indexOf(row)+di))],cols[Math.max(0,Math.min(cols.length-1,cols.indexOf(col)+dj))]);
  };
  u.rowSelect.onchange=()=>selectPair(+u.rowSelect.value,col);
  u.colSelect.onchange=()=>selectPair(row,+u.colSelect.value);
  u.rowStart.oninput=()=>{top=+u.rowStart.value;redrawHeat();};u.colStart.oninput=()=>{left=+u.colStart.value;redrawHeat();};
  u.rowQuery.oninput=u.colQuery.oninput=()=>filtersChart(true);u.limit.onchange=()=>{seekVisible();redrawHeat();};
  function usePartition(i){
    part=parts[i];u.partition.value=String(i);
    ordered=part.order.flatMap(g=>g.ids.slice().sort((a,b)=>label(frame.nodes[a]).localeCompare(label(frame.nodes[b]),"ko")||a-b));
    refreshCoverage();filtersChart(true);
  }
  u.partition.onchange=()=>usePartition(+u.partition.value);
  u.csv.onclick=()=>{
    const quoted=s=>'"'+String(s).replaceAll('"','""')+'"';
    const header=["행 학과 / 열 학과",...cols.map(j=>label(frame.nodes[j])+" [#"+j+"]")].map(quoted).join(",");
    const lines=[header,...rows.map(i=>[quoted(label(frame.nodes[i])+" [#"+i+"]"),...cols.map(j=>value(i,j).toFixed(6))].join(","))];
    const blob=new Blob(["\uFEFF",lines.join("\r\n")],{type:"text/csv;charset=utf-8"}),url=URL.createObjectURL(blob),a=html("a");
    a.href=url;a.download=[result.scope||"stemm",frame.method,frame.sample,frame.year,"gamma-"+gammaText(part.gamma),"cosine"].join("_")+".csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);
  };
  const refBlock=html("label","군집 흐름에 표시할 해상도","ls-detail-filter");
  const refSelect=html("select");refBlock.append(refSelect);
  u.flowHint.before(refBlock);
  let stableParts=[],referenceParts=[],paperParts=[],optimalParts=[],flowParts=[],flowMode="";
  function stableAt(i){return stableParts.find(p=>p.index===i&&p.gamma>0);}
  function renderCurve() {
    const runs=result.nRuns || 100,shown=stableParts.filter(p=>p.gamma>0);
    const candidates=new Set(result.candidateIndices||shown.map(p=>p.index));
    const localMinima=new Set(result.rawMinima||candidates);
    const xs=result.gammas,ys=result.omega,errors=result.stderr||[],chart=u.curve;
    const gridGamma=g=>xs.length>100?Number(g).toFixed(2):gammaText(g);
    const step=xs.length>1?xs[1]-xs[0]:null;
    u.stabilityHint.textContent="γ "+gridGamma(xs[0])+"–"+gridGamma(xs.at(-1))+"을 "+(step?gridGamma(step)+" 간격의 ":"")+xs.length+"개 지점에서 살폈습니다. 양의 γ마다 "+runs+"회 반복해 분할 간 일치도를 비교했습니다. Ω가 낮을수록 반복 결과가 서로 비슷합니다. 세로선은 추정 표준오차, 빈 원은 내부 국소최소, 보라색 원은 안정 후보입니다. 내부 국소최소 "+localMinima.size+"개 중 표준오차와 재현 기준을 통과한 후보는 "+candidates.size+"개입니다."+(shown.length?" 안정 후보 흐름에는 인접 값과의 차이가 큰 후보 "+shown.length+"개를 표시합니다.":"");
    chart.replaceChildren();chart.setAttribute("viewBox","0 0 750 206");
    const lo=40,hi=731,t=18,b=164;
    const finite=ys.map((y,i)=>Number.isFinite(y)?i:-1).filter(i=>i>=0);
    if(!finite.length){chart.append(svg("text",{x:lo,y:96},"측정된 Ω 값이 없습니다."));u.curveTable.replaceChildren();return;}
    const ymin=Math.min(1,...finite.map(i=>ys[i]-(errors[i]||0))), ymax=Math.max(ymin+.05,...finite.map(i=>ys[i]+(errors[i]||0)))*1.01;
    const x=g=>lo+(g-xs[0])/(xs.at(-1)-xs[0]||1)*(hi-lo);
    const y=v=>b-(v-ymin)/(ymax-ymin)*(b-t);
    for(let j=0;j<4;j++){
      const v=ymin+(ymax-ymin)*j/3,pos=y(v);
      chart.append(svg("line",{x1:lo,x2:hi,y1:pos,y2:pos,stroke:"#e1e5ec"}),svg("text",{x:lo-6,y:pos+4,"text-anchor":"end"},v.toFixed(2)));
    }
    chart.append(svg("path",{d:finite.map((i,j)=>(j?"L":"M")+x(xs[i])+" "+y(ys[i])).join(" "),fill:"none",stroke:"#0F4C81","stroke-width":2}));
    const whiskers=finite.filter(i=>errors[i]>0).map(i=>"M "+x(xs[i])+" "+y(ys[i]-errors[i])+" V "+y(ys[i]+errors[i]));
    if(whiskers.length)chart.append(svg("path",{d:whiskers.join(" "),fill:"none",stroke:"#637396","stroke-width":xs.length>100?.7:1.4}));
    finite.forEach(i=>{
      const xx=x(xs[i]),v=ys[i],candidate=candidates.has(i),raw=localMinima.has(i);
      const tick=i===0||i===xs.length-1||Math.abs(xs[i]*2-Math.round(xs[i]*2))<.0001;
      if(xs.length<=100||candidate||raw||tick){
        const dot=svg("circle",{cx:xx,cy:y(v),r:candidate?5:raw?3.4:2.5,fill:candidate?"#5F4B8B":raw?"#fff":"#4058A5",stroke:raw?"#5F4B8B":"none","stroke-width":1.25});
        dot.append(svg("title",{},"γ "+gridGamma(xs[i])+" · Ω "+dec(v)+" · 표준오차 "+dec(errors[i])));chart.append(dot);
      }
      if(tick)chart.append(svg("text",{x:xx,y:b+21,"text-anchor":"middle",class:Number.isInteger(xs[i])?"ls-gamma-major":"ls-gamma-minor"},gridGamma(xs[i])));
    });
    chart.append(svg("text",{x:hi,y:201,"text-anchor":"end"},"해상도 γ"));
    const means=result.meanGroups||result.meanCommunities||result.meanK||[];
    const headers=["해상도 γ","Ω","표준오차",...(means.length?["평균 군집 수"]:[]),"구분"];
    u.curveTable.replaceChildren(table(headers,xs.map((g,i)=>[gridGamma(g),dec(ys[i]),dec(errors[i]),...(means.length?[dec(means[i])]:[]),g===0?"연결성분 기준":stableAt(i)?"안정 후보 · 흐름 표시":candidates.has(i)?"안정 후보":localMinima.has(i)?"내부 국소최소":"탐색 격자"])));
  }
  function flowTable(){
    if(!flowParts.length)return;
    const i=+u.flowPair.value||0,a=flowParts[i],b=flowParts[i+1];
    let rowsData,headers;
    if(b){
      headers=["출발 군집 · γ "+gammaText(a.gamma),"도착 군집 · γ "+gammaText(b.gamma),"공통 학과 수"];
      rowsData=[...flowPairs[i]].sort((p,q)=>q.n-p.n||p.from-q.from||p.to-q.to).map(e=>[groupName(a,e.from),groupName(b,e.to),fmt.format(e.n)]);
    }else{
      headers=["군집 · γ "+gammaText(a.gamma),"학과 수"];
      rowsData=a.order.map(g=>[groupName(a,g.id),fmt.format(g.ids.length)]);
    }
    const last=Math.max(0,Math.ceil(rowsData.length/20)-1);page=Math.max(0,Math.min(page,last));
    u.flowTable.replaceChildren(table(headers,rowsData.slice(page*20,(page+1)*20)));
    u.page.textContent=(page+1)+" / "+(last+1);u.prev.disabled=page===0;u.next.disabled=page===last;
  }
  u.prev.onclick=()=>{page--;flowTable();};u.next.onclick=()=>{page++;flowTable();};
  u.flowPair.onchange=()=>{page=0;flowTable();};
  function partitions(records,nodes,keepOrder=false){
    const scope=result.scope+"/"+[frame.method,frame.sample,frame.year].join("-");
    return preparePartitions(records,nodes,scope,keepOrder);
  }
  function renderFlow(){
    members.hide();
    const mode=refSelect.value;
    const source=mode==="optimum"?optimalParts:mode==="paper"?paperParts:mode==="reference"?referenceParts:stableParts;
    const originLabel=result.fieldName?"선택 계열 전체":result.scope==="stem"?"이공계열 전체":"이공의약계열 전체";
    const origin=partitions([{gamma:0,displayOrigin:true,originLabel,membership:Array(frame.nodes.length).fill(0)}],frame.nodes)[0];
    flowParts=[origin,...source.filter(p=>p.gamma>0)];
    const actual=stableParts.find(p=>p.gamma===0);
    const positive=flowParts.slice(1);
    const orderedComparison=positive.length>1&&positive[1].gamma<positive[0].gamma;
    const sequence=mode==="optimum"?("전체 학과에서 γ = 1 기준 분할을 거쳐 연도별 안정점으로 이어집니다. "+(orderedComparison?"선택 γ가 1보다 작아 두 분할을 기준·선택 순서로 표시했습니다. ":"")):
      mode==="paper"?"교육과정 논문 그림 3의 γ를 이 연구망에 적용했습니다. ":mode==="reference"?"공통 해상도로 연도별 분할을 비교합니다. ":"양의 γ에서 재현 기준을 통과한 안정 후보를 표시합니다. ";
    u.flowHint.textContent=(mode==="optimum"&&positive.length===1?"전체 학과와 γ = 1 기준 분할을 비교합니다. ":sequence)+
      "왼쪽 γ = 0은 고립 학과를 포함한 표본 전체의 출발점입니다. "+
      (actual?"위 안정성 곡선의 γ = 0은 연결성분 기준입니다 (연결성분 "+actual.order.filter(g=>g.id>=0).length+"개, 고립 학과 "+(actual.groups.get(-1)?.ids.length||0)+"개, Ω "+dec(actual.omega)+"). ":"")+
      "띠의 두께는 공통 학과 수입니다. 양의 γ의 회색 블록은 고립 학과입니다. 블록에 마우스를 올리면 명단이 열리고 클릭·탭 또는 Enter를 누르면 고정됩니다.";
    u.flowRead.textContent="";
    const series=flowParts,chart=u.flow;chart.replaceChildren();u.flowPair.replaceChildren();
    if(!series.length){chart.setAttribute("height","0");u.flowDetails.hidden=true;return;}
    u.flowDetails.hidden=false;
    flowPairs=series.slice(0,-1).map((a,i)=>transitions(a,series[i+1]));
    series.forEach((p,i)=>option(u.flowPair,i,"γ "+gammaText(p.gamma)+(series[i+1]?" → "+gammaText(series[i+1].gamma):" 군집 목록")));
    page=0;flowTable();
    const n=frame.nodes.length,width=Math.max(600,(series.length-1)*270+240),head=45,foot=16;
    const gap=3,minSlot=24,unit=Math.max(.7,Math.min(4,500/Math.max(n,1)));
    const slot=g=>Math.max(minSlot,g.ids.length*unit);
    const height=Math.ceil(head+Math.max(...series.map(p=>p.order.reduce((sum,g)=>sum+slot(g)+gap,0)))+foot);
    chart.setAttribute("width",width);chart.setAttribute("height",height);chart.setAttribute("viewBox",`0 0 ${width} ${height}`);
    const bar=9,margin=12,tail=205;
    const x=i=>margin+i*(width-margin-tail)/(Math.max(1,series.length-1));
    const maps=series.map(p=>{
      let top=head;
      return new Map(p.order.map(g=>{
        const entry=[g.id,top+(slot(g)-g.ids.length*unit)/2];top+=slot(g)+gap;return entry;
      }));
    });
    const links=svg("g"),bars=svg("g"),labels=svg("g");chart.append(links,bars,labels);
    function inspect(shape,text,opacity) {
      shape.append(svg("title",{},text));
      const activate=()=>{shape.setAttribute("opacity","1");u.flowRead.textContent=text;};
      shape.addEventListener("pointerenter",activate);
      shape.addEventListener("pointerleave",()=>shape.setAttribute("opacity",opacity));
      shape.addEventListener("click",activate);
    }
    series.forEach((p,i)=>{
      if(i<flowPairs.length){
        const q=series[i+1],leftY=new Map(maps[i]),rightY=new Map(maps[i+1]);
        for(const e of flowPairs[i]){
          const from=leftY.get(e.from),to=rightY.get(e.to),h=e.n*unit,x0=x(i)+bar,x1=x(i+1),mid=(x0+x1)/2;
          const path=svg("path",{d:`M ${x0} ${from} C ${mid} ${from} ${mid} ${to} ${x1} ${to} V ${to+h} C ${mid} ${to+h} ${mid} ${from+h} ${x0} ${from+h} Z`,fill:p.groups.get(e.from).color,opacity:.37,class:"ls-ribbon","data-column":i,"data-from":e.from,"data-to":e.to,"data-count":e.n});
          inspect(path,"γ "+gammaText(p.gamma)+" "+groupName(p,e.from)+" → γ "+gammaText(q.gamma)+" "+groupName(q,e.to)+" · "+fmt.format(e.n)+"개 학과",.37);
          links.append(path);leftY.set(e.from,from+h);rightY.set(e.to,to+h);
        }
      }
      labels.append(svg("text",{x:x(i),y:16,class:"ls-col-title"},"γ "+gammaText(p.gamma)));
      labels.append(svg("text",{x:x(i),y:33,class:"ls-col-sub"},p.displayOrigin?"전체 학과":p.order.filter(g=>g.id>=0).length+"개 군집"));
      for(const g of p.order){
        const top=maps[i].get(g.id),h=g.ids.length*unit;
        const name="γ "+gammaText(p.gamma)+" · "+groupName(p,g.id)+(p.gamma>0&&g.id>=0?" · "+g.ids.length+"개 학과":"");
        const target=svg("g",{role:"button",tabindex:0,"aria-label":name+" · 학과 명단",class:"ls-flow-group","data-column":i,"data-gamma":p.gamma,"data-group":g.id,"data-count":g.ids.length});
        const hit=svg("rect",{x:x(i)-5,y:top-(slot(g)-h)/2,width:145,height:slot(g),class:"ls-group-hit"});
        target.append(hit,svg("rect",{x:x(i),y:top,width:bar,height:h,fill:g.color,class:"ls-bar"}));
        members.bind(target,p,g,frame.nodes);bars.append(target);
        const caption=p.gamma===0?g.short+" ("+g.ids.length+")":g.short.length>18?g.short.slice(0,17)+"…":g.short;
        const twoLines=g.sub && h>=32;
        labels.append(svg("text",{x:x(i)+bar+4,y:top+h/2+(twoLines?-3:4),class:"ls-flow-label"},caption));
        if(twoLines)labels.append(svg("text",{x:x(i)+bar+4,y:top+h/2+10,class:"ls-flow-label"},g.sub));
      }
    });
    if(series.length===1)u.flowRead.textContent="이 조건에서 표시할 양의 γ가 없어 전체 학과만 표시합니다.";
  }
  refSelect.onchange=()=>{flowMode=refSelect.value;renderFlow();};
  const ro=new ResizeObserver(requestDraw);ro.observe(u.heat);
  function message(msg){members.hide();cancelDraw();u.body.hidden=true;u.status.hidden=false;u.status.textContent=msg;}
  function update(payload){
    frame=payload.frame;result=payload.result;
    const originalNodes=frame.nodes;
    if(Array.isArray(result.sourceNodes)){
      const source=result.sourceNodes;
      if(new Set(source).size!==source.length || source.some(i=>!Number.isInteger(i)||!originalNodes[i]||originalNodes[i].id!==i)){
        message("학과 원자료와 분석 범위의 행 번호가 일치하지 않습니다.");return;
      }
      frame={...frame,nodes:source.map((i,id)=>({...originalNodes[i],id}))};
    }
    if(!Array.isArray(frame?.nodes)||!frame.nodes.length){message("이 조건에서 유사도를 비교할 학과가 없습니다.");return;}
    if(!result?.stable?.length||!Array.isArray(result.gammas)||result.gammas.length!==result.omega?.length||
      [...result.stable,...(result.reference||[]),...(result.paperReference||[]),...(result.optimal?[result.optimal]:[])].some(p=>p.membership?.length!==frame.nodes.length)){
      message("학과 목록과 해상도별 집계를 연결할 수 없습니다.");return;
    }
    if(payload.nodeFilter){
      const kept=frame.nodes.flatMap((n,i)=>payload.nodeFilter(n)?[i]:[]);
      if(!kept.length){
        counters.forEach(el=>{if(el)el.textContent="0";});
        message("선택 계열에서 유사도를 비교할 학과가 없습니다.");return;
      }
      const subset=p=>({...p,membership:kept.map(i=>p.membership[i])});
      const stable=result.stable.map(subset),isolates=stable[0].membership.filter(v=>v<0).length;
      result={...result,stable,reference:(result.reference||[]).map(subset),paperReference:(result.paperReference||[]).map(subset),
        optimal:result.optimal?subset(result.optimal):null,isolates,connectedNodes:kept.length-isolates,fieldName:payload.fieldName};
      frame={...frame,nodes:kept.map((i,id)=>({...frame.nodes[i],id}))};
    }
    const original=frame.nodes;
    if(original.some((n,i)=>n.id!==i)){message("학과 행 번호가 연속적이지 않아 행렬을 연결할 수 없습니다.");return;}
    terms=original.map(n=>searchable([n.school,n.dept,n.schoolEn,n.deptEn,n.branch,n.field,n.schoolCode].filter(Boolean).join(" ")));
    const axes=payload.manifest?.models?.[frame.method+"-"+frame.sample]?.axes||[];
    axisNames=new Map(axes.map(a=>[a.id,a.label]));
    matrix=buildMatrix(original);
    stableParts=partitions(result.stable,original);
    referenceParts=partitions(result.reference||[],original);
    paperParts=partitions(result.paperReference||[],original);
    const byGamma=new Map([...paperParts,...referenceParts,...stableParts].map(p=>[p.gamma,p]));
    const candidates=(result.candidateIndices||[]).filter(i=>result.gammas[i]>0&&Number.isFinite(result.omega[i]))
      .sort((i,j)=>result.omega[i]-result.omega[j]||result.gammas[i]-result.gammas[j]);
    const baseline=result.reference?.find(p=>p.gamma===1);
    const i=candidates[0],targetGamma=i===undefined?null:result.gammas[i];
    const optimalRecord=result.optimal?.gamma===targetGamma?result.optimal:byGamma.get(targetGamma);
    optimalParts=partitions([baseline,...(optimalRecord&&targetGamma!==1?[optimalRecord]:[])].filter(Boolean),original,true);
    if(optimalRecord)byGamma.set(targetGamma,optimalParts.at(-1));
    const fold=p=>p.groups.size-(p.groups.has(-1)?1:0);
    const baselineText=baseline?"기준 γ = 1.0은 "+fold(optimalParts[0])+"개 군집, Ω "+dec(baseline.omega)+"입니다. ":"";
    u.optimumNote.textContent=frame.year+"년 학과망 · "+baselineText+(targetGamma!==null?
      "양의 내부 안정 후보 "+candidates.length+"개 중 Ω가 가장 낮은 γ = "+gammaText(targetGamma)+
      "를 선택했습니다 (Ω "+dec(result.omega[i])+(optimalRecord?", "+fold(optimalParts.at(-1))+"개 군집":"")+"). "+
      (candidates.length>1?"다른 후보 γ는 "+candidates.slice(1).map(j=>gammaText(result.gammas[j])).join(", ")+"입니다. ":"")+
      "Ω가 같으면 더 낮은 γ를 사용합니다.":"재현 기준을 충족하는 내부 안정 후보가 없어 γ = 1.0을 기준으로 표시합니다.");
    if(result.fieldName)u.optimumNote.textContent+=" 해상도와 안정성은 전체 분석망에서 추정했습니다. 히트맵과 분기에는 선택 계열의 학과만 표시합니다.";
    parts=[...byGamma.values()].sort((a,b)=>a.gamma-b.gamma);
    const stableInside=stableParts.filter(p=>p.gamma>0&&p.order.filter(g=>g.id>=0).length>1);
    const best=stableInside.slice().sort((a,b)=>a.omega-b.omega||a.gamma-b.gamma)[0];
    const defaultPart=byGamma.get(targetGamma)||referenceParts.find(p=>Math.abs(p.gamma-1)<.001)||best||parts[0];
    u.partition.replaceChildren();parts.forEach((p,i)=>option(u.partition,i,"γ "+gammaText(p.gamma)+(p.gamma===0?" · 연결성분":p.gamma===targetGamma?" · 연도별 안정점":stableParts.some(s=>s.gamma===p.gamma)?" · 안정 후보":paperParts.some(s=>s.gamma===p.gamma)?" · 논문 그림 3":" · 공통 해상도")));
    refSelect.replaceChildren();option(refSelect,"stable","안정 후보");if(referenceParts.length)option(refSelect,"reference","공통 해상도");
    if(paperParts.length)option(refSelect,"paper","논문 그림 3 · 0, 0.56, 1.12, 1.77");
    if(optimalParts.length)option(refSelect,"optimum","기준 γ = 1과 연도별 안정점");
    refSelect.value=[...refSelect.options].some(o=>o.value===flowMode)?flowMode:optimalParts.length?"optimum":stableParts.some(p=>p.gamma>0)||!referenceParts.length?"stable":"reference";
    u.status.hidden=true;u.body.hidden=false;
    row=undefined;col=undefined;top=0;left=0;usePartition(parts.findIndex(p=>p.gamma===defaultPart.gamma));
    renderCurve();renderFlow();
    [frame.nodes.length,result.connectedNodes,result.isolates].forEach((v,i)=>{if(counters[i])counters[i].textContent=fmt.format(v);});
    const period=root.closest("main")?.querySelector(".atlas-period");
    if(period)period.textContent=(result.scope==="stem"?"전국 STEM 학과":"전국 STEMM 학과")+" · "+frame.year+"년";
    u.comparison.closest("section").hidden=Boolean(result.fieldName);
    if(!result.fieldName)comparison.show(frame,result.scope);
  }
  return {update,setLoading(scope){scopeSelect.value=scope==="stem"?"stem":"all";comparison.stop();counters.forEach(el=>{if(el)el.textContent="…";});message("연도별 유사도와 분할 결과를 불러오는 중입니다.");},setError(text){message(text||"자료를 불러오지 못했습니다.");},destroy(){fullscreenMaps.forEach(release => release());members.destroy();cancelDraw();comparison.stop();scopeLabel.remove();ro.disconnect();root.replaceChildren();}};
}
