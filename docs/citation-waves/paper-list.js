'use strict';

window.createPaperList = function createPaperList(baseUrl = './') {
  const dialog = document.getElementById('paperDialog');
  const node = id => dialog.querySelector('#' + id);
  const closeButton = node('paperClose'), retry = node('paperRetry');
  const status = node('paperStatus'), selection = node('paperSelection'), departments = node('paperDepartments');
  const scroll = node('paperScroll'), list = node('paperItems'), pager = node('paperPager');
  const pageLabel = node('paperPage'), prev = node('paperPrev'), next = node('paperNext');
  const pageSize = 25, shards = new Map();
  const fmt = number => number.toLocaleString('ko-KR');
  let revision = 0, active = null, trigger = null, matches = [], page = 0, histories = null;

  async function readJSON(url) {
    const response = await fetch(new URL(url, new URL(baseUrl, document.baseURI)));
    if (!response.ok) throw new Error('HTTP ' + response.status);
    return response.json();
  }
  function getPapers(year) {
    if (!shards.has(year)) {
      const request = readJSON('papers/' + year + '.json').then(data => {
        const rows = Array.isArray(data) ? data : data.rows;
        if (!Array.isArray(rows) || !rows.every(row => Array.isArray(row) && Array.isArray(row[1]))) {
          throw new Error('Invalid paper list');
        }
        return rows;
      }).catch(error => {
        shards.delete(year);
        throw error;
      });
      shards.set(year, request);
    }
    return shards.get(year);
  }
  function getNames() {
    if (!histories) histories = readJSON('school-names.json').catch(error => {
      histories = null;
      throw error;
    });
    return histories;
  }
  function displayDepartments(items) {
    const labels = [...new Set(items.filter(name => typeof name === 'string' && name.trim()))];
    departments.textContent = labels.length ? '당시 공시 학과 · ' + labels.join(' / ') : '';
    departments.hidden = !labels.length;
  }
  async function showDepartments(args, version) {
    displayDepartments([]);
    if (args.school === 'national') return;
    if (Array.isArray(args.departments)) {
      displayDepartments(args.departments);
      return;
    }
    try {
      const records = await getNames();
      if (version !== revision || !dialog.open) return;
      const names = records[args.school]?.[args.year] || [];
      displayDepartments(names.map(entry => {
        const campus = entry.campus ? ' (' + entry.campus + ')' : '';
        return entry.school + campus + ' · ' + entry.departments.join(', ');
      }));
    } catch {
      // Bibliographic records remain available when disclosure names are unavailable.
    }
  }
  function doiLink(raw) {
    if (typeof raw !== 'string') return null;
    let doi = raw.trim().replace(/^doi:\s*/i, '');
    if (/^https?:\/\//i.test(doi)) {
      try {
        const url = new URL(doi);
        if (!['doi.org','dx.doi.org','www.doi.org'].includes(url.hostname.toLowerCase())) return null;
        doi = decodeURIComponent(url.pathname.slice(1));
      } catch { return null; }
    }
    if (!/^10\.\d{4,9}\/[^\s\x00-\x1f\x7f]+$/iu.test(doi)) return null;
    const link = document.createElement('a');
    link.href = 'https://doi.org/' + doi.split('/').map(encodeURIComponent).join('/');
    link.textContent = 'DOI ' + doi;
    return link;
  }
  function paperRow(row) {
    const item = document.createElement('li');
    const title = document.createElement('p'), meta = document.createElement('p');
    title.className = 'paper-title'; meta.className = 'paper-meta';
    title.textContent = row[2] || '제목 정보 없음';
    meta.append(document.createTextNode(row[3] || '학술지 정보 없음'));
    const link = doiLink(row[4]);
    if (link) meta.append(' · ', link);
    else meta.append(' · DOI 정보 없음');
    item.append(title, meta);
    return item;
  }
  function renderPage() {
    const start = page * pageSize;
    const end = Math.min(start + pageSize, matches.length);
    list.start = start + 1;
    list.replaceChildren(...matches.slice(start, end).map(paperRow));
    scroll.hidden = !matches.length;
    scroll.scrollTop = 0;
    pager.hidden = matches.length <= pageSize;
    const pages = Math.ceil(matches.length / pageSize);
    pageLabel.textContent = pages ? (page + 1) + ' / ' + pages : '';
    prev.disabled = page === 0; next.disabled = end === matches.length;
    let message = matches.length ? '논문 ' + fmt(matches.length) + '편' : '이 조건에 해당하는 논문은 0편입니다.';
    if (!pager.hidden) message += ' · ' + fmt(start + 1) + '–' + fmt(end) + '번째';
    if (Number.isInteger(active.expected) && active.expected !== matches.length) {
      message += ' (그래프 집계 ' + fmt(active.expected) + '편)';
    }
    status.textContent = message;
  }
  async function open(args) {
    const version = ++revision;
    const year = Number(args.year);
    active = {...args, year, school: args.school || 'national'};
    trigger = args.trigger || (dialog.open ? trigger : document.activeElement);
    const schoolName = active.school === 'national' ? '전국' : active.school;
    selection.textContent = [year + '년', schoolName, args.label].filter(Boolean).join(' · ');
    matches = []; page = 0;
    list.replaceChildren(); scroll.hidden = true; pager.hidden = true; retry.hidden = true;
    status.textContent = '논문을 불러오는 중입니다.';
    if (!dialog.open) dialog.showModal();
    showDepartments(active, version);
    if (args.expected === null) {
      status.textContent = Array.isArray(args.clusterIds) && args.clusterIds.length === 0
        ? '이 분야에 대응한 인용 군집이 없어 논문 목록을 구성할 수 없습니다.'
        : '이 학교·연도에는 물리학계열 논문 관측값이 없습니다.';
      return;
    }
    if (!Number.isInteger(year) || year < 1000 || year > 9999) {
      status.textContent = '발행연도를 확인할 수 없습니다.';
      return;
    }
    try {
      const rows = await getPapers(year);
      if (version !== revision || !dialog.open) return;
      const ids = Array.isArray(args.clusterIds) ? new Set(args.clusterIds) : null;
      matches = rows.filter(row => (active.school === 'national' || row[1].includes(active.school))
        && (!ids || ids.has(row[0] || 'missing')));
      renderPage();
    } catch {
      if (version !== revision || !dialog.open) return;
      status.textContent = year + '년 논문 목록을 불러오지 못했습니다.';
      retry.hidden = false;
    }
  }
  closeButton.addEventListener('click', close);
  retry.addEventListener('click', () => { if (active) open({...active, trigger}); });
  function turnPage(step, button) {
    const newPage = page + step;
    if (newPage < 0 || newPage * pageSize >= matches.length) return;
    page = newPage;
    renderPage();
    if (button.disabled) (step > 0 ? prev : next).focus({preventScroll:true});
  }
  prev.addEventListener('click', () => turnPage(-1, prev));
  next.addEventListener('click', () => turnPage(1, next));
  function restoreFocus() {
    const target = trigger;
    revision++;
    active = null;
    trigger = null;
    (target?.isConnected ? target : document.getElementById('year'))?.focus({preventScroll:true});
  }
  function close() {
    if (!dialog.open) return;
    dialog.close();
    restoreFocus();
  }
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    close();
  });
  dialog.addEventListener('close', () => {
    if (!dialog.open && active) restoreFocus();
  });
  return {open, close};
};
