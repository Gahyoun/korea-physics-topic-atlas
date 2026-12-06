from dist import *
D=Path(sys.argv[1]);m=json.loads((D/'mcs.json').read_text())
approved={(r['id'],r['wid']) for r in rows(D,'scope') if r['registered']}
for d in m['cases']+m['controls']:
 d['works']={k:[w for w in ws if (d['id'],w) in approved] for k,ws in d['works'].items()}
res,v=study(m,load(D,'mcs17'))
(D/'mcs17_registered.json').write_text(json.dumps(res,ensure_ascii=False))
for d in res:print(d['school'],d['windows'][0]['change'],flush=True)
# Trend in the years unused by the endpoint definition of the time axis
from scipy.stats import spearmanr
hist={u['lineage'] for u in json.loads((D/'history.json').read_text()) if u['track']=='physics'}
years=defaultdict(set)
for r in rows(D,'papers'):
 if r['lineage'] in hist:years[r['year']].add(r['wid'])
for key in ['phy17','phy29']:
 V=load(D,key)
 def period(yr):return np.array([V[i] for y in yr for i in sorted(years[y]) if i in V]).mean(0)
 org=period(range(2014,2017));u=norm(period(range(2023,2026))-org)
 t=list(range(2017,2023))
 p=[(period([y])-org)@u for y in t]
 print(key,t,np.round(p,4),spearmanr(t,p).statistic,flush=True)
