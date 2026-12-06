"""Regenerate duration statistics and charts using stored aggregate contrasts."""
import json,sys,os
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt, font_manager as fm
D,P=map(Path,sys.argv[1:])
font=os.getenv('KFONT','/System/Library/Fonts/AppleSDGothicNeo.ttc')
fm.fontManager.addfont(font)
plt.rcParams.update({'font.family':fm.FontProperties(fname=font).get_name(),'axes.unicode_minus':False,'font.size':11})
def read(k):
 return {x['id']:x for x in json.loads((D/(k+'.json')).read_text())}
seed=lambda s:read(f'phy{s}_dist')|read(f'mcs{s}_dist')
db,b=seed(17),seed(29)
text=read('text_same')|read('mtext_same')
cite=read('phy17_same')|read('mcs17_same')
assert set(db)==set(b) and set(text)==set(cite)
def fmt(a):return f'{a:+.3f}'.replace('-','−')
def ci(x):return f'{fmt(x[0])} [{fmt(x[1])}, {fmt(x[2])}]'
def ok(i,t,strict=False):
 return all(w['excess'][0]>0 and w['change'][int(strict)]>0 for w in (z[i]['windows'][str(t)] for z in (db,b)))
def run(i,strict=False):
 w=db[i]['windows'];dur=0
 for t in range(0,12,2):
  if str(t) not in w:return (dur,'관측 종료')
  if not ok(i,t,strict):return (dur,'첫 구간 미충족' if not dur else '다음 구간 미충족')
  dur+=w[str(t)]['b']-w[str(t)]['a']+1
def plateau(i,tol):
 win=db[i]['windows']
 eligible=False
 for t in range(0,6,2):
  r=[t,t+2,t+4]
  if not all(str(k) in win and win[str(k)]['b']-win[str(k)]['a']==1 for k in r):continue
  eligible=True
  if all(ok(i,k) for k in r) and all(max(abs(v) for v in z[i]['windows'][str(k)]['step'][1:])<=tol for z in (db,b) for k in r[1:]):
   return str(win[str(t)]['a'])
 return '미확인' if eligible else '기간 부족'
def table_header(cols):
 return '| '+' | '.join(cols.split('/'))+' |\n|'+' --- |'*len(cols.split('/'))+'\n'
def line(*v):return '| '+' | '.join(map(str,v))+' |\n'
def style(ax):
 ax.spines[['top','right','left']].set_visible(False)
 ax.grid(axis='y',alpha=.2)
 ax.axhline(0,c='#506273',lw=1,zorder=1)
 ax.tick_params(length=0,pad=7)
def show(ax,wins):
 style(ax)
 for j,ws in enumerate(wins):
  for t,v in ws.items():
   x=v['a'] + j*.10
   c='#006989' if not j else '#995619'
   val,lo,hi=v['change']
   ax.plot(x,val,marker='o' if not j else 'x',markersize=6,c=c,zorder=3)
   if not j:ax.plot([x]*2,[lo,hi],lw=4,c='#90c8df')
   if str(int(t)-2) in ws:ax.plot([x-2,x],[ws[str(int(t)-2)]['change'][0],val],c=c,lw=1,ls='--' if j else '-')
 ax.axvline(wins[0]['0']['a']-.75,ls=':',lw=1,c='#445768')
 ax.set_xticks([v['a'] for v in wins[0].values()],[str(v['a'])+('–'+str(v['b'])[2:] if v['a']!=v['b'] else '') for v in wins[0].values()],rotation=25)
 ax.set_ylabel('초과거리 변화 ΔE')
body={};resp={};sat={}
for i,u in db.items():
 w,v=u['windows'],b[i]['windows']
 assert set(w)==set(v)
 name=u['school'].replace('대학교','대').replace('국립','')
 slug=u['school'].replace('(','_').replace(')','')
 loc=P/'universities'/slug;loc.mkdir(parents=True,exist_ok=True)
 d,end=run(i);a=run(i,True)[0]
 sat[i]=[plateau(i,t) for t in [.01,.02,.04]]
 resp[i]={'duration':d,'reason':end,'lower_bound_duration':a,'plateau':sat[i]}
 category=u['category']
 body.setdefault(category,table_header('대학·그래프/연도/개편 후 명칭/직전→직후 편수/비교대학 수/D/동수 차이/ΔE [95% 범위]/연속 구간/포화'))
 g=w['0']
 length=(f'{d}년'+('⋆' if end=='관측 종료' else '')) if d else '—'
 body[category]+=line(f"[{name}](universities/{slug}/)",u['year'],u['new'],f"{w['-2']['n']} → {g['n']}",len(u['ref']),f"{g['dist']:.3f}",fmt(g['cosgap']),ci(g['change']),length,sat[i][1])
 fig,ax=plt.subplots(figsize=(8,4.3),layout='constrained');show(ax,[w,v])
 ax.set_title(f"{name}    {u['old']} → {u['new']}   ·   {u['year']}년",loc='left',pad=12)
 fig.supxlabel('파랑 ● 첫 학습과 95% 범위    갈색 × 재학습    세로 점선 뒤부터 개편 후',size=10)
 fig.savefig(loc/'distance.png',dpi=155);plt.close(fig)
 page=f"# {u['school']} · {u['new']}\n\n![비교대학 대비 초과거리 변화](distance.png)\n\n[지표와 표본 구성](../../IDENTITY.md) · [새 명칭의 주제와 얼마나 가까워졌나](../../ALIGNMENT.md)\n\n"
 if i=='15927':page+='**조직 계승과 주소 표기가 불확실한 사례다.** 사후 표본은 대부분 종전 수학과 표기다.\n\n'
 page+=f"개편 직전 두 해가 기준이다. 양의 차이가 두 번의 학습에서 이어진 구간은 {d}년({end}), 변화량의 95% 범위 하한까지 양수인 구간은 {a}년이다. 0년은 개편 직후 조건을 만족하지 않았다는 뜻이다.\n\n"
 page+=table_header('관측년/편수/D/동수 차이/E/ΔE [95% 범위]/재학습 ΔE/공통 표본 편수/공통 제목·초록 ΔE/공통 인용 ΔE')
 for t,o in w.items():
  cross=['—']*3
  if i in text and t in text[i]['windows']:
   x,y=text[i]['windows'][t],cite[i]['windows'][t]
   assert x['n']==y['n'] and text[i]['ref']==cite[i]['ref']
   cross=[x['n'],fmt(x['change'][0]),fmt(y['change'][0])]
  page+=line(f"{o['a']}–{o['b']}" if o['b']!=o['a'] else o['a'],o['n'],f"{o['dist']:.3f}",fmt(o['cosgap']),fmt(o['excess'][0]),ci(o['change']),fmt(v[t]['change'][0]),*cross)
 page+='\n**인용 기준 비교대학**\n\n'+', '.join(u['ref'])+'\n'
 if i in text:page+='\n**공통 표본의 비교대학**\n\n'+', '.join(text[i]['ref'])+'\n'
 (loc/'README.md').write_text(page)
for key in [0,1,2]:
 print('saturation',key,[v[key] for v in sat.values()])
(D/'duration.json').write_text(json.dumps(resp,ensure_ascii=False))
tmpl=Path(__file__).with_name('identity.tpl').read_text()
for k,v in body.items():tmpl=tmpl.replace('@@'+k+'@@',v)
(P/'IDENTITY.md').write_text(tmpl)
