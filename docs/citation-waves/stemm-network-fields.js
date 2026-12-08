const levels=['major','middle','minor'];
const names={major:'대계열',middle:'중계열',minor:'소계열'};
const absent='__missing';
const fmt=n=>n.toLocaleString('ko-KR');
const missing=x=>x===absent?'미공시':x;
function pathsOf(node){
  const paths=node.fieldPaths?.length?node.fieldPaths:[[]];
  return paths.map(row=>levels.map((_,i)=>row[i]||absent));
}
function project(frame, visible){
  const ids=new Map(visible.map((n,id)=>[n.id,id]));
  const nodes=visible.map((n,id)=>({...n,id,nationalCommunity:n.community}));
  const edges=[],linked=new Set();
  for(const [a,b,w] of frame.edges){
    if(!ids.has(a)||!ids.has(b))continue;
    const i=ids.get(a),j=ids.get(b);edges.push([i,j,w]);linked.add(i);linked.add(j);
  }
  const members=new Map();
  for(const n of nodes){
    if(!linked.has(n.id))n.community=0;
    if(n.community){
      if(!members.has(n.community))members.set(n.community,[]);
      members.get(n.community).push(n);
    }
  }
  const communities=frame.communities.filter(c=>members.has(c.id)).map(c=>{
    const group=members.get(c.id),votes=new Map();
    for(const n of group)votes.set(n.dept,(votes.get(n.dept)||0)+1);
    const top=Math.max(...votes.values());
    const labels=[...votes].filter(([,n])=>n===top).map(([name])=>name).sort((a,b)=>a.localeCompare(b,'ko'));
    return {...c,n:group.length,votes:top,labels};
  });
  return {...frame,nodes,edges,communities};
}
export function createNetworkFields(host,onChange){
  const box=document.createElement('div');box.className='sg-taxonomy';
  const controls=document.createElement('div');controls.className='atlas-filters';box.append(controls);
  const note=document.createElement('p');note.className='atlas-related';note.setAttribute('aria-live','polite');box.append(note);
  const description=document.createElement('details'),summary=document.createElement('summary');
  summary.textContent='의대 소속과 계열을 집계한 기준';description.append(summary);
  const text=document.createElement('p');
  text.textContent='의대 소속은 해당 연도 공시 의과대학과 출판 당시 소속 주소로 확인합니다. 같은 대학에서 의대 안의 구체적인 학과까지 확인한 논문은 그 학과에 배정하고, 의대까지만 확인되는 논문은 캠퍼스별 단과대 단위에 모았습니다. 다른 단과대와의 공동 논문은 양쪽에 포함될 수 있습니다. 계열은 각 연도에 공시된 분류 조합으로 조회합니다. 필터 안의 노드 사이에 실제로 관측된 연결만 표시하고 전체 망의 군집 번호를 유지합니다. 범위 안에서 이웃이 없어진 노드는 회색으로 표시하며 육각형 면적의 기준은 모든 범위에 공통입니다.';
  description.append(text);box.append(description);
  host.before(box);
  function select(key,title){
    const label=document.createElement('label');label.textContent=title;
    const control=document.createElement('select');control.dataset.classify=key;
    label.append(control);controls.append(label);return control;
  }
  const college=select('college','의과대학 소속');
  college.append(new Option('전국 전체 · 의대 포함',''),new Option('의대 소속만','medicine'),new Option('의대 소속 제외','outside'));
  const native=document.createElement('details'),title=document.createElement('summary');
  title.textContent='연도별 원 공시 분류';native.append(title);controls.append(native);
  const selects=levels.map(k=>{const c=select(k,names[k]);native.append(c.parentNode);return c;});
  const reset=document.createElement('button');reset.type='button';reset.textContent='분류 초기화';controls.append(reset);
  let state={college:'',major:'',middle:'',minor:''};
  college.onchange=()=>onChange({college:college.value,major:'',middle:'',minor:''});
  selects.forEach((c,i)=>c.onchange=()=>{
    const next={...state,[levels[i]]:c.value};
    for(const key of levels.slice(i+1))next[key]='';
    onChange(next);
  });
  reset.onclick=()=>onChange({college:'',major:'',middle:'',minor:''});
  const counters=['atlas-campuses','atlas-total','atlas-axes'].map(id=>document.getElementById(id));
  ['표시 캠퍼스','표시 소속 단위','표시 연결'].forEach((caption,i)=>{
    const group=counters[i]?.closest('dl>div');if(!group)return;
    group.querySelector('dt').textContent=caption;group.querySelector('small').textContent=i===0?'곳':'개';
  });
  return {
    load(){controls.querySelectorAll('select,button').forEach(el=>el.disabled=true);note.textContent='연도별 공시 분류를 불러오는 중입니다.';},
    apply(frame,next,nodeFilter){
      state=next;college.value=next.college;college.disabled=false;
      const legacy=levels.some(k=>next[k]);if(legacy)native.open=true;
      const active=Boolean(next.college||legacy||nodeFilter);
      reset.disabled=!(next.college||legacy);
      const scope=frame.nodes.filter(n=>(!nodeFilter||nodeFilter(n))&&(!next.college||(next.college==='medicine')===n.medicalCollege));
      const records=scope.map(n=>[n,pathsOf(n)]);
      for(const [i,c] of selects.entries()){
        const values=new Set();
        for(const [,paths] of records)for(const path of paths){
          if(levels.slice(0,i).every((k,j)=>!next[k]||path[j]===next[k]))values.add(path[i]);
        }
        const key=levels[i],selection=next[key];
        c.replaceChildren(new Option(names[key]+' 전체',''));
        const ordered=[...values].sort((a,b)=>(a===absent)-(b===absent)||a.localeCompare(b,'ko'));
        for(const v of ordered)c.add(new Option(missing(v),v));
        if(selection&&!values.has(selection))c.add(new Option(missing(selection)+' · 이 연도 0개',selection));
        c.value=selection;c.disabled=!selection&&!values.size;
      }
      const visible=records.filter(([,paths])=>paths.some(path=>levels.every((k,i)=>!next[k]||next[k]===path[i]))).map(([n])=>n);
      const shown=active?project(frame,visible):frame, schools=new Set(shown.nodes.map(n=>n.schoolCode));
      const colleges=shown.nodes.filter(n=>n.unitLevel==='college').length;
      note.textContent=frame.year+'년 전국 연구망 '+fmt(frame.nodes.length)+'개 중 학과 '+fmt(shown.nodes.length-colleges)+'개와 단과대 단위 '+fmt(colleges)+'개를 표시합니다. 의대 소속 '+fmt(shown.nodes.filter(n=>n.medicalCollege).length)+'개 · 선택 범위 내부 연결 '+fmt(shown.edges.length)+'개.';
      [schools.size,shown.nodes.length,shown.edges.length].forEach((n,i)=>{if(counters[i])counters[i].textContent=fmt(n);});
      return shown;
    }
  };
}
