// These are the longitudinal STEMM categories of the annual undergraduate registry.
export const fieldKeys = ['field', 'mid', 'sub'];
const labels = ['대계열', '중계열', '소계열'];
export const hasField = selection => fieldKeys.some(k => selection[k]);
export const fieldLabel = selection => fieldKeys.map(k => selection[k]).filter(Boolean).join(' › ');

export function matchingUnits(registry, year, selection) {
  const allowedPaths = new Set();
  registry.paths.forEach((path, id) => {
    if (fieldKeys.every((k, i) => !selection[k] || selection[k] === path[i])) allowedPaths.add(id);
  });
  return new Set(registry.years[year].filter(([, ...ids]) => ids.some(id => allowedPaths.has(id))).map(row => row[0]));
}

export function createFieldControls(host, change) {
  const group = document.createElement('fieldset');
  group.className = 'atlas-field-picker';
  const legend = document.createElement('legend');
  legend.textContent = '학과 계열';
  group.append(legend);
  const selects = fieldKeys.map((key, i) => {
    const label = document.createElement('label');
    label.textContent = labels[i];
    const select = document.createElement('select');
    select.disabled = true;
    select.name = key;
    select.add(new Option(labels[i] + ' 전체', ''));
    label.append(select); group.append(label);
    select.onchange = () => {
      const selection = Object.fromEntries(fieldKeys.map((k, j) => [k, j > i ? '' : selects[j].value]));
      change(selection);
    };
    return select;
  });
  group.title='출판 당시 학과의 계열입니다. 간호와 보건은 의학·보건에 포함합니다.';
  host.append(group);
  return (registry, year, selection) => {
    const present = new Set(registry.years[year].flatMap(row => row.slice(1)));
    const paths = [...present].map(id => registry.paths[id]);
    selects.forEach((select, i) => {
      const choices = new Set(paths.filter(p => fieldKeys.slice(0, i).every((k, j) =>
        !selection[k] || selection[k] === p[j])).map(p => p[i]));
      select.replaceChildren(new Option(labels[i] + ' 전체', ''));
      for (const value of [...choices].sort((a,b) => a.localeCompare(b,'ko'))) select.add(new Option(value,value));
      const chosen = selection[fieldKeys[i]] || '';
      if (chosen && !choices.has(chosen)) select.add(new Option(chosen + ' · 해당 연도 공시 없음', chosen));
      select.value = chosen;
      select.disabled = i > 0 && !selection[fieldKeys[i-1]] && !chosen;
    });
  };
}

// Each row counts disjoint works with exactly the same set of affiliated units.
export function fieldSeries(registry, counts, allowed, codesFor, department) {
  const campuses = new Set();
  const annual = [];
  for (const [yearText, groups] of Object.entries(counts)) {
    const year = Number(yearText), codes = codesFor(year);
    const eligible = new Set();
    for (const id of allowed.get(year)) {
      const [code, name] = registry.units[id];
      if ((!codes || codes.has(code)) && (!department || name === department)) {
        eligible.add(id); campuses.add(code);
      }
    }
    if (!eligible.size) continue;
    let papers = 0, assigned = 0;
    const axes = new Map();
    for (const [units, values] of groups) {
      if (!units.some(id => eligible.has(id))) continue;
      for (const [axis, n] of values) {
        papers += n;
        if (axis > 0) { assigned += n; axes.set(axis, (axes.get(axis) || 0) + n); }
      }
    }
    annual.push({year, papers, assigned, counts:[...axes]});
  }
  return {annual, campuses:campuses.size};
}
