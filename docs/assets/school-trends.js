'use strict';

function startSchoolTrends(data) {
 const get = id => document.getElementById(id);
 const byId = new Map(data.units.map(unit => [unit.id, unit]));
 const schoolNames = [...new Set(data.units.map(unit => unit.school))].sort((a, b) => a.localeCompare(b, 'ko'));
 const firstYear = Math.min(...data.papers.map(paper => paper[0]));
 const lastYear = Math.max(...data.papers.map(paper => paper[0]));
 const params = new URLSearchParams(location.search);
 const defaults = {
  track: params.get('track') ?? 'physics',
  nameMode: params.get('exact') === '1' ? 'exact' : 'all',
  name: params.get('exact') === '1' ? '물리학과' : '',
 };
 const track = get('trendTrack'), nameMode = get('trendNameMode'), name = get('trendName');
 const field = get('trendField'), query = get('trendQuery'), topic = get('trendTopic');
 const journal = get('trendJournal'), scale = get('trendScale'), partial = get('trendPartial');
 const schoolQuery = get('trendSchoolQuery'), schoolOptions = get('trendSchoolOptions');
 const journalOptions = [
  ['', '모든 저널'], ['pre', 'Physical Review E'], ['physica-a', 'Physica A'],
  ['aps', 'APS 주요 저널'], ['epj', 'European Physical Journal 계열'],
 ];
 const scieOnly = get('trendScie');
 const venueCatalog = new Map((data.venues?.journals || []).map(item => [item.id, item]));
 const expandedJournals = venueCatalog.size > 0 && data.papers.every(paper => paper.length >= 9);
 const keywordAliases = {
  반도체: ['semiconductor'], 나노: ['nano'], 데이터: ['data'], 정보: ['information'],
  통계물리: ['statistical physics', 'statistical mechanics'], 양자: ['quantum'],
  광: ['optics', 'photonics', 'laser'], 전자: ['electronics'], 바이오: ['biophysics'],
  디스플레이: ['display'], 에너지: ['energy'], 교육: ['education'],
  지구물리: ['geophysics'], 신소재: ['materials'], 천문: ['astronomy'], 응용: ['applied physics'],
 };
 const extendedJournals = data.papers.every(paper => Number.isInteger(paper[7]));
 const scie = expandedJournals ? data.venues.scie : null;
 const scieIds = new Set(scie?.journals || []);
 const eligibleJournals = new Set();
 function matchesSnapshot(paper) {
  return data.venues?.method === 'observed-issn-v1' ? paper[9] === 1 : scieIds.has(paper[8]);
 }
 const requestedJournal = params.get('journal');
 let chosen = new Set(params.has('school') ? params.getAll('school').filter(school => schoolNames.includes(school)) : schoolNames);
 let display = [], details, active, pointButtons = [];
 const formatter = new Intl.NumberFormat('ko-KR');

 function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
 }
 function options(select, items) {
  select.replaceChildren(...items.map(([value, label]) => new Option(label, value)));
 }
 function selectValue(select, value, fallback) {
  select.value = [...select.options].some(option => option.value === value) ? value : fallback;
 }
 function normalized(text) {
  return text.normalize('NFKC').toLowerCase().trim();
 }
 function nameMatches(names) {
  const term = normalized(name.value);
  if (nameMode.value === 'combined') return names.length > 1 || names.some(label => label.includes('학부'));
  if (nameMode.value === 'all' || !term) return true;
  return names.some(label => {
   const candidate = normalized(label);
   return nameMode.value === 'exact' ? candidate === term : candidate.includes(term);
  });
 }
 function journalMatches(paper) {
  const key = paper[8], entry = venueCatalog.get(key);
  if (expandedJournals && (scieOnly.checked || journal.value)) {
   if (!eligibleJournals.has(key) || (scieOnly.checked && !matchesSnapshot(paper))) return false;
   if (journal.value.startsWith('publisher-')) return entry.publisher === journal.value.slice(10);
   if (journal.value.startsWith('group-')) return entry.groups.includes(journal.value.slice(6));
   if (['aps', 'epj'].includes(journal.value)) return entry.groups.includes(journal.value);
   return !journal.value || key === journal.value;
  }
  switch (journal.value) {
   case '': return true;
   case 'pre': return key === 'pre' || Boolean(paper[2] & 1);
   case 'physica-a': return key === 'physica-a' || Boolean(paper[2] & 2);
   case 'aps': return Boolean((paper[7] & 1) || (paper[2] & 1) || entry?.groups.includes('aps'));
   case 'epj': return Boolean((paper[7] & 2) || entry?.groups.includes('epj'));
   default: return journal.value.startsWith('group-')
    ? Boolean(entry?.groups.includes(journal.value.slice(6))) : key === journal.value;
  }
 }
 function fieldOptions() {
  if (field.value === 'keyword') return data.keywords.map((label, id) => ({ id, label, terms: keywordAliases[label] || [] }));
  return (field.value === 'citation' ? data.cclusters : data.clusters)
   .map(group => ({ id: group.id, label: group.name, terms: group.terms || [] }));
 }
 function topicOptions(value = topic.value) {
  const entries = fieldOptions();
  const text = normalized(query.value);
  const found = entries.filter(entry => normalized([entry.label, ...entry.terms].join(' ')).includes(text));
  const all = text ? '분야를 선택하세요' : '모든 분야';
  options(topic, [['', all], ...found.map(entry => [String(entry.id), entry.label])]);
  const singleResult = found.length === 1 && text ? String(found[0].id) : '';
  selectValue(topic, value || singleResult, singleResult);
  const entry = found.find(candidate => String(candidate.id) === topic.value);
  const notes = [];
  if (text && !found.length) notes.push('일치하는 분야가 없어 그래프는 모든 분야를 표시합니다.');
  else if (text && !entry) notes.push('검색 결과에서 분야를 선택하면 그래프에 적용됩니다.');
  if (entry?.terms.length && field.value !== 'keyword') notes.push('대표어 · ' + entry.terms.join(' · '));
  if (field.value !== 'keyword') {
   notes.push(field.value === 'citation'
    ? '공통 참고문헌 기반 군집입니다. 인용 벡터가 없는 논문은 미분류입니다.'
    : '영문 제목·초록을 바탕으로 만든 군집입니다. 텍스트 벡터가 없거나 영문 군집을 배정할 수 없는 논문은 미분류입니다.');
  }
  const note = get('trendFieldNote');
  note.textContent = notes.join(' ');
  note.hidden = !notes.length;
 }
 function fieldMatches(paper) {
  if (topic.value === '') return true;
  const id = Number(topic.value);
  if (field.value === 'keyword') return paper[5].includes(id);
  return paper[field.value === 'citation' ? 6 : 1] === id;
 }
 function yearNames(unit, year) {
  return [...new Set(unit.history.filter(record => record.year === year)
   .flatMap(record => record.name.split(' / ')).filter(Boolean))];
 }
 function collect() {
  const end = partial.checked ? lastYear : Math.min(lastYear, 2025);
  const years = Array.from({ length: end - firstYear + 1 }, (_, index) => firstYear + index);
  const eligible = new Map();
  const schools = new Map();
  const restrictName = nameMode.value === 'combined' || (nameMode.value !== 'all' && Boolean(name.value.trim()));
  for (const unit of byId.values()) {
   if (!chosen.has(unit.school) || (track.value && unit.track !== track.value)) continue;
   if (!schools.has(unit.school)) {
    schools.set(unit.school, years.map(year => ({ year, total: 0, count: 0, represented: false, names: new Set(), allNames: new Set() })));
   }
   const points = schools.get(unit.school);
   for (const point of points) {
    const names = yearNames(unit, point.year);
    names.forEach(label => point.allNames.add(label));
    if (!nameMatches(names)) continue;
    if (names.length) point.represented = true;
    names.forEach(label => point.names.add(label));
    const yearUnits = eligible.get(point.year) || new Set();
    yearUnits.add(unit.id);
    eligible.set(point.year, yearUnits);
   }
  }
  for (const paper of data.papers) {
   const year = paper[0], yearUnits = eligible.get(year);
   if (!yearUnits) continue;
   const linkedSchools = new Set(paper[4].filter(id => yearUnits.has(id)).map(id => byId.get(id).school));
   const matched = fieldMatches(paper) && journalMatches(paper);
   for (const school of linkedSchools) {
    const point = schools.get(school)[year - firstYear];
    point.represented = true;
    point.total++;
    if (matched) point.count++;
   }
  }
  return schoolNames.filter(school => schools.has(school))
   .map(school => {
    const points = schools.get(school);
    points.forEach((point, index) => {
     const previous = points[index - 1]?.allNames;
     point.changed = Boolean(previous?.size && point.allNames.size
      && (previous.size !== point.allNames.size || [...previous].some(label => !point.allNames.has(label))));
     point.value = !point.represented ? null : scale.value === 'count' ? point.count
      : point.total ? 100 * point.count / point.total : null;
    });
    return { school, points };
   })
   .filter(row => row.points.some(point => restrictName ? point.names.size : point.represented));
 }
 function pointLabel(school, point) {
  const titles = [...point.names].join(' / ') || [...point.allNames].join(' / ') || '학과명 기록 없음';
  const result = point.represented ? formatter.format(point.count) + '편 / 전체 ' + formatter.format(point.total) + '편' : '표시할 관측 없음';
  return school + ' ' + point.year + '년 · ' + titles + ' · ' + result + (point.changed ? ' · 전년과 학과명 기록이 다름' : '');
 }
 function showPoint(school, point) {
  const readout = get('trendPoint');
  const pointKey = school + ':' + point.year;
  if (readout.dataset.point === pointKey) return;
  readout.dataset.point = pointKey;
  readout.replaceChildren(element('strong', school + ' · ' + point.year + '년'));
  const names = [...point.names].join(' / ');
  const allNames = [...point.allNames].join(' / ');
  readout.append(element('span', names || allNames || '학과명 기록 없음'));
  if (!point.represented) {
   readout.append(element('span', allNames ? '해당 명칭 조건의 관측 없음' : '표시할 관측 없음'));
   return;
  }
  const share = point.total ? ' · ' + (100 * point.count / point.total).toFixed(1) + '%' : '';
  readout.append(element('span', '조건 일치 ' + formatter.format(point.count) + '편 / 전체 ' + formatter.format(point.total) + '편' + share));
  if (point.changed) readout.append(element('span', '◆ 전년과 학과명 기록이 다름'));
 }
 function setActive(row, column, moveFocus = false) {
  active?.setAttribute('tabindex', '-1');
  active?.removeAttribute('data-active');
  active = pointButtons[row][column];
  active.tabIndex = 0;
  active.dataset.active = '';
  if (moveFocus) active.focus();
  showPoint(display[row].school, display[row].points[column]);
 }
 function svg(tag, attributes) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
 }
 function plot(points, rowIndex, max) {
  const width = points.length * 40, height = 64, baseline = 58;
  const graph = svg('svg', { viewBox: '0 0 ' + width + ' ' + height, preserveAspectRatio: 'none', 'aria-hidden': 'true' });
  const hatch = 'school-hatch-' + rowIndex;
  const angle = [35, -35, 90][rowIndex % 3];
  const defs = svg('defs', {});
  const pattern = svg('pattern', { id: hatch, width: 7, height: 7, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(' + angle + ')' });
  pattern.append(svg('path', { d: 'M 1 0 V 7', class: 'trend-hatch' }));
  defs.append(pattern);
  graph.append(defs, svg('path', { d: 'M0 ' + baseline + ' H' + width, class: 'trend-baseline' }));
  let run = [];
  function drawRun() {
   if (!run.length) return;
   const line = 'M' + run.map(([x, y]) => x + ' ' + y).join(' L');
   const first = run[0], last = run.at(-1);
   graph.append(svg('path', { d: line + ' V' + baseline + ' H' + first[0] + ' Z', fill: 'url(#' + hatch + ')' }),
    svg('path', { d: line, class: 'trend-line' }));
   if (run.length === 1) graph.append(svg('circle', { cx: last[0], cy: last[1], r: 2.5, class: 'trend-dot' }));
   run = [];
  }
  points.forEach((point, index) => {
   const x = index * 40 + 20;
   if (point.value === null) drawRun();
   else run.push([x, baseline - 49 * point.value / max]);
  });
  drawRun();
  return graph;
 }
 function draw() {
  const chart = get('trendChart');
  const previous = active ? [active.dataset.school, Number(active.dataset.year)] : null;
  const scroll = chart.scrollLeft;
  active = null;
  pointButtons = [];
  chart.replaceChildren();
  const count = display.length;
  const end = partial.checked ? lastYear : Math.min(lastYear, 2025);
  const max = scale.value === 'share' ? 100 : Math.max(1, ...display.flatMap(row => row.points.map(point => point.count)));
  get('trendSummary').textContent = count ? count + '개 학교 · ' + firstYear + '–' + end + '년 · 행마다 같은 눈금 (0–' + formatter.format(max) + (scale.value === 'share' ? '%)' : '편)')
   : '조건에 해당하는 학교가 없습니다. 학교 선택이나 학과명 조건을 확인해 주세요.';
  const readout = get('trendPoint');
  delete readout.dataset.point;
  readout.hidden = get('trendLegend').hidden = !count;
  if (!count) return;
  readout.textContent = '그래프에서 연도를 선택하면 당시 학과명과 집계를 볼 수 있습니다.';
  const grid = element('div', null, 'trend-grid');
  grid.style.setProperty('--years', display[0].points.length);
  const axis = element('div', null, 'trend-row trend-axis');
  const yearAxis = element('div', null, 'trend-years');
  axis.append(element('strong', '학교 / 연도', 'trend-school'), yearAxis);
  for (const point of display[0].points) yearAxis.append(element('span', String(point.year) + (point.year === 2026 ? '*' : '')));
  grid.append(axis);
  display.forEach(({ school, points }, rowIndex) => {
   const row = element('div', null, 'trend-row trend-series');
   row.dataset.color = rowIndex % 3;
   const schoolLabel = element('div', null, 'trend-school');
   schoolLabel.append(element('strong', school), element('span', formatter.format(points.reduce((sum, point) => sum + point.count, 0)) + '편'));
   const plotArea = element('div', null, 'trend-plot');
   plotArea.append(plot(points, rowIndex, max));
   const cells = element('div', null, 'trend-cells');
   pointButtons.push(points.map((point, column) => {
    const button = element('button', point.changed && point.represented ? '◆' : '');
    button.type = 'button';
    button.tabIndex = -1;
    button.dataset.school = school;
    button.dataset.year = point.year;
    if (point.value === null) button.classList.add('trend-missing');
    button.setAttribute('aria-label', pointLabel(school, point));
    button.title = pointLabel(school, point);
    button.addEventListener('pointermove', () => showPoint(school, point));
    button.addEventListener('focus', () => setActive(rowIndex, column));
    button.addEventListener('click', () => setActive(rowIndex, column, true));
    button.addEventListener('keydown', event => {
     const steps = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] };
     const step = steps[event.key];
     if (!step) return;
     event.preventDefault();
     setActive(Math.max(0, Math.min(rowIndex + step[0], display.length - 1)),
      Math.max(0, Math.min(column + step[1], points.length - 1)), true);
    });
    cells.append(button);
    return button;
   }));
   plotArea.append(cells);
   row.append(schoolLabel, plotArea);
   grid.append(row);
  });
  chart.append(grid);
  chart.scrollLeft = scroll;
  const row = previous ? display.findIndex(item => item.school === previous[0]) : -1;
  const column = previous ? display[0].points.findIndex(point => point.year === previous[1]) : -1;
  if (row >= 0 && column >= 0) setActive(row, column);
  else pointButtons[0][0].tabIndex = 0;
 }
 function renderTable() {
  const output = get('trendTable');
  output.replaceChildren();
  if (!details.open || !display.length) return;
  const wrapper = element('div', null, 'scroll trend-table');
  wrapper.tabIndex = 0;
  const table = element('table');
  const caption = table.createCaption();
  caption.textContent = '학교별 연도, 기록된 학과명, 전체 논문과 조건 일치 논문';
  caption.className = 'sr';
  const header = table.createTHead().insertRow();
  for (const label of ['학교', '연도', '해당 연도 학과명', '조건 일치', '전체 논문', '비중']) {
   const heading = element('th', label);
   heading.scope = 'col';
   header.append(heading);
  }
  const body = table.createTBody();
  for (const { school, points } of display) {
   for (const point of points) {
    const row = body.insertRow();
    const heading = element('th', school);
    heading.scope = 'row';
    row.append(heading);
    const titles = [...point.names].join(' / ') || (point.allNames.size ? '명칭 조건에 해당하지 않음' : '기록 없음');
    const cells = [point.year, titles, point.represented ? formatter.format(point.count) : '—',
     point.represented ? formatter.format(point.total) : '—',
     point.total ? (100 * point.count / point.total).toFixed(1) + '%' : '—'];
    for (const cell of cells) row.insertCell().textContent = cell;
   }
  }
  wrapper.append(table);
  output.append(wrapper);
 }
 function schoolSummary() {
  get('trendSchoolSummary').textContent = '학교 선택 · ' + chosen.size + '곳';
 }
 function setSchools(schools) {
  chosen = new Set(schools);
  for (const checkbox of schoolOptions.querySelectorAll('input')) checkbox.checked = chosen.has(checkbox.value);
  update();
 }
 function updateUrl() {
  const url = new URL(location.href);
  const state = { schoolTrack: track.value, nameMode: nameMode.value, name: name.value.trim(),
   field: field.value, topic: topic.value, journal: journal.value, scale: scale.value, partial: partial.checked ? '1' : '' };
  if (scie) {
   if (scieOnly.checked) url.searchParams.delete('scie');
   else url.searchParams.set('scie', '0');
  }
  const initial = { schoolTrack: defaults.track, nameMode: defaults.nameMode, name: defaults.name,
   field: 'keyword', topic: '', journal: '', scale: 'count', partial: '' };
  for (const [key, value] of Object.entries(state)) {
   if (value === initial[key]) url.searchParams.delete(key);
   else url.searchParams.set(key, value);
  }
  url.searchParams.delete('school');
  if (!chosen.size) url.searchParams.append('school', '');
  else if (chosen.size !== schoolNames.length) {
   for (const school of schoolNames) if (chosen.has(school)) url.searchParams.append('school', school);
  }
  if (url.href !== location.href) history.replaceState(history.state, '', url);
 }
 function update(save = true) {
  get('trendNameLabel').hidden = !['contains', 'exact'].includes(nameMode.value);
  get('trendNameNote').hidden = nameMode.value !== 'combined';
  schoolSummary();
  display = collect();
  draw();
  renderTable();
  if (save) updateUrl();
 }
 function reset() {
  selectValue(track, defaults.track, 'physics');
  nameMode.value = defaults.nameMode;
  name.value = defaults.name;
  field.value = 'keyword';
  query.value = '';
  journal.value = '';
  scale.value = 'count';
  partial.checked = false;
  scieOnly.checked = Boolean(scie);
  journalChoices('');
  schoolQuery.value = '';
  schoolQuery.dispatchEvent(new Event('input'));
  topicOptions('');
  setSchools(schoolNames);
 }

 function journalChoices(value) {
  options(journal, expandedJournals ? [['', scieOnly.checked ? 'SCIE 확인 저널 전체' : '모든 저널']] : journalOptions);
  const note = get('trendJournalNote');
  note.hidden = false;
  if (expandedJournals) {
   const tally = new Map();
   for (const paper of data.papers) {
    if ((!partial.checked && paper[0] > 2025) || !venueCatalog.has(paper[8])) continue;
    if (scieOnly.checked && !matchesSnapshot(paper)) continue;
    tally.set(paper[8], (tally.get(paper[8]) || 0) + 1);
   }
   eligibleJournals.clear();
   for (const [key, count] of tally) {
    if (count >= 3) eligibleJournals.add(key);
   }
   const sorted = [...eligibleJournals].map(id => venueCatalog.get(id))
    .sort((a, b) => a.title.localeCompare(b.title, 'en'));
   const publisherNames = data.venues.publishers || {};
   const publishers = element('optgroup');
   publishers.label = '출판사 전체';
   const publisherGroups = [];
   for (const [id, label] of Object.entries(publisherNames)) {
    const titles = sorted.filter(item => item.publisher === id);
    if (!titles.length) continue;
    publishers.append(new Option(label, 'publisher-' + id));
    const group = element('optgroup');
    group.label = label + ' · 개별 저널';
    group.append(...titles.map(item => new Option(item.title, item.id)));
    publisherGroups.push(group);
   }
   const fields = element('optgroup');
   fields.label = '분야별 저널군';
   for (const [key, label] of Object.entries(data.venues.groups)) {
    if (sorted.some(item => item.groups.includes(key))) {
     fields.append(new Option(label, ['aps', 'epj'].includes(key) ? key : 'group-' + key));
    }
   }
   const ungrouped = element('optgroup');
   ungrouped.label = '출판사 분류가 없는 저널';
   ungrouped.append(...sorted.filter(item => !publisherNames[item.publisher]).map(item => new Option(item.title, item.id)));
   journal.append(...[publishers, fields, ...publisherGroups, ungrouped].filter(group => group.children.length));
   const selectedWorks = sorted.reduce((sum, item) => sum + tally.get(item.id), 0);
   note.textContent = '전국 ' + firstYear + '–' + (partial.checked ? lastYear + '년(부분)' : '2025년') +
    ' 표본에서 학교·학과를 선택하기 전, 현재 저널 조건으로 3편 이상 확인된 저널 ' + formatter.format(sorted.length) +
    '종, 고유 논문 ' + formatter.format(selectedWorks) + '편입니다. 출판사·저널별 비중의 분모는 해당 학교·연도의 전체 논문입니다.';
   note.textContent += scie
    ? ' SCIE는 ' + scie.as_of + ' 목록과 논문 저널의 ISSN을 대조한 결과입니다. 출판 당시 등재 여부는 별도 확인이 필요합니다.'
    : ' SCIE 확인 목록이 없어 등재 여부 조건은 적용할 수 없습니다.';
   if (scieOnly.checked && !eligibleJournals.size) note.textContent += ' 조건을 충족하는 SCIE 확인 저널이 없습니다.';
  } else if (!extendedJournals) {
   for (const option of journal.options) if (['aps', 'epj'].includes(option.value)) option.disabled = true;
   note.textContent = '이 공개본은 Physical Review E와 Physica A를 구분합니다. 출판사·SCIE 조건은 저널 정보를 포함해 자료를 다시 생성한 뒤 사용할 수 있습니다.';
  } else {
   note.textContent = '개별 저널·출판사·SCIE 조건은 확장 집계 자료가 필요합니다.';
  }
  const available = [...journal.options].some(option => option.value === value && !option.disabled);
  selectValue(journal, available ? value : '', '');
  if (value && !available) note.textContent += ' 요청한 저널 조건을 적용할 수 없어 상위 범위를 표시합니다.';
 }
 for (const school of schoolNames) {
  const label = element('label');
  const checkbox = element('input');
  checkbox.type = 'checkbox';
  checkbox.value = school;
  checkbox.checked = chosen.has(school);
  checkbox.addEventListener('change', () => {
   if (checkbox.checked) chosen.add(school);
   else chosen.delete(school);
   update();
  });
  label.append(checkbox, school);
  schoolOptions.append(label);
 }
 schoolQuery.addEventListener('input', () => {
  const search = normalized(schoolQuery.value);
  let visible = 0;
  for (const label of schoolOptions.querySelectorAll('label')) {
   label.hidden = !normalized(label.textContent).includes(search);
   if (!label.hidden) visible++;
  }
  get('trendSchoolEmpty').hidden = visible > 0;
 });
 selectValue(track, params.get('schoolTrack') ?? defaults.track, 'physics');
 selectValue(nameMode, params.get('nameMode') ?? defaults.nameMode, 'all');
 name.value = (params.get('name') ?? defaults.name).slice(0, 80);
 selectValue(field, params.get('field'), 'keyword');
 selectValue(scale, params.get('scale'), 'count');
 partial.checked = params.get('partial') === '1';
 scieOnly.disabled = !scie;
 scieOnly.checked = Boolean(scie) && params.get('scie') !== '0';
 journalChoices(requestedJournal);
 topicOptions(params.get('topic'));
 for (const control of [track, nameMode, journal, scale]) control.addEventListener('change', () => update());
 for (const control of [partial, scieOnly]) control.addEventListener('change', () => {
  journalChoices(journal.value);
  update();
 });
 name.addEventListener('input', () => update());
 field.addEventListener('change', () => { query.value = ''; topicOptions(''); update(); });
 query.addEventListener('input', () => { topicOptions(); update(); });
 topic.addEventListener('change', () => { topicOptions(); update(); });
 get('trendSelectAll').onclick = () => setSchools(schoolNames);
 get('trendSelectNone').onclick = () => setSchools([]);
 get('trendSelectFound').onclick = () => setSchools([...schoolOptions.querySelectorAll('label:not([hidden]) input')].map(input => input.value));
 get('trendReset').onclick = reset;
 details = get('trendTable').closest('details');
 details.addEventListener('toggle', renderTable);
 update(false);
}
