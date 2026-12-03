/* Pages: history, reports, about, settings */
(function () {
  'use strict';
  const { $, $$, esc, icon, META, DISPLAY } = App;
  const V = App.views;

  // after a record disappears (delete / clear) keep every page consistent
  async function afterDataChange() {
    await Promise.all([App.refreshStats(), App.loadRecent()]);
    const cur = App.state.current;
    if (!cur || !App.state.recent.some((r) => r.id === cur.id)) App.setCurrent(App.state.recent[0] || null);
  }

  // =================================================================== HISTORY
  (function history() {
    let items = [], total = 0, ready = false;
    const local = (v, end) => {
      if (!v) return '';
      const d = new Date(v + (end ? 'T23:59:59' : 'T00:00:00'));
      return isNaN(d) ? '' : d.toISOString().replace(/\.\d{3}Z$/, 'Z');
    };
    async function load() {
      const q = new URLSearchParams();
      const s = $('#hSearch').value.trim(), d = $('#hDisease').value, f = local($('#hFrom').value), t = local($('#hTo').value, true);
      if (s) q.set('search', s); if (d) q.set('disease', d); if (f) q.set('from', f); if (t) q.set('to', t);
      if (f && t && f > t) { $('#hBody').innerHTML = ''; $('#hCount').textContent = ''; V.empty($('#hEmpty'), { ic: 'alert', text: 'The “From” date is after the “To” date.' }); return; }
      try {
        const res = await App.api('/api/predictions?' + q);
        items = res.items; total = res.total; render(!!(s || d || f || t));
      } catch (e) { $('#hBody').innerHTML = ''; V.empty($('#hEmpty'), { ic: 'alert', text: esc(e.message) }); }
    }
    function render(filtered) {
      $('#hCount').textContent = total ? `${total} record${total === 1 ? '' : 's'}${filtered ? ' match your filters' : ''}` : '';
      $('#hTable').hidden = !items.length;
      $('#hEmpty').innerHTML = '';
      if (!items.length) {
        filtered ? V.empty($('#hEmpty'), { ic: 'search', text: 'No records match your search or filters.' })
          : V.empty($('#hEmpty'), { ic: 'history', text: 'No analyses have been stored yet.', cta: { href: '#new-scan', label: 'Analyze a CT scan' } });
        $('#hBody').innerHTML = ''; return;
      }
      $('#hBody').innerHTML = items.map((r) => `<tr data-id="${r.id}">
        <td><img src="${r.urls.thumb}" alt="Scan thumbnail" loading="lazy" data-act="view"></td>
        <td>#${r.id}</td>
        <td><b>${esc(r.patient_id) || '<span class="small">no patient ID</span>'}</b><div class="small">${esc(r.filename)}</div></td>
        <td><span class="pill" style="--cc:${META[r.predicted_class].color}">${esc(r.predicted_class)}</span></td>
        <td>${r.confidence.toFixed(2)}%</td>
        <td>${App.fmtDate(r.created_at)}</td>
        <td class="r"><div class="btn-row" style="justify-content:flex-end;flex-wrap:nowrap">
          <button class="icon-btn" data-act="view" title="View details" aria-label="View details for record ${r.id}">${icon('eye')}</button>
          <button class="icon-btn" data-dl="${r.urls.report}?download=1" data-name="lung_report_${r.id}.pdf" title="Download PDF report" aria-label="Download PDF for record ${r.id}">${icon('download')}</button>
          <button class="icon-btn" data-act="del" title="Delete record" aria-label="Delete record ${r.id}">${icon('trash')}</button></div></td></tr>`).join('');
    }
    function details(rec) {
      App.dialog({
        title: `Record #${rec.id} — ${rec.predicted_class} (${rec.confidence.toFixed(1)}%)`, wide: true, okText: 'Open on dashboard', cancelText: 'Close',
        html: `<div class="grid-two"><div><div class="scan-frame"><img src="${rec.urls.original}" alt="Scan"></div></div>
          <div>${V.bars(rec)}<dl class="meta">${V.meta(rec)}</dl></div></div>
          <div class="btn-row wide"><button class="btn ghost" data-dl="${rec.urls.report}?download=1" data-name="lung_report_${rec.id}.pdf">${icon('download')}Download PDF</button></div>`,
        onOpen: (body) => V.animateBars(body),
      }).then((open) => { if (open) { App.setCurrent(rec); App.navigate('dashboard'); } });
    }
    $('#hBody').addEventListener('click', async (e) => {
      const b = e.target.closest('[data-act]'); if (!b) return;
      const rec = items.find((r) => r.id === +b.closest('tr').dataset.id); if (!rec) return;
      if (b.dataset.act === 'view') details(rec);
      if (b.dataset.act === 'del') {
        const ok = await App.dialog({ title: 'Delete this record?', danger: true, okText: 'Delete',
          html: `<p>Record <b>#${rec.id}</b> (${esc(rec.predicted_class)}, ${App.fmtDate(rec.created_at)}) will be permanently removed together with its image and heatmaps. This cannot be undone.</p>` });
        if (!ok) return;
        try { await App.api('/api/predictions/' + rec.id, { method: 'DELETE' }); App.toast(`Record #${rec.id} deleted.`, 'ok'); await afterDataChange(); load(); }
        catch (err) { App.toast(err.message, 'err'); }
      }
    });
    const reload = App.debounce(load, 250);
    $('#hSearch').addEventListener('input', reload);
    ['hDisease', 'hFrom', 'hTo'].forEach((id) => $('#' + id).addEventListener('change', load));
    $('#hClear').addEventListener('click', () => { $('#hSearch').value = ''; $('#hDisease').value = ''; $('#hFrom').value = ''; $('#hTo').value = ''; load(); });
    App.pages.history = {
      show() {
        if (!ready) { ready = true; $('#hDisease').insertAdjacentHTML('beforeend', DISPLAY.map((c) => `<option>${c}</option>`).join('')); }
        load();
      },
    };
  })();

  // =================================================================== REPORTS
  (function reports() {
    let list = [];
    const label = (r) => `#${r.id} · ${r.patient_id || 'no patient ID'} · ${r.predicted_class} ${r.confidence.toFixed(1)}% · ${App.fmtDate(r.created_at)}`;
    const sel = () => list.find((r) => r.id === +$('#rpSelect').value);
    function preview() {
      const r = sel(); if (!r) return;
      const st = App.state.settings;
      $('#rpPatient').value = r.patient_id;
      const d = $('#rpDownload'), o = $('#rpOpen');
      d.dataset.dl = r.urls.report + '?download=1'; d.dataset.name = `lung_report_${r.id}.pdf`; d.href = r.urls.report;
      o.href = r.urls.report;
      $('#rpPreview').innerHTML = `<div class="scan-frame scan-small"><img src="${r.urls.original}" alt="Scan"></div>
        <dl class="meta">${V.meta(r)}<dt>Result</dt><dd><span class="pill" style="--cc:${META[r.predicted_class].color}">${esc(r.predicted_class)}</span> ${r.confidence.toFixed(2)}%</dd></dl>
        <p class="note">The PDF will contain: project name${st.report_institution ? ', institution name' : ''}${st.report_include_patient_id ? ', patient ID' : ''}, analysis date, the uploaded CT image, predicted disease and confidence, all five probabilities, the Grad-CAM for the predicted class${st.report_include_all_heatmaps ? ' plus all five class heatmaps' : ''}, model architecture details and a medical disclaimer.</p>`;
    }
    async function render() {
      try { list = (await App.api('/api/predictions?limit=100')).items; } catch (e) { list = []; App.toast(e.message, 'err'); }
      $('#rpEmpty').hidden = !!list.length; $('#rpBody').hidden = !list.length;
      if (!list.length) { V.noAnalysis($('#rpEmpty')); return; }
      const want = App.state.current ? App.state.current.id : list[0].id;
      $('#rpSelect').innerHTML = list.map((r) => `<option value="${r.id}">${esc(label(r))}</option>`).join('');
      $('#rpSelect').value = list.some((r) => r.id === want) ? want : list[0].id;
      preview();
    }
    $('#rpSelect').addEventListener('change', preview);
    $('#rpSave').addEventListener('click', async () => {
      const r = sel(); if (!r) return;
      try {
        const upd = await App.api('/api/predictions/' + r.id, { method: 'PATCH', json: { patient_id: $('#rpPatient').value.trim() } });
        list = list.map((x) => (x.id === upd.id ? upd : x));
        if (App.state.current && App.state.current.id === upd.id) App.setCurrent(upd);
        const idx = $('#rpSelect').selectedIndex; $('#rpSelect').options[idx].textContent = label(upd);
        preview(); App.toast('Patient ID saved.', 'ok'); App.loadRecent();
      } catch (e) { App.toast(e.message, 'err'); }
    });
    App.pages.reports = { show: render };
  })();

  // =================================================================== ABOUT
  (function about() {
    let loaded = false;
    const row = (k, v) => `<tr><th scope="row">${k}</th><td>${v}</td></tr>`;
    const fig = (name, cap) => `<figure><img loading="lazy" src="/api/figures/${name}" alt="${esc(cap)}"><figcaption>${esc(cap)}</figcaption></figure>`;
    function build(card, engine) {
      const C = card.classes || [], m = card.test_metrics || {}, t = card.training || {};
      const cm = card.confusion_matrix || { values: [] };
      const testPatients = C.reduce((n, c) => n + ((card.split_patients[c] || {}).test || 0), 0);
      const totalImages = C.reduce((n, c) => n + (card.class_sources[c] ? card.class_sources[c].images : 0), 0);
      // largest off-diagonal confusion
      let worst = null;
      cm.values.forEach((r, i) => r.forEach((v, j) => { if (i !== j && (!worst || v > worst.v)) worst = { v, t: C[i], p: C[j] }; }));
      const f = (x, d = 3) => (typeof x === 'number' ? x.toFixed(d) : '—');
      return `
      <section class="card"><h2>Project overview</h2>
        <p><b>Multi-Lung Disease Detection</b> is a research prototype that assigns a single 2D lung CT image to one of five classes — ${C.join(', ')} — using an EfficientNet-B0 network, and explains each class score with Grad-CAM heatmaps.</p>
        <div class="alert alert-warn">${icon('alert')}<span>Not a medical device. It has not been clinically validated and must not be used for diagnosis or treatment decisions.</span></div></section>

      <section class="card"><h2>Problem statement</h2>
        <p>Interpreting CT images is time-consuming and needs specialist expertise. This project studies whether a compact convolutional network can give a first-pass, multi-class score together with a visual explanation of what the model responded to, for study and demonstration purposes.</p></section>

      <section class="card"><h2>Proposed system</h2>
        <div class="flow"><span class="s">PNG / JPG upload</span><span class="a">→</span><span class="s">Validation</span><span class="a">→</span><span class="s">CLAHE</span><span class="a">→</span><span class="s">Resize 224×224</span><span class="a">→</span><span class="s">ImageNet normalization</span><span class="a">→</span><span class="s">EfficientNet-B0</span><span class="a">→</span><span class="s">Softmax (5 classes)</span><span class="a">→</span><span class="s">Grad-CAM per class</span><span class="a">→</span><span class="s">SQLite history · PDF report</span></div>
        <p>A Flask backend runs the PyTorch model and stores every result in a local SQLite database; this web interface calls its REST API.</p>
        <h3 style="margin:14px 0 8px">Technologies</h3>
        <div class="chips">${['Python', 'Flask', 'PyTorch', 'timm', 'OpenCV', 'NumPy', 'Pillow', 'SQLite', 'ReportLab', 'HTML / CSS / JavaScript', 'Three.js (illustrative 3D model)'].map((x) => `<span class="chip">${x}</span>`).join('')}</div></section>

      <section class="card"><h2>EfficientNet-B0 architecture</h2>
        <p>${esc(card.architecture || '')}. Input size ${card.input_size || 224} × ${card.input_size || 224} pixels; the classification head has ${C.length} outputs in the order <b>${C.join(', ')}</b>. Grad-CAM uses the <code>conv_head</code> feature maps (7 × 7 for this input).
          ${engine ? `<br>Loaded checkpoint: <b>${esc(engine.checkpoint)}</b> on ${esc(engine.device)}.` : '<br><b>The model is not currently loaded.</b>'}</p>
        <div class="figs">${fig('architecture', 'EfficientNet-B0 pipeline (figure from the project’s training run)')}</div></section>

      <section class="card"><h2>Dataset information</h2>
        <p>Figures below are read from the project’s own split manifest: ${totalImages.toLocaleString()} images in total, split <b>by patient</b> so no patient appears in more than one of train / validation / test.</p>
        <div class="table-wrap"><table class="table"><thead><tr><th>Class</th><th>Source</th><th>Reference standard</th><th>Images</th><th>Patients (train / val / test)</th></tr></thead><tbody>
        ${C.map((c) => { const s = card.class_sources[c] || {}, p = card.split_patients[c] || {}; return `<tr><td>${c}</td><td>${(s.source || []).map(esc).join(', ')}</td><td>${(s.reference_standard || []).map(esc).join(', ')}</td><td>${s.images}</td><td>${p.train} / ${p.validation} / ${p.test}</td></tr>`; }).join('')}
        </tbody></table></div>
        <p class="small">Full source notes are in <code>research/DATASET_SOURCES.md</code>.</p>
        <div class="figs">${fig('dataset', 'Dataset preparation (project figure)')}</div></section>

      <section class="card"><h2>Image preprocessing &amp; CLAHE</h2>
        <p>${esc(t.preprocessing || '')}. CLAHE (contrast-limited adaptive histogram equalization) is applied to the lightness channel to improve local contrast. The same steps run on every uploaded image, identical to the training pipeline.</p>
        <div class="figs">${fig('clahe', 'CLAHE preprocessing example (project figure)')}</div></section>

      <section class="card"><h2>Model training methodology</h2>
        <table class="table"><tbody>
          ${row('Split', esc(t.split))}${row('Optimizer', esc(t.optimizer))}${row('Scheduler', esc(t.scheduler))}${row('Loss', esc(t.loss))}
          ${row('Augmentation', esc(t.augmentation))}${row('Batch size / seed', `${t.batch_size} / ${t.seed}`)}
          ${row('Epochs logged', t.epochs_run)}${row('Lowest validation loss', `${f(t.best_validation_loss, 4)} at epoch ${t.best_epoch_by_validation_loss}`)}
          ${row('Final-epoch accuracy', `train ${(t.final_train_accuracy * 100).toFixed(1)}% · validation ${(t.final_validation_accuracy * 100).toFixed(1)}%`)}
        </tbody></table>
        <div class="figs">${fig('loss', 'Training and validation loss (project figure)')}</div></section>

      <section class="card"><h2>Grad-CAM explainability</h2>
        <p>For each of the five classes, the gradient of that class’s score with respect to the last convolutional feature maps is averaged per channel and used to weight the maps; the positive part is upsampled and colored (blue = low, red = high). The five heatmaps on the dashboard therefore come from five separate backward passes over the same image.</p>
        <p><b>Limitation:</b> a heatmap shows where the model’s score responded for a class. It does not prove disease is present and does not outline a clinically confirmed lesion.</p>
        <div class="figs">${fig('gradcam', 'Grad-CAM example from the training run (project figure)')}</div></section>

      <section class="card"><h2>Evaluation metrics</h2>
        <p>Measured on the project’s held-out test split (${testPatients} patients; results folder <code>${esc(card.results_folder)}</code>).</p>
        <div class="table-wrap"><table class="table"><thead><tr><th>Metric</th><th>Result</th></tr></thead><tbody>
          ${Object.entries(m).map(([k, v]) => row(esc(k), f(v, 4))).join('')}</tbody></table></div>
        <h3 style="margin:14px 0 6px">Per class</h3>
        <div class="table-wrap"><table class="table"><thead><tr><th>Class</th><th>Precision</th><th>Recall</th><th>F1</th><th>Test images</th></tr></thead><tbody>
          ${C.map((c) => { const p = card.per_class[c]; return `<tr><td>${c}</td><td>${f(p.precision)}</td><td>${f(p.recall)}</td><td>${f(p['f1-score'])}</td><td>${p.support}</td></tr>`; }).join('')}</tbody></table></div>
        <h3 style="margin:14px 0 6px">Confusion matrix (rows = true, columns = predicted)</h3>
        <div class="table-wrap"><table class="table cm"><thead><tr><th></th>${C.map((c) => `<th>${c}</th>`).join('')}</tr></thead><tbody>
          ${cm.values.map((r, i) => `<tr><th scope="row">${C[i]}</th>${r.map((v, j) => `<td class="c" style="${i === j ? 'background:rgba(34,197,94,.25)' : v ? 'background:rgba(239,59,54,.18)' : ''}">${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
        <div class="figs">${fig('confusion', 'Confusion matrix (project figure)')}</div></section>

      <section class="card"><h2>Project limitations</h2><ul>
        <li><b>2D only.</b> The model classifies one 2D image at a time. It is not a 3D volume model; DICOM/NIfTI input and Axial/Coronal/Sagittal reconstruction are not implemented.</li>
        <li><b>Not clinically validated.</b> Results come from one project test split (${testPatients} patients) with no external validation.</li>
        <li><b>Source differences between classes.</b> Tuberculosis and Lung Cancer each come from a single dataset with its own image conversion, different from the source of the other three classes. Their near-perfect test scores may partly reflect those source differences and should not be read as clinical accuracy.</li>
        ${worst ? `<li><b>Most confused pair.</b> ${worst.v} test images of true class ${esc(worst.t)} were predicted as ${esc(worst.p)}.</li>` : ''}
        <li><b>Overfitting.</b> Final-epoch training accuracy (${(t.final_train_accuracy * 100).toFixed(1)}%) is well above validation accuracy (${(t.final_validation_accuracy * 100).toFixed(1)}%).</li>
        <li><b>Grad-CAM</b> explains model response, not pathology. With per-class scaling every class shows a hot spot, even one with a very low probability.</li>
        <li><b>Illustrative 3D lung.</b> The 3D model on the dashboard is a generic anatomical illustration, not a reconstruction of the patient’s lungs.</li></ul></section>`;
    }
    App.pages.about = {
      async show() {
        if (loaded) return;
        try {
          const { card, engine } = await App.api('/api/model-info');
          if (!card || !card.classes) throw new Error('Model information file (backend/data/model_card.json) is missing. Run research/build_model_card.py.');
          $('#aboutBody').innerHTML = build(card, engine); loaded = true;
          App.hydrateIcons($('#aboutBody'));
        } catch (e) { V.empty($('#aboutBody'), { ic: 'alert', text: esc(e.message) }); }
      },
    };
  })();

  // =================================================================== SETTINGS
  (function settings() {
    const KEYS = ['theme', 'heatmap_opacity', 'heatmap_scaling', 'default_brightness', 'default_contrast', 'report_institution', 'report_include_all_heatmaps', 'report_include_patient_id'];
    let draft = {};
    const saved = () => App.state.settings;
    const dirty = () => KEYS.some((k) => draft[k] !== saved()[k]);
    function fill() {
      draft = Object.assign({}, saved());
      $$('#setTheme button').forEach((b) => b.setAttribute('aria-checked', b.dataset.themeOpt === draft.theme));
      const sl = (id, out, v) => { $('#' + id).value = v; $('#' + out).textContent = v + '%'; };
      sl('setBright', 'setBrightOut', draft.default_brightness); sl('setContrast', 'setContrastOut', draft.default_contrast); sl('setOp', 'setOpOut', draft.heatmap_opacity);
      $('#setScale').value = draft.heatmap_scaling; $('#setInst').value = draft.report_institution;
      $('#setRepPid').checked = draft.report_include_patient_id; $('#setRepAll').checked = draft.report_include_all_heatmaps;
      flag();
    }
    function flag() { $('#setSave').disabled = !dirty(); }
    function info() {
      const h = App.state.health || {}, e = h.engine || {}, s = App.state.stats || {};
      $('#setCount').textContent = s.total != null ? s.total : '—';
      $('#setInfo').innerHTML = `<dt>Application</dt><dd>Multi-Lung Disease Detection 1.0 (research prototype)</dd>
        <dt>Model</dt><dd>${h.model_loaded ? `${esc(e.name)} · ${esc(e.checkpoint)}` : '<b>not loaded</b>'}</dd>
        <dt>Device</dt><dd>${esc(e.device || '—')}${e.torch && e.torch !== 'n/a' ? ' · PyTorch ' + esc(e.torch) : ''}</dd>
        <dt>Classes</dt><dd>${(h.classes || []).map(esc).join(', ')}</dd>
        <dt>Image formats</dt><dd>${(h.supported_formats || []).join(', ')} (max ${h.max_upload_mb || '—'} MB)</dd>
        <dt>Database</dt><dd>${h.database_ok ? 'SQLite — OK' : '<b>unavailable</b>'}</dd>`;
    }
    $$('#setTheme button').forEach((b) => b.addEventListener('click', () => {
      draft.theme = b.dataset.themeOpt; App.applyTheme(draft.theme);
      $$('#setTheme button').forEach((x) => x.setAttribute('aria-checked', x === b)); flag();
    }));
    const bindRange = (id, out, key) => $('#' + id).addEventListener('input', (e) => { draft[key] = +e.target.value; $('#' + out).textContent = draft[key] + '%'; flag(); });
    bindRange('setBright', 'setBrightOut', 'default_brightness'); bindRange('setContrast', 'setContrastOut', 'default_contrast'); bindRange('setOp', 'setOpOut', 'heatmap_opacity');
    $('#setScale').addEventListener('change', (e) => { draft.heatmap_scaling = e.target.value; flag(); });
    $('#setInst').addEventListener('input', (e) => { draft.report_institution = e.target.value; flag(); });
    $('#setRepPid').addEventListener('change', (e) => { draft.report_include_patient_id = e.target.checked; flag(); });
    $('#setRepAll').addEventListener('change', (e) => { draft.report_include_all_heatmaps = e.target.checked; flag(); });

    $('#setSave').addEventListener('click', async () => {
      const body = {}; KEYS.forEach((k) => { body[k] = draft[k]; });
      body.report_institution = String(body.report_institution).trim();
      try {
        App.state.settings = await App.api('/api/settings', { method: 'PUT', json: body });
        App.applyTheme(App.state.settings.theme); fill(); App.toast('Settings saved.', 'ok'); App.emit('settings', App.state.settings);
      } catch (e) { App.toast(e.message, 'err'); }
    });
    $('#setReset').addEventListener('click', async () => {
      if (!(await App.confirm('Restore default settings?', 'Theme, image display, heatmap and report preferences return to their defaults. Your stored predictions are not affected.', 'Restore'))) return;
      try { App.state.settings = await App.api('/api/settings/reset', { method: 'POST' }); App.applyTheme(App.state.settings.theme); fill(); App.toast('Defaults restored.', 'ok'); App.emit('settings', App.state.settings); }
      catch (e) { App.toast(e.message, 'err'); }
    });
    $('#setClear').addEventListener('click', async () => {
      const n = (App.state.stats || {}).total || 0;
      if (!n) { App.toast('There is no history to clear.'); return; }
      const ok = await App.dialog({ title: 'Clear all history?', danger: true, okText: 'Delete everything',
        html: `<p>This permanently deletes <b>${n}</b> stored prediction${n === 1 ? '' : 's'} with their images and heatmaps from this computer. Reports already downloaded are not affected. This cannot be undone.</p>` });
      if (!ok) return;
      try {
        const r = await App.api('/api/predictions?confirm=yes', { method: 'DELETE' });
        await afterDataChange(); info(); App.toast(`History cleared (${r.deleted} record${r.deleted === 1 ? '' : 's'} deleted).`, 'ok');
      } catch (e) { App.toast(e.message, 'err'); }
    });
    App.pages.settings = {
      async show() { await App.refreshStats(); fill(); info(); },
      hide() { if (draft.theme !== saved().theme) App.applyTheme(saved().theme); },   // discard unsaved theme preview
    };
  })();
})();
