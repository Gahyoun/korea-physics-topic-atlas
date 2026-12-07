'use strict';

(() => {
  // English display names and abbreviations come from the local AcademyInfo and OpenAlex
  // institutional directories. Shared abbreviations are intentionally indexed for every match.
  const institutionalNames = {
    가천대학교: 'Gachon University',
    가톨릭대학교: 'Catholic University of Korea|The Catholic University of Korea|CUK',
    강원대학교: 'Kangwon National University|KNU|Gangneung Wonju National University|GWNU',
    건국대학교: 'Konkuk University|KU',
    경기대학교: 'Kyonggi University|KGU',
    경북대학교: 'Kyungpook National University|KNU',
    경상국립대학교: 'Gyeongsang National University|GNU|경상대',
    경희대학교: 'Kyung Hee University|KHU',
    고려대학교: 'Korea University|KU|고대',
    광운대학교: 'Kwangwoon University|KW',
    광주과학기술원: 'Gwangju Institute of Science and Technology|GIST|K-JIST|지스트',
    국립경국대학교: 'Gyeongkuk National University|GKNU|Andong National University|ANU',
    국립공주대학교: 'Kongju National University|KNU',
    국립군산대학교: 'Kunsan National University|KNU|KSNU',
    국립목포대학교: 'Mokpo National University|MNU',
    국립부경대학교: 'Pukyong National University|PKNU',
    국립창원대학교: 'Changwon National University|CWNU',
    국민대학교: 'Kookmin University|KMU',
    단국대학교: 'Dankook University|DKU|DU',
    대구대학교: 'Daegu University|DU',
    동국대학교: 'Dongguk University|DGU',
    동아대학교: 'Dong-A University|DAU',
    동의대학교: 'Dong-Eui University|DEU',
    명지대학교: 'Myongji University|MJU',
    부산대학교: 'Pusan National University|PNU',
    상지대학교: 'Sangji University',
    서강대학교: 'Sogang University',
    서울대학교: 'Seoul National University|SNU',
    서울시립대학교: 'University of Seoul|UOS|서울시립대|시립대',
    성균관대학교: 'Sungkyunkwan University|SKKU|성대',
    세종대학교: 'Sejong University',
    수원대학교: 'University of Suwon|USW',
    숙명여자대학교: "Sookmyung Women's University|숙명여대|숙대",
    순천향대학교: 'Soonchunhyang University|SCH',
    숭실대학교: 'Soongsil University|SSU',
    아주대학교: 'Ajou University',
    연세대학교: 'Yonsei University|연대',
    영남대학교: 'Yeungnam University|YU',
    울산과학기술원: 'Ulsan National Institute of Science and Technology|UNIST|유니스트',
    울산대학교: 'University of Ulsan|UOU',
    이화여자대학교: 'Ewha Womans University|이화여대|이대',
    인천대학교: 'Incheon National University|INU',
    인하대학교: 'Inha University',
    전남대학교: 'Chonnam National University|CNU',
    전북대학교: 'Jeonbuk National University|Chonbuk National University|JBNU|CBNU',
    제주대학교: 'Jeju National University|JNU',
    조선대학교: 'Chosun University',
    중앙대학교: 'Chung-Ang University|CAU|중대',
    충남대학교: 'Chungnam National University|CNU',
    충북대학교: 'Chungbuk National University|CBNU',
    포항공과대학교: 'Pohang University of Science and Technology|POSTECH|포스텍|포항공대',
    한국과학기술원: 'Korea Advanced Institute of Science and Technology|KAIST|카이스트',
    한국외국어대학교: 'Hankuk University of Foreign Studies|HUFS|한국외대|외대',
    한림대학교: 'Hallym University',
    한양대학교: 'Hanyang University|HYU|한대'
  };
  const campuses = {
    고려대학교: ['서울', '안암', 'Seoul', 'Anam'],
    '고려대학교(세종)': ['세종', 'Sejong'],
    연세대학교: ['서울', '신촌', 'Seoul', 'Sinchon'],
    '연세대학교(미래)': ['미래', '원주', 'Mirae', 'Wonju'],
    한양대학교: ['서울', 'Seoul'],
    '한양대학교(ERICA)': ['ERICA', '에리카', '안산', 'Ansan']
  };
  const clean = text => String(text ?? '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
  const short = name => name.replace(/대학교/g, '대').replace(/여자대/g, '여대');
  const withoutCampus = name => name.replace(/\s*[(（].*?[)）]/g, '').trim();

  function lookupEntries(schools, history) {
    const scopes = [{name: 'national', label: '전국', note: '', aliases: ['전국', 'national', '전체', '모든 대학', '전국 대학', 'all']}];
    for (const name of schools) {
      const base = withoutCampus(name);
      const years = history?.[name] || {};
      const records = Object.values(years).flat().filter(record => record && typeof record === 'object');
      const historical = [...new Set(records.map(r => r.school).filter(n => typeof n === 'string' && n && n !== name && n !== base))];
      const campus = campuses[name] || [];
      const sources = new Set([name, base, ...historical, ...(institutionalNames[base] || '').split('|').filter(Boolean)]);
      const aliases = new Set();
      for (const source of sources) {
        const forms = new Set([source, source.replace(/^국립/, ''), withoutCampus(source)]);
        for (const form of forms) {
          aliases.add(form); aliases.add(short(form));
          if (campus.length) {
            for (const c of campus) {
              aliases.add(form + c); aliases.add(short(form) + c);
              aliases.add(form + ' ' + c + ' Campus'); aliases.add(short(form) + c + '캠퍼스');
            }
          }
        }
      }
      const visibleCampus = campus.length ? (campus.includes('에리카') ? 'ERICA · 안산' : campus[0]) : '';
      const note = [visibleCampus ? visibleCampus + ' 캠퍼스' : '',
        historical.length ? '이전 표기 ' + historical.slice(0,3).join(' · ') : ''].filter(Boolean).join(' / ');
      const locations = records.map(r => r.campus).filter(v => typeof v === 'string' && v && !/^\d+$/.test(v));
      for (const location of locations) {
        aliases.add(location); aliases.add(short(base)+location);
      }
      for (const c of campus) aliases.add(c);
      const departmentYears = new Map();
      for (const [year, annualRecords] of Object.entries(years)) {
        for (const department of new Set(annualRecords.flatMap(r => r.departments || []).filter(Boolean))) {
          if (!departmentYears.has(department)) departmentYears.set(department, []);
          departmentYears.get(department).push(Number(year));
        }
      }
      const departments = [...departmentYears.keys()];
      for (const department of departments) {
        aliases.add(department);
        aliases.add(name + department);
        aliases.add(short(base) + department);
      }
      scopes.push({name, label:name, note, aliases:[...aliases], departmentYears});
    }
    return scopes.map((item, i) => ({...item, index:i, keys:[...new Set(item.aliases.map(clean).filter(Boolean))]}));
  }

  window.createSchoolSearch = function createSchoolSearch({select, schools, history={}, onChange}) {
    const box=select.closest('.school-picker');
    const input=box.querySelector('#schoolSearch');
    const trigger=box.querySelector('#schoolToggle');
    const popup=box.querySelector('#schoolPopup');
    const list=box.querySelector('#schoolMatches');
    const empty=box.querySelector('#schoolEmpty');
    const status=box.querySelector('#schoolSearchStatus');
    const entries=lookupEntries(schools,history);
    const byName=new Map(entries.map(e=>[e.name,e]));
    let matches=[], active=-1, opened=false, composing=false;
    const selected=()=>byName.get(select.value) || entries[0];

    function parts(query) {
      const year = String(query).match(/(?:^|\s)(20\d{2})년?(?=\s|$)/);
      return {key:clean(year ? String(query).replace(year[0], ' ') : query), year:year ? Number(year[1]) : null};
    }
    function departmentMatch(entry, key, year) {
      if (!entry.departmentYears || !key) return null;
      const names=[...entry.departmentYears.keys()].filter(name=>!year || entry.departmentYears.get(name).includes(year));
      return names.find(name=>clean(name)===key) || names.find(name=>[entry.name,short(withoutCampus(entry.name))].some(school=>clean(school+name)===key)) ||
        names.find(name=>clean(name).includes(key)) || null;
    }
    function yearRange(years) {
      const ranges=[];
      for (const year of [...years].sort((a,b)=>a-b)) {
        const last=ranges[ranges.length-1];
        if (last && last[1]===year-1) last[1]=year; else ranges.push([year,year]);
      }
      return ranges.map(([a,b])=>a===b?String(a):a+'–'+b).join(', ');
    }
    function find(query) {
      const {key, year}=parts(query);
      if (year && !key) return entries.filter(e=>e.departmentYears && [...e.departmentYears.values()].some(ys=>ys.includes(year)));
      if (!key) return entries;
      return entries.map(entry=>{
        const score=entry.keys.some(v=>v===key) ? 0 : entry.keys.some(v=>v.startsWith(key)) ? 1 :
          entry.keys.some(v=>v.includes(key)) ? 2 : 3;
        if (year && !departmentMatch(entry,key,year)) return {entry,score:3};
        return {entry,score};
      }).filter(m=>m.score<3).sort((a,b)=>a.score-b.score || a.entry.index-b.entry.index).map(m=>m.entry);
    }
    function resolve(value) {
      const key=clean(value);
      if (!key) return null;
      // A full canonical Korean key must round-trip even if its parent name also describes a branch.
      const canonical=entries.find(e=>clean(e.name)===key);
      if (canonical) return canonical.name;
      const exact=entries.filter(e=>e.keys.includes(key));
      return exact.length===1 ? exact[0].name : null;
    }
    function setActive(next,scroll=true) {
      if (active>=0) list.children[active]?.classList.remove('active');
      active=next;
      const option=list.children[active];
      if (option) {
        option.classList.add('active');
        input.setAttribute('aria-activedescendant',option.id);
        if (scroll) option.scrollIntoView({block:'nearest'});
      } else input.removeAttribute('aria-activedescendant');
    }
    function open(query='') {
      matches=find(query);
      active=-1; input.removeAttribute('aria-activedescendant');
      list.replaceChildren(...matches.map(e=>{
        const li=document.createElement('li'); li.id='schoolMatch-'+e.index;
        li.setAttribute('role','option'); li.dataset.school=e.name;
        li.setAttribute('aria-selected',String(e.name===select.value));
        const title=document.createElement('strong'); title.textContent=e.label; li.append(title);
        const {key, year}=parts(query);
        const department=departmentMatch(e,key,year);
        const matchNote=department ? department+' ('+yearRange(e.departmentYears.get(department))+')' : '';
        const description=[matchNote,e.note].filter(Boolean).join(' · ');
        if (description) {const note=document.createElement('small');note.textContent=description;li.append(note);}
        return li;
      }));
      empty.hidden=!!matches.length;
      popup.hidden=false;opened=true;
      input.setAttribute('aria-expanded','true');trigger.setAttribute('aria-expanded','true');
      trigger.setAttribute('aria-label','대학 목록 닫기');
      status.textContent=matches.length ? '선택 가능한 항목 '+matches.length+'개' : '일치하는 대학이 없습니다.';
    }
    function close(restore=true) {
      opened=false;popup.hidden=true;setActive(-1,false);
      input.setAttribute('aria-expanded','false');trigger.setAttribute('aria-expanded','false');
      trigger.setAttribute('aria-label','대학 목록 열기');
      if (restore) input.value=selected().label;
    }
    function sync() {
      if (!opened) input.value=selected().label;
      for (const li of list.children) li.setAttribute('aria-selected',String(li.dataset.school===select.value));
    }
    function commit(entry) {
      if (!entry) return;
      const changed=select.value!==entry.name;
      select.value=entry.name;close();
      input.focus({preventScroll:true});close();
      status.textContent=entry.label+' 선택';
      if (changed) {
        if (typeof onChange==='function') onChange(select.value);
        else select.dispatchEvent(new Event('change',{bubbles:true}));
      }
    }
    input.addEventListener('focus',()=>{open();input.select();});
    input.addEventListener('click',()=>{if(!opened){open();input.select();}});
    input.addEventListener('compositionstart',()=>{composing=true;});
    input.addEventListener('compositionend',()=>{composing=false;open(input.value);});
    input.addEventListener('input',()=>open(input.value));
    input.addEventListener('keydown',e=>{
      if (e.isComposing || composing || e.keyCode===229) return;
      if (e.key==='ArrowDown' || e.key==='ArrowUp') {
        e.preventDefault(); if (!opened) open();
        if (matches.length) {
          const next=active<0 ? (e.key==='ArrowDown'?0:matches.length-1) :
            (active+(e.key==='ArrowDown'?1:-1)+matches.length)%matches.length;
          setActive(next);
        }
      } else if (e.key==='Enter' && opened) {
        e.preventDefault();
        let item=matches[active];
        if (!item) {
          const one=resolve(input.value);
          item=byName.get(one) || (matches.length===1 ? matches[0] : null);
        }
        if (item) commit(item);
        else if (matches.length) status.textContent='여러 대학이 일치합니다. 방향키로 대학을 선택하세요.';
      } else if (e.key==='Escape' && opened) {
        e.preventDefault();e.stopPropagation();close();input.select();
      } else if(e.key==='Tab' && opened) close();
    });
    list.addEventListener('mousedown',e=>e.preventDefault());
    list.addEventListener('click',e=>{
      const option=e.target.closest('[role="option"]');
      if (option) commit(byName.get(option.dataset.school));
    });
    trigger.addEventListener('mousedown',e=>e.preventDefault());
    trigger.addEventListener('click',()=>{
      if(opened){close();return;}
      input.focus({preventScroll:true});open();input.select();
    });
    document.addEventListener('pointerdown',e=>{if(opened && !box.contains(e.target)) close();},true);
    document.addEventListener('focusin',e=>{if(opened && !box.contains(e.target)) close();});
    select.addEventListener('change',sync);
    box.querySelector('#schoolCaption').htmlFor=input.id;
    select.hidden=true;box.querySelector('#schoolSearchUI').hidden=false;sync();
    return {sync,resolve};
  };
})();
