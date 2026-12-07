"""Render the paper-level moiré audit alongside the original citation clusters."""
import csv
from html import escape

PERIODS = [(2014, 2016), (2017, 2019), (2020, 2022), (2023, 2025)]


def moire_section(dest, waves):
    with (dest / 'data/moire-series.csv').open(encoding='utf-8-sig', newline='') as stream:
        annual = {(row['scope'], int(row['year'])): row for row in csv.DictReader(stream)}

    def count(scope, years, column):
        start, end = years
        return sum(int(annual[scope, year][column]) for year in range(start, end + 1))

    scopes = [('postech', '포스텍'), ('national', '전국')]
    metrics = [('c02_works', '그래핀 인용 군집 C02'), ('explicit_works', '모아레 명시'),
               ('expanded_works', '모아레 명시 + 관련 층상물질')]
    rows = [[label, metric, *[str(count(scope, window, key)) for window in PERIODS]]
            for scope, label in scopes for key, metric in metrics]
    heads = ['범위', '집계 기준', *[f'{a}–{b}' for a, b in PERIODS]]
    head = ''.join(f'<th scope="col">{h}</th>' for h in heads)
    body = ''.join('<tr>' + ''.join(f'<td>{v}</td>' for v in row) + '</tr>' for row in rows)
    title = '모아레 초격자 논문은 어느 군집에 들어갔나'
    first, last = PERIODS[0], PERIODS[-1]
    c02 = [count('national', window, 'c02_works') for window in (first, last)]
    explicit = [count('national', window, 'explicit_works') for window in (first, last)]
    nationwide = [count('national', window, 'sample_works') for window in (first, last)]
    overlap = [count('national', window, 'explicit_in_c02') for window in (first, last)]
    result = (f'전국 그래핀 인용 군집(C02)은 2014–2016년 {c02[0]}편에서 2023–2025년 {c02[1]}편으로 줄었다. '
              f'제목·초록에서 물질의 모아레 구조를 명시한 논문은 같은 기간 전국 {explicit[0]}편에서 {explicit[1]}편으로 늘었다. '
              f'전국 물리학계열 표본의 {100*explicit[0]/nationwide[0]:.2f}%와 {100*explicit[1]/nationwide[1]:.2f}%에 해당한다. '
              f'C02 안에서도 모아레를 명시한 논문은 {overlap[0]}편에서 {overlap[1]}편으로 늘었고, '
              f'후기 {explicit[1]}편 중 {explicit[1]-overlap[1]}편은 C02 밖에서 확인했다.' )
    postech_explicit = [count('postech', window, 'explicit_works') for window in PERIODS]
    school_trend = ('포스텍에서 모아레 구조를 명시한 편수는 3년 단위로 '
                    + ' → '.join(f'{k}편' for k in postech_explicit)
                    + '이었다. 후기의 관측 편수가 더 많지만, 각 구간의 편수가 적고 중간에 등락이 있다.')
    rule = ('‘모아레 명시’는 제목이나 초록에 모아레 표기가 있고 물질의 모아레 구조를 연구한 논문이다. '
            '확장 집계에는 비틀린 이중층 그래핀 등 관련 층상물질을 연구한 논문도 한 번씩 포함한다. '
            '단순 배경 언급, 광학 간섭무늬, 물질 초격자를 모사한 광자·냉원자 계는 제외했다.')
    missing = count('postech', (2014, 2025), 'sample_works') - count('postech', (2014, 2025), 'abstract_available')
    note = (f'2014–2025년 포스텍 표본 중 {missing:,}편은 수집된 초록이 없어 제목만 확인했다. '
            '표의 0은 이 조건으로 찾은 논문이 0편이라는 뜻이다. 2026년 부분 자료는 연도별 CSV에 따로 표시했다.')
    title_only = [count('national', window, 'explicit_title_works') for window in (first, last)]
    coverage = ' · '.join(
        f'{a}–{b}년 {count("national", (a,b), "abstract_available"):,}/{count("national", (a,b), "sample_works"):,}편'
        for a, b in (first, last))
    sensitivity = (f'전국 표본에서 초록을 확보한 편수는 {coverage}이다. '
                   f'검색 대상을 논문 제목으로 좁히면, 모아레를 명시한 편수는 두 기간에 각각 {title_only[0]}편과 {title_only[1]}편이다.')
    examples = [('2017년 납 박막 모아레 초격자 논문', 'C30', 'https://www.nature.com/articles/s41598-017-12851-0'),
                ('2023년 비스무트 단층에서 모아레 구조를 관측한 논문', 'C15',
                 'https://pubs.acs.org/doi/10.1021/acsnano.2c12884')]
    labels = {c['id']: c['label'] for c in waves['clusters']}
    school = next(s for s in waves['schools'] if s['school'] == '포항공과대학교')
    six_years = [r for r in school['rows'] if 2014 <= r['year'] <= 2019]
    totals = [sum(series) for series in zip(*(r['counts'] for r in six_years))]
    topo = totals[waves['topics'].index('C15')]
    rank = 1 + sum(v > topo for v in totals)
    idx = waves['topics'].index('C15')
    school_totals = [sum(r['counts'][idx] for r in university['rows'] if 2014 <= r['year'] <= 2019 and r['total'] is not None)
                     for university in waves['schools']]
    national_rank = 1 + sum(k > topo for k in school_totals)
    school_note = (f'2014–2019년 포스텍에서 「{labels["C15"]}」 군집은 {topo}편으로, '
                   f'이 학교의 {len(totals)}개 인용 군집 중 편수 {rank}위였다. '
                   f'같은 군집의 편수로 전국 표본의 대학들을 비교해도 {national_rank}위였다.')
    links = [('연도별 편수 CSV', 'data/moire-series.csv'), ('논문별 포함·제외 근거 CSV', 'data/moire-works.csv')]
    papers = ''.join(f'<li><a href="{url}">{t}</a> · {cid} {escape(labels[cid])}</li>' for t, cid, url in examples)
    files = ''.join(f'<a download href="{url}">{text} ↓</a>' for text, url in links)
    html = (f'<section id="moire" aria-labelledby="moire-title"><h2 id="moire-title">{title}</h2>'
            f'<p class="lead-note">{result}</p><p>{school_trend}</p><div class="table-scroll" tabindex="0" role="region" '
            f'aria-label="포스텍과 전국의 모아레 관련 논문 편수"><table><caption>3년 단위 고유 논문 수 (편)</caption>'
            f'<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div><p class="caption">{rule}</p>'
            f'<h3>포스텍 논문에서 확인한 군집 경계</h3><p>{school_note} 모아레 구조를 직접 관측한 포스텍 논문 중에도 표면 분광과 위상 전자계 군집에 각각 배정된 사례가 있다.</p>'
            f'<ul>{papers}</ul><details><summary>초록 누락과 제목만 사용한 결과</summary><p>{sensitivity}</p><p>{note}</p></details>'
            f'<div class="downloads">{files}</div></section>' )
    report = [f'## {title}', '', result, '', school_trend, '', '| ' + ' | '.join(heads) + ' |', '|---|---|---:|---:|---:|---:|',
              *['| ' + ' | '.join(row) + ' |' for row in rows], '', rule, '', school_note, '',
              *[f'- [{t}]({url}) · {cid} {labels[cid]}' for t, cid, url in examples], '', sensitivity, '', note, '',
              ' · '.join(f'[{text}]({url})' for text, url in links)]
    return html, report
