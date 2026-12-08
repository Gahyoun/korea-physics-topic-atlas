import {departmentLineages} from './stemm-department-lineages.js';
import {createFieldControls,fieldParams,fieldLabel,hasField,matchingUnits,includesMedicalCollege,stemMajors} from './stemm-fields.js';
import {schoolDisplay} from './stemm-school-display.js';
const base = new URL('./', import.meta.url);
const page = document.body.dataset.page;
const field = id => document.getElementById(id);
const links = [...document.querySelectorAll('[data-atlas-nav]')].map(el => [el, new URL(el.href)]);
const sampleControls = [...document.querySelectorAll('[name="atlas-sample"]')];
const methods = {m1:'인용 기반',m2:'제목·초록 키워드 기반'};
const samples = {with_conf:'학술대회 포함',without_conf:'학술대회 제외'};
const defaults = {year:2025,method:'m1',sample:'with_conf',q:'',scope:'all',type:'all',axis:'',campus:'',dept:'',
  college:'',major:'',middle:'',minor:'',source:'',field:'',mid:'',sub:'',fields:'',scale:'share'};
function readState() {
  const p = new URLSearchParams(location.search);
  const year = Number(p.get('year'));
  return {year:Number.isInteger(year) && year>=2014 && year<=2025 ? year : defaults.year,
    method:Object.hasOwn(methods,p.get('method')) ? p.get('method') : defaults.method,
    sample:Object.hasOwn(samples,p.get('sample')) ? p.get('sample') : defaults.sample,
    scale:page==='trends' && p.get('scale')==='count'?'count':'share',
    ...Object.fromEntries(fieldParams.map(k=>[k,p.get(k)||''])),
    q:p.get('q') || '',
    scope:page==='galaxy'&&p.get('scope')==='medicine'?'medicine':
      ['galaxy','landscape'].includes(page)&&p.get('scope')==='stem'?'stem':'all',
    type:page==='galaxy'&&['journal','conference','journal_conf','other','unknown'].includes(p.get('type'))?p.get('type'):'all',
    axis:page==='galaxy'&&/^\d+$/.test(p.get('axis')||'')?p.get('axis'):'',
    campus:page==='trends'?p.get('campus')||p.get('school')||'':page==='galaxy'?p.get('campus')||'':'',
    dept:['trends','galaxy'].includes(page)?p.get('dept')||'':'',source:page==='galaxy'?p.get('source')||'':'',
    college:page==='network'&&['medicine','outside'].includes(p.get('college'))?p.get('college'):'',
    major:page==='network'?p.get('major')||'':'',middle:page==='network'?p.get('middle')||'':'',minor:page==='network'?p.get('minor')||'':''};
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
    if(target.pathname.includes("/paper-communities/"))for(const k of fieldParams)next.delete(k);
    if(!/\/(waves|trends)\/?$/.test(target.pathname))next.delete('scale');
    if(target.pathname!==base.pathname)for(const k of ['college','major','middle','minor'])next.delete(k);
    if(!/\/galaxy\/?$/.test(target.pathname)){for(const k of ['type','axis','source'])next.delete(k);if(next.get('scope')==='medicine')next.delete('scope');}
    if(!/\/(galaxy|waves|trends)\/?$/.test(target.pathname))for(const k of ['campus','dept'])next.delete(k);
    if(!/\/(landscape|galaxy)\/?$/.test(target.pathname)&&next.get('scope')==='stem')next.delete('scope');
    target.search=next;link.href=target;
  }
}
updateURL();
if (page !== 'methods') {
  const graph = page === 'network' ? (await import('./stemm-network.js')).createStemmNetwork(field('stemm-network')) : null;
  const trends = page === 'trends' ? (await import('./stemm-trends.js')).createTrends(field('stemm-trends')) : null;
  if(trends)field('stemm-trends').addEventListener('trendscope',event=>{
    const {campus,dept,historyMode}=event.detail;
    Object.assign(state,{campus,dept});updateURL(historyMode);
  });
  if(trends)field('stemm-trends').addEventListener('trendscale',event=>{
    state.scale=event.detail;updateURL('push');
  });
  const periods = page === 'periods' ? (await import('./stemm-periods.js')).createPeriods(field('stemm-periods')) : null;
  const periodCache=new Map();
  let lastCohort;
  function recalculatePeriods(params,signal){
    return new Promise((resolve,reject)=>{
      const worker=new Worker(new URL('./stemm-period-worker.js',import.meta.url),{type:'module'});
      function finish(fn,value){worker.terminate();signal.removeEventListener('abort',cancel);fn(value);}
      const cancel=()=>finish(reject,new DOMException('Aborted','AbortError'));
      signal.addEventListener('abort',cancel,{once:true});
      worker.onmessage=({data})=>data.error?finish(reject,new Error(data.error)):finish(resolve,data.report);
      worker.onerror=e=>finish(reject,new Error(e.message));
      worker.postMessage(params);
    });
  }
  const land = page === 'landscape' ? (await import('./stemm-landscape.js')).createLandscape(field('stemm-landscape')) : null;
  const medicalYears = page === 'galaxy' ? (await import('./stemm-medical-years.js')).medicalYears : null;
  const galaxy = page === 'galaxy' ? (await import('./stemm-galaxy.js')).createGalaxy(field('stemm-galaxy')) : null;
  let manifest, active, playing=false, timer;
  let networkFrame=null,schoolRegistry,fieldRegistry,lineages;
  const modelCounts=new Map();
  const fieldHost=galaxy?field('stemm-galaxy'):document.querySelector('.atlas-filters');
  const updateFields=fieldHost?createFieldControls(fieldHost,selection=>{
    Object.assign(state,selection);stop();updateURL('push');render();
  }):null;
  if(galaxy)fieldHost.querySelector('.gy-filters').before(fieldHost.querySelector('.atlas-field-picker'));
  const fields=graph?(await import('./stemm-network-fields.js')).createNetworkFields(field('stemm-network'),next=>{
    Object.assign(state,next);stop();updateURL('push');render();
  }):null;
  const showMedYears=galaxy ? medicalYears(field('med-annual'),year=>selectYear(year)) : null;
  if(land)field('stemm-landscape').addEventListener('landscapefilter',event=>{
    state.scope=event.detail.scope==='stem'?'stem':'all';
    stop();updateURL('push');render();
  });
  if(galaxy){
    field('stemm-galaxy').addEventListener('galaxypapers',event=>{
      const {historyMode='push',...selection}=event.detail;
      Object.assign(state,selection);updateURL(historyMode);
    });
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
      if(['conference','journal_conf'].includes(state.type))state.sample='with_conf';
      const scopeName={all:'STEMM',stem:'STEM',medicine:'의과대학'}[state.scope];
      const title=state.scope==='all'?'인용 은하 지도':scopeName+' 인용 은하 지도';
      showMedYears(state.scope,state.year);
      document.title=title+' · STEMM research wave';
      document.querySelector('h1').textContent=title;
      document.querySelector('.atlas-period').textContent=(state.scope==='medicine'?scopeName:'전국 '+scopeName+' 학과')+' · '+state.year+'년';
    }
    updateURL('replace');
    const {year,method,sample} = state;
    if (!graph && !land) {
      const label = field('atlas-axes').closest('dl > div').querySelector('dt');
      label.textContent = method === 'm1' ? '논문 군집(연구축)' : '키워드 군집(연구축)';
    }
    field('year-label').textContent=year;field('year-slide').value=year;
    field('year-prev').disabled=year===2014;field('year-next').disabled=year===2025;
    field('atlas-year').value=year;
    if(field('atlas-method'))field('atlas-method').value=method;
    sampleControls.forEach(el => {el.checked=el.value===sample;});
    if (graph) {field('atlas-search').value=state.q; graph.setLoading();fields.load();}
    trends?.loading();land?.setLoading(state.scope);galaxy?.setLoading();periods?.hide();
    const msg = field('atlas-message');
    msg.replaceChildren();
    try {
      if (!manifest) manifest=await json('manifest.json',request.signal);
      const model=manifest.models[method+'-'+sample];
      let directory;
      const selection=Object.fromEntries(fieldParams.map(k=>[k,state[k]]));
      if(updateFields){
        if(!fieldRegistry){
          const [registry,history]=await Promise.all([json('field-registry.json',request.signal),json('department-lineages.json',request.signal)]);
          fieldRegistry=registry;lineages=departmentLineages(history);
        }
        if(request!==active)return;
        updateFields(fieldRegistry,periods?null:year,selection,galaxy&&state.scope==='stem'?stemMajors:undefined);
      }
      if(graph||land||galaxy){
        if(!schoolRegistry)schoolRegistry=await Promise.all([json('schools.json',request.signal),json('school-lifecycle.json',request.signal)]);
        if(request!==active)return;
        directory=schoolDisplay(...schoolRegistry,year);
      }
      if(!galaxy&&!land&&!graph)field('atlas-total').textContent=formatter.format(model.annual.reduce((v,r)=>v+r.papers,0));
      if(!galaxy&&!land&&!graph)field('atlas-axes').textContent=formatter.format(model.axes.length);
      let nodeFilter=null;
      if((graph||land)&&hasField(selection)){
        const ids=matchingUnits(fieldRegistry,year,selection),keys=new Set([...ids].map(id=>fieldRegistry.units[id].join('\t')));
        const includeCollege=includesMedicalCollege(selection);
        nodeFilter=n=>keys.has(n.schoolCode+'\t'+n.dept)||(includeCollege&&n.unitLevel==='college'&&n.medicalCollege);
      }
      if (graph) {
        const frame=(networkFrame?.year===year&&networkFrame.method===method&&networkFrame.sample===sample)?networkFrame:
          await json('networks/'+method+'-'+sample+'-'+year+'.json',request.signal);
        if (request!==active) return;
        networkFrame=frame;
        const shown=fields.apply(directory.frameLabels(frame),{college:state.college,major:state.major,middle:state.middle,minor:state.minor},nodeFilter);
        graph.setFrame({...shown,nodes:shown.nodes.map(n=>({...n,lineage:lineages.canonical(n.schoolCode,n.dept),formerNames:lineages.path(n.schoolCode,n.dept)?.map(s=>s[2]).join(" ")}))},{year,methodLabel:methods[method],sampleLabel:samples[sample],sizeMax:manifest.sizeMax});
        graph.setQuery(state.q);
      } else if(land){
        const name=method+'-'+sample+'-'+year+'.json';
        const prefix=state.scope==='stem'?'stem-':'';
        const [frame,result]=await Promise.all([json(name,request.signal),json('landscapes/'+prefix+name,request.signal)]);
        if(request!==active)return;
        land.update({frame:directory.frameLabels(frame),result,manifest,scope:state.scope,nodeFilter,fieldName:fieldLabel(selection)});
      } else if(galaxy){
        await galaxy.update({manifest,sample,method,year,scope:state.scope,type:state.type,
          papers:{axis:state.axis,campus:state.campus,dept:state.dept,source:state.source},directory,fieldRegistry,selection,lineages,signal:request.signal});
      } else if(periods){
        const path='periods/'+method+'-'+sample+'.json';
        let report;
        if(hasField(selection)){
          const key=JSON.stringify([method,sample,selection]);
          msg.textContent='선택 계열의 고유 논문 수와 특화 구간을 계산하고 있습니다.';
          report=key===lastCohort?.key?lastCohort.report:await recalculatePeriods({method,sample,selection},request.signal);
          if(request!==active)return;
          lastCohort={key,report};msg.replaceChildren();
        }else{
          report=periodCache.get(path)||await json(path,request.signal);
          if(request!==active)return;
          periodCache.set(path,report);
        }
        for(const [id,n] of [['atlas-campuses',report.campuses??new Set(fieldRegistry.units.map(u=>u[0])).size],
          ['atlas-total',report.papers??model.annual.reduce((n,y)=>n+y.papers,0)],['atlas-axes',report.axes??model.axes.length]])field(id).textContent=formatter.format(n);
        periods.update({report,year,lineages,url:new URL('stemm-data/'+path,base).href});
      } else {
        const key=method+'-'+sample;
        if(hasField(selection)&&!modelCounts.has(key))modelCounts.set(key,await json('field-counts-'+key+'.json',request.signal));
        if(request!==active)return;
        await trends.update({manifest,method,sample,year,scale:state.scale,campus:state.campus,dept:state.dept,selection,fieldRegistry,lineages,counts:modelCounts.get(key)});
      }
      if(playing && request===active){
        if(year===2025)stop();else timer=setTimeout(()=>selectYear(year+1,false),2100);
      }
    } catch (err) {
      if (request!==active || err.name==='AbortError') return;
      stop();trends?.failed();land?.setError('분석 자료를 불러오지 못했습니다.');galaxy?.setError('은하 지도 자료를 불러오지 못했습니다.');graph?.setError('자료를 불러오지 못했습니다.');
      const retry=document.createElement('button');
      retry.type='button'; retry.textContent='다시 불러오기'; retry.onclick=render;
      msg.replaceChildren('자료를 불러오지 못했습니다. ',retry);
    }
  }
  function onChange() {
    const old=state;stop();state={...state,year:Number(field('atlas-year').value),method:field('atlas-method')?.value||'m1',
      sample:sampleControls.find(x=>x.checked).value};
    if(galaxy&&(old.method!==state.method||old.sample!==state.sample))state.axis='';
    if(galaxy&&state.sample==='without_conf'&&['conference','journal_conf'].includes(state.type))state.type='all';
    updateURL('push');render();
  }
  for (const input of [field('atlas-year'),field('atlas-method'),...sampleControls]) input?.addEventListener('change',onChange);
  field('atlas-search')?.addEventListener('input',e=>{state.q=e.target.value;graph.setQuery(state.q);updateURL('replace');});
  addEventListener('popstate',()=>{state=readState();updateURL();render();});
  const controls=field('atlas-controls');
  if(controls)controls.disabled=false;
  render();
}
