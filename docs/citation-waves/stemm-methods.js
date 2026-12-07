const links = [...document.querySelectorAll('.method-index a')];
const sections = links.map(link => document.getElementById(link.hash.slice(1)));
function highlight() {
  let active = sections[0];
  for (const section of sections) {
    if (section.getBoundingClientRect().top <= 48) active = section;
  }
  if (innerHeight + scrollY >= document.documentElement.scrollHeight - 1) active = sections.at(-1);
  links.forEach((link, i) => {
    if (sections[i] === active) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  });
}
if (sections.length) {
  addEventListener('scroll', highlight, {passive:true});
  addEventListener('resize', highlight);
  addEventListener('toggle', highlight, true);
  highlight();
}

const notes = document.querySelectorAll('.method-cite a');
const tip = document.createElement('aside');
tip.className = 'method-tooltip';
tip.id = 'method-citation-note';
tip.hidden = true;
tip.setAttribute('aria-label','참고문헌 설명');
document.body.append(tip);
let opener = null, pinned = false, hideTimer = 0;
function hideNote(returnFocus = false) {
  clearTimeout(hideTimer);
  const old = opener;
  opener = null; pinned = false; tip.hidden = true;
  old?.setAttribute('aria-expanded','false');
  if (returnFocus) old?.focus({preventScroll:true});
}
function positionNote() {
  if (!opener) return;
  const button = opener.getBoundingClientRect(), box = tip.getBoundingClientRect();
  const left = Math.max(10, Math.min(button.left, document.documentElement.clientWidth-box.width-10));
  const top = button.bottom + 7 + box.height <= innerHeight ? button.bottom+7 : Math.max(10,button.top-box.height-7);
  tip.style.left = left+'px';tip.style.top = top+'px';
}
function openNote(a, pin=false) {
  clearTimeout(hideTimer);
  if (opener===a) {pinned ||= pin;return;}
  if (pinned && !pin) return;
  hideNote();opener=a;pinned=pin;
  const ref=document.getElementById('ref-'+a.dataset.ref);
  const head=document.createElement('header'),loc=document.createElement('strong'),close=document.createElement('button');
  loc.textContent=a.textContent+' '+a.dataset.place;close.type='button';close.textContent='닫기';
  close.onclick=()=>hideNote(true);head.append(loc,close);
  const dl=ref.querySelector('dl').cloneNode(true);
  dl.lastElementChild.remove();dl.lastElementChild.remove();
  const back=document.createElement('a');back.href=a.hash;back.className='tip-back';back.textContent='참고문헌 항목으로';
  back.addEventListener('click',()=>hideNote());
  tip.replaceChildren(head,ref.querySelector('.ref-biblio').cloneNode(true),dl,back);
  tip.hidden=false; a.setAttribute('aria-expanded','true');positionNote();
}
function queueHide() {
  clearTimeout(hideTimer);
  if (!pinned) hideTimer=setTimeout(()=>hideNote(),180);
}
notes.forEach(a=>{
  a.setAttribute('aria-controls',tip.id);a.setAttribute('aria-expanded','false');
  a.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse')openNote(a);});
  a.addEventListener('pointerleave',queueHide);
  a.addEventListener('click',e=>{if(e.ctrlKey||e.metaKey||e.shiftKey)return;e.preventDefault(); if(opener===a&&pinned)hideNote();else {openNote(a,true);tip.querySelector('button').focus({preventScroll:true});}});
});
tip.addEventListener('pointerenter',()=>clearTimeout(hideTimer));tip.addEventListener('pointerleave',queueHide);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&opener)hideNote(true);});
document.addEventListener('pointerdown',e=>{if(opener&&!tip.contains(e.target)&&!opener.contains(e.target))hideNote();});
document.addEventListener('focusin',e=>{if(pinned&&!tip.contains(e.target)&&e.target!==opener)hideNote();});
addEventListener('resize',positionNote);addEventListener('scroll',()=>{if(pinned)positionNote();else hideNote();},{passive:true});
document.querySelectorAll('.ref-context a').forEach(a=>a.addEventListener('click',()=>{
  const target=document.getElementById(a.hash.slice(1));if(!target)return;
  const detail=target.closest('details');if(detail)detail.open=true;
}));
