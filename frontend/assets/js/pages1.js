/* Pages: dashboard, new-scan, viewer, results, gradcam */
(function () {
  'use strict';
  const { $, $$, esc, icon, META, DISPLAY } = App;
  const V = App.views;
  const live = (route, fn) => {
    const run = () => { if (App.route === route) fn(); };
    App.on('current', run); App.on('settings', run); App.on('recent', run);
    return run;
  };

  // =================================================================== DASHBOARD
  function renderDashboard() {
    const rec = App.state.current;
    const scan = $('#dashScan');
    if (rec) V.scan(scan, rec); else V.empty(scan, { ic: 'image', text: 'No scan loaded', cta: { href: '#new-scan', label: 'Upload CT scan' } });

    const recent = App.state.recent;
    $('#dashThumbs').innerHTML = recent.slice(0, 3).map((r) =>
      `<button type="button" data-id="${r.id}" class="${rec && r.id === rec.id ? 'on' : ''}" title="${esc(r.filename)} — ${esc(r.predicted_class)}" aria-label="Open scan ${esc(r.filename)}"><img src="${r.urls.thumb}" alt=""></button>`).join('');
    $$('#dashThumbs button').forEach((b) => b.addEventListener('click', () => {
      const r = recent.find((x) => x.id === +b.dataset.id); if (r) App.setCurrent(r);
    }));

    // browse recent analyses oldest -> newest
    const n = recent.length, idx = rec ? recent.findIndex((r) => r.id === rec.id) : -1, pos = idx < 0 ? n : n - idx;
    const nav = $('#dashNav');
    nav.innerHTML = `<span class="lbl">${n ? `Scan ${idx < 0 ? '—' : pos} / ${n} <span class="small">(recent analyses)</span>` : 'No analyses yet'}</span>
      <button class="icon-btn" id="dnPrev" aria-label="Older scan" ${n < 2 || pos <= 1 ? 'disabled' : ''}>${icon('chev-left')}</button>
      <input type="range" id="dnRange" min="1" max="${Math.max(n, 1)}" value="${Math.max(pos, 1)}" ${n < 2 ? 'disabled' : ''} aria-label="Browse recent scans">
      <button class="icon-btn" id="dnNext" aria-label="Newer scan" ${n < 2 || pos >= n ? 'disabled' : ''}>${icon('chev-right')}</button>`;
    const go = (p) => { const r = recent[n - p]; if (r) App.setCurrent(r); };
    $('#dnPrev').onclick = () => go(pos - 1);
    $('#dnNext').onclick = () => go(pos + 1);
    $('#dnRange').onchange = (e) => go(+e.target.value);

    V.prediction($('#dashPrediction'), rec);
    V.summary($('#dashSummary'), rec);
    V.camCards($('#dashCams'), rec);
    $('#dashCamNote').textContent = rec
      ? 'Class-specific Grad-CAM from the model’s feature maps and gradients. Heatmaps show model attention for each class, not confirmed lesions.' : '';
    V.donut($('#dashChart'), rec);
    V.insights($('#dashInsights'), rec);
  }
  App.pages.dashboard = {
    show() { renderDashboard(); if (App.lung3d) App.lung3d.setActive(true); },
    hide() { if (App.lung3d) App.lung3d.setActive(false); },
  };
  live('dashboard', renderDashboard);

  // =================================================================== NEW SCAN
  (function newScan() {
    const ST = { file: null, url: null, job: null, busy: false };
    const err = (msg) => { const e = $('#uploadError'); e.hidden = !msg; e.innerHTML = msg ? icon('alert') + '<span>' + esc(msg) + '</span>' : ''; };
    const modelOk = () => !App.state.health || App.state.health.model_loaded;

    function sync() {
      const has = !!ST.file;
      $('#prevEmpty').hidden = has; $('#prevBox').hidden = !has;
      $('#removeBtn').hidden = !has || ST.busy;
      $('#cancelBtn').hidden = !ST.busy;
      $('#analyzeBtn').disabled = !has || ST.busy || !modelOk();
      $('#browseBtn').disabled = ST.busy;
      $('#patientId').disabled = ST.busy;
      $('#scanOverlay').hidden = !ST.busy;
      $('#analyzeBtn').innerHTML = ST.busy ? '<span>Analyzing…</span>' : icon('activity') + 'Analyze CT Scan';
    }
    function clear() {
      if (ST.url) URL.revokeObjectURL(ST.url);
      ST.file = ST.url = null; $('#fileInput').value = ''; $('#upProgress').hidden = true; sync();
    }
    function validate(file) {
      const ok = /\.(png|jpe?g)$/i.test(file.name) && /^image\/(png|jpeg)$/.test(file.type || 'image/png');
      if (!ok) return 'Unsupported file type. Please choose a PNG, JPG or JPEG image (DICOM/NIfTI are not supported).';
      if (!file.size) return 'The selected file is empty.';
      const max = (App.state.health ? App.state.health.max_upload_mb : 10) * 1024 * 1024;
      if (file.size > max) return `The file is ${App.fmtBytes(file.size)}. The maximum allowed size is ${App.fmtBytes(max)}.`;
      return null;
    }
    function handleFiles(files) {
      err('');
      if (!files || !files.length) return;
      const file = files[0];
      const problem = validate(file);
      if (problem) { clear(); err(problem); return; }
      const url = URL.createObjectURL(file);
      const probe = new Image();
      probe.onload = () => {
        if (Math.min(probe.naturalWidth, probe.naturalHeight) < 32) { URL.revokeObjectURL(url); clear(); err('The image is too small (minimum 32 × 32 pixels).'); return; }
        clear(); ST.file = file; ST.url = url;
        $('#prevImg').src = url;
        $('#prevMeta').innerHTML = `<dt>File</dt><dd>${esc(file.name)}</dd><dt>Size</dt><dd>${App.fmtBytes(file.size)}</dd><dt>Format</dt><dd>${esc(file.type || 'image')}</dd><dt>Dimensions</dt><dd>${probe.naturalWidth} × ${probe.naturalHeight} px (2D image)</dd>`;
        sync();
        if (files.length > 1) App.toast('Only the first image is analyzed. Use the CT Scan Viewer to browse several images.');
      };
      probe.onerror = () => { URL.revokeObjectURL(url); clear(); err('This file could not be read as an image. It may be corrupted.'); };
      probe.src = url;
    }
    async function analyze() {
      if (!ST.file || ST.busy) return;
      err(''); ST.busy = true;
      const bar = $('#upBar'), prog = $('#upProgress');
      prog.hidden = false; prog.classList.remove('indet'); bar.style.width = '0%';
      $('#scanStatus').textContent = 'Uploading… 0%';
      sync();
      ST.job = App.analyzeFile(ST.file, $('#patientId').value.trim(), {
        onProgress: (f) => { bar.style.width = Math.round(f * 100) + '%'; $('#scanStatus').textContent = `Uploading… ${Math.round(f * 100)}%`; },
        onUploaded: () => { prog.classList.add('indet'); $('#scanStatus').textContent = 'Running CLAHE preprocessing, EfficientNet-B0 and Grad-CAM…'; },
      });
      try {
        const rec = await ST.job.promise;
        ST.busy = false; clear();
        App.setCurrent(rec);
        await Promise.all([App.refreshStats(), App.loadRecent()]);
        App.toast('Analysis complete.', 'ok');
        App.navigate('dashboard');
      } catch (e) {
        ST.busy = false; prog.hidden = true; sync();
        if (e.cancelled) { App.toast('Analysis cancelled.'); App.refreshStats(); App.loadRecent(); }
        else { err(e.message); App.toast(e.message, 'err'); }
      }
    }

    App.pages['new-scan'] = {
      show() {
        $('#maxMb').textContent = App.state.health ? App.state.health.max_upload_mb : 10;
        if (!modelOk()) err('The AI model is not loaded, so analysis is unavailable. ' + (App.state.health.model_error || ''));
        sync();
      },
    };
    App.on('health', () => { if (App.route === 'new-scan') App.pages['new-scan'].show(); });

    const dz = $('#dropzone');
    $('#browseBtn').addEventListener('click', (e) => { e.stopPropagation(); $('#fileInput').click(); });
    dz.addEventListener('click', () => { if (!ST.busy) $('#fileInput').click(); });
    dz.addEventListener('keydown', (e) => { if ((e.key === 'Enter' || e.key === ' ') && !ST.busy) { e.preventDefault(); $('#fileInput').click(); } });
    $('#fileInput').addEventListener('change', (e) => handleFiles(e.target.files));
    ['dragenter', 'dragover'].forEach((t) => dz.addEventListener(t, (e) => { e.preventDefault(); dz.classList.add('drag'); }));
    ['dragleave', 'drop'].forEach((t) => dz.addEventListener(t, (e) => { e.preventDefault(); dz.classList.remove('drag'); }));
    dz.addEventListener('drop', (e) => { if (!ST.busy) handleFiles(e.dataTransfer.files); });
    // stop the browser from navigating to a file dropped outside the drop zone
    ['dragover', 'drop'].forEach((t) => window.addEventListener(t, (e) => { if (!e.target.closest('#dropzone')) e.preventDefault(); }));
    $('#analyzeBtn').addEventListener('click', analyze);
    $('#removeBtn').addEventListener('click', () => { err(''); clear(); });
    $('#cancelBtn').addEventListener('click', () => ST.job && ST.job.abort());
  })();

  // =================================================================== VIEWER
  (function viewer() {
    const S = { items: [], i: 0, zoom: 1, x: 0, y: 0, bright: 100, contrast: 100, urls: [] };
    const img = () => $('#vImg');
    const ZMIN = 0.25, ZMAX = 8;

    function defaults() {
      const s = App.state.settings || {};
      S.bright = s.default_brightness || 100; S.contrast = s.default_contrast || 100;
      $('#vBright').value = S.bright; $('#vContrast').value = S.contrast;
    }
    function apply() {
      img().style.transform = `translate(${S.x}px,${S.y}px) scale(${S.zoom})`;
      img().style.filter = `brightness(${S.bright}%) contrast(${S.contrast}%)`;
      $('#vZoomLabel').textContent = Math.round(S.zoom * 100) + '%';
      $('#vBrightOut').textContent = S.bright + '%'; $('#vContrastOut').textContent = S.contrast + '%';
    }
    function resetView() { S.zoom = 1; S.x = S.y = 0; defaults(); apply(); }
    function zoomBy(f) { S.zoom = Math.min(ZMAX, Math.max(ZMIN, S.zoom * f)); if (S.zoom <= 1) { S.x = S.y = 0; } apply(); }

    function draw() {
      const n = S.items.length, it = S.items[S.i];
      img().hidden = !it; $('#vEmpty').hidden = !!it; $('#vHud').hidden = !it;
      ['vZoomIn', 'vZoomOut', 'vReset', 'vFull'].forEach((id) => { $('#' + id).disabled = !it; });
      $('#vAnalyze').hidden = !(it && it.file);
      if (it) img().src = it.url;
      $('#vHud').innerHTML = it ? `${esc(it.name)}<br>${n > 1 ? `Slice ${S.i + 1} / ${n}` : '2D image'}` : '';
      $('#vNav').innerHTML = n > 1
        ? `<span class="lbl">Slice ${S.i + 1} / ${n}</span><button class="icon-btn" id="vPrev" aria-label="Previous slice">${icon('chev-left')}</button><input type="range" id="vSlice" min="1" max="${n}" value="${S.i + 1}" aria-label="Slice slider"><button class="icon-btn" id="vNext" aria-label="Next slice">${icon('chev-right')}</button>`
        : `<span class="lbl">${it ? 'Single 2D image — no slices' : 'No image'}</span>`;
      if (n > 1) {
        $('#vPrev').onclick = () => step(-1); $('#vNext').onclick = () => step(1);
        $('#vSlice').oninput = (e) => { S.i = +e.target.value - 1; draw(); };
      }
      $('#vNote').textContent = !it ? '' : n > 1
        ? `${n} images opened as a series for viewing only. Each image is analyzed independently as a 2D image — this is not a 3D volume.`
        : 'Single 2D image. Axial / Coronal / Sagittal reconstruction needs CT volume data (DICOM/NIfTI), which this version does not support.';
      meta();
    }
    function meta() {
      const it = S.items[S.i];
      $('#vMeta').innerHTML = it ? `<dt>File</dt><dd>${esc(it.name)}</dd><dt>Source</dt><dd>${it.file ? 'Opened from computer' : 'Current analysis'}</dd><dt>Size</dt><dd id="vDim">${it.w ? it.w + ' × ' + it.h + ' px' : '…'}</dd>` : '';
    }
    function step(d) { const n = S.items.length; if (n < 2) return; S.i = Math.min(n - 1, Math.max(0, S.i + d)); draw(); }

    function useCurrent() {
      S.urls.forEach(URL.revokeObjectURL); S.urls = [];
      const rec = App.state.current;
      S.items = rec ? [{ url: rec.urls.original, name: rec.filename, w: rec.width, h: rec.height, rec }] : [];
      S.i = 0; resetView(); draw();
    }
    function loadFiles(files) {
      const ok = Array.from(files).filter((f) => /\.(png|jpe?g)$/i.test(f.name) && f.size > 0 && f.size <= 10 * 1024 * 1024);
      if (ok.length < files.length) App.toast(`${files.length - ok.length} file(s) skipped (only PNG/JPG up to 10 MB are supported).`, 'err');
      if (!ok.length) return;
      ok.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
      S.urls.forEach(URL.revokeObjectURL);
      S.urls = ok.map((f) => URL.createObjectURL(f));
      S.items = ok.map((f, k) => ({ url: S.urls[k], name: f.name, file: f }));
      S.i = 0; resetView(); draw();
    }

    img().addEventListener('load', () => {
      const it = S.items[S.i]; if (!it) return;
      it.w = img().naturalWidth; it.h = img().naturalHeight; const d = $('#vDim'); if (d) d.textContent = `${it.w} × ${it.h} px`;
    });
    img().addEventListener('error', () => { if (S.items[S.i]) App.toast('This image could not be displayed.', 'err'); });

    const stage = $('#vStage');
    stage.addEventListener('wheel', (e) => {
      if (!S.items.length) return;
      e.preventDefault();
      if (e.ctrlKey || S.items.length < 2) zoomBy(e.deltaY < 0 ? 1.12 : 1 / 1.12); else step(e.deltaY > 0 ? 1 : -1);
    }, { passive: false });
    let drag = null;
    stage.addEventListener('pointerdown', (e) => { if (!S.items.length) return; drag = { x: e.clientX - S.x, y: e.clientY - S.y }; stage.setPointerCapture(e.pointerId); });
    stage.addEventListener('pointermove', (e) => { if (drag && S.zoom > 1) { S.x = e.clientX - drag.x; S.y = e.clientY - drag.y; apply(); } });
    ['pointerup', 'pointercancel'].forEach((t) => stage.addEventListener(t, () => { drag = null; }));
    stage.addEventListener('dblclick', resetView);
    document.addEventListener('keydown', (e) => {
      if (App.route !== 'viewer' || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return;
      if (e.key === 'ArrowRight') step(1); else if (e.key === 'ArrowLeft') step(-1);
      else if (e.key === '+' || e.key === '=') zoomBy(1.25); else if (e.key === '-') zoomBy(0.8);
    });

    $('#vZoomIn').onclick = () => zoomBy(1.25); $('#vZoomOut').onclick = () => zoomBy(0.8); $('#vReset').onclick = resetView;
    $('#vBright').oninput = (e) => { S.bright = +e.target.value; apply(); };
    $('#vContrast').oninput = (e) => { S.contrast = +e.target.value; apply(); };
    $('#vFull').onclick = () => {
      if (document.fullscreenElement) document.exitFullscreen();
      else if (stage.requestFullscreen) stage.requestFullscreen().catch(() => App.toast('Full screen is not available in this browser.', 'err'));
      else App.toast('Full screen is not available in this browser.', 'err');
    };
    $('#vCurrent').onclick = () => { if (!App.state.current) App.toast('No analyzed scan yet.'); useCurrent(); };
    $('#vLoad').onclick = () => $('#vFiles').click();
    $('#vFiles').onchange = (e) => { loadFiles(e.target.files); e.target.value = ''; };
    $('#vAnalyze').onclick = async () => {
      const it = S.items[S.i]; if (!it || !it.file) return;
      const btn = $('#vAnalyze'); btn.disabled = true; btn.textContent = 'Analyzing…';
      try {
        const rec = await App.analyzeFile(it.file, '').promise;
        App.setCurrent(rec); await Promise.all([App.refreshStats(), App.loadRecent()]);
        App.toast('Analysis complete.', 'ok'); App.navigate('dashboard');
      } catch (e) { App.toast(e.message, 'err'); }
      finally { btn.disabled = false; btn.innerHTML = icon('activity') + 'Analyze this slice'; }
    };

    App.pages.viewer = {
      show() {
        const fromComputer = S.items.length && S.items[0].file;
        if (!fromComputer) useCurrent(); else { defaults(); apply(); draw(); }
      },
    };
    App.on('current', () => { if (App.route === 'viewer' && !(S.items[0] && S.items[0].file)) useCurrent(); });
  })();

  // =================================================================== RESULTS
  function renderResults() {
    const rec = App.state.current;
    $('#resultsEmpty').hidden = !!rec; $('#resultsBody').hidden = !rec;
    if (!rec) { V.noAnalysis($('#resultsEmpty')); return; }
    V.scan($('#resScan'), rec);
    $('#resMeta').innerHTML = V.meta(rec);
    V.prediction($('#resPrediction'), rec);
    V.donut($('#resChart'), rec);
    V.insights($('#resInsights'), rec);
    const a = $('#resReport');
    a.href = rec.urls.report; a.dataset.dl = rec.urls.report + '?download=1'; a.dataset.name = `lung_report_${rec.id}.pdf`;
  }
  App.pages.results = { show: renderResults };
  live('results', renderResults);

  // =================================================================== GRAD-CAM PAGE
  (function gradcam() {
    const G = { cls: null, mode: 'compare', op: 45, recId: null };
    function figure(rec, mode, caption) {
      const c = G.cls;
      return `<figure><div class="cam-view" data-mode="${mode}" style="--op:${G.op / 100}"><img class="base" src="${rec.urls.original}" alt="Original CT"><img class="heat" src="${App.camUrl(rec, c, 'heatmap')}" alt="Grad-CAM heatmap for ${esc(c)}"></div><figcaption>${caption}</figcaption></figure>`;
    }
    function links(rec) {
      const c = G.cls, s = META[c].slug;
      const h = $('#gcDlHeat'), o = $('#gcDlOver');
      h.dataset.dl = App.camUrl(rec, c, 'heatmap', null, true); h.dataset.name = `gradcam_${rec.id}_${s}_heatmap.png`; h.href = h.dataset.dl;
      o.dataset.dl = App.camUrl(rec, c, 'overlay', G.op, true); o.dataset.name = `gradcam_${rec.id}_${s}_overlay.jpg`; o.href = o.dataset.dl;
    }
    function draw() {
      const rec = App.state.current, c = G.cls;
      $$('#gcTabs button').forEach((b) => { const on = b.dataset.c === c; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
      $$('#gcMode button').forEach((b) => b.classList.toggle('on', b.dataset.mode === G.mode));
      const st = $('#gcStage');
      st.style.setProperty('--cc', META[c].color);
      st.innerHTML = G.mode === 'compare' ? figure(rec, 'original', 'Original CT image') + figure(rec, 'overlay', `Grad-CAM for ${esc(c)} (${G.op}% opacity)`)
        : G.mode === 'overlay' ? figure(rec, 'overlay', `Grad-CAM overlay for ${esc(c)} (${G.op}% opacity)`)
        : figure(rec, 'heatmap', `Heatmap only — ${esc(c)}`);
      $('#gcOp').disabled = G.mode === 'heatmap';
      const scaling = (App.state.settings.heatmap_scaling === 'shared') ? 'shared across all classes' : 'normalized per class';
      $('#gcInfo').innerHTML = `<b style="color:${META[c].color}">${esc(c)}</b> — model probability <b>${rec.probabilities[c].toFixed(2)}%</b>${c === rec.predicted_class ? ' (predicted class)' : ''}<br><span class="small">Intensity scaling: ${scaling}</span>`;
      links(rec);
    }
    function render() {
      const rec = App.state.current;
      $('#gcEmpty').hidden = !!rec; $('#gcBody').hidden = !rec;
      if (!rec) { V.noAnalysis($('#gcEmpty')); return; }
      if (G.recId !== rec.id) { G.recId = rec.id; G.cls = rec.predicted_class; G.op = App.state.settings.heatmap_opacity; }
      if (!G.cls) G.cls = rec.predicted_class;
      $('#gcTabs').innerHTML = DISPLAY.map((c) => `<button type="button" role="tab" data-c="${esc(c)}" style="--cc:${META[c].color}">${c}<small>${rec.probabilities[c].toFixed(1)}%</small></button>`).join('');
      $$('#gcTabs button').forEach((b) => b.addEventListener('click', () => { G.cls = b.dataset.c; draw(); }));
      $('#gcOp').value = G.op; $('#gcOpOut').textContent = G.op + '%';
      draw();
    }
    $$('#gcMode button').forEach((b) => b.addEventListener('click', () => { G.mode = b.dataset.mode; if (App.state.current) draw(); }));
    $('#gcOp').addEventListener('input', (e) => {
      G.op = +e.target.value; $('#gcOpOut').textContent = G.op + '%';
      $$('#gcStage .cam-view[data-mode="overlay"]').forEach((v) => v.style.setProperty('--op', G.op / 100));
      $$('#gcStage figcaption').forEach((f) => { f.textContent = f.textContent.replace(/\(\d+% opacity\)/, `(${G.op}% opacity)`); });
      if (App.state.current) links(App.state.current);
    });
    $('#gcOpReset').addEventListener('click', () => { G.op = App.state.settings.heatmap_opacity; $('#gcOp').value = G.op; $('#gcOp').dispatchEvent(new Event('input')); });
    $('#gcBig').addEventListener('click', () => { if (App.state.current) V.camLightbox(App.state.current, G.cls, G.op); });
    App.pages.gradcam = { show: render };
    live('gradcam', render);
  })();

  // allow views.js lightbox to take an explicit opacity
  const baseLightbox = V.camLightbox;
  V.camLightbox = (rec, cls, op) => {
    if (op == null) return baseLightbox(rec, cls);
    const saved = App.state.settings.heatmap_opacity;
    App.state.settings.heatmap_opacity = op;
    try { baseLightbox(rec, cls); } finally { App.state.settings.heatmap_opacity = saved; }
  };
})();
