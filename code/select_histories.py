"""Build anonymous school/department segments from public enrollment records.
python select_histories.py departments.sqlite stemm.sqlite NEW_OUTPUT_DIR
"""
from pathlib import Path
import sys,sqlite3,re,unicodedata,json,hashlib
from collections import Counter,defaultdict
import pyarrow as pa
import pyarrow.parquet as pq

def db(path):
 s=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
 s.row_factory=sqlite3.Row
 return s
def norm(t):
 return re.sub(r'[\s·・ㆍ‧∙]','',unicodedata.normalize('NFC',t or '')).casefold()
def digest(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  while block:=f.read(1<<20):h.update(block)
 return h.hexdigest()
def save(out,key,rows):
 pq.write_table(pa.Table.from_pylist(rows),out/(key+'.parquet'),compression='zstd')
course=('branch','degree','day_night','characteristic','dept_area_detail','dept_area')
def group(r):return (r['canonical_school'],norm(r['dept_ko']))
def blocked_years(src):
 yy=defaultdict(set)
 for r in src.execute('SELECT * FROM school_evidence'):
  for k in ('successor','predecessor_key'):
   yy[r[k]].add(int(r['effective_date'][:4]))
   if r['graph_year']:yy[r[k]].add(int(r['graph_year']))
 for r in src.execute('SELECT * FROM school_mergers'):
  for k in ('absorbed_school','into_school'):yy[r[k]].add(r['year'])
 return yy
def in_same_unit(a,b,bounds):
 if b['year']!=a['year']+1:return 'nonadjacent'
 if any(b['year'] in bounds[d[k]] for d in (a,b) for k in ('school','canonical_school')):
  return 'institution_boundary'
 if any(b[k]!=a[k] for k in ('school','canonical_school','school_code')):return 'different_campus'
 if any(a[k] and b[k] and a[k]!=b[k] for k in course):return 'conflicting_metadata'
def nearest(rows,old):
 seq=rows[::-1] if old else rows
 return next((r for r in seq if (r['dept_en'] or '').strip()),{})
def main(registry,stemm,pout):
 src=db(registry);src2=db(stemm)
 out=Path(pout);out.mkdir(parents=True,exist_ok=False)
 rows={r['record_id']:dict(r) for r in src2.execute('''SELECT record_id,year,node_id,canonical_school,school_ko,
  graph_school school,school_code,branch,degree,day_night,characteristic,dept_area_detail,dept_area,
  dept_ko,dept_en,match_method en_method,dept_code,broad,mid,sub,stemm_field stemm,
  scope_rule, sensitivity_exclude FROM active ORDER BY year,record_id''')}
 stem_events=set(r[0] for r in src2.execute("select event_id from events where event_type='rename_candidate'"))
 evid={r['event_id']:dict(r) for r in src.execute("select * from department_evidence where kind='effective'")}
 nodes={r['node_id']:dict(r) for r in src.execute('SELECT node_id,msz,dept,year,graph_school FROM nodes')}
 allnames=Counter();by_node=defaultdict(list);allgroups=defaultdict(set)
 for r in src.execute('select node_id,record_id,school,dept,year from records where present=1'):
  if r['node_id'] is not None:by_node[r['node_id']].append(r['record_id'])
  key=(r['school'],norm(r['dept']))
  allgroups[key].add(r['record_id']);allnames[(*key,r['year'])]+=1
 bounds=blocked_years(src)
 incident=defaultdict(list)
 for n,side,etype in src.execute('select node_id,side,event_type from event_nodes join events using(event_id)'):
  incident[n,side].append(etype)
 # A continuing control may enter or disappear at the registry bounds.
 unsafe={'rename_candidate','department_split','department_merge','gap','school_merger','school_merger_unlinked_exit'}
 touched=set()
 for key,ids in allgroups.items():
  for rid in ids:
   if rid in rows:
    nid=rows[rid]['node_id']
    if any(set(incident[nid,s]) & unsafe for s in ('source','target')):touched.add(key)
 def node_reason(nid):
  if nid not in nodes:return 'missing_node'
  ids=by_node[nid]
  if len(ids)!=1 or nodes[nid]['msz']!=1:return 'ambiguous_node'
  if ids[0] not in rows:return 'not_active_stemm'
  d=rows[ids[0]]
  if any(len(incident[nid,s])>1 for s in ('source','target')):return 'ambiguous_event'
  if not d['school_code'] or not d['branch']:return 'campus_unknown'
  if allnames[(*group(d),d['year'])]!=1:return 'school_duplicate'
  assert d['en_method'].startswith('same_year') or not d['dept_en']
  return None
 reason={n:node_reason(n) for n in set(nodes)|{None}}
 usable={n:rows[by_node[n][0]] for n in nodes if not reason[n]}
 segments={};numof={};parents={};candidates=[]
 for edge in src.execute("""select e.*,l.source_id,l.target_id,l.core_changed,l.shared_dcode,l.kind
    from events e join links l using(event_id) where event_type in ('continue','rename_candidate')
    order by e.target_year,e.event_id"""):
  u,v=edge['source_id'],edge['target_id']
  if edge['event_type']=='rename_candidate':
   candidates.append(dict(edge));continue
  if u not in usable or v not in usable:continue
  if edge['has_soft'] or edge['has_gap'] or edge['n_source']!=1 or edge['n_target']!=1:continue
  a,b=usable[u],usable[v]
  if in_same_unit(a,b,bounds) or group(a)!=group(b):continue
  assert v not in parents
  parents[v]=u
 assert len(set(parents.values()))==len(parents)
 for nid,d in sorted(usable.items(),key=lambda p:(p[1]['year'],p[0])):
  sid=numof.get(parents.get(nid))
  # Prevent a missing value from bridging inconsistent known values.
  if sid is not None and any(r[k] and d[k] and r[k]!=d[k] for r in segments[sid] for k in course):sid=None
  if sid is None:sid=d['record_id'];segments[sid]=[]
  segments[sid].append(d);numof[nid]=sid;d['segment']=sid;d['partial']=d['year']==2026
 events=[];audit=[]
 def event_reason(e):
  if e['event_id'] not in stem_events:return 'outside_stemm'
  if e['n_source']!=1 or e['n_target']!=1 or e['has_gap']:return 'not_one_to_one'
  for k in ('source_id','target_id'):
   if reason[e[k]]:return reason[e[k]]
  a,b=usable[e['source_id']],usable[e['target_id']]
  if why:=in_same_unit(a,b,bounds):return why
  if group(a)==group(b):return 'same_ko'
  if allnames[(*group(b),a['year'])] or allnames[(*group(a),b['year'])]:return 'overlapping_labels'
  pre,post=(segments[q['segment']] for q in (a,b))
  if any(len(set(r[k] for r in pre+post if r[k]))>1 for k in course):return 'history_conflict'
  return 'eligible'
 taken=set()
 for e in candidates:
  a_node,b_node=e['source_id'],e['target_id'];state=event_reason(e);eid=e['event_id']
  info=dict(event_id=eid,school=e['graph_school'],event_year=e['target_year'],core_changed=bool(e['core_changed']),has_soft=bool(e['has_soft']),
   verified=eid in evid,old_node_name=nodes[a_node]['dept'],new_node_name=nodes[b_node]['dept'])
  audit.append(dict(info,reason=state))
  if state!='eligible':continue
  d=usable[a_node]
  row=dict(info,branch=d['branch'],school_code=d['school_code'],canonical_school=d['canonical_school'],
       partial=e['target_year']==2026,link_kind=e['kind'],shared_dcode=e['shared_dcode'],
       effective_date=evid.get(eid,{}).get('date'),source_url=evid.get(eid,{}).get('source_url'))
  for tag,node in (('old',a_node),('new',b_node)):
   d=usable[node];path=segments[d['segment']]
   assert path[-1 if tag=='old' else 0]==d
   taken.add(d['segment'])
   anchor=nearest(path,tag=='old')
   for k in ('segment','stemm','record_id','broad','mid','sub','scope_rule','sensitivity_exclude'):row[tag+'_'+k]=d[k]
   row[tag+'_ko']=d['dept_ko']
   row[tag+'_en']=anchor.get('dept_en')
   row[tag+'_en_year']=anchor.get('year')
   row[tag+'_en_method']=anchor.get('en_method')
   row[tag+'_en_record_id']=anchor.get('record_id')
   row[tag+'_en_variants']=len({norm(q['dept_en']) for q in path if q['dept_en']})
   row[tag+'_years']=len(path)
  events.append(row)
 controls=[];control_audit=Counter()
 for sid,path in segments.items():
  d=path[0];key=group(d)
  if key in touched or sid in taken:status='structural_link_or_rename'
  elif len(path)<2:status='lt2years'
  elif allgroups[key]!={q['record_id'] for q in path}:status='disconnected_history'
  else:status='eligible'
  control_audit[status]+=1
  for q in path:q['control']=status=='eligible';q['event_segment']=sid in taken;q['control_status']=status
  if status=='eligible':
   rec={k:d[k] for k in ('segment','school','canonical_school','branch','dept_ko','stemm','broad','mid','sub')}
   controls.append(dict(rec,start_year=d['year'],end_year=path[-1]['year'],n_years=len(path),
                        same_category=len({(r['stemm'],r['broad'],r['mid'],r['sub']) for r in path})==1))
 years=[r for r in rows.values() if 'segment' in r]
 counts=dict(active_stemm=len(rows),node_attrition_by_record=dict(Counter(reason[d['node_id']] or 'eligible' for d in rows.values())),
  annual_rows=len(years),event_rows=sum(q['event_segment'] for q in years),control_rows=sum(q['control'] for q in years),
  all_segments=len(segments),control_attrition=dict(control_audit),
  total_candidates=len(audit),stemm_candidates=len(stem_events),
  rename_attrition=dict(Counter(d['reason'] for d in audit)),
  event_coverage=dict(n=len(events),core_changed=sum(e['core_changed'] for e in events),soft=sum(e['has_soft'] for e in events),
   verified=sum(e['verified'] for e in events),partial=sum(e['partial'] for e in events),
   paired_english=sum(bool(e['old_en'] and e['new_en']) for e in events),
   nearest_fallback=sum(e['old_en_year'] not in (None,e['event_year']-1) or e['new_en_year'] not in (None,e['event_year']) for e in events)))
 assert len({e['event_id'] for e in audit})==len(audit)
 assert all(e['old_ko']!=e['new_ko'] and e['old_segment']!=e['new_segment'] for e in events)
 for p in segments.values():
  assert len(p)==p[-1]['year']-p[0]['year']+1
  assert all(r['segment']==p[0]['segment'] and group(r)==group(p[0]) for r in p)
 assert not (set(c['segment'] for c in controls)&taken)
 assert len({q['record_id'] for q in years})==len(years)
 for k,items in [('years',years),('events',events),('controls',controls),('audit',audit)]:save(out,k,items)
 print(json.dumps(counts,ensure_ascii=False,indent=2))
 counts['sha256']={Path(path).name:digest(path) for path in (registry,stemm)}
 (out/'counts.json').write_text(json.dumps(counts,ensure_ascii=False,indent=2))
if __name__=='__main__':main(*sys.argv[1:])
