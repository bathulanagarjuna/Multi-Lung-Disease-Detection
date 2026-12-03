/* Shared renderers used by several pages. All values come from the real analysis record. */
(function () {
  'use strict';
  const { $, $$, esc, icon, META, DISPLAY } = App;
  const V = (App.views = {});

  V.empty = (el, { ic = 'image', text, cta }) => {
    el.innerHTML = `<div class="empty">${icon(ic)}<p>${text}</p>${cta ? `<a class="btn primary" href="${cta.href}">${esc(cta.label)}</a>` : ''}</div>`;
  };
  V.noAnalysis = (el) => V.empty(el, { ic: 'lungs', text: 'No CT scan has been analyzed yet.', cta: { href: '#new-scan', label: 'Analyze a CT scan' } });

  const sorted = (rec) => Object.entries(rec.probabilities).sort((a, b) => b[1] - a[1]);

  // ---- scan image -----------------------------------------------------------
  V.scan = (el, rec) => {
    if (!rec) { V.empty(el, { ic: 'image', text: 'No scan loaded' }); return; }
    el.innerHTML = `<img src="${rec.urls.original}" alt="Uploaded CT scan ${esc(rec.filename)}">`;
  };
  V.meta = (rec) => `
    <dt>Record</dt><dd>#${rec.id}</dd>
    <dt>File</dt><dd>${esc(rec.filename)}</dd>
    <dt>Patient ID</dt><dd>${esc(rec.patient_id) || '<span class="small">not entered</span>'}</dd>
    <dt>Image</dt><dd>${rec.width} × ${rec.height} px · 2D image</dd>
    <dt>Analyzed</dt><dd>${App.fmtDate(rec.created_at)}</dd>
    <dt>Model</dt><dd>${esc(rec.model_name)} <span class="small">(${esc(rec.model_file)})</span></dd>`;

  // ---- prediction banner + bars ----------------------------------------------
  V.bars = (rec) => `<div class="bars">${DISPLAY.map((c) => `
      <div class="bar-row"><span>${c}</span>
        <div class="bar-track" role="progressbar" aria-valuenow="${rec.probabilities[c]}" aria-valuemin="0" aria-valuemax="100" aria-label="${c} probability"><div class="bar-fill" style="background:${META[c].color}" data-w="${rec.probabilities[c]}"></div></div>
        <span class="pct">${rec.probabilities[c].toFixed(1)}%</span></div>`).join('')}</div>`;

  V.animateBars = (root) => requestAnimationFrame(() => requestAnimationFrame(() =>
    $$('.bar-fill', root).forEach((b) => { b.style.width = b.dataset.w + '%'; })));

  V.prediction = (el, rec) => {
    if (!rec) { V.noAnalysis(el); return; }
    const c = META[rec.predicted_class].color;
    el.innerHTML = `
      <div class="pred-banner" style="background:linear-gradient(180deg,color-mix(in srgb,${c} 60%,#000),${c})">
        <div class="pred-left">${icon(rec.is_abnormal ? 'alert' : 'check-circle')}<div><div class="lbl">Predicted Disease:</div><div class="val">${esc(rec.predicted_class)}</div></div></div>
        <div class="div"></div>
        <div class="conf"><div class="lbl">Confidence:</div><div class="val">${rec.confidence.toFixed(1)}%</div></div>
      </div>
      ${V.bars(rec)}
      <p class="ts">Analyzed ${App.fmtDate(rec.created_at)} · highest softmax score of the five classes</p>`;
    V.animateBars(el);
  };

  // ---- summary ----------------------------------------------------------------
  V.summary = (el, rec) => {
    if (!rec) { el.innerHTML = '<p class="summary-text small">Results will appear here after an analysis.</p>'; return; }
    el.innerHTML = `
      <p class="summary-text">The model gave its highest probability (<b>${rec.confidence.toFixed(1)}%</b>) to <b>${esc(rec.predicted_class)}</b>.
        This is an automated research output, not a diagnosis. Please consult a qualified medical professional for further examination.</p>
      ${icon('stethoscope', 'summary-ic')}
      <button class="btn primary" style="width:100%" data-dl="${rec.urls.report}?download=1" data-name="lung_report_${rec.id}.pdf">${icon('download')}Download Report</button>`;
  };

  // ---- insights ---------------------------------------------------------------
  V.insights = (el, rec) => {
    if (!rec) { V.noAnalysis(el); return; }
    const s = sorted(rec), [top, second] = [s[0], s[1]], margin = top[1] - second[1];
    const others = s.slice(1).map(([n, v]) => `${esc(n)} ${v.toFixed(1)}%`).join(', ');
    const items = [
      ['', `Predicted class: <b>${esc(top[0])}</b> (${top[1].toFixed(2)}%).`],
      ['', `Other class probabilities: ${others}.`],
      [margin < 15 ? 'warn' : '', margin < 15
        ? `The top two scores are only ${margin.toFixed(1)} percentage points apart — the model is not clearly separating them.`
        : `The top class leads the runner-up (${esc(second[0])}) by ${margin.toFixed(1)} percentage points.`],
      ['', `Analysis status: completed ${App.fmtDate(rec.created_at)}.`],
      ['', 'Recommend consultation with a qualified medical professional.'],
    ];
    el.innerHTML = `<ul class="insights">${items.map(([k, t]) => `<li class="${k}">${icon(k === 'warn' ? 'alert' : 'check-circle')}<span>${t}</span></li>`).join('')}</ul>
      <div class="insight-note">${icon('info')}<span>This is an AI-generated research result and not a final medical diagnosis.</span></div>`;
  };

  // ---- doughnut chart -----------------------------------------------------------
  V.donut = (el, rec) => {
    if (!rec) { V.noAnalysis(el); return; }
    const R = 70, C = 2 * Math.PI * R;
    let off = 0;
    const segs = DISPLAY.map((c) => { const len = (rec.probabilities[c] / 100) * C; const s = { c, len, off }; off += len; return s; });
    el.innerHTML = `<div class="donut-wrap">
      <div class="donut"><svg viewBox="0 0 200 200" role="img" aria-label="Disease probability doughnut chart">
        ${segs.map((s) => `<circle cx="100" cy="100" r="${R}" stroke="${META[s.c].color}" stroke-dasharray="0 ${C}" stroke-dashoffset="${-s.off}" data-len="${s.len}" data-c="${esc(s.c)}"><title>${esc(s.c)}: ${rec.probabilities[s.c].toFixed(2)}%</title></circle>`).join('')}
        </svg><div class="donut-c"><b>${rec.confidence.toFixed(1)}%</b><span>${esc(rec.predicted_class)}</span></div></div>
      <div class="legend">${DISPLAY.map((c) => `<div data-c="${esc(c)}"><i style="background:${META[c].color}"></i><span>${c}</span><b>${rec.probabilities[c].toFixed(2)}%</b></div>`).join('')}</div></div>
      <p class="note">Values are the model's softmax outputs for this image. Hover a segment or legend row.</p>`;
    requestAnimationFrame(() => requestAnimationFrame(() =>
      $$('circle', el).forEach((ci) => { const l = +ci.dataset.len; ci.setAttribute('stroke-dasharray', `${Math.max(l - 0.6, 0)} ${C - Math.max(l - 0.6, 0)}`); })));
    const center = $('.donut-c', el);
    const focus = (cls) => {
      $$('circle', el).forEach((ci) => { ci.classList.toggle('hot', !!cls && ci.dataset.c === cls); ci.classList.toggle('dim', !!cls && ci.dataset.c !== cls); });
      $$('.legend div', el).forEach((d) => d.classList.toggle('hot', d.dataset.c === cls));
      const name = cls || rec.predicted_class, v = cls ? rec.probabilities[cls] : rec.confidence;
      center.innerHTML = `<b>${v.toFixed(1)}%</b><span>${esc(name)}</span>`;
    };
    $$('circle, .legend div', el).forEach((n) => {
      n.addEventListener('mouseenter', () => focus(n.dataset.c));
      n.addEventListener('mouseleave', () => focus(null));
    });
  };

  // ---- Grad-CAM cards (dashboard) ---------------------------------------------------
  V.camCards = (el, rec) => {
    if (!rec) { V.noAnalysis(el); return; }
    const op = (App.state.settings.heatmap_opacity) / 100;
    el.innerHTML = DISPLAY.map((c) => `
      <div class="cam-card ${c === rec.predicted_class ? 'top' : ''}" style="--cc:${META[c].color}" data-c="${esc(c)}">
        <div class="cam-head">${icon('lungs')}${c}</div>
        <div class="cam-view" data-mode="overlay" style="--op:${op}">
          <img class="base" src="${rec.urls.original}" alt="Original CT">
          <img class="heat" src="${App.camUrl(rec, c, 'heatmap')}" alt="Grad-CAM heatmap for ${c}">
        </div>
        <div class="cam-modes" role="group" aria-label="${c} view mode">
          <button type="button" data-m="original">Original</button><button type="button" data-m="heatmap">Heatmap</button><button type="button" data-m="overlay" class="on">Overlay</button>
        </div>
        <div class="cam-conf">Confidence: ${rec.probabilities[c].toFixed(1)}%</div>
        <div class="cam-act">
          <button class="btn ghost" type="button" data-big>View larger</button>
          <button class="icon-btn" type="button" title="Download ${c} heatmap" aria-label="Download ${c} heatmap" data-dl="${App.camUrl(rec, c, 'heatmap', null, true)}" data-name="gradcam_${rec.id}_${META[c].slug}_heatmap.png">${icon('download')}</button>
        </div>
      </div>`).join('');
    $$('.cam-card', el).forEach((card) => {
      const view = $('.cam-view', card), cls = card.dataset.c;
      $$('.cam-modes button', card).forEach((b) => b.addEventListener('click', () => {
        view.dataset.mode = b.dataset.m;
        $$('.cam-modes button', card).forEach((x) => x.classList.toggle('on', x === b));
      }));
      $('[data-big]', card).addEventListener('click', () => V.camLightbox(rec, cls));
    });
  };

  V.camLightbox = (rec, cls) => {
    const op = App.state.settings.heatmap_opacity;
    App.lightbox(`<h3 style="color:${META[cls].color}">${esc(cls)} — Grad-CAM (${rec.probabilities[cls].toFixed(2)}%)</h3>
      <div class="gc-stage" style="--cc:${META[cls].color}">
        <figure><div class="cam-view" data-mode="original"><img class="base" src="${rec.urls.original}" alt="Original"><img class="heat" src="${App.camUrl(rec, cls, 'heatmap')}" alt=""></div><figcaption>Original</figcaption></figure>
        <figure><div class="cam-view" data-mode="overlay" style="--op:${op / 100}"><img class="base" src="${rec.urls.original}" alt="Original"><img class="heat" src="${App.camUrl(rec, cls, 'heatmap')}" alt="Heatmap overlay"></div><figcaption>Grad-CAM overlay (${op}% opacity)</figcaption></figure></div>
      <div class="btn-row wide"><button class="btn ghost" data-dl="${App.camUrl(rec, cls, 'heatmap', null, true)}" data-name="gradcam_${rec.id}_${META[cls].slug}_heatmap.png">${icon('download')}Download heatmap</button>
        <button class="btn primary" data-dl="${App.camUrl(rec, cls, 'overlay', null, true)}" data-name="gradcam_${rec.id}_${META[cls].slug}_overlay.jpg">${icon('download')}Download overlay</button></div>
      <p class="note">Model attention for this class — not a confirmed lesion location and not proof of disease.</p>`);
  };

  // ---- safe downloads: never save an error message as a "file" ---------------------------
  V.download = async (url, fallbackName, btn) => {
    if (btn) btn.disabled = true;
    try {
      const res = await fetch(url);
      if (!res.ok) { let m = `Download failed (${res.status}).`; try { m = (await res.json()).error || m; } catch (e) { /* */ } throw new Error(m); }
      const blob = await res.blob();
      const m = /filename="?([^";]+)"?/.exec(res.headers.get('Content-Disposition') || '');
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = (m && m[1]) || fallbackName || 'download';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    } catch (e) { App.toast(e.message, 'err'); }
    finally { if (btn) btn.disabled = false; }
  };
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-dl]');
    if (b) { e.preventDefault(); V.download(b.dataset.dl, b.dataset.name, b.tagName === 'BUTTON' ? b : null); }
  });
})();
