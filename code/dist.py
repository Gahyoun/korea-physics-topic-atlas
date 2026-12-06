"""Distances to stable schools, finite-sample correction & longitudinal contrasts."""
from network import *
from collections import defaultdict
from threadpoolctl import threadpool_limits
threadpool_limits(1)
def rows(D,name): return pq.read_table(D/(name+'.parquet')).to_pylist()
primary={3:(2024,'반도체',2014),8:(2021,'데이터정보',2014),11:(2022,'반도체응용',2014),28:(2024,'반도체',2014),63:(2025,'반도체',2020)}
def physics(D):
 wp=defaultdict(lambda:defaultdict(list))
 for p in rows(D,'papers'):
  wp[p['lineage']][str(p['year'])].append(p['wid'])
 cases=[];peers=[]
 for h in json.loads((D/'history.json').read_text()):
  if h['track']!='physics':continue
  i=h['lineage'];code=int(h['campus']);a={p['year']:p['dept_ko'] for p in h['years'] if p['year']<2026}
  if not a:continue
  d=dict(school=h['school'],field='phy',id=i,low=min(a),high=max(a),works=wp[i],category='고전 명칭',old='물리학과')
  if code in primary and i.endswith('-physics'):
   y,term,low=primary[code];assert term in a[y]
   d.update(year=y,new=a[y],low=low);cases.append(d)
  elif len(a)==12 and set(a.values())=={'물리학과'}:peers.append(d)
 return dict(cases=cases,controls=peers)
def norm(a):return a/np.linalg.norm(a,axis=-1,keepdims=True)
def dot(a,b):return (a*b).sum(-1)
def distance(a,b):return 1-dot(norm(a),norm(b))
def load(D,key):
 x=[r for r in rows(D,key) if r['embedding'] is not None and ('lang' not in r or (r['lang']=='en' and r['mode']=='title_abstract'))]
 return {r['wid']:v for r,v in zip(x,norm(np.array([r['embedding'] for r in x])))}
def wid(d,start,end,V,banned={}):
 return sorted({w for y in range(start,end+1) for w in d['works'].get(str(y),[]) if w in V and w not in banned})
def interval(a):
 v=a[0];dev=a[1:]-np.mean(a[1:])
 return [float(v),*map(float,v+np.quantile(dev,[.025,.975]))]
def study(data,V,seed=37):
 result=[];vectors={}
 for d in data['cases']:
  rng=np.random.default_rng(seed)
  y=d['year'];lo=d['low'];hi=min(d['high'],2025)
  wins=[(k,y+k,min(y+k+1,hi)) for k in range(-6,10,2) if y+k>=lo and y+k<=hi]
  # comparison schools remain fixed from first to last window; remove shared works between any two.
  W={k:wid(d,a,b,V) for k,a,b in wins}
  if len(W.get(-2,[]))<5 or len(W.get(0,[]))<5:continue
  c=[u for u in data['controls'] if u['field']==d['field'] and u['school'].split('(')[0]!=d['school'].split('(')[0]]
  assert len(c)==len(set(u['school'] for u in c))
  banned=set(wid(d,lo,hi,V)) | {w for w,n in Counter(w for u in c for w in wid(u,lo,hi,V)).items() if n>1}
  wins=[(k,a,b) for k,a,b in wins if len(W[k])>=5]
  peers=[u for u in c if all(len(wid(u,a,b,V,banned))>=5 for k,a,b in wins)]
  if len(peers)<4:continue
  stats={};raw={};stores={}
  meta={k:d[k] for k in ('school','field','id','category','year','new','old')}
  for t,a,b in wins:
   def draws(ls):
    xx=np.asarray([V[w] for w in ls],float)
    n=len(ls);avg=xx.mean(0)
    counts=rng.multinomial(n,np.full(n,1/n),size=399)
    mu=np.vstack([avg,counts@xx/n])
    return mu,(1-dot(mu,mu))/(n-1)
   U,eu=draws(W[t])
   draws0=[draws(wid(p,a,b,V,banned)) for p in peers]
   vs=np.stack([x[0] for x in draws0]);ev=np.stack([x[1] for x in draws0])
   # each comparator and focal group share an identical leave-one-comparator-out anchor
   gs=(vs.sum(0,keepdims=True)-vs)/(len(vs)-1)
   DU=dot(U-gs,U-gs)-eu;DP=dot(vs-gs,vs-gs)-ev
   raw[t]=(DU-DP).mean(0)
   # Comparable distances in cosine units after equal-size sampling (each pair has same n).
   delta=[]
   for j,u in enumerate(peers):
    l=wid(u,a,b,V,banned);m=min(10,len(l),len(W[t]))
    def calc(keys):
     Z=np.array([V[w] for w in keys])
     S=Z[np.array([rng.choice(len(Z),m,replace=False) for _ in range(100)])].mean(1)
     return distance(S,gs[j,0]).mean()
    delta.append(calc(W[t])-calc(l))
   stats[t]=dict(a=a,b=b,n=len(W[t]),dist=float(distance(U[0],vs[:,0].mean(0))),cosgap=float(np.mean(delta)),excess=interval(raw[t]))
   stores[str(t)]=dict(identity=U[0].tolist(),generic=vs[:,0].mean(0).tolist(),residual=(U[0]-vs[:,0].mean(0)).tolist())
  for t in stats:
   stats[t]['change']=interval(raw[t]-raw[-2])
   if t-2 in stats:stats[t]['step']=interval(raw[t]-raw[t-2])
  result.append(dict(**meta,ref=[p['school'] for p in peers],windows=stats))
  vectors[d['id']]=stores
 return result,vectors
if __name__=='__main__':
 os.umask(0o077)
 D=Path(sys.argv[1])
 pool=physics(D);mcs=json.loads((D/'mcs.json').read_text())
 for key in ('phy17','mcs17','phy29','mcs29','text','mtext'):
  res,v=study(mcs if key.startswith('m') else pool,load(D,key))
  print(key,len(res),flush=True)
  (D/(key+'_dist.json')).write_text(json.dumps(res,ensure_ascii=False))
  (D/(key+'_vectors.json')).write_text(json.dumps(v,ensure_ascii=False))
