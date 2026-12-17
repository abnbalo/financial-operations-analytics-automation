// ---------- tabs + print ----------
(function () {
  const tabs = document.querySelectorAll('.fs-tab'), secs = document.querySelectorAll('.fs-sec');
  function open(id, link) {
    let found = false;
    secs.forEach((s) => { if (s.id === id) found = true; });
    if (!found) return;
    secs.forEach((s) => { s.hidden = s.id !== id; });
    tabs.forEach((t) => t.setAttribute('aria-selected', String(t.dataset.tab === id)));
    if (link) dash.setLink(id);
  }
  tabs.forEach((t) => t.addEventListener('click', () => open(t.dataset.tab, true)));
  const h = (location.hash || '').slice(1);
  if (h) open(h, false);
  let before = null;
  window.addEventListener('beforeprint', () => { if (before === null) before = [...secs].map((s) => s.hidden); secs.forEach((s) => { s.hidden = false; }); });
  window.addEventListener('afterprint', () => { if (before) secs.forEach((s, i) => { s.hidden = before[i]; }); before = null; });
})();
