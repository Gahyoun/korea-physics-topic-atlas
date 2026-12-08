import {departmentLineages} from './stemm-department-lineages.js';
import {matchingUnits} from './stemm-fields.js';

// One incidence bucket contains distinct works with exactly the same affiliated units.
function addCounts(map, values) {
  for(const [axis,n] of values)map.set(axis,(map.get(axis)||0)+n);
}
function threeYears(rows,start) {
  const axes=new Map();
  let papers=0,assigned=0;
  for(const row of rows.slice(start,start+3)){
    for(const [axis,n] of row){
      papers+=n;
      if(axis>0){assigned+=n;axes.set(axis,(axes.get(axis)||0)+n);}
    }
  }
  return {papers,assigned,axes};
}
function fisherTail(logFact,before,now,nBefore,nNow) {
  if(now===0)return 1;
  const k=before+now,total=nBefore+nNow;
  const lo=Math.max(0,k-nBefore),hi=Math.min(k,nNow);
  if(now===lo)return 1;
  const choose=(n,r)=>logFact[n]-logFact[r]-logFact[n-r];
  const upper=now>Math.floor((k+1)*(nNow+1)/(total+2));
  let x=upper?now:now-1;
  let term=Math.exp(choose(nNow,x)+choose(nBefore,k-x)-choose(total,k)),sum=term;
  while(upper?x<hi:x>lo){
    term*=upper?(nNow-x)*(k-x)/((x+1)*(nBefore-k+x+1)):x*(nBefore-k+x)/((nNow-x+1)*(k-x+1));
    sum+=term;x+=upper?1:-1;
    if(term<=sum*Number.EPSILON)break;
  }
  return Math.max(0,Math.min(1,upper?sum:1-sum));
}
export function cohortReport({registry,counts,schools,groups,aliases,events,model,method,sample,selection,lineageData}) {
  const lineages=departmentLineages(lineageData);
  const years=Object.keys(counts).map(Number).sort((a,b)=>a-b);
  const names=new Map(schools.map(s=>[s.code,s])), rawOwner=new Map(), depts=new Map();
  for(const institution of aliases){
    for(const campus of institution.campuses){
      names.set(campus.code,campus);
      for(const code of campus.sourceCodes){depts.set(code,campus.code);rawOwner.set(code,institution.code);}
    }
    names.set(institution.code,institution);
  }
  for(const school of groups)names.set(school.code,school);
  const units=new Map(), national=[],activeCampuses=new Set();
  for(const [t,year] of years.entries()){
    const allowed=matchingUnits(registry,year,selection), owners=new Map(rawOwner);
    for(const group of groups)for(const code of group.years[year]||[])owners.set(code,group.code);
    for(const event of events)if(year>=event.effectiveYear){
      const successor=event.successorCodes[0];
      for(const code of event.retiredCodes)owners.set(code,owners.get(successor)||successor);
    }
    const prepare=(level,code,dept)=>{
      const key=JSON.stringify([level,code,dept]);
      if(!units.has(key)){
        const s=names.get(code);
        units.set(key,{level,code,school:s?.school||code,branch:level==='department'?s?.branch:null,dept,rows:Array(years.length).fill(null)});
      }
      const rows=units.get(key).rows;
      return rows[t]??=new Map();
    };
    const recipients=new Map();
    for(const id of allowed){
      const [code,dept]=registry.units[id];activeCampuses.add(code);
      recipients.set(id,[prepare('school',owners.get(code)||code,null),prepare('department',depts.get(code)||code,lineages.canonical(depts.get(code)||code,dept))]);
    }
    const total=new Map();national.push(total);
    for(const [ids,values] of counts[year]){
      const distinct=new Set();
      for(const id of ids)for(const row of recipients.get(id)||[])distinct.add(row);
      if(!distinct.size)continue;
      addCounts(total,values);
      for(const row of distinct)addCounts(row,values);
    }
  }
  const full=years.slice(2).map((_,i)=>threeYears(national,i));
  const logFact=new Float64Array(1+national.reduce((s,row)=>s+[...row.values()].reduce((a,b)=>a+b,0),0));
  for(let i=2;i<logFact.length;i++)logFact[i]=logFact[i-1]+Math.log(i);
  const meta=()=>({units:0,eligibleTests:0,significantWindows:0,periods:0});
  const byLevel={school:meta(),department:meta()},tested=[];
  for(const unit of units.values()){
    const windows=years.slice(2).map((_,i)=>unit.rows.slice(i,i+3).every(Boolean)?threeYears(unit.rows,i):null);
    const family=byLevel[unit.level],start=family.eligibleTests;
    for(let i=0;i+3<windows.length;i++){
      const a=windows[i],b=windows[i+3];
      if(!a?.assigned||!b?.assigned)continue;
      for(const [axis,nBefore] of full[i].axes){
        const nNow=full[i+3].axes.get(axis)||0,prior=a.axes.get(axis)||0,observed=b.axes.get(axis)||0;
        const otherPrior=nBefore-prior,otherCurrent=nNow-observed;
        if(otherPrior<=0||otherCurrent<=0)continue;
        family.eligibleTests++;
        if(!observed)continue;
        const p=fisherTail(logFact,prior,observed,nBefore,nNow);
        // p > .05 cannot lower a BY-adjusted value below .05. Its test still enters the family.
        if(p>0.05)continue;
        const expected=prior*otherCurrent/otherPrior;
        tested.push({unit,axis,w:{end:years[i+5],prior,observed,otherPrior,otherCurrent,
          unitPapersPrior:a.papers,unitPapersCurrent:b.papers,expected,excess:observed-expected,
          conditionalExpected:(prior+observed)*nNow/(nBefore+nNow),p}});
      }
    }
    if(family.eligibleTests>start)family.units++;
  }
  const eligibleTests=byLevel.school.eligibleTests+byLevel.department.eligibleTests;
  let harmonic=0,q=1;
  for(let i=1;i<=eligibleTests;i++)harmonic+=1/i;
  tested.sort((a,b)=>a.w.p-b.w.p);
  const hits=[];
  for(let i=tested.length-1;i>=0;i--){
    const entry=tested[i],w=entry.w;
    q=Math.min(q,w.p*eligibleTests*harmonic/(i+1));
    if(q<=0.05&&w.observed>w.prior&&w.excess>0){w.q=q;hits.push(entry);}
  }
  const axisNames=new Map(model.axes.map(a=>[a.id,a.label])),sequences=new Map(),periods=[];
  hits.sort((a,b)=>a.w.end-b.w.end);
  for(const {unit,axis,w} of hits){
    const {rows,...info}=unit,key=JSON.stringify([unit.level,unit.code,unit.dept,axis]);
    let interval=sequences.get(key);
    if(!interval||interval.endEnd+1!==w.end){
      interval={...info,axis,axisLabel:axisNames.get(axis),annual:rows.map(r=>r?(r.get(axis)||0):null),startEnd:w.end,windows:[],peak:w};
      sequences.set(key,interval);periods.push(interval);byLevel[unit.level].periods++;
    }
    interval.windows.push(w);interval.endEnd=w.end;
    if(w.excess>interval.peak.excess)interval.peak=w;
    byLevel[unit.level].significantWindows++;
  }
  periods.sort((a,b)=>b.peak.excess-a.peak.excess||a.code.localeCompare(b.code)||String(a.dept||'').localeCompare(b.dept||'')||a.axis-b.axis||a.startEnd-b.startEnd);
  return {years,method,sample,selection,eligibleTests,byLevel,periods,campuses:activeCampuses.size,papers:logFact.length-1,
    axes:new Set(national.flatMap(r=>[...r.keys()].filter(id=>id>0))).size};
}
