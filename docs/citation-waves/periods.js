'use strict';
(() => {
  const el=id=>document.getElementById(id);
  const rows=[...el('periodList').querySelectorAll('.episode')];
  const papers=window.createPaperList('../');
  function openPapers(episode,year,expected,trigger) {
    papers.open({year,expected,trigger,school:episode.dataset.school,clusterIds:[episode.dataset.cluster],
      label:episode.querySelector('.place > span').textContent});
  }
  el('periodList').addEventListener('click',event=>{
    const target=event.target.closest('.ep-graph [data-year]');
    if (!target) return;
    event.preventDefault();
    event.stopPropagation();
    const ep=target.closest('.episode');
    openPapers(ep,Number(target.dataset.year),target.dataset.count===''?null:Number(target.dataset.count),ep.querySelector('summary'));
  });
  function annualLink(ep,r) {
    if (!r.observed || r.k==null) return '미관측';
    const button=document.createElement('button');
    button.type='button';button.className='annual-papers';button.textContent=r.k.toLocaleString('ko-KR');
    button.setAttribute('aria-haspopup','dialog');
    button.setAttribute('aria-label',ep.dataset.school+' '+r.year+'년 '+ep.querySelector('.place > span').textContent+' 논문 '+r.k+'편 보기');
    button.addEventListener('click',()=>openPapers(ep,r.year,r.k,button));
    return button;
  }
  const inputs={school:el('periodSchool'),field:el('periodField'),cluster:el('periodCluster'),length:el('periodLength')};
  let page=0;
  const perPage=12;
  const params=new URLSearchParams(location.search);
  for (const [key,input] of Object.entries(inputs)) {
    const val=params.get(key);
    if (val && [...input.options].some(o=>o.value===val)) input.value=val;
  }
  function scopes() {
    for (const opt of inputs.cluster.options) {
      opt.hidden=!!(opt.value && inputs.field.value && opt.dataset.field!==inputs.field.value);
      opt.disabled=opt.hidden;
    }
    if (inputs.cluster.selectedOptions[0]?.disabled) inputs.cluster.value='';
  }
  function render(save) {
    scopes();
    const matches=rows.filter(r=>(!inputs.school.value || r.dataset.school===inputs.school.value) &&
      (!inputs.field.value || r.dataset.field===inputs.field.value) &&
      (!inputs.cluster.value || r.dataset.cluster===inputs.cluster.value) &&
      (!inputs.length.value || (inputs.length.value==='single' ? r.dataset.length==='1' : Number(r.dataset.length)>1)));
    const pages=Math.ceil(matches.length/perPage);
    page=Math.max(0,Math.min(page,pages-1));
    const here=new Set(matches.slice(page*perPage,(page+1)*perPage));
    for (const r of rows) {r.hidden=!here.has(r);if(r.hidden)r.open=false;}
    el('periodStatus').textContent=matches.length.toLocaleString('ko-KR')+'개 구간'+
      (matches.length ? ' · '+(page*perPage+1)+'–'+Math.min((page+1)*perPage,matches.length)+'번째' : '');
    el('periodEmpty').hidden=matches.length>0;el('periodPager').hidden=pages<=1;
    el('periodPage').textContent=(page+1)+' / '+pages;
    el('periodPrev').disabled=page===0;el('periodNext').disabled=page>=pages-1;
    if(save) {
      const next=new URLSearchParams();
      for (const [key,input] of Object.entries(inputs)) if (input.value) next.set(key,input.value);
      if (page) next.set('page',String(page+1));
      history.replaceState(null,'',location.pathname+(next.size?'?'+next:'')+location.hash);
    }
  }
  page=(Number.parseInt(params.get('page')||'1',10)||1)-1;
  for(const input of Object.values(inputs))input.addEventListener('change',()=>{page=0;render(true);});
  for(const [id,step] of [['periodPrev',-1],['periodNext',1]]) el(id).addEventListener('click',()=>{
    page+=step;render(true);el('periodStatus').scrollIntoView({block:'nearest'});
    const first=rows.find(r=>!r.hidden);if(first) first.querySelector('summary').focus({preventScroll:true});
  });
  let allSeries;
  async function evidence() {
    if (!allSeries) {
      allSeries=fetch('../significant-periods.json').then(reply=>{
        if (!reply.ok) throw Error('Could not load period data');
        return reply.json();
      }).then(data=>new Map(data.series.map(s=>[s.school+'/'+s.cluster,s]))).catch(error=>{
        allSeries=null;throw error;
      });
    }
    return allSeries;
  }
  const val=x=>x==null?'—':x.toLocaleString('ko-KR');
  const prob=x=>x==null?'—':Number(x.toPrecision(3)).toString();
  function table(caption,labels,rows) {
    const box=document.createElement('div');box.className='table-scroll';box.tabIndex=0;
    box.setAttribute('role','region');box.setAttribute('aria-label',caption);
    const t=document.createElement('table');t.createCaption().textContent=caption;
    const h=t.createTHead().insertRow();
    for (const l of labels) {const th=document.createElement('th');th.scope='col';th.textContent=l;h.append(th);}
    const body=t.createTBody();
    for (const values of rows) {
      const tr=body.insertRow();
      for (const [i,value] of values.entries()) {
        const cell=document.createElement(i?'td':'th');if(!i)cell.scope='row';
        cell.append(value);tr.append(cell);
      }
    }
    box.append(t);return box;
  }
  document.addEventListener('toggle',async event=>{
    const detail=event.target;
    if (!detail.matches?.('.period-evidence') || !detail.open || detail.dataset.loaded) return;
    const ep=detail.closest('.episode'), host=detail.querySelector('.evidence-body');
    try {
      const s=(await evidence()).get(ep.dataset.school+'/'+ep.dataset.cluster);
      const annual=table('이 군집의 연도별 논문 편수',['연도','학교 논문 목록 · 편수','다른 대학 편수','전국 해당 분야 중 학교 기여율'],
        s.annual.map(r=>[r.year,annualLink(ep,r),val(r.o),
          r.observed && r.k!=null && r.o!=null && r.k+r.o>0 ? (100*r.k/(r.k+r.o)).toFixed(1)+'%' : '—']));
      const windows=table('동일 분야의 직전·현재 3년 편수와 단측 검정',
        ['직전 3년','현재 3년','학교 직전 → 현재','다른 대학 직전 → 현재','학교 실측 증가','특화 초과 편수','원 p','BY q','BH q','표시 기준'],
        s.windows.map(r=>[String(r.year-5)+'–'+(r.year-3),String(r.year-2)+'–'+r.year,
          val(r.k0)+' → '+val(r.k),val(r.o0)+' → '+val(r.o),val(r.delta),r.excess==null?'—':r.excess.toFixed(1),
          prob(r.p),prob(r.q_by),prob(r.q_bh),!r.eligible?'검정 제외':r.significant?'통과':'미통과']));
      host.replaceChildren(annual,windows);detail.dataset.loaded='true';
    } catch {
      const p=document.createElement('p');p.textContent='표를 불러오지 못했습니다. 원집계를 열거나 다시 펼쳐 주세요.';
      host.replaceChildren(p);const a=document.createElement('a');a.href='../significant-periods.json';a.textContent='원집계 JSON';host.append(a);
    }
  },true);
  el('periodFilters').hidden=false;render(false);
})();
