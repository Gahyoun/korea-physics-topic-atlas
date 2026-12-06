"""Measure topic-specific structural and semantic movement using only aggregate outputs.
Usage python name_probe.py ATLAS_DIRECTORY NEW_OUTPUT_DIRECTORY
"""
import os,re,sys,json
from collections import Counter,defaultdict
from pathlib import Path
for k in ('VECLIB_MAXIMUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
import numpy as np,pyarrow.parquet as pq
from signals import flags,clean

AI=re.compile(r'\b(?:artificial intelligence|machine learning|reinforcement learning|deep learning|neural networks?|large language models?|support vector machines?)\b|인공\s*지능|머신\s*러닝|기계\s*학습|딥\s*러닝|신경망')
SEC=re.compile(r'\b(?:cryptograph\w*|cryptanalys\w*|cryptosystems?|encryption|ciphers?|public key|information security|cyber\s?security|malware|blockchain)\b|암호|사이버\s*보안|정보\s*보안')
AFF=re.compile(r'\bdepartment of\b|\bdept\.? of\b|\buniversity of\b|affiliation\b|\be-mail\b|@|대학교|교신저자',re.I)
def markers(s):
 d=flags(s)
 return dict(semi=d['semi'],data=d['data'],combined=d['data'] or d['info'],
             AI=bool(AI.search(clean(s))),security=bool(SEC.search(clean(s))))
def aim(s):
 if '데이터' in s:return 'data'
 if '인공지능' in s or 'AI' in s:return 'AI'
 if '보안' in s or '암호' in s:return 'security'
def unit(a):return a/np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1.e-12)
def read_coh(root):
 phy=json.loads((root/'history.json').read_text());cases=[];controls=defaultdict(list);by=defaultdict(lambda:defaultdict(set))
 info={'0000003-physics':(2024,'semi',2014,2025),'0000028-physics':(2024,'semi',2014,2025),
       '0000063-physics':(2025,'semi',2020,2025),'0000011-physics':(2022,'semi',2014,2023),
       '0000008-physics':(2021,'combined',2014,2025)}
 for r in pq.read_table(root/'papers.parquet').to_pylist():
  if r['track']=='physics' and r['year']<2026:by[r['lineage']][r['year']].add(r['wid'])
 for q in phy:
  l=q['lineage']
  if q['track']!='physics':continue
  years={r['year']:r['dept_ko'] for r in q['years'] if r['year']<2026}
  if len(years)==12 and set(years.values())=={'물리학과'}:controls['physics'].append(dict(school=q['school'],works=by[l]))
  if l in info:
   t,label,low,high=info[l]
   cases.append(dict(field='physics',school=q['school'],year=t,label=label,old=years[t-1],new=years[t],low=low,high=high,works=by[l]))
 mc=json.loads((root/'mcs.json').read_text())
 for row in mc['cases']+mc['controls']:
  row['works']={int(y):set(v) for y,v in row['works'].items()}
  if row['year'] is None:controls[row['field']].append(row)
  elif theme:=aim(row['new']):
   row['label']=theme;cases.append(row)
 # Coauthored items cannot be used as independent reference or placebo documents.
 owner=Counter()
 for p in cases+[r for c in controls.values() for r in c]:
  owner.update(set(w for a in p['works'].values() for w in a))
 shared={w for w,n in owner.items() if n>1}
 assert all(len(c)==len(set(r['school'] for r in c)) for c in controls.values())
 return cases,controls,shared
def load(root,phy,shared):
 text='text' if phy else 'mtext';refs='phy' if phy else 'mcs'
 def rows(table):
  for batch in pq.ParquetFile(root/(table+'.parquet')).iter_batches(batch_size=2000):yield from batch.to_pylist()
 vec=[{r['wid']:r['embedding'] for r in rows(refs+str(seed)) if r['embedding']} for seed in [17,29]]
 out={};v=[[],[],[]];hits=[];yr=[]
 for row in rows(text):
  w=row['wid']
  if row['year']>2025 or w in shared or row['lang']!='en' or row['mode']!='title_abstract' or not row['embedding']:continue
  if any(w not in d for d in vec) or not row['title'] or not row['abstract_text']:continue
  s=row['title']+' '+row['abstract_text']
  if AFF.search(s):continue
  series=[row['embedding'],vec[0][w],vec[1][w]]
  if not all(np.isfinite(x).all() and np.linalg.norm(x)>0 for x in series):continue
  assert w not in out
  out[w]=len(hits);hits.append(markers(s));yr.append(row['year'])
  for x,y in zip(v,series):x.append(y)
 return out,[unit(np.array(x)) for x in v],hits,np.array(yr)
def auc(a,v):
 if not np.any(a) or a.all():return None
 _,j,n=np.unique(v,return_counts=True,return_inverse=True)
 r=(np.cumsum(n)-.5*(n-1))[j]
 p=int(sum(a))
 return float((r[a].sum()-.5*p*(p+1))/(p*(len(a)-p)))
def study(u,controls,data,late=False,exclude_others=None):
 index,views,hit,yy=data
 y0=u['year'];label=u['label'];h=np.array([q[label] for q in hit],dtype=bool)
 descriptors={k:u[k] for k in ['field','year','label','school','old','new']}
 def mapped(unit):
  out={y:sorted(set(index[w] for w in ws if w in index and (exclude_others is None or unit is u or w not in exclude_others))) for y,ws in unit['works'].items()}
  assert all(np.all(yy[j]==y) for y,j in out.items())
  return out
 c=mapped(u)
 years=[[y for y in range(st,st+3) if u['low']<=y<=min(u['high'],2025)] for st in [y0-6,y0-3,y0]]
 cis=[sum([c.get(y,[]) for y in ys],[]) for ys in years]
 desc=dict(**descriptors,years=years,n=[len(i) for i in cis],freq=[float(h[i].mean()) if i else None for i in cis])
 sel={j for j,v in enumerate(cis) if len(v)>=5}
 if 1 not in sel or len(sel)<2:return dict(**desc,reason='few_papers')
 controls=[v for v in controls if v['school']!=u['school']]
 d=[mapped(v) for v in controls]
 # Fixed case–placebo dates/count pattern. Match the distribution across calendar years.
 required={y for i in sel for y in years[i] if c.get(y)}
 support=[n for n,b in enumerate(d) if all(b.get(y) for y in required) and all(sum(len(b.get(y,[])) for y in years[i])>=5 for i in sel)]
 strata=[]
 for n,b in enumerate(d):
  for y,inds in b.items():
   if y>=y0 and not late:continue
   plus=[i for i in inds if h[i]];minus=[i for i in inds if not h[i]]
   if plus and minus:strata.append((n,y,plus,minus))
 # Leave each control university out of fitting. Each school-year has
 # identical weight across the positive and negative prototypes.
 def sufficient(pool):
  return len(set(z[0] for z in pool))>=3 and min(sum(len(r[k]) for r in pool) for k in [2,3])>=(10 if late else 20)
 def train(n):return [r for r in strata if r[0]!=n]
 support=[n for n in support if sufficient(train(n))]
 desc.update(marker_n=sum(len(r[2]) for r in strata),controls=len(support),training_schools=len(set(z[0] for z in strata)))
 if not sufficient(strata):return dict(**desc,reason='unsupported_marker')
 if len(support)<3:return dict(**desc,reason='few_controls')
 result={'LSA':{},'cite17':{},'cite29':{}}
 for model,x in zip(result,views):
  observed=[];base=[];sham=[];auc_h=[];auc_s=[]
  rng=np.random.default_rng(2025)
  for n in support:
   trainset=train(n)
   # Explicit balance across calendar years and institutions, positive and negative.
   w=[min(len(r[2]),len(r[3]),5) for r in trainset]
   proto=np.array([unit(np.average([x[r[k]].mean(0) for r in trainset],weights=w,axis=0)) for k in (2,3)])
   # A separate "old broad name" reference uses both classes in the same strata.
   generic=unit(np.average([x[r[2]+r[3]].mean(0) for r in trainset],weights=w,axis=0))
   proto=np.vstack([proto,generic])
   line=proto[0]-proto[1]
   assert np.linalg.norm(line)>0
   # Held-out pre-period school diagnostics, each paper predicted only once.
   before=[i for y,items in d[n].items() if (late or y<y0) for i in items]
   auc_h.extend(h[before]);auc_s.extend(x[before]@line)
   z=np.zeros((3,3));v=z.copy();m=np.zeros((3,1000))
   for j in sorted(sel):
    z[j]=x[cis[j]].mean(0)@proto.T
    for y in years[j]:
     size=len(c.get(y,[]))
     if not size:continue
     vals=x[d[n][y]]@proto.T
     v[j]+=size/len(cis[j])*vals.mean(0)
     # Placebo: same number of papers as the case in each year, sampled with replacement.
     m[j]+=rng.choice(vals[:,0]-vals[:,1],(1000,size)).sum(1)/len(cis[j])
   observed.append(z);base.append(v);sham.append(m)
  ah=np.array(auc_h,dtype=bool)
  row=result[model]
  row.update(auc=auc(ah,auc_s),heldout_n=len(ah),heldout_pos=int(ah.sum()))
  o=np.mean(observed,axis=0);q=np.mean(base,axis=0);p=np.array(sham)
  row['levels']=[float(o[i,0]-o[i,1]) if i in sel else None for i in range(3)]
  for j,tag in enumerate(('before','after')):
   if j not in sel or j+1 not in sel:continue
   delta=o[j+1]-o[j];d0=q[j+1]-q[j];v=delta-d0
   shift=delta[0]-delta[1];null=d0[0]-d0[1];net=shift-null
   distribution=(p[:,j+1]-p[:,j]).flatten()-null
   low,high=np.quantile(distribution,[.025,.975])
   row[tag]=dict(positive=float(delta[0]),negative=float(delta[1]),positive_net=float(v[0]),negative_net=float(v[1]),
    generic=float(delta[2]),generic_net=float(v[2]),vs_generic=float(v[0]-v[2]),
    shift=float(shift),base=float(null),net=float(net),lo=float(low),hi=float(high),percentile=float(np.mean(distribution<net)*100))
   assert np.isclose(row[tag]['net'],v[0]-v[1])
 return dict(**desc,reason='ok',models=result)
def main(root,out):
 root=Path(root);out=Path(out);out.mkdir(parents=True,exist_ok=False)
 cases,ctrl,shared=read_coh(root)
 results=[];extras={}
 for phy in [True,False]:
  db=load(root,phy,shared)
  for u in cases:
   if (u['field']=='physics')!=phy:continue
   s=study(u,ctrl[u['field']],db);results.append(s)
   if u['school']=='국민대학교':
    extras['security']=study(u,ctrl['math'],db,late=True)
   print(u['school'],s['reason'],s['n'],s.get('controls'),flush=True)
 case=next(x for x in cases if x['school']=='강원대학교')
 extras['Kangwon']=study(case,ctrl['physics'],load(root,True,set()),exclude_others=shared)
 r=dict(extras=extras,n_shared=len(shared),controls={field:len(c) for field,c in ctrl.items()},rows=results)
 (out/'name_stats.json').write_text(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main(*sys.argv[1:])
