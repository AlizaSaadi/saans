// Street-level model on the map page: the 100 m street map, the satellite's own view (for the
// "Sharpen" blend), every school as a dot, school search, and the school card.
// Data: data/model/*, written by scripts/web_export.py.

const DATA = new URL('../data/model/', import.meta.url).href;
const OPACITY = 0.88;
const SHARPEN_MS = 2600;

const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : '');
const norm = (s) => s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();

export function createModel({ $, $$, esc, getMap, getPadding, reduced }) {
  const st = { meta: null, schools: [], blend: 1, sureOnly: false, showSchools: true, visible: false,
    sharpened: false, anim: null, results: [], active: -1, picked: null, tip: null };

  /* ── Data ── */

  async function load() {
    try {
      const [meta, data] = await Promise.all([
        fetch(DATA + 'model.json').then((r) => r.json()),
        fetch(DATA + 'schools.json').then((r) => r.json()),
      ]);
      st.meta = meta;
      st.schools = data.rows.map((row, i) => {
        const s = Object.fromEntries(data.fields.map((f, j) => [f, row[j]]));
        s.i = i;
        s.key = norm(s.name);
        return s;
      });
      renderStatic();
      attach();
      return true;
    } catch (e) {
      console.warn('model data not loaded', e);
      $('#modelBox').classList.add('is-missing');
      return false;
    }
  }

  const geojson = () => ({
    type: 'FeatureCollection',
    features: st.schools.map((s) => ({
      type: 'Feature', id: s.i,
      geometry: { type: 'Point', coordinates: [s.lon, s.lat] },
      properties: { i: s.i, tier: s.tier, sure: s.sure },
    })),
  });

  /* ── Map layers (re-added whenever the base style loads) ── */

  // styleLoaded: called from the map's 'style.load' event. (map.isStyleLoaded() stays false while
  // basemap tiles are still arriving, so it can't be used here.)
  function attach(styleLoaded = false) {
    if (styleLoaded) st.styleReady = true;
    const map = getMap();
    if (!map || !st.meta || !st.styleReady || map.getSource('model-street')) return;
    const before = map.getLayer('saans-buildings') ? 'saans-buildings' : undefined;
    for (const [id, file, resampling] of [['model-satellite', st.meta.satellite, 'nearest'], ['model-street', st.meta.street, 'linear']]) {
      map.addSource(id, { type: 'image', url: DATA + file, coordinates: st.meta.corners });
      map.addLayer({ id, type: 'raster', source: id, layout: { visibility: 'none' },
        paint: { 'raster-opacity': 0, 'raster-resampling': resampling, 'raster-fade-duration': 0 } }, before);
    }
    const tierColour = ['match', ['get', 'tier'], ...st.meta.tiers.flatMap((t, k) => [k, t.colour]), '#877c6a'];
    map.addSource('model-schools', { type: 'geojson', data: geojson() });
    map.addLayer({
      id: 'model-schools', type: 'circle', source: 'model-schools', layout: { visibility: 'none' },
      paint: {
        'circle-color': tierColour,
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 2.4, 13, 4.5, 16, 8],
        'circle-stroke-color': '#0b0a09',
        'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 10, 1, 14, 2],
      },
    });
    map.addSource('model-focus', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    // Picked school: a light ring inside a dark one, so it shows on both ends of the colour scale.
    for (const [id, r, colour, w] of [['model-focus', 15, '#0b0a09', 5], ['model-focus-inner', 15, '#efe6d6', 2]]) {
      map.addLayer({
        id, type: 'circle', source: 'model-focus', layout: { visibility: 'none' },
        paint: { 'circle-radius': r, 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-color': colour, 'circle-stroke-width': w },
      });
    }
    if (!st.bound) bindMap(map);
    apply();
  }

  function bindMap(map) {
    st.bound = true;
    map.on('click', 'model-schools', (e) => {
      const f = e.features?.[0];
      if (f) pick(f.properties.i, { fly: false });
    });
    const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;
    map.on('mouseenter', 'model-schools', () => { map.getCanvas().style.cursor = 'pointer'; });
    map.on('mouseleave', 'model-schools', () => { map.getCanvas().style.cursor = ''; st.tip?.remove(); });
    if (fine) map.on('mousemove', 'model-schools', (e) => {
      const s = st.schools[e.features?.[0]?.properties.i];
      if (!s) return;
      st.tip = st.tip || new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, className: 'school-tip', maxWidth: '260px' });
      st.tip.setLngLat([s.lon, s.lat])
        .setHTML(`<b>${esc(s.name)}</b><span><i style="--c:${st.meta.tiers[s.tier].colour}"></i>${s.no2} · ${esc(st.meta.tiers[s.tier].name)}</span>`)
        .addTo(map);
    });
  }

  // Push the current settings (page, blend, school filters, selection) onto the map.
  function apply() {
    const map = getMap();
    if (!map || !map.getLayer('model-street')) return;
    const vis = (on) => (on ? 'visible' : 'none');
    map.setLayoutProperty('model-street', 'visibility', vis(st.visible));
    map.setLayoutProperty('model-satellite', 'visibility', vis(st.visible));
    map.setPaintProperty('model-street', 'raster-opacity', OPACITY * st.blend);
    map.setPaintProperty('model-satellite', 'raster-opacity', OPACITY * (1 - st.blend));
    map.setLayoutProperty('model-schools', 'visibility', vis(st.visible && st.showSchools));
    map.setFilter('model-schools', st.sureOnly ? ['!=', ['get', 'sure'], 0] : null);
    map.setLayoutProperty('model-focus', 'visibility', vis(st.visible && st.picked != null));
    map.setLayoutProperty('model-focus-inner', 'visibility', vis(st.visible && st.picked != null));
    // The orange road glow is decoration; over the data it would look like a reading.
    if (map.getLayer('saans-glow')) map.setLayoutProperty('saans-glow', 'visibility', vis(!st.visible));
  }

  /* ── Panel ── */

  function renderStatic() {
    const m = st.meta;
    const span = m.scale.max - m.scale.min;
    $('#modelBar').style.background = `linear-gradient(90deg, ${m.scale.colours.join(', ')})`;
    const typ = $('#modelTypical');
    typ.style.left = `${(((m.typical_school - m.scale.min) / span) * 100).toFixed(1)}%`;
    typ.title = `Typical school: ${Math.round(m.typical_school)}`;
    $('#schoolTotal').textContent = m.schools.toLocaleString('en-GB');
    renderTiers();
  }

  function renderTiers() {
    const m = st.meta;
    $('#tierList').innerHTML = [...m.tiers].reverse().map((t) =>
      `<li><i style="--c:${t.colour}"></i><span>${esc(t.name)}</span><b>${(st.sureOnly ? t.sure : t.schools).toLocaleString('en-GB')}</b></li>`).join('');
    $('#tierWhat').textContent = st.sureOnly ? 'clear-cut schools only' : 'all schools';
  }

  function setBlend(k, { fromUser = false } = {}) {
    if (fromUser && st.anim) { cancelAnimationFrame(st.anim); st.anim = null; }
    st.blend = Math.max(0, Math.min(1, k));
    const pct = Math.round(st.blend * 100);
    $('#blend').value = pct;
    $('#blend').style.setProperty('--k', `${(st.blend * 100).toFixed(1)}%`);
    $('#blend').setAttribute('aria-valuetext', pct === 100 ? 'Street map, 100 m' : pct === 0 ? "Satellite's view, 1 km"
      : `${pct}% street map, ${100 - pct}% satellite`);
    apply();
  }

  // First visit to the map page: start from the satellite's view and sharpen to the street map.
  function sharpen() {
    if (st.sharpened || !st.meta) return;
    st.sharpened = true;
    if (reduced) { setBlend(1); return; }
    setBlend(0);
    const t0 = performance.now();
    const step = (t) => {
      const k = Math.min(1, (t - t0) / SHARPEN_MS);
      setBlend(k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2);
      st.anim = k < 1 ? requestAnimationFrame(step) : null;
    };
    st.anim = requestAnimationFrame(step);
  }

  function setVisible(on) {
    st.visible = on;
    if (!on) st.tip?.remove();
    apply();
  }

  /* ── Search ── */

  function search(q) {
    const words = norm(q).split(' ').filter(Boolean);
    if (!words.length) return [];
    const hits = st.schools.filter((s) => words.every((w) => s.key.includes(w)));
    const first = words[0];
    hits.sort((a, b) => (b.key.startsWith(first) - a.key.startsWith(first)) || a.key.localeCompare(b.key));
    return hits.slice(0, 8);
  }

  function showResults(list) {
    const ul = $('#schoolResults');
    const input = $('#schoolSearch');
    st.results = list;
    st.active = list.length ? 0 : -1;
    if (!input.value.trim()) { ul.hidden = true; input.setAttribute('aria-expanded', 'false'); return; }
    ul.innerHTML = list.length
      ? list.map((s, k) => `<li role="option" id="sr-${k}" data-i="${s.i}" aria-selected="${k === 0}">
          <i style="--c:${st.meta.tiers[s.tier].colour}"></i><span>${esc(s.name)}</span><small>${esc(s.sector)}</small></li>`).join('')
      : '<li class="is-empty" aria-disabled="true">No school with that name</li>';
    ul.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    input.setAttribute('aria-activedescendant', list.length ? 'sr-0' : '');
  }

  function moveActive(d) {
    if (!st.results.length) return;
    st.active = (st.active + d + st.results.length) % st.results.length;
    $$('#schoolResults li').forEach((li, k) => li.setAttribute('aria-selected', String(k === st.active)));
    $('#schoolSearch').setAttribute('aria-activedescendant', `sr-${st.active}`);
    $(`#sr-${st.active}`)?.scrollIntoView({ block: 'nearest' });
  }

  function closeResults() {
    $('#schoolResults').hidden = true;
    $('#schoolSearch').setAttribute('aria-expanded', 'false');
  }

  /* ── School card ── */

  function pick(i, { fly = true } = {}) {
    const s = st.schools[i];
    if (!s) return;
    st.picked = i;
    closeResults();
    $('#schoolSearch').value = s.name;
    const t = st.meta.tiers[s.tier];
    const sure = s.sure > 0 ? 'clearly above the typical school' : s.sure < 0 ? 'clearly below the typical school'
      : 'too close to typical to call';
    const road = s.major_road_m === 0 ? 'in the same 100 m square'
      : s.major_road_m >= 1000 ? `about ${(s.major_road_m / 1000).toFixed(1)} km` : `about ${s.major_road_m} m`;
    const who = [s.sector, s.type === 'school' ? '' : cap(s.type), { girl: 'Girls', boy: 'Boys' }[s.gender] || ''].filter(Boolean).join(' · ');
    $('#schoolCard').innerHTML = `
      <header><h3>${esc(s.name)}</h3><button type="button" class="sc-close" aria-label="Close school card">×</button></header>
      <p class="sc-meta">${esc(who)}</p>
      <p class="sc-value"><b>${s.no2}</b><span>winter street NO₂<br>range ${s.low}–${s.high} µmol/m²</span></p>
      <p class="sc-tier"><i style="--c:${t.colour}"></i><b>${esc(t.name)}</b> · ${sure}</p>
      <dl class="sc-grid">
        <div><dt>vs typical school</dt><dd>${s.vs_typical.toFixed(2)}×</dd></div>
        <div><dt>Higher than</dt><dd>${Math.min(99, Math.floor(s.percentile))}% of schools</dd></div>
        <div><dt>Satellite alone</dt><dd>${s.satellite}</dd></div>
        <div><dt>Major road</dt><dd>${road}</dd></div>
      </dl>
      ${s.position === 'approximate' ? '<p class="sc-note">This school\'s position is approximate, so its value is less certain.</p>' : ''}`;
    $('#schoolCard').hidden = false;
    $('#schoolCard').scrollIntoView({ block: 'nearest', behavior: reduced ? 'auto' : 'smooth' });
    $('.sc-close', $('#schoolCard')).addEventListener('click', unpick);
    const map = getMap();
    map?.getSource('model-focus')?.setData({ type: 'Feature', geometry: { type: 'Point', coordinates: [s.lon, s.lat] }, properties: {} });
    apply();
    if (fly && map) map.easeTo({ center: [s.lon, s.lat], zoom: 14.4, pitch: 48, duration: reduced ? 0 : 1800, padding: getPadding() });
  }

  function unpick() {
    st.picked = null;
    $('#schoolCard').hidden = true;
    $('#schoolSearch').value = '';
    apply();
  }

  /* ── Controls ── */

  $('#blend').addEventListener('input', (e) => setBlend(Number(e.target.value) / 100, { fromUser: true }));
  $('#showSchools').addEventListener('change', (e) => { st.showSchools = e.target.checked; apply(); });
  $('#sureOnly').addEventListener('change', (e) => { st.sureOnly = e.target.checked; renderTiers(); apply(); });
  const input = $('#schoolSearch');
  input.addEventListener('input', () => showResults(search(input.value)));
  input.addEventListener('focus', () => input.value && st.picked == null && showResults(search(input.value)));
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); moveActive(1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); moveActive(-1); }
    else if (e.key === 'Enter' && st.active >= 0 && st.results[st.active]) { e.preventDefault(); pick(st.results[st.active].i); }
    else if (e.key === 'Escape') closeResults();
  });
  $('#schoolResults').addEventListener('pointerdown', (e) => {
    const li = e.target.closest('li[data-i]');
    if (li) { e.preventDefault(); pick(Number(li.dataset.i)); }
  });
  input.addEventListener('blur', () => setTimeout(closeResults, 120));

  return { load, attach, setVisible, sharpen, pick, find: (q) => search(q), state: st };
}
