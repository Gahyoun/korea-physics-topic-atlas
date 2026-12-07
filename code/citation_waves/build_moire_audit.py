"""Audit the moiré materials topic across citation clusters using cached titles and abstracts.

Run with --research-root /path/to/research_alignment. The classified corpus and school
membership must be from the same release as the public paper-classification.csv.
The targeted search includes reviewed false positives; do not count every candidate.
"""
import argparse
import csv
import html
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq


SITE = Path(__file__).resolve().parents[2] / 'docs/citation-waves'
POSTECH = '포항공과대학교'
EXPLICIT = re.compile(r'\bmoire(?:s)?\b|모아레|무아레')
TWIST = r'(?:\btwist(?:ed|ing)?\b|\bmagic (?:twist )?angle|\brotational(?:ly)? (?:misalign|stack)\w*)'
STACK = (r'(?:\b(?:graphene|graphite|bilayers?|trilayers?|tetralayers?|multilayers?|'
         r'heterobilayers?|homobilayers?|heterostructures?|superlattices?|van der waals|vdw|'
         r'few layer|transition metal dichalcogenides?|2d materials?|2d magnets?|two dimensional materials?|hbn|hexagonal boron nitride)\b|'
         r'\b(?:mo|w)(?:s|se|te)\s*2\b)')
SUPER = r'\bsuperlattices?\b'
PARTNERS = r'(?:\bgraphene\b|\bboron nitride\b|\blattice mismatch\w*|\bheterobilayers?\b)'
RELATED = re.compile(
    rf'{TWIST}[^.;!?]{{0,65}}?{STACK}|{STACK}[^.;!?]{{0,65}}?{TWIST}|'
    rf'{SUPER}[^.;!?]{{0,65}}?{PARTNERS}|{PARTNERS}[^.;!?]{{0,65}}?{SUPER}')


def normalise(text):
    text = re.sub(r'<[^>]*>', '', html.unescape(text or ''))
    text = re.sub(r"""moir\s*\{?\\(?:'|acute)\s*\{?e\}?\}?""", 'moire', text, flags=re.I)
    text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))
    # Recompose Hangul syllables after accent folding.
    text = unicodedata.normalize('NFC', text).casefold()
    return ' '.join(re.sub('[-‐‑–—−]', ' ', text).split())


def match(title, abstract):
    fields = [('title', normalise(title)), ('abstract', normalise(abstract))]
    for kind, pattern in [('explicit', EXPLICIT), ('related_only', RELATED)]:
        hits = [(field, m[0]) for field, text in fields if (m := pattern.search(text))]
        if hits:
            return kind, '+'.join(field for field, _ in hits), hits[0][1]
    return None


# Exceptions recorded after screening the candidates' titles and available abstracts.
# These decisions describe relevance to atomic/electronic materials superstructures.
OPTICAL = set("""
W2087915017 W2164873015 W2291802078 W2461191028 W2398764238 W2779122572
W2795221840 W2807042576 W2965875924 W3027037286 W3081621797 W4411242505
W4414341175 W4416393104 W7213997741 W4415286647
""".split())
BACKGROUND = {
    'W4225297287': '원자힘 현미경 프로토콜의 동기로 모아레 영상화를 언급하며 실제 검증은 원자 격자와 그래핀 가장자리에서 수행한다.',
    'W3043765155': '모아레 소자를 동기로 제시하고 그래핀 나노리본의 전하 웅덩이를 분석한다.',
    'W3083311290': '모아레 물질은 일반 2차원 전도망 모형의 여러 가능한 적용 사례 중 하나다.',
    'W4308188443': '초록에서 모아레를 비교 사례로 들고 실제로는 카고메 금속의 전하 질서를 분석한다.',
    'W4317749949': '도입에서 모아레를 언급하고 격자가 거의 일치하는 H형 이종층의 밸리 전환을 연구한다.',
    'W4367833955': '모아레 엑시톤을 배경으로 언급하고 ReS2의 접촉·층간 저항을 분석한다.',
    'W4389527409': '찢김·변형과 적층 재배열의 측정 결과를 모아레에 적용할 가능성을 제시한다.',
    'W4412430393': '2H·3R 적층의 계산 결과에서 모아레 소자에 대한 함의를 언급한다.',
    'W4413029307': '모아레 엑시톤은 도입에 등장하고 모형은 다층 소자의 전류 분포를 다룬다.',
    'W4415502861': '벌집 격자의 모형 결과와 모아레 계와의 관련성을 결론에서 논한다.',
    'W4416867858': '모아레 포획을 배경으로 언급하고 자연 적층된 3R·2H 이중층의 트라이온을 연구한다.',
    'W7130415797': '모아레 띠는 연구 동기이며 관측 대상은 베르날 적층의 도메인 경계다.',
    'W4200396940': '변형률 설계 리뷰에서 비틀린 그래핀의 초전도는 도입의 사례다.',
    'W4417210819': '능면체 다층 그래핀 모형을 비틀린 층으로 확장할 가능성을 언급한다.',
    'W7115891555': '단일·자연 적층 재료의 전기변형을 계산하고 가능한 비틀린 이종구조에 적용을 제안한다.',
}
OTHER = {
    'W1772496464': '층 사이 비틀림 대신 주기적 원자 흡착으로 형성한 그래핀 초격자다.',
    'W2285554680': '외부에서 가한 횡방향 주기 퍼텐셜을 다룬다.',
    'W2309228818': '열처리로 만든 단층의 잔물결에 의한 주기적 퍼텐셜을 연구한다.',
    'W2886718617': '그래핀 코팅을 한 실을 꼬아 전극을 만든다.',
    'W3040822628': '그래핀 산화물과 자성 나노입자의 자기조립 시트를 연구한다.',
}
RELATED_EXPLICIT = {
    'W4406875612': '30도 비틀린 그래핀 준결정이 분석 대상이다. 모아레 준결정은 결과와 비교하는 계다.',
}


def decision(wid, kind):
    if wid in OPTICAL:
        return 'excluded_analogue', '디스플레이·광학 간섭·인공 광자 격자 또는 냉원자 모사계로서 원자·전자 물질 초격자 집계에서 제외했다.'
    if wid in BACKGROUND:
        return 'excluded_mention', BACKGROUND[wid]
    if wid in OTHER:
        return 'excluded_other', OTHER[wid]
    if wid in RELATED_EXPLICIT:
        return 'related_only', RELATED_EXPLICIT[wid]
    if kind == 'explicit':
        return kind, '제목·초록이 연구한 물질 구조·물성·모형 또는 그 제작·관측에서 모아레를 명시했다.'
    return 'related_only', '제목·초록에 비틀린 층상 물질 또는 두 격자 적층에서 유래한 초격자의 연구가 나타난다. 모아레를 직접 입증한 편수와 구분한다.'


SERIES_FIELDS = ['scope', 'year', 'partial', 'sample_works', 'abstract_available', 'c02_works',
                 'explicit_works', 'related_only_works', 'expanded_works', 'explicit_in_c02',
                 'expanded_in_c02', 'explicit_title_works', 'lexical_explicit_candidates']
WORK_FIELDS = ['openalex_work_id', 'year', 'partial', 'postech', 'citation_cluster', 'title',
               'journal', 'doi_url', 'abstract_available', 'candidate_basis', 'match_field',
               'matched_term', 'decision', 'reason_ko']


def export(path, columns, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def build(research_root, site):
    import hashlib
    import json
    atlas = research_root / 'stemm_2014_2026/review_2026/physics_atlas'
    public_data = site / 'data'
    with (public_data / 'paper-classification.csv').open(encoding='utf-8-sig', newline='') as file:
        bibliography = {r['openalex_work_id']: r for r in csv.DictReader(file)}
    members = pq.read_table(atlas / 'school_trends/school_work_units.parquet', columns=['wid'],
                            filters=[('track', '=', 'physics'), ('school', '=', POSTECH)])
    postech = set(members.column('wid').to_pylist())
    texts = pq.read_table(atlas / 'text.parquet', columns=['wid', 'year', 'title', 'abstract_text'])
    seen = set()
    review_records = {}
    matches = []
    annual = defaultdict(Counter)
    for r in texts.to_pylist():
        wid = r['wid']
        if wid not in bibliography:
            continue
        if wid in seen:
            raise ValueError(f'Duplicate text for work {wid}')
        seen.add(wid)
        source = bibliography[wid]
        year = r['year']
        cluster = source['citation_cluster']
        if year != int(source['publication_year']):
            raise ValueError(f'Inconsistent year for {wid}')
        available = int(bool((r['abstract_text'] or '').strip()))
        counts = Counter(sample_works=1, abstract_available=available, c02_works=int(cluster == 'C02'))
        hit = match(r['title'], r['abstract_text'])
        if hit:
            basis, field, term = hit
            judgement, reason = decision(wid, basis)
            review_records[wid] = [basis, r['title'], r['abstract_text']]
            matches.append(dict(openalex_work_id=wid, year=year, partial=int(year == 2026),
                                postech=int(wid in postech), citation_cluster=cluster, title=source['title'],
                                journal=source['journal_title'], doi_url=source['doi_url'],
                                abstract_available=available, candidate_basis=basis, match_field=field,
                                matched_term=term, decision=judgement, reason_ko=reason))
            counts['lexical_explicit_candidates'] = int(basis == 'explicit')
            if judgement in ('explicit', 'related_only'):
                counts[judgement + '_works'] = 1
                counts['expanded_works'] = 1
                counts['expanded_in_c02'] = int(cluster == 'C02')
                if judgement == 'explicit':
                    counts['explicit_in_c02'] = int(cluster == 'C02')
                    counts['explicit_title_works'] = int('title' in field)
        annual['national', year].update(counts)
        if wid in postech:
            annual['postech', year].update(counts)
    if seen != set(bibliography) or not postech <= seen:
        raise ValueError('The text, school membership and public bibliography snapshots differ')
    if (OPTICAL | set(BACKGROUND) | set(OTHER) | set(RELATED_EXPLICIT)) - review_records.keys():
        raise ValueError('A reviewed exception is absent from this candidate set')
    # New or changed candidate texts require reviewing these material/context decisions.
    digest = hashlib.sha256(json.dumps(review_records, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if digest != '47f69caa632b29658f4c901a17ce86b59e7a710f946f04b04f3eca06dc8f9b80':
        raise ValueError(f'Review candidate titles and abstracts before updating the audited snapshot: {digest}')
    waves = json.loads((site / 'waves.json').read_text())
    postech_rows = next(s['rows'] for s in waves['schools'] if s['school'] == POSTECH)
    c02_index = waves['topics'].index('C02')
    series = []
    for scope, observations in [('national', waves['national']['rows']), ('postech', postech_rows)]:
        for observation in observations:
            year = observation['year']
            values = annual[scope, year]
            if (values['sample_works'], values['c02_works']) != (observation['total'], observation['counts'][c02_index]):
                raise ValueError(f'Sample differs from published chart at {scope} {year}')
            series.append({'scope': scope, 'year': year, 'partial': int(year == 2026),
                           **{k: values[k] for k in SERIES_FIELDS[3:]}})
    matches.sort(key=lambda r: (r['year'], r['openalex_work_id']))
    export(public_data / 'moire-works.csv', WORK_FIELDS, matches)
    export(public_data / 'moire-series.csv', SERIES_FIELDS, series)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--research-root', type=Path, required=True)
    parser.add_argument('--site', type=Path, default=SITE)
    args = parser.parse_args()
    build(args.research_root, args.site)
