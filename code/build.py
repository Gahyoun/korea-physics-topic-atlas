"""Create private math/CS bibliographic cohorts. python build.py ROOT EVENTS_FOLDER OUT_DIR"""
import os,sys,duckdb,json,collections,unicodedata,re
from pathlib import Path
from candidates import main,related,M
os.umask(0o077)
base,inputs,out=map(Path,sys.argv[1:]);out.mkdir(exist_ok=True,parents=True)
c=duckdb.connect(config={'threads':3,'memory_limit':'3GB'});q=c.execute
def lit(p):return "'"+str(p).replace("'","''")+"'"
def fetch(sql):
 cur=q(sql);h=[x[0] for x in cur.description];return [dict(zip(h,v)) for v in cur.fetchall()]
for t in ['events','years']:q('create view '+t+' as from '+lit(inputs/(t+'.parquet')))
for t,p in [('b','stemm_2014_2026/stemm.duckdb'),('n','national/national.duckdb')]:
 q(f"attach {lit(base/p)} as {t} (read_only)")
def core(s):
 if not s:return ''
 s=unicodedata.normalize('NFKC',s).lower().replace('&',' and ')
 s=' '.join(re.sub(r'[^0-9a-z가-힣]',' ',s).split())
 s=re.sub('^(department|dept|school|faculty|division|major|program) (of )?','',s)
 s=re.sub(' (major|department)$','',s)
 return s
by=collections.defaultdict(list); ambig=collections.defaultdict(set)
for y in fetch("select * from years where year between 2014 and 2025"):
 by[y['segment']].append(y)
 for name in (y['dept_ko'],y['dept_en']):
  if name:ambig[y['school'],y['year'],core(name)].add(y['segment'])
additional={38819:['mathematics and information science'],15927:['data computational science'],
 26469:['information security cryptography mathematics','information security cryptography and mathematics'],
 89203:['aeronautic computer engineering','aerospace computer science and engineering'],
 91934:['mathematical data sciences'],63801:['ai and computer engineering'],
 81471:['computer science and engineering','computer science engineering'],22980:['computer and ai engineering'],
 30176:['mathematics']}
def family(s):return s.split('(')[0]
data=dict(cases=[],controls=[])
def item(id,sc,field,seg,old,new,yr,old_en,new_en,cat):
 rr=[r for s in seg for r in by[s] if r['school']==sc]; labels={core(x) for r in rr for x in (r['dept_ko'],r['dept_en']) if x}
 labels.update(core(x) for x in (old_en,new_en) if x)
 if yr: labels.update(additional.get(int(id),[]))
 labels.discard('')
 years=sorted({r['year'] for r in rr})
 return dict(id=str(id),school=sc,field=field,old=old,new=new,year=yr,old_en=old_en,new_en=new_en,category=cat,
       low=min(years),high=max(years),years=years,works={y:set() for y in years},aliases=sorted(labels),segments=seg,records=rr)
for e in fetch("select * from events where event_id in "+str(tuple(main|related))+" order by event_id"):
 k=e['event_id'];seg={e['old_segment'],e['new_segment']}
 if k==22980:seg.add(6644) # immediately prior CS unit, cont event 22793
 a=item(k,e['school'],'math' if k in M else 'cs',seg,e['old_ko'],e['new_ko'],e['event_year'],e['old_en'],e['new_en'],
    '고전 명칭' if k in main else '인접 명칭')
 a['link']=e['link_kind'];a['verified']=e['verified'];data['cases'].append(a)
for e in fetch("""select y.segment,y.school,y.dept_ko,max(y.dept_en) en from years y
 left join b.department_papers p using(record_id)
 where control and y.year between 2014 and 2025 and y.dept_ko in ('수학과','전산학과','전산학부','컴퓨터공학과','컴퓨터과학과','컴퓨터학과','컴퓨터공학부','컴퓨터과학부','컴퓨터학부')
 group by y.segment,y.school,y.dept_ko having count(distinct y.year)=12 and count(distinct p.wid)>=70
 order by y.school,y.segment"""):
 field='math' if e['dept_ko']=='수학과' else 'cs'
 if any(k['field']==field and family(k['school'])==family(e['school']) for k in data['cases']):continue
 data['controls'].append(item('c'+str(e['segment']),e['school'],field,{e['segment']},e['dept_ko'],e['dept_ko'],None,e['en'],e['en'],'유지'))
index={t['id']:t for vs in data.values() for t in vs}
q('create temp table rmap(id varchar, record_id bigint)');c.executemany('insert into rmap values (?,?)',[(s,j['record_id']) for s,a in index.items() for j in a['records']])
q('create temp table amap(id varchar,school varchar,year int,alias varchar)');c.executemany('insert into amap values (?,?,?,?)',
 [(i,a['school'],y,al) for i,a in index.items() for y in a['years'] for al in a['aliases'] if not ambig[a['school'],y,al]-a['segments']])
q("""create temp table ag0 as
select distinct a.year,a.addr,a.unit_basis,a.label,lower(a.raw) raw,
 case when a.school='한양대학교' and regexp_matches(lower(a.raw),'ansan|안산') and not regexp_matches(lower(a.raw),'seoul|서울') then '한양대학교(ERICA)'
      when a.school='고려대학교' and regexp_matches(lower(a.raw),'sejong|세종') and not regexp_matches(lower(a.raw),'seoul|서울') then '고려대학교(세종)'
      else a.school end corrected
from (select d.*,u.label,u.unit_basis from n.addresses d left join n.units u using(addr)) a where (a.label in (select alias from amap) or (a.school='국민대학교' and a.raw ilike '%crypt%')) and a.year between 2014 and 2025 and a.parent_basis='raw_school' and a.clinical=0
 and (a.school in (select school from amap) or a.school in ('한양대학교','고려대학교'))
 and not regexp_matches(lower(a.raw),'mathematics education|computer education|수학교육|컴퓨터교육');
create temp table ag as select distinct t.*,b.wid from ag0 t join n.bridge b using(addr) semi join n.papers w using(wid); create temp table evidence as
select distinct m.id,p.year,p.wid,'registered' basis from b.department_papers p join rmap m using(record_id)
 union all select distinct u.id,a.year,a.wid,'alias' basis from ag a join amap u
  on a.corrected=u.school and a.year=u.year and a.label=u.alias
  where a.unit_basis in ('explicit_unit','context_only')
 union all select '26469',a.year,a.wid,'punctuation' basis from ag a where corrected='국민대학교' and
 regexp_matches(raw,'(department|dept[.]?|school) of information security( engineering)?[ ,]+(cryptology|cryptography)[ ,]+(and |& )?mathematics(,| |$)');
""")
reg=collections.Counter()
for i,y,w,registered in q("select id,year,wid,bool_or(basis='registered') from evidence group by 1,2,3").fetchall():
 if y in index[i]['works']:
  index[i]['works'][y].add(w)
  if registered:reg[i]+=1
for a in index.values():
 a['n_registered']=reg[a['id']]
 a.pop('segments');a.pop('records')
 a['works']={y:sorted(ws) for y,ws in a['works'].items()}
def corpus(a):return set(w for ws in a['works'].values() for w in ws)
for vs in data.values():print(len(vs),collections.Counter(a['field'] for a in vs))
q("copy (select distinct wid from evidence order by wid) to "+lit(out/'works.parquet'))
print(len(set.union(*(corpus(a) for a in index.values()))))
(out/'inputs.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
q("copy (select id,year,wid,bool_or(basis='registered') registered,bool_or(basis='alias') used_alias,bool_or(basis='punctuation') punctuation_variant from evidence group by id,year,wid order by id,year,wid) to "+lit(out/'scope.parquet'))
