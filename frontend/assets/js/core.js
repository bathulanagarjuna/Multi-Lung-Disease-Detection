/* Core utilities: namespace, icons, API, router, dialogs, shared state */
(function () {
  'use strict';
  const App = (window.App = { pages: {}, state: { health: null, settings: null, stats: null, current: null, recent: [] } });

  // ------------------------------------------------------------------ constants
  App.CLASSES = ['COVID-19', 'Normal', 'Pneumonia', 'Tuberculosis', 'Lung Cancer']; // model order
  App.DISPLAY = ['Lung Cancer', 'Pneumonia', 'Tuberculosis', 'COVID-19', 'Normal'];  // dashboard order
  App.META = {
    'Lung Cancer': { slug: 'lung-cancer', color: '#ef3b36' },
    'Pneumonia': { slug: 'pneumonia', color: '#1e90ff' },
    'Tuberculosis': { slug: 'tuberculosis', color: '#22c55e' },
    'COVID-19': { slug: 'covid-19', color: '#f59e0b' },
    'Normal': { slug: 'normal', color: '#8b5cf6' },
  };

  // ------------------------------------------------------------------ helpers
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  App.$ = $; App.$$ = $$;
  App.esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  App.fmtDate = (iso) => {
    const d = new Date(iso);
    return isNaN(d) ? '—' : d.toLocaleString(undefined, { year: 'numeric', month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });
  };
  App.fmtBytes = (n) => (n < 1024 * 1024 ? (n / 1024).toFixed(0) + ' KB' : (n / 1024 / 1024).toFixed(2) + ' MB');
  App.pct = (v) => Number(v).toFixed(2) + '%';
  App.debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

  // simple event bus
  const handlers = {};
  App.on = (evt, fn) => (handlers[evt] = handlers[evt] || []).push(fn);
  App.emit = (evt, data) => (handlers[evt] || []).forEach((fn) => { try { fn(data); } catch (e) { console.error(e); } });

  // ------------------------------------------------------------------ icons
  const P = {
    dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    upload: '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
    image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="1.6"/><path d="m21 15-4.5-4.5L5 21"/>',
    activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    sparkles: '<path d="m12 3 1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="m19 15 .8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
    history: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/><path d="M12 7v5l3 2"/>',
    'file-text': '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h6"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 7.5v.01"/>',
    settings: '<path d="M4 6h10M18 6h2M4 12h2M10 12h10M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17v.01"/>',
    'check-circle': '<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.8 2.8L16 9.5"/>',
    download: '<path d="M12 4v12"/><path d="m7 11 5 5 5-5"/><path d="M4 20h16"/>',
    trash: '<path d="M4 7h16"/><path d="M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13"/><path d="M9 7V4h6v3"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    'zoom-in': '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5M11 8v6M8 11h6"/>',
    'zoom-out': '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5M8 11h6"/>',
    reset: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/>',
    maximize: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    'chev-left': '<path d="m15 5-7 7 7 7"/>',
    'chev-right': '<path d="m9 5 7 7-7 7"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
    stethoscope: '<path d="M6 3v6a4 4 0 0 0 8 0V3"/><path d="M10 13v3a5 5 0 0 0 10 0v-2"/><circle cx="20" cy="12" r="2"/>',
    eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    bulb: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.3 1 2.1h5c0-.8.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    bars: '<path d="M5 20V10M12 20V4M19 20v-7"/>',
    donut: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5"/>',
    lungs: '<path d="M12 3v8"/><path d="M12 11c-2 0-3 2-3 3M12 11c2 0 3 2 3 3"/><path d="M8.5 8C6 9 4 13 4 17c0 2 1.500 3 3 3s3-1 3-3V9.500C10 8 9.500 7.700 8.500 8z"/><path d="M15.500 8C18 9 20 13 20 17c0 2-1.500 3-3 3s-3-1-3-3V9.500c0-1.500 1-1.800 1.500-1.500z"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
  };
  App.icon = (name, cls) => `<svg class="i ${cls || ''}" viewBox="0 0 24 24" aria-hidden="true">${P[name] || ''}</svg>`;
  App.hydrateIcons = (root) => {
    $$('[data-icon]', root || document).forEach((el) => {
      if (el.dataset.iconDone) return;
      el.dataset.iconDone = '1';
      el.insertAdjacentHTML('afterbegin', App.icon(el.dataset.icon));
    });
  };
  // glowing lungs artwork (logo + sidebar)
  App.lungsArt = () => `<svg viewBox="0 0 100 112" role="img" aria-label="Lungs"><g fill="url(#lungGrad)" fill-opacity=".35" stroke="#9be3ff" stroke-width="2" stroke-linejoin="round">
    <path d="M44 34C30 38 14 62 12 88c-1 12 8 18 19 14 9-4 13-14 13-26V40z"/><path d="M56 34c14 4 30 28 32 54 1 12-8 18-19 14-9-4-13-14-13-26V40z"/></g>
    <g fill="none" stroke="#c8f0ff" stroke-width="2.2" stroke-linecap="round"><path d="M50 6v34"/><path d="M50 40 38 56M50 40l12 16"/><path d="M38 56 28 66M38 56l2 16M62 56l10 10M62 56l-2 16" stroke-width="1.6"/></g></svg>`;

  // ------------------------------------------------------------------ toasts & dialogs
  App.toast = (msg, type) => {
    const el = document.createElement('div');
    el.className = 'toast ' + (type === 'err' ? 'err' : type === 'ok' ? 'ok' : '');
    el.innerHTML = App.icon(type === 'err' ? 'alert' : type === 'ok' ? 'check-circle' : 'info') + '<span>' + App.esc(msg) + '</span>';
    $('#toasts').appendChild(el);
    setTimeout(() => el.remove(), type === 'err' ? 7000 : 4000);
  };

  App.dialog = ({ title, html, okText = 'OK', cancelText = 'Cancel', danger = false, hideCancel = false, wide = false, onOpen }) =>
    new Promise((resolve) => {
      const modal = $('#modal'), ok = $('#modalOk'), cancel = $('#modalCancel'), box = $('.modal-box', modal);
      $('#modalTitle').textContent = title;
      $('#modalBody').innerHTML = html || '';
      ok.textContent = okText; cancel.textContent = cancelText;
      cancel.hidden = hideCancel;
      ok.className = 'btn ' + (danger ? 'danger' : 'primary');
      box.classList.toggle('wide', wide);
      const prev = document.activeElement;
      const done = (v) => {
        modal.hidden = true;
        ok.onclick = cancel.onclick = modal.onclick = null;
        document.removeEventListener('keydown', onKey);
        if (prev && prev.focus) prev.focus();
        resolve(v);
      };
      const onKey = (e) => { if (e.key === 'Escape') done(false); };
      document.addEventListener('keydown', onKey);
      ok.onclick = () => done(true);
      cancel.onclick = () => done(false);
      modal.onclick = (e) => { if (e.target === modal) done(false); };
      modal.hidden = false;
      App.hydrateIcons($('#modalBody'));
      if (onOpen) onOpen($('#modalBody'), done);
      (hideCancel ? ok : cancel).focus();
    });
  App.confirm = (title, message, okText, danger) => App.dialog({ title, html: '<p>' + App.esc(message) + '</p>', okText, danger });

  App.lightbox = (html) => {
    const lb = $('#lightbox'), prev = document.activeElement;
    $('#lbBody').innerHTML = html;
    App.hydrateIcons($('#lbBody'));
    lb.hidden = false;
    const close = () => { lb.hidden = true; document.removeEventListener('keydown', onKey); if (prev && prev.focus) prev.focus(); };
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', onKey);
    $('#lbClose').onclick = close;
    lb.onclick = (e) => { if (e.target === lb) close(); };
    $('#lbClose').focus();
  };

  // ------------------------------------------------------------------ API
  App.api = async (path, opts = {}) => {
    const init = { method: opts.method || 'GET', headers: {} };
    if (opts.json !== undefined) { init.body = JSON.stringify(opts.json); init.headers['Content-Type'] = 'application/json'; }
    let res;
    try { res = await fetch(path, init); }
    catch (e) { throw new Error('Cannot reach the server. Make sure the application is still running.'); }
    let data = null;
    try { data = await res.json(); } catch (e) { /* not JSON */ }
    if (!res.ok) throw new Error((data && data.error) || `Request failed (${res.status}).`);
    return data;
  };

  // Upload with progress (XHR). Returns {promise, abort}.
  App.analyzeFile = (file, patientId, { onProgress, onUploaded } = {}) => {
    const xhr = new XMLHttpRequest();
    const promise = new Promise((resolve, reject) => {
      const fd = new FormData();
      fd.append('ct_image', file, file.name);
      fd.append('patient_id', patientId || '');
      xhr.open('POST', '/api/analyze');
      xhr.upload.onprogress = (e) => { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total); };
      xhr.upload.onload = () => onUploaded && onUploaded();
      xhr.onerror = () => reject(new Error('Cannot reach the server. Make sure the application is still running.'));
      xhr.onabort = () => reject(Object.assign(new Error('Analysis cancelled.'), { cancelled: true }));
      xhr.onload = () => {
        let data = null;
        try { data = JSON.parse(xhr.responseText); } catch (e) { /* ignore */ }
        if (xhr.status === 201 && data && data.id) resolve(data);
        else reject(new Error((data && data.error) || `Analysis failed (${xhr.status}).`));
      };
      xhr.send(fd);
    });
    return { promise, abort: () => xhr.abort() };
  };

  // ------------------------------------------------------------------ shared data
  App.camUrl = (rec, cls, kind, opacityPct, download) => {
    const s = App.state.settings || {};
    const op = (opacityPct == null ? s.heatmap_opacity : opacityPct) / 100;
    return `${rec.urls.gradcam}${App.META[cls].slug}?kind=${kind}&opacity=${op}&scaling=${s.heatmap_scaling || 'per_class'}${download ? '&download=1' : ''}`;
  };

  App.setCurrent = (rec) => { App.state.current = rec; App.emit('current', rec); };

  App.refreshStats = async () => {
    try {
      const s = (App.state.stats = await App.api('/api/stats'));
      const set = (id, v) => { const el = $(id); if (el) el.textContent = v; };
      set('#statTotal', s.total); set('#statNormal', s.normal); set('#statAbnormal', s.abnormal);
      set('#statNormalPct', s.total ? `(${Math.round(s.normal_pct)}%)` : '—');
      set('#statAbnormalPct', s.total ? `(${Math.round(s.abnormal_pct)}%)` : '—');
      set('#statClasses', s.supported_classes);
      App.emit('stats', s);
    } catch (e) { /* header keeps previous numbers */ }
  };

  App.loadRecent = async () => {
    const res = await App.api('/api/predictions?limit=50');
    App.state.recent = res.items;
    App.emit('recent', res.items);
    return res.items;
  };

  App.applyTheme = (theme) => {
    document.documentElement.setAttribute('data-theme', theme);
    try { localStorage.setItem('mld-theme', theme); } catch (e) { /* convenience only */ }
  };
  App.loadSettings = async () => {
    App.state.settings = await App.api('/api/settings');
    App.applyTheme(App.state.settings.theme);
    App.emit('settings', App.state.settings);
  };

  // ------------------------------------------------------------------ router
  const ROUTES = {
    dashboard: 'Dashboard', 'new-scan': 'New CT Scan Analysis', viewer: 'CT Scan Viewer', results: 'AI Prediction Results',
    gradcam: 'Grad-CAM Visualization', history: 'Prediction History', reports: 'Medical Reports', about: 'About Project', settings: 'Settings',
  };
  App.route = 'dashboard';
  App.navigate = (route) => { if (location.hash === '#' + route) show(route); else location.hash = route; };
  function show(route) {
    if (!ROUTES[route]) route = 'dashboard';
    const prev = App.route;
    App.route = route;
    $$('.page').forEach((p) => { p.hidden = p.dataset.route !== route; });
    $$('.nav-item').forEach((a) => {
      const on = a.dataset.route === route;
      a.classList.toggle('active', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    document.title = ROUTES[route] + ' — Multi-Lung Disease Detection';
    closeDrawer();
    if (prev !== route && App.pages[prev] && App.pages[prev].hide) App.pages[prev].hide();
    if (App.pages[route] && App.pages[route].show) App.pages[route].show();
    window.scrollTo({ top: 0 });
  }
  function closeDrawer() {
    $('#sidebar').classList.remove('open'); $('#scrim').classList.remove('show');
    $('#menuBtn').setAttribute('aria-expanded', 'false');
  }
  App.startRouter = () => {
    window.addEventListener('hashchange', () => show(location.hash.slice(1)));
    $('#menuBtn').addEventListener('click', () => {
      const open = $('#sidebar').classList.toggle('open');
      $('#scrim').classList.toggle('show', open);
      $('#menuBtn').setAttribute('aria-expanded', String(open));
    });
    $('#scrim').addEventListener('click', closeDrawer);
    show(location.hash.slice(1));
  };
})();
