"""Aggregate decomposition. Use cohort.py, name_probe.py and signals.py in same directory.
Usage: python individual.py ATLAS NATIONAL.DUCKDB NEW_DIR
"""
from name_probe import *
from cohort import campus_variants,location_ok,labels,eng,norm,ident_sql
import duckdb
def people(root,nat):
 fam={j['lineage']:j for j in json.loads((root/'history.json').read_text()) if j['track']=='physics'}
 tags={l:labels(l,r,r['years']) for l,r in fam.items()}
 con=duckdb.connect(nat,config={'threads':3},read_only=True)
 target=['0000003-physics','0000008-physics','0000011-physics','0000028-physics','0000063-physics']
 c=con.execute(f"""select distinct k.wid,k.lineage,k.year,b.idx,i.person_id,u.label,a.raw,a.school,a.parent_basis
 from read_parquet({ident_sql(root/'papers.parquet')}) k join bridge b using(wid) 
 join addresses a on a.addr=b.addr join units u on u.addr=a.addr
 left join identities i on i.wid=b.wid and i.idx=b.idx and i.identity_basis='koad_pair'
 where k.lineage in {tuple(target)} and k.year<2026 and k.year=a.year and not a.clinical 
 and u.label is not null and u.kind in ('science_unit','dictionary_department')""")
 fields=[a[0] for a in c.description];person=defaultdict(dict)
 for row in c.fetchall():
  q=dict(zip(fields,row));l=q['lineage']
  if not tags[l].intersection([eng(q['label']),norm(q['label'])]):continue
  if campus_variants(q)!=fam[l]['canonical_school'] or not location_ok(q,fam[l]):continue
  if q['parent_basis'] not in ['raw_school','concordant','seoul_resolved']:continue
  if re.search('physics education|physical education|physics teaching|물리교육|graduate school of education',q['raw'],re.I):continue
  key=(fam[l]['school'],q['wid'])
  if q['idx'] in person[key]:assert person[key][q['idx']]==q['person_id']
  person[key][q['idx']]=q['person_id']
 con.close()
 return person
def assigned(ix,source,remove):
 return {y:sorted(ix[w] for w in ws if w in ix and w not in remove) for y,ws in source.items()}
def prototype(u,ctrl,db,shared,keep):
 ix,xx,markers,yy=db;t=u['year'];flag=np.array([z[u['label']] for z in markers],dtype=bool)
 C=assigned(ix,u['works'],set() if keep else shared)
 D=[assigned(ix,c['works'],shared) for c in ctrl if c['school']!=u['school']]
 periods=[[y for y in range(y0,y0+3) if u['low']<=y<=u['high']] for y0 in (t-6,t-3,t)]
 I=[sum([C.get(y,[]) for y in ys],[]) for ys in periods]
 valid=[ys for ys,idx in zip(periods,I) if len(idx)>=5]
 eligible=[k for k,c in enumerate(D) if all(c.get(y) for ys in valid for y in ys if C.get(y)) and all(sum(len(c.get(y,[])) for y in ys)>=5 for ys in valid)]
 train=[]
 for k,dept in enumerate(D):
  for y,J in sorted(dept.items()):
   if y<t and len(J)>=2:
    P=[j for j in J if flag[j]]
    M=[j for j in J if not flag[j]]
    if P and M:train.append((k,min(5,len(P),len(M)),P,M))
 scores=[]
 for x in xx:
  axes=[]
  for k in eligible:
   ps=[row for row in train if row[0]!=k]
   assert len(set(r[0] for r in ps))>=3 and min(sum(len(r[d]) for r in ps) for d in (2,3))>=20
   weight=[q[1] for q in ps]
   plus,minus=[unit(np.average([x[row[d]].mean(0) for row in ps],axis=0,weights=weight)) for d in (2,3)]
   axes.append(plus-minus)
  scores.append(x@np.mean(axes,axis=0))
 return I[1:],np.array(scores).T

def run_case(inds,scores,school,key,owners,rng):
 # unknown aggregates all author positions without direct KOAD keys
 frac=[]
 for ws in inds:
  lst=[]
  for j in ws:
   ids=list(owners[school,key[j]].values()) or [None]
   count=Counter(ids)
   lst.append({p:n/len(ids) for p,n in count.items()})
  frac.append(lst)
 groups=[set().union(*(set(r)-{None} for r in arr)) for arr in frac]
 both=groups[0]&groups[1];only=groups[0]^groups[1]
 labels=sorted(both)+sorted(only)+[None]
 # Positive paper reweighting holds support of observed people fixed.
 def estimate(win):
  freq=np.array([[q.get(p,0.) for p in labels] for q in frac[win]])
  assert np.allclose(freq.sum(1),1.)
  n=len(freq)
  boot=np.vstack([np.ones((1,n)),rng.exponential(1.,(1500,n))])
  boot/=boot.sum(1,keepdims=True)
  W=boot@freq
  U=np.stack([boot@(freq*column[:,None]) for column in scores[inds[win]].T],-1)
  return W,U
 w0,u0=estimate(0);w1,u1=estimate(1);m=len(both)
 s0=u0[:,:m]/w0[:,:m,None];s1=u1[:,:m]/w1[:,:m,None]
 A=u0.sum(1);B=u1.sum(1);middle=(A+B)/2
 within=((w0[:,:m,None]+w1[:,:m,None])/2*(s1-s0)).sum(1)
 mix=((w1[:,:m,None]-w0[:,:m,None])*((s1+s0)/2-middle[:,None,:])).sum(1)
 other=u1[:,m:]-u0[:,m:]-(w1[:,m:,None]-w0[:,m:,None])*middle[:,None,:]
 change=B-A;unknown=other[:,-1]
 visible=other[:,:-1].sum(1)
 assert np.allclose(change,within+mix+unknown+visible)
 tensor=np.stack([change,within,mix,visible,unknown],axis=1)
 return tensor,dict(n=[len(win) for win in inds],slots=[1-w0[0,-1],1-w1[0,-1]],
     covered=[sum(any(p is not None for p in q) for q in win) for win in frac],both=both,oneside=only)
def report_data(root,national,check=None):
 u,c,sh=read_coh(root);db=load(root,True,set());own=people(root,national)
 key={i:a for a,i in db[0].items()};out={}
 checks={x['school']:x for x in json.loads(Path(check).read_text())['rows']} if check else None
 for keep,title in [(False,'primary'),(True,'shared')]:
  rng=np.random.default_rng(2736)
  tensors=[];rows=[];allrows=[]
  for case in u:
   if case['field']!='physics':continue
   I,V=prototype(case,c['physics'],db,sh,keep)
   m,q=run_case(I,V,case['school'],key,own,rng);allrows.append(q)
   if checks and not keep:
    known=checks[case['school']]['models']
    for j,k in enumerate(['LSA','cite17','cite29']):assert np.isclose(m[0,0,j],known[k]['after']['shift'])
   if case['label']=='semi':rows.append(q);tensors.append(m)
  a=np.mean(tensors,axis=0)
  both=set.union(*[r['both'] for r in rows])
  one=set.union(*[r['oneside'] for r in rows])
  assert len(both)>=5 and len(one)>=5
  def coverage(rs):
   return dict(n=np.sum([r['n'] for r in rs],0).tolist(),fraction=np.mean([r['slots'] for r in rs],axis=0).tolist(),covered=np.sum([r['covered'] for r in rs],0).tolist())
  out[title]=dict(n_both=len(both),n_one=len(one),semi=coverage(rows),all5=coverage(allrows),
                 estimate=a[0].T.tolist(),lo=np.quantile(a[1:],.025,axis=0).T.tolist(),hi=np.quantile(a[1:],.975,axis=0).T.tolist())
 return out
def main(folder,national,out,check=None):
 data=report_data(Path(folder),national,check)
 out=Path(out);out.mkdir(parents=True,exist_ok=False)
 (out/'summary.json').write_text(json.dumps(data,indent=2))
if __name__=='__main__':main(*sys.argv[1:])
