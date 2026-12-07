const base = new URL('./stemm-data/landscapes/curriculum-comparison/', import.meta.url);
const paper = 'https://doi.org/10.1140/epjds/s13688-025-00566-6';
const indexText = n => Number.isFinite(n) ? n.toFixed(3) : '—';
const count = n => Number.isFinite(n) ? n.toLocaleString('ko-KR') : '—';
function text(tag, value) {
  const el = document.createElement(tag);
  el.textContent = value;
  return el;
}
function link(title, url) {
  const a = text('a', title);
  a.href = url;
  return a;
}

export function createCurriculumComparison(root, table) {
  let current;
  const stop = () => current?.abort();
  async function show(frame, scope) {
    stop();
    const request = new AbortController();
    current = request;
    root.replaceChildren(text('p', 'STEM 교육과정 비교 자료를 불러오는 중입니다.'));
    const url = new URL(frame.method + '-' + frame.sample + '-' + frame.year + '.json', base);
    try {
      const response = await fetch(url, {signal:request.signal});
      if (!response.ok) throw new Error(String(response.status));
      const data = await response.json();
      if (request !== current || request.signal.aborted) return;
      const c = data.cohort;
      const scopeText = scope === 'stem' ? '선택한 STEM 범위에서' : 'STEMM 중 자연과학·공학(STEM) 범위에서';
      const sample = text('p', scopeText + ' ' + data.year + '년 연구 군집을 Gim·Yun·Lee의 ' +
        data.sourceYear + '년 교육과정 자료로 재구성한 군집 및 단과대 소속과 비교했습니다. ' +
        (data.isContemporaneous ? '두 자료의 기준 연도가 같습니다.' :
          '교육과정의 기준 연도는 고정되며 연구 실적의 연도만 바뀝니다.'));
      const n = text('p', '학과 ' + count(c.eligible) + '개 중 연결이 있는 학과 ' + count(c.linked) +
        '개, 교육과정과 대응한 학과 ' + count(c.matched) + '개, 단과대 소속을 확인한 학과 ' + count(c.withCollege) + '개입니다.');
      const read = text('p', '조정 랜드 지수(ARI)는 두 분할에서 같은 쌍으로 묶인 학과가 얼마나 겹치는지 우연 수준을 보정한 값입니다. 1은 동일한 분할, 0은 우연 기대 수준입니다. 캠퍼스 내부 비교는 같은 캠퍼스 학과 쌍에 한정합니다.');
      const primary=data.resolutions.find(r=>r.gamma===.56&&r.curriculumGamma===.56);
      const finding=primary?text('p','연구와 교육과정의 해상도를 γ = 0.56으로 맞췄을 때 캠퍼스 내부에서 연구 군집과 교육과정 군집의 ARI는 '+
        indexText(primary.withinCurriculumARI)+', 연구 군집과 단과대 소속의 ARI는 '+indexText(primary.withinCollegeARI)+
        '입니다. 두 값의 차이는 '+indexText(primary.withinDifference)+(primary.campusBootstrap95?' (캠퍼스 재표집 95% 구간 '+primary.campusBootstrap95.map(indexText).join('–')+')':'')+'입니다.'):null;
      const details = document.createElement('details');
      details.append(text('summary','해상도별 교육과정·단과대 일치도'));
      const scroll = document.createElement('div');
      scroll.className = 'ls-table';
      const headers = ['연구 γ','교육과정 γ','연구 군집','교육과정 군집','교육과정 ARI','단과대 ARI','대계열 ARI',
        '캠퍼스 내 교육과정 ARI','캠퍼스 내 단과대 ARI','캠퍼스 내 차이¹'];
      const rows = data.resolutions.map(r => [r.gamma,r.curriculumGamma,r.researchGroups,r.curriculumGroups,
        indexText(r.curriculumARI),indexText(r.collegeARI),indexText(r.broadARI),
        indexText(r.withinCurriculumARI),indexText(r.withinCollegeARI),indexText(r.withinDifference)]);
      scroll.append(table(headers,rows));
      details.append(scroll, text('p','¹ 교육과정 ARI에서 단과대 ARI를 뺀 값입니다. 캠퍼스 내부 비교 표본은 ' +
        count(c.withinCampuses) + '개 캠퍼스의 ' + count(c.withinNodes) + '개 학과, ' + count(c.withinPairs) + '쌍입니다.'));
      const notes=document.createElement('details');notes.append(text('summary','학과 대응과 재구성 방법'));
      for(const note of data.provenance.notes)notes.append(text('p',note));
      const links = document.createElement('p');
      links.append(link('교육과정 연구 원문 · 그림 3', paper), ' · ', link('공개 교과목과 학점',data.provenance.source),
        ' · ', link('해당 연도 대조 결과 JSON',url.href));
      root.replaceChildren(sample,n,...(finding?[finding]:[]),read,details,notes,links);
    } catch(error) {
      if(request.signal.aborted || current !== request) return;
      const retry = text('button','다시 불러오기');retry.type='button';retry.onclick=()=>show(frame,scope);
      root.replaceChildren(text('p','선택한 연도의 STEM 교육과정 대조 자료를 불러오지 못했습니다.'),retry,link('교육과정 연구 원문',paper));
    }
  }
  return {show,stop};
}
