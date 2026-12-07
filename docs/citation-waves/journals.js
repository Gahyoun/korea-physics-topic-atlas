'use strict';

(() => {
  const host = document.getElementById('journalExplorer');
  if (!host) return;
  const base = new URL('.', document.currentScript.src);
  const file = name => new URL(name, base);
  const make = (tag, text) => {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    return el;
  };
  const link = (text, href) => {
    const a = make('a',text); a.href = href; return a;
  };
  const fmt = n => n.toLocaleString('ko-KR');
  const pct = (n,den) => den ? (100*n/den).toFixed(1)+'%' : '—';
  const inc = (map,key,n) => map.set(key,(map.get(key)||0)+n);
  const norm = text => String(text || '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  function table(heads, rows) {
    const wrap=make('div'), t=make('table');wrap.className='table-scroll';
    wrap.setAttribute('role','region');wrap.setAttribute('aria-label',heads.join(' · '));wrap.tabIndex=0;
    const hr=t.createTHead().insertRow();
    heads.forEach(h=>{const th=make('th',h);th.scope='col';hr.append(th);});
    const body=t.createTBody();
    rows.forEach(values=>{
      const tr=body.insertRow();
      values.forEach((v,i)=>{
        const td=i?make('td'):make('th');
        if(!i) td.scope='row';
        if(v instanceof Node) td.append(v); else td.textContent=v;
        tr.append(td);
      });
    });
    wrap.append(t);return wrap;
  }
  function action(title,onClick) {
    const b=make('button',title);b.type='button';b.onclick=onClick;return b;
  }
  function labelled(title,control) {
    const label=make('label',title+' ');label.append(control);return label;
  }
  async function load() {
    host.textContent='저널별 집계를 불러오는 중입니다.';
    try {
      const [map,groups,labels]=await Promise.all(['journal-map.json','kps-fields.json','labels.json'].map(async name=>{
        const res=await fetch(file(name));
        if(!res.ok) throw Error(name);
        return res.json();
      }));
      explore(map,groups,labels);
    } catch {
      host.replaceChildren(make('p','저널 집계를 불러올 수 없습니다.'),action('다시 불러오기',load));
    }
  }
  function explore(data,groups,labels) {
    const venues=new Map(data.journals.map(j=>[String(j.id),j]));
    const divisions=new Map(groups.map(g=>[g.id,g.label]));
    const clusters=new Map(labels.map(c=>[c.id,c.label]));
    const kps=new Map(groups.flatMap(g=>g.assignments.map(a=>[a.cluster,{primary:g.id,secondary:a.secondary}])));
    const query=new URLSearchParams(location.search);
    let selected=query.get('journal') || '', cluster='', page=0, topicPage=0;
    if(!venues.has(selected)) selected='';
    const controls=make('div');controls.className='filters journal-controls';
    const domain=make('select');domain.id='journalDivision';
    domain.add(new Option('전체 분야','all'));
    for(const g of groups) domain.add(new Option(g.label,g.id));
    domain.value=divisions.has(query.get('division')) || query.get('division')==='all' ? query.get('division') : selected ? 'all' : 'stat';
    const secondary=make('input');secondary.type='checkbox';secondary.checked=true;
    const oa=make('select');oa.id='journalTopicMode';
    oa.add(new Option('대표 토픽만','primary'));oa.add(new Option('대표·추가 토픽 함께','all'));
    const search=make('input');search.type='search';search.id='journalSearch';search.placeholder='저널명, ISSN 또는 OpenAlex ID';
    controls.append(labelled('물리학회 분야',domain),labelled('겸분야 포함',secondary),labelled('저널 검색',search),labelled('OpenAlex 분류',oa));
    const result=make('div');result.id='journalResults';
    const instruction=make('p','저널을 선택하면 그 저널에 실린 논문을 인용 군집별로 볼 수 있다. 군집을 더 선택하면 OpenAlex의 논문 주제 분포를 확인할 수 있다. 같은 저널이 여러 군집에 나타날 수 있다.');
    instruction.append(' ',link('OpenAlex 주제 분류 설명','https://help.openalex.org/data/topics/'));
    host.replaceChildren(instruction,controls,result);
    const pairs = (map) => [...map].sort((a,b)=>b[1]-a[1] || String(a[0]).localeCompare(String(b[0])));
    function fieldNames(id) {
      const item=kps.get(id);
      return item ? [divisions.get(item.primary),...item.secondary.map(v=>divisions.get(v))].join(' · ') : '분류 유보';
    }
    function urlState() {
      const u=new URL(location.href);
      if(selected) u.searchParams.set('journal',selected);else u.searchParams.delete('journal');
      u.searchParams.set('division',domain.value);
      history.replaceState(null,'',u);
    }
    function pageControls(index,total,size,select) {
      const bar=make('div');bar.className='chart-controls';
      const before=action('이전',()=>select(index-1)), after=action('다음',()=>select(index+1));
      before.disabled=index===0;after.disabled=(index+1)*size>=total;
      bar.append(before,make('span',(index+1)+' / '+Math.ceil(total/size)),after);return bar;
    }
    function draw() {
      result.replaceChildren();secondary.disabled=domain.value==='all';
      const scope=domain.value;
      const keep = id => scope==='all' || kps.get(id)?.primary===scope ||
        (secondary.checked && kps.get(id)?.secondary.includes(scope));
      const abbreviations = {pre:'physicalreviewe',prl:'physicalreviewletters',pra:'physicalreviewa',prb:'physicalreviewb',prc:'physicalreviewc',prd:'physicalreviewd',prx:'physicalreviewx',jstat:'journalofstatisticalmechanics'};
      const typed=norm(search.value),q=abbreviations[typed] || typed;
      const allowed=new Set([...venues].filter(([id,j])=>!q || [j.title,id,...(j.issn_l||[]),...(j.issns||[]),...(j.source_ids||[])].some(x=>norm(x).includes(q))).map(([id])=>id));
      const journalCounts=new Map(), distinct=new Map(), clusterCounts=new Map(), topicCounts=new Map();
      let total=0, journalTotal=0, focusTotal=0, hasTopic=0;
      for (const [rawId,cid,primary,additional,n] of data.groups) {
        const id=String(rawId);
        if(!keep(cid) || !allowed.has(id)) continue;
        inc(journalCounts,id,n);total+=n;
        if(!distinct.has(id)) distinct.set(id,new Set());
        distinct.get(id).add(cid);
        if(selected!==id) continue;
        journalTotal+=n;inc(clusterCounts,cid,n);
        if(cluster && cid!==cluster) continue;
        focusTotal+=n;
        const topics=new Set(oa.value==='all'?[primary,...(additional||[])]:[primary]);topics.delete(null);
        if(topics.size) hasTopic+=n;
        for(const t of topics) inc(topicCounts,t,n);
      }
      if(!selected) {
        const unknown=journalCounts.get('missing')||0;
        result.append(make('p',fmt(journalCounts.size-(unknown?1:0))+'개 저널 · '+fmt(total)+'편'+
          (unknown?' (저널 미확인 '+fmt(unknown)+'편 포함)':'')));
        if(!journalCounts.size){result.append(make('p','조건에 맞는 논문이 없습니다.'));return;}
        const ranked=pairs(journalCounts), size=15;
        const rows=ranked.slice(page*size,(page+1)*size).map(([id,n])=>[
          action(venues.get(id)?.title || '저널 미확인',()=>{selected=id;cluster='';topicPage=0;urlState();draw();}),
          fmt(n),pct(n,total),fmt(distinct.get(id).size)]);
        result.append(table(['저널·출처','논문 수','선택 범위 내 비율','인용 군집 수¹'],rows));
        if(ranked.length>size) result.append(pageControls(page,ranked.length,size,i=>{page=i;draw();}));
        result.append(make('p','¹ 분류를 유보한 논문이 있으면 별도 항목으로 센다. 저널 미확인 항목에는 저장소나 출처 미상의 기록이 포함된다.'));
        return;
      }
      const venue=venues.get(selected);
      result.append(action('← 저널 목록',()=>{selected='';cluster='';urlState();draw();}),make('h3',venue.title||'저널 미확인'));
      if (scope!=='all') result.append(action('이 저널의 모든 분야 보기',()=>{
        domain.value='all';cluster='';topicPage=0;urlState();draw();
      }));
      const identifiers=make('p'), issns=[...new Set([...(venue.issn_l||[]),...(venue.issns||[])])];
      if(issns.length) identifiers.append('ISSN '+issns.join(', ')+' ');
      for(const id of venue.source_ids||[]) if(/^S\d+$/.test(id)) identifiers.append(' ',link('OpenAlex '+id,'https://openalex.org/'+id));
      result.append(identifiers,make('p','선택한 범위에서 '+fmt(journalTotal)+'편 · '+fmt(clusterCounts.size)+'개 군집·유보 항목'));
      result.append(table(['인용 군집','해당 저널 논문','비율','물리학회 대표·보조 분야'],pairs(clusterCounts).map(([id,n])=>[
        action((id==='missing'?'분류 유보':id+' · '+clusters.get(id)),()=>{cluster=id;topicPage=0;draw();}),
        fmt(n),pct(n,journalTotal),fieldNames(id)])));
      const filter=cluster ? (clusters.get(cluster)||'분류 유보') : '전체 군집';
      result.append(make('h3','OpenAlex 주제 분포 · '+filter));
      if(cluster) result.append(action('전체 군집으로 보기',()=>{cluster='';topicPage=0;draw();}));
      result.append(make('p','분모 '+fmt(focusTotal)+'편 중 주제 확인 '+fmt(hasTopic)+'편. '+
        (oa.value==='all'?'OpenAlex가 반환한 추가 토픽 후보에는 점수 0도 포함하며 점수로 가중하지 않았다. 한 논문을 여러 토픽에서 셀 수 있어 비율의 합이 100%를 넘을 수 있다.':'대표 토픽은 논문당 최대 한 개다.')));
      const ranked=pairs(topicCounts),size=15;
      if(!ranked.length){result.append(make('p','이 조합에서 확인된 OpenAlex 토픽이 없습니다.'));return;}
      const rows=ranked.slice(size*topicPage,size*(topicPage+1)).map(([id,n])=>{
        const topic=data.topics[id]||{}, parts=[data.domains[topic.domain],data.fields[topic.field],data.subfields[topic.subfield]].filter(Boolean);
        return [link(topic.label||id,'https://openalex.org/'+id),parts.join(' › ') || '계층 미확인',fmt(n),pct(n,focusTotal)];
      });
      result.append(table(['OpenAlex 토픽','도메인 › 분야 › 세부분야','논문 수','비율'],rows));
      if(ranked.length>size) result.append(pageControls(topicPage,ranked.length,size,i=>{topicPage=i;draw();}));
    }
    search.oninput=()=>{selected='';cluster='';page=0;topicPage=0;urlState();draw();};
    domain.onchange=secondary.onchange=()=>{cluster='';page=0;topicPage=0;urlState();draw();};
    oa.onchange=()=>{topicPage=0;draw();};
    draw();
  }
  if ('IntersectionObserver' in window && location.hash!=='#journals') {
    const watcher=new IntersectionObserver(entries=>{
      if(entries.some(e=>e.isIntersecting)){watcher.disconnect();load();}
    },{rootMargin:'400px'});
    watcher.observe(host);
  } else load();
})();
