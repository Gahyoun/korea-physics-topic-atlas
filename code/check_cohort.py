"""Sanity checks for the scoped registry and paper links."""
import json,sys
from pathlib import Path
from collections import Counter
import pyarrow.parquet as pq
root=Path(sys.argv[1])
yrs=pq.read_table(root/'years.parquet').to_pylist()
ws=pq.read_table(root/'papers.parquet').to_pylist()
n=Counter((q['lineage'],q['year']) for q in ws)
a=json.loads((root/'audit.json').read_text())
hs=json.loads((root/'history.json').read_text())
assert len(ws)==len(set((q['wid'],q['lineage']) for q in ws))==34507
assert len({q['wid'] for q in ws})==29914
assert len(yrs)==918 and len(hs)==87
assert sum(len(q['names_ko']) for q in yrs)<=a['n_records']
assert sum(q['n_papers'] for q in yrs)==len(ws)
assert all(n[q['lineage'],q['year']]==q['n_papers'] for q in yrs)
for x in yrs:
 assert not any('물리치료' in q for q in x['names_ko'])
 if x['track']=='education':
  assert all(('physical education' not in q.lower() and 'biology education' not in q.lower()) for q in x['names_en'])
assert any(e['since']=='2024-03' and e['earlier_date']=='2022-09-29' for h in hs for e in h['events'])
assert len(set(h['campus'] for h in hs if h['school']=='강원대학교' and h['track']=='physics'))==3
assert not any('aid' in q or 'person_key' in q or 'raw' in q for q in ws)
print(a['unique_papers'],a['links'],a['lineages'])
