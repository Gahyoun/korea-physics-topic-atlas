"""Private work-ID linkage by department family, without author identities.
Usage: python cohort.py NAMES_SQLITE NATIONAL_DUCKDB STEMM_DUCKDB NEW_DIR
NAMES_SQLITE = departments.sqlite
"""
from pathlib import Path
import os,sys,re,sqlite3,json,unicodedata,hashlib
from collections import Counter,defaultdict
import duckdb
import pyarrow as pa,pyarrow.parquet as pq
def norm(s):
 return re.sub(r'[^가-힣a-z0-9]','',unicodedata.normalize('NFC',s or '').lower())
def eng(s):
 return norm(re.sub(r"\b(?:departments?|dept\.?|program|major|school|division|concentration|and|of|in|advanced)\b"," ",(s or '').lower()))
def classify(r):
 k,s=norm(r['dept_ko']),r['canonical_school']
 if '물리교육' in k:return 'education','education'
 if k.endswith(('지질학전공','천문학전공','수학전공')) or k.startswith('천문우주학전공'):return
 if '물리' in k and not any(t in k for t in ['치료','재활']):
  if '지구물리' in k:return 'related','geophysics'
  if s=='경희대학교' and '응용물리' in k:return 'physics','applied'
  if s=='서울시립대학교' and k!='물리학과':return 'physics','joint'
  if s=='아주대학교' and k!='물리학과':return 'physics','quantum'
  if s=='수원대학교' and k=='전자물리':return 'physics','electronics'
  if s=='대진대학교':return 'related','mathphysics'
  return 'physics','physics'
 if s=='울산대학교' and 'physics' in (r['dept_en'] or '').lower():return 'related','semiconductor'
 if r['sub']=='물리학' and k!='자연과학계열2':
  return 'related','field'
def rank(r):
 k=norm(r['dept_ko'])
 # Display the unit organizing the physics field, not its subordinate majors,
 # except in mathematics/physics, where the physics major is more specific.
 return (0 if k.endswith('학과') else 1 if k.endswith('학부') and k not in ['수리물리과학부','수학물리학부'] else 2 if k.endswith('전공') else 3,len(k),r['record_id'])
def mkregistry(registry):
 db=sqlite3.connect(Path(registry).resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
 groups=defaultdict(lambda:defaultdict(list))
 for d in db.execute("""select record_id,year,school_ko,school_en,canonical_school,graph_school,school_code,branch,dept_area_detail,dept_ko,dept_en,
 sub,dept_code,node_id,status,degree,school_area from active_departments
 where (dept_ko like '%물리%' or dept_en like '%physics%' or sub='물리학') and year between 2014 and 2026 order by year,record_id"""):
  r=dict(d)
  if not (key:=classify(r)):continue
  track,slug=key
  assert r['school_code']
  r.update(track=track,slug=slug,campus=r['school_code'],school=r['graph_school'] or r['canonical_school'])
  # Official database contains Biology Education and Physical Education
  # translations under Korean Physics Education. Never use these as aliases.
  if track=='education' and eng(r['dept_en']) in ('biologyeducation','physicaleducation'):r['dept_en']=None
  r['lineage']=r['campus']+'-'+slug
  groups[r['lineage']][r['year']].append(r)
 db.close()
 registry={};yearrows={};ridmap={};unit=defaultdict(set)
 for l,yr in sorted(groups.items()):
  schools={r['canonical_school'] for rs in yr.values() for r in rs}
  assert len(schools)==1
  cities=Counter(r['dept_area_detail'] for rs in yr.values() for r in rs if r['dept_area_detail'])
  city=cities.most_common(1)[0][0] if cities else None
  d=min(yr[max(yr)],key=rank)
  info={k:d[k] for k in ('lineage','school','canonical_school','campus','branch','track','slug')}
  info['city']=city
  for y,rs in sorted(yr.items()):
   rs.sort(key=rank);r=rs[0]
   u={k:r[k] for k in ('record_id','year','school_ko','school_en','dept_ko','dept_en','sub')}
   u.update(info,city=r['dept_area_detail'] or city,partial=y==2026,n_papers=0,
            names_ko=list(dict.fromkeys(v['dept_ko'] for v in rs)),names_en=list(dict.fromkeys(v['dept_en'] for v in rs if v['dept_en'])),
            record_ids=[r['record_id'] for r in rs])
   yearrows[l,y]=u
   for r in rs:ridmap[r['record_id']]=l
   unit[d['canonical_school'],y].add(l)
  registry[l]=info
 return registry,yearrows,ridmap,unit
def labels(l,meta,rows):
 track=meta['track']; school=meta['canonical_school'];slug=meta['slug']
 names={norm(k) for y in rows for k in y['names_ko']}
 if track=='education':
  return names|{'physicseducation','scienceeducationphysics','physicalscienceeducation','물리교육과','물리교육전공'}
 names.update(eng(k) for y in rows for k in y['names_en'])
 if track=='physics':
  # Plain "physics" in a university with one main physics family could
  # refer to graduate Physics. Mark this fallback, never assign to a
  # second, specialized family on the same campus.
  if slug in ('physics','electronics'):names.update(['physics','물리학과','물리학전공'])
  else:names.discard('physics')
  if school=='가천대학교':names.update(['physicssemiconductorscience','physicssemiconductorsciences'])
  if school=='한림대학교':names.update(['appliedopticsphysics'])
  if school=='국립공주대학교':names.update(['datainformationphysics'])
  if school=='국민대학교':names.add('nanoelectronicphysics')
  if '물리천문학부' in names or '물리천문학과' in names:names.add('physicsastronomy')
 names.discard('')
 return names
def campus_variants(r):
 s=r['school'];raw=r['raw'].lower();e=eng(r['label'])
 if s is None or s in ('Konkuk University','Dongguk University'):
  if not re.search('서울|seoul',raw) or re.search('chungju|gyeongju|kyongju|충주|경주',raw):return
  if len(re.findall(r'(?i)\buniv(?:ersity)?\b|대학교',raw))!=1:return
  if re.search(r'konkuk univ|건국대학교',raw):s='건국대학교'
  elif re.search(r'dongguk univ|동국대학교',raw):s='동국대학교'
  else:return
  r['parent_basis']='seoul_resolved'
 if s in ('고려대학교','고려대학교(세종)'):
  if re.search('세종|sejong|jochiwon',raw) or e in ('displaysemiconductorphysics','semiconductorphysics'):
   if re.search('seoul|서울',raw) and not re.search('세종|sejong|jochiwon',raw):return
   s='고려대학교(세종)'
 if s in ('연세대학교','연세대학교(미래)') and re.search('wonju|원주|mirae|미래캠퍼스',raw):s='연세대학교(미래)'
 if s in ('한양대학교','한양대학교(ERICA)') and re.search('ansan|안산|erica',raw):s='한양대학교(ERICA)'
 if s=='가천대학교' and re.search('incheon|인천',raw):return
 if s=='강원대학교' and re.search('삼척|원주|samcheok|wonju',raw):return
 if s=='동국대학교' and (re.search('경주|gyeongju',raw) or (r['year']>=2024 and e=='physicssemiconductorscience')):return
 return s
def location_ok(r,info):
 raw=r['raw'].lower()
 if info['canonical_school']=='강원대학교' and info['track']=='physics':
  gang=bool(re.search('강릉|gangneung|kangnung',raw));chun=bool(re.search('춘천|chun[- ]?ch(eo|o|u)n',raw))
  if gang and chun:return False
  if info['campus']=='0003363':return gang
  if gang:return False
  if r['year']==2026 and eng(r['label'])=='physics' and not chun:return False
 if info['canonical_school']=='경희대학교':
  if info['slug']=='applied' and re.search('동대문|dongdaemun',raw):return False
  if info['slug']=='physics' and re.search('yongin|용인|suwon|수원',raw):return False
 return True
def ident_sql(path):return "'"+str(path).replace("'","''")+"'"
def writejson(p,o):
 p.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf8')
def mapworks(national,stemm,reg,yr,ids,unit):
 db=duckdb.connect(config={'threads':3,'memory_limit':'5GB'})
 db.execute('attach '+ident_sql(national)+' as n (read_only)')
 db.execute('attach '+ident_sql(stemm)+' as s (read_only)')
 db.register('wanted',pa.table({'record_id':list(ids)}))
 base={}
 for w,i,is_strict in db.execute("select w.wid,w.record_id,w.strict from s.department_papers w join wanted using(record_id)").fetchall():
  base[w,ids[i]]=bool(is_strict) or base.get((w,ids[i]),False)
 aliases={l:labels(l,u,[v for (key,y),v in yr.items() if l==key]) for l,u in reg.items()}
 exact={k:({norm(s) for s in q['names_ko']}|{eng(s) for s in q['names_en']})-{''} for k,q in yr.items()}
 all_aliases=set.union(*aliases.values())
 dlabels=[r[0] for r in db.execute("""select distinct label from n.units where kind in ('science_unit','dictionary_department') and label is not null""").fetchall() if eng(r[0]) in all_aliases or norm(r[0]) in all_aliases]
 db.register('scope',pa.table({'label':dlabels}))
 db.register('schools',pa.table({'school':sorted(set(k for k,y in unit))}))
 sql="""select distinct w.wid,w.year,a.school,u.label,u.record_id,u.unit_basis,a.parent_basis,a.raw
 from n.papers w join n.bridge b using(wid) join n.addresses a using(addr) join n.units u using(addr)
 join scope sc on sc.label=u.label left join schools s on a.school=s.school
 where w.year between 2014 and 2026 and a.year=w.year and not a.clinical and
   (s.school is not null or (a.parent_basis in ('multi_parent','other_institution') and
      regexp_matches(lower(a.raw),'dongguk|konkuk|건국대|동국대'))) and
      u.kind in ('science_unit','dictionary_department')"""
 cur=db.execute(sql);fields=[v[0] for v in cur.description];links={};audit=Counter()
 while chunk:=cur.fetchmany(2500):
  for entry in chunk:
   r=dict(zip(fields,entry));w,y=r['wid'],r['year'];s=campus_variants(r)
   if not s:continue
   if r['parent_basis']=='seoul_resolved':audit['recovered_seoul_addresses']+=1
   if r['parent_basis'] not in ('raw_school','concordant','seoul_resolved'):audit['school_basis_'+str(r['parent_basis'])]+=1;continue
   keys={eng(r['label']),norm(r['label'])}-{''}
   cands=[l for l in unit.get((s,y),()) if keys & aliases[l] and location_ok(r,reg[l])]
   if len(cands)!=1:continue
   l=cands[0];u=reg[l]
   if u['track']!='education' and re.search('physics education|physical education|physics teaching|물리교육|graduate school of education',r['raw'],re.I):continue
   if u['track']=='education' and re.search('physical education|biology education|생물교육|체육교육',r['raw'],re.I):continue
   direct=bool(keys & exact[l,y])
   strict=base.get((w,l),False) and direct and ids.get(r['record_id'])==l
   value=3 if strict else 2 if direct else 1
   old=links.get((w,l))
   if old is None or value>old[0]:
    links[w,l]=value,y
 rows=[]
 for (w,l),(strength,y) in sorted(links.items()):
  q=yr[l,y];q['n_papers']+=1
  basis={3:'registry_strict',2:'annual_label',1:'family_label'}[strength]
  rows.append(dict(wid=w,year=y,school=q['school'],campus=q['campus'],lineage=l,track=q['track'],
                   strict=(strength==3),basis=basis,baseline=(w,l) in base))
 db.close()
 audit.update(dict(prior=len(base),prior_only=len(set(base)-set(links)),added=len(set(links)-set(base))))
 return rows,dict(audit)
G='https://www.gachon.ac.kr/kor/'
H='https://physics.sookmyung.ac.kr/physics/5979/subview.do'
dates={
 ('가천대학교','나노물리학과'):('2013','학번별 졸업 기준. 시행일 미확인',G+'3153/subview.do'),
 ('가천대학교','반도체물리학과'):('2025','학번별 졸업 기준. 시행일 미확인', G+'10723/subview.do'),
 ('숙명여자대학교','나노물리학과'):('2010-04','학과 연혁',H),
 ('숙명여자대학교','응용물리전공'):('2017-03','학과 연혁',H),
 ('숙명여자대학교','신소재물리전공'):('2023-03','학과 연혁',H),
 ('국립공주대학교','데이터정보물리학과'):('2021','입학 학년도','https://ipsi.kongju.ac.kr/download/guide_2021.pdf#page=25'),
 ('강원대학교','반도체물리학과'):('2024-03','학과 연혁','https://scphys.kangwon.ac.kr/physics/intro/history.do?article.offset=0&mode=list'),
 ('국립창원대학교','반도체물리학과'):('2024-03-01','요람','https://www.changwon.ac.kr/common/nttPdfView.do?fileKey=2fed479951bdb6b69cb579e0991101cf#page=168'),
 ('국립목포대학교','반도체응용물리학과'):('2022-03','학과 연혁','https://arts.mokpo.ac.kr/physics/5794/subview.do'),
 ('동국대학교','물리반도체과학부'):('2013','학부 통합','https://semicon.dongguk.edu/page/31391')
}
prior={
 ('강원대학교','반도체물리학과'):('2022-09-29','학과 개편 추진 공개','https://www.kangwon.ac.kr/ko/bbs/437/detail.do?pageIndex=21&pageItm=9&pstSn=159&searchGbn=0&searchOrderSort=0'),
 ('국립공주대학교','데이터정보물리학과'):('2020-05','첨단분야 학과 신설 인가','https://game.kongju.ac.kr/bbs/KNU/2121/548295/download.do#page=192')
}
terms={'nano':'나노','semi':'반도체','data':'데이터','info':'정보','edu':'교육','quantum':'양자','bio':'바이오',
 'electronic':'전자','materials':'신소재','astronomy':'천문','applied':'응용','optical':'광','energy':'에너지','display':'디스플레이','geophysics':'지구물리'}
def eventlist(meta,ys):
 out=[];last=set()
 for row in ys:
  tags=set()
  for k,term in terms.items():
   name=next((q for q in row['names_ko'] if term in norm(q)),None)
   if name is None:continue
   tags.add(k)
   if k in last:continue
   key=meta['canonical_school'],name
   since,evidence,source=dates.get(key,(None,'활성 공시에서 관측',None))
   first,why,url=prior.get(key,(None,None,None))
   out.append(dict(keyword=k,term=term,name=name,year=row['year'],since=since,source=source,evidence=evidence,
        earlier_date=first,earlier_kind=why,earlier_url=url,first_year=row==ys[0],secondary_name=name!=row['dept_ko']))
  last=tags
 return out
def main(registry,national,stemm,out):
 os.umask(0o077)
 out=Path(out);out.mkdir(exist_ok=False,parents=True)
 reg,yr,idx,unit=mkregistry(registry)
 papers,audit=mapworks(national,stemm,reg,yr,idx,unit)
 years=sorted(yr.values(),key=lambda q:(q['lineage'],q['year']))
 assert len(set((q['wid'],q['lineage']) for q in papers))==len(papers)==sum(q['n_papers'] for q in years)
 for path,data in [('years',years),('papers',papers)]:pq.write_table(pa.Table.from_pylist(data),out/(path+'.parquet'),compression='zstd')
 hist=[]
 for key,info in reg.items():
  ys=[v for v in years if v['lineage']==key]
  hist.append(dict(info,years=ys,events=eventlist(info,ys)))
 writejson(out/'history.json',hist)
 result=dict(n_records=len(idx),n_schools=len(set(q['school'] for q in reg.values())),
  lineages=len(reg),n_years=len(years),tracks=dict(Counter(q['track'] for q in reg.values())),lineages_observed=len({q['lineage'] for q in papers}),
  links=len(papers),unique_papers=len({q['wid'] for q in papers}),track_links=dict(Counter(q['track'] for q in papers)),
  year_links=dict(sorted(Counter(q['year'] for q in papers).items())),basis=dict(Counter(q['basis'] for q in papers)),audit=audit)
 writejson(out/'audit.json',result)
 print(result)
if __name__=='__main__':main(*sys.argv[1:])
