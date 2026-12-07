"""Publish aggregate citation waves from the separately fitted reference network."""
import argparse
import csv
import json
import shutil
from html import escape
from pathlib import Path

from colors import colors
from subpages import build_subpages
from moire_section import moire_section


def load(folder, name):
    return json.loads((folder / (name + ".json")).read_text(encoding="utf-8"))


def pair(k, n):
    return f"{k:,}/{n:,} ({100*k/n:.1f}%)"


def table(headers, rows):
    return ("<thead><tr>" + "".join(f'<th scope="col">{escape(x)}</th>' for x in headers)
            + "</tr></thead><tbody>" + "".join("<tr>" + "".join(
                f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows)
            + "</tbody>")


def write_annual(dest, waves, labels):
    national = {r['year']: r for r in waves['national']['rows']}
    with (dest / 'annual.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['school', 'year', 'department_names', 'observation', 'partial', 'sample_works',
                         'classified_works', 'unclassified_works', 'cluster', 'label', 'cluster_works',
                         'national_cluster_works', 'contribution_pct', 'prior_school_cluster_works',
                         'other_cluster_works', 'prior_other_cluster_works', 'expected_cluster_works', 'excess_works'])
        for school in [{'school': '전국', **waves['national']}, *waves['schools']]:
            is_national = school['school'] == '전국'
            previous = None
            for row in school['rows']:
                total, year = row['total'], row['year']
                if total is not None:
                    assert sum(row['counts']) == row['classified'] and row['classified'] + row['missing'] == total
                status = 'unobserved' if total is None else 'zero_works' if total == 0 else 'observed'
                for i, c in enumerate(labels):
                    k = row['counts'][i] if total is not None else None
                    nk = national[year]['counts'][i]
                    k0 = previous['counts'][i] if previous and previous['total'] is not None else None
                    other = nk - k if k is not None and not is_national else None
                    other0 = national[year-1]['counts'][i] - k0 if k0 is not None and not is_national else None
                    share = 100*k/nk if nk and k is not None and not is_national else None
                    expected = (k0 * other / other0
                                if year <= 2025 and other is not None and other0 is not None and other0 > 0
                                else None)
                    excess = k-expected if expected is not None else None
                    writer.writerow([school['school'], year, ' | '.join(row.get('labels', [])), status,
                                     int(year==2026), total, row['classified'], row['missing'], c['id'], c['label'],
                                     k, nk, share, k0, other, other0, expected, excess])
                previous = row


def main(source, dest):
    dest.mkdir(parents=True, exist_ok=True)
    w, labels, palette, model = [load(source, k) for k in ('school_waves', 'labels', 'palette', 'model_audit')]
    assert w['topics'] == [c['id'] for c in labels]
    assert sum(r['total'] for r in w['national']['rows']) == model['n_total']
    stat_index = 0
    for index, cluster in enumerate(labels):
        is_stat = cluster['is_stat_physics']
        fill, stroke = colors(index, stat_index if is_stat else None)
        assert palette[cluster['id']] == dict(color=fill, stroke=stroke)
        stat_index += int(is_stat)
    byid = {c['id']: c for c in labels}
    w['policy'] = {'national_denominator':'unique works in the selected citation field and year',
                   'school_count':'unique works within each affiliated school',
                   'plot_height':'one CSS pixel per work', 'partial_year':2026}
    w['clusters'] = [{**{k: c[k] for k in ('id', 'label', 'is_stat_physics')}, **palette[c['id']]} for c in labels]
    w['unclassified'] = dict(id='missing', label='분류 유보', is_stat_physics=False, color='#D0D5DC', stroke='#636E7C')
    (dest/'waves.json').write_text(json.dumps(w, ensure_ascii=False, separators=(',', ':'), allow_nan=False), encoding='utf-8')
    write_annual(dest, w, labels)
    for name in ('stability.csv', 'labels.json'):
        shutil.copyfile(source/name, dest/name)

    scope = [('물리학계열 대학', f"{len(w['schools'])}곳"), ('고유 논문', f"{model['n_total']:,}편"),
             ('참고문헌 군집', f"{len(labels)}개")]
    template = Path(__file__).with_name('index.template.html').read_text(encoding='utf-8')
    template = template.replace('<dl id="scope" class="scope"></dl>', '<dl id="scope" class="scope">' +
                                ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k,v in scope) + '</dl>')
    labels_head = ['군집', '사후 명칭', '학습 논문', '대표 용어', '해석', '참고문헌 20% 삭제 후 겹침¹']
    labels_rows = [(c['id'], c['label'], f"{c['evidence']['n']:,}", ', '.join(c['keywords']),
                    '혼합 주제' if c['interpretation']=='mixed' else '단일 중심 주제',
                    f"{c['evidence']['reference_omission_jaccard']:.2f}") for c in labels]
    national_rows = []
    complete = [r for r in w['national']['rows'] if r['year'] <= 2025]
    for cid in ('C01', 'C05', 'C02', 'C14'):
        idx = w['topics'].index(cid)
        a,b = [(sum(r['counts'][idx] for r in subset), sum(r['total'] for r in subset))
               for subset in (complete[:3], complete[-3:])]
        delta = 100*(b[0]/b[1]-a[0]/a[1])
        national_rows.append([f"{cid} · {byid[cid]['label']}", pair(*a), pair(*b), f'{delta:+.2f}%p'])
    national_heads = ['인용 군집', '2014–2016', '2023–2025', '비중 변화']
    national_expl = ('비중의 분모는 해당 3년간 전국 물리학계열에서 관측한 고유 논문 수다. '
                     '논문 한 편은 최대 한 군집에 배정되지만, 같은 주제를 연구한 논문은 여러 군집에 걸쳐 있다.')
    nat_section = ('<section aria-labelledby="nat-title"><h2 id="nat-title">전국 인용 군집별 논문 수와 비중</h2>'
                   f'<p class="lead-note">{national_expl}</p><div class="table-scroll" tabindex="0" role="region" aria-label="전국 두 시기 비교"><table>'
                   + table(national_heads, national_rows) + '</table></div></section>')
    case_html, case_report = moire_section(dest, w)
    template = template.replace('<!-- national-summary -->', nat_section + case_html)

    methods = [
        ('어떤 자료를 셌나', '2026년 12월 6일 저장한 OpenAlex 서지자료에서 대학알리미 물리학계열 학부 편제와 출판 당시 소속 주소가 연결된 논문·리뷰를 골랐다. 58개 대학의 학과 계보 64개 중 62개에서 한 편 이상이 확인됐다. 같은 논문은 전국에서 한 번, 각 소속 학교에서 한 번씩 센다. 대학명이나 연구소명만 적힌 주소로는 학과를 확인하기 어려워 학교마다 포착률이 다를 수 있다.'),
        ('무엇이 두 논문을 가깝게 하나', '두 논문이 같은 문헌을 참고했으면 연결하고, 흔하게 인용되는 문헌에는 작은 가중치를 주었다. 2014–2025년 27,053편 사이에서 참고문헌을 2편 이상 공유하고 코사인 유사도가 0.04 이상인 이웃을 논문당 최대 20편 골랐다. Leiden으로 군집을 찾고 연결 근거가 약한 논문과 학습 논문이 30편 미만인 군집은 분류를 유보했다. 이 기간 23,058편(85.2%)이 배정됐다. 2026년 부분 자료 2,060편 중 1,540편(74.8%)을 기존 군집에 투영했다. 2026년에 처음 등장한 군집은 이 방식으로 발견할 수 없다.'),
        ('군집의 이름과 색', '군집을 추정한 뒤 각 군집의 중심 논문, 특징적인 제목·초록 표현, 상위 참고문헌 제목을 읽었다. 50개는 하나의 중심 주제가 있었고 8개는 혼합 주제였다. 통계물리는 대표 분야 3개 군집과 보조 분야 3개 군집으로 조회한다. 학습 논문의 두 군집에서 사후 검산한 Physical Review E·Physica A 게재 편수는 복잡망·임계현상 203/691편, 비평형 열역학·단분자 동역학 74/442편이었다. 저널은 사후 해석에만 사용했으며 다른 저널에 실린 논문도 포함한다. 한 연구 주제를 여러 군집에서 추적하는 예로 모아레 물질의 논문 제목과 초록을 따로 검토했다. 연구 흐름 화면에서 연도별 편수와 개별 논문의 포함·제외 사유를 확인할 수 있다.'),
        ('¹ 같은 분류가 다시 나오는가', '참고문헌 20%를 무작위로 지우고 다시 분석한 결과, 양쪽에서 분류된 논문의 조정 랜드 지수(ARI)는 0.747이었다. 원 군집과 가장 비슷한 재분석 군집의 교집합/합집합(Jaccard)이 0.5 미만인 군집은 16개였다. 복잡망·임계현상은 0.83, 비평형·단분자는 0.51이었다. 해상도를 달리하면 47–73개 군집이 나왔다. 2025년을 학습에서 가리고 투영했을 때 양쪽에서 배정된 1,752편 중 1,462편(83.4%)이 대응하는 군집에 놓였다.'),

    ]
    refs = [('Kessler (1963), 서지결합', 'https://doi.org/10.1002/asi.5090140103'),
            ('Traag 외 (2019), Leiden', 'https://www.nature.com/articles/s41598-019-41695-z')]
    build_subpages(source, dest, methods, refs, labels_head, labels_rows)
    (dest/'index.html').write_text(template, encoding='utf-8')
    report = ['# 한국 물리학 연구 흐름', '',
              '2014–2025년 논문 27,053편의 참고문헌으로 58개 연구 군집을 찾았다. 국내 물리학계열 학과에서 관측된 전국 연구 주제의 분포와 대학별 분야 논문의 편수 변화를 비교했다.',
              '', '[대학별 연도별 그래프](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/) · [전국 그림](national-waves.pdf) · [58개 대학 그림](schools.zip)',
              '', '## 전국 인용 군집별 논문 수와 비중', '', national_expl, '', '| ' + ' | '.join(national_heads) + ' |',
              '|---|---:|---:|---:|', *['| '+' | '.join(row)+' |' for row in national_rows], '', *case_report,
              '', '## 학교별 같은 분야의 편수 변화', '',
              '직전 3년과 현재 3년에 발표한 해당 분야 논문만 비교했다. 해당 학교가 다른 대학의 같은 분야와 같은 속도로 변했을 때의 기대 편수와 실측값의 차이를 특화 초과 편수로 표시한다. 예를 들어 다른 대학의 해당 분야 논문 수가 두 배가 되었다면 해당 학교의 직전 편수 두 배를 현재 실측값과 비교한다. 학교가 참여한 논문은 다른 대학 비교집단에서 뺐다.', '']
    sig=load(dest,'significant-periods')
    m=sig['meta']
    report.extend([f'적격 비교 {m["eligible_tests"]:,}건에 단측 Fisher 검정과 BY 보정을 적용한 결과 {m["school_count"]}개 대학에서 {m["period_count"]}개 구간이 표시됐다. 이 중 {m["sustained_count"]}개는 두 개 이상의 연속된 창에서 관측됐다. 아래는 정점 초과 편수가 큰 세 구간이다.', '',
                   '| 대학 | 동일 분야 | 정점 3년 | 학교 직전 → 현재 | 다른 대학 직전 → 현재 | 특화 초과 편수 | BY q |',
                   '|---|---|---|---:|---:|---:|---:|'])
    for z in sorted(sig['periods'],key=lambda z:-z['excess'])[:3]:
        report.append(f'| {z["school"]} | {byid[z["cluster"]]["label"]} | {z["window_start"]}–{z["window_end"]} | {z["k0"]} → {z["k"]}편 | {z["o0"]} → {z["o"]}편 | {z["excess"]:+,.1f}편 | {z["q_by"]:.3g} |')
    report+=['','인접한 창은 최대 두 해를 공유한다. 연구팀의 크기, 공동 게재, 소속주소의 포착 차이도 편수에 영향을 줄 수 있다. 관측된 증가는 채용·개명·사업단 지원의 효과를 직접 추정한 값이 아니다.',
             '', '## 측정과 검산', '']
    for k,v in methods:
        report.extend([f'### {k}', '', v, ''])
    report += [' · '.join(f'[{title}]({url})' for title,url in refs), '',
               '[학교·연도별 집계](annual.csv) · [군집별 해석 근거](labels.json) · [모형 민감도](stability.csv) · [학교별 편수 증가 구간](periods/) · [전체 적격 비교](period-tests.csv.gz)', '']
    (dest/'report.md').write_text('\n'.join(report), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    main(args.source, args.destination)
