"""Run on each private aggregate folder. No identifiers revealed."""
from pathlib import Path
import sys,json,re,numpy as np
for loc in map(Path,sys.argv[1:]):
 summary=(loc/'summary.json').read_text()
 assert not re.search(r'\b[AW]\d{7,}|@[a-z]|person_id|namekey',summary)
 rows=json.loads(summary)
 for r in rows['results'].values():
  if not r:continue
  assert min(r['persons'],r['controls'])>=5
  assert np.isclose(r['tr'][0]-r['ct'][0],r['dif'][0])
 ts=np.load(loc/'group_tensors.npz',allow_pickle=False)
 assert ts['tensor'].shape==(len(rows['named']),7,rows['dim'])
 for m,s in zip(ts['tensor'],rows['named']):
  assert min(s['result']['persons'],s['result']['controls'])>=5
  assert s['refs']>=10
  assert np.allclose(m[3]-m[2]-(m[5]-m[4]),m[6])
  assert np.isclose(np.dot(m[1],m[6]),s['result']['dif'][0])
 print('Verified',rows['model'], ts['tensor'].shape)
