"""Second-order walks on weighted bibliographic coupling, fixed across years."""
import os,sys,json,sqlite3,zlib
for k in ('VECLIB_MAXIMUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='2'
import numpy as np,pyarrow as pa,pyarrow.parquet as pq
import scipy.sparse as ss
from sklearn.preprocessing import normalize
from pathlib import Path
from collections import Counter
def records(directory):
 out={}
 with sqlite3.connect(str(directory/'source'/'references.sqlite')) as c:
  for blob, in c.execute('select documents from batches'):
   for row in json.loads(zlib.decompress(blob)):
    sid=(row['primary_location'] or {}).get('source') or {}
    work=row['id'].split('/')[-1]
    out[work]=(sid.get('id','').split('/')[-1],sorted({item.split('/')[-1] for item in row['referenced_works']}-{work}),sid)
 return out
def ref_index(refs):
 count=Counter(q for r in refs for q in r)
 voc={w:i for i,w in enumerate(sorted(w for w,n in count.items() if n>=2))}
 return voc,np.array([1+np.log((1+len(refs))/(1+count[w])) for w in voc],np.float32)
def array(refs,voc,idf):
 cols=[];ptr=[0]
 for r in refs:
  cols.extend(sorted(set(voc[w] for w in r if w in voc)));ptr.append(len(cols))
 return normalize(ss.csr_matrix((idf[cols],cols,ptr),shape=(len(refs),len(voc))))
def nearest(z,x,self=False):
 ptr=[0];data=[];ids=[]
 for s in range(0,z.shape[0],500):
  a=(z[s:s+500]@x.T).tocsr()
  for i in range(a.shape[0]):
   j=slice(*a.indptr[i:i+2]);v=a.data[j];ix=a.indices[j]
   if self:v[ix==i+s]=0
   top=np.lexsort((ix,-v))[:20];top=top[v[top]>0]
   data.extend(v[top]);ids.extend(ix[top]);ptr.append(len(data))
 return ss.csr_matrix((np.array(data,np.float32),ids,ptr),shape=(z.shape[0],x.shape[0]))
def walks(G,seed):
 # For p=1, q=0.5, reject half the candidates that return or are adjacent to the previous vertex.
 import random,bisect
 rng=random.Random(seed)
 paths=[]
 adj=[];neighbors=[];cdf=[]
 order=list(range(G.shape[0]));tokens=list(map(str,order))
 for i in order:
  sl=slice(*G.indptr[i:i+2]);neighbors.append(G.indices[sl].tolist());adj.append(set(neighbors[-1]))
  cdf.append(np.cumsum(G.data[sl],dtype=float).tolist())
 for _ in range(6):
  rng.shuffle(order)
  for start in order:
   prev=None;cur=start;seq=[tokens[cur]]
   for _ in range(15):
    while True:
     j=neighbors[cur][bisect.bisect(cdf[cur],rng.random()*cdf[cur][-1])]
     if prev is None or (j!=prev and j not in adj[prev]) or rng.random()<.5:break
    seq.append(tokens[j]);prev,cur=cur,j
   paths.append(seq)
 return paths
def fit(folder,manifest,seed,target):
 from gensim.models import Word2Vec
 db=records(folder)
 w=sorted(set(pq.read_table(manifest,columns=['wid']).column(0).to_pylist()))
 refs=[db.get(k,('',[]))[1] for k in w]
 voc,idf=ref_index(refs)
 x=array(refs,voc,idf)
 a=nearest(x,x,True);a=a.maximum(a.T).tocsr()
 count,ix=ss.csgraph.connected_components(a,directed=False)
 keep=np.where(ix==np.argmax(np.bincount(ix)))[0]
 graph=a[keep,:][:,keep]
 meta=dict(works=len(w),matched=sum(i in db for i in w),withrefs=sum(bool(i) for i in refs),links=sum(map(len,refs)),shared=len(voc),components=count,embedded=len(keep),edges=graph.nnz//2)
 print(meta,flush=True)
 paths=walks(graph,seed)
 m=Word2Vec(sentences=paths,sg=1,min_count=1,vector_size=64,window=4,negative=5,epochs=3,sample=0,workers=1,seed=seed)
 vectors=normalize(m.wv[list(map(str,range(len(keep))))])
 assert np.isfinite(vectors).all()
 t=pa.table(dict(wid=[w[i] for i in keep],embedding=pa.FixedSizeListArray.from_arrays(pa.array(vectors.ravel()),64)))
 pq.write_table(t,target)
 Path(target).with_suffix('.json').write_text(json.dumps(meta,indent=2))
if __name__=='__main__':
 os.umask(0o077)
 fit(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]),sys.argv[4])
