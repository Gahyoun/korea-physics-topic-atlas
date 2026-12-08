import {enableMapFullscreen} from "./stemm-fullscreen.js";
import {clusterColor,colorSwatch} from "./stemm-palette.js";
import networkColors from "./stemm-data/cluster-colors/network.js";
import {departmentKey, springLayout} from "./stemm-springs.js";
// The coordinates arrange each year's observed communities. Edge weights and
// memberships always come from that year's projected department network.
const MIN_ZOOM = 0.7;
const MAX_ZOOM = 14;
const TABLE_PAGE = 20;
const STRONG_COSINE = .7;
const EDGE_STYLES = [["#90a3ba22",.55],["#91a6b85f",.65],["#8499b983",.85],["#284674c9",1.8]];
const fmt = new Intl.NumberFormat("ko-KR");
const decimal = new Intl.NumberFormat("ko-KR",{maximumFractionDigits:2});
const valid = n => typeof n==="number" && Number.isFinite(n) && n>=0;
let sequence = 0;

const element = (tag, className, text) => {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
};
const clamp = (n, low, high) => Math.max(low, Math.min(high, n));
const norm = value => String(value ?? "").normalize("NFKC").toLocaleLowerCase("ko").replace(/[\s·.,_–—-]+/gu, "");

const hex = (ctx, x, y, r) => {
  ctx.beginPath();
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI) / 3;
    const px = x + r * Math.cos(a), py = y + r * Math.sin(a);
    if (!i) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }
  ctx.closePath();
};

function localPositions(members, adjacency) {
  const order = [...members].sort((a, b) => adjacency[b.id].length - adjacency[a.id].length || a.id - b.id);
  const needed = Math.ceil(Math.sqrt(members.length)) + 1;
  const slots = [];
  for (let q = -needed; q <= needed; q++) {
    for (let r = -needed; r <= needed; r++) {
      const x = 14 * (q + r / 2), y = 12.124 * r;
      slots.push({x,y,d:x*x+y*y});
    }
  }
  slots.sort((a,b) => a.d-b.d || a.x-b.x || a.y-b.y);
  slots.length = members.length;
  const local = new Map();
  for (const node of order) {
    const neighbors = adjacency[node.id].filter(e => local.has(e.id));
    let best = 0, bestScore = Infinity;
    for (let i = 0; i < slots.length; i++) {
      const s = slots[i];
      let cost = 0.14 * s.d;
      for (const e of neighbors) {
        const a = local.get(e.id);
        cost += e.weight * ((a.x - s.x) ** 2 + (a.y - s.y) ** 2);
      }
      if (cost < bestScore) { bestScore = cost; best = i; }
    }
    local.set(node.id, slots.splice(best, 1)[0]);
  }
  return local;
}

function prepare(frame) {
  const nodes = frame.nodes.map(n => ({
    ...n, search: norm([n.school,n.dept,n.schoolEn,n.deptEn,n.branch,n.schoolCode,n.formerNames].filter(Boolean).join(" ")),
    title: n.school + " – " + n.dept + (n.schoolOrigin?" (경과공시 "+n.schoolCode+")":""),
  }));
  const adjacency = Array.from({length:nodes.length}, () => []);
  for (const [a,b,weight] of frame.edges) {
    adjacency[a].push({id:b,weight}); adjacency[b].push({id:a,weight});
  }
  for (const edges of adjacency) edges.sort((a,b) => b.weight-a.weight || a.id-b.id);
  const membership = new Map();
  for (const n of nodes) {
    if (!membership.has(n.community)) membership.set(n.community, []);
    membership.get(n.community).push(n);
  }
  const groups = frame.communities.map(c => ({
    ...c, members:membership.get(c.id) ?? [], label:c.labels.join(" · "),
  })).filter(g => g.members.length).sort((a,b) => b.members.length-a.members.length || a.id-b.id);

  // Place compact, disjoint groups close to the groups with which they share edges.
  // The mildly oblong footprint makes the overview fit a landscape canvas.
  const placed = [];
  const byId = new Map();
  for (const group of groups) {
    const local = localPositions(group.members, adjacency);
    group.radius = 11 + Math.max(...[...local.values()].map(p => Math.hypot(p.x,p.y)));
    const pulls = new Map();
    for (const node of group.members) {
      for (const e of adjacency[node.id]) {
        const other = byId.get(nodes[e.id].community);
        if (other) pulls.set(other,(pulls.get(other) ?? 0) + e.weight);
      }
    }
    let best = {x:0,y:0}, bestScore = Infinity;
    const totalPull = [...pulls.values()].reduce((a,b) => a+b,0);
    for (const anchor of placed) {
      const step = anchor.radius + group.radius + 12;
      for (let i = 0; i < 24; i++) {
        const angle = i*Math.PI/12;
        const x = anchor.x+Math.cos(angle)*step, y = anchor.y+Math.sin(angle)*step;
        if (placed.some(p => Math.hypot(p.x-x,p.y-y) < p.radius+group.radius+10)) continue;
        let score = (x/1.58)**2+y**2;
        if (totalPull) for (const [p,w] of pulls) {
          score += .29*w/totalPull*((x-p.x)**2+(y-p.y)**2);
        }
        if (score < bestScore) {bestScore=score; best={x,y};}
      }
    }
    group.x = best.x; group.y = best.y;
    for (const [id,s] of local) {
      nodes[id].x=group.x+s.x; nodes[id].y=group.y+s.y;
    }
    placed.push(group); byId.set(group.id,group);
  }
  const lone = membership.get(0) ?? [];
  if (lone.length) {
    const left = groups.length ? Math.min(...groups.map(g => g.x-g.radius)) : 0;
    const right = groups.length ? Math.max(...groups.map(g => g.x+g.radius)) : Math.sqrt(lone.length)*16;
    const bottom = groups.length ? Math.max(...groups.map(g => g.y+g.radius))+33 : 0;
    const cols = Math.max(1,Math.floor((right-left)/13));
    lone.forEach((n,i) => {n.x=left+i%cols*13; n.y=bottom+Math.floor(i/cols)*12;});
  }
  return {nodes,groups,adjacency,edges:frame.edges,lone,frame,colors:networkColors[[frame.method,frame.sample,frame.year].join("-")]};
}

/** Mount one independently controlled annual network.
 * setFrame(frame,{year,methodLabel,sampleLabel}), setQuery(text), setSchool(code).
 * All data inserted into the DOM goes through textContent.
 */
export function createStemmNetwork(host) {
  const uid = "stemm-net-" + ++sequence;
  host.classList.add("sg-network");
  host.innerHTML = `
    <div class="sg-bar">
      <div class="sg-meta" aria-live="polite"></div>
      <div class="sg-tools" role="group" aria-label="네트워크 보기 조절">
        <button type="button" data-act="out" aria-label="네트워크 축소" title="축소">−</button>
        <output class="sg-zoom" aria-label="확대율">100%</output>
        <button type="button" data-act="in" aria-label="네트워크 확대" title="확대">+</button>
        <button type="button" data-act="reset">전체 맞춤</button>
        <button type="button" data-act="full">전체화면</button>
      </div>
    </div>
    <div class="sg-measure">
      <fieldset class="sg-metric-options"><legend>육각형 면적</legend>
        <label><input type="radio" value="linked" checked>전체 논문 수</label>
        <label><input type="radio" value="perAuthor">활동 저자 1인당 논문 수</label>
      </fieldset>
      <span class="sg-size-legend"></span>
      <fieldset class="sg-metric-options sg-layers"><legend>표시 레이어</legend>
        <label><input type="checkbox" data-layer="edges" checked>연결선</label>
        <label><input type="checkbox" data-layer="groups" checked>커뮤니티</label>
        <label><input type="checkbox" data-layer="labels" checked>이름</label>
      </fieldset>
      <button type="button" class="sg-close sg-shake">배치 흔들기</button>
    </div>
    <div class="sg-plot">
      <canvas tabindex="0" role="img" aria-label="연도별 학과 연구 유사도 네트워크"></canvas>
      <div class="sg-message" role="status" hidden></div>
      <div class="sg-tip" role="tooltip" hidden></div>
    </div>
    <section class="sg-under" aria-labelledby="${uid}-legend-title">
      <h3 id="${uid}-legend-title">연결선 읽는 법</h3>
      <ul class="sg-scale" aria-label="네트워크 기호">
        <li><i class="sg-hex-key" aria-hidden="true"></i>학과·단과대학</li>
        <li><i class="sg-edge-key" style="--line:${EDGE_STYLES[1][0]}" aria-hidden="true"></i>코사인 ${STRONG_COSINE} 미만</li>
        <li><i class="sg-edge-key sg-strong-line" style="--line:${EDGE_STYLES[2][0]}" aria-hidden="true"></i>코사인 ${STRONG_COSINE} 이상</li>
        <li><i class="sg-edge-key sg-focus-line" style="--line:${EDGE_STYLES[3][0]}" aria-hidden="true"></i>선택한 학과의 연결</li>
      </ul>
      <p id="${uid}-edge-meaning">선 하나는 그해 연구축별 논문 편수의 구성이 비슷해 서로를 전국 상위 10개 이웃으로 고른 두 학과·단과대학을 연결합니다.</p>
      <p>육각형의 색은 학과가 속한 커뮤니티를 나타냅니다. 일반선은 코사인 ${STRONG_COSINE} 이상에서 더 진합니다. 학과를 가리키거나 선택하면 직접 연결된 선이 강조되고, 선택하면 가까운 이웃의 코사인 값을 볼 수 있습니다.</p>
      <details><summary>계산 기준과 필터 적용 방식</summary>
        <p>선택한 연도·연구축 모형·학술대회 조건에서 연구축에 배정된 고유 논문이 10편 이상인 단위를 비교합니다. 자기 자신을 빼고 연구축별 편수 벡터의 코사인이 양수인 상대를 큰 값부터 고릅니다. 10위와 동점인 상대를 모두 포함하고, 양쪽이 서로를 고른 쌍에 방향 없는 선 하나를 그립니다.</p>
        <p>학교를 검색하거나 의대·계열을 골라도 전국 이웃 순위를 유지합니다. 선은 연구 주제 구성의 유사도를 나타내며, 공동저술 여부나 두 학과 사이의 직접 인용은 별도의 서지 지표입니다. <a href="methods/#network">자료와 방법의 네트워크 계산식</a></p>
      </details>
      <span class="sg-help">노드를 끌었다 놓으면 이웃 학과가 함께 움직입니다. 빈 곳을 끌어 이동하고, 확대해 학과 이름을 확인하세요.</span>
    </section>
    <div class="sg-selection" aria-live="polite" hidden></div>
    <details class="sg-list"><summary>학과·커뮤니티 목록</summary>
      <div class="sg-list-body"></div>
    </details>`;
  const find = query => host.querySelector(query);
  const releaseFullscreen = enableMapFullscreen(host.closest("main") || host, find('[data-act="full"]'), "유사 연구 네트워크");
  const meta=find(".sg-meta"), plot=find(".sg-plot"), canvas=find("canvas"), ctx=canvas.getContext("2d");
  const tip=find(".sg-tip"), notice=find(".sg-message"), zoomRead=find(".sg-zoom"), detail=find(".sg-selection");
  const sizeLegend=find(".sg-size-legend");
  const metricButtons=[...host.querySelectorAll('.sg-metric-options input[type="radio"]')];
  const layers={edges:true,groups:true,labels:true};
  let springs=null, pinnedKey=null, pinnedTitle="";
  metricButtons.forEach(r=>r.name=uid+"-size");
  const listing=find(".sg-list"), listBody=find(".sg-list-body"), help=find(".sg-help");
  help.id=uid+"-help";
  canvas.setAttribute("aria-describedby",uid+"-edge-meaning "+help.id);
  let metric="linked", sizeMax={linked:931,perAuthor:null}, aspectX=1, aspectY=1;
  let graph=null, options={}, query="", school="", zoom=1, tx=0, ty=0, scale=1, width=0,height=0;
  let selected=null, hovered=null, page=0, groupFilter=null, matches=new Set(), redraw=0;
  let labelBoxes=[], hitGroups=[], listType="nodes", currentTip="", drag=null, pinch=null;
  const pointers = new Map();
  const fonts = () => getComputedStyle(host).fontFamily;
  let fontFamily=fonts();
  const fmtN = n => fmt.format(n);
  const contains = (b,x,y) => x>=b.x&&x<=b.x+b.w&&y>=b.y&&y<=b.y+b.h;
  const intersects = (a,b) => a.x<b.x+b.w && b.x<a.x+a.w && a.y<b.y+b.h && b.y<a.y+a.h;
  const screen = n => ({x:n.x*aspectX*scale*zoom+tx,y:n.y*aspectY*scale*zoom+ty});
  // Radius does not depend on the extent of a year's graph. At the same zoom,
  // a paper contributes the same filled area in every layer.
  const baseRadius = value => 8*Math.sqrt(value/sizeMax[metric]);
  const radiusFor = n => valid(n[metric]) && sizeMax[metric]>0 ? baseRadius(n[metric])*zoom : 2.4*zoom;
  function renderSizeLegend() {
    const per=metric==="perAuthor";
    sizeLegend.replaceChildren();
    const max=sizeMax[metric];
    if (!(max>0)) {
      sizeLegend.append(element("span","","점선은 1인당 편수를 산출할 수 없는 학과입니다."));
      return;
    }
    const ref=per ? Math.max(.25,Math.round(max/4*4)/4) : Math.max(1,Math.round(max/4/10)*10);
    const glyph=document.createElementNS("http://www.w3.org/2000/svg","svg");
    glyph.setAttribute("width","19");glyph.setAttribute("height","19");glyph.setAttribute("viewBox","0 0 19 19");glyph.setAttribute("aria-hidden","true");
    const poly=document.createElementNS(glyph.namespaceURI,"polygon");
    const r=baseRadius(ref);
    const pts=Array.from({length:6},(_,i)=>[9.5+r*Math.cos(i*Math.PI/3),9.5+r*Math.sin(i*Math.PI/3)].join(","));
    poly.setAttribute("points",pts.join(" "));poly.setAttribute("fill","#6079a8");glyph.append(poly);
    sizeLegend.append(glyph,document.createTextNode((per?decimal.format(ref)+"편/인":fmt.format(ref)+"편")+" · 100% 기준"));
    if(per)sizeLegend.append(element("span","sg-missing-key","식별 표본 편수 ÷ 그 표본의 출판 연구자 수 · 점선 = 산출 불가"));
  }
  const filtering = () => Boolean(query.trim()||school||groupFilter!==null);
  const eligible = n => matches.has(n.id);
  const show = () => {
    if (!redraw) redraw=requestAnimationFrame(() => { redraw=0; paint(); });
  };
  function updateMeta() {
    if (!graph) return;
    const total=graph.nodes.length;
    const groupCount=graph.groups.length;
    meta.textContent=(options.year||graph.frame.year)+"년 · 소속 단위 "+fmtN(total)+"개 · 커뮤니티 "+fmtN(groupCount)+"개"+
      (filtering() ? " · 검색 결과 "+fmtN(matches.size)+"개" : "");
    canvas.setAttribute("aria-label",meta.textContent+" 유사도 네트워크. 학과와 이웃은 아래 목록에서도 확인할 수 있습니다.");
    if (!total || filtering()&&!matches.size) {
      notice.textContent=total ? "조건에 맞는 학과가 없습니다." : "이 조건에서 네트워크에 포함된 학과가 없습니다.";
      notice.hidden=false;
    } else notice.hidden=true;
  }
  function updateMatches() {
    const words=query.trim().split(/\s+/).map(norm).filter(Boolean);
    matches=new Set(graph?.nodes.filter(n =>
      (!school||n.schoolCode===school||n.school===school) &&
      (groupFilter===null||n.community===groupFilter) && words.every(w => n.search.includes(w))
    ).map(n => n.id) ?? []);
    page=0;
    if (selected!==null&&!matches.has(selected)) selectNode(null);
    hideTip(); updateMeta(); updateBadge(); renderList(); show();
  }
  function fit(nodes,reset=false) {
    if (!graph || !width || !height || !nodes.length) {zoom=1;tx=width/2;ty=height/2;show();return;}
    let x0=Infinity,y0=Infinity,x1=-Infinity,y1=-Infinity;
    for (const n of nodes) {x0=Math.min(x0,n.x);x1=Math.max(x1,n.x);y0=Math.min(y0,n.y);y1=Math.max(y1,n.y);}
    const pad=width<480 ? 24 : 34;
    if(reset) {
      const ratio=(width-2*pad)/(height-2*pad)/(Math.max(25,x1-x0)/Math.max(25,y1-y0));
      aspectX=clamp(ratio,1,1.48);aspectY=clamp(1/ratio,1,1.3);
    }
    x0*=aspectX;x1*=aspectX;y0*=aspectY;y1*=aspectY;
    const fitted=Math.min((width-2*pad)/Math.max(25,x1-x0),(height-2*pad)/Math.max(25,y1-y0));
    if (reset) {scale=fitted;zoom=1;}
    else zoom=clamp(fitted/scale,MIN_ZOOM,MAX_ZOOM);
    tx=width/2-scale*zoom*(x0+x1)/2; ty=height/2-scale*zoom*(y0+y1)/2;
    show();
  }
  function changeZoom(target,x=width/2,y=height/2) {
    const next=clamp(target,MIN_ZOOM,MAX_ZOOM), ratio=next/zoom;
    tx=x-(x-tx)*ratio;ty=y-(y-ty)*ratio;zoom=next; hideTip();show();
  }
  function resize() {
    const rect=plot.getBoundingClientRect();
    const w=Math.round(rect.width), h=Math.round(rect.height);
    if (!w||!h) return;
    const ratio=Math.min(window.devicePixelRatio||1,2);
    const oldW=width,oldH=height;
    width=w;height=h; canvas.width=Math.round(width*ratio); canvas.height=Math.round(height*ratio);
    ctx?.setTransform(ratio,0,0,ratio,0,0);
    if (graph && (zoom===1||!oldW)) fit(graph.nodes,true);
    else {tx+=(w-oldW)/2;ty+=(h-oldH)/2;}
    show();
  }
  const color = id => clusterColor(graph.colors,id);
  function groupName(g) {
    if (g.id===0) return "상호 이웃 없음";
    return g.labels.length<2 ? g.labels[0] : g.labels[0]+" 외 "+(g.labels.length-1)+"개 공동";
  }
  function hideTip() {
    hovered=null;tip.hidden=true;currentTip="";
  }
  function tooltip(content,key,x,y) {
    if (currentTip!==key) {
      tip.replaceChildren(...content); currentTip=key;
    }
    tip.hidden=false;
    const w=tip.offsetWidth,h=tip.offsetHeight;
    const px=x+w+18<width ? x+15 : x-w-12;
    const py=y+h+19<height ? y+13 : y-h-12;
    tip.style.left=clamp(px,5,Math.max(5,width-w-5))+"px";
    tip.style.top=clamp(py,5,Math.max(5,height-h-5))+"px";
  }
  function info(n) {
    const title=element("strong","sg-node-name",n.title);
    const english=element("span","sg-node-en");
    english.lang="en";
    if (n.schoolEn || n.deptEn) {
      const schoolName=element("span","",n.schoolEn||"학교 영문명 미공시");
      const deptName=element("span","",n.deptEn||"학과 영문명 미공시");
      if (!n.schoolEn) schoolName.lang="ko";if (!n.deptEn) deptName.lang="ko";
      english.append(schoolName,document.createTextNode(" – "),deptName);
    } else {english.lang="ko";english.textContent="학교·학과 영문명 미공시";}
    const branch=[n.branch,n.field,n.schoolOrigin].filter(Boolean).join(" · ");
    const metric=element("span","sg-node-meta",graph.frame.year+"년"+(branch?" · "+branch:"")+" · 배정 "+fmtN(n.assigned)+"편 / 소속 "+fmtN(n.linked)+"편");
    const authors=element("span","sg-node-meta",
      "계산에 사용한 논문 "+(valid(n.attributedPapers)?fmtN(n.attributedPapers)+"편":"미확인")+" · 활동 저자 "+(valid(n.activeAuthors)?fmtN(n.activeAuthors)+"명":"미확인")+" · 1인당 "+(valid(n.perAuthor)?decimal.format(n.perAuthor)+"편":"산출 불가"));
    const taxonomy=(n.fieldPaths||[]).map(path=>path.map(name=>name||"미공시").join(" › ")).join(" / ");
    const info=element("span","sg-node-meta",[n.medicalCollege?"의과대학 소속":"",n.unitLevel==="college"?"단과대만 확인":null,taxonomy].filter(Boolean).join(" · "));
    return [title,english,metric,authors,info];
  }
  function selectNode(id, center=false) {
    selected=id;pinnedKey=id===null?null:departmentKey(graph.nodes[id]);pinnedTitle=id===null?"":graph.nodes[id].title;hideTip();detail.replaceChildren();detail.hidden=(id===null);
    if (id===null||!graph) {show();return;}
    const n=graph.nodes[id];
    const body=element("div","sg-selected-copy");
    body.append(...info(n));
    const edges=graph.adjacency[id];
    const group=n.community ? "커뮤니티 "+n.community : "상호 이웃 없음";
    const evidence=element("span","sg-node-meta",group+" · 직접 연결 "+fmtN(edges.length)+"개");
    body.append(evidence);
    if (edges.length) {
      const near=element("div","sg-near"), lead=element("span","","가까운 이웃 "+Math.min(3,edges.length)+"곳");
      near.append(lead);
      for (const e of edges.slice(0,3)) {
        const neighbor=graph.nodes[e.id];
        const btn=element("button","sg-text-button",neighbor.title+" (코사인 "+e.weight+")");
        btn.type="button";btn.addEventListener("click",()=>selectNode(neighbor.id,true));near.append(btn);
      }
      body.append(near);
    }
    const close=element("button","sg-close","닫기");close.type="button";close.addEventListener("click",()=>{selectNode(null);canvas.focus({preventScroll:true});});
    detail.append(body,close);
    if (center) {zoom=Math.max(zoom,3);tx=width/2-scale*zoom*n.x*aspectX;ty=height/2-scale*zoom*n.y*aspectY;}
    show();
  }
  function drawLabel(text,x,y,priority,kind,colorKey,group,anchor) {
    const isGroup=kind==="group";
    ctx.font=(isGroup ? "700 12px " : "600 12px ")+fontFamily;
    const labelWidth=ctx.measureText(text).width+12;
    const b={x:x-labelWidth/2,y:y-10,w:labelWidth,h:20};
    if (b.x<2 || b.x+b.w>width-2|| b.y<1||b.y+b.h>height-1) return;
    if (!priority && labelBoxes.some(box => intersects(b,box))) return;
    labelBoxes.push(b);
    if (isGroup) {
      if(anchor && (anchor.x!==x||anchor.y!==y)) {
        ctx.beginPath();ctx.moveTo(anchor.x,anchor.y);ctx.lineTo(x,y);
        ctx.strokeStyle=colorKey+"80";ctx.lineWidth=.85;ctx.stroke();
      }
      ctx.fillStyle="#ffffffed";ctx.strokeStyle=colorKey+"58";ctx.lineWidth=.8;
      if (ctx.roundRect) {
        ctx.beginPath();ctx.roundRect(b.x,b.y,b.w,b.h,6);ctx.fill();ctx.stroke();
      } else ctx.fillRect(b.x,b.y,b.w,b.h);
      hitGroups.push({...b,group});
    }
    ctx.textAlign="center";ctx.textBaseline="middle";
    if (!isGroup) {ctx.lineWidth=3.8;ctx.strokeStyle="white";ctx.lineJoin="round";ctx.strokeText(text,x,y);}
    ctx.fillStyle=isGroup?"#263748":"#203345";ctx.fillText(text,x,y);return true;
  }
  function paint() {
    if (!ctx||!width||!height) return;
    ctx.clearRect(0,0,width,height);
    zoomRead.textContent=Math.round(zoom*100)+"%";
    for (const b of host.querySelectorAll("[data-act]")) b.disabled=!graph ||
      (b.dataset.act==="in"&&zoom>=MAX_ZOOM-.01)||(b.dataset.act==="out"&&zoom<=MIN_ZOOM+.01);
    if (!graph) return;
    labelBoxes=[];hitGroups=[];
    const {nodes,groups,edges,adjacency}=graph;
    const positions=nodes.map(screen);

    const focused=hovered!==null?hovered:selected, focusNodes=new Set();
    if (focused!==null) { focusNodes.add(focused); for(const e of adjacency[focused])focusNodes.add(e.id); }
    if(layers.groups) for (const g of groups) {
      const p=screen(g),r=(g.radius+2)*scale*zoom;
      ctx.fillStyle=color(g.id)+"0c";ctx.beginPath();ctx.ellipse(p.x,p.y,r*aspectX,r*aspectY,0,0,2*Math.PI);ctx.fill();
    }
    const isFilter=filtering();
    const edgeLine=(p,q) => {ctx.moveTo(p.x,p.y);ctx.lineTo(q.x,q.y);};
    // Batch by prominence. Individual similarity still sets the stroke class.
    const buckets=[[],[],[],[]];
    if(layers.edges) for(const [a,b,w] of edges) {
      const p=positions[a],q=positions[b];
      if ((p.x<0&&q.x<0)||(p.x>width&&q.x>width)||(p.y<0&&q.y<0)||(p.y>height&&q.y>height)) continue;
      const emph=focused===a||focused===b;
      const dim=focused!==null||isFilter&&!eligible(nodes[a])&&!eligible(nodes[b]);
      buckets[emph?3:dim?0:w>=STRONG_COSINE?2:1].push([p,q]);
    }
    buckets.forEach((bucket,i)=>{
      ctx.beginPath();ctx.strokeStyle=EDGE_STYLES[i][0];ctx.lineWidth=EDGE_STYLES[i][1];
      for(const [p,q] of bucket) edgeLine(p,q);ctx.stroke();
    });
    for (const n of nodes) {
      const p=positions[n.id], r=radiusFor(n), known=valid(n[metric]) && sizeMax[metric]>0;
      if(p.x<-r||p.x>width+r||p.y<-r||p.y>height+r)continue;
      const dim=(isFilter&&!eligible(n))||(focused!==null&&!focusNodes.has(n.id));
      ctx.fillStyle=dim?"#bcc7d16f":color(n.community);
      ctx.strokeStyle=n.id===focused?"#172440":!dim&&isFilter?"#253e63":"#ffffff";
      ctx.lineWidth=n.id===focused?2:dim?.45:.8;
      hex(ctx,p.x,p.y,r);
      if (known) {
        ctx.fill();
        if (r>2.5) ctx.stroke();
      } else {
        ctx.strokeStyle=dim?"#b5bfca":"#5c6f84";ctx.lineWidth=1;ctx.setLineDash([2,1.5]);ctx.stroke();ctx.setLineDash([]);
      }
      if(n.id===focused) {
        hex(ctx,p.x,p.y,r+2.2);ctx.strokeStyle="#1c3454";ctx.lineWidth=1.5;ctx.stroke();
      }
    }
    if (!layers.labels) return;
    if (zoom<2 && !isFilter && focused===null) {
      for(const g of groups) {
        const p=screen(g);
        const offsets=[[0,0],[0,-15],[0,15],[-18,0],[18,0],[-22,-15],[22,15],[0,-28],[0,28]];
        for(const [dx,dy] of offsets) {
          if(drawLabel(groupName(g),p.x+dx,p.y+dy,false,"group",color(g.id),g,p)) break;
        }
      }
      if(graph.lone.length) {
        const p=positions[graph.lone[0].id];
        const x=clamp(p.x+49,54,width-58);
        drawLabel("상호 이웃 없음",x,p.y-15,false,"single","#8794a5");
      }
    } else {
      const sorted=nodes.filter(n=>n.id===focused||(!isFilter||eligible(n))&&(focused===null||focusNodes.has(n.id)))
        .sort((a,b)=>(b.id===focused)-(a.id===focused)||b.assigned-a.assigned||a.id-b.id);
      for(const n of sorted) {
        const p=positions[n.id];
        drawLabel(n.title,p.x,p.y-radiusFor(n)-9,n.id===focused,"single",color(n.community));
      }
    }
  }
  function groupFocus(g) {
    selectNode(null);groupFilter=g.id;listType="nodes";updateMatches();
    const subset=g.members.filter(eligible);fit(subset);canvas.focus({preventScroll:true});
  }
  function clearGroup() {
    groupFilter=null; updateMatches();
    if (graph) fit(graph.nodes,true);
  }
  function renderList() {
    if (!listing.open || !graph) return;
    listBody.replaceChildren();
    const controls=element("div","sg-list-controls");
    for (const [value,label] of [["nodes","학과"],["groups","커뮤니티"]]) {
      const b=element("button","sg-list-tab",label);b.type="button";b.setAttribute("aria-pressed",String(listType===value));
      b.addEventListener("click",()=>{listType=value;page=0;renderList();});controls.append(b);
    }
    listBody.append(controls);
    if (listType==="groups") {
      const container=element("div","sg-groups");
      const rows=graph.groups.filter(g=>g.members.some(eligible));
      for (const g of rows) {
        const btn=element("button","sg-group-item");
        btn.type="button";
        const marker=element("i","sg-pip");marker.style.background=color(g.id);marker.title="커뮤니티 "+g.id+" · "+color(g.id);
        btn.append(marker,element("strong","",g.label),element("span","","커뮤니티 "+g.id+" · "+g.members.length+"개 학과 중 "+g.votes+"표"+(g.labels.length>1?"씩 공동":"")));
        btn.addEventListener("click",()=>groupFocus(g));container.append(btn);
      }
      listBody.append(rows.length?container:element("p","sg-table-empty","조건에 맞는 커뮤니티가 없습니다."));
      return;
    }
    const rows=graph.nodes.filter(eligible).sort((a,b)=>
      a.school.localeCompare(b.school,"ko")||a.dept.localeCompare(b.dept,"ko")||a.id-b.id);
    if (!rows.length) {listBody.append(element("p","sg-table-empty","조건에 맞는 학과가 없습니다."));return;}
    const start=page*TABLE_PAGE,end=Math.min(start+TABLE_PAGE,rows.length);
    const wrapper=element("div","sg-table-wrap");
    const table=element("table","sg-table");
    const head=table.createTHead().insertRow();
    for(const s of ["학교 – 학과","영문명","커뮤니티","소속 논문","배정 논문","계산 논문","활동 저자","1인당 논문"]) {
      const th=element("th","",s);th.scope="col";head.append(th);
    }
    const tbody=table.createTBody();
    for(const n of rows.slice(start,end)) {
      const tr=tbody.insertRow(), name=element("button","sg-text-button",n.title);
      name.type="button";name.addEventListener("click",()=>{
        selectNode(n.id,true);
        canvas.scrollIntoView({block:"nearest",behavior:"instant"});canvas.focus({preventScroll:true});
      });
      tr.insertCell().append(name);
      const en=tr.insertCell();en.textContent=(n.schoolEn||"학교 영문명 미공시")+" – "+(n.deptEn||"학과 영문명 미공시");
      tr.insertCell().append(colorSwatch(color(n.community)),n.community?String(n.community):"상호 이웃 없음");
      tr.insertCell().textContent=fmtN(n.linked)+"편";
      tr.insertCell().textContent=fmtN(n.assigned)+"편";
      tr.insertCell().textContent=valid(n.attributedPapers)?fmtN(n.attributedPapers)+"편":"—";
      tr.insertCell().textContent=valid(n.activeAuthors)?fmtN(n.activeAuthors)+"명":"—";
      tr.insertCell().textContent=valid(n.perAuthor)?decimal.format(n.perAuthor)+"편":"산출 불가";
    }
    wrapper.append(table);listBody.append(wrapper);
    const pagination=element("div","sg-pagination");
    for (const [label,disabled,delta] of [["이전",page===0,-1],["다음",end>=rows.length,1]]) {
      if (delta===1) pagination.append(element("span","",fmtN(start+1)+"–"+fmtN(end)+" / "+fmtN(rows.length)+"개"));
      const btn=element("button","",label);btn.type="button";btn.disabled=disabled;
      btn.addEventListener("click",()=>{page+=delta;renderList();listBody.querySelector(".sg-pagination button:not(:disabled)")?.focus();});
      pagination.append(btn);
    }
    listBody.append(pagination);
  }
  const filterBadge=element("button","sg-filter-badge");filterBadge.type="button";
  filterBadge.hidden=true;filterBadge.addEventListener("click",clearGroup);
  meta.after(filterBadge);
  function updateBadge() {
    if(groupFilter===null) {filterBadge.hidden=true;return;}
    filterBadge.textContent="커뮤니티 "+groupFilter+" 선택 해제 ×";
    filterBadge.hidden=false;
  }
  function localPoint(event) {
    const rect=canvas.getBoundingClientRect();
    return {x:event.clientX-rect.left,y:event.clientY-rect.top};
  }
  function hit(x,y) {
    if(!graph) return {};
    let node=null,min=Infinity;
    for(const n of graph.nodes) {
      if (filtering()&&!eligible(n)) continue;
      const p=screen(n),d=(p.x-x)**2+(p.y-y)**2;
      if(d<=min && d<=(Math.max(4.8,radiusFor(n))+1.5)**2) {node=n;min=d;}
    }
    const group=hitGroups.find(b=>contains(b,x,y))?.group;
    return {node,group};
  }
  function hover(x,y) {
    const {node,group}=hit(x,y);
    if(node) {
      hovered=node.id;
      tooltip(info(node),"n"+node.id,x,y);canvas.style.cursor="pointer";
    } else if (group) {
      hovered=null;
      const desc="커뮤니티 "+group.id+" · "+group.n+"개 학과 중 "+group.votes+"표"+(group.labels.length>1?"씩 공동":"");
      tooltip([element("strong","",group.label),element("span","sg-node-meta",desc)],"g"+group.id,x,y);
      canvas.style.cursor="zoom-in";
    } else {hideTip();canvas.style.cursor="grab";}
    show();
  }
  function pointerDown(e) {
    if(!graph || e.button!==0 && e.pointerType==="mouse")return;
    const p=localPoint(e);pointers.set(e.pointerId,p);
    canvas.setPointerCapture(e.pointerId);canvas.focus({preventScroll:true});
    if(pointers.size===1) drag={x:p.x,y:p.y,tx,ty,moved:false,node:hit(p.x,p.y).node};
    else if(pointers.size===2) {
      const [a,b]=[...pointers.values()], cx=(a.x+b.x)/2,cy=(a.y+b.y)/2;
      pinch={distance:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y)),zoom,wx:(cx-tx)/(scale*zoom),wy:(cy-ty)/(scale*zoom)};
      springs?.release();drag=null;hideTip();
    }
  }
  function pointerMove(e) {
    if(!graph)return;
    const p=localPoint(e);
    if(!pointers.has(e.pointerId)) {if(e.pointerType!=="touch")hover(p.x,p.y);return;}
    pointers.set(e.pointerId,p);
    if(pinch&&pointers.size>=2) {
      const [a,b]=[...pointers.values()];
      zoom=clamp(pinch.zoom*Math.hypot(a.x-b.x,a.y-b.y)/pinch.distance,MIN_ZOOM,MAX_ZOOM);
      tx=(a.x+b.x)/2-pinch.wx*scale*zoom;ty=(a.y+b.y)/2-pinch.wy*scale*zoom;
      hideTip();show();return;
    }
    if(drag && (drag.moved || Math.hypot(p.x-drag.x,p.y-drag.y)>4)) {
      drag.moved=true;
      if(drag.node) springs.hold(drag.node,(p.x-tx)/(aspectX*scale*zoom),(p.y-ty)/(aspectY*scale*zoom));
      else {tx=drag.tx+p.x-drag.x;ty=drag.ty+p.y-drag.y;}
      canvas.style.cursor="grabbing";hideTip();show();
    }
  }
  function pointerUp(e) {
    if(!pointers.has(e.pointerId))return;
    const click=drag&&!drag.moved&&!pinch&&e.type==="pointerup",p=localPoint(e);
    springs?.release();pointers.delete(e.pointerId);
    if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId);
    pinch=null;drag=null;
    if(pointers.size===1) {
      const other=[...pointers.values()][0];drag={x:other.x,y:other.y,tx,ty,moved:true};
    }
    if(click) {
      const {node,group}=hit(p.x,p.y);
      if(node) {
        selectNode(node.id);
        tooltip(info(node),"n"+node.id,p.x,p.y);
      } else if(group)groupFocus(group);else selectNode(null);
    }
    canvas.style.cursor="grab";show();
  }
  function reset() {
    groupFilter=null;selectNode(null);updateMatches();
    if(graph)fit(graph.nodes,true);
  }
  const events=new AbortController();
  const on=(obj,event,fn,opts={})=>obj.addEventListener(event,fn,{...opts,signal:events.signal});
  on(canvas,"pointerdown",pointerDown);on(canvas,"pointermove",pointerMove);
  on(canvas,"pointerup",pointerUp);on(canvas,"pointercancel",pointerUp);
  on(canvas,"pointerleave",()=>{if(!pointers.size){hideTip();show();}});
  on(canvas,"wheel",e=>{
    if(!graph)return;
    e.preventDefault();const p=localPoint(e);
    const delta=clamp(e.deltaY*(e.deltaMode===1?16:1),-240,240);
    changeZoom(zoom*Math.exp(-delta*.0034),p.x,p.y);
  },{passive:false});
  on(canvas,"keydown",e=>{
    if(!graph)return;
    const moves={ArrowLeft:[60,0],ArrowRight:[-60,0],ArrowUp:[0,60],ArrowDown:[0,-60]};
    if(moves[e.key]) {const [x,y]=moves[e.key];tx+=x;ty+=y;hideTip();show();}
    else if(e.key==="+"||e.key==="=")changeZoom(zoom*1.5);
    else if(e.key==="-")changeZoom(zoom/1.5);
    else if(e.key==="Home"||e.key==="0")reset();
    else if(e.key==="Escape"){selectNode(null);if(groupFilter!==null)clearGroup();}
    else return;
    e.preventDefault();
  });
  for(const b of host.querySelectorAll("[data-act]"))on(b,"click",()=>{
    if(b.dataset.act==="reset")reset();else changeZoom(zoom*(b.dataset.act==="in"?1.5:1/1.5));
  });
  for (const button of metricButtons) on(button,"change",()=>{
    metric=button.value;renderSizeLegend();hideTip();show();
  });
  on(find(".sg-shake"),"click",()=>springs?.perturb());
  for(const box of host.querySelectorAll("[data-layer]")) on(box,"change",()=>{
    layers[box.dataset.layer]=box.checked;hideTip();show();
  });
  on(listing,"toggle",renderList);
  const observer=new ResizeObserver(resize);observer.observe(plot);
  document.fonts?.ready.then(()=>{fontFamily=fonts();show();});
  function cleanupInteraction() {
    pointers.clear();pinch=null;springs?.release();drag=null;hideTip();selected=null;groupFilter=null;
    detail.hidden=true;detail.replaceChildren();page=0;
  }
  function stateMessage(message,error) {
    cleanupInteraction();graph=null;meta.textContent="";updateBadge();listBody.replaceChildren();
    notice.textContent=message;notice.hidden=false;
    notice.setAttribute("role",error?"alert":"status");
    listing.hidden=true;host.setAttribute("aria-busy",String(!error));show();
  }
  return {
    setFrame(frame,info={}) {
      const prior=graph, previousZoom=zoom;
      springs?.stop();
      cleanupInteraction();options=info;graph=prepare(frame);listing.hidden=false;
      springs=springLayout(graph,prior,show);
      sizeMax={linked:info.sizeMax?.linked??931,perAuthor:info.sizeMax?.perAuthor??null};
      renderSizeLegend();
      notice.setAttribute("role","status");
      host.setAttribute("aria-busy","false");
      resize();updateMatches();
      if(!prior || previousZoom===1) fit(graph.nodes,true);
      const pinned=graph.nodes.find(n=>departmentKey(n)===pinnedKey);
      if(pinned)selectNode(pinned.id,previousZoom>1);
      else if(pinnedKey){detail.hidden=false;detail.textContent=pinnedTitle+" · 선택한 연도와 범위에 이 소속 단위가 없습니다.";}
      springs.start();
    },
    setQuery(value) {query=String(value??"");groupFilter=null;updateMatches();},
    setSchool(value){school=String(value??"");groupFilter=null;updateMatches();},
    setLoading(){notice.textContent="연도별 네트워크를 불러오는 중입니다.";notice.hidden=false;host.setAttribute("aria-busy","true");},
    setError(message){springs?.stop();stateMessage(message||"네트워크를 불러오지 못했습니다.",true);},
    destroy(){releaseFullscreen();springs?.stop();events.abort();observer.disconnect();if(redraw)cancelAnimationFrame(redraw);host.replaceChildren();},
  };
}
