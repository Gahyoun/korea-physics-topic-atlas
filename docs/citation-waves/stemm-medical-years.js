// The ledger always refers to the conference-inclusive corpus so the two venue
// types have a common denominator and remain comparable when the map is filtered.
export function medicalYears(panel,selectYear){
  const summary=document.createElement('summary');
  summary.textContent='의과대학의 연도별 저널·학술대회 논문 수';
  const content=document.createElement('div');
  panel.append(summary,content);
  let data=null,task=null,selectedYear=2025,csvUrl=null;
  const num=n=>new Intl.NumberFormat('ko-KR').format(n);
  async function fill(){
    if(!panel.open||panel.hidden)return;
    if(!data){
      if(task)return;
      content.textContent='연도별 편수를 불러오는 중입니다.';
      task=fetch(new URL('./stemm-data/galaxy/medicine-annual.json',import.meta.url))
        .then(res=>{if(!res.ok)throw Error(res.status);return res.json();});
      try{data=await task;}
      catch{const b=document.createElement('button');b.textContent='다시 불러오기';b.onclick=fill;content.replaceChildren('자료를 불러오지 못했습니다. ',b);return;}
      finally{task=null;}
    }
    if(!panel.open||panel.hidden)return;
    const text=document.createElement('p');
    text.textContent='학술대회 포함 전국 표본에서 의과대학 소속이 확인된 고유 논문을 셌습니다. 연도를 누르면 지도가 해당 연도로 이동합니다.';
    const table=document.createElement('table');
    table.createCaption().textContent='의과대학 소속 고유 논문 수 (편)';
    const header=table.createTHead().insertRow();
    for(const title of ['연도','저널','학술대회','기타·유형 미상','전체']){
      const th=document.createElement('th');th.scope='col';th.textContent=title;header.append(th);
    }
    const body=table.createTBody();
    for(const row of data.annual){
      const tr=body.insertRow(),label=document.createElement('th');label.scope='row';
      if(row.year===selectedYear)tr.className='med-year-current';
      const b=document.createElement('button');b.type='button';b.textContent=row.year+'년';b.onclick=()=>selectYear(row.year);
      label.append(b);tr.append(label);
      for(const count of [row.journal,row.conference,row.other+row.unknown,row.total])tr.insertCell().textContent=num(count);
    }
    if(!csvUrl){
      const header=['연도','저널','학술대회','기타','유형 미상','고유 논문','캠퍼스','좌표가 있는 논문','직접 학과 근거','단과대 주소 근거','두 근거 모두'];
      const lines=data.annual.map(r=>[r.year,r.journal,r.conference,r.other,r.unknown,r.total,r.campuses,r.nPlotted,r.departmentEvidence,r.collegeEvidence,r.bothEvidence]);
      csvUrl=URL.createObjectURL(new Blob(['\uFEFF'+[header,...lines].map(r=>r.join(',')).join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));
    }
    const link=document.createElement('a');
    link.href=csvUrl;link.download='medicine-publications-2014-2025.csv';link.textContent='연도별 편수와 소속 근거 CSV';
    content.replaceChildren(text,table,link);
  }
  panel.addEventListener('toggle',fill);
  return (scope,year)=>{selectedYear=year;panel.hidden=scope!=='medicine';fill();};
}
