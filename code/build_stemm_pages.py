"""Render the three public entry points from the exported aggregate manifest."""
from html import escape
from pathlib import Path
import json

SITE = Path(__file__).resolve().parents[1] / "docs" / "citation-waves"
TITLE = "이공의약 연구 흐름"
GITHUB = "https://github.com/Gahyoun/korea-physics-topic-atlas"
PAGES = {"network": ("./", "유사 연구 네트워크"), "galaxy": ("galaxy/", "인용 은하 지도"), "landscape": ("landscape/", "학과 유사도·안정점"), "trends": ("trends/", "연구축별 추이"), "methods": ("methods/", "자료와 방법")}

def filters(graph, galaxy=False):
    q = '<label class="atlas-query">학교·학과 검색<input id="atlas-search" type="search" placeholder="예: 포항공과대학교, 반도체공학과" autocomplete="off"></label>' if graph else ''
    years = ''.join(f'<option value="{y}"{" selected" if y==2025 else ""}>{y}년</option>' for y in range(2014,2026))
    timeline = """<div class="atlas-timeline"><button type="button" id="year-prev" aria-label="이전 연도">‹</button><label for="year-slide">연도 레이어 <output id="year-label">2025</output></label><input id="year-slide" type="range" min="2014" max="2025" step="1" value="2025"><button type="button" id="year-next" aria-label="다음 연도">›</button><button type="button" id="year-play" aria-pressed="false">연도 재생</button></div>"""
    method = '<label>연구축 분류<select id="atlas-method"><option value="m1">인용 기반</option><option value="m2">제목·초록 키워드 기반</option></select></label>' if not galaxy else ''
    return f'''<div class="atlas-filters" aria-label="분석 조건">
<label>자료 연도<select id="atlas-year">{years}</select></label>
{method}
<fieldset class="atlas-sample"><legend>학술대회 논문</legend><div><label><input type="radio" name="atlas-sample" value="with_conf" checked><span>포함</span></label><label><input type="radio" name="atlas-sample" value="without_conf"><span>제외</span></label></div></fieldset>{q}</div>{timeline}'''

def methodology():
    return '''<article class="atlas-methods">
<section><h2>소속 학과와 논문을 어떻게 연결했나</h2><p>OpenAlex의 논문 주소를 2014–2025년 대학알리미 학부 공시와 연결했다. 공학, 자연과학, 의학·보건을 포함한다. 같은 해 같은 캠퍼스의 국문 학과명이 같으면 하나의 노드로 묶었다. 소속 주소만으로 학과를 확인하기 어려운 논문은 빠질 수 있다. 특히 병원이나 임상 진료과만 기재한 논문은 의학과의 실적에 일괄 귀속하지 않았다.</p>
<p>전국 논문은 OpenAlex ID당 한 번 센다. 공동논문을 각 학과에서 한 번씩 셀 수 있으므로 학과의 편수를 모두 더하면 전국 고유 편수와 달라질 수 있다. 국문·영문 학교명과 학과명은 선택한 연도의 공시를 따른다. 영문명이 비어 있으면 미공시로 표시한다.</p></section>
<section><h2>두 방법은 서로 다른 정보를 읽는다</h2><h3>인용 기반</h3><p>같은 참고문헌을 여러 편 공유하면 두 논문을 연결했다. 1990–2025년 자료에서 3–100편의 논문이 사용한 참고문헌을 남기고, 드물게 인용된 문헌에 높은 가중치를 주었다. 사용할 수 있는 문헌이 3개 이상인 논문에서, 공유 문헌이 2개 이상이고 가중 코사인 유사도가 0.05 이상인 이웃 최대 12개를 연결했다. 가중 Leiden으로 논문 군집을 구한 뒤 대표 OpenAlex 토픽으로 이름을 붙였다.</p>
<h3>제목·초록 키워드 기반</h3><p>논문별로 제목과 초록에서 중요한 단어·어구를 최대 8개 뽑았다. 두 키워드가 함께 나온 논문이 3편 이상이면 그 편수로 연결을 가중하고 Louvain으로 키워드 커뮤니티를 찾았다. 초록이 없으면 제목만 썼다. You·Yoon·Kwon·Jung의 키워드 동시출현 접근을 전국 STEMM에 적용하면서 시작어를 사전 지정하는 단계는 생략했다.</p>
<p>화면의 연구축은 1990–2025년 전체에서 해상도 γ=2로 학습한 회고적 분류다. 학술대회 포함·제외 표본에서 각각 다시 학습했다. 각 표본 안에서 연구축은 연도에 걸쳐 고정되며, 학과끼리의 연결과 학과 커뮤니티는 매년 새로 계산한다.</p></section>
<section><h2>육각형과 연결선은 무엇을 뜻하나</h2><p>한 육각형은 한 해의 학교·학과다. 학과 <var>d</var>가 연구축 <var>k</var>에서 발표한 고유 논문 편수를 <var>B<sub>dk</sub></var>라 두었다. 두 학과의 절대 투영값은 같은 연구축에 속하는 논문 쌍 수다.</p>
<p class="atlas-formula">P<sub>de</sub> = ∑<sub>k</sub> B<sub>dk</sub> B<sub>ek</sub> &emsp; S<sub>de</sub> = P<sub>de</sub> / √(P<sub>dd</sub> P<sub>ee</sub>)</p>
<p>연구축에 배정된 논문이 연간 10편 이상인 학과끼리 비교한다. 코사인 유사도 <var>S</var>가 양수이고 양쪽 모두 상대를 전국 상위 10개 이웃으로 선택하면 선을 그린다. 경계의 동점은 모두 포함한다. 각 연도에서 이 유사도를 가중치로 Leiden 커뮤니티(γ=1)를 구했다. 연결이 없는 학과에는 커뮤니티를 부여하지 않았다.</p>
<p>축소 화면에서 커뮤니티 이름은 구성 학과의 공시 국문명을 한 학과당 한 표로 세어 붙였다. 공동 최다는 같은 득표수를 갖는다. 서로 다른 해의 커뮤니티 번호와 색을 같은 집단의 연속으로 읽을 수는 없다. 연결은 연구 주제 구성의 유사성이며 공동연구나 연구자 이동을 직접 측정하지 않는다.</p>
<p>육각형의 면적은 전체 소속 논문 수 또는 식별 표본의 출판 연구자 1인당 논문 수에 비례한다. 1인당 지표의 분자는 해당 학과 소속으로 확인한 저자 전원의 동일인을 연결한 고유 논문 수, 분모는 그 논문에 등장한 해당 학과의 고유 연구자 수다. 동일 학과 공저 논문도 한 편으로 센다. 미식별 논문이 많은 학과에서는 1인당 값이 전체 연구자를 대표하지 않을 수 있다. 점선은 분모가 없는 경우다. 같은 확대율에서 같은 값은 모든 연도에서 같은 면적이다.</p></section>
<section><h2>은하 지도와 학과 네트워크를 읽는 법</h2><p>은하 지도에서는 점 하나가 논문 한 편이다. 같은 참고문헌을 공유한 논문을 연결한 다음, 1990–2025년 가중망에서 γ=8 세부 군집 간 연결 강도를 정규화해 거리로 변환하고 최단경로 거리를 구했다. 이 거리를 고전적 다차원척도법(MDS)으로 2차원에 놓고, 가중 이웃 평균과 원 군집 좌표를 24회 결합해 개별 논문의 좌표를 얻었다. 연도는 이 공통 지도에서 출판 연도가 같은 논문을 고르는 필터다. 색은 γ=2 연구축이며 학회 포함판과 제외판은 별도로 적합했다. 가장 큰 연결성분 밖이거나 좌표 근거가 부족한 논문도 목록에서 검색할 수 있다. 이웃 목록은 같은 해의 실제 직접 연결 중 가중치가 큰 세 편까지 보여준다.</p><p>학과 네트워크에서는 육각형 하나가 학교의 학과 하나다. 학과 사이의 스프링은 가중 코사인 유사도를 쓰며 가까운 노드끼리 밀어내고 속도를 감쇠한다. 노드를 끌거나 연도를 넘기면 배치가 다시 안정된다. 두 연도에 같은 캠퍼스·같은 국문 학과명이 등장하면 이전 좌표에서 출발한다. 화면의 거리와 좌표는 탐색용이며 정확한 유사도는 히트맵에서 읽는다. 은하 지도 탐색 방식은 <a href="https://blog.opensyllabus.org/galaxy-v2">Open Syllabus Galaxy</a>를 참고했다.</p></section>
<section><h2>해상도에 따라 재현되는 학과 집단</h2><p>히트맵은 연간 배정 논문 10편 이상인 모든 학과 쌍의 연구축 편수 벡터로 코사인을 계산한다. 커뮤니티 분석은 이 중 상호 최근접 이웃 가중망에서 수행한다. γ=0은 연결성분 기준선이다. γ=0.1부터 3.0까지 0.1 간격으로 각 100회의 독립 가중 Louvain을 실행했다. 고립 학과는 안정성 계산에서 제외하고 그림에 따로 표시한다.</p>
<p class="atlas-formula">S(A,B) = (1/N) ∑ᵢ |Aᵢ ∩ Bᵢ| / max(|Aᵢ|, |Bᵢ|) &emsp; Ω(γ) = 1 / mean<sub>a,b</sub> S(Aₐ,Aᵦ)</p><p>Aᵢ는 분할 A에서 학과 i가 속한 집단이다. Ω가 1에 가까울수록 같은 해상도에서 반복한 분할이 일치한다. 여기서는 양옆 격자와의 차이가 각각 결합 잭나이프 표준오차 이상이고, 두 개의 50회 하위 표본에서도 한 격자 이내에 국소 최솟값이 나타나는 내부 지점을 후보로 남겼다. 가장 두드러진 후보를 최대 세 개 표시한다. 대표 분할은 다른 반복과의 평균 유사도가 가장 높은 실행이다. 후보는 이 격자·표본·탐색 알고리즘의 재현성을 뜻한다.</p><p>각 연도 그림에서 띠의 폭은 인접한 두 해상도의 집단에 공통인 학과 수다. γ=0, 0.5, 1, 2의 공통 해상도 도표도 볼 수 있다. 교육과정 비교 연구는 과목의 학점 가중 자카드 유사도를 썼고, 이 지도는 논문의 연구축 편수로 학과를 비교한다. <a href="https://doi.org/10.1103/PhysRevE.103.052306">Lee 외 (2021), 분할 비일관성</a> · <a href="https://doi.org/10.1140/epjds/s13688-025-00566-6">Gim·Yun·Lee (2025), 그림 3 및 부록 C</a></p></section>
<section><h2>의과대학 논문을 따로 보는 방법</h2><p><a href="../galaxy/medicine/">의과대학 지도</a>는 해당 연도의 공시 단과대학과 학과에 연결된 소속 저자 주소를 기준으로 논문을 고른다. 의대와 공대 소속 연구자가 함께 쓴 논문은 의대 보기에서 한 편으로 센다. 병원만 적혀 있어 어느 공시 학과의 소속인지 확인하기 어려운 논문은 포함 범위 밖이다. 소속 주소에 대학과 의과대학만 확인되면 ‘단과대만 확인’으로 구분한다. 전체 은하 지도에 들어온 논문과 이 소속 조건의 교집합이므로 국내 의대의 모든 임상 연구를 포괄하지는 않는다.</p><p>OpenAlex의 원 표본에서 정식 학회 논문으로 확인했거나 일차 게재처가 학술대회이면 ‘학술대회’로 분류한다. 그 밖에 일차 게재처가 저널로 확인된 논문은 ‘저널’로 센다. 이 순서로 분류해 저널에 실린 학회 논문을 한 번만 센다. 두 유형을 합친 보기, 기타 게재처, 유형 미상도 제공한다. 연도별 표는 매년 학술대회 포함 모형의 고유 편수를 사용한다. 연구축과 좌표는 같은 표본의 전국 지도와 공유하고, 이웃은 의대 표본의 해당 연도 실측 연결에서 현재 범위 안의 최대 세 편을 고른다.</p></section>
<section><h2>학술대회 논문의 범위</h2><p>학술대회 포함 표본은 OpenAlex가 정식 학회 논문으로 분류했거나 일차 게재처에서 학회 논문 근거가 확인된 기록을 포함한다. 학회 초록은 양쪽에서 제외했다. 학회 제외 시 논문 수, 연구축의 경계, 학과의 가까운 이웃이 함께 달라질 수 있다.</p></section>
<section><h2>자료와 참고문헌</h2><ul>
<li><a href="https://academyinfo.go.kr/index.do?lang=en">대학알리미 학과 공시</a> · <a href="https://help.openalex.org/data/work-types/">OpenAlex 문헌 유형</a></li>
<li><a href="https://doi.org/10.1002/asi.5090140103">Kessler (1963), 서지결합</a></li>
<li><a href="https://doi.org/10.1007/s40042-020-00051-5">You, Yoon, Kwon &amp; Jung (2021), 물리학 키워드 동시출현 네트워크</a></li>
<li><a href="https://doi.org/10.1088/1742-5468/2008/10/P10008">Blondel 외 (2008), Louvain</a> · <a href="https://doi.org/10.1038/s41598-019-41695-z">Traag 외 (2019), Leiden</a></li>
<li><a href="../stemm-data/manifest.json" download>전국 연도별 집계 JSON</a> · <a href="../physics.html">이전 물리학 연구 흐름과 내려받기 자료</a></li>
</ul></section></article>'''

def render(key, manifest):
    path,title=PAGES[key]
    prefix="" if key=="network" else "../"
    links=''.join(f'<a data-atlas-nav href="{prefix}{url}"'+(' aria-current="page"' if page==key else '')+f'>{lab}</a>' for page,(url,lab) in PAGES.items())
    first=key=="network"
    heading=TITLE if first else title
    description={"galaxy":"참고문헌을 공유한 논문들의 위치와 이웃을 연도별로 탐색합니다.","landscape":"학과 쌍의 연구 유사도와, 해상도를 달리했을 때 반복해서 나타나는 학과 집단을 살펴봅니다.","network":"연구 주제가 가까운 대학 학과를 연결하고, 해마다 어떤 학과들이 한 집단을 이루는지 살펴봅니다.","trends":"연구축별 논문 편수가 어떻게 달라졌는지 전국과 개별 대학·학과에서 비교합니다.","methods":"분석 대상, 연구축을 구한 방법, 학과 사이의 유사도와 커뮤니티 판정 기준을 설명합니다."}[key]
    default=manifest["models"]["m1-with_conf"]
    scope='' if key=="methods" else f'''<dl class="atlas-scope" aria-label="현재 표본의 집계">
<div><dt>{'소속 캠퍼스' if key=='galaxy' else '공시 캠퍼스'}</dt><dd><span id="atlas-campuses">{'…' if key=='galaxy' else format(manifest['campuses'],',')}</span><small>곳</small></dd></div><div><dt>고유 논문</dt><dd><span id="atlas-total">{'…' if key=='galaxy' else format(sum(a['papers'] for a in default['annual']),',')}</span><small>편</small></dd></div>
<div><dt>연구축</dt><dd><span id="atlas-axes">{'…' if key=='galaxy' else len(default['axes'])}</span><small>개</small></dd></div></dl>'''
    if key=="methods":content=methodology()
    else:
        titlebar='<div class="atlas-section-head"><h2>유사 연구 네트워크</h2></div>' if first else ''
        if first:
            titlebar+='<p class="atlas-related"><a href="galaxy/">논문별 인용 은하 지도</a> · <a href="galaxy/medicine/">의과대학만 보기</a></p>'
        content=titlebar+filters(first,key=='galaxy')+'''<div id="atlas-message" role="status"></div>'''+f'<div id="stemm-{key}"></div>'+'<noscript><p>연도 선택과 그래프 탐색에는 자바스크립트가 필요합니다. <a href="'+prefix+'stemm-data/manifest.json">전국 연도별 집계 파일</a>을 열 수 있습니다.</p></noscript>'
    if key=="galaxy":
        content+='<details id="med-annual" hidden></details>'
    styles='' if key=='methods' else f'<link rel="stylesheet" href="{prefix}stemm-{key}.css">'
    return f'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(heading if first else title+" · "+TITLE)}</title><meta name="description" content="{escape(description)}">
<link rel="icon" href="{prefix}../assets/waves-mark.svg" type="image/svg+xml"><link rel="stylesheet" href="{prefix}../assets/krds_tokens.css">
<link rel="stylesheet" href="{prefix}stemm-site.css">{styles}<script type="module" src="{prefix}stemm-site.js"></script></head>
<body data-page="{key}"><a class="atlas-skip" href="#main">본문 바로가기</a>
<header class="atlas-header"><div class="atlas-wrap"><a class="atlas-brand" data-atlas-nav href="{prefix}./"><img src="{prefix}../assets/waves-mark.svg" alt="" width="34" height="34">{TITLE}</a><nav aria-label="주 메뉴">{links}</nav></div></header>
<main id="main" class="atlas-wrap"><div class="atlas-intro"><div><p class="atlas-period">전국 STEMM 학과 <span>·</span> 2014–2025</p><h1>{heading}</h1><p class="atlas-desc">{description}</p></div>{scope}</div>
{content}</main><footer class="atlas-footer"><div class="atlas-wrap"><a data-atlas-nav href="{prefix}./">{TITLE}</a><div><a href="{prefix}methods/">자료 출처</a><a href="{GITHUB}">GitHub ↗</a></div></div></footer></body></html>
'''

if __name__=="__main__":
    manifest=json.loads((SITE/"stemm-data/manifest.json").read_text())
    for key,(sub,_) in PAGES.items():
        dest=SITE/sub/"index.html"
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(render(key,manifest))

    medical=SITE/"galaxy/medicine"
    medical.mkdir(exist_ok=True)
    (medical/"index.html").write_text("""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>의과대학 인용 은하 지도 · 이공의약 연구 흐름</title><script>const u=new URL('../',location.href);u.search=location.search;u.searchParams.set('scope','medicine');location.replace(u);</script><meta http-equiv="refresh" content="0;url=../?scope=medicine"><a href="../?scope=medicine">의과대학 인용 은하 지도 열기</a></html>""")
