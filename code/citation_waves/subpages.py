"""Render the citation-wave companion pages from audited aggregate data."""
import csv
import json
import shutil
from html import escape
from pathlib import Path
from urllib.parse import urlencode


def txt(value):
    return escape(str(value), quote=True)


def count(value):
    return '—' if value is None else f'{value:,}'


def probability(value):
    return '—' if value is None else f'{value:.3g}'


def shell(key,title,intro,body,script=''):
    nav=[('waves','../physics.html','연구 흐름'),('periods','../periods/','대학별 특화 시기'),('methods','../physics-methods/','자료와 방법')]
    links=''.join('<a href="'+url+'"'+(' aria-current="page"' if page==key else '')+'>'+lab+'</a>' for page,url,lab in nav)
    return f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{txt(title)} · 한국 물리학 연구 흐름</title><meta name="description" content="{txt(intro)}">
<link rel="icon" href="../../assets/waves-mark.svg?v=circle" type="image/svg+xml"><link rel="stylesheet" href="../../assets/krds_tokens.css">
<link rel="stylesheet" href="../waves.css"><link rel="stylesheet" href="../sections.css">{script}</head>
<body class="subpage {key}-page"><a href="#main" class="skip">본문 바로가기</a><header><div class="wrap top"><a class="brand" href="../physics.html"><img src="../../assets/waves-mark.svg?v=circle" width="32" height="32" alt="">한국 물리학 연구 흐름</a><nav aria-label="연구 지도 메뉴">{links}</nav></div></header>
<main class="wrap" id="main"><div class="sub-intro"><h1>{txt(title)}</h1><p>{txt(intro)}</p></div>{body}</main>
<footer><div class="wrap"><a href="../">연구 흐름</a><a href="https://github.com/Gahyoun/korea-physics-topic-atlas">GitHub ↗</a></div></footer></body></html>'''


def grid(caption,headers,rows):
    head=''.join(f'<th scope="col">{txt(c)}</th>' for c in headers)
    return f'<div class="table-scroll" role="region" aria-label="{txt(caption)}" tabindex="0"><table><caption>{txt(caption)}</caption><thead><tr>{head}</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'


def row(vals):
    return '<tr><th scope="row">'+txt(vals[0])+'</th>'+''.join(f'<td>{txt(v)}</td>' for v in vals[1:])+'</tr>'


def methodology(fields,methods,refs,label_heads,label_rows,meta,model):
    names={f['id']:f['label'] for f in fields}
    refs=refs+[('대학알리미','https://www.academyinfo.go.kr/'),('OpenAlex','https://openalex.org/')]
    parts=['<section id="method"><h2>표본과 인용 군집</h2><div id="methods">']
    for k,v in methods:
        parts.append('<h3>'+txt(k.replace('¹ ',''))+'</h3><p>'+txt(v)+'</p>')
    parts+=['<p>'+ ' · '.join(f'<a href="{txt(url)}">{txt(title)}</a>' for title,url in refs)+'</p></div></section>']
    equations = Path(__file__).with_name('graph-method.html').read_text(encoding='utf-8')
    parts.append(equations.replace('{{edges}}', f"{model['train_graph_edges']:,}").replace(
        '{{modularity}}', f"{model['train_modularity']:.4f}"))
    parts.append(f'''<section id="testing"><h2>동일 분야의 편수 증가와 다중비교 보정</h2>
<p>학교별·인용 군집별로 직전 3년과 현재 3년을 비교했다. 두 기간은 서로 겹치지 않는다. 현재 기간의 종료연도는 2019년부터 2025년까지다. 대학 간 공동 논문은 해당 학교에 한 편으로 귀속하고, 그 학교가 참여한 논문을 뺀 전국 고유 논문을 비교 대상으로 삼았다.</p>
<p>두 기간 각각에서 해당 학교의 분야 논문 편수와 다른 대학의 같은 분야 논문 편수로 2×2 분할표를 만들었다. 다른 대학의 편수가 직전 o₀편에서 현재 o편이 됐다면 학교의 기준 편수는 직전 학교 편수 k₀ × o/o₀다. 실제 학교 편수 k에서 이 값을 뺀 것이 특화 초과 편수다. 소수점은 기대 편수에서 생긴다. 학교의 실측 증가량은 k − k₀다.</p>
<p>여섯 해 모두 학교의 학과 등록 또는 논문을 확인했고 다른 대학에도 이 분야 논문이 직전·현재 각각 1편 이상 있을 때 검정했다. 학교 쪽 편수가 0인 경우도 포함했다. 적격 비교 {meta["eligible_tests"]:,}건에 단측 Fisher 정확검정을 적용하고 전체 검정군에서 Benjamini–Yekutieli(BY) 방식으로 p값을 보정했다. 학교 실측 증가와 초과 편수가 모두 양수이고 BY q≤0.05인 창을 표시했다. 50명 이상 공저 논문을 뺀 자료에서도 적격 비교를 다시 구성해 별도로 보정했다. 한 학교·분야에서 표시 기준을 통과한 연속 종료연도를 한 구간으로 묶었다. 정점은 이 중 초과 편수가 가장 큰 현재 3년이다. 표시한 p와 q는 정점 창의 값이다. 이동창은 자료를 공유한다. 논문 소속 누락, 연구팀 규모, 인용 군집 분류와 공동 게재 관행의 차이는 남는다. 50명 이상 공저 논문을 빼도 {meta["period_count"]}개 정점 중 {meta["peaks_large_team_excluded_significant"]}개가 기준을 통과했다. 참고문헌 20%를 무작위로 제외하고 군집과 검정을 다시 구하면 {meta["periods_survive_each_partition"]["reference_omission_20pct"]}개가 통과했다.</p>
<p><a href="../periods/">편수로 본 대학별 특화 시기</a> · <a href="https://doi.org/10.1214/aos/1013699998">Benjamini·Yekutieli (2001)</a></p></section>''')
    parts.append('''<section id="divisionMap"><h2>한국물리학회 12개 분야와 인용 군집</h2>
<p>한국물리학회 70년사에 수록된 분과 명칭을 참조해 58개 군집에 대표 분야 하나씩을 붙였다. 중심 논문과 제목·초록에서 나타난 특징적 용어, 주로 공유한 문헌의 제목을 대조했다. 대표 분야 기준으로는 각 논문을 한 번 센다. 연구 흐름의 ‘겸분야 포함’을 선택하면 대표·보조 분야가 겹치는 군집도 표시한다. 이때 한 분야 안에서는 논문을 한 번만 세지만 여러 분야의 합에는 중복이 생길 수 있다. 39개 군집이 직접 대응했고 17개는 경계에, 2개는 약한 대응에 해당했다. 학회가 개별 논문에 부여한 분과와의 일치 여부는 측정하지 않았다.</p>''')
    parts.append(f'<p><a href="{txt(fields[0]["source"])}">한국물리학회 70년사 · 분과 편 목차</a> · <a href="../kps-fields.json" download>분야 대응표 JSON</a></p>')
    fit={'direct':'직접 대응','boundary':'경계','weak':'약한 대응'}
    for f in fields:
        parts.append(f'<details class="division" id="field-{f["id"]}"><summary>{txt(f["label"])} <span>{len(f["clusters"])}개 군집 · 학습 논문 {f["n_train"]:,}편</span></summary><p>학회 자료 명칭은 {txt(f["official_label"])}이다.</p>')
        if f.get('note'):parts.append('<p>'+txt(f['note'])+'</p>')
        for item in f['assignments']:
            other=' · '.join(names[g] for g in item['secondary'])
            parts.append(f'<div class="mapping"><h3>{item["cluster"]} · {txt(item["label"])}</h3><p>{txt(item["rationale"])}</p><small>{fit[item["fit"]]}'+(' / 보조 분야 '+txt(other) if other else '')+'</small></div>')
        parts.append('</details>')
    parts.append('</section><section id="labels"><h2>군집별 대표 용어와 안정성</h2><details><summary>58개 인용 군집의 검산 결과</summary>')
    parts.append(grid('2014–2025년 인용 군집', [h.replace('¹','') for h in label_heads],[row(z) for z in label_rows]))
    parts.append('</details><div class="downloads"><a href="../labels.json" download>군집별 근거 JSON</a><a href="../stability.csv" download>모형 민감도 CSV</a><a href="../annual.csv" download>학교·연도별 집계 CSV</a><a href="../report.md">연구 노트</a></div></section>')
    parts.append('<section id="journals"><h2>저널별 인용 군집과 OpenAlex 분류</h2><p>저널별 분류표에는 같은 저널의 논문이 어느 군집과 토픽에 걸쳐 있는지 기록했다. 논문별 표에는 배정 또는 유보 사유, 공유 참고문헌으로 연결된 이웃 수, 군집 안의 지지 비율과 물리학회 분야의 해석 근거가 있다.</p><nav class="downloads" aria-label="분류 근거 내려받기"><a download href="../data/journal-classification.csv">저널별 분류 CSV ↓</a><a download href="../data/paper-classification.csv">논문별 분류 근거 CSV ↓</a><a href="../data/classification-guide.md">열 설명과 판정 기준</a></nav><div id="journalExplorer"></div></section>')
    return ''.join(parts)


def spark(annual,stroke,fill,start,end):
    points=[r['k'] if r['observed'] else None for r in annual]
    height=max(24,max((v for v in points if v is not None),default=0)+8)
    base=height-4
    x=lambda i:5+i*20
    segments=[];run=[]
    for i,k in enumerate([*points,None]):
        if k is None:
            if run:segments.append(run);run=[]
        else:run.append((x(i),base-k))
    def description(r):
        if not r['observed'] or r['k'] is None:return '미관측'
        return f'{r["k"]}편'
    desc=' · '.join(f'{r["year"]}년 {description(r)}' for r in annual)
    paths=[]
    for run in segments:
        coords=' '.join(f'{a} {b}' for a,b in run)
        paths.append(f'<path d="M {coords} L {run[-1][0]} {base} L {run[0][0]} {base} Z" fill="{fill}" fill-opacity=".34"/>')
        paths.append(f'<path d="M {coords}" fill="none" stroke="{stroke}" stroke-opacity=".68" stroke-width="1.6" vector-effect="non-scaling-stroke"/>')
        paths.extend(f'<circle cx="{a}" cy="{b}" r="1.65" fill="{stroke}" fill-opacity=".68"/>' for a,b in run)
    first=x(start-2-annual[0]['year'])-4
    last=x(end-annual[0]['year'])+4
    targets=[]
    for i,r in enumerate(annual):
        left=0 if i==0 else x(i)-10
        right=230 if i==len(annual)-1 else x(i)+10
        n=r['k'] if r['observed'] and r['k'] is not None else ''
        targets.append(f'<rect data-year="{r["year"]}" data-count="{n}" x="{left}" y="0" width="{right-left}" height="{height}" fill="transparent"><title>{r["year"]}년 · {description(r)} · 논문 목록 열기</title></rect>')
    return (f'<svg role="img" aria-label="{txt(desc)}" viewBox="0 0 230 {height}" preserveAspectRatio="none" style="height:{height}px"><title>{txt(desc)}</title>'
            f'<rect x="{first}" y="0" width="{last-first}" height="{base+1}" fill="#edf2f7"/>'
            f'<line x1="5" x2="225" y1="{base}" y2="{base}" stroke="#c2cdd5"/>'
            +''.join(paths+targets)+'</svg><span class="spark-years"><span>2014</span><span>2025</span></span>')


def episode(z,series,label,category,color):
    c=z['cluster'];school=z['school']
    q=urlencode(dict(view='school',school=school,focus=c,year=z['peak']))
    years=(str(z['start']) if z['start']==z['end'] else str(z['start'])+'–'+str(z['end']))
    data=' '.join(f'data-{k}="{txt(v)}"' for k,v in [('school',school),('cluster',c),('field',category),('length',z['length'])])
    width=z['length'];status='단일 창' if width==1 else f'{width}개 연속 창'
    s=f'<details class="episode" id="{z["id"]}" {data}><summary>'
    s+=f'<span class="place"><strong>{txt(school)}</strong><span>{txt(label)}</span></span>'
    s+=f'<span class="ep-graph">{spark(series["annual"],color["stroke"],color["color"],z["start"],z["end"])}</span>'
    s+=f'<span class="ep-years"><strong>{years}</strong><small>종료연도 · {status}</small></span><span class="ep-stat"><strong>{z["excess"]:+,.1f}편</strong><small>BY q {probability(z["q_by"])}</small></span></summary>'
    s+=f'<div class="ep-detail"><h3>초과 편수가 가장 큰 {z["window_start"]}–{z["window_end"]}년</h3><p>{txt(school)}의 {txt(label)} 논문은 {z["prior_start"]}–{z["prior_end"]}년 {z["k0"]:,}편에서 {z["window_start"]}–{z["window_end"]}년 {z["k"]:,}편으로 {z["delta"]:+,}편 변했다. 다른 대학의 같은 분야 논문은 {z["o0"]:,}편에서 {z["o"]:,}편으로 변했다.</p>'
    s+=f'<p>다른 대학과 같은 속도로 변했을 때의 기준은 {z["expected"]:,.1f}편이고, 실제는 이보다 {z["excess"]:,.1f}편 많았다. 이 창의 단측 Fisher p = {probability(z["p"])}, BY q = {probability(z["q_by"])}, BH q = {probability(z["q_bh"])}이다.</p>'
    check=z['large_team_excluded']
    if check['eligible']:
        decision='표시 기준 충족' if check['significant'] else '표시 기준 미충족'
        s+=f'<p>50명 이상 공저 논문을 제외하면 직전 {check["k0"]:,}편, 현재 {check["k"]:,}편, 초과 {check["excess"]:+,.1f}편이다. 이 자료의 전체 검정군에서 BY q = {probability(check["q_by"])} ({decision}).</p>'
    else:s+='<p>50명 이상 공저 논문을 제외하면 이 창은 재검정 조건을 충족하지 않았다.</p>'
    s+=f'<p><a href="../?{txt(q)}#waves">이 대학·군집의 연도별 그래프 보기</a></p>'
    s += '<details class="period-evidence"><summary>연도별 논문 목록·편수와 3년창 검정값 보기</summary><div class="evidence-body"><p><a href="../significant-periods.json">해당 학교·군집의 연도별 원집계</a></p></div></details>'
    return s+'</div></details>'


def options(pairs):
    return ''.join(f'<option value="{txt(k)}">{txt(v)}</option>' for k,v in pairs)


def period_page(sig,labels,fields,palette,all_schools):
    m=sig['meta'];which={c:f['id'] for f in fields for c in f['clusters']}
    names={c['id']:c['label'] for c in labels}
    sl=options([(s,s) for s in all_schools]);fl=options([(f['id'],f['label']) for f in fields])
    cl=''.join(f'<option value="{txt(c)}" data-field="{which[c]}">{txt(n)}</option>' for c,n in names.items())
    parts=[f'''<section id="periods" aria-labelledby="sig-title"><div class="section-head"><h2 id="sig-title">보정 후 관측된 특화 시기</h2><div class="downloads"><a href="../period-tests.csv.gz" download>전체 검정 CSV.gz ↓</a><a href="../significant-periods.json" download>표시 구간 JSON ↓</a></div></div>
<p>직전 3년보다 분야 논문이 늘고, 그 증가가 다른 대학의 같은 분야 추세를 넘어선 시기는 {m["school_count"]}개 대학·{m["cluster_count"]}개 군집에서 {m["period_count"]}구간이었다. 이 중 {m["sustained_count"]}구간은 연속된 두 개 이상의 창에서 기준을 넘었다.</p>
<div class="period-filters" id="periodFilters" hidden><label>대학<select id="periodSchool"><option value="">전체 대학</option>{sl}</select></label><label>물리학회 분야<select id="periodField"><option value="">12개 분야 전체</option>{fl}</select></label><label>세부 인용 군집<select id="periodCluster"><option value="">모든 군집</option>{cl}</select></label><label>지속 구간<select id="periodLength"><option value="">전체</option><option value="repeat">연속 2개 창 이상</option><option value="single">단일 3년창</option></select></label></div>
<p class="ep-hint">연도별 곡선의 높이 1픽셀은 학교의 분야 논문 1편이다. 옅은 바탕은 유의한 3년창이 덮는 연도다. 미관측 연도는 비워 뒀다. 오른쪽은 초과 편수가 가장 큰 창의 값이다. 곡선의 연도를 누르거나 행을 펼쳐 표의 편수를 선택하면 OpenAlex에 기록된 논문 제목·학술지·DOI를 볼 수 있다.</p>
<p id="periodStatus" class="list-status" role="status" aria-live="polite">{m["period_count"]}개 구간</p><div class="episode-head" aria-hidden="true"><span>대학 · 세부 군집</span><span>연도별 논문 수</span><span>유의한 3년창</span><span>특화 초과 편수</span></div>
<div id="periodList">''']
    series={(s['school'],s['cluster']):s for s in sig['series']}
    ordered=sorted(sig['periods'],key=lambda z:(-z['excess'],z['q_by'],z['school'],z['cluster']))
    for z in ordered:parts.append(episode(z,series[(z['school'],z['cluster'])],names[z['cluster']],which[z['cluster']],palette[z['cluster']]))
    parts.append(f'''</div><p id="periodEmpty" hidden>선택한 범위에서 보정 기준을 통과한 구간이 없습니다.</p>
<nav id="periodPager" aria-label="특화 구간 목록 페이지" hidden><button id="periodPrev" type="button">이전</button><span id="periodPage"></span><button id="periodNext" type="button">다음</button></nav>
<p class="ep-hint">학교별·군집별 6년 비교 {m["eligible_tests"]:,}건에 단측 Fisher 검정과 BY 보정을 적용했다. 논문 편수의 변화는 연구 주제에 새로 들어온 연구자, 협업 규모, 기존 구성원의 출판 활동을 함께 반영할 수 있다. <a href="../physics-methods/#testing">비교 기간과 검정 방법</a></p></section>''')
    return ''.join(parts)


def build_subpages(source,dest,methods,refs,label_heads,label_rows):
    def load(path):return json.loads(path.read_text())
    def publish(name):
        src=source/name
        if src.exists() and src.resolve()!=(dest/name).resolve():shutil.copyfile(src,dest/name)
        return load(dest/name)
    f=publish('kps-fields.json');sig=publish('significant-periods.json')
    w=load(source/'school_waves.json');labels=load(source/'labels.json');palette=load(source/'palette.json')
    for sub in ['periods','physics-methods','waves']:(dest/sub).mkdir(exist_ok=True)
    body=period_page(sig,labels,f,palette,sorted(s['school'] for s in w['schools']))
    template=Path(__file__).with_name('index.template.html').read_text()
    dialog_start=template.index('<dialog id="paperDialog"')
    body+=template[dialog_start:template.index('</dialog>',dialog_start)+len('</dialog>')]
    assets='<link rel="stylesheet" href="../paper-list.css"><script src="../paper-list.js" defer></script><script src="../periods.js" defer></script>'
    (dest/'periods/index.html').write_text(shell('periods','대학별 특화 시기','같은 분야에서 다른 대학의 변화보다 더 많은 논문이 나온 시기를 편수로 비교했다.',body,assets))
    body=methodology(f,methods,refs,label_heads,label_rows,sig['meta'],load(source/'model_audit.json'))
    (dest/'physics-methods/index.html').write_text(shell('methods','자료와 방법','물리학과 소속 논문을 연결한 기준과 참고문헌 군집, 학교 간 비교 방법을 정리했다.',body,'<script src="../journals.js" defer></script>'))
    (dest/'waves/index.html').write_text('''<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>연구 흐름</title>
<link rel="canonical" href="https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/">
<script>location.replace('../'+location.search+location.hash);</script><meta http-equiv="refresh" content="0; url=../"></head><body><a href="../">연구 흐름 열기</a></body></html>''')
