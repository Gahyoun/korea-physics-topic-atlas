import {enableMapFullscreen} from "../../../stemm-fullscreen.js";
import {clusterColor, colorSwatch} from "../../../stemm-palette.js";
import medicineColors from "../../../stemm-data/cluster-colors/medicine.js";
const byId = id => document.getElementById(id);
const nformat = new Intl.NumberFormat('ko-KR');
const windowSize = 8;
const gradientLow = [245, 247, 251], gradientHigh = [15, 76, 129];

function colorFor(count, maximum) {
  const rgb = gradientLow.map((start, i) => Math.round(start + (gradientHigh[i] - start) * count / maximum));
  const linear = rgb.map(value => {
    const s = value / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  const luminance = linear[0] * .2126 + linear[1] * .7152 + linear[2] * .0722;
  return {fill: 'rgb(' + rgb.join(',') + ')', text: luminance > .179 ? '#101728' : '#fff'};
}

export function clusterBadge(version, id, suffix = '') {
  const badge = document.createElement('span');
  const shade = clusterColor(medicineColors[version.id], Number(id.slice(1)));
  badge.title = shade.toUpperCase();
  badge.append(colorSwatch(shade), id + suffix);
  return badge;
}

function labelCell(row, text, scope) {
  const th = document.createElement('th');
  th.scope = scope;
  th.append(text);
  row.append(th);
}

export function createHeatmap(versions, drawTable) {
  const heading = byId('heat-heading');
  const fullscreen = document.createElement('button');
  heading.after(fullscreen);
  enableMapFullscreen(heading.closest('section'), fullscreen, '의대 교실·진료과 히트맵');
  const max = Math.max(0, ...versions.map(v => (v.heatmap?.specialties || [])
    .reduce((maximum, row) => Math.max(maximum, ...row.counts), 0)));
  const unit = byId('heat-unit'), window = byId('heat-window'), matrix = byId('heat-matrix');
  const selection = byId('heat-read');
  let version, ordered;
  byId('heat-max').textContent = nformat.format(max) + '편';

  function render() {
    const clusters = version.heatmap.clusters;
    const offset = Number(window.value);
    const shown = clusters.slice(offset, offset + windowSize);
    const rows = unit.value ? ordered.filter(s => s.name === unit.value) : ordered.slice(0, 10);
    const tbl = document.createElement('table');
    const caption = version.label + ' · ' + rows.length + '개 교실·진료과 × ' + shown.length + '개 인용 군집';
    tbl.createCaption().textContent = caption;
    const head = tbl.createTHead().insertRow();
    labelCell(head, '교실·진료과', 'col');
    shown.forEach(name => labelCell(head, clusterBadge(version, name), 'col'));
    const body = tbl.createTBody();
    const allButtons = [];
    let selected;
    function activate(btn) {
      if (selected) selected.setAttribute('aria-pressed', 'false');
      btn.setAttribute('aria-pressed', 'true');
      selected = btn;
      selection.textContent = btn.title;
    }
    for (const row of rows) {
      const tr = body.insertRow();
      labelCell(tr, row.name, 'row');
      for (let j = 0; j < shown.length; j++) {
        const value = row.counts[offset + j], cell = tr.insertCell();
        const button = document.createElement('button');
        const description = row.name + ' · ' + shown[j] + ' 군집 ' + nformat.format(value) +
          '편 / 이 교실·과가 참여한 전체 군집 논문 ' + nformat.format(row.n) + '편';
        const color = colorFor(value, max || 1);
        button.type = 'button';
        button.textContent = nformat.format(value);
        button.title = description;
        button.style.backgroundColor = color.fill;
        button.style.color = color.text;
        button.setAttribute('aria-label', description);
        button.setAttribute('aria-pressed', 'false');
        button.tabIndex = allButtons.length ? -1 : 0;
        button.onmouseenter = () => { selection.textContent = description; };
        button.onmouseleave = () => { selection.textContent = selected?.title || hint; };
        button.onfocus = () => {
          const previous = matrix.querySelector('button[tabindex="0"]');
          if (previous) previous.tabIndex = -1;
          button.tabIndex = 0;
          selection.textContent = description;
        };
        button.onclick = () => activate(button);
        allButtons.push(button);
        cell.append(button);
      }
    }
    tbl.onkeydown = event => {
      const index = allButtons.indexOf(event.target);
      if (index < 0) return;
      const next = {ArrowRight:index + 1, ArrowLeft:index - 1, ArrowDown:index + shown.length, ArrowUp:index - shown.length,
        Home:index - index % shown.length, End:index - index % shown.length + shown.length - 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      allButtons[Math.max(0, Math.min(allButtons.length - 1, next))]?.focus();
    };
    const hint = '칸을 가리키거나 눌러 편수를 확인하세요. 키보드는 방향키로 이동합니다.';
    selection.textContent = hint;
    matrix.replaceChildren(tbl);
    byId('heat-numbers').open = false;
    drawTable('heat-table', ['교실·진료과', ...shown, '모든 군집 (편)'],
      rows.map(s => [s.name, ...s.counts.slice(offset, offset + windowSize).map(nformat.format), nformat.format(s.n)]),
      '교실·진료과별 고유 논문 수 (편)');
  }
  unit.onchange = render;
  window.onchange = render;
  return next => {
    version = next;
    const heat = version.heatmap;
    const available = Boolean(heat?.clusters.length && heat.specialties.length);
    byId('heat-body').hidden = !available;
    byId('heat-empty').hidden = available;
    if (!available) {
      byId('heat-empty').textContent = '교실·진료과와 교차 집계할 수 있는 인용 군집이 없습니다.';
      return;
    }
    ordered = [...heat.specialties].sort((a,b) => b.n - a.n || a.name.localeCompare(b.name,'ko'));
    unit.replaceChildren(new Option('배정 논문 수 상위 10개', ''), ...ordered.map(s => new Option(s.name, s.name)));
    window.replaceChildren();
    for (let i = 0; i < heat.clusters.length; i += windowSize) {
      const last = Math.min(heat.clusters.length - 1, i + windowSize - 1);
      window.add(new Option(heat.clusters[i] + ' – ' + heat.clusters[last], String(i)));
    }
    render();
  };
}
