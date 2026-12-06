"""python probe_report.py AGGREGATE_DIR NEW_PUBLIC_DIR"""
from pathlib import Path
import html,json,sys,math,re
import xml.etree.ElementTree as ET
def fmt(x):return '—' if x is None else '0.000' if abs(x)<.0005 else f'{x:+.3f}'.replace('-','−')
def label(r):return r['school'].replace('대학교','대').replace('국립','')
def tab(labels,items,k=1):
 return '\n'.join('| '+' | '.join(str(h) for h in row)+' |' for row in [labels,['---']*k+['---:']*(len(labels)-k),*items])
def svg(p,rows):
 a=['<svg xmlns="http://www.w3.org/2000/svg" width="824" height="364" viewBox="0 0 824 364" role="img"><title>명칭 변경 전후 주제 점수 차이와 비교 대학의 95% 범위</title><rect width="100%" height="100%" fill="white"/><g font-family="Apple SD Gothic Neo, Noto Sans KR, Malgun Gothic, sans-serif">']
 def text(x,y,t,z=15,fg='#233B51',at='start',weight=400):
  a.append(f'<text x="{x:.1f}" y="{y:.1f}" fill="{fg}" font-size="{z}" text-anchor="{at}" font-weight="{weight}">{html.escape(t)}</text>')
 def line(x,y,x1,y1,w=1,fg='#D4E2EB'):
  a.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke-width="{w}" stroke="{fg}"/>')
 def point(x,y,col):a.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="{col}"/>')
 text(20,34,'개명 직전과 직후의 주제 변화',19,weight=700)
 point(494,28,'#283D57');text(508,33,'비교 평균을 뺀 값')
 line(656,28,679,28,6,'#ABBDCC');text(690,33,'가상 개편 95%')
 for model,name,col,b in [('LSA','제목·초록','#175690',275),('cite17','참고문헌 연결','#AA4312',636)]:
  X=lambda v:b+140*v/.2
  text(b,73,name,17,col,'middle',700)
  for j in [-2,-1,0,1,2]:
   x=X(j/10)
   text(x,100,str(j/10) if j else '0',14,at='middle')
   line(x,111,x,312,1 if j else 2,'#D4E2EB' if j else '#657D98')
  for i,r in enumerate(rows):
   q=r['models'][model]['after'];y=132+40*i
   assert all(abs(q[key])<.2 for key in ['net','lo','hi'])
   if model=='LSA':text(21,y+5,label(r),16,weight=600)
   line(X(q['lo']),y,X(q['hi']),y,6,'#ABBDCC');point(X(q['net']),y,col)
 text(410,344,'양수는 비교 평균보다 새 명칭의 주제 쪽으로 더 이동했다는 뜻입니다.',14,at='middle')
 p.write_text('\n'.join(a+['</g></svg>'])+'\n');ET.parse(p)
def years(y):
 if not y:return '—'
 return str(y[0]) if len(y)==1 else f'{y[0]}–{str(y[-1])[-2:]}'
def render(folder,out):
 s=json.loads((Path(folder)/'name_stats.json').read_text())
 rows=[r for r in s['rows'] if r.get('reason')=='ok']
 ph=sorted([r for r in rows if r['field']=='physics'],key=lambda r:(r['label']!='semi',r['year'],r['school']))
 others=[q for q in rows if q['field']!='physics']
 assert len(ph)==5 and len(others)==3 and s['n_shared']==1751
 for r in rows:
  for view in r['models'].values():
   for p in ('before','after'):
    if p not in view:continue
    q=view[p];assert q['lo']<q['net']<q['hi'] and abs(q['net']-q['positive_net']+q['negative_net'])<1e-9
 out=Path(out);out.mkdir(exist_ok=False,parents=True)
 svg(out/'name_direction.svg',ph)
 intro=['# 새 학과명에 담긴 주제 쪽으로 연구가 움직였을까?',
  '**창원대와 목포대는 개편 뒤 반도체 쪽으로, 강원대는 개편 전에 그 방향으로 움직였다.** 가천대는 개편 첫해에 반대 방향이었다. 다만 물리학 다섯 사례의 변화는 모두 명칭을 유지한 대학에서도 관측할 수 있는 변동 범위 안에 있었다.',
  '물리학과가 다른 물리학과와 덜 비슷해지는 것만으로는 어떤 주제에 가까워지는지 알기 어렵다. 이 분석은 외부 대학에서 반도체나 데이터·정보 관련 표현이 나온 논문과 해당 표현이 없는 논문을 구별해 **새 명칭이 가리키는 연구 방향**을 측정했다. 제목·초록과 참고문헌 관계를 따로 분석하되 두 시기의 논문 표본은 두 모형에서 동일하게 맞췄다.',
  '## 물리학과 다섯 사례',
  '![새 명칭 쪽의 변화와 비교대학의 변동 범위](name_direction.svg)',
  '점은 개명 직전에서 직후까지 변화에서 같은 기간 비교대학 평균 변화를 뺀 값이다. 회색 선은 개명하지 않은 학과에 같은 해와 편수를 적용한 변화의 중앙 95% 구간이다. **개편 학과 추정치의 신뢰구간으로 해석할 수 없다.** 양수는 새 명칭의 연구에 상대적으로 더 가까워진 경우다.']
 def shifts(items):
  out=[]
  for r in items:
   out.append([label(r),r['year'],r['new'],*[fmt(r['models'][m].get(tag,{}).get('net')) for m in ('LSA','cite17') for tag in ['before','after']],
    fmt(r['models']['cite29'].get('after',{}).get('net'))])
  return tab(['대학','변경 연도','새 학과명','제목·초록 이전','제목·초록 이후','인용 이전','인용 이후','인용 이후 재학습'],out,3)
 intro +=[shifts(ph),
  '‘이전’은 개편 6–4년 전에서 3–1년 전까지, ‘이후’는 3–1년 전에서 개편 당해와 이어지는 최대 2년까지의 변화다. 인용은 참고문헌 그래프의 첫 학습 결과와 다른 난수 시드로 재학습한 결과를 함께 제시했다.',
  '## 명칭에 해당하는 용어와 기존 물리학 연구',
  '같은 비교 대학에서 세 가지 고정 기준을 만들었다. ① 새 주제 **표현이 있는 논문**, ② 해당 **표현이 없는 논문**, ③ **두 종류를 모두 포함한 일반 물리학과 논문**이다. 앞의 그림과 표는 ①과 ②의 차이를 쓴다. 아래 표에서는 ①과 ③을 각각 측정해, 새 방향으로 이동할 때 기존 물리학과 연구와의 유사도가 실제로 낮아졌는지도 살폈다.']
 def rates(r):return ' → '.join('—' if n<5 else f'{q*100:.1f}%' for n,q in zip(r['n'],r['freq']))
 intro +=[tab(['대학','용어 언급률 · 세 시기','새 주제 ①','표현 없음 ②','일반 물리학 ③','① − ③'],[
   [label(r),rates(r),*[fmt(r['models']['LSA']['after'][k]) for k in ('positive_net','negative_net','generic_net','vs_generic')]] for r in ph],2),
  '언급률은 대상 학과 논문의 실제 비율이다. 오른쪽 네 열은 제목·초록 코사인 유사도의 직전·직후 변화에서 비교 평균을 뺀 값이다. 차이는 반올림 전에 계산했다.',
  '- **강원대**의 반도체 표현은 18.5% → 32.5% → 50.0%로 늘었다. 직후에는 ①과 ②에 대한 실제 유사도가 각각 약 0.011씩 올라, 두 기준의 상대 점수는 거의 변하지 않았다. 직전 기간에는 2022년 개편 추진 공개 이후의 연구도 포함된다.',
  '- **창원대**는 새 주제 유사도가 커졌지만 일반 물리학과의 유사도는 거의 그대로였다. **목포대**는 새 주제 쪽으로 이동하고 일반 물리학과는 조금 멀어졌다. 목포대의 사후 표본은 7편뿐이다.',
  '- **공주대**의 데이터·정보 점수 증가는 ①에 더 가까워져서라기보다 ②에 대한 유사도가 더 크게 떨어진 결과다. 인용 변화량의 부호도 학습 시드에 따라 달랐다.',
  '- **가천대**는 이전 나노물리학과 시기를 제외해 물리학과가 된 2020년부터 관측했다. 직후는 2025년 한 해뿐이다.',
  '## 수학·컴퓨터 분야에서 비교할 수 있는 사례',
  shifts(others),
  '한양대 ERICA 수리데이터사이언스와 국립부경대 컴퓨터·인공지능공학부는 개편 이전의 인용 점수가 증가했다. 부경대의 직후는 4편만 남아 계산하지 않았다. 제주대와 한양대 ERICA의 직후는 모형 간 방향이 일치하지 않았다. 이들 학과의 일대일 계보는 명칭 유사도로 추정됐으며, 수학과·컴퓨터공학과의 비교 표본이 응용수학과나 전산통계학과의 기존 정체성을 정확히 대신하지는 않는다.',
  '수학·컴퓨터 분야의 23개 명칭 변경 후보에서 데이터, AI·인공지능, 보안·암호가 명시된 11건을 검토했다. ‘정보’·‘소프트웨어’·‘융합’처럼 정의에 따라 방향이 달라지는 이름에는 별도 지표를 부여하지 않았다. 해당 사전이 없는 항공 분야도 제외했다. 11건 중 7건은 기간별 논문 수가 부족했고, 국민대 정보보안암호수학과는 외부 수학과의 사전 보안·암호 논문이 부족했다.',
  '## 표본과 분류 진단',
  '연도 아래 편수는 공유 논문 등을 제외한 공통 표본이다. AUC는 기준에 쓰지 않은 대학에서 해당 용어의 출현을 얼마나 잘 구분하는지 나타낸다. 0.5가 무작위 수준이다.']
 kw=s['extras']['Kangwon'];sec=s['extras']['security']
 assert kw['n']==[62,51,45] and sec['n']==[0,13,15] and sec['marker_n']==19
 intro[-2:-2]=['## 공동논문과 부족한 기준 자료를 보완하면',
  '**강원대의 사후 45편 중 22편을 쓴 이유**는 2024–25년 춘천 계열의 영문 제목·초록 45편 중 23편이 다른 분석 대상이나 비교 학과에도 연결됐기 때문이다. 45편 모두 인용 벡터가 있었다. 공동논문을 강원대 표본에만 되돌리고 비교 학과에서는 계속 제외하면 세 시기의 편수는 62, 51, 45편이다. 반도체 언급률은 19.4% → 29.4% → 35.6%로 나타났다. 개명 이전에 변화가 더 컸다는 해석은 유지된다.',
  '**국민대 정보보안암호수학과**는 2017년 이전 외부 수학과의 암호·보안 용어 논문이 4편뿐이다. 기준을 2014–25년 전체로 넓히고 한쪽 표본의 최소 편수를 20편에서 10편으로 낮춰 별도로 계산했다. 외부에서 기준에 쓸 수 있는 용어 논문은 19편이었다. 국민대의 직전 13편과 직후 15편에서 용어 비율은 15.4%에서 20.0%가 됐지만 두 모형의 방향은 일치하지 않았다. 개편 후의 정보까지 사용한 탐색적 비교다.',
  shifts([kw,sec])]
 tabrows=[]
 for r in ph+others:
  tabrows.append([label(r),*[f'{years(ys)} · {n}편' for ys,n in zip(r['years'],r['n'])],r['controls'],
  *[f"{r['models'][k]['auc']:.3f}" for k in ('LSA','cite17')]])
 intro+=[tab(['대학','초기','직전','직후','비교 학과','제목·초록 AUC','인용 AUC'],tabrows,4),
 '### 명칭을 유지한 학과에서 나타난 변동',
 '각 행의 양끝은 같은 연도와 편수에서 모의 추출한 변화 차이의 2.5·97.5 백분위다. 가운데 값은 실제 대상 학과에서 관측한 변화 차이다.']
 def part(v,tag):
  if tag not in v:return '—'
  q=v[tag];return f"{fmt(q['lo'])} … **{fmt(q['net'])}** … {fmt(q['hi'])}"
 intro+=[tab(['대학','자료','이전','이후'],[[label(r),name,part(r['models'][k],'before'),part(r['models'][k],'after')] for r in ph+others for k,name in [('LSA','제목·초록'),('cite17','인용')]],2),
  Path(__file__).with_name('probe_method.tpl').read_text().strip()]
 raw='\n\n'.join(intro)+'\n'
 assert not re.search(r'\b[AW]\d{7,}|namekey|person_key',raw)
 (out/'ALIGNMENT.md').write_text(raw)
if __name__=='__main__':render(*sys.argv[1:])
