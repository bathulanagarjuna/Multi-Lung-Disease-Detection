/* Boot sequence */
(function () {
  'use strict';
  const { $ } = App;
  const FALLBACK = { theme: 'midnight', heatmap_opacity: 45, heatmap_scaling: 'per_class', default_brightness: 100, default_contrast: 100,
    report_institution: '', report_include_all_heatmaps: true, report_include_patient_id: true };

  function banner(h) {
    const b = $('#healthBanner');
    if (!h) { b.className = 'banner'; b.textContent = 'Cannot reach the backend server. Start the application with start_project.bat and refresh this page.'; b.hidden = false; return; }
    if (!h.model_loaded) {
      b.className = 'banner';
      b.textContent = 'AI model not loaded — analysis is disabled. ' + (h.model_error || '').split('\n')[0];
      b.hidden = false;
    } else if (h.engine && h.engine.stub) {
      b.className = 'banner';
      b.textContent = 'TEST STUB ENGINE — results on screen are NOT predictions from the trained model.';
      b.hidden = false;
    } else b.hidden = true;
  }
  async function health() {
    try { App.state.health = await App.api('/api/health'); banner(App.state.health); }
    catch (e) { App.state.health = null; banner(null); }
    App.emit('health', App.state.health);
  }

  async function boot() {
    App.hydrateIcons();
    $('#brandLogo').innerHTML = App.lungsArt();
    $('#sideLungs').innerHTML = App.lungsArt();
    await health();
    try { await App.loadSettings(); }
    catch (e) { App.state.settings = Object.assign({}, FALLBACK); if (App.state.health) App.toast('Could not load settings: ' + e.message, 'err'); }
    if (App.state.health) {
      await App.refreshStats();
      try { const recent = await App.loadRecent(); App.state.current = recent[0] || null; }
      catch (e) { App.toast('Could not load history: ' + e.message, 'err'); }
    }
    App.startRouter();
    setInterval(health, 20000);
  }
  boot();
})();
