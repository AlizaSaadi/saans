// Street-level model on the map page: the 100 m street map, the satellite's own view (for the
// "Sharpen" blend), every school as a dot, school search, and the school card.
// Data: data/model/*, written by scripts/web_export.py.

const DATA = new URL('../data/model/', import.meta.url).href;
const OPACITY = 0.88;
const SHARPEN_MS = 2600;
// Basemap labels shown over the street map on the map page (hidden elsewhere, as before).
const LABELS = ['place_town', 'place_city_r5', 'place_city_r6', 'place_villages', 'place_suburbs', 'place_hamlet',
  'roadname_major', 'roadname_pri', 'roadname_sec', 'roadname_minor', 'poi_park', 'poi_stadium', 'waterway_label'];
// Street-level context drawn on top of the street map, so zooming in shows streets and buildings.
const DETAIL = ['saans-streets-case', 'saans-streets', 'saans-bld-fill', 'saans-bld-line'];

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
    // The glow goes first, so it sits under both pictures: zoomed out, the map fades into the dark
    // base map instead of stopping at a hard edge. Past the edge it's decoration, not data.
    const halo = st.meta.halo;
    const pics = [['model-satellite', st.meta.satellite, 'nearest', st.meta.corners], ['model-street', st.meta.street, 'linear', st.meta.corners]];
    if (halo) pics.unshift(['model-halo', halo.file, 'linear', halo.corners]);
    for (const [id, file, resampling, coordinates] of pics) {
      map.addSource(id, { type: 'image', url: DATA + file, coordinates });
      map.addLayer({ id, type: 'raster', source: id, layout: { visibility: 'none' },
        paint: { 'raster-opacity': 0, 'raster-resampling': resampling, 'raster-fade-duration': 0 } }, before);
    }
    addDetail(map, before);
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
    // Labels sit under the street map in the base style; lift them above it, but below the schools.
    for (const id of LABELS) {
      if (!map.getLayer(id)) continue;
      try {
        map.moveLayer(id, 'model-schools');
        map.setPaintProperty(id, 'text-color', id.startsWith('road') ? '#d8ccb6' : '#efe6d6');
        map.setPaintProperty(id, 'text-halo-color', 'rgba(11, 10, 9, 0.92)');
        map.setPaintProperty(id, 'text-halo-width', 1.6);
        // English names where the map has them (the map's fonts can't draw Urdu script).
        map.setLayoutProperty(id, 'text-field', ['coalesce', ['get', 'name:en'], ['get', 'name']]);
        if (id.startsWith('road')) map.setLayoutProperty(id, 'text-size', 11);
        // Village and neighbourhood names only once zoomed in; city-wide they'd bury the map.
        const from = { place_villages: 12.5, place_hamlet: 14, place_suburbs: 12 }[id];
        if (from) map.setLayerZoomRange(id, from, 24);
      } catch { /* a label layer without one of these properties */ }
    }
    if (!st.bound) bindMap(map);
    apply();
  }

  // Streets and building outlines from the basemap's own data, as thin light lines over the street
  // map. The base style only draws small streets from zoom 15, and under the street map.
  function addDetail(map, before) {
    const road = map.getStyle().layers.find((l) => l['source-layer'] === 'roads' || l['source-layer'] === 'transportation');
    const bld = map.getStyle().layers.find((l) => l['source-layer'] === 'buildings' || l['source-layer'] === 'building');
    if (!road) return;
    const kind = ['coalesce', ['get', 'kind'], ['get', 'class'], ''];
    const big = ['highway', 'motorway', 'trunk'], mid = ['major_road', 'primary', 'secondary'];
    const width = (add) => ['interpolate', ['exponential', 1.6], ['zoom'],
      10, ['match', kind, big, 1.1 + add, mid, 0.7 + add, 0.2 + add / 2],
      13, ['match', kind, big, 2 + add, mid, 1.4 + add, 0.5 + add],
      16, ['match', kind, big, 5 + add, mid, 3.6 + add, 1.8 + add]];
    const common = {
      type: 'line', source: road.source, 'source-layer': road['source-layer'], minzoom: 10,
      layout: { visibility: 'none', 'line-cap': 'round', 'line-join': 'round' },
      filter: ['!', ['in', kind, ['literal', ['rail', 'aeroway', 'ferry', 'path', 'transit']]]],
    };
    // A light line inside a thin dark edge reads over both ends of the colour scale.
    map.addLayer({
      ...common, id: 'saans-streets-case',
      paint: {
        'line-color': '#0b0a09', 'line-width': width(1.6),
        'line-opacity': ['interpolate', ['linear'], ['zoom'], 11, 0, 13, 0.28, 15, 0.42],
      },
    }, before);
    map.addLayer({
      ...common, id: 'saans-streets',
      paint: {
        'line-color': '#efe6d6', 'line-width': width(0),
        'line-opacity': ['interpolate', ['linear'], ['zoom'],
          10, ['match', kind, [...big, ...mid], 0.22, 0],
          12.5, ['match', kind, [...big, ...mid], 0.34, 0.14],
          15, 0.55],
      },
    }, before);
    if (!bld) return;
    map.addLayer({
      id: 'saans-bld-fill', type: 'fill', source: bld.source, 'source-layer': bld['source-layer'], minzoom: 13,
      layout: { visibility: 'none' },
      paint: { 'fill-color': '#0b0a09', 'fill-opacity': ['interpolate', ['linear'], ['zoom'], 13, 0, 15, 0.38] },
    }, before);
    map.addLayer({
      id: 'saans-bld-line', type: 'line', source: bld.source, 'source-layer': bld['source-layer'], minzoom: 13,
      layout: { visibility: 'none' },
      paint: { 'line-color': '#efe6d6', 'line-width': 0.6, 'line-opacity': ['interpolate', ['linear'], ['zoom'], 13, 0, 15, 0.4] },
    }, before);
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
    // Fade the colours a little as you zoom in, so the streets and buildings on top stay readable.
    const fade = (k) => ['interpolate', ['linear'], ['zoom'], 12, OPACITY * k, 15, 0.72 * k, 17, 0.62 * k];
    map.setPaintProperty('model-street', 'raster-opacity', fade(st.blend));
    map.setPaintProperty('model-satellite', 'raster-opacity', fade(1 - st.blend));
    if (map.getLayer('model-halo')) {
      // Only for the zoomed-out view; gone before street level, where the edge is off screen anyway.
      map.setLayoutProperty('model-halo', 'visibility', vis(st.visible));
      map.setPaintProperty('model-halo', 'raster-opacity', ['interpolate', ['linear'], ['zoom'], 11.5, 1, 13.5, 0]);
    }
    for (const id of [...DETAIL, ...LABELS]) if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', vis(st.visible));
    // 3D buildings are for the other pages; on the map page they'd hide the data, so flat outlines instead.
    if (map.getLayer('saans-buildings')) map.setLayoutProperty('saans-buildings', 'visibility', vis(!st.visible));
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
    $$('[data-schools]').forEach((el) => { el.textContent = m.schools.toLocaleString('en-GB'); });
    // Schools in the same 100 m square share a value, so a tie at a cut-off stays in one group,
    // and the "10%" groups can come out a little bigger. Say so when it happens.
    const share = (t) => (t.schools / m.schools) * 100;
    const off = [m.tiers[0], m.tiers[m.tiers.length - 1]].filter((t) => Math.abs(share(t) - 10) >= 0.5);
    $('#tierTies').textContent = off.length
      ? ` Schools in the same 100 m square share a value, so ties at the cut-off put ${off.map((t) => `${share(t).toFixed(1)}% of schools in "${t.name}"`).join(' and ')}.`
      : '';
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
      <p class="sc-value"><b>${s.no2}</b><span>winter street NO₂, Nov–Feb<br>range ${s.low}–${s.high} µmol/m²</span></p>
      <p class="sc-tier"><i style="--c:${t.colour}"></i><b>${esc(t.name)}</b> · ${sure}</p>
      <dl class="sc-grid">
        <div><dt>vs typical school</dt><dd>${s.vs_typical.toFixed(2)}×</dd></div>
        <div><dt>Higher than</dt><dd>${Math.min(99, Math.floor(s.percentile))}% of schools</dd></div>
        <div><dt>Satellite alone</dt><dd>${s.satellite}</dd></div>
        <div><dt>Major road</dt><dd>${road}</dd></div>
      </dl>
      <figure class="sc-chart" id="scChart"><p class="sc-note">Loading monthly values…</p></figure>
      ${s.position === 'approximate' ? '<p class="sc-note">This school\'s position is approximate, so its value is less certain.</p>' : ''}`;
    $('#schoolCard').hidden = false;
    renderChart(s);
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

  /* ── Month-by-month chart in the school card ── */

  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const monthName = (ym, long = false) => {
    const [y, m] = ym.split('-').map(Number);
    return long ? `${MONTHS[m - 1]} ${y}` : MONTHS[m - 1][0];
  };

  // Loaded the first time a card opens (126 KB), so the map itself starts faster.
  function loadMonthly() {
    if (!st.meta?.monthly) return Promise.resolve(null);
    st.monthlyReq = st.monthlyReq || fetch(DATA + st.meta.monthly.file).then((r) => r.json()).catch(() => null);
    return st.monthlyReq;
  }

  function chartHTML(s, data) {
    const months = st.meta.monthly.months;
    const vals = data.rows[s.i];
    if (!vals || vals.every((v) => v == null)) return '<p class="sc-note">No monthly values for this school.</p>';
    const W = 340, H = 150, L = 30, R = 6, T = 10, B = 30;
    const top = Math.max(...vals.filter((v) => v != null), ...months.map((m) => m.typical));
    const step = top <= 160 ? 50 : top <= 420 ? 100 : 200;
    const max = Math.ceil(top / step) * step;
    const y = (v) => T + (H - T - B) * (1 - v / max);
    const slot = (W - L - R) / vals.length;
    const bw = Math.max(4, slot - 5);
    const x = (k) => L + k * slot + (slot - bw) / 2;
    let grid = '', bars = '', typ = '', labels = '', hits = '';
    for (let v = 0; v <= max; v += step) {
      grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="${v ? 'ch-grid' : 'ch-base'}"/>`
        + `<text x="${L - 6}" y="${y(v) + 3}" class="ch-ytick">${v}</text>`;
    }
    vals.forEach((v, k) => {
      const m = months[k];
      const x0 = x(k), yb = y(0);
      if (v != null) {
        const y0 = y(v), r = Math.min(3, bw / 2, yb - y0);
        bars += `<path d="M${x0},${yb}V${y0 + r}Q${x0},${y0} ${x0 + r},${y0}H${x0 + bw - r}Q${x0 + bw},${y0} ${x0 + bw},${y0 + r}V${yb}Z"`
          + ` class="ch-bar${m.few_clear_days ? ' is-few' : ''}"/>`;
      }
      typ += `M${x0 - 1.5},${y(m.typical)}H${x0 + bw + 1.5}`;
      labels += `<text x="${x0 + bw / 2}" y="${H - B + 13}" class="ch-xtick">${monthName(m.month)}</text>`;
      if (k === 0 || m.month.endsWith('-01')) labels += `<text x="${x0}" y="${H - 3}" class="ch-year">${m.month.slice(0, 4)}</text>`;
      hits += `<rect x="${L + k * slot}" y="${T}" width="${slot}" height="${H - T - B}" class="ch-hit" data-k="${k}" tabindex="0"`
        + ` aria-label="${monthName(m.month, true)}: ${v ?? 'no value'}, typical school ${Math.round(m.typical)}"/>`;
    });
    const ok = vals.map((v, k) => [v, k]).filter(([v]) => v != null);
    const hi = ok.reduce((a, b) => (b[0] > a[0] ? b : a));
    const lo = ok.reduce((a, b) => (b[0] < a[0] ? b : a));
    st.chartSummary = `Highest in ${monthName(months[hi[1]].month, true)} (${hi[0]}), lowest in ${monthName(months[lo[1]].month, true)} (${lo[0]}).`;
    const rows = vals.map((v, k) => `<tr><th>${monthName(months[k].month, true)}</th><td>${v ?? '—'}</td><td>${Math.round(months[k].typical)}</td></tr>`).join('');
    return `
      <p class="ch-title">NO₂ month by month <span>µmol/m², air column</span></p>
      <p class="ch-tip" aria-live="polite">${st.chartSummary}</p>
      <svg class="ch" viewBox="0 0 ${W} ${H}" role="img" aria-label="Bar chart of this school's NO₂ by month. ${st.chartSummary}">
        ${grid}${bars}<path d="${typ}" class="ch-typ"/>${labels}${hits}
      </svg>
      <p class="ch-key"><span><i class="k-bar"></i>This school</span><span><i class="k-typ"></i>Typical Lahore school</span></p>
      <div class="sr-only"><table><caption>NO₂ by month, µmol/m²</caption><tr><th>Month</th><th>This school</th><th>Typical school</th></tr>${rows}</table></div>
      <p class="sc-note">Same method as the map, learned afresh for each month from that month's satellite readings. In spring and summer the roads show up less in the satellite's readings, so schools differ less.</p>`;
  }

  function bindChart(box, s, data) {
    const tip = $('.ch-tip', box);
    const months = st.meta.monthly.months;
    const show = (k) => {
      const v = data.rows[s.i][k], m = months[k];
      tip.innerHTML = `<b>${monthName(m.month, true)}</b> · this school <b>${v ?? '—'}</b> · typical school ${Math.round(m.typical)}`
        + (m.few_clear_days ? ' · few clear days, less certain' : '');
      $$('.ch-hit', box).forEach((h) => h.classList.toggle('is-on', Number(h.dataset.k) === k));
    };
    const reset = () => { tip.textContent = st.chartSummary; $$('.ch-hit', box).forEach((h) => h.classList.remove('is-on')); };
    $$('.ch-hit', box).forEach((h) => {
      h.addEventListener('pointerenter', () => show(Number(h.dataset.k)));
      h.addEventListener('focus', () => show(Number(h.dataset.k)));
      h.addEventListener('blur', reset);
    });
    $('.ch', box).addEventListener('pointerleave', reset);
  }

  async function renderChart(s) {
    const box = $('#scChart');
    if (!box) return;
    if (!st.meta.monthly) { box.remove(); return; }
    const data = await loadMonthly();
    if (st.picked !== s.i || !$('#scChart')) return;          // another school was picked meanwhile
    if (!data) { box.innerHTML = '<p class="sc-note">Monthly values couldn\'t load.</p>'; return; }
    box.innerHTML = chartHTML(s, data);
    bindChart(box, s, data);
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
