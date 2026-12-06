"""Unit appearances in the atlas. Run in restricted workspace.
python lab_analysis.py NATIONAL_DUCKDB COHORT_DIR NEW_DIR [VECTORS: parquet(wid, embedding) or npz(wid,x)]
Only aggregate scores/group tensors are saved. No identity keys, byline text or papers.
"""
from lab_inputs import prep,vectors
import re,collections as co,sys,os,math,json
from pathlib import Path
import numpy as np
def reviewed_group_names():
 return {('서울대학교','institute of applied physics'),('충남대학교','institute of quantum systems')}
L=np.linalg.norm
def unit(a):return a/max(L(a),1e-12)
def near(t,s):
 a=set(t.split());b=set(s.split())
 return len(a&b)/max(len(a|b),1)>=.7
def stats(rows,field):
 # Crossed cluster-resampling weights for unit, case and control.
 arr=np.array([r[field] for r in rows],float)
 seed=np.random.default_rng(1729)
 dims=['p','c','g']
 W=np.ones((4000,len(rows)))
 for key in dims:
  group=sorted(set(r[key] for r in rows));loc={g:k for k,g in enumerate(group)}
  W*=seed.exponential(1.,(len(W),len(group)))[:,[loc[r[key]] for r in rows]]
 return [float(np.mean(arr)),*map(float,np.quantile((W@arr)/W.sum(1),[.025,.975]))]
def accounting(items):
 return dict(n=len(items),persons=len({r['p'] for r in items}),controls=len({r['c'] for r in items}),groups=len({r['g'] for r in items}))
def summarize(rows):
 if min(len({x['p'] for x in rows}),len({x['c'] for x in rows}))<5:return None
 out=accounting(rows)
 for k in ('tr','ct','dif','cosdif','case_size','control_size','prefit','pre_gap'):
  out[k]=stats(rows,k)
 out.update(same=sum(q['same'] for q in rows),median_ref=float(np.median([q['refs'] for q in rows])),
            diff_positive=float(np.mean([r['dif']>0 for r in rows])))
 return out
def panel(national,cohort,out,vecfile=None):
 os.umask(0o077);out=Path(out);out.mkdir(exist_ok=False,parents=True)
 db,physics,history,direct,names,events,groups,exclude=prep(national,cohort)
 ids,x,year,ref=vectors(db,vecfile)
 fields=dict(db.execute("""select distinct a.wid,t.subfield from paper_set a join n.papers p using(wid)
   join n.topics t using(topic) where t.subfield is not null""").fetchall())
 alln=db.execute("select count(distinct wid) from scope").fetchone()[0]
 db.close()
 # Calendar correction is shared by units, before/after cases and controls.
 center=np.array([np.mean(x[(year==t)&ref],axis=0) if any((year==t)&ref) else np.zeros(x.shape[1]) for t in range(2014,2026)])
 z=x-center[year-2014]
 def ix(ws):return sorted(ids[w] for w in ws if w in ids)
 data={}
 for (p,l),annual in sorted(physics.items()):
  for t in range(2017,2024):
   a,b=[set.union(*[annual.get(i,set()) for i in range(y,y+3)]) for y in (t-3,t)]
   b0,b1=ix(a),ix(b)
   if min(len(b0),len(b1))<2:continue
   # Each author-trajectory stays in a single department family.
   data[p,l,t]=dict(prev=z[b0].mean(0),post=z[b1].mean(0),a=a,b=b,idx=(b0,b1))
 available=co.defaultdict(list)
 exposed=set(p for p,l,g,t in events)
 for p,l,t in sorted(data):
  if p in exposed:continue # keep case/control roles disjoint across all events
  if any(t-3<=min(yy)<=t+2 for yy in history[p].values()):continue
  available[t].append((p,l))
 per=co.defaultdict(set)
 for p,l,g,t in events:per[g].add(p)
 omit={g:set.union(*[exclude[p] for p in pp]) for g,pp in per.items()}
 matched=co.defaultdict(list);used=co.defaultdict(set);once=set();funnel=co.Counter()
 # Deterministic order. A control may be reused between different units,
 # but never between two cases for the same unit.
 for p,l,g,t in sorted(events,key=lambda e:(e[3],e[0],e[1],e[2])):
  if not (a:=data.get((p,l,t))):continue
  funnel['two_sides']+=1
  if any(min(h)<t and near(label,g[1]) for label,h in history[p].items()):continue
  if (p,g) in once:continue
  once.add((p,g));funnel['nonalias']+=1
  refw=groups[g]-omit[g]
  I=ix(refw)
  if len(I)<10:continue
  funnel['group_reference']+=1
  choices=[]
  caseunit=unit(a['prev'])
  for c,k in available[t]:
   if c in used[g] or g[1] in history[c]:continue
   b=data[c,k,t]
   if (a['a']|a['b']) & exclude[c] or (b['a']|b['b']) & exclude[p]:continue
   prefit=float(caseunit@unit(b['prev']))
   ratio=abs(math.log(len(a['idx'][0])/len(b['idx'][0])))
   dist=1-prefit+.03*ratio+.05*(l!=k)
   choices.append((dist,c,k,prefit))
  if not choices:continue
  _,c,k,prefit=min(choices)
  used[g].add(c);funnel['matched']+=1
  b=data[c,k,t]
  repeated=len([q for q in range(t,t+3) if direct[p,l,g].get(q)])>=2
  multi=len({s for s,yy in history[p].items() if min(yy)==t})>1
  matched[g].append(dict(a=a,b=b,c=c,p=p,same=k==l,prefit=prefit,t=t,g=g,repeated=repeated,multi=multi))
 rows=[];earlier=[];lagged=[];named=[];tensors=[];atlas=[];halves=[];bkcount=0
 for g,events_ in sorted(matched.items()):
  labs=groups[g]-omit[g]-set.union(*[exclude[r['c']] for r in events_])
  I=ix(labs)
  if len(I)<10:continue
  axisraw=np.mean(z[I],axis=0)
  if L(axisraw)<1e-9:continue
  axis=unit(axisraw)
  rng=np.random.default_rng(2763)
  half=[]
  for rep in range(100):
   left,right=np.array_split(rng.permutation(I),2)
   half.append(float(unit(z[left].mean(0))@unit(z[right].mean(0))))
  halves.append(float(np.mean(half)))
  bkcount+=int(bool(re.search(r'bk\s*21|사업단',g[1])))
  atlas_docs=[j for j in I if ref[j]]
  members=[]
  for e in events_:
   a,b=e['a'],e['b'];t=e['t']
   if set.union(a['a'],a['b'],b['a'],b['b']) & labs:raise RuntimeError('reference paper overlap')
   def values(axis,n,i1=None,j1=None):
    a0=a['prev'];a1=a['post'] if i1 is None else z[i1].mean(0)
    b0=b['prev'];b1=b['post'] if j1 is None else z[j1].mean(0)
    u,v=a1-a0,b1-b0
    return dict(**e,tr=float(u@axis),ct=float(v@axis),dif=float((u-v)@axis),
      cosdif=float((unit(a1)-unit(a0)-unit(b1)+unit(b0))@axis),
      case_size=float(L(u)),control_size=float(L(v)),pre_gap=float((a0-b0)@axis),
      tensor=np.array([a0,a1,b0,b1]),refs=n)
   entry=values(axis,len(I));members.append(entry);rows.append(entry)
   if len(atlas_docs)>=10:atlas.append(values(unit(z[atlas_docs].mean(0)),len(atlas_docs)))
   prev=[j for j in I if year[j]<t]
   if len(prev)>=10:earlier.append(values(unit(z[prev].mean(0)),len(prev)))
   ai=[i for i in a['idx'][1] if year[i]>t]
   bi=[i for i in b['idx'][1] if year[i]>t]
   if min(len(ai),len(bi))>=2:lagged.append(values(axis,len(I),ai,bi))
  if min(len({r['p'] for r in members}),len({r['c'] for r in members}))<5:continue
  institution=g[0];name=sorted(names[g],key=lambda s:(-names[g][s],s))[0]
  # Identification guard. Suppress group labels not already known to be free of
  # eponyms, email fragments, researcher bylines and contact details.
  if (institution,name) not in reviewed_group_names():continue
  tensor=np.mean([e['tensor'] for e in members],axis=0)
  shift=tensor[1]-tensor[0]-(tensor[3]-tensor[2])
  M=summarize(members)
  assert np.isclose(float(shift@axis),M['dif'][0])
  def loo(j):
   a=members[j]['tensor'];v=a[1]-a[0]-a[3]+a[2]
   return float(unit(v)@unit(len(members)*shift-v))
  # Descriptive labels from leave-group-and-participant-out subfield directions.
  sub=co.defaultdict(set)
  held=groups[g]|omit[g]|set.union(*[exclude[r['c']] for r in events_])
  for w,field in fields.items():
   if w not in held and w in ids and ref[ids[w]]:sub[field].add(ids[w])
  scores=[]
  for field,indices in sorted(sub.items()):
   if len(indices)<200:continue
   direction=unit(z[sorted(indices)].mean(0))
   scores.append(dict(field=field,n=len(indices),axis=float(axis@direction),shift=float(unit(shift)@direction)))
  scores.sort(key=lambda r:-r['axis'])
  top=co.Counter(fields[w] for w in labs if w in ids and w in fields)
  top=sorted(((f,n) for f,n in top.items() if n>=3),key=lambda t:(-t[1],t[0]))[:3]
  named.append(dict(top_subfields=top,field_scores=scores,split_half=halves[-1],institution=institution,unit=name,refs=len(I),strength=float(L(axisraw)),
   result=M,magnitude=float(L(shift)),cos=float(unit(shift)@axis),
   loo_direction=float(np.mean([loo(j) for j in range(len(members))]))))
  tensors.append([axisraw,axis,*tensor,shift])
 unique={}
 for r in sorted(rows,key=lambda q:(q['t'],q['g'])):unique.setdefault(r['p'],r)
 subsets=dict(main=rows,atlas=atlas,prior=earlier,lagged=lagged,repeat=[e for e in rows if e['repeated']],
              single=[e for e in rows if not e['multi']],once=list(unique.values()),
              close=[e for e in rows if e['prefit']>=.5])
 result=dict(model='citation' if vecfile else 'LSA',dim=x.shape[1],coverage=dict(median_half=float(np.median(halves)) if halves else None,bk21=bool(bkcount),physics=alln,vector=int(sum(ref)),all_vectors=len(x),
  direct_ko=len({p for p,l in physics}),direct_units=len(direct),first_2017_2023=len(events),**funnel),
  results={k:summarize(v) for k,v in subsets.items()},named=named)
 if len(named):
  np.savez_compressed(out/'group_tensors.npz',tensor=np.asarray(tensors),institution=[r['institution'] for r in named],unit=[r['unit'] for r in named],
                      rows=['unit_centered_mean','unit_direction','case_before','case_after','comparison_before','comparison_after','net_shift'])
 (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
 print(result['model'],result['coverage'])
 for k,r in result['results'].items():
  if r:print(k,r['n'],r['persons'],r['controls'],r['groups'],r['dif'],r['prefit'][0],r['pre_gap'][0])
 print('named groups',len(named))
if __name__=='__main__':panel(*sys.argv[1:])
