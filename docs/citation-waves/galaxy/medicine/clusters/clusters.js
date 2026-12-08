import {createHeatmap, clusterBadge} from './heatmap.js';

const field = id => document.getElementById(id);
const count = new Intl.NumberFormat('ko-KR');
const decimal = new Intl.NumberFormat('ko-KR', {maximumFractionDigits: 2});
const missing = '—';
let data, version, drawHeatmap;

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
function number(value, unit = '') {
  return Number.isFinite(value) ? decimal.format(value) + unit : missing;
}
function pValue(value) {
  if (!Number.isFinite(value)) return missing;
  return value > 0 && value < 0.001 ? value.toExponential(2) : String(Number(value.toPrecision(3)));
}
function probabilityPlot(observed, expected) {
  const plot = document.createElement('span');
  plot.className = 'med-probability';
  plot.setAttribute('aria-hidden', 'true');
  for (const [kind, value] of [['expected', expected], ['observed', observed]]) {
    if (!Number.isFinite(value)) continue;
    const point = document.createElement('i');
    point.className = kind;
    point.style.left = Math.max(0, Math.min(100, value)) + '%';
    plot.append(point);
  }
  return plot;
}
function table(hostId, headers, rows, caption, empty = '해당하는 결과가 없습니다.') {
  const host = field(hostId);
  if (!rows.length) {
    host.replaceChildren(element('p', empty));
    return;
  }
  const tbl = document.createElement('table');
  if (caption) tbl.createCaption().textContent = caption;
  const head = tbl.createTHead().insertRow();
  for (const name of headers) {
    const th = element('th', name);
    th.scope = 'col';
    head.append(th);
  }
  const body = tbl.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    values.forEach((value, index) => {
      const cell = document.createElement(index === 0 ? 'th' : 'td');
      if (index === 0) cell.scope = 'row';
      if (value instanceof Node) {
        if (value instanceof DocumentFragment) cell.className = 'med-specialties';
        cell.append(value);
      } else {
        cell.textContent = value;
      }
      row.append(cell);
    });
  }
  host.replaceChildren(tbl);
}

function drawUnits() {
  const query = field('unit-search').value.trim().toLocaleLowerCase('ko');
  const sort = field('unit-order').value;
  const delta = x => Number.isFinite(x.observed) && Number.isFinite(x.expected) ? x.observed - x.expected : -Infinity;
  const units = version.specialties.filter(x => x.name.toLocaleLowerCase('ko').includes(query));
  units.sort((a, b) => {
    if (sort === 'name') return a.name.localeCompare(b.name, 'ko');
    if (sort === 'difference' && delta(a) !== delta(b)) return delta(b) - delta(a);
    return b.n - a.n || a.name.localeCompare(b.name, 'ko');
  });
  table('units', ['교실·진료과', '논문 수', '0–100%', '관측 확률', '무작위 대조', '차이 (%p)', '최다 군집 (편)'],
    units.map(item => [item.name, number(item.n), probabilityPlot(item.observed, item.expected), number(item.observed, '%'), number(item.expected, '%'),
      number(delta(item)), item.peakCluster == null ? missing : clusterBadge(version, item.peakCluster, ' (' + number(item.peakCount) + ')')]),
    version.label + ' · ' + count.format(units.length) + '개 교실·진료과');
}

function drawVersion() {
  version = data.versions.find(v => v.id === field('version').value);
  drawHeatmap(version);
  field('version-note').textContent = version.clustered
    ? version.label + ' 표본에서 ' + number(version.clustered) + '편이 ' + number(version.communities) +
      '개 인용 군집에 배정되었습니다. 각 지표의 비교 논문 수는 표에 따로 표시합니다.'
    : version.label + ' ' + number(version.total) +
      '편 중 분석 기준을 충족한 군집이 없어, 교실·진료과별 일치도를 판단할 수 없습니다.';
  table('comparison', ['비교 지표', '비교 논문 (편)', '다른 군집으로 순열 가능 (편)', '관측값', '무작위 대조 평균', '순열 p값'],
    version.metrics.map(m => [m.label, number(m.n), number(m.permutable), number(m.observed, m.unit), number(m.expected, m.unit), pValue(m.p)]));
  table('annual-table', ['출판 연도', '전체 (편)', '군집 배정 (편)', '비교 논문 (편)', '관측값', '무작위 대조 평균'],
    (version.annual || []).map(y => [y.year, number(y.total), number(y.clustered), number(y.compared),
      number(y.observed, '%'), number(y.expected, '%')]), version.label + ' · 연도별 비교');
  field('example-note').textContent = '교실·진료과는 소속 주소에서 확인한 논문 수, 연구 주제는 OpenAlex의 대표 토픽입니다. 한 논문에 여러 교실이 함께 적히면 각 교실에 한 번씩 셉니다. 군집 번호는 선택한 논문 유형 안에서만 비교할 수 있습니다.';
  const items = version.examples.map(group => {
    const note = document.createDocumentFragment();
    note.append(element('span', group.specialties.map(s => s.name + ' ' + number(s.count) + '편').join(' · ') || missing));
    if (group.topics?.length) note.append(element('small', '주요 토픽 · ' + group.topics.map(t => t.name).join(' / ')));
    return [clusterBadge(version, group.cluster), number(group.size), number(group.labeled), note];
  });
  const groupHeaders = ['인용 군집', '전체 (편)', '교실 확인 (편)', '교실·진료과와 주요 토픽'];
  table('examples', groupHeaders, items.slice(0, 5), version.label + ' · 논문 수가 많은 군집',
    '이 표본에서 교실·진료과의 구성을 제시할 수 있는 군집이 없습니다.');
  const details = field('more-examples');
  details.hidden = items.length <= 5;
  details.open = false;
  if (!details.hidden) {
    details.querySelector('summary').textContent = '나머지 ' + number(items.length - 5) + '개 군집 보기';
    table('extra-examples', groupHeaders, items.slice(5));
  } else {
    field('extra-examples').replaceChildren();
  }
  drawUnits();
}

function selectFromURL() {
  const id = new URLSearchParams(location.search).get('version');
  const selected = data.versions.find(v => v.id === id) || data.versions[0];
  field('version').value = selected.id;
  drawVersion();
}

async function load() {
  const status = field('status');
  try {
    const res = await fetch('../../../stemm-data/galaxy/medicine-clusters.json');
    if (!res.ok) throw new Error(String(res.status));
    data = await res.json();
    drawHeatmap = createHeatmap(data.versions, table);
    field('finding').textContent = data.summary;
    table('population', ['표본', '전체 논문', '군집 배정', '교실·진료과 확인', '주 분석에 사용'],
      data.versions.map(v => [v.label, number(v.total), number(v.clustered), number(v.labeled), number(v.compared)]),
      '2014–2025년 소속 고유 논문 수 (편)');
    field('procedures').replaceChildren(...data.methods.map(line => element('p', line)));
    field('version').replaceChildren(...data.versions.map(v => new Option(v.label, v.id)));
    field('version').onchange = () => {
      const url = new URL(location.href);
      url.searchParams.set('version', field('version').value);
      history.pushState(null, '', url);
      drawVersion();
    };
    field('unit-search').oninput = drawUnits;
    field('unit-order').onchange = drawUnits;
    window.onpopstate = selectFromURL;
    selectFromURL();
    status.replaceChildren();
    field('results').hidden = false;
  } catch {
    const button = element('button', '다시 불러오기');
    button.type = 'button';
    button.onclick = load;
    status.replaceChildren('군집 비교 자료를 불러오지 못했습니다. ', button);
  }
}
load();
