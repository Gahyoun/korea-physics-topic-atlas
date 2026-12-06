"""Cosine Lloyd iterations with seeded kmeans++ starts. Fixed centers for held-out rows."""
from network import *
from sklearn.cluster import kmeans_plusplus
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics import adjusted_rand_score
from threadpoolctl import threadpool_limits
threadpool_limits(2)
def fit(x,k,seed):
 centers=kmeans_plusplus(x,k,random_state=seed)[0]
 for it in range(80):
  prod=x@centers.T;y=prod.argmax(axis=1)
  cs=normalize(np.stack([x[y==c].mean(axis=0) for c in range(k)]))
  if np.max(abs(cs-centers))<1.e-5:break
  centers=cs
 return centers
def run(D):
 data=pq.read_table(D/'text.parquet').to_pylist()
 titles={p['wid']:p['title'] or '' for p in data}
 conditions={p['wid'] for p in data if p['year']<2026}
 def get(name):
  if name.startswith('phy'):return {r['wid']:r['embedding'] for r in pq.read_table(D/(name+'.parquet')).to_pylist() if r['wid'] in conditions}
  return {r['wid']:r['embedding'] for r in data if r['wid'] in conditions and r['mode']=='title_abstract' and r['lang']==name and r['embedding'] is not None}
 groups={};values={}
 for tag in ['en','phy17','phy29']:
  emb=get(tag)
  keys=sorted(emb)
  x=normalize(np.array([emb[k] for k in keys],np.float32))
  K=16
  a=fit(x,K,31);b=fit(x,K,43)
  y=(x@a.T).argmax(1)
  ari=adjusted_rand_score(y,(x@b.T).argmax(1))
  values[tag]=[len(x),ari]
  np.save(D/(tag+'_centers.npy'),a)
  if tag=='phy29':
   assert keys==first
   values['network_seed_ARI']=adjusted_rand_score(y,firsty)
   break
  if tag=='phy17':first=keys;firsty=y
  cv=CountVectorizer(token_pattern=r'(?u)\b[a-z][a-z]+\b',stop_words='english',binary=True,ngram_range=(1,2),min_df=15,max_df=.5)
  t=cv.fit_transform([titles[k] for k in keys])
  words=cv.get_feature_names_out();tot=np.asarray(t.sum(axis=0)).ravel()
  groups[tag]=[]
  for k in range(K):
   ct=np.asarray(t[y==k].sum(axis=0)).ravel()
   n=sum(y==k)
   rank=(ct+.01)**.66*np.log((ct+.01)/n*len(keys)/tot)
   top=words[rank.argsort()[::-1][:18]].tolist()
   print(tag,k,n,', '.join(top[:10]),flush=True)
   groups[tag].append(top)
 (D/'terms.json').write_text(json.dumps(groups))
 (D/'cluster_audit.json').write_text(json.dumps(values))
if __name__=='__main__':run(Path(sys.argv[1]))
