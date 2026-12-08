'use strict';
// Capa de uso: pasos, modo sencillo o avanzado, resumen del avión, ganadores y barra de acción.
(() => {
  const SECT = {root: 'Raíz', kink: 'Quiebro', tip: 'Punta'};
  const COLORS = ['#087f86', '#2f5d8a', '#b4770f', '#8a3f6b', '#5d7a2c', '#6a5acd'];
  const PRESETS = [
    ['Equilibrado', 'Resistencia, onda, momento y sustentación', {cd_at_target: 40, wave_cd_at_target: 20, cm_abs_at_target: 20, cl_max_sampled: 20}],
    ['Menor resistencia', 'Prima el consumo en crucero', {cd_at_target: 60, wave_cd_at_target: 20, cm_abs_at_target: 10, cl_max_sampled: 10}],
    ['Menor momento', 'Descarga la cola de compensado', {cd_at_target: 35, wave_cd_at_target: 15, cm_abs_at_target: 40, cl_max_sampled: 10}],
    ['Más sustentación', 'Prima el margen hasta el Cl máximo', {cd_at_target: 30, wave_cd_at_target: 15, cm_abs_at_target: 10, cl_max_sampled: 45}],
  ];
  const WING = 'rae2822, sc20712, sc20710, sc20610, cast102, dfvlrr4, sc20612, sc20714, sc20614, whitcomb, sc20414, sc20412, sc20410, sc21010';
  const SCOPES = [
    ['manual', 'Elección manual', 'perfiles concretos para comparar'],
    ['all', 'Todos los perfiles', 'catálogo que pasa los filtros'],
  ];
  // Malla de MSET e iteraciones de MSES. El exponente mset_e no se ofrece: con él no cambia la solución.
  const MESH = [['mset_n', 'Nodos de la malla por perfil', 101, 361, 1, 141], ['max_iterations', 'Iteraciones máximas por ángulo', 20, 400, 1, 100]];
  const MESHES = [['ref', 'Estándar'], ['coarse', 'Más gruesa (121 nodos)', {mset_n: 121}], ['fine', 'Más fina (201 nodos)', {mset_n: 201}], ['finest', 'Muy fina (301 nodos)', {mset_n: 301}], ['robust', 'Más iteraciones (200)', {max_iterations: 200}], ['own', 'Personalizada']];
  const FAMILY = {supercritical: 'supercrítico', symmetric: 'simétrico'};
  const REASONS = [['thickness_above', 'espesor alto'], ['thickness_below', 'espesor bajo'], ['thin_profile', 'perfil fino'], ['camber_above', 'curvatura alta'], ['forbidden', 'uso en rotor o hélice'], ['denylist', 'excluido por el usuario']];
  const MAX_MANUAL = 100;
  const STEPS = [['Avión', 'Condiciones y Cl objetivo'], ['Prioridades', 'Qué se valora'],
    ['Perfiles', 'Qué se calcula'], ['Resultados', 'Qué perfil gana']];
  const ui = {step: 1, wasActive: false, filter: 'all', q: '', fam: 'any'};
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const svgEl = (tag, attrs, text) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text !== undefined) e.textContent = text; return e; };
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (_) { return null; } };

  window.niceName = name => {
    const n = String(name || ''), fixed = {cast102: 'CAST 10-2', dfvlrr4: 'DFVLR R-4', whitcomb: 'Whitcomb integral', n0012: 'NACA 0012', n0011sc: 'NACA 0011 SC', k1: 'Grumman K-1', k2: 'Grumman K-2', k3: 'Grumman K-3', nlr7301: 'NLR 7301', 'nasasc2-0714': 'SC(2)-0714 (modelo)', lg10sc: 'Lockheed-Georgia SC', rcsc2: 'RC-SC2'};
    if (fixed[n]) return fixed[n];
    if (/^sc2\d{4}$/.test(n)) return 'SC(2)-' + n.slice(3);
    if (/^rae\d+/.test(n)) return 'RAE ' + n.slice(3);
    if (/^naca\d+$/.test(n)) return 'NACA ' + n.slice(4);
    return n;
  };
  // Norma del documento: punto decimal y espacio de miles desde cinco cifras.
  window.fmt = (value, digits = 2) => { const n = num(value); return n === null ? '—' : n.toFixed(digits); };
  window.integer = value => { const n = num(value); if (n === null) return '—'; const s = String(Math.round(n)); return s.length > 4 ? s.replace(/\B(?=(\d{3})+$)/g, ' ') : s; };

  const tag = (node, steps, order, advanced) => { if (!node) return; node.dataset.steps = steps; if (order) node.classList.add('ux-o' + order); if (advanced) node.dataset.advanced = ''; };
  const card = id => $(id)?.closest('.card');

  function layout() {
    tag(document.querySelector('.conditions-card'), '1');
    tag(card('criteriaEditor'), '2');
    tag(card('min_thickness'), '3');
    tag(document.querySelector('.execution-card'), '3', 0, true);
    $('bestSummary').dataset.advanced = '';
    tag(document.querySelector('.advanced-card'), '3', 0, true);
    tag(document.querySelector('.environment'), '1', 8);
    tag(document.querySelector('.profile-card'), '3 4', 5);
    tag(document.querySelector('.polar-card'), '4', 4);
    tag(card('previewButton'), '3', 2, true);
    tag(document.querySelector('.progress-card'), '4', 1);
    tag(card('resultsTable'), '4', 3);
    tag(card('loadQuality'), '4', 7, true);
    tag(document.querySelector('.log-card'), '1 2 3 4', 8, true);
    for (const id of ['reviewed_allowlist', 'resume_case', 'comparison_mode', 'section', 'unknown_policy', 'sensitivity_delta_pct'])
      { const f = $(id)?.closest('.field'); if (f) f.dataset.advanced = ''; }
    for (const id of ['priorityPreset', 'criterionToAdd']) { const f = $(id)?.closest('.field') || $(id)?.closest('.criterion-add'); if (f) f.dataset.advanced = ''; }
    for (const f of document.querySelectorAll('.conditions-card .field,.conditions-card .field-title,.conditions-card p,.conditions-card label,.conditions-card div')) if (!f.children.length && /^(Barrido respecto|Punto de partida)/.test(f.textContent.trim())) f.dataset.advanced = '';
    for (const s of document.querySelectorAll('.conditions-card small')) if (/^Punto de partida/.test(s.textContent.trim())) s.dataset.advanced = '';
    meshCard();
    const top = document.querySelector('.top-right'), mode = el('div', 'ux-mode');
    mode.setAttribute('role', 'group'); mode.setAttribute('aria-label', 'Nivel de detalle');
    for (const [key, text] of [['simple', 'Sencillo'], ['advanced', 'Avanzado']]) {
      const b = el('button', '', text); b.type = 'button'; b.dataset.mode = key; b.addEventListener('click', () => setMode(key)); mode.append(b);
    }
    top.prepend(mode);
    const nav = el('nav', 'ux-steps'); nav.setAttribute('aria-label', 'Pasos');
    STEPS.forEach(([title, sub], i) => {
      const b = el('button', 'ux-step'); b.type = 'button'; b.append(el('span', 'ux-num', String(i + 1)));
      const t = el('span'); t.append(el('b', '', title), el('span', '', sub)); b.append(t);
      b.addEventListener('click', () => go(i + 1)); nav.append(b);
    });
    const banner = el('div', 'ux-banner hidden'); banner.id = 'uxBanner';
    document.querySelector('.layout').before(nav, banner);
    const main = document.querySelector('main.main');
    const air = el('section', 'card ux-hero'); air.id = 'uxAircraft'; tag(air, '1', 1);
    const sco = el('section', 'card ux-hero'); sco.id = 'uxScope'; tag(sco, '3', 1);
    const wei = el('section', 'card ux-hero'); wei.id = 'uxWeights'; tag(wei, '2', 1);
    const pod = el('div', ''); pod.id = 'uxPodium'; tag(pod, '4', 2);
    main.append(air, wei, sco, pod);
    const filter = el('div', 'ux-filter'); filter.id = 'uxFilter';
    for (const [k, t] of [['all', 'Todas las secciones'], ...Object.entries(SECT)]) {
      const b = el('button', '', t); b.type = 'button'; b.dataset.filter = k; b.addEventListener('click', () => { ui.filter = k; applyFilter(); }); filter.append(b);
    }
    card('resultsTable').querySelector('.results-head').after(filter);
    const help = el('p', 'ux-help', 'La nota (0 a 100) compara los perfiles válidos de cada sección. «Provisional»: perfil con resultados válidos cuyo uso en alas no está documentado en el catálogo; conviene revisarlo. El Cl máximo es el mayor convergido, no la pérdida.');
    card('resultsTable').append(help);
    const dock = el('div', 'ux-dock'), inner = el('div'); inner.id = 'uxDock'; dock.append(inner); document.body.append(dock);
  }

  function meshRef(key) { const v = num((state.aircraftOverlay?.mses || {})[key]); return v === null ? MESH.find(m => m[0] === key)[5] : v; }
  function meshNow() {
    const diff = MESH.map(m => m[0]).filter(k => Number($(k).value) !== meshRef(k));
    if (!diff.length) return 'ref';
    return (MESHES.find(([, , v]) => v && diff.length === Object.keys(v).length && diff.every(k => v[k] === Number($(k).value))) || ['own'])[0];
  }
  function fillMesh(cfg) { for (const [k] of MESH) $(k).value = num(cfg[k]) === null ? meshRef(k) : cfg[k]; drawMesh(); }
  function drawMesh() {
    if (!$('uxMesh')) return;
    $('uxMesh').value = ui.meshOwn ? 'own' : meshNow();
  }
  function meshCard() {
    const c = el('section', 'card'), head = el('div', 'card-head'), body = el('div', 'card-body'); c.id = 'uxMeshCard'; tag(c, '3');
    head.append(el('h2', '', 'Malla y discretización')); c.append(head, body);
    const field = (id, text, node) => { const f = el('div', 'field'), l = el('label', '', text); l.htmlFor = id; f.append(l, node); return f; };
    const sel = el('select'); sel.id = 'uxMesh';
    for (const [k, t] of MESHES) sel.append(new Option(t, k));
    sel.addEventListener('change', () => {
      const v = (MESHES.find(m => m[0] === sel.value) || [])[2]; ui.meshOwn = sel.value === 'own';
      if (!ui.meshOwn) for (const [k] of MESH) $(k).value = v?.[k] ?? meshRef(k);
    });
    body.append(field('uxMesh', 'Malla de MSES', sel));
    const fields = el('div', 'fields');
    for (const [id, text, min, max, step, value] of MESH) {
      const i = el('input'); Object.assign(i, {id, name: id, type: 'number', min, max, step, value, required: true});
      i.addEventListener('input', () => { ui.meshOwn = false; });
      const f = field(id, text, i); f.append(el('small', '', 'De ' + min + ' a ' + max)); fields.append(f);
    }
    const t = $('timeout_seconds').closest('.field'); t.style.marginTop = '';
    const sweep = $('alpha_points').closest('.fields'), label = sweep.previousElementSibling;
    delete label.dataset.advanced; label.textContent = 'Barrido en ángulo de ataque'; document.querySelector('label[for="alpha_points"]').textContent = 'Ángulos por sección';
    body.append(fields, t, label, sweep);
    body.append(el('p', 'section-note', 'Si un perfil falla: estrechar el barrido (±2° con 5 ángulos), subir el tiempo o las iteraciones, o cambiar la malla. Una malla fina tarda más y un barrido corto rebaja el Cl máximo. Las notas solo se comparan con los mismos ajustes.'));
    card('min_thickness').after(c);
  }

  function setMode(mode) {
    document.body.dataset.mode = mode; store('mk2-mode', mode);
    document.querySelectorAll('.ux-mode button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
    if (mode === 'advanced') $('logDetails').closest('.card').style.gridColumn = '1/-1';
  }

  function go(step) {
    ui.step = step; document.body.dataset.step = String(step);
    document.querySelectorAll('.ux-step').forEach((b, i) => i + 1 === step ? b.setAttribute('aria-current', 'step') : b.removeAttribute('aria-current'));
    window.scrollTo({top: 0}); drawBanner(); drawDock(); drawWeights(); drawScope();
    if (step === 3 && state.connected) preview(true);
  }

  function vectorOf(o) { return o?.optimizer?.design_space?.initial_design || null; }

  function drawAircraft() {
    const box = $('uxAircraft'), o = state.aircraftOverlay || {}, v = vectorOf(o), r = o.requirements || {};
    const own = Object.keys(o).length > 0, preset = $('preset').closest('.field');
    preset.classList.toggle('hidden', own);
    box.replaceChildren();
    box.append(el('h2', '', own ? 'Avión propio' : 'Avión de referencia: ' + $('preset').value));
    box.append(el('p', '', own ? 'Se calcula este avión completo, con el Mach y el Reynolds locales de cada sección.' : 'Para un avión propio, cargar su JSON en el panel de la izquierda o usar la acción 3 del complemento en ALAS.'));
    const facts = el('div', 'ux-facts'), add = (value, label) => { const f = el('div', 'ux-fact'); f.append(el('b', '', value), el('span', '', label)); facts.append(f); };
    add(String(Number($('mach').value)), 'Mach de crucero'); add(integer(Number($('altitude_m').value)) + ' m', 'Altitud');
    if (r.mtow_kg) add(fmt(r.mtow_kg / 1000, 1) + ' t', 'MTOW');
    if (v?.span_m) add(fmt(v.span_m, 1) + ' m', 'Envergadura');
    if (v?.sweep_deg) add(fmt(v.sweep_deg, 1) + '°', 'Flecha');
    box.append(facts);
    if (v?.span_m && v.root_chord_m && v.tip_chord_m) box.append(wing(v, o.geometry?.wing || {}));
  }

  function wing(v, g) {
    const b2 = v.span_m / 2, yk = (g.break_span_fraction || 0.37) * b2, rad = Math.PI / 180;
    const si = Math.tan((g.inboard_le_sweep_deg || v.sweep_deg || 0) * rad), so = Math.tan((g.outboard_le_sweep_deg || v.sweep_deg || 0) * rad);
    const xk = yk * si, xt = xk + (b2 - yk) * so, ck = v.break_chord_m || (v.root_chord_m + v.tip_chord_m) / 2;
    const sc = 780 / b2, X = y => 60 + y * sc, depth = Math.max(v.root_chord_m, xk + ck, xt + v.tip_chord_m), sy = Math.min(sc, 250 / depth), Y = x => 46 + x * sy;
    const s = svgEl('svg', {class: 'ux-wing', viewBox: '0 0 900 ' + (Y(depth) + 46), role: 'img', 'aria-label': 'Semiala con las tres secciones y su Cl objetivo'});
    const pts = [[0, 0], [yk, xk], [b2, xt], [b2, xt + v.tip_chord_m], [yk, xk + ck], [0, v.root_chord_m]].map(([y, x]) => X(y) + ',' + Y(x)).join(' ');
    s.append(svgEl('polygon', {class: 'w', points: pts}));
    for (const [k, y, x, c, a] of [['root', 0, 0, v.root_chord_m, 'start'], ['kink', yk, xk, ck, 'middle'], ['tip', b2, xt, v.tip_chord_m, 'end']]) {
      s.append(svgEl('line', {class: 's', x1: X(y), x2: X(y), y1: Y(x) - 4, y2: Y(x + c) + 4}));
      const up = k === 'tip' ? 18 : 0;
      s.append(svgEl('text', {x: X(y), y: Y(x) - 25 - up, 'text-anchor': a}, SECT[k]));
      s.append(svgEl('text', {class: 'm', x: X(y), y: Y(x) - 9 - up, 'text-anchor': a}, 'Cl ' + $('cl_target_' + k).value));
    }
    return s;
  }

  function activeWeights() { return Object.entries(getWeights()).filter(([, w]) => w > 0); }
  function sameWeights(w) { const a = Object.fromEntries(activeWeights()); return Object.keys(w).length === Object.keys(a).length && Object.keys(w).every(k => Math.abs(a[k] - w[k]) < 1e-6); }

  function drawWeights() {
    const box = $('uxWeights'); if (!box || ui.step !== 2) return;
    box.replaceChildren(el('h2', '', '¿Qué debe primar el perfil?'), el('p', '', 'Elegir un punto de partida y afinarlo con las barras de la izquierda. Cambiar pesos no repite los cálculos.'));
    const grid = el('div', 'ux-presets');
    for (const [name, sub, w] of PRESETS) {
      const b = el('button', 'ux-preset'); b.type = 'button'; b.append(el('b', '', name), el('span', '', sub + ' · ' + Object.values(w).join('-')));
      b.setAttribute('aria-pressed', String(sameWeights(w)));
      b.disabled = Object.keys(w).some(k => state.criteria.length && !state.criteria.some(c => c.key === k));
      b.addEventListener('click', () => { state.criteriaOrder = Object.keys(w); renderWeights(w); $('priorityPreset').value = 'manual'; updateForm(); renderResults(); drawWeights(); });
      grid.append(b);
    }
    const bar = el('div', 'ux-bar'), legend = el('div', 'ux-legend'), act = activeWeights(), total = act.reduce((s, [, w]) => s + w, 0) || 1;
    act.forEach(([k, w], i) => {
      const p = w / total * 100, seg = el('i', '', p >= 8 ? Math.round(p) + ' %' : ''); seg.style.width = p + '%'; seg.style.background = COLORS[i % COLORS.length]; bar.append(seg);
      const item = el('span'), dot = el('i'); dot.style.background = COLORS[i % COLORS.length]; item.append(dot, document.createTextNode((criterionMeta(k).label || k) + ' · ' + Math.round(p) + ' %')); legend.append(item);
    });
    box.append(grid, bar, legend);
  }

  function mode() { return document.querySelector('[name="scan_mode"]:checked')?.value === 'full' ? 'all' : 'manual'; }
  function chosen() { return [...new Set($('profile_names').value.split(/[,;\n]/).map(x => x.trim().toLowerCase()).filter(Boolean))]; }
  function catalog() {
    const p = state.preview; if (!p) return [];
    if (ui.catalogOf !== p) {
      ui.catalogOf = p;
      ui.catalog = [...(p.candidates || []).map(c => ({...c, ok: true})), ...(p.excluded || []).map(c => ({...c, ok: false}))]
        .map(c => ({...c, key: String(c.name).toLowerCase(), text: (c.name + ' ' + niceName(c.name) + ' ' + (c.title || '')).toLowerCase()}))
        .sort((a, b) => a.ok === b.ok ? a.key.localeCompare(b.key, 'es', {numeric: true}) : a.ok ? -1 : 1);
    }
    return ui.catalog;
  }
  function count(family) { const list = (state.preview?.candidates || []); return family === 'all' ? list.length : list.filter(c => (c.families || []).includes(family)).length; }
  function reason(c) {
    const found = (c.eligibility?.reasons || []).map(x => (REASONS.find(([k]) => String(x).includes(k)) || [0, String(x)])[1]);
    return [...new Set(found)].slice(0, 2).join(', ');
  }
  // Las cifras se atenúan hasta que llega la preselección nueva.
  function waiting() { $('uxFacts')?.classList.add('wait'); }
  function setManual(names) {
    const list = [...new Set(names)].slice(0, MAX_MANUAL);
    if (names.length > MAX_MANUAL) toast('Se admiten ' + MAX_MANUAL + ' perfiles como máximo.');
    $('profile_names').value = list.join(', '); $('pilot_limit').value = Math.max(1, list.length);
    updateForm(); drawScope(); if (list.length) { waiting(); queuePreview(); }
  }
  function setScope(key) {
    const full = key !== 'manual';
    document.querySelector('[name="scan_mode"][value="' + (full ? 'full' : 'pilot') + '"]').checked = true;
    if (!full) $('pilot_limit').value = Math.max(1, Math.min(MAX_MANUAL, chosen().length));
    updateForm(); drawScope(); if (full || chosen().length) { waiting(); preview(true); }
  }

  function buildScope(box) {
    const grid = el('div', 'ux-presets');
    for (const [key, name] of SCOPES) {
      const b = el('button', 'ux-preset'); b.type = 'button'; b.dataset.scope = key; b.append(el('b', '', name), el('span'));
      b.addEventListener('click', () => setScope(key)); grid.append(b);
    }
    const pick = el('div', 'ux-pick'); pick.id = 'uxPick';
    const bar = el('div', 'ux-pickbar'), q = el('input'), fam = el('select');
    q.type = 'search'; q.placeholder = 'Buscar: RAE 2822, NACA 64, Boeing…'; q.setAttribute('aria-label', 'Buscar perfil');
    q.addEventListener('input', () => { ui.q = q.value; drawPick(); });
    fam.setAttribute('aria-label', 'Familia');
    for (const [v, t] of [['any', 'Todas las familias'], ['supercritical', 'Supercríticos'], ['symmetric', 'Simétricos']]) fam.append(new Option(t, v));
    fam.addEventListener('change', () => { ui.fam = fam.value; drawPick(); });
    const own = el('button', '', 'Cargar lista propia (14)'), clear = el('button', '', 'Vaciar'); own.type = clear.type = 'button';
    own.title = 'Supercríticos de ala usados en la MD-1'; own.addEventListener('click', () => setManual(WING.split(', '))); clear.addEventListener('click', () => setManual([]));
    bar.append(q, fam, own, clear);
    const list = el('div', 'ux-list'); list.id = 'uxList'; list.setAttribute('role', 'group'); list.setAttribute('aria-label', 'Perfiles del catálogo');
    const note = el('p', 'ux-note'); note.id = 'uxPickNote';
    pick.append(bar, list, note);
    const head = el('p', 'ux-chiphead'); head.id = 'uxChipHead';
    const facts = el('div', 'ux-facts'), chips = el('div', 'ux-chips'); facts.id = 'uxFacts'; chips.id = 'uxChips';
    box.append(el('h2', '', '¿Qué perfiles se calculan?'), el('p', '', 'Cada perfil se calcula en la raíz, el quiebro y la punta. Se puede detener y reanudar.'), grid, pick, facts, head, chips);
  }

  function drawPick() {
    const list = $('uxList'); if (!list) return;
    const words = ui.q.toLowerCase().split(/\s+/).filter(Boolean), sel = new Set(chosen());
    const rows = catalog().filter(c => (ui.fam === 'any' || (c.families || []).includes(ui.fam)) && words.every(w => c.text.includes(w)));
    const top = list.scrollTop, focus = list.contains(document.activeElement) ? document.activeElement.value : null; list.replaceChildren();
    for (const c of rows.slice(0, 150)) {
      const row = el('label', 'ux-row' + (c.ok ? '' : ' off')), box = el('input'); box.type = 'checkbox'; box.value = c.key; box.checked = sel.has(c.key); box.disabled = !c.ok && !box.checked;
      box.addEventListener('change', e => { e.stopPropagation(); const now = chosen(); setManual(box.checked ? [...now, c.key] : now.filter(x => x !== c.key)); });
      const name = el('span', 'n'); name.append(el('b', '', niceName(c.name)), el('small', '', c.title || ''));
      const t = num(c.thickness_ratio), f = num(c.camber_ratio);
      const info = el('span', 'i', t === null ? '' : 't/c ' + fmt(t * 100, 1) + ' % · f/c ' + fmt((f || 0) * 100, 1) + ' %');
      const fit = c.sections || [], tags = (c.families || []).map(x => FAMILY[x]);
      const why = c.ok ? [...tags, fit.length && fit.length < 3 ? 'solo ' + fit.map(x => SECT[x]?.toLowerCase() || x).join(' y ') : ''].filter(Boolean).join(' · ') : 'Fuera de filtros: ' + reason(c);
      row.append(box, name, info, el('span', 'w', why)); list.append(row);
      if (focus === c.key) box.focus({preventScroll: true});
    }
    if (!rows.length) list.append(el('p', 'ux-empty', state.preview ? 'Ningún perfil coincide con la búsqueda.' : 'Cargando el catálogo…'));
    list.scrollTop = top;
    $('uxPickNote').textContent = (rows.length > 150 ? 'Se muestran 150 de ' + integer(rows.length) + '; afinar la búsqueda. ' : '') + 'Los que quedan fuera de filtros se habilitan al ampliar el espesor o la curvatura en el panel de la izquierda.';
  }

  function drawScope() {
    const box = $('uxScope'); if (!box || ui.step !== 3) return;
    if (!box.children.length) buildScope(box);
    const now = mode(), p = state.preview;
    for (const [key, , sub] of SCOPES) {
      const b = box.querySelector('[data-scope="' + key + '"]'), n = key === 'manual' ? chosen().length : p ? count(key) : null;
      b.setAttribute('aria-pressed', String(key === now));
      b.querySelector('span').textContent = (n === null ? '' : integer(n) + (key === 'manual' ? (n === 1 ? ' elegido' : ' elegidos') : n === 1 ? ' perfil' : ' perfiles') + ' · ') + sub;
    }
    $('uxPick').classList.toggle('hidden', now !== 'manual');
    if (now === 'manual') drawPick();
    const facts = $('uxFacts'), chips = $('uxChips'), head = $('uxChipHead'); facts.replaceChildren(); chips.replaceChildren();
    const sel = chosen(), empty = now === 'manual' && !sel.length;
    const add = (v, l) => { const f = el('div', 'ux-fact'); f.append(el('b', '', v), el('span', '', l)); facts.append(f); };
    if (p && !empty) { add(integer(p.planned_count), 'Perfiles'); add(integer(p.total_points), 'Puntos de cálculo'); add(duration(p.estimated_seconds), 'Tiempo aproximado'); add(String(state.baseConfig?.workers || 1), 'Procesos en paralelo'); }
    const names = now === 'manual' ? sel : (p?.planned_profiles || []).map(x => candidateName(x)).filter(Boolean);
    if (names.length && !names.includes(state.selected)) selectProfile(names[0], {});
    for (const n of names.slice(0, 40)) {
      const out = now === 'manual' && p && !catalog().some(c => c.key === n && c.ok), c = el('button', 'ux-chip' + (out ? ' off' : ''), niceName(n)); c.type = 'button';
      c.title = out ? 'Fuera de filtros: no se calcula' : 'Ver geometría'; c.addEventListener('click', () => selectProfile(n, {}));
      const item = el('span', 'ux-chipwrap'); item.append(c);
      if (now === 'manual') { const x = el('button', 'ux-x', '×'); x.type = 'button'; x.setAttribute('aria-label', 'Quitar ' + niceName(n)); x.addEventListener('click', () => setManual(chosen().filter(k => k !== n))); item.append(x); }
      chips.append(item);
    }
    if (names.length > 40) chips.append(el('span', 'ux-more', 'y ' + integer(names.length - 40) + ' más'));
    head.textContent = empty ? 'Marcar en la lista los perfiles que se quieren comparar.' : now === 'manual' ? 'Elegidos (' + sel.length + ')' : 'Incluidos';
    head.classList.toggle('hidden', !empty && !names.length);
  }

  function drawPodium() {
    const box = $('uxPodium'); if (!box) return;
    box.replaceChildren(); box.className = 'ux-podium ux-o2';
    const dirty = rankingDirty();
    for (const [k, title] of Object.entries(SECT)) {
      const rows = state.results.filter(r => r.section === k && metric(r, 'score') !== null).sort((a, b) => metric(b, 'score') - metric(a, 'score'));
      if (!rows.length) continue;
      const w = rows[0], score = metric(w, 'score'), one = new Set(state.results.map(candidateName)).size === 1;
      const b = el('button', 'ux-win'); b.type = 'button'; b.append(el('span', 't', title + (dirty ? ' · pesos sin aplicar' : '')));
      const h = el('div', 'h'), ring = el('div', 'ux-ring'); ring.style.setProperty('--v', one ? 0 : score); ring.append(el('b', '', one ? '—' : fmt(score, 1)));
      const n = el('div'); n.append(el('div', 'n', niceName(candidateName(w))), el('div', 'sub', one ? 'Un solo perfil: sin comparación' : 'Mejor de ' + rows.length + ' perfiles')); h.append(ring, n);
      const dl = el('dl'); for (const [key, label] of [['cd_at_target', 'Cd al Cl objetivo'], ['wave_cd_at_target', 'Cd de onda'], ['cm_abs_at_target', '|Cm|'], ['cl_max_sampled', 'Cl máximo convergido']]) { const v = metric(w, key); if (v !== null) dl.append(el('dt', '', label), el('dd', '', formatMetric(key, v))); }
      b.append(h, dl);
      if (rows.length > 1) b.append(el('div', 'ux-next', rows.slice(1, 3).map((r, i) => (i + 2) + '.º ' + niceName(candidateName(r)) + ' (' + fmt(metric(r, 'score'), 1) + ')').join(' · ')));
      b.addEventListener('click', () => { selectProfile(candidateName(w), w); document.querySelector('.polar-card').scrollIntoView({behavior: 'smooth', block: 'start'}); });
      box.append(b);
    }
    box.classList.toggle('hidden', !box.children.length);
  }

  // Fallidos del cálculo; los descartados por espesor, curvatura o uso no se repiten.
  function failedNames() {
    const out = new Set();
    for (const r of state.results) {
      const filtered = (r.eligibility?.reasons || []).some(x => REASONS.some(([k]) => String(x).includes(k)));
      if (r.success === false || (r.valid === false && !filtered)) out.add(candidateName(r).toLowerCase());
    }
    return [...out].filter(Boolean);
  }
  function retry(names) {
    document.querySelector('[name="scan_mode"][value="pilot"]').checked = true;
    $('resume_case').value = ''; go(3); setManual(names);
    $('uxMeshCard').scrollIntoView({block: 'center'}); $('uxMesh').focus();
    toast('Cambiar la malla o el barrido y pulsar «Calcular perfiles». Se crea un caso nuevo.');
  }

  function applyFilter() {
    document.querySelectorAll('#uxFilter button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.filter === ui.filter)));
    document.querySelectorAll('#resultsBody tr').forEach(tr => { tr.style.display = ui.filter === 'all' || tr.dataset.section === ui.filter ? '' : 'none'; });
  }

  async function openLast() {
    const s = $('savedCase'); if (s.options.length < 2) return;
    s.value = [...s.options].map(o => o.value).filter(Boolean).sort((a, b) => (b.match(/(\d+)$/)?.[1] || 0) - (a.match(/(\d+)$/)?.[1] || 0))[0];
    s.dispatchEvent(new Event('change', {bubbles: true})); go(4); await rescore();
    const best = state.results.filter(r => metric(r, 'score') !== null).sort((a, b) => metric(b, 'score') - metric(a, 'score'))[0];
    if (best) selectProfile(candidateName(best), best);
  }

  function drawBanner() {
    const b = $('uxBanner'); if (!b) return;
    const show = !state.results.length && !state.jobActive && $('savedCase').options.length > 1;
    if (show && !b.children.length) {
      const p = el('p', '', 'Hay calificaciones guardadas de otras sesiones.'), o = el('button', '', 'Abrir la última'); o.type = 'button'; o.addEventListener('click', openLast); b.append(p, o);
    }
    b.classList.toggle('hidden', !show || ui.step !== 1);
  }

  function estimate() {
    const p = state.preview; if (!p) return '';
    const n = num(p.planned_count), s = num(p.estimated_seconds);
    return n === null ? '' : integer(n) + (n === 1 ? ' perfil' : ' perfiles') + (s ? ' · aproximadamente ' + duration(s) : '');
  }

  function drawDock() {
    const d = $('uxDock'); if (!d) return; d.replaceChildren();
    const p = el('p'), add = (text, cls, fn, off) => { const b = el('button', cls, text); b.type = 'button'; b.disabled = !!off; b.addEventListener('click', fn); d.append(b); };
    d.append(p);
    if (state.jobActive) {
      const j = state.data?.job || {}, done = (num(j.completed) || 0) + (num(j.failed) || 0), total = num(j.total) || 0, t = num(j.elapsed_seconds ?? j.elapsed);
      p.append(el('b', '', 'Calculando: ' + done + ' de ' + total + '. '), document.createTextNode(done && t && total > done ? 'Quedan aproximadamente ' + duration(t / done * (total - done)) + '.' : 'Los resultados aparecen a medida que terminan.'));
      if (ui.step !== 4) add('Ver resultados', '', () => go(4));
      add('Detener', 'stop', () => cancel(), state.pending); return;
    }
    const problem = validation();
    if (ui.step === 4) {
      p.textContent = state.results.length ? 'Cambiar los pesos en el paso 2 y volver a puntuar no repite los cálculos.' : 'Todavía no hay resultados.';
      const bad = failedNames();
      if (bad.length) add('Repetir fallidos (' + bad.length + ')', '', () => retry(bad));
      if (state.results.length || $('savedCase').value) add('Volver a puntuar', rankingDirty() ? 'go' : '', () => rescore(), $('rescoreButton').disabled);
      add('Nueva calificación', state.results.length && rankingDirty() ? '' : 'go', () => go(1)); return;
    }
    p.textContent = problem || (ui.step === 3 ? estimate() || 'Calculando la preselección…' : 'Paso ' + ui.step + ' de 4');
    if (ui.step > 1) add('Atrás', '', () => go(ui.step - 1));
    if (ui.step < 3) add('Siguiente', 'go', () => go(ui.step + 1));
    else add('Calcular perfiles', 'go', () => $('configForm').requestSubmit(), problem || !state.connected || state.pending);
  }

  function refresh() { drawBanner(); drawDock(); }

  // Se amplían las funciones base sin duplicar su lógica.
  const wrap = (name, after) => { const base = window[name]; window[name] = function (...a) { const r = base.apply(this, a); after(...a); return r; }; };
  wrap('renderResults', () => { document.querySelectorAll('#resultsBody .result-name').forEach(n => { n.textContent = niceName(n.textContent); }); drawPodium(); applyFilter(); refresh(); });
  wrap('renderJob', () => { if (state.jobActive && !ui.wasActive) go(4); ui.wasActive = state.jobActive; refresh(); });
  wrap('updateForm', () => { drawMesh(); drawAircraft(); drawWeights(); refresh(); });
  wrap('updateWorkload', () => { document.querySelectorAll('#candidateList .profile-chip').forEach(n => { n.textContent = niceName(n.textContent); }); drawDock(); drawScope(); });
  wrap('setConfig', cfg => { fillMesh(cfg || {}); drawAircraft(); refresh(); });
  const baseConfig = window.config;
  // La malla igual a la del avión no se envía: los casos previos siguen siendo reanudables.
  window.config = () => {
    const c = baseConfig(); delete c.profile_family;
    for (const [k] of MESH) { const v = Number($(k).value); if (v === meshRef(k)) delete c[k]; else c[k] = v; }
    return c;
  };
  const baseValidation = window.validation;
  const meshError = () => { const bad = MESH.find(([k]) => !$(k).checkValidity()); return bad ? '«' + bad[1] + '»: de ' + bad[2] + ' a ' + bad[3] + '.' : ''; };
  window.validation = () => baseValidation() || meshError() || (mode() === 'manual' && !chosen().length ? 'Elegir al menos un perfil en el paso 3.' : '');
  const basePreview = window.preview;
  window.preview = async silent => { await basePreview(silent); $('uxFacts')?.classList.remove('wait'); document.querySelectorAll('#candidateList .profile-chip').forEach(n => { n.textContent = niceName(n.textContent); }); drawDock(); drawScope(); };
  const baseSelect = window.selectProfile;
  window.selectProfile = async (name, info) => { const r = await baseSelect(name, info); const t = $('selectedProfile'); if (t.textContent === name) t.textContent = niceName(name); return r; };
  for (const id of ['cl_target_root', 'cl_target_kink', 'cl_target_tip', 'mach', 'altitude_m', 'preset']) $(id).addEventListener('input', drawAircraft);

  layout(); setMode(store('mk2-mode') || 'simple'); go(1); drawAircraft(); applyFilter();
})();
