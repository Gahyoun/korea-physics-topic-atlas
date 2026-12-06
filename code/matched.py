"""Same-paper, same-unit, same-window comparison for reference and abstract studies."""
from dist import *
D=Path(sys.argv[1]);os.umask(0o077)
for xtype,ntype,data in [('text','phy17',physics(D)),('mtext','mcs17',json.loads((D/'mcs.json').read_text()))]:
 x=load(D,xtype);n=load(D,ntype)
 ids=sorted(set(x)&set(n))
 for k,v in [(xtype,x),(ntype,n)]:
  s,_=study(data,{i:v[i] for i in ids})
  (D/(k+'_same.json')).write_text(json.dumps(s,ensure_ascii=False))
