from pathlib import Path
import json,sys,re
p=Path(sys.argv[1])
d=json.loads((p/'data.json').read_text())
assert set(d)=={'clusters','cclusters','units','keywords','papers','focus'}
U=d['units']
assert len(U)==87 and len(d['papers'])==29914 and len(d['focus'])==1860
for j,u in enumerate(U):
 assert set(u)=={'school','id','city','name','history','events','track'} and u['id']==j
for tag in ('papers','focus'):
 for year,cl,green,mode,units,words,ci in d[tag]:
  assert (2014 if tag=='papers' else 1990)<=year<=2026
  assert -1<=cl<16 and -1<=ci<16 and 0<=mode<=4 and 0<=green<=7
  assert bool(units)==(tag=='papers') and units==sorted(set(units))
  assert all(j in range(len(U)) for j in units)
  assert all(k in range(len(d['keywords'])) for k in words)
M=json.loads((p/'mds.json').read_text())
for key in M:
 for y,n,x,z,gap,t in M[key]:
  assert not (n<5 and any(v is not None for v in (x,z,gap,t)))
for tag,n in [('physics',29113),('exact',20763),('education',783),('related',292),('all',29914),('focus',1860)]:
 def ok(r,j):
  if tag=='exact':
   return U[j]['track']=='physics' and any(h['year']==r[0] and '물리학과' in h['name'].split(' / ') for h in U[j]['history'])
  return tag=='all' or tag==U[j]['track']
 a=d['focus'] if tag=='focus' else [r for r in d['papers'] if any(ok(r,j) for j in r[4])]
 assert len(a)==n
 q=sum(r[-1]>=0 for r in a)
 assert q==sum(row[1] for row in M[tag])
 print(tag,n,'text/abs',sum(r[3]==1 for r in a),'citation',q,'green',sum(bool(r[2]) for r in a))
for name in ['mds','data']:
 assert not re.search(r'[@]|\b[AW]\d{8,}|orcid\.org|doi\.org|10\.\d{4,9}/', (p/(name+'.json')).read_text())
