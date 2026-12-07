"""Publish aggregate citation waves from the separately fitted reference network."""
import argparse
import csv
import json
import shutil
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from colors import colors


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
        writer.writerow(['school', 'year', 'department_names', 'observation', 'partial', 'total',
                         'classified', 'unclassified', 'cluster', 'label', 'papers',
                         'share_all_pct', 'compare_papers', 'compare_classified', 'annual_lq'])
        for school in [{'school': '전국', **waves['national']}, *waves['schools']]:
            is_national = school['school'] == '전국'
            for row in school['rows']:
                n, total, year = row['classified'], row['total'], row['year']
                if total is not None:
                    assert len(row['counts']) == len(labels)
                    assert sum(row['counts']) == n and n + row['missing'] == total
                status = 'unobserved' if total is None else 'zero_works' if total == 0 else 'observed'
                for i, c in enumerate(labels):
                    k = row['counts'][i] if total is not None else None
                    share = round(100*k/total, 5) if total else None
                    rk, rn, lq = None, None, None
                    if not is_national and total is not None:
                        ref = national[year]
                        rk, rn = ref['counts'][i] - k, ref['classified'] - n
                        if n >= 10 and rn > 0 and rk > 0:
                            lq = round((k/n)/(rk/rn), 5)
                    writer.writerow([school['school'], year, ' | '.join(row.get('labels', [])), status,
                                     int(year == 2026), total, n, row['missing'], c['id'], c['label'],
                                     k, share, rk, rn, lq])


def main(source, dest):
    dest.mkdir(parents=True, exist_ok=True)
    w, labels, palette, model = [load(source, k) for k in ('school_waves', 'labels', 'palette', 'model_audit')]
    examples = load(source, 'theme_examples')['examples']
    assert w['topics'] == [c['id'] for c in labels]
    assert sum(r['total'] for r in w['national']['rows']) == model['n_total']
    stat_index = 0
    for index, cluster in enumerate(labels):
        is_stat = cluster['is_stat_physics']
        fill, stroke = colors(index, stat_index if is_stat else None)
        assert palette[cluster['id']] == dict(color=fill, stroke=stroke)
        stat_index += int(is_stat)
    byid = {c['id']: c for c in labels}
    w['clusters'] = [{**{k: c[k] for k in ('id', 'label', 'is_stat_physics')}, **palette[c['id']]} for c in labels]
    w['unclassified'] = dict(id='missing', label='분류 유보', is_stat_physics=False, color='#D0D5DC', stroke='#636E7C')
    (dest/'waves.json').write_text(json.dumps(w, ensure_ascii=False, separators=(',', ':'), allow_nan=False), encoding='utf-8')
    write_annual(dest, w, labels)
    for name in ('specialization_periods.csv', 'stability.csv', 'labels.json'):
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
    template = template.replace('<table id="labelTable"></table>', '<table id="labelTable">' +
                                table(labels_head, labels_rows) + '</table>')

    cards, note_rows = [], []
    for x in examples:
        q = urlencode(dict(view='school', school=x['school'], metric='share', focus=x['cluster'], year=x['peak']))
        label, school = escape(x['label']), escape(x['school'])
        prev = pair(x['prior_k'], x['prior_n'])
        curr = pair(x['k'], x['n'])
        other = pair(x['ref_k'], x['ref_n'])
        date = f"{x['peak_start']}–{x['peak']}"
        lq = f"{x['lq']:.2f}배"
        cards.append(f'<article class="case" style="--tone:{palette[x["cluster"]]["color"]}"><h3>{school} · {label}</h3>'
                     f'<p><strong>{date} · {lq}</strong></p><p>학교 {curr}<br>다른 대학 {other}</p>'
                     f'<p class="caption">학교의 직전 3년 {prev}</p><a href="?{escape(q)}#waves">연도별 파동 보기</a></article>')
        note_rows.append(f"| {school} | {label} | {date} | {prev} | {curr} | {other} | {lq} |")
    criteria = ('같은 학교 안에서 한 분야의 비중이 커졌는지, 같은 시기 다른 대학보다 높았는지를 따로 계산했다. '
                '아래 사례는 3년간 분류된 논문이 30편 이상이고, 비교집단 비중의 1.5배 이상인 상태가 연속된 3년창 두 개 이상에서 관측된 곳이다. '
                '표시한 기간은 해당 구간에서 상대 비중이 가장 높았던 3년이다. 각 사례의 분모는 군집에 배정된 논문이다.')
    template = template.replace('<p id="casePolicy"></p>', f'<p id="casePolicy">{criteria}</p>')
    template = template.replace('<div id="cases"></div>', '<div id="cases" class="case-grid">' + ''.join(cards) + '</div>')

    national_rows = []
    complete = [r for r in w['national']['rows'] if r['year'] <= 2025]
    for cid in ('C01', 'C05', 'C02', 'C14'):
        idx = w['topics'].index(cid)
        a,b = [(sum(r['counts'][idx] for r in subset), sum(r['total'] for r in subset))
               for subset in (complete[:3], complete[-3:])]
        delta = 100*(b[0]/b[1]-a[0]/a[1])
        national_rows.append([byid[cid]['label'], pair(*a), pair(*b), f'{delta:+.2f}%p'])
    national_heads = ['연구 분야', '2014–2016', '2023–2025', '비중 변화']
    national_expl = ('같은 3년 단위로 전국 물리학계열 고유 논문을 비교했다. 분모에는 분류를 유보한 논문도 포함했다. '
                     '두 기간의 군집 배정률은 각각 83.2%, 83.9%였다. 두 시점 사이의 연도별 등락은 위 그래프에서 확인할 수 있다.')
    nat_section = ('<section aria-labelledby="nat-title"><h2 id="nat-title">전국에서 커진 분야와 작아진 분야</h2>'
                   f'<p class="lead-note">{national_expl}</p><div class="table-scroll" tabindex="0" role="region" aria-label="전국 두 시기 비교"><table>'
                   + table(national_heads, national_rows) + '</table></div></section>')
    template = template.replace('<section id="findings"', nat_section + '\n<section id="findings"')

    methods = [
        ('어떤 자료를 셌나', '2026년 12월 6일 저장한 OpenAlex 서지자료에서 대학알리미 물리학계열 학부 편제와 출판 당시 소속 주소가 연결된 논문·리뷰를 골랐다. 58개 대학의 학과 계보 64개 중 62개에서 한 편 이상이 확인됐다. 같은 논문은 전국에서 한 번, 각 소속 학교에서 한 번씩 센다. 대학명이나 연구소명만 적힌 주소로는 학과를 확인하기 어려워 학교마다 포착률이 다를 수 있다.'),
        ('무엇이 두 논문을 가깝게 하나', '두 논문이 같은 문헌을 참고했으면 연결하고, 흔하게 인용되는 문헌에는 작은 가중치를 주었다. 2014–2025년 27,053편 사이에서 참고문헌을 2편 이상 공유하고 코사인 유사도가 0.04 이상인 이웃을 논문당 최대 20편 골랐다. Leiden으로 군집을 찾고 연결 근거가 약한 논문과 학습 논문이 30편 미만인 군집은 분류를 유보했다. 이 기간 23,058편(85.2%)이 배정됐다. 2026년 부분 자료 2,060편 중 1,540편(74.8%)을 기존 군집에 투영했다. 2026년에 처음 등장한 군집은 이 방식으로 발견할 수 없다.'),
        ('군집의 이름과 색', '군집을 추정한 뒤 각 군집의 중심 논문, 특징적인 제목·초록 표현, 상위 참고문헌 제목을 읽었다. 50개는 하나의 중심 주제가 있었고 8개는 혼합 주제였다. 녹색 두 군집에서 Physical Review E 또는 Physica A에 실린 논문은 복잡망·임계현상 203/691편, 비평형 열역학·단분자 동역학 74/442편이었다. 저널은 사후 해석에만 사용했다. 각 군집은 연구 주제의 한 부분을 나타내며, 그래핀 군집 하나의 변화가 그래핀 전체의 변화를 뜻하지는 않는다.'),
        ('¹ 같은 분류가 다시 나오는가', '참고문헌 20%를 무작위로 지우고 다시 분석한 결과, 양쪽에서 분류된 논문의 조정 랜드 지수(ARI)는 0.747이었다. 원 군집과 가장 비슷한 재분석 군집의 교집합/합집합(Jaccard)이 0.5 미만인 군집은 16개였다. 복잡망·임계현상은 0.83, 비평형·단분자는 0.51이었다. 해상도를 달리하면 47–73개 군집이 나왔다. 2025년을 학습에서 가리고 투영했을 때 양쪽에서 배정된 1,752편 중 1,462편(83.4%)이 대응하는 군집에 놓였다.'),
        ('어느 학교의 특화로 읽을 수 있나', '연도별 비중은 전체 논문이 분모다. 상대 특화도는 학교의 분류 논문 중 해당 군집 비중을, 그 학교 논문을 모두 제외한 전국의 같은 비중으로 나눈 값이다. 학교 간 공동 논문도 비교집단에서 제외했다. 3년창의 세 해가 모두 관측되고 분류율이 50% 이상, 군집 논문이 학교 5편·비교집단 10편 이상일 때 비교했다. 특화도가 1.5 이상이고 두 비중의 Wilson 구간으로 구한 근사 95% 비율 하한이 1을 넘어야 한다. 314개 지속 구간 가운데 대형 공동연구(저자 50명 이상)를 제외해도 276개에서 전 구간 판정이 유지됐다. 겹치는 관측 기간, 연구팀 간 의존성, 여러 대학·분야를 동시에 탐색한 점을 고려해 기술적 비교로 읽는다.')
    ]
    refs = [('Kessler (1963), 서지결합', 'https://doi.org/10.1002/asi.5090140103'),
            ('Traag 외 (2019), Leiden', 'https://www.nature.com/articles/s41598-019-41695-z')]
    template = template.replace('<div id="methods"></div>', '<div id="methods">' +
                                ''.join(f'<h3>{k}</h3><p>{v}</p>' for k,v in methods) +
                                '<p>' + ' · '.join(f'<a href="{url}">{title}</a>' for title,url in refs) + '</p></div>')
    template = template.replace('<a href="report.md">', '<a href="specialization_periods.csv" download>314개 특화 기간 CSV ↓</a><a href="report.md">')
    (dest/'index.html').write_text(template, encoding='utf-8')
    report = ['# 참고문헌으로 본 한국 물리학', '',
              '2014–2025년 논문 27,053편의 참고문헌으로 58개 연구 군집을 찾았다. 국내 물리학계열 학과에서 관측된 연구 주제의 비중과 대학별 특화 시기를 비교했다.',
              '', '[대학별 파동 그래프](https://gahyoun.github.io/korea-physics-topic-atlas/citation-waves/) · [전국 그림](national-waves.pdf) · [58개 대학 그림](schools.zip)',
              '', '## 전국의 변화', '', national_expl, '', '| ' + ' | '.join(national_heads) + ' |',
              '|---|---:|---:|---:|', *['| '+' | '.join(row)+' |' for row in national_rows],
              '', '## 학교 안의 변화와 같은 기간의 상대 특화', '', criteria, '',
              '| 대학 | 인용 군집 | 3년 기간 | 학교의 직전 3년 | 학교 | 다른 대학 | 상대 특화도 |',
              '|---|---|---|---:|---:|---:|---:|', *note_rows, '',
              '건국대의 입자물리 비중은 직전 3년과 비슷하면서 다른 대학보다 높았다. 경희대에서는 복잡망·임계현상 비중 자체가 커졌다. 출판 자료로 관측한 차이는 특정인의 이동이나 학과 개명 효과와 구분해 해석해야 한다.',
              '', '## 측정과 검산', '']
    for k,v in methods:
        report.extend([f'### {k}', '', v, ''])
    report += [' · '.join(f'[{title}]({url})' for title,url in refs), '',
               '[학교·연도별 집계](annual.csv) · [군집별 해석 근거](labels.json) · [모형 민감도](stability.csv) · [지속 구간과 비교 분모](specialization_periods.csv)', '']
    (dest/'report.md').write_text('\n'.join(report), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    main(args.source, args.destination)
