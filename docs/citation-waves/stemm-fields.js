// Annual affiliations use the taxonomy in field-registry.json.
export const fieldKeys = ['field','mid','sub'];
export const fieldParams = [...fieldKeys,'fields'];
export const stemMajors = ['자연과학','공학'];
const labels = ['대계열','중계열','소계열'];
const empty = () => ['','',''];
export function fieldPaths(selection={}) {
  const first = fieldKeys.map(key => selection[key] || '');
  let extras = [];
  try { extras = JSON.parse(selection.fields || '[]'); } catch {}
  const paths = [first,...(Array.isArray(extras) ? extras : [])];
  return paths.filter(p => Array.isArray(p) && p.length===3 && p.every(v=>typeof v==='string') && p.some(Boolean));
}
function pack(rows) {
  const [first=empty(),...rest] = rows.filter(p=>p.some(Boolean));
  return {field:first[0],mid:first[1],sub:first[2],fields:rest.length?JSON.stringify(rest):''};
}
export const hasField = selection => fieldPaths(selection).length>0;
export const fieldLabel = selection => fieldPaths(selection).map(p=>p.filter(Boolean).join(' › ')).join(' + ');
export const includesMedicalCollege = selection => fieldPaths(selection).some(([major,mid,sub])=>major==='의학·보건'&&!mid&&!sub);
export function matchingUnits(registry, year, selection, majors) {
  const choices=fieldPaths(selection), allowed=new Set();
  registry.paths.forEach((path,id)=>{
    if(majors && !majors.includes(path[0]))return;
    if(!choices.length || choices.some(p=>p.every((v,i)=>!v||v===path[i])))allowed.add(id);
  });
  return new Set(registry.years[year].filter(([, ...ids])=>ids.some(id=>allowed.has(id))).map(row=>row[0]));
}
export function createFieldControls(host, change) {
  const group=document.createElement('fieldset'), legend=document.createElement('legend');
  group.className='atlas-field-picker';legend.textContent='학과 계열 · 선택한 계열 중 하나 이상 포함';group.append(legend);
  const rows=document.createElement('div'); rows.className='atlas-field-rows';group.append(rows);
  const add=document.createElement('button');add.type='button';add.textContent='+ 계열 추가';add.title='다른 계열을 함께 포함합니다';add.disabled=true;group.append(add);host.append(group);
  let paths=[], choices=[empty()], signature='';
  function emit(){
    const selection=pack(choices);
    signature=JSON.stringify(fieldPaths(selection));draw();change(selection);
  }
  function draw(){
    while(rows.children.length>choices.length)rows.lastChild.remove();
    choices.forEach((values,index)=>{
      let row=rows.children[index];
      if(!row){
        row=document.createElement('div');row.className='atlas-field-row';rows.append(row);
        fieldKeys.forEach((key,i)=>{
          const label=document.createElement('label');label.textContent=labels[i];
          const select=document.createElement('select');select.name=key;label.append(select);row.append(label);
          select.onchange=()=>{
            const current=choices[index];current[i]=select.value;current.fill('',i+1);
            if(!current.some(Boolean)&&choices.length>1){choices.splice(index,1);}
            emit();
          };
        });
        const remove=document.createElement('button');remove.type='button';remove.textContent='− 제거';
        remove.onclick=()=>{choices.splice(index,1);if(!choices.length)choices=[empty()];emit();(rows.children[Math.min(index,choices.length-1)]?.querySelector('select')||add).focus();};
        row.append(remove);
      }
      [...row.querySelectorAll('select')].forEach((select,i)=>{
        const items=new Set(paths.filter(p=>values.slice(0,i).every((v,j)=>!v||p[j]===v)).map(p=>p[i]));
        select.replaceChildren(new Option(labels[i]+' 전체',''));
        for(const item of [...items].sort((a,b)=>a.localeCompare(b,'ko')))select.add(new Option(item,item));
        if(values[i]&&!items.has(values[i]))select.add(new Option(values[i]+' · 현재 범위에 없음',values[i]));
        select.value=values[i];select.disabled=!paths.length || (i>0&&!values[i-1]&&!values[i]);
        select.setAttribute('aria-label',(index+1)+'번째 계열 '+labels[i]);
      });
      row.lastChild.hidden=choices.length===1&&!values.some(Boolean);
      row.lastChild.setAttribute('aria-label',(index+1)+'번째 계열 제거');
    });
    add.disabled=!paths.length||choices.some(p=>!p.some(Boolean));
  }
  add.onclick=()=>{choices.push(empty());draw();rows.lastChild.querySelector('select').focus();};
  draw();
  return (registry,year,selection,majors)=>{
    const selected=fieldPaths(selection),key=JSON.stringify(selected);
    if(signature!==key){choices=selected.length?selected:[empty()];signature=key;}
    paths=year==null?registry.paths:[...new Set(registry.years[year].flatMap(row=>row.slice(1)))].map(id=>registry.paths[id]);
    if(majors)paths=paths.filter(path=>majors.includes(path[0]));
    draw();
  };
}

// Each row counts disjoint works with exactly the same set of affiliated units.
export function fieldSeries(registry, counts, allowed, codesFor, department) {
  const campuses = new Set();
  const annual = [];
  for (const [yearText, groups] of Object.entries(counts)) {
    const year = Number(yearText), codes = codesFor(year);
    const nameForYear = typeof department==="function" ? department(year) : department;
    const eligible = new Set();
    for (const id of allowed.get(year)) {
      const [code, name] = registry.units[id];
      if ((!codes || codes.has(code)) && (!nameForYear || name === nameForYear)) {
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
