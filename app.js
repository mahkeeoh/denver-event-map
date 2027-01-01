'use strict';
let CITIES, CITY, VENUES = {}, EVENTS = []; // filled in by loadCity()
const $ = id => document.getElementById(id);

const svg = d => `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">${d}</svg>`;
const line = d => `<path d="${d}" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>`;
const CATS = {
  music:     { name: 'Live music', color: '#ff6fae', icon: svg('<path d="M9 4l11-2v14.500a3.500 3.500 0 1 1-2.500-3.350V7L11.500 8.200v10.300A3.500 3.500 0 1 1 9 15.150z"/>') },
  nightlife: { name: 'Parties',    color: '#c79bff', icon: svg('<path d="M3 3h18l-7.700 9.200V19H17v2.500H7V19h3.700v-6.800z"/>') },
  comedy:    { name: 'Comedy',     color: '#ffd84d', icon: svg('<rect x="8.500" y="2" width="7" height="12" rx="3.500"/>' + line('M5 11a7 7 0 0 0 14 0M12 18v3.500M8.500 21.500h7')) },
  stage:     { name: 'Theater and film', color: '#ff8b66', icon: svg('<path d="M2 8.500h20V20H2zM2 6.800 20.500 2l.8 2.900L3 9.500z"/>') },
  sports:    { name: 'Sports',     color: '#6fb8ff', icon: svg('<circle cx="12" cy="12" r="8.700" fill="none" stroke="currentColor" stroke-width="2.600"/>' + line('M12 3.500v17M3.500 12h17')) },
  family:    { name: 'Family',     color: '#8fe36b', icon: svg('<path d="M12 1.500a7 7 0 0 1 7 7.300c0 4-3 7.700-5.800 8.200l1 2H9.800l1-2C8 16.500 5 12.800 5 8.800a7 7 0 0 1 7-7.300z"/>' + line('M12 19v3')) },
  lights:    { name: 'Lights',     color: '#ffb03b', icon: svg('<path d="M12 1.500l2.600 7.900 8.200.1-6.600 4.900 2.500 7.900L12 17.500l-6.700 4.800 2.500-7.900L1.200 9.500l8.200-.1z"/>') },
  art:       { name: 'Museums',    color: '#3fe0cf', icon: svg('<path d="M12 2l10 5.500V10H2V7.500zM4 11.500h3V18H4zm6.500 0h3V18h-3zm6.500 0h3V18h-3zM2 19.500h20V22H2z"/>') },
};
const HOUSE = svg('<path d="M12 2.500 1.500 12H5v9h5v-6h4v6h5v-9h3.500z"/>');

/* ---------- Time ---------- */
// Everything is compared as wall-clock strings in the city's time zone, so a visitor's own time zone never matters.
const stamp = ms => new Date(ms).toLocaleString('sv-SE', { timeZone: CITY.tz }).replace(' ', 'T').slice(0, 16);
const testNow = new URLSearchParams(location.search).get('now'); // e.g. ?now=2026-12-31T12:00
const nowStr = () => testNow || stamp(Date.now());
const today = () => nowStr().slice(0, 10);
const asDate = d => new Date(d + 'T12:00:00Z');
const fmtDay = (d, o) => asDate(d).toLocaleDateString('en-US', { timeZone: 'UTC', ...o });
const addDays = (d, n) => new Date(+asDate(d) + n * 864e5).toISOString().slice(0, 10);
let DAYS = []; // today and the next seven days
const stale = () => addDays(CITY.updated.slice(0, 10), 3) < today();
function clock(t) {
  if (!t.includes('T')) return 'Time TBA';
  const [h, m] = t.slice(11).split(':').map(Number);
  return `${h % 12 || 12}${m ? ':' + String(m).padStart(2, '0') : ''} ${h < 12 ? 'AM' : 'PM'}`;
}
// A one-off event drops off the map three hours after it starts.
function finished(t) {
  if (!t.includes('T')) return t < today();
  const plus3 = new Date(Date.parse(t + ':00Z') + 3 * 36e5).toISOString().slice(0, 16);
  return plus3 < nowStr();
}

/* ---------- State ---------- */
const store = {
  get() { try { return JSON.parse(localStorage.getItem('blips')) || {}; } catch { return {}; } },
  set(v) { try { localStorage.setItem('blips', JSON.stringify({ ...store.get(), ...v })); } catch { /* private mode */ } },
};
const saved = store.get();
const linked = new URLSearchParams(location.hash.slice(1));
const state = {
  home: null,   // the visitor's address, if they gave one for this city
  day: 'week',
  cats: new Set(Object.keys(CATS)),
  radius: saved.radius ?? 25,
  free: false,
  open: null, // venue ids shown in the detail view
};
// Distances start from home, or from the city centre until an address is added.
const origin = () => state.home || { lat: CITY.center[1], lng: CITY.center[0], label: 'downtown', short: 'downtown' };

/* ---------- Helpers ---------- */
function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in n ? (n[k] = v) : n.setAttribute(k, v);
  n.append(...kids.filter(k => k != null && k !== ''));
  return n;
}
function dot(cat) {
  const n = el('span', { className: 'dot', innerHTML: CATS[cat].icon });
  n.style.setProperty('--c', CATS[cat].color);
  return n;
}
function toast(msg) {
  $('toast').textContent = msg;
  $('toast').classList.add('on');
  clearTimeout(toast.t);
  toast.t = setTimeout(() => $('toast').classList.remove('on'), 2600);
}
const isPhone = () => matchMedia('(max-width:760px)').matches;
const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
function miles(a, b) {
  const r = Math.PI / 180, dy = (b.lat - a.lat) * r, dx = (b.lng - a.lng) * r;
  const h = Math.sin(dy / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dx / 2) ** 2;
  return 7917.6 * Math.asin(Math.sqrt(h));
}
const dist = id => miles(origin(), VENUES[id]);
const fmtMi = d => d < 0.1 ? 'Next door' : `${d.toFixed(1)} mi`;

/* ---------- Filtering ---------- */
// One entry per event per day it can be seen.
function showings(ignoreRadius) {
  const days = state.day === 'week' ? DAYS : [state.day];
  const out = [];
  for (const e of EVENTS) {
    if (!state.cats.has(e.cat) || (state.free && e.price !== 'Free')) continue;
    if (!ignoreRadius && state.radius && dist(e.venue) > state.radius) continue;
    if (e.from) {
      if (days.some(d => d >= e.from && d <= e.to && !(e.off || []).includes(d))) out.push({ e, day: 'ongoing', times: [] });
      continue;
    }
    for (const d of days) {
      const times = e.times.filter(t => t.startsWith(d) && !finished(t));
      if (times.length) out.push({ e, day: d, times });
    }
  }
  const key = s => (s.times[0] || '').slice(11) || '99';
  return out.sort((a, b) => a.day.localeCompare(b.day) || key(a).localeCompare(key(b)) || dist(a.e.venue) - dist(b.e.venue));
}

/* ---------- Panel ---------- */
function drawControls() {
  $('days').replaceChildren(
    ...DAYS.map(d => {
      const b = el('button', { type: 'button', ariaPressed: String(state.day === d), title: fmtDay(d, { weekday: 'long', month: 'long', day: 'numeric' }) },
        fmtDay(d, { weekday: 'short' }), el('b', {}, String(+d.slice(8))));
      b.onclick = () => setState({ day: d, open: null });
      return b;
    }),
    (() => {
      const b = el('button', { type: 'button', ariaPressed: String(state.day === 'week'), title: 'Whole week' }, 'Week', el('b', {}, 'All'));
      b.onclick = () => setState({ day: 'week', open: null });
      return b;
    })());
  const left = $('cats').scrollLeft;
  $('cats').replaceChildren(...Object.entries(CATS).map(([k, c]) => {
    const b = el('button', { type: 'button', ariaPressed: String(state.cats.has(k)) }, dot(k), c.name);
    b.onclick = () => {
      // First tap isolates a category; after that taps add or remove.
      const all = state.cats.size === Object.keys(CATS).length;
      const next = all ? new Set([k]) : new Set(state.cats);
      if (!all) next.has(k) ? next.delete(k) : next.add(k);
      setState({ cats: next.size ? next : new Set(Object.keys(CATS)), open: null });
    };
    return b;
  }));
  $('cats').scrollLeft = left;
  $('radius').value = String(state.radius);
  $('freeOnly').checked = state.free;
  $('city').value = CITY.id;
  $('homeText').textContent = `from ${origin().label}`;
  $('changeHome').textContent = state.home ? 'Change' : 'Add address';
}

const priceTag = e => el('small', { className: 'price' + (e.price === 'Free' ? ' free' : '') }, e.price || '');
const whenText = s => s.day === 'ongoing' ? (s.e.hours || 'Check hours') : s.times.map(clock).join(', ');

function row(s) {
  const b = el('button', { type: 'button', className: 'row' }, dot(s.e.cat),
    el('strong', {}, s.e.title), el('span', { className: 'when' }, s.day === 'ongoing' ? '' : clock(s.times[0]) + (s.times.length > 1 ? ' +' : '')),
    el('small', {}, `${VENUES[s.e.venue].name}, ${fmtMi(dist(s.e.venue))}`), priceTag(s.e));
  b.onclick = () => openVenues([s.e.venue]);
  return b;
}

function drawList(all) {
  const box = $('list'), kids = [];
  const n = new Set(all.map(s => s.e)).size;
  $('heading').textContent = `${n} ${n === 1 ? 'event' : 'events'}`;
  if (state.open) {
    const back = el('button', { type: 'button', className: 'link back' }, 'Back to all events');
    back.onclick = () => setState({ open: null });
    kids.push(back);
    // Inside a venue, show it even when it sits outside the chosen radius (shared links).
    const here = showings(true);
    for (const id of state.open) {
      const v = VENUES[id];
      kids.push(el('div', { className: 'venue' }, el('h2', {}, v.name), el('p', {}, `${v.addr}. ${fmtMi(dist(id))} from ${origin().short || 'home'}.`),
        el('a', { className: 'btn alt', target: '_blank', rel: 'noopener', href: 'https://www.google.com/maps/dir/?api=1&destination=' + encodeURIComponent(`${v.name}, ${v.addr}, ${CITY.state}`) }, 'Directions')));
      const mine = here.filter(s => s.e.venue === id);
      if (!mine.length) kids.push(el('p', { className: 'empty' }, 'Nothing here matches this day and these filters.'));
      for (const s of mine) kids.push(el('article', { className: 'card' },
        el('h3', {}, dot(s.e.cat), s.e.title),
        el('p', { className: 'time' }, (state.day === 'week' && s.day !== 'ongoing' ? fmtDay(s.day, { weekday: 'long' }) + ', ' : '') + whenText(s)),
        el('p', {}, s.e.note, ' ', s.e.price ? priceTag(s.e) : ''),
        s.e.unchecked ? el('p', { className: 'unchecked' }, 'Not yet confirmed on the venue’s own site. Check before you go.') : '',
        s.e.url ? el('a', { className: 'btn', href: s.e.url, target: '_blank', rel: 'noopener' }, 'Details and tickets') : ''));
    }
  } else {
    const on = d => fmtDay(d.slice(0, 10), { month: 'long', day: 'numeric' });
    if (stale()) kids.push(el('p', { className: 'empty' }, `These listings were last updated ${on(CITY.updated)}, so some events may be missing.`));
    let last;
    for (const s of all) {
      if (s.day !== last) {
        kids.push(el('h2', {}, s.day === 'ongoing' ? 'Open all week or longer' : s.day === today() ? 'Today' : fmtDay(s.day, { weekday: 'long', month: 'long', day: 'numeric' })));
        last = s.day;
      }
      kids.push(row(s));
    }
    if (!all.length) kids.push(el('p', { className: 'empty' }, 'Nothing matches. Try a wider distance or more categories.'));
    kids.push(el('p', { className: 'source' }, `Concerts and games updated ${on(CITY.updated)}, other picks checked ${on(CITY.checked)}. Times and prices change, so confirm with the venue before you go.`));
  }
  box.replaceChildren(...kids);
  box.scrollTop = 0;
}

/* ---------- Map ---------- */
let map, homeMarker, blips = [], mapReady = false;
const C = { land: '#2a1950', minor: '#4d3680', major: '#8557b8', motor: '#ff8f70', water: '#12a3b8', park: '#1f5a5c' };

// Recolour OpenFreeMap's dark style into a neon-dusk game map.
function restyle(st) {
  const skip = /oneway|railway|boundary|_subtle|taxiway|pier|ice_shelf|glacier/;
  st.layers = st.layers.filter(l => !skip.test(l.id));
  for (const l of st.layers) {
    const p = l.paint = { ...l.paint }, id = l.id;
    if (id === 'background') p['background-color'] = C.land;
    else if (id === 'water') p['fill-color'] = C.water;
    else if (id === 'waterway') p['line-color'] = C.water;
    else if (/park|wood/.test(id)) { p['fill-color'] = C.park; p['fill-opacity'] = 0.75; delete p['fill-pattern']; }
    else if (id === 'landuse_residential') { p['fill-color'] = '#2f1d59'; p['fill-opacity'] = 0.6; }
    else if (id === 'building') { p['fill-color'] = '#3d2870'; delete p['fill-outline-color']; }
    else if (/aeroway/.test(id)) p[l.type === 'fill' ? 'fill-color' : 'line-color'] = '#3d2870';
    else if (/casing/.test(id)) p['line-color'] = '#1b0f33';
    else if (/motorway_inner/.test(id)) p['line-color'] = C.motor;
    else if (/major_inner/.test(id)) p['line-color'] = C.major;
    else if (/highway_(minor|path)/.test(id)) p['line-color'] = C.minor;
    if (l.type === 'symbol') { p['text-color'] = /place/.test(id) ? '#fff0f7' : '#d9c4f2'; p['text-halo-color'] = '#1b0f33'; p['text-halo-width'] = 1.4; }
  }
  const src = st.layers.find(l => l.id === 'building')?.source;
  const firstLabel = st.layers.findIndex(l => l.type === 'symbol');
  if (src) st.layers.splice(firstLabel, 0, {
    id: 'towers', type: 'fill-extrusion', source: src, 'source-layer': 'building', minzoom: 13,
    paint: {
      'fill-extrusion-color': ['interpolate', ['linear'], ['coalesce', ['get', 'render_height'], 5], 0, '#46307c', 60, '#7a4aa8', 200, '#ff7fa8'],
      'fill-extrusion-height': ['interpolate', ['linear'], ['zoom'], 13, 0, 14, ['coalesce', ['get', 'render_height'], 5]],
      'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0], 'fill-extrusion-opacity': 0.8,
    },
  });
  st.sky = { 'sky-color': '#5b2a86', 'horizon-color': '#ff7a8a', 'fog-color': '#ff9f6b', 'sky-horizon-blend': 0.7, 'horizon-fog-blend': 0.6, 'fog-ground-blend': 0.85 };
  return st;
}

async function initMap() {
  try {
    const res = await fetch('https://tiles.openfreemap.org/styles/dark');
    if (!res.ok) throw new Error('style ' + res.status);
    const style = restyle(await res.json());
    map = new maplibregl.Map({ container: 'map', style, center: (CITY || CITIES.denver).center, zoom: CITY ? 14 : 11.5, pitch: 45, bearing: -12, maxPitch: 65, minZoom: 7, attributionControl: { compact: true } });
  } catch (err) {
    console.error(err);
    $('map').replaceChildren(el('p', { className: 'empty' }, 'The map could not load. The event list still works.'));
    return;
  }
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right');
  await new Promise(r => map.once('style.load', r));
  const empty = { type: 'FeatureCollection', features: [] };
  map.addSource('ring', { type: 'geojson', data: empty });
  map.addSource('route', { type: 'geojson', data: empty });
  map.addLayer({ id: 'ring-glow', type: 'line', source: 'ring', paint: { 'line-color': '#ff4f9a', 'line-width': 12, 'line-blur': 10, 'line-opacity': 0.6 } });
  map.addLayer({ id: 'ring', type: 'line', source: 'ring', paint: { 'line-color': '#ff9cc6', 'line-width': 2 } });
  map.addLayer({ id: 'route', type: 'line', source: 'route', layout: { 'line-cap': 'round' }, paint: { 'line-color': '#ffd84d', 'line-width': 4, 'line-dasharray': [0.2, 2] } });
  map.on('moveend', drawBlips);
  let z = map.getZoom();
  map.on('zoom', () => { if (Math.abs(map.getZoom() - z) > 0.3) { z = map.getZoom(); drawBlips(); } });
  mapReady = true;
}

function circle(c, mi) {
  const pts = [];
  for (let i = 0; i <= 96; i++) {
    const a = i / 48 * Math.PI;
    pts.push([c.lng + mi / (69.17 * Math.cos(c.lat * Math.PI / 180)) * Math.cos(a), c.lat + mi / 69.05 * Math.sin(a)]);
  }
  return pts;
}
const feature = coordinates => ({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates } });
const none = { type: 'FeatureCollection', features: [] };

function drawOverlays() {
  if (!mapReady || !CITY) return;
  const o = origin();
  map.getSource('ring').setData(state.radius ? feature(circle(o, state.radius)) : none);
  const v = state.open && VENUES[state.open[0]];
  map.getSource('route').setData(v ? feature([[o.lng, o.lat], [v.lng, v.lat]]) : none);
  homeMarker?.remove();
  homeMarker = null;
  if (state.home) homeMarker = new maplibregl.Marker({ anchor: 'bottom', element: el('div', { className: 'home', innerHTML: `<span>${HOUSE}</span>` }) }).setLngLat([o.lng, o.lat]).addTo(map);
}

// Venues that would overlap on screen merge into one numbered blip.
function drawBlips() {
  blips.forEach(m => m.remove());
  blips = [];
  if (!mapReady || !CITY) return;
  const byVenue = new Map();
  for (const s of showings()) {
    if (!byVenue.has(s.e.venue)) byVenue.set(s.e.venue, new Set());
    byVenue.get(s.e.venue).add(s.e);
  }
  for (const id of state.open || []) if (!byVenue.has(id)) byVenue.set(id, new Set(showings(true).map(s => s.e).filter(e => e.venue === id)));
  const size = Math.round(Math.min(42, Math.max(26, 26 + (map.getZoom() - 10) * 4)));
  const groups = [];
  const order = [...byVenue].sort((a, b) => b[1].size - a[1].size || a[0].localeCompare(b[0]));
  for (const [id, evs] of order) {
    const p = map.project([VENUES[id].lng, VENUES[id].lat]);
    const alone = state.open?.includes(id);
    const g = !alone && groups.find(g => !g.alone && Math.hypot(g.p.x - p.x, g.p.y - p.y) < size * 0.95);
    if (g) { g.ids.push(id); evs.forEach(e => g.evs.push(e)); }
    else groups.push({ p, ids: [id], evs: [...evs], alone });
  }
  for (const g of groups) {
    const count = g.evs.length;
    const tally = Object.keys(CATS).map(c => [c, g.evs.filter(e => e.cat === c).length]).filter(x => x[1]).sort((a, b) => b[1] - a[1]);
    if (!count) tally.push([EVENTS.find(e => e.venue === g.ids[0]).cat, 0]); // open venue with nothing on this day
    let b, at = VENUES[g.ids[0]];
    if (g.ids.length === 1) {
      b = el('button', { type: 'button', className: 'blip' + (g.alone ? ' on' : ''), innerHTML: CATS[tally[0][0]].icon, title: at.name, ariaLabel: `${at.name}, ${count} ${count === 1 ? 'event' : 'events'}` });
      b.style.setProperty('--c', CATS[tally[0][0]].color);
      if (count > 1) b.append(el('span', { className: 'n' }, String(count)));
    } else {
      let a = 0;
      const ring = tally.map(([c, n]) => `${CATS[c].color} ${a}% ${a += n / count * 100}%`).join(',');
      b = el('button', { type: 'button', className: 'blip group', title: `${g.ids.length} venues`, ariaLabel: `${count} events at ${g.ids.length} venues, zoom in` }, el('i', {}, String(count)));
      b.style.setProperty('--ring', `conic-gradient(${ring})`);
      at = { lng: g.ids.reduce((s, i) => s + VENUES[i].lng, 0) / g.ids.length, lat: g.ids.reduce((s, i) => s + VENUES[i].lat, 0) / g.ids.length };
    }
    b.style.setProperty('--s', (g.ids.length > 1 ? size + 10 : g.alone ? size + 6 : size) + 'px');
    b.onclick = ev => { ev.stopPropagation(); g.ids.length === 1 ? openVenues(g.ids) : zoomTo(g.ids); };
    const m = new maplibregl.Marker({ element: b }).setLngLat([at.lng, at.lat]).addTo(map);
    m.getElement().style.zIndex = g.alone ? 5 : g.ids.length > 1 ? 3 : 2;
    blips.push(m);
  }
}

const pad = () => isPhone()
  ? { top: 40, left: 30, right: 30, bottom: innerHeight * 0.46 + 24 }
  : { top: 50, left: 440, right: 60, bottom: 50 };
const move = calm ? { duration: 0 } : {};
function fit(points, opts) {
  const b = new maplibregl.LngLatBounds();
  points.forEach(p => b.extend(p));
  map.fitBounds(b, { padding: pad(), bearing: 0, pitch: 0, ...opts, ...move });
}
function zoomTo(ids) {
  const vs = ids.map(i => VENUES[i]);
  const spread = Math.max(...vs.map(v => miles(vs[0], v)));
  if (map.getZoom() > 16.5 || spread < 0.02) return openVenues(ids);
  fit(vs.map(v => [v.lng, v.lat]), { maxZoom: 17.2, pitch: 35, duration: 900 });
}
// Start close in, at street level, and let people zoom out from there.
const offset = () => isPhone() ? [0, -innerHeight * 0.23] : [200, 0];
function startView(jump) {
  if (!mapReady || !CITY) return;
  const o = origin();
  map.flyTo({ center: [o.lng, o.lat], zoom: isPhone() ? 13.4 : 14, pitch: 45, bearing: -12, offset: offset(), duration: 1600, ...(jump ? { duration: 0 } : move) });
}
function showRing() {
  if (mapReady && CITY) fit(circle(origin(), state.radius || 25), { pitch: 20, duration: 900 });
}

function openVenues(ids) {
  setState({ open: ids });
  $('list').focus({ preventScroll: true });
  if (isPhone()) setSheet(false);
  if (!mapReady) return;
  const v = VENUES[ids[0]];
  map.flyTo({ center: [v.lng, v.lat], zoom: Math.max(map.getZoom(), 14.6), pitch: 50, offset: offset(), duration: 1500, ...move });
}

/* ---------- Render ---------- */
function render() {
  if (!CITY) return;
  $('panel').classList.toggle('detail', !!state.open);
  drawControls();
  drawList(showings());
  drawOverlays();
  drawBlips();
  const q = new URLSearchParams({ city: CITY.id, day: state.day });
  if (state.open) q.set('venue', state.open[0]);
  history.replaceState(null, '', location.pathname + location.search + '#' + q);
}
function setState(patch) { Object.assign(state, patch); render(); }

function setSheet(full) {
  $('panel').classList.toggle('full', full);
  $('grip').ariaExpanded = String(full);
  $('gripText').textContent = full ? 'Show map' : 'Show more';
}
$('grip').onclick = () => setSheet(!$('panel').classList.contains('full'));
$('radius').onchange = e => { store.set({ radius: +e.target.value }); setState({ radius: +e.target.value, open: null }); showRing(); };
$('freeOnly').onchange = e => setState({ free: e.target.checked, open: null });
$('share').onclick = async () => {
  // The link carries the city, day and venue only, never the home address.
  const url = location.href, title = state.open ? `${VENUES[state.open[0]].name} on Blips` : `What’s on in ${CITY.name} this week`;
  try {
    if (navigator.share && isPhone()) await navigator.share({ title, url });
    else { await navigator.clipboard.writeText(url); toast(state.home ? 'Link copied. Your address is not in it.' : 'Link copied.'); }
  } catch (err) { if (err.name !== 'AbortError') toast('Could not copy. Use the link in the address bar.'); }
};

/* ---------- Home address ---------- */
const inBox = (p, BOX = CITY.box) => p.lng > BOX.w && p.lng < BOX.e && p.lat > BOX.s && p.lat < BOX.n;
const quick = () => ({ signal: AbortSignal.timeout(9000) });

async function geocode(q) {
  const BOX = CITY.box;
  try {
    const u = new URL('https://nominatim.openstreetmap.org/search');
    u.search = new URLSearchParams({ q, format: 'jsonv2', limit: 4, countrycodes: 'us', addressdetails: 1, viewbox: `${BOX.w},${BOX.n},${BOX.e},${BOX.s}`, bounded: 1 });
    const r = await fetch(u, quick());
    if (r.ok) {
      const found = (await r.json()).map(x => {
        const a = x.address || {}, street = [a.house_number, a.road].filter(Boolean).join(' ');
        const town = a.city || a.town || a.village || a.suburb || '';
        return { lat: +x.lat, lng: +x.lon, number: a.house_number, label: [street || x.name, town].filter(Boolean).join(', ') || x.display_name };
      });
      if (found.length) return found;
    }
  } catch (err) { console.warn('Nominatim failed, trying Photon', err); }
  const u = new URL('https://photon.komoot.io/api/');
  u.search = new URLSearchParams({ q, limit: 4, bbox: `${BOX.w},${BOX.s},${BOX.e},${BOX.n}` });
  const r = await fetch(u, quick());
  if (!r.ok) throw new Error('photon ' + r.status);
  return (await r.json()).features.map(({ geometry: g, properties: p }) => ({
    lat: g.coordinates[1], lng: g.coordinates[0], number: p.housenumber,
    label: [[p.housenumber, p.street].filter(Boolean).join(' ') || p.name, p.city].filter(Boolean).join(', '),
  }));
}

// Address is optional: null goes back to measuring from the city centre.
function setHome(h) {
  state.home = h && { lat: h.lat, lng: h.lng, label: h.label, short: h.short };
  store.set({ homes: { ...store.get().homes, [CITY.id]: state.home } });
  closeAddress();
  setState({ open: null });
  setSheet(false);
  startView();
}
function openAddress() {
  document.body.classList.add('at-home');
  $('homeTitle').textContent = `Where’s home in ${CITY.name}?`;
  $('address').placeholder = CITY.example;
  $('address').value = '';
  $('startMsg').textContent = '';
  $('choices').replaceChildren();
  $('removeHome').hidden = !state.home;
  $('address').focus();
}
function closeAddress() {
  document.body.classList.remove('at-home');
  $('changeHome').focus({ preventScroll: true });
}

$('homeForm').onsubmit = async e => {
  e.preventDefault();
  const q = $('address').value.trim();
  $('choices').replaceChildren();
  if (!q) { $('startMsg').textContent = 'Type your address first.'; $('address').focus(); return; }
  $('go').disabled = true;
  $('startMsg').textContent = 'Finding it…';
  try {
    const seen = new Set();
    const hits = (await geocode(q)).filter(h => inBox(h) && !seen.has(h.label) && seen.add(h.label));
    const typed = q.match(/^\d+/)?.[0];
    if (!hits.length) $('startMsg').textContent = `No match in the ${CITY.area}. Check the spelling, or add the town or ZIP.`;
    else if (hits[0].number === typed && typed) setHome(hits[0]);
    else {
      $('startMsg').textContent = typed ? 'No exact match. Is it one of these?' : 'Which one?';
      $('choices').replaceChildren(...hits.map(h => {
        const b = el('button', { type: 'button' }, h.label);
        b.onclick = () => setHome(h);
        return b;
      }));
    }
  } catch (err) {
    console.error(err);
    $('startMsg').textContent = 'Address search is not responding. Try again in a moment.';
  } finally { $('go').disabled = false; }
};
$('removeHome').onclick = () => setHome(null);
$('skipHome').onclick = closeAddress;
$('locate').onclick = () => {
  $('startMsg').textContent = 'Finding you…';
  if (!navigator.geolocation) { $('startMsg').textContent = 'This browser cannot share a location.'; return; }
  navigator.geolocation.getCurrentPosition(
    ({ coords: c }) => {
      const p = { lat: c.latitude, lng: c.longitude, label: 'your location', short: 'you' };
      inBox(p) ? setHome(p) : ($('startMsg').textContent = `You seem to be outside the ${CITY.area}. Try an address instead.`);
    },
    () => { $('startMsg').textContent = 'Location was not shared. Type an address instead.'; }, { timeout: 10000 });
};
$('changeHome').onclick = openAddress;
addEventListener('keydown', e => {
  if (e.key !== 'Escape' || !CITY) return;
  if (document.body.classList.contains('at-home')) closeAddress();
  else if (state.open) setState({ open: null });
});

/* ---------- City ---------- */
async function loadCity(id, { day, venue } = {}) {
  const ask = loadCity.last = {};
  let data;
  try {
    const res = await fetch(`data/${id}.json`, { cache: 'no-cache' });
    if (!res.ok) throw new Error('events ' + res.status);
    data = await res.json();
  } catch (err) {
    console.error(err);
    $('cityMsg').textContent = `Could not load ${CITIES[id].name}. Check your connection and try again.`;
    if (CITY) { $('city').value = CITY.id; toast(`Could not load ${CITIES[id].name}.`); }
    return;
  }
  if (ask !== loadCity.last) return; // a newer choice won
  CITY = { id, ...CITIES[id], updated: data.updated, checked: data.checked };
  VENUES = data.venues;
  EVENTS = data.events;
  DAYS = Array.from({ length: 8 }, (_, i) => addDays(today(), i));
  store.set({ city: id });
  Object.assign(state, { home: store.get().homes?.[id] || null, open: null, day: day === 'week' || DAYS.includes(day) ? day : DAYS[0] });
  document.title = `Blips: ${CITY.name} this week`;
  document.body.classList.remove('at-start');
  setSheet(false);
  render();
  startView(true);
  if (venue && VENUES[venue]) openVenues([venue]);
}
$('city').onchange = e => loadCity(e.target.value, { day: state.day });

/* ---------- Go ---------- */
(async () => {
  try {
    const res = await fetch('data/cities.json', { cache: 'no-cache' });
    if (!res.ok) throw new Error('cities ' + res.status);
    CITIES = await res.json();
  } catch (err) {
    console.error(err);
    $('cityMsg').textContent = 'Could not load the cities. Check your connection and reload.';
    return;
  }
  // The first version was Denver only, with one saved address and links that named no city.
  if (saved.home) {
    const typed = saved.home.short !== 'downtown' && inBox(saved.home, CITIES.denver.box);
    store.set({ home: undefined, homes: typed ? { denver: saved.home } : {}, city: 'denver' });
  }
  for (const [id, c] of Object.entries(CITIES)) {
    $('city').append(el('option', { value: id }, c.name));
    const b = el('button', { type: 'button' }, c.name);
    b.onclick = () => loadCity(id);
    $('cityList').append(b);
  }
  const old = linked.has('venue') || linked.has('day') ? 'denver' : null;
  const first = [linked.get('city'), old, store.get().city].find(id => Object.hasOwn(CITIES, id ?? ''));
  if (first) await loadCity(first, { day: linked.get('day'), venue: linked.get('venue') });
  await initMap();
  if (CITY) { render(); state.open ? openVenues(state.open) : startView(true); }
})();
