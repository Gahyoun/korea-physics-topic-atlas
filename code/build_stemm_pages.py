"""Render the public entry points from the exported aggregate manifest."""
from html import escape
from method_references import render_methods
from pathlib import Path
import json

SITE = Path(__file__).resolve().parents[1] / "docs" / "citation-waves"
TITLE = "STEMM research wave"
GITHUB = "https://github.com/Gahyoun/korea-stemm-topic-atlas"
PAGES = {"trends": ("waves/", "연구 흐름"), "periods": ("periods/", "대학·학과별 특화 시기"), "network": ("./", "유사 연구 네트워크"), "galaxy": ("galaxy/", "인용 은하 지도"), "landscape": ("landscape/", "학과 유사도·안정점"), "methods": ("methods/", "자료와 방법")}

def corpus_table_rows(manifest):
    variants = json.loads((SITE / "stemm-data/paper-robustness.json").read_text())["variants"]
    columns = []
    for sample in ("with_conf", "without_conf"):
        citation = variants["m1-" + sample]
        keywords = variants["m2-" + sample]
        refs, terms = citation["referenceCounts"], keywords["keywordCounts"]
        m1, m2 = [next(r for r in v["resolutions"] if r["gamma"] == 2) for v in (citation, keywords)]
        annual = manifest["models"]["m1-" + sample]["annual"]
        columns.append([refs["works"], terms["withAbstract"], refs["worksWithReferences"],
                        refs["distinctCitationPairs"], refs["distinctCitedWorks"], refs["retainedCitedWorks"],
                        refs["graphPapers"], refs["couplingEdges"], m1["assigned"], m1["axes"],
                        terms["terms"], terms["cooccurrenceEdges"], m2["assigned"], m2["axes"],
                        sum(r["papers"] for r in annual)])
    labels = ["고유 논문 (편)", "초록을 확보한 논문 (편)", "참고문헌 ID가 확인된 논문 (편)",
              "고유 인용 관계 (인용 논문–피인용 문헌 쌍)", "인용된 고유 문헌 (편)",
              "빈도 기준을 통과한 참고문헌 (입력 행렬의 열)", "서지결합망의 논문 (노드)",
              "서지결합망의 고유 논문 쌍 (무방향 연결)", "인용축에 배정된 논문 (편, γ=2)",
              "전체 기간 인용 연구축 (개, γ=2)", "제목·초록의 키워드 표현 (개)", "키워드 동시출현망의 표현 쌍 (무방향 연결)",
              "키워드축에 배정된 논문 (편, γ=2)", "전체 기간 키워드 연구축 (개, γ=2)",
              "이 중 2014–2025년 학과 공시와 연결된 고유 논문 (편)"]
    return "".join(f'<tr><th scope="row">{label}</th><td>{inc:,}</td><td>{exc:,}</td></tr>'
                   for label, inc, exc in zip(labels, *columns, strict=True))

def filters(graph, galaxy=False):
    q = '<label class="atlas-query">학교·학과 검색<input id="atlas-search" type="search" placeholder="예: 포항공과대학교, 반도체공학과" autocomplete="off"></label>' if graph else ''
    years = ''.join(f'<option value="{y}"{" selected" if y==2025 else ""}>{y}년</option>' for y in range(2014,2026))
    timeline = """<div class="atlas-timeline"><button type="button" id="year-prev" aria-label="이전 연도">‹</button><label for="year-slide">연도 레이어 <output id="year-label">2025</output></label><input id="year-slide" type="range" min="2014" max="2025" step="1" value="2025"><button type="button" id="year-next" aria-label="다음 연도">›</button><button type="button" id="year-play" aria-pressed="false">연도 재생</button></div>"""
    method = '<label>연구축 분류<select id="atlas-method"><option value="m1">인용 기반</option><option value="m2">제목·초록 키워드 기반</option></select></label>'
    return f'''<fieldset id="atlas-controls" disabled aria-label="연구 자료 탐색"><div class="atlas-filters" aria-label="분석 조건">
<label>자료 연도<select id="atlas-year">{years}</select></label>
{method}
<fieldset class="atlas-sample"><legend>학술대회 논문</legend><div><label><input type="radio" name="atlas-sample" value="with_conf" checked><span>포함</span></label><label><input type="radio" name="atlas-sample" value="without_conf"><span>제외</span></label></div></fieldset>{q}</div>{timeline}</fieldset>'''

def render(key, manifest):
    path,title=PAGES[key]
    prefix="" if key=="network" else "../"
    links=''.join(f'<a data-atlas-nav href="{prefix}{url}"'+(' aria-current="page"' if page==key else '')+f'>{lab}</a>' for page,(url,lab) in PAGES.items())
    first=key=="network"
    heading=TITLE if first else title
    description={"galaxy":"참고문헌을 공유한 논문들의 위치와 이웃을 연도별로 탐색합니다.","landscape":"학과 쌍의 연구 유사도와, 해상도를 달리했을 때 반복해서 나타나는 학과 집단을 살펴봅니다.","network":"연구 주제가 가까운 대학 학과를 연결하고, 해마다 어떤 학과들이 한 집단을 이루는지 살펴봅니다.","trends":"전국에서 선택한 계열의 연구축별 비중과 편수, 대학·학과별 논문 편수를 연도별로 비교합니다.","periods":"같은 연구축에서 다른 대학의 추세를 넘어 논문이 증가한 시기를 대학과 학과별로 살펴봅니다.","methods":"각 분석 화면에서 무엇을 세고 어떻게 비교했는지 항목별로 정리했습니다."}[key]
    default=manifest["models"]["m1-with_conf"]
    axis_label = {"trends": "선택 연도 관측 축", "network": "연구축", "landscape": "연구축"}.get(key, "논문 군집(연구축)")
    period = "1990–2025" if key == "methods" else "2014–2025"
    paper_label = "기간 누적 고유 논문" if key == "trends" else "고유 논문"
    scope='' if key=="methods" else f'''<dl class="atlas-scope" aria-label="현재 표본의 집계">
<div><dt>{'소속 캠퍼스' if key=='galaxy' else '공시 캠퍼스'}</dt><dd><span id="atlas-campuses">{'…' if key=='galaxy' else format(manifest['campuses'],',')}</span><small>곳</small></dd></div><div><dt>{paper_label}</dt><dd><span id="atlas-total">{'…' if key=='galaxy' else format(sum(a['papers'] for a in default['annual']),',')}</span><small>편</small></dd></div>
<div><dt>{axis_label}</dt><dd><span id="atlas-axes">{'…' if key in ('trends','galaxy') else len(default['axes'])}</span><small>개</small></dd></div></dl>'''
    if key=="methods":
        content=render_methods(Path(__file__).parent).replace("{{corpus-table-rows}}",corpus_table_rows(manifest))
    else:
        titlebar='<div class="atlas-section-head"><h2>유사 연구 네트워크</h2></div>' if first else ''
        if first:
            titlebar+='<p class="atlas-related"><a href="galaxy/">논문별 인용 은하 지도</a> · <a href="galaxy/medicine/">의과대학만 보기</a></p>'
        if key=="trends":
            titlebar='<p class="atlas-related"><a href="../methods/#citation-axes">참고문헌에서 연구축을 구하는 방법</a> · <a data-atlas-nav href="../paper-communities/">연도별 논문 군집과 연구축 검증</a></p>'
        content=titlebar+filters(first,key=='galaxy')+'''<div id="atlas-message" role="status"></div>'''+f'<div id="stemm-{key}"></div>'+'<noscript><p>연도 선택과 그래프 탐색에는 자바스크립트가 필요합니다. <a href="'+prefix+'stemm-data/manifest.json">전국 연도별 집계 파일</a>을 열 수 있습니다.</p></noscript>'
    if key=="galaxy":
        content+='<details id="med-annual" hidden></details>'
    styles=f'<link rel="stylesheet" href="{prefix}stemm-{key}.css">'
    if key=='methods': styles+=f'<script type="module" src="{prefix}stemm-methods.js"></script>'
    return f'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(heading if first else title+" · "+TITLE)}</title><meta name="description" content="{escape(description)}">
<link rel="icon" href="{prefix}../assets/waves-mark.svg" type="image/svg+xml"><link rel="stylesheet" href="{prefix}../assets/krds_tokens.css">
<link rel="stylesheet" href="{prefix}stemm-site.css">{styles}<script type="module" src="{prefix}stemm-site.js"></script></head>
<body data-page="{key}"><a class="atlas-skip" href="#main">본문 바로가기</a>
<header class="atlas-header"><div class="atlas-wrap"><a class="atlas-brand" data-atlas-nav href="{prefix}./"><img src="{prefix}../assets/waves-mark.svg" alt="" width="34" height="34">{TITLE}</a><nav aria-label="주 메뉴">{links}</nav></div></header>
<main id="main" class="atlas-wrap"><div class="atlas-intro"><div><p class="atlas-period">전국 STEMM 학과 <span>·</span> {period}</p><h1>{heading}</h1><p class="atlas-desc">{description}</p></div>{scope}</div>
{content}</main><footer class="atlas-footer"><div class="atlas-wrap"><a data-atlas-nav href="{prefix}./">{TITLE}</a><div><a href="{prefix}methods/">자료 출처</a><a href="{GITHUB}">GitHub ↗</a></div></div></footer></body></html>
'''

if __name__=="__main__":
    manifest=json.loads((SITE/"stemm-data/manifest.json").read_text())
    for key,(sub,_) in PAGES.items():
        dest=SITE/sub/"index.html"
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(render(key,manifest))
    # Keep previously shared links working with the current controls and data.
    (SITE/"trends/index.html").write_text(render("trends",manifest))

    medical=SITE/"galaxy/medicine"
    medical.mkdir(exist_ok=True)
    (medical/"index.html").write_text("""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>의과대학 인용 은하 지도 · STEMM research wave</title><script>const u=new URL('../',location.href);u.search=location.search;u.searchParams.set('scope','medicine');location.replace(u);</script><meta http-equiv="refresh" content="0;url=../?scope=medicine"><a href="../?scope=medicine">의과대학 인용 은하 지도 열기</a></html>""")
