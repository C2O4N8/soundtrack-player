// Run before styles load. A legacy white-glass preset becomes two preferences.
function setThemeIcon(name) {
  const url = '/static/soundtrack' + (name === 'aurora' ? '' : '-' + name) + '.svg';
  const icon = document.querySelector('link[rel="icon"]');
  if (icon.getAttribute('href') === url) return;
  icon.href = url;
  document.documentElement.style.setProperty('--brand-icon', 'url("' + url + '")');
}

(() => {
  const root = document.documentElement;
  function read(key, fallback) {
    try { return JSON.parse(localStorage.getItem('sp.' + key)) ?? fallback; }
    catch { return fallback; }
  }
  const saved = read('theme', 'aurora');
  const legacy = saved === 'glass';
  const valid = ['aurora', 'noir', 'ivory', 'ocean', 'forest', 'sunset'];
  root.dataset.theme = legacy ? 'ivory' : valid.includes(saved) ? saved : 'aurora';
  setThemeIcon(root.dataset.theme);
  root.classList.toggle('glass-on', legacy || read('glassEffect', false) === true);
  root.classList.toggle('desktop', new URLSearchParams(location.search).get('desktop') === '1');
  try {
    if (legacy) {
      localStorage.setItem('sp.glassEffect', 'true');
      localStorage.setItem('sp.theme', '"ivory"');
    }
    localStorage.removeItem('sp.searchHistory');
  } catch { /* Preferences can also run in memory. */ }
})();
