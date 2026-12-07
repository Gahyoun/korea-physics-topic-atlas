"""Build an allowlisted anonymous atlas. The private row index is never published."""
from network import *
from signals import flags,clean
from features import normal,english
from venues import GROUP_LABELS,PUBLISHERS,journal_catalog,journal_code,scie_snapshot,venue_groups
import re,gzip,random
from collections import defaultdict
from threadpoolctl import threadpool_limits
threadpool_limits(2)
TEXT=['플라스마와 방전','별과 은하 관측','레이저와 광학','고에너지 충돌·붕괴','태양전지와 트랜지스터','표면·전자 구조','우주선과 중성미자','중력과 양자 이론','연결망과 기계학습','스핀과 자기장','발광소자와 양자점','상전이와 위상','박막과 결정 성장','세포와 생체분자','입자 모형과 암흑물질','열·자성·재료 물성']
CITE=['스핀과 자성','단층·반데르발스 소자','유기·페로브스카이트 소자','중력과 중력렌즈','에너지 저장·촉매','강유전과 발광 재료','광자와 양자 얽힘','플라스마·생체분자','광학·메타물질','입자 모형과 암흑물질','검출기와 입자 실험','위상·초전도','화합물 반도체와 박막','연결망과 임계 현상','은하·항성·적색편이','그래핀과 탄소 나노구조']
patterns={
'통계물리':r'\b(?:statistical (?:physics|mechanics)|ising|potts model|percolation|spin glass|self organized criticality|critical exponents?|universality class|fluctuation theorem|ising model|complex networks?|scale free networks?|kuramoto|brownian (?:motion|dynamics)|anomalous diffusion|stochastic thermodynamics|langevin equation|diffusion limited aggregation)\b|통계\s*(?:물리|역학)|퍼콜레이션|복잡계\s*네트워크',
'양자':r'\bquantum|양자',
'광':r'\b(?:optical|optics|photonic\w*|lasers?)\b|광학|레이저',
'전자':r'\b(?:electronics|electron transport|electron mobility|electronic (?:device|structure))|전자\s*(?:소자|구조|수송)',
'바이오':r'\b(?:biophysic\w*|biolog\w*|protein\w*|dna|rna|cancer)\b|생체|단백질',
'디스플레이':r'\b(?:displays?|oleds?|liquid crystals?|organic light emitting)\b|디스플레이|액정',
'에너지':r'\b(?:energy storage|energy harvesting|photovoltaics?|solar cells?|fuel cells?|batter(?:y|ies))\b|에너지\s*저장|태양\s*전지',
'교육':r'\b(?:education|curricul\w*|pedagog\w*|teaching|classroom\w*|teachers?|science learning|textbooks?)\b|교육|교과서|교사',
'지구물리':r'\b(?:geophysic\w*|earthquake\w*|seismic\w*|seismolog\w*|geomagnet\w*)\b|지구\s*물리|지진',
'신소재':r'\b(?:advanced materials?|novel materials?|functional materials?|metamaterials?)\b|신소재|메타물질',
'천문':r'\b(?:astronom\w*|astrophysic\w*|galax\w*|stellar|exoplanet\w*|supernova\w*)\b|천문|천체|은하',
'응용':r'\bapplied physics\b|응용\s*물리'}
ks=['반도체','나노','데이터','정보']+list(patterns)
def keyword(text):
 f=flags(text)
 plain=clean(text)
 hits=[f[j] for j in ('semi','nano','data','info')]+[bool(re.search(p,plain)) for p in patterns.values()]
 return [i for i,x in enumerate(hits) if x]
def encoded(path,data):
 path.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False))
def run(D,M,F,out,scie=None):
 out.mkdir(exist_ok=True)
 refs=records(D)
 source=str(D/'people')
 sources={s:1 for s in ['S35412551','S4210235286','S4210224030']}
 sources['S24688465']=2
 hist=json.loads((D/'history.json').read_text())
 line={u['lineage']:j for j,u in enumerate(hist)}
 units=[]
 for j,u in enumerate(hist):
  ev=[]
  for e in u['events']:
   notes=[]
   if e['earlier_date']:notes.append(e['earlier_date']+' '+e['earlier_kind'])
   if e['secondary_name']:notes.append('병존 전공명에서 관측')
   if e['since']:notes.append(e['since']+' · '+e['evidence'])
   ev.append(dict(keyword=e['term'],year=int(str(e['since'] or e['year'])[:4]),kind=(e['evidence'] if e['since'] else ('첫 공시 때 이미 있음' if e['first_year'] else '공시 첫 등장·재등장')),name=e['name'],note=' · '.join(notes)))
  units.append(dict(id=j,school=u['school'],name=u['years'][-1]['dept_ko'],track=u['track'],city=u['city'],
    history=[dict(year=y['year'],name=' / '.join(y['names_ko'])) for y in u['years']],events=ev))
 membership=defaultdict(set)
 for p in pq.read_table(D/'papers.parquet').to_pylist():membership[p['wid']].add(line[p['lineage']])
 nat={r['wid']:r for r in pq.read_table(D/'text.parquet').to_pylist()}
 assert set(nat)==set(membership)
 extra={r['wid']:r for r in map(json.loads,gzip.open(F))}
 # All extra scholarship is out-of-sample when not present in the national atlas.
 xc={r['wid']:np.asarray(r['embedding']) for r in pq.read_table(D/'phy17.parquet').to_pylist()}
 w=sorted(nat);known=sorted(xc);external=sorted(set(extra)-set(nat))
 ref0=[refs[t][1] for t in w]
 voc,idf=ref_index(ref0)
 if external:
  Z=array([[s.split('/')[-1] for s in (extra[t].get('refs') or [])] for t in external],voc,idf)
  kn=nearest(Z,array([refs[t][1] for t in known],voc,idf))
  vec=normalize(kn@np.asarray([xc[t] for t in known]))
  for j,t in enumerate(external):
   if kn.indptr[j+1]-kn.indptr[j]>=3:xc[t]=vec[j]
 categories=json.loads((D/'terms.json').read_text())
 tc,cc=np.load(D/'en_centers.npy'),np.load(D/'phy17_centers.npy')
 tvoc={k:i for i,k in enumerate(json.loads(gzip.decompress((M/'en.vocab.json.gz').read_bytes())))}
 pr=np.load(M/'en.npz');A=pr['projection'];idf=pr['idf']
 def project(t,ab):
  terms=Counter(tvoc[w] for w in english(t) if w in tvoc)
  if len(terms)<(3 if ab else 2):return None
  i=list(terms)
  x=((1+np.log(list(terms.values())))*idf[i])@A[i]
  return x if np.linalg.norm(x)>1e-8 else None
 def cluster(tag,names):
  return [dict(id=j,name=k,terms=categories[tag][j][:5]) for j,k in enumerate(names)]+[dict(id=-1,name='미분류',terms=[])]
 result=dict(units=units,clusters=cluster('en',TEXT),cclusters=cluster('phy17',CITE),keywords=ks,
             venues=dict(groups=GROUP_LABELS,journals=journal_catalog(),publishers=PUBLISHERS))
 if scie is not None:result['venues']['scie']=scie
 sequences={};count={}
 for tag,keys in [('papers',w),('focus',sorted(extra))]:
  sample=defaultdict(lambda:defaultdict(list))
  random.SystemRandom().shuffle(keys)
  row=[];nm={}
  for t in keys:
   p=nat[t] if t in nat else extra[t]
   doi=(p.get('doi') or '').lower();journal=(extra.get(t,{}).get('journal') or '').lower().strip()
   yr=int(p['year'])
   title=normal(p.get('title'));ab=normal(p.get('abstract_text') or p.get('abstract'))
   words=keyword(title+' '+ab)
   source_id,_,venue=refs.get(t,('',[],{}))
   stat=sources.get(source_id,0)
   if not stat:
    if '10.1103/physreve.' in doi or re.match(r'^physical review[. ]+e\b',journal):stat=1
    if '10.1016/j.physa.' in doi or '10.1016/s0378-4371' in doi or '10.1016/0378-4371' in doi or re.match(r'^physica a\b',journal):stat=2
   if ks.index('통계물리') in words:stat|=4
   mode=0;cid=-1
   if t in nat:
    x=p['embedding']
    if x is not None and p['lang']=='en':mode=1 if p['mode']=='title_abstract' else 2
    elif x is not None and p['lang']=='ko':mode=3 if p['mode']=='title_abstract' else 4
   else:
    use=ab and len(ab)>=60 and ab!=title
    text=title+' '+ab if use else title
    x=project(text,use) if title and not re.search('[가-힣]',text) else None
    if x is not None:mode=1 if use else 2
   if mode in (1,2):cid=int(np.argmax(tc@np.asarray(x)))
   c=int(np.argmax(cc@xc[t])) if t in xc else -1
   uu=sorted(membership[t]) if tag=='papers' else []
   exact=['exact'] if any(units[u]['track']=='physics' and any(h['year']==yr and '물리학과' in h['name'].split(' / ') for h in units[u]['history']) for u in uu) else []
   for label in (set(['all']+exact+[units[u]['track'] for u in uu]+list(map(str,uu))) if tag=='papers' else {'focus'}):
    sample[label][yr]
    if c!=-1:sample[label][yr].append(xc[t])
   record=[yr,cid,stat,mode,uu,words,c,venue_groups(venue,doi,journal,stat)]
   if tag=='papers':
    record.append(journal_code(venue,doi,journal,stat))
   nm[t]=len(row);row.append(record)
  result[tag]=row;sequences.update(sample)
  count[tag]=dict(total=len(row),text=sum(x[1]>=0 for x in row),cite=sum(x[6]>=0 for x in row),pre=sum(bool(x[2]&1)for x in row),
     physa=sum(bool(x[2]&2)for x in row),content=sum(bool(x[2]&4)for x in row),green=sum(bool(x[2])for x in row),
     first=min(x[0] for x in row),end=max(x[0] for x in row))
  encoded(D/(tag+'_index.json'),nm)
 # Classical MDS of annual centroids using Euclidean distances = centered PCA.
 anchors=np.array([np.mean(a,axis=0) for key,g in sequences.items() if key.isdigit() for y,a in g.items() if y<2026 and len(a)>=5])
 center=anchors.mean(0);_,s,Q=np.linalg.svd(anchors-center,full_matrices=False)
 pc=Q[:2]
 for q in pc:
  if q[np.argmax(abs(q))]<0:q*=-1
 def broad(years):return np.mean([v for y in years for v in sequences['physics'][y]],axis=0)
 origin=broad(range(2014,2017));axis=broad(range(2023,2026))-origin
 count['temporal_span']=float(np.linalg.norm(axis));axis/=np.linalg.norm(axis)
 count['mds_variance']=float((s[:2]@s[:2])/(s@s))
 mds={};raw={}
 for key,g in sequences.items():
  seq=[];prev=None
  for y,vs in sorted(g.items()):
   n=len(vs)
   if n<5:seq.append([y,n,None,None,None,None]);prev=None;continue
   mu=np.mean(vs,axis=0);u=mu/np.linalg.norm(mu);pt=pc@(mu-center)
   dist=(1-float(u@prev)) if prev is not None and seq[-1][0]==y-1 else None
   seq.append([y,n,*list(map(float,pt)),dist,float((mu-origin)@axis)])
   prev=u;raw[key+'_'+str(y)]=mu
  mds[key]=seq
 np.savez(D/'centroids.npz',**raw,axis=axis,origin=origin,pc=pc,mds_origin=center)
 for name,data in [('data',result),('mds',mds)]:encoded(out/(name+'.json'),data)
 encoded(D/'counts.json',count);print(count)
if __name__=='__main__':
 import argparse
 os.umask(0o077)
 parser=argparse.ArgumentParser(description=__doc__)
 for arg in ('data','model','focus','output'):parser.add_argument(arg,type=Path)
 parser.add_argument('--scie',type=Path)
 parser.add_argument('--scie-as-of')
 args=parser.parse_args()
 if bool(args.scie)!=bool(args.scie_as_of):parser.error('--scie and --scie-as-of must be supplied together')
 scie=scie_snapshot(args.scie,args.scie_as_of) if args.scie else None
 run(args.data,args.model,args.focus,args.output,scie)
