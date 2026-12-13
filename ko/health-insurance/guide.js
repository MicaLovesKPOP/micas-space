'use strict';

const root = document.documentElement;
const byId = id => document.getElementById(id);
const theme = byId('theme');
const scheme = matchMedia('(prefers-color-scheme: dark)');
function updateThemeChrome() {
  const resolved = root.dataset.theme === 'auto' ? (scheme.matches ? 'dark' : 'light') : root.dataset.theme;
  document.querySelector('meta[name="theme-color"]').content = {light:'#f6f3eb',dark:'#141c19',oled:'#000000'}[resolved];
}
theme.value = root.dataset.theme;
updateThemeChrome();
scheme.addEventListener('change', updateThemeChrome);
theme.addEventListener('change', () => {
  root.dataset.theme = theme.value;
  try { localStorage.setItem('nl-health-theme-v1', theme.value); } catch {}
  updateThemeChrome();
});

const secs = [...document.querySelectorAll('.chapters > section')];
const toc = [...document.querySelectorAll('.toc a')];
const progress = byId('progress');
let raf = 0;
function syncLocation() {
  raf = 0;
  let active;
  for (const section of secs) {
    if (section.getBoundingClientRect().top <= 148) active = section.id;
    else break;
  }
  for (const a of toc) {
    if (a.hash.slice(1) === active) a.setAttribute('aria-current', 'location');
    else a.removeAttribute('aria-current');
  }
  const max = root.scrollHeight - innerHeight;
  progress.style.width = (max > 0 ? Math.max(0, Math.min(100, scrollY / max * 100)) : 0) + '%';
}
function scheduleLocation() { if (!raf) raf = requestAnimationFrame(syncLocation); }
addEventListener('scroll', scheduleLocation, {passive:true});
addEventListener('resize', scheduleLocation);
document.fonts?.ready.then(scheduleLocation);
scheduleLocation();

const mobileNav = document.querySelector('.mobile-nav');
mobileNav.addEventListener('click', event => {
  if (event.target.closest('a')) mobileNav.open = false;
});

const dialog = byId('search-dialog');
const openSearch = byId('search-open');
const query = byId('query');
const searchStatus = byId('search-status');
const results = byId('search-results');
const normalize = s => s.normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/\s+/gu,' ').trim();
const index = [...document.querySelectorAll('[data-search]')].map(node => {
  const heading = node.querySelector('h2,h3,summary') || node;
  const title = heading.textContent.trim();
  const fragments = [...node.querySelectorAll('p,li,td,dt,.glossary a')].filter(el => el.closest('[data-search]') === node && !el.closest('.refs')).map(el=>el.textContent.trim().replace(/\s+/gu,' '));
  const keywords = normalize(node.dataset.keywords || '');
  const fallback = normalize(node.textContent);
  return {id:node.id,title, fragments,keywords,fallback, normTitle:normalize(title)};
});
const quick = [
  ['first','처음 가입하기','이주·취업·유학과 가입 기한'],
  ['dental','치과 기본 보장','스케일링·아동 치과·사랑니'],
  ['calculator','치과보험 계산기','보험료와 예상 환급액 비교'],
  ['switch','보험 변경 일정','12월·1월 마감일'],
  ['words','네덜란드어 표현','예약과 견적 문의 문장']
];
function renderSearch() {
  const q = normalize(query.value);
  const words = q.split(' ').filter(Boolean);
  let entries = quick;
  if (words.length) {
    entries = index.map(x => {
      const body = x.fragments.length ? normalize(x.fragments.join(' ')) : x.fallback;
      if (!words.every(w => x.normTitle.includes(w) || x.keywords.includes(w) || body.includes(w))) return null;
      const score = (x.normTitle.includes(q)?15:0)+(x.keywords.includes(q)?7:0)+words.reduce((a,w)=>a+(x.normTitle.includes(w)?5:0)+(x.keywords.includes(w)?3:0),0);
      const excerpt = x.fragments.find(p => words.every(w=>normalize(p).includes(w))) || x.fragments.find(p => words.some(w=>normalize(p).includes(w))) || x.fragments[0] || x.title;
      return {id:x.id,title:x.title,score,excerpt};
    }).filter(Boolean).sort((a,b)=>b.score-a.score).slice(0,12).map(x=>[x.id,x.title,x.excerpt]);
  }
  searchStatus.textContent = words.length ? (entries.length ? '검색 결과 '+entries.length+'개' : '검색 결과가 없습니다. 짧은 단어나 다른 표기로 다시 검색해 보세요.') : '빠른 이동 · 검색은 이 페이지 안에서만 실행됩니다.';
  const fragment = document.createDocumentFragment();
  for (const [id,title,excerpt] of entries) {
    const link = document.createElement('a');
    link.href = '#'+id;
    link.className = 'result';
    const name = document.createElement('strong');
    const desc = document.createElement('small');
    name.textContent = title;
    desc.textContent = excerpt.length > 126 ? excerpt.slice(0,126) + '…' : excerpt;
    link.append(name,desc);
    fragment.append(link);
  }
  results.replaceChildren(fragment);
}
function showSearch() {
  if (dialog.open) return;
  renderSearch();
  dialog.showModal();
  query.focus();
  query.select();
}
function resolveTarget() {
  const id = location.hash.slice(1);
  const target = byId(id);
  if (!target) return;
  const details = target.closest('details');
  if (details && !details.open) details.open = true;
  return target;
}
addEventListener('hashchange', resolveTarget);
if (resolveTarget()?.closest('details')) {
  requestAnimationFrame(() => resolveTarget()?.scrollIntoView());
}
openSearch.addEventListener('click', showSearch);
query.addEventListener('input', renderSearch);
dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(); });
results.addEventListener('click', e => {
  const item = e.target.closest('a');
  if (!item) return;
  e.preventDefault();
  dialog.close();
  const target = byId(item.hash.slice(1));
  if (!target) return;
  history.pushState(null,'',item.hash);
  resolveTarget();
  target.scrollIntoView();
  if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex','-1');
  target.focus({preventScroll:true});
});
addEventListener('keydown', e => {
  if (dialog.open && e.key === 'Escape') { e.preventDefault(); dialog.close(); return; }
  if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest?.('input, textarea, select, [contenteditable]') && !dialog.open) {
    e.preventDefault();
    showSearch();
  }
  if (dialog.open && e.key === 'Enter' && e.target === query) {
    const first = results.querySelector('a');
    if (first) { e.preventDefault(); first.click(); }
  }
  if (dialog.open && (e.key === 'ArrowDown' || e.key === 'ArrowUp') && (e.target === query || e.target.closest?.('.result'))) {
    const links = [...results.querySelectorAll('a')];
    const current = links.indexOf(document.activeElement);
    const next = e.key === 'ArrowDown' ? Math.min(current+1,links.length-1) : current-1;
    e.preventDefault();
    (links[next] || query).focus();
  }
});

let toastTimer;
function notify(text) {
  byId('toast').textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(()=> { byId('toast').textContent = ''; },3000);
}
async function copy(text) {
  if (navigator.clipboard?.writeText) {
    try { await navigator.clipboard.writeText(text); return true; } catch {}
  }
  const field = document.createElement('textarea');
  field.value = text;
  field.setAttribute('readonly','');
  field.style.cssText = 'position:fixed;left:0;top:0;opacity:0;';
  document.body.append(field);
  const active = document.activeElement;
  field.select();
  let copied = false;
  try { copied = document.execCommand('copy'); } catch {}
  field.remove();
  active?.focus({preventScroll:true});
  return copied;
}
for (const section of secs) {
  const head = section.querySelector('.chapter-head');
  const label = head.querySelector('h2').textContent;
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'section-share';
  button.dataset.share = section.id;
  button.textContent = '#';
  button.title = '이 부분 링크 복사';
  button.setAttribute('aria-label', label + ' 링크 복사');
  head.append(button);
}
document.body.addEventListener('click',async event => {
  const phrase = event.target.closest('[data-copy-phrase]');
  if (phrase) {
    const value = phrase.closest('.phrase').querySelector('[lang="nl"]').textContent;
    notify(await copy(value) ? '네덜란드어 문장을 복사했어요.' : '복사할 수 없어요. 문장을 길게 눌러 선택해 주세요.');
    return;
  }
  const share = event.target.closest('[data-share]');
  if (!share) return;
  const url = new URL(location.href);
  url.search = '';
  url.hash = share.dataset.share === 'top' ? '' : share.dataset.share;
  if (share.dataset.share === 'top' && navigator.share) {
    try { await navigator.share({title:document.title,url:url.href}); return; } catch (e) { if (e.name === 'AbortError') return; }
  }
  notify(await copy(url.href) ? '공유 링크를 복사했어요.' : '링크를 복사할 수 없어요.');
});

const form = byId('calc-form');
const calcOutput = byId('calc-output');
const euros = new Intl.NumberFormat('en-IE',{style:'currency',currency:'EUR'});
const moneyCents = n => Math.round(n*100);
function updateCalc() {
  const fields = ['total','eligible','premium','rate','cap'].map(byId);
  const [total,eligible,premium,rate,cap] = fields.map(x=>x.valueAsNumber);
  calcOutput.replaceChildren();
  const message = document.createElement('p');
  message.className = 'calc-note';
  if (!fields.every(x=>x.validity.valid) || eligible > total) {
    message.textContent = eligible > total ? '보장 대상 진료비는 총진료비보다 클 수 없습니다.' : '빈칸을 채우고 올바른 범위의 숫자를 입력해 주세요.';
    calcOutput.append(message);
    return;
  }
  const refund = Math.min(moneyCents(cap),Math.round(moneyCents(eligible)*rate/100));
  const direct = moneyCents(total);
  const insurance = direct + moneyCents(premium)*12 - refund;
  const diff = direct - insurance;
  const block = document.createElement('div');
  block.className = 'calc-results';
  for (const [label,v] of [['예상 환급액',refund],['보험 가입 시',insurance],['직접 결제 시',direct]]) {
    const box = document.createElement('span');
    const val = document.createElement('strong');
    box.textContent = label;
    val.textContent = euros.format(v/100);
    box.append(val); block.append(box);
  }
  message.textContent = diff > 0 ? '이 가정에서는 보험 가입이 '+euros.format(diff/100)+' 저렴해요.' : diff < 0 ? '이 가정에서는 직접 결제가 '+euros.format(-diff/100)+' 저렴해요.' : '이 가정에서는 두 방법의 지출이 같아요.';
  calcOutput.append(block,message);
}
form.addEventListener('input',updateCalc);
form.addEventListener('submit',e=>e.preventDefault());
updateCalc();
root.classList.add('is-js');
