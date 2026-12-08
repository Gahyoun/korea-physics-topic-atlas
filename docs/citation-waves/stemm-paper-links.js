export function paperListURL(year, method, sample, axis, campus, dept, source='', selection={}) {
  const url=new URL('./galaxy/',import.meta.url);
  url.searchParams.set('year',year);url.searchParams.set('method',method);url.searchParams.set('sample',sample);
  if(axis!=null&&axis!=='')url.searchParams.set('axis',axis);
  if(campus)url.searchParams.set('campus',campus);
  if(dept)url.searchParams.set('dept',dept);
  if(source)url.searchParams.set('source',source);
  for(const [key,value] of Object.entries(selection))if(value)url.searchParams.set(key,value);
  url.hash='papers';return url.href;
}
export function yearPaperLink(year, count, url){
  const a=document.createElement('a');
  a.href=url;a.textContent=new Intl.NumberFormat('ko-KR').format(count);
  a.setAttribute('aria-label',year+'년 해당 논문 '+a.textContent+'편 보기');
  a.title=a.getAttribute('aria-label');
  return a;
}
