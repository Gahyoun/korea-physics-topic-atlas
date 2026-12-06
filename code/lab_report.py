"""Produce public aggregate Korean reports and charts. No person IDs or work IDs.
python lab_report.py NEW_DIR LSA_DIR [CITATION_DIR]
"""
import collections,html,json,math,sys,re
from pathlib import Path
import xml.etree.ElementTree as ET
MODELS={'LSA':'제목·초록','citation':'인용'}
POL={'main':'전체','prior':'당시 이전 논문만 연구단 기준으로','repeat':'두 해 이상 연구단을 표기한 경우','lagged':'처음 표기한 해를 사후 논문에서 제외','close':'사전 주제 코사인 0.5 이상','once':'연구자당 첫 사례 한 건','single':'같은 해 다른 연구단 첫 표기 없음','atlas':'물리학 논문만 연구단 기준으로'}
GROUPS={('서울대학교','institute of applied physics'):'서울대 Institute of Applied Physics',
        ('충남대학교','institute of quantum systems'):'충남대 Institute of Quantum Systems'}
SUB={'Electrical and Electronic Engineering':'전기전자공학','Materials Chemistry':'재료화학','Condensed Matter Physics':'응집물질물리',
     'Electronic, Optical and Magnetic Materials':'전자·광학·자성 재료','Atomic and Molecular Physics, and Optics':'원자·분자물리와 광학'}
def number(x):return f'{x:.3f}'
def signed(x):return '0.000' if abs(x)<.0005 else f'{x:+.3f}'.replace('-','−')
def interval(y):return signed(y[1])+' ~ '+signed(y[2])
def table(fields,rows):
 return '\n'.join('| '+' | '.join(map(str,v))+' |' for v in [fields,['---']*len(fields),*rows])
def forest(path,models):
 arr=[]
 for t in models:
  m=t['model']
  for i,key in enumerate(('main','prior','repeat','lagged')):
   if not (r:=t['results'].get(key)):continue
   arr.append((m,('전체','이전 논문으로만 정한 기준','두 해 이상 반복 표기','첫 표기 연도 제외')[i],r['n'],r['dif']))
 H=134+42*len(arr);W=824
 a=['<svg xmlns="http://www.w3.org/2000/svg" width="824" height="%d" viewBox="0 0 824 %d" role="img">'%(H,H),
    '<title>연구단 방향의 변화에서 비교 연구자의 변화를 뺀 값과 95% 재표집 범위</title>',
    '<rect width="100%" height="100%" fill="white"/><g font-family="Apple SD Gothic Neo, Noto Sans KR, Malgun Gothic, sans-serif">']
 def label(x,y,s,k=15,where='start',col='#233D56',w=400):
  a.append(f'<text x="{x}" y="{y}" font-size="{k}" text-anchor="{where}" fill="{col}" font-weight="{w}">{html.escape(str(s))}</text>')
 def rule(x0,y0,x1,y1,col,w=1):
  a.append(f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="{col}" stroke-width="{w}"/>')
 label(20,31,'연구단 방향의 변화 차이',20,w=700)
 label(805,30,'점은 평균, 선은 95% 재표집 범위',14,where='end')
 limit=max(.1,math.ceil(max(abs(v) for _,_,_,row in arr for v in row)*20)/20)
 X=lambda v:515+175*v/limit
 for j in (-1,-.5,0,.5,1):
  x=X(limit*j)
  rule(x,76,x,H-47,'#7C8FA4' if not j else '#DAE3EB',2 if not j else 1)
  label(x,65,('0' if not j else signed(limit*j).rstrip('0')),14,'middle')
 label(20,66,'자료');label(103,66,'표본');label(304,66,'건수',where='end');label(800,66,'평균',where='end')
 prev=None
 for i,(m,t,n,vals) in enumerate(arr):
  y=99+i*42;v,lo,hi=vals;col='#155B98' if m=='LSA' else '#A1440A'
  if prev!=m:
   label(20,y+5,MODELS[m],15,col=col,w=700)
   if prev is not None:rule(17,y-21,803,y-21,'#BAC9DB')
  prev=m
  label(103,y+5,t)
  label(304,y+5,n,where='end')
  rule(X(lo),y,X(hi),y,col,3)
  for z in (lo,hi):rule(X(z),y-5,X(z),y+5,col,2)
  a.append(f'<circle cx="{X(v):.2f}" cy="{y}" r="5.5" fill="{col}"/>')
  label(800,y+5,signed(v),16,'end',col,600)
 label(343,H-20,'← 비교자보다 작음',14)
 label(694,H-20,'비교자보다 큼 →',14,'end')
 path.write_text('\n'.join(a+['</g></svg>'])+'\n');ET.parse(path)
def name(v):return GROUPS[(v['institution'],v['unit'])]
def fill(models,out):
 replica=models.pop() if len(models)>2 else None
 a=models[0];res=a['results']['main'];cov=a['coverage']
 assert res['persons']>=5 and all(r['result']['persons']>=5 and r['result']['controls']>=5 for mod in models for r in mod['named'])
 parts=['# 연구단 표기가 새로 나타날 때 연구자의 주제도 달라질까?',
 f"**연구단의 공통 주제는 관측되지만, 소속 표기 뒤 연구자들의 주제가 그쪽으로 이동했는지는 불확실하다.** 제목·초록으로 분석한 {res['groups']}개 연구단에서 단체별 논문을 두 표본으로 나눠 구한 주제 방향의 코사인 유사도의 중앙값은 {number(cov['median_half'])}이었다. 소속 표기가 처음 관측된 연구자들이 비교 연구자보다 그 방향으로 더 움직인 정도는 **{signed(res['dif'][0])}**이었다. 95% 재표집 범위({interval(res['dif'])})에 0이 포함된다.",
 '학과 소속과 별도로 연구소·센터·사업단 등이 **같은 논문의 같은 저자**에 함께 기록된 첫해를 찾았다. 논문 주소의 첫 표기는 실제 합류 시점과 다를 수 있다. 활동하던 연구단을 뒤늦게 적거나 조직의 표기만 바꾸는 경우도 있다.',
 '## 연구단을 나타내는 두 벡터',
 '1. **공통 주제 벡터**는 연구단 소속 논문에서 그해 국내 물리학 논문의 평균을 뺀 값의 평균이다. 연구단이 물리학 전체와 어떤 점에서 다른지를 보여준다. 분석 대상자나 비교자의 논문을 연구단 기준에 다시 넣지 않았다.',
 '2. **연구 변화 벡터**는 연구단을 처음 표기한 개인의 전후 주제 변화에서, 사전 연구가 비슷했던 비교자의 동기간 변화를 빼고 평균한 것이다. 여러 연구자가 비슷한 방향으로 변해야 연구단 고유의 변화라고 해석할 근거가 생긴다.',
 '개인별 변화 차이를 연구단의 공통 주제 방향에 투영했다. 양수이면 비교자보다 연구단 방향으로 더 많이 이동했다. 이 값은 백분율이 아니다. 연구단마다 방향이 달라 전국 평균은 개인별 투영값을 평균했다.',
 '![소속 표기 전후의 변화 차이와 95% 재표집 범위](lab_shifts.svg)']
 headings=['자료','사례','연구자','비교자','연구단','표기자 변화','비교자 변화','차이','95% 범위']
 tab=[]
 for t in models:
  m=t['model'];r=t['results']['main']
  if not r:continue
  tab.append([MODELS[m],r['n'],r['persons'],r['controls'],r['groups'],signed(r['tr'][0]),signed(r['ct'][0]),signed(r['dif'][0]),interval(r['dif'])])
 parts+=[table(headings,tab),
   f"제목·초록에서 전후 변화 벡터의 평균 길이는 표기자 {number(res['case_size'][0])}, 비교자 {number(res['control_size'][0])}이다. 방향과 무관한 변화의 크기다. 비교자와의 사전 주제 유사도는 평균 {number(res['prefit'][0])}이고, 동일 대학·학과 계열에서 비교자를 찾은 것은 {res['n']}건 중 {res['same']}건이었다."]
 if len(models)>1:
  parts.append('인용 벡터가 있는 논문은 제목·초록 벡터가 있는 논문과 범위가 다르다. 인용 공간에서는 비교자를 다시 선정하고 연구단 방향도 다시 추정했다. 두 모형의 차이를 동일 표본에서 나타난 측정법의 차이로 해석할 수 없다.')
 if replica:
  r=replica['results']['main']
  parts.append(f"표와 그림은 인용 모형의 난수 시드 17 결과다. 시드를 29로 바꿔 다시 분석하면 {r['n']}건에서 변화 차이가 {signed(r['dif'][0])}이었다(95% 범위 {interval(r['dif'])}). 인용 공간에서 연구단 주제 방향의 분할 표본 유사도의 중앙값은 {number(models[-1]['coverage']['median_half'])}이었다.")
 parts+=['## 이름을 표시할 수 있는 연구소',
  '표기자와 비교자가 각각 5명 이상이고 기관명을 점검한 연구소만 표시했다. 이름은 논문 소속 표기다. 공통 주제의 일관성은 무작위로 둘로 나눈 독립 기준 논문의 방향이 얼마나 비슷한지 나타낸다. 변화의 일관성은 연구자 한 명의 변화 차이와 나머지 연구자들의 평균 변화 차이 사이의 코사인을 평균한 값이다. 두 지표 모두 1에 가까울수록 일관된다.']
 tab=[]
 for t in models:
  m=t['model']
  for q in t['named']:
   tab.append([MODELS[m],name(q),q['result']['persons'],q['refs'],number(q['split_half']),number(q['loo_direction']),signed(q['result']['dif'][0]),interval(q['result']['dif'])])
 parts +=[table(['자료','연구소','표기자','독립 논문','주제 일관성','변화 일관성','변화 차이','95% 범위'],tab),
 '### 어떤 연구주제가 관측됐나',
 '영문 제목·초록 분석의 독립 기준 논문에서 자주 나타난 OpenAlex 대표 주제의 소분야를 센 결과다. 주제명을 벡터 학습의 정답이나 연구단의 공식 전공으로 사용하지 않았다.']
 tab=[]
 for q in a['named']:
  names=', '.join(f'{SUB.get(n,n)} {v}편' for n,v in q['top_subfields'])
  tab.append([name(q),names,number(q['strength']),number(q['magnitude']),number(q['cos'])])
 parts+=[table(['연구소','자주 나타난 소분야','주제 벡터 길이','변화 벡터 길이','두 벡터의 코사인'],tab),
   '주제 벡터 길이는 그해 물리학 평균에서 연구단 평균이 벗어난 크기다. 변화 벡터 길이는 비교자의 변화를 뺀 뒤 연구소 단위로 평균한 벡터의 길이다. 사례가 적으면 우연한 변동만으로도 길이가 커진다. 공통 연구주제가 뚜렷해도 연구자별 변화의 방향까지 같다는 뜻은 아니다.',
   '## 조건을 바꾼 결과']
 tab=[]
 for t in models:
  for key,caption in POL.items():
   v=t['results'][key]
   if v:tab.append([MODELS[t['model']],caption,v['n'],signed(v['dif'][0]),interval(v['dif'])])
 parts.append(table(['자료','분석 조건','사례','변화 차이','95% 범위'],tab))
 parts+=['## 관측 범위와 방법',
  f"물리학 계열의 2014–25년 논문 {cov['physics']:,}편에서 자신의 저자 위치에 이 계열의 소속이 있고 KOAD가 논문별로 직접 연결한 연구자 {cov['direct_ko']}명을 찾았다. 물리교육과와 관련 분야는 제외했다. 기존 성과의 주제만으로 사람을 연결하지 않았다.",
  table(['조건',*[MODELS[t['model']] for t in models]],[[s,*[str(t['coverage'][k]) for t in models]] for k,s in [('vector','벡터가 있는 물리학 논문 수'),('direct_units','연구자·학과 계열·연구단 조합'),('first_2017_2023','2017–23년 첫 공동 소속 표기'),('two_sides','전후 각 2편 이상'),('nonalias','이전 유사 표기와 중복 제외'),('group_reference','연구단 독립 논문 10편 이상'),('matched','비교자 연결')]]+
      [['비교자 논문 제외 후 분석 가능',*[t['results']['main']['n'] if t['results']['main'] else '—' for t in models]]])]
 parts.append(Path(__file__).with_name('lab_method.tpl').read_text().strip())
 raw='\n\n'.join(parts)+'\n'
 assert not re.search(r'\b[AW]\d{8,}|\bK\d{6,}|namekey|person_id',raw)
 out.mkdir(parents=True,exist_ok=False)
 (out/'LABS.md').write_text(raw)
 forest(out/'lab_shifts.svg',models)
if __name__=='__main__':fill([json.loads((Path(d)/'summary.json').read_text()) for d in sys.argv[2:]],Path(sys.argv[1]))
