const base = new URL('./', import.meta.url);
const page = document.body.dataset.page;
const field = id => document.getElementById(id);
const links = [...document.querySelectorAll('[data-atlas-nav]')].map(el => [el, new URL(el.href)]);
const sampleControls = [...document.querySelectorAll('[name="atlas-sample"]')];
const methods = {m1:'인용 기반',m2:'제목·초록 키워드 기반'};
const samples = {with_conf:'학술대회 포함',without_conf:'학술대회 제외'};
const defaults = {year:2025,method:'m1',sample:'with_conf',q:'',scope:'all',type:'all'};
function readState() {
  const p = new URLSearchParams(location.search);
  const year = Number(p.get('year'));
  return {year:Number.isInteger(year) && year>=2014 && year<=2025 ? year : defaults.year,
    method:Object.hasOwn(methods,p.get('method')) ? p.get('method') : defaults.method,
    sample:Object.hasOwn(samples,p.get('sample')) ? p.get('sample') : defaults.sample,
    q:p.get('q') || '',
    scope:page==='galaxy'&&p.get('scope')==='medicine'?'medicine':'all',
    type:page==='galaxy'&&['journal','conference','journal_conf','other','unknown'].includes(p.get('type'))?p.get('type'):'all'};
}
let state = readState();
function updateURL(save) {
  const params = new URLSearchParams();
  for (const key of Object.keys(defaults)) if (defaults[key] !== state[key]) params.set(key,state[key]);
  const url = new URL(location.href);
  url.search = params;
  if (save && url.href !== location.href) history[save+'State'](null,'',url);
  for (const [link,target] of links) {
    const next=new URLSearchParams(params);
    if(!/\/galaxy\/?$/.test(target.pathname)){next.delete('scope');next.delete('type');}
    target.search=next;link.href=target;
  }
}
updateURL();
if (page !== 'methods') {
  const graph = page === 'network' ? (await import('./stemm-network.js')).createStemmNetwork(field('stemm-network')) : null;
  const trends = page === 'trends' ? (await import('./stemm-trends.js')).createTrends(field('stemm-trends')) : null;
  const land = page === 'landscape' ? (await import('./stemm-landscape.js')).createLandscape(field('stemm-landscape')) : null;
  const galaxy = page === 'galaxy' ? (await import('./stemm-galaxy.js')).createGalaxy(field('stemm-galaxy')) : null;
  let manifest, active, playing=false, timer;
  const showMedYears=galaxy ? (await import('./stemm-medical-years.js')).medicalYears(field('med-annual'),year=>selectYear(year)) : null;
  if(galaxy){
    field('stemm-galaxy').addEventListener('galaxyfilter',event=>{
      const f=event.detail;
      if(state.scope===f.scope && state.type===f.type) return;
      state.scope=f.scope;state.type=f.type;
      if(['conference','journal_conf'].includes(state.type))state.sample='with_conf';
      stop();updateURL('push');render();
    });
    field('stemm-galaxy').addEventListener('galaxycounts',event=>{
      const {papers,campuses,axes,year}=event.detail;
      if(year!==state.year)return;
      for(const [id,n] of [['atlas-total',papers],['atlas-campuses',campuses],['atlas-axes',axes]])
        if(Number.isFinite(n))field(id).textContent=n.toLocaleString('ko-KR');
    });
  }
  function stop(){playing=false;clearTimeout(timer);field('year-play').setAttribute('aria-pressed','false');field('year-play').textContent='연도 재생';}
  function selectYear(y,manual=true){
    if(manual)stop();
    state.year=Math.max(2014,Math.min(2025,y));updateURL(manual?'push':'replace');render();
  }
  field('year-prev').onclick=()=>selectYear(state.year-1);
  field('year-next').onclick=()=>selectYear(state.year+1);
  field('year-slide').oninput=e=>selectYear(Number(e.target.value));
  field('year-play').onclick=()=>{
    if(playing){stop();return;}
    playing=true;field('year-play').setAttribute('aria-pressed','true');field('year-play').textContent='일시 정지';
    selectYear(state.year===2025?2014:state.year+1,false);
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
  const formatter = new Intl.NumberFormat('ko-KR');
  async function json(file, signal) {
    const response = await fetch(new URL('stemm-data/'+file,base),{signal});
    if (!response.ok) throw new Error(response.status);
    return response.json();
  }
  async function render() {
    active?.abort();
    const request = new AbortController();
    active = request;
    if(galaxy){
      state.method='m1';
      if(['conference','journal_conf'].includes(state.type))state.sample='with_conf';
      const title=state.scope==='medicine'?'의과대학 인용 은하 지도':'인용 은하 지도';
      showMedYears(state.scope,state.year);
      document.title=title+' · 이공의약 연구 흐름';
      document.querySelector('h1').textContent=title;
      document.querySelector('.atlas-period').textContent=(state.scope==='medicine'?'의과대학':'전국 STEMM 학과')+' · '+state.year+'년';
    }
    updateURL('replace');
    const {year,method,sample} = state;
    field('year-label').textContent=year;field('year-slide').value=year;
    field('year-prev').disabled=year===2014;field('year-next').disabled=year===2025;
    field('atlas-year').value=year;
    if(field('atlas-method'))field('atlas-method').value=method;
    sampleControls.forEach(el => {el.checked=el.value===sample;});
    if (graph) {field('atlas-search').value=state.q; graph.setLoading();}
    land?.setLoading();galaxy?.setLoading();
    const msg = field('atlas-message');
    msg.replaceChildren();
    try {
      if (!manifest) manifest=await json('manifest.json',request.signal);
      const model=manifest.models[method+'-'+sample];
      if(!galaxy)field('atlas-total').textContent=formatter.format(model.annual.reduce((v,r)=>v+r.papers,0));
      if(!galaxy)field('atlas-axes').textContent=formatter.format(model.axes.length);
      if (graph) {
        const frame=await json(method+'-'+sample+'-'+year+'.json',request.signal);
        if (request!==active) return;
        graph.setFrame(frame,{year,methodLabel:methods[method],sampleLabel:samples[sample],sizeMax:manifest.sizeMax});
        graph.setQuery(state.q);
      } else if(land){
        const name=method+'-'+sample+'-'+year+'.json';
        const [frame,result]=await Promise.all([json(name,request.signal),json('landscapes/'+name,request.signal)]);
        if(request!==active)return;
        land.update({frame,result,manifest});
      } else if(galaxy){
        await galaxy.update({manifest,sample,year,scope:state.scope,type:state.type,signal:request.signal});
      } else {await trends.update({manifest,method,sample,year});}
      if(playing && request===active){
        if(year===2025)stop();else timer=setTimeout(()=>selectYear(year+1,false),2100);
      }
    } catch (err) {
      if (request!==active || err.name==='AbortError') return;
      stop();land?.setError('분석 자료를 불러오지 못했습니다.');galaxy?.setError('은하 지도 자료를 불러오지 못했습니다.');graph?.setError('자료를 불러오지 못했습니다.');
      const retry=document.createElement('button');
      retry.type='button'; retry.textContent='다시 불러오기'; retry.onclick=render;
      msg.replaceChildren('자료를 불러오지 못했습니다. ',retry);
    }
  }
  function onChange() {
    stop();state={...state,year:Number(field('atlas-year').value),method:field('atlas-method')?.value||'m1',
      sample:sampleControls.find(x=>x.checked).value};
    if(galaxy&&state.sample==='without_conf'&&['conference','journal_conf'].includes(state.type))state.type='all';
    updateURL('push');render();
  }
  for (const input of [field('atlas-year'),field('atlas-method'),...sampleControls]) input?.addEventListener('change',onChange);
  field('atlas-search')?.addEventListener('input',e=>{state.q=e.target.value;graph.setQuery(state.q);updateURL('replace');});
  addEventListener('popstate',()=>{state=readState();updateURL();render();});
  render();
}
