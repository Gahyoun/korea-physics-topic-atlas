from pathlib import Path
import json,sys,re
from datetime import date
from venues import GROUP_LABELS,PUBLISHERS,journal_catalog
p=Path(sys.argv[1])
d=json.loads((p/'data.json').read_text())
schema={'clusters','cclusters','units','keywords','papers','focus'}
assert set(d) in (schema,schema|{'venues'})
expanded='venues' in d
curated={item['id']:item for item in journal_catalog()}
venue_ids=set(curated)
observed=expanded and d['venues'].get('method')=='observed-issn-v1'
if expanded:
 venues=d['venues']
 assert venues['groups']==GROUP_LABELS
 if observed:
  entries=venues['journals']
  venue_ids={r['id'] for r in entries}
  assert len(entries)==len(venue_ids) and entries
  for r in entries:
   assert set(r)=={'id','title','groups','publisher'} and r['title']
   assert set(r['groups'])<=set(GROUP_LABELS)
   assert r['publisher'] is None or r['publisher'] in venues['publishers']
   if r['id'] in curated:assert r==curated[r['id']]
   else:assert re.fullmatch(r'j-[0-9a-f]{14}',r['id'])
 elif 'publishers' in venues:
  assert venues['publishers']==PUBLISHERS and venues['journals']==journal_catalog()
 else:
  assert venues['journals']==[{k:v for k,v in item.items() if k!='publisher'} for item in journal_catalog()]
 assert set(venues)<=set(('groups','journals','publishers','scie','method'))
 if 'scie' in venues:
  scie=venues['scie']
  assert set(scie)=={'as_of','journals'} and date.fromisoformat(scie['as_of']).isoformat()==scie['as_of']
  assert scie['journals'] and scie['journals']==sorted(set(scie['journals'])) and set(scie['journals'])<=venue_ids
U=d['units']
assert len(U)==87 and len(d['papers'])==29914 and len(d['focus'])==1860
for j,u in enumerate(U):
 assert set(u)=={'school','id','city','name','history','events','track'} and u['id']==j
for tag in ('papers','focus'):
 for row in d[tag]:
  assert len(row)==(10 if observed else 9) if expanded and tag=='papers' else len(row) in (7,8)
  year,cl,green,mode,units,words,ci=row[:7]
  if len(row)>=8:
   assert type(row[7]) is int and 0<=row[7]<=3
   assert not green&1 or row[7]&1
  if len(row)>=9:
   code=row[8]
   assert code is None or (type(code) is int and code==0) or (isinstance(code,str) and code in venue_ids)
  if len(row)==10:
   assert row[9] is None or type(row[9]) is int and row[9] in (0,1)
   if row[9]==1:assert code in d['venues']['scie']['journals']
  assert (2014 if tag=='papers' else 1990)<=year<=2026
  assert -1<=cl<16 and -1<=ci<16 and 0<=mode<=4 and 0<=green<=7
  assert bool(units)==(tag=='papers') and units==sorted(set(units))
  assert all(j in range(len(U)) for j in units)
  assert all(k in range(len(d['keywords'])) for k in words)
if observed:
 from collections import Counter
 counts=Counter(r[8] for r in d['papers'] if r[8])
 assert set(counts)==venue_ids and min(counts.values())>=3
 assert {r[8] for r in d['papers'] if r[9]==1}==set(d['venues']['scie']['journals'])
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
 q=sum(r[6]>=0 for r in a)
 assert q==sum(row[1] for row in M[tag])
 print(tag,n,'text/abs',sum(r[3]==1 for r in a),'citation',q,'green',sum(bool(r[2]) for r in a))
for name in ['mds','data']:
 assert not re.search(r'[@]|\b[AW]\d{8,}|orcid\.org|doi\.org|10\.\d{4,9}/', (p/(name+'.json')).read_text())
