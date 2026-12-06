"""Direct KOAD work-level decisions only. Never write bylines, names or WIDs.
Depends on cohort.py (physics atlas) for the very same department-address rules.
"""
from pathlib import Path
import os,sys,re,duckdb,collections as co,json
for k in ('VECLIB_MAXIMUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
import numpy as np,pyarrow as pa,pyarrow.parquet as pq
from cohort import eng,norm,labels,campus_variants,location_ok,ident_sql

def unitlabel(s):
 if not s:return ''
 s=re.sub(r'\bcentre\b','center',s)
 s=re.sub(r'\b(science|system|material|device)s\b',r'\1',s)
 s=re.sub(r'\b(?:the|of|for|and|in)\b','',s)
 return ' '.join(s.lower().split())
def meaningful(s):
 if not s:return False
 s=s.lower()
 if not re.search(r'\binstitute\b|\bcent(?:er|re)\b|\blaborator(?:y|ies)\b|\bresearch team\b|\bbk\s*21|연구소|연구단|사업단|연구센터',s):return False
 if re.search(r'\bdepartment\b|physics and (?:.*center|.*institute)|hospital|medical|animal',s):return False
 if any(s==a for a in ('institute','center','research institute','institute for basic science','laboratory','research center')):return False
 return True
def records(db,sql):
 c=db.execute(sql);keys=[k[0] for k in c.description]
 while rows:=c.fetchmany(4000):
  yield from (dict(zip(keys,r)) for r in rows)
def prep(national,coh):
 coh=Path(coh)
 db=duckdb.connect(config={'threads':3,'memory_limit':'6GB'})
 db.execute('attach '+ident_sql(national)+' as n (read_only)')
 db.execute('create temp table scope as select * from '+ident_sql(coh/'papers.parquet')+" where track='physics' and year<=2025")
 fam={h['lineage']:h for h in json.loads((coh/'history.json').read_text()) if h['track']=='physics'}
 lab={l:labels(l,s,s['years']) for l,s in fam.items()}
 allowed={x['canonical_school'] for x in fam.values()}|{'Institute for Basic Science'}
 # Identical scholar and author position on the same paper. Ambiguous OA-ID slots were removed in n.identities.
 authors=co.defaultdict(set)
 for r in records(db,"""select distinct i.person_id,i.idx,i.wid,s.lineage,s.year,u.label,a.school,a.raw,a.parent_basis
  from n.identities i join scope s using(wid,year) join n.bridge b on b.wid=i.wid and b.idx=i.idx
  join n.addresses a on a.addr=b.addr join n.units u on u.addr=a.addr
  where i.identity_basis='koad_pair' and u.kind in ('science_unit','dictionary_department') and not a.clinical
  and u.label is not null and a.year=i.year"""):
  l=r['lineage'];f=fam[l]
  if re.search(r'physics education|physical education|physics teaching|물리교육|graduate school of education',r['raw'],re.I):continue
  if not lab[l].intersection([eng(r['label']),norm(r['label'])]):continue
  if campus_variants(r)!=f['canonical_school'] or not location_ok(r,f):continue
  if r['parent_basis'] not in ('raw_school','concordant','seoul_resolved'):continue
  authors[r['person_id'],r['year'],r['wid'],r['idx']].add(l)
 slots={s:next(iter(ls)) for s,ls in authors.items() if len(ls)==1}
 physics=co.defaultdict(lambda:co.defaultdict(set))
 for (p,y,w,idx),l in slots.items():physics[p,l][y].add(w)
 people={p for p,l in physics}
 db.register('people_filter',pa.table({'person_id':sorted(people)}))
 history=co.defaultdict(lambda:co.defaultdict(set));labelcounts=co.defaultdict(co.Counter)
 direct=co.defaultdict(lambda:co.defaultdict(set))
 for r in records(db,"""select distinct i.person_id,i.year,i.wid,i.idx,a.school,a.parent_basis,u.label from n.identities i
  join people_filter f using(person_id) join n.bridge b on b.wid=i.wid and b.idx=i.idx
  join n.addresses a on b.addr=a.addr join n.units u on u.addr=a.addr
  where i.identity_basis='koad_pair' and i.year<=2025 and not a.clinical and u.kind='research_unit' and u.label is not null"""):
  s,lab=r['school'],r['label']
  if not meaningful(lab):continue
  p,y,w,idx=r['person_id'],r['year'],r['wid'],r['idx']
  g=(s,unitlabel(lab))
  history[p][g[1]].add(y)
  if s not in allowed or r['parent_basis'] not in ['other_institution','raw_school']:continue
  if l:=slots.get((p,y,w,idx)):
   direct[p,l,g][y].add(w)
   labelcounts[g][lab]+=1
 events0=[]
 for (p,l,g),years in direct.items():
  y=min(years)
  # The exact label must be new in this person's ENTIRE direct KOAD record,
  # including previously named units at a different institution.
  if y==min(history[p][g[1]]) and 2017<=y<=2023:
   events0.append((p,l,g,y))
 print('KOAD',len(people),'phy slots',len(slots),'named person-labs',len(direct),'first2017-23',len(events0),'scholars',len({p for p,l,g,t in events0}),flush=True)
 labset={g for p,l,g,t in events0}
 db.register('lab_labels',pa.table({'school':[g[0] for g in sorted(labset)],'tag':[g[1] for g in sorted(labset)]}))
 # Same unit in the national corpus; exact research unit labels may occur on non-physics papers.
 assocs=co.defaultdict(dict)
 for r in records(db,"""select distinct a.school,u.label from n.units u join n.addresses a using(addr)
   where a.school in (select school from lab_labels) and not a.clinical and u.kind='research_unit' and a.year<=2025"""):
  g=r['school'],unitlabel(r['label'])
  if g in labset:assocs[g][r['label']]=True
 rows=[dict(school=s,tag=t,label=label) for (s,t),labels_ in assocs.items() for label in labels_]
 db.register('aliases',pa.Table.from_pylist(rows))
 db.execute("""create temp table unitworks as select distinct z.school,z.tag,b.wid,p.year
   from aliases z join n.units u using(label) join n.addresses a on a.addr=u.addr and a.school=z.school
   join n.bridge b on b.addr=a.addr join n.papers p on p.wid=b.wid
   where a.parent_basis in ('other_institution','raw_school') and p.year=a.year and p.year between 2014 and 2025 and not a.clinical and u.kind='research_unit'""")
 groupdocs=co.defaultdict(set)
 for school,tag,w,y in db.execute('select * from unitworks').fetchall():groupdocs[school,tag].add(w)
 db.execute('create temp table paper_set as select distinct wid,year from scope union select wid,year from unitworks')
 # Exclude all observations of known aliases or matching name token of participants
 # from the unit identity reference. They never become positive KOAD links.
 db.execute("""create temp table aliases_person as select distinct person_id,aid,namekey from n.identities
   join people_filter using(person_id) where identity_basis='koad_pair'""")
 excluded=co.defaultdict(set)
 for p,w in db.execute("""select distinct p.person_id,a.wid from n.authors a join paper_set d using(wid)
    join (select distinct person_id,aid from aliases_person) p using(aid)
    union select distinct p.person_id,a.wid from n.authors a join paper_set d using(wid)
    join (select distinct person_id,namekey from aliases_person where namekey!='') p using(namekey)""").fetchall():
  excluded[p].add(w)
 return db,physics,history,direct,labelcounts,events0,groupdocs,excluded
def vectors(db,vecfile=None):
 if vecfile:
  vfile=Path(vecfile)
  if vfile.suffix=='.npz':
   a=np.load(vfile,allow_pickle=False)
   arr=pa.table({'wid':a['wid'].tolist(),'embedding':pa.FixedSizeListArray.from_arrays(a['x'].ravel(),a['x'].shape[1])})
   db.register('alt',arr)
  else:db.execute('create temp view alt as from '+ident_sql(vfile))
  source='alt';extra=''
 else:
  source='n.lsa'
  extra="""and v.lang='en' and v.mode='title_abstract'"""
 t=db.sql(f"""select d.wid,d.year,(d.wid in (select wid from scope)) as physic,v.embedding
   from paper_set d join {source} v using(wid)
   where v.embedding is not null {extra} order by wid""").to_arrow_table()
 x=t['embedding'].combine_chunks().flatten().to_numpy().reshape(len(t),-1).astype(float)
 ids=t['wid'].to_pylist();assert len(ids)==len(set(ids))
 ok=np.isfinite(x).all(1)&(np.linalg.norm(x,axis=1)>0)
 ids={w:j for j,w in enumerate(w for w,yes in zip(ids,ok) if yes)}
 x=x[ok];x/=np.linalg.norm(x,axis=1,keepdims=True)
 years=t['year'].to_numpy()[ok];ref=t['physic'].to_numpy()[ok]
 return ids,x,years,ref
