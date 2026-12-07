const dataBase=new URL('./stemm-data/galaxy/',import.meta.url);
const colors=['#4c7eae','#9271ad','#3e967b','#a97173','#8b89ad','#5c9aa1','#ac8956','#6579b2','#789362','#b17d9d','#5c909b','#92915c'];
const nf=new Intl.NumberFormat('ko-KR');
const key=s=>String(s??'').normalize('NFKC').toLowerCase().replace(/\s+/g,'');
const number=n=>nf.format(n);
async function load(file,signal){
  const res=await fetch(new URL(file,dataBase),{signal});
  if(!res.ok)throw new Error('논문 데이터를 불러오지 못했습니다.');
  return res.json();
}
function el(tag,text,cl){
  const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cl)node.className=cl;return node;
}
export function createGalaxy(host){
  host.innerHTML=`<div class="gy-filters"><label>논문·학교·학과 검색<input type="search" placeholder="논문 제목, 학교·학과명, OpenAlex ID"></label><label>인용 연구축<select><option>전체 연구축</option></select></label></div>
    <div class="gy-board"><div class="gy-left"><div class="gy-bar"><strong class="gy-year"></strong><div class="gy-tools"><button type="button" data-tool="minus" aria-label="은하 축소">−</button><output>100%</output><button type="button" data-tool="plus" aria-label="은하 확대">+</button><button type="button" data-tool="reset">전체 맞춤</button><button type="button" data-tool="wide" aria-pressed="false">지도 크게</button></div></div>
    <div class="gy-view"><canvas tabindex="0" aria-label="논문 인용 은하 지도"></canvas><div class="gy-tip" hidden></div><div class="gy-load" role="status" hidden></div></div>
    <div class="gy-caption"><i></i> 논문 한 편 <span>색은 인용 연구축입니다. 확대하거나 점을 눌러 논문과 이웃을 확인하세요.</span></div></div>
    <aside><h2>선택한 논문</h2><div class="gy-detail"></div></aside></div>
    <section class="gy-results"><h2>논문 목록</h2><p class="gy-count" aria-live="polite"></p><div class="gy-list"></div><div class="gy-pager"><button type="button" data-page="prev">이전</button><span></span><button type="button" data-page="next">다음</button></div></section>`;
  const $=s=>host.querySelector(s);
  const search=$('input'),axes=$('select'),canvas=$('canvas'),ctx=canvas.getContext('2d'),view=$('.gy-view');
  const detail=$('.gy-detail'),tip=$('.gy-tip'),loadMsg=$('.gy-load'),list=$('.gy-list');
  let data=null,titles=[],labels=new Map(),match=[],selected=null,visible=[],unitMatches=new Set(),page=0;
  let width=0,height=0,zoom=1,tx=0,ty=0,pending=0,token=0,pinch=null,drag=null;
  let bins=new Map(),labelPoints=[],axisTotals=new Map();
  const pointers=new Map();
  const drawable=p=>p[2]!==null && p[3]!==null;
  const color=k=>k<=0?'#9ba5b3':colors[Math.abs(k || 0)%colors.length];
  const screen=p=>[width/2+tx+(p[2]-.5)*side()*zoom,height/2+ty+(p[3]-.5)*side()*zoom];
  const side=()=>Math.max(5,Math.min(width-22,height-22));
  function paint(){
    pending=0;if(!ctx||!width)return;
    ctx.clearRect(0,0,width,height);bins=new Map();if(!data)return;
    const n=Math.max(1,visible.length),r=Math.min(4.2,(n>10000?1.3:1.8)*Math.pow(zoom,.36));
    const filtering=search.value.trim()||axes.value;
    function dot(i,faded){
      const p=data.papers[i];if(!drawable(p))return;
      const [x,y]=screen(p);if(x < -4 || y < -4 || x>width+4 || y>height+4)return;
      ctx.fillStyle=faded?'#c2cede':color(p[1]);
      ctx.globalAlpha=faded?.17:.78;ctx.fillRect(x-r/2,y-r/2,r,r);
      if(faded)return;
      const cell=Math.floor(x/16)+','+Math.floor(y/16);
      if(!bins.has(cell))bins.set(cell,[]);bins.get(cell).push([i,x,y]);
    }
    if(filtering)for(let i=0;i<data.papers.length;i++)if(!match[i])dot(i,true);
    for(const i of visible)dot(i,false);
    ctx.globalAlpha=1;
    if(selected!==null && drawable(data.papers[selected])){
      const p=data.papers[selected],[x,y]=screen(p);
      for(const [other] of p[6]||[]){
        if(!data.papers[other]||!drawable(data.papers[other]))continue;
        const [a,b]=screen(data.papers[other]);ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(a,b);ctx.strokeStyle='#435d89ab';ctx.lineWidth=1.5;ctx.stroke();
        ctx.beginPath();ctx.arc(a,b,3,0,2*Math.PI);ctx.fillStyle='#4d668d';ctx.fill();
      }
      ctx.beginPath();ctx.arc(x,y,6,0,2*Math.PI);ctx.fillStyle='white';ctx.fill();ctx.strokeStyle='#344a75';ctx.lineWidth=2;ctx.stroke();
    } else if(!filtering){
      const occupied=[];ctx.font='bold 12px PretendardGOV, sans-serif';
      for(const [axis,x,y] of labelPoints){
        const [a,b]=screen([0,axis,x,y]);if(a<35||a>width-35||b<10||b>height-16)continue;
        const label=labels.get(axis)||String(axis), abbr=label.length>28?label.slice(0,26)+'…':label;
        const size=ctx.measureText(abbr).width;
        if(occupied.some(q=>Math.abs(a-q[0])<(size+q[2])/2+7&&Math.abs(b-q[1])<21))continue;
        ctx.textAlign='center';ctx.lineJoin='round';ctx.lineWidth=3.8;ctx.strokeStyle='#fbfcfff5';ctx.strokeText(abbr,a,b);
        ctx.fillStyle='#384962';ctx.fillText(abbr,a,b);occupied.push([a,b,size]);
        if(occupied.length>=Math.min(30,Math.round(6*zoom)))break;
      }
    }
    $('.gy-tools output').textContent=Math.round(zoom*100)+'%';
  }
  function draw(){if(!pending)pending=requestAnimationFrame(paint);}
  function resize(){
    const rect=view.getBoundingClientRect();width=rect.width;height=rect.height;
    const dpr=Math.min(devicePixelRatio||1,2);canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);
    ctx?.setTransform(dpr,0,0,dpr,0,0);draw();
  }
  function reset(){zoom=1;tx=ty=0;tip.hidden=true;draw();}
  function scale(z,x=width/2,y=height/2){
    const next=Math.min(64,Math.max(.7,z)),q=next/zoom;
    tx=x-width/2-(x-width/2-tx)*q;ty=y-height/2-(y-height/2-ty)*q;zoom=next;tip.hidden=true;draw();
  }
  function title(i){return titles[i]||('제목 미제공 · '+data.papers[i][0]);}
  function select(i,center=false){
    selected=i;detail.replaceChildren();tip.hidden=true;
    if(i===null){detail.append(el('p','지도에서 점을 선택하거나 아래 목록에서 논문을 찾으세요.'));draw();return;}
    const p=data.papers[i],a=el('a',title(i));a.href='https://openalex.org/'+p[0];a.target='_blank';a.rel='noopener';
    detail.append(a,el('p',(labels.get(p[1])||'연구축 미배정')+' · '+data.year+'년'));
    const schools=p[5].map(v=>data.units[v]).filter(Boolean).map(u=>u[1]+' – '+u[2]);
    if(schools.length)detail.append(el('p',schools.join(' · '),'gy-aff'));
    const peers=p[6]||[];
    detail.append(el('h3','같은 해의 이웃 논문'));
    if(!drawable(p))detail.append(el('p','좌표를 계산할 연결 근거가 부족합니다.'));
    if(!peers.length)detail.append(el('p','이 연도에 표시할 직접 연결이 없습니다.'));
    for(const [j,w] of peers){const b=el('button',title(j)+' · '+Number(w).toFixed(2));b.type='button';b.onclick=()=>select(j,true);detail.append(b);}
    if(center && drawable(p)){zoom=Math.max(zoom,4);tx=-(p[2]-.5)*side()*zoom;ty=-(p[3]-.5)*side()*zoom;}
    draw();
  }
  function renderList(){
    list.replaceChildren();const start=page*12,end=Math.min(visible.length,start+12);
    for(const i of visible.slice(start,end)){
      const b=el('button',title(i));b.type='button';b.onclick=()=>select(i,true);
      const row=el('div');row.append(b,el('small',labels.get(data.papers[i][1])||'연구축 미배정'));list.append(row);
    }
    $('.gy-count').textContent=number(visible.length)+'편 · 좌표가 있는 논문 '+number(visible.reduce((v,i)=>v+Number(drawable(data.papers[i])),0))+'편';
    $('[data-page="prev"]').disabled=page===0;$('[data-page="next"]').disabled=end>=visible.length;
    $('.gy-pager span').textContent=visible.length?(start+1)+'–'+end:'검색 결과 없음';
  }
  function filter(){
    if(!data)return;
    page=0;const q=key(search.value),axis=axes.value;
    unitMatches=new Set(data.units.flatMap((u,i)=>key(u.slice(1).join(' ')).includes(q)?[i]:[]));
    match=data.papers.map((p,i)=>(!axis||String(p[1])===axis)&&(!q||key(p[0]).includes(q)||key(title(i)).includes(q)||p[5].some(k=>unitMatches.has(k))));
    visible=[];match.forEach((ok,i)=>{if(ok)visible.push(i);});
    if(selected!==null&&!match[selected])select(null);
    renderList();draw();
  }
  function hit(x,y){
    let best=null,dist=64;const col=Math.floor(x/16),row=Math.floor(y/16);
    for(let dx=-1;dx<=1;dx++)for(let dy=-1;dy<=1;dy++)for(const [i,c,r] of bins.get((col+dx)+','+(row+dy))||[]){
      const d=(c-x)**2+(r-y)**2;if(d<dist){dist=d;best=i;}
    }
    return best;
  }
  const pos=e=>{const r=canvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];};
  canvas.addEventListener('wheel',e=>{e.preventDefault();const [x,y]=pos(e);scale(zoom*Math.exp(-Math.max(-120,Math.min(120,e.deltaY))*.005),x,y);},{passive:false});
  canvas.onpointerdown=e=>{
    if(e.button!==0)return;const p=pos(e);canvas.setPointerCapture(e.pointerId);pointers.set(e.pointerId,p);
    if(pointers.size===1)drag={p,tx,ty,moved:false};
    if(pointers.size===2){const [a,b]=[...pointers.values()];pinch={d:Math.max(1,Math.hypot(a[0]-b[0],a[1]-b[1])),z:zoom,x:((a[0]+b[0])/2-width/2-tx)/zoom,y:((a[1]+b[1])/2-height/2-ty)/zoom};drag=null;}
  };
  canvas.onpointermove=e=>{
    if(!data)return;const p=pos(e),[x,y]=p;
    if(pointers.has(e.pointerId)){
      pointers.set(e.pointerId,p);tip.hidden=true;
      if(pinch&&pointers.size===2){
        const [a,b]=[...pointers.values()];zoom=Math.min(64,Math.max(.7,pinch.z*Math.hypot(a[0]-b[0],a[1]-b[1])/pinch.d));
        tx=(a[0]+b[0])/2-width/2-pinch.x*zoom;ty=(a[1]+b[1])/2-height/2-pinch.y*zoom;
      }else if(drag){if(Math.hypot(x-drag.p[0],y-drag.p[1])>3)drag.moved=true;tx=drag.tx+x-drag.p[0];ty=drag.ty+y-drag.p[1];}
      draw();return;
    }
    const i=hit(x,y);tip.hidden=i===null;
    if(i!==null){tip.textContent=title(i);tip.style.left=Math.max(3,Math.min(width-tip.offsetWidth-5,x+10))+'px';tip.style.top=Math.max(3,Math.min(height-tip.offsetHeight-3,y+10))+'px';}
  };
  function up(e){
    if(!pointers.has(e.pointerId))return;
    if(e.type==='pointerup'&&drag&&!drag.moved&&!pinch&&data){const i=hit(...pos(e));if(i!==null)select(i);}
    pointers.delete(e.pointerId);pinch=null;drag=null;
    if(pointers.size){const p=[...pointers.values()][0];drag={p,tx,ty,moved:true};}
  }
  canvas.onpointerup=up;canvas.onpointercancel=up;canvas.onpointerleave=()=>tip.hidden=true;
  canvas.onkeydown=e=>{
    if(e.key==='+'||e.key==='=')scale(zoom*1.6);else if(e.key==='-')scale(zoom/1.6);else if(e.key==='Home')reset();
    else if(['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)){tx+=({ArrowLeft:50,ArrowRight:-50}[e.key]||0);ty+=({ArrowUp:50,ArrowDown:-50}[e.key]||0);draw();}
    else return;e.preventDefault();
  };
  $('[data-tool="plus"]').onclick=()=>scale(zoom*1.6);$('[data-tool="minus"]').onclick=()=>scale(zoom/1.6);$('[data-tool="reset"]').onclick=reset;
  const large=$('[data-tool="wide"]');
  function wide(value){host.classList.toggle('gy-expanded',value);large.setAttribute('aria-pressed',String(value));large.textContent=value?'원래 크기':'지도 크게';if(value)canvas.focus();}
  large.onclick=()=>wide(!host.classList.contains('gy-expanded'));
  host.addEventListener('keydown',e=>{if(e.key==='Escape'&&host.classList.contains('gy-expanded')){wide(false);large.focus();}});
  search.oninput=filter;axes.onchange=filter;
  for(const b of host.querySelectorAll('[data-page]'))b.onclick=()=>{page+=(b.dataset.page==='next'?1:-1);renderList();};
  const observer=new ResizeObserver(resize);observer.observe(view);
  function message(s){loadMsg.textContent=s;loadMsg.hidden=false;}
  return {
    setLoading(){message('인용 은하 지도를 불러오는 중입니다.');},
    setError(txt){message(txt);},
    async update({manifest,sample,year,signal}){
      const seq=++token, selectedAxis=axes.value;
      const frame=await load(sample+'-'+year+'.json',signal);
      const chunks=await Promise.all(frame.titleChunks.map(c=>load(c.file,signal)));
      if(seq!==token||signal.aborted)return;
      data=frame;titles=Array(data.papers.length);
      frame.titleChunks.forEach((c,i)=>{if(chunks[i].length!==c.end-c.start)throw Error('제목 수 불일치');chunks[i].forEach((s,j)=>titles[c.start+j]=s);});
      const m=manifest.models['m1-'+sample];labels=new Map(m.axes.map(a=>[a.id,a.label]));
      axisTotals=new Map();
      for(const p of data.papers){
        if(!drawable(p)||p[1]<=0)continue;
        if(!axisTotals.has(p[1]))axisTotals.set(p[1],[0,0,0]);
        const a=axisTotals.get(p[1]);a[0]++;a[1]+=p[2];a[2]+=p[3];
      }
      const ordered=[...axisTotals.entries()].sort((a,b)=>b[1][0]-a[1][0]);
      labelPoints=ordered.map(([k,a])=>[k,a[1]/a[0],a[2]/a[0]]);
      axes.replaceChildren(new Option('전체 연구축',''));
      for(const [k,a] of ordered)axes.add(new Option((labels.get(k)||k)+' · '+number(a[0])+'편',k));
      if(data.unassigned)axes.add(new Option('연구축 미배정','0'));
      axes.value=[...axes.options].some(o=>o.value===selectedAxis)?selectedAxis:'';
      $('.gy-year').textContent=year+'년 · '+number(data.plotted)+'편 배치 / 전체 '+number(data.total)+'편';
      loadMsg.hidden=true;reset();select(null);filter();resize();
    }
  };
}
