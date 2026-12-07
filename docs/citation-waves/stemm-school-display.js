// Raw campus IDs continue to identify affiliations, graph nodes and observations.
// Display names follow the annual disclosure and officially dated mergers.
export function schoolDisplay(catalog,history,year){
  const names=new Map();
  for(const s of catalog){
    const row=s.yearNames.find(y=>y.year===year);
    if(row)names.set(s.code,row);
  }
  const mergers=new Map();
  for(const e of history.events.filter(e=>e.effectiveYear<=year)){
    const active=e.successorCodes.filter(c=>names.has(c));
    if(!active.length)continue;
    const group={...e,id:active.length===1?active[0]:'merged-'+e.retiredCodes.join('-'),codes:[...active,...e.retiredCodes]};
    for(const code of [group.id,...group.codes])mergers.set(code,group);
  }
  function rawName(code,fallback){return names.get(code)?.school||fallback||code;}
  function name(code,fallback){return mergers.get(code)?.successor||rawName(code,fallback);}
  function origin(code){
    const e=mergers.get(code);
    return e?.retiredCodes.includes(code)?'경과공시 '+code+' · '+e.predecessor:'';
  }
  function frameLabels(frame){
    return {...frame,nodes:frame.nodes.map(n=>{
      const code=n.schoolCode,e=mergers.get(code),source=origin(code);
      const current=e?e.successorCodes.map(c=>names.get(c)).find(r=>r?.schoolEn):names.get(code);
      return {...n,school:name(code,n.school),schoolEn:current?.schoolEn||(source?'':n.schoolEn),schoolOrigin:source};
    })};
  }
  return {names,mergers,rawName,name,origin,frameLabels};
}
