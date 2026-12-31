// Tablero unificado SECOP I, SECOP II y TVEC. Los datos son un corte: carpeta unificado/.
{
const dash = (() => {
  const base = {anio: '', pl: '', dep: '', mod: '', seg: '', ent: '', med: 'v', pub: ''};
  let par = {...base}, memo = new Map(), pend = false;
  const calcs = {}, dib = {}, avisos = [], arch = {};
  const pedir = (n) => { arch[n] = {status: 'loading'}; fetch(`unificado/${n}.json?v=20261231`).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((d) => { arch[n] = {status: 'ok', data: d}; }).catch(() => { arch[n] = {status: 'error'}; }).then(() => { memo.clear(); todo(); }); return arch[n]; };
  const data = (n) => {
    if (!calcs[n]) return arch[n] || pedir(n);
    if (memo.has(n)) return memo.get(n);
    const e = calcs[n].inputs.map(data), malo = e.find((x) => x.status === 'error') || e.find((x) => x.status !== 'ok');
    const r = malo ? {status: malo.status} : {status: 'ok', data: calcs[n].fn(...e.map((x) => x.data))};
    memo.set(n, r); return r;
  };
  const pinta = (n) => document.querySelectorAll(`[data-draw="${n}"]`).forEach((e) => dib[n](e));
  const todo = () => { if (pend) return; pend = true; setTimeout(() => { pend = false; Object.keys(dib).forEach(pinta); avisos.forEach((f) => f()); }, 0); };
  addEventListener('resize', () => dib.g_ano && pinta('g_ano'));
  return {colors: ['var(--c-uno)', 'var(--c-dos)', 'var(--c-tres)'], calc: (n, o) => { calcs[n] = o; }, data, params: () => par, onData: (f) => { avisos.push(f); todo(); },
    draw: (n, f) => { if (f) { dib[n] = f; todo(); } else pinta(n); }, setParams: (x) => { par = {...par, ...x}; memo.clear(); todo(); }, resetParams: () => { par = {...base}; memo.clear(); todo(); }};
})();
// Cubo: por entidad, filas ordenadas por clave ((((dep*17+año)*4+plataforma)*8+modalidad)*60+segmento UNSPSC). k (diferencias), n y v (miles de pesos) van como enteros varint en base64.
let cuboLeido = null, cuboDe = null;
const leer = (t) => { const s = atob(t), o = []; let x = 0, m = 1; for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); x += (c & 127) * m; if (c & 128) m *= 128; else { o.push(x); x = 0; m = 1; } } return o; };
const abrir = (cubo) => {
  if (cuboDe === cubo.k) return cuboLeido;
  const k = Int32Array.from(leer(cubo.k)), n = Int32Array.from(leer(cubo.n)), v = Float64Array.from(leer(cubo.v));
  for (let e = 0; e < cubo.ent.length; e++) for (let i = cubo.ini[e] + 1; i < cubo.ini[e + 1]; i++) k[i] += k[i - 1];
  cuboDe = cubo.k; cuboLeido = {k, n, v}; return cuboLeido;
};
const iAno = (a, cubo) => (a === '' || a == null ? -1 : +a === 0 ? 0 : cubo.anos.indexOf(+a));
dash.calc('consulta', {
  title: 'Consulta con los filtros elegidos',
  description: 'Suma contratos y valor del resumen según los filtros de la página.',
  inputs: ['cubo'],
  fn: (cubo) => {
    const p = dash.params(), q = (x) => (x === '' || x == null ? -1 : +x);
    const K = abrir(cubo), fa = iAno(p.anio, cubo), fs = q(p.seg), fp = q(p.pl), fd = q(p.dep), fm = q(p.mod), fe = q(p.ent);
    const z = (n) => Array.from({length: n}, () => [0, 0]);
    const ano = cubo.anos.map(() => z(3)), pl = z(3), mod = z(cubo.mod.length), dep = z(cubo.dep.length), seg = z(cubo.seg.length), ent = [], tot = [0, 0];
    let ne = 0;
    const a = fe < 0 ? 0 : fe, b = fe < 0 ? cubo.ent.length : fe + 1;
    for (let e = a; e < b; e++) {
      let en = 0, ev = 0;
      for (let i = cubo.ini[e]; i < cubo.ini[e + 1]; i++) {
        const k = K.k[i], s = k % 60, r1 = (k - s) / 60, m = r1 & 7, pp = (r1 >> 3) & 3, r2 = r1 >> 5, y = r2 % 17, d = (r2 - y) / 17;
        if ((fp >= 0 && pp !== fp) || (fd >= 0 && d !== fd) || (fm >= 0 && m !== fm)) continue;
        if (fs >= 0 && s !== fs) { if (fa < 0 || y === fa) { seg[s][0] += K.n[i]; seg[s][1] += K.v[i]; } continue; }
        const n = K.n[i], v = K.v[i];
        ano[y][pp][0] += n; ano[y][pp][1] += v;
        if (fa >= 0 && y !== fa) continue;
        en += n; ev += v; seg[s][0] += n; seg[s][1] += v;
        pl[pp][0] += n; pl[pp][1] += v; mod[m][0] += n; mod[m][1] += v; dep[d][0] += n; dep[d][1] += v;
      }
      if (en) { ne++; tot[0] += en; tot[1] += ev; ent.push([e, en, ev]); }
    }
    return {ano, pl, mod, dep, seg, ent, tot, ne};
  },
});
dash.calc('totales', {
  title: 'Totales', description: 'Contratos, valor, entidades y parte directa con los filtros elegidos.', inputs: ['consulta', 'cubo'],
  fn: (r, cubo) => [{contratos: r.tot[0], valor_pesos: r.tot[1] * 1000, entidades: r.ne, porcentaje_directa: r.tot[1] ? 100 * r.mod[cubo.mod.indexOf('Contratación directa')][1] / r.tot[1] : null}],
});
dash.calc('por_ano', {
  title: 'Por año y plataforma', description: 'No aplica el filtro de año, para que se vea la serie completa.', inputs: ['consulta', 'cubo'],
  fn: (r, cubo) => cubo.anos.map((a, i) => ({ano: i ? a : 'Antes', contratos_secop_1: r.ano[i][0][0], contratos_secop_2: r.ano[i][1][0], contratos_tvec: r.ano[i][2][0], valor_secop_1: r.ano[i][0][1] * 1000, valor_secop_2: r.ano[i][1][1] * 1000, valor_tvec: r.ano[i][2][1] * 1000})).filter((x, i) => i || x.contratos_secop_1 + x.contratos_secop_2 + x.contratos_tvec),
});
dash.calc('por_plataforma', {title: 'Por plataforma', description: 'Con los filtros elegidos.', inputs: ['consulta', 'cubo'],
  fn: (r, cubo) => cubo.pl.map((x, i) => ({id: i, nombre: x, contratos: r.pl[i][0], valor: r.pl[i][1] * 1000}))});
dash.calc('por_modalidad', {title: 'Por modalidad', description: 'Con los filtros elegidos.', inputs: ['consulta', 'cubo'],
  fn: (r, cubo) => cubo.mod.map((x, i) => ({id: i, nombre: x, contratos: r.mod[i][0], valor: r.mod[i][1] * 1000}))});
dash.calc('por_unspsc', {title: 'Por categoría UNSPSC', description: 'Segmentos del clasificador de bienes y servicios, con los filtros elegidos. No aplica el propio filtro de categoría.', inputs: ['consulta', 'cubo'],
  fn: (r, cubo) => cubo.seg.map((x, i) => ({id: i, codigo: x[0], nombre: x[1], contratos: r.seg[i][0], valor: r.seg[i][1] * 1000}))});
dash.calc('familias_unspsc', {title: 'Familias UNSPSC', description: 'Familias de la categoría elegida en SECOP I y II. Aplica año y plataforma.', inputs: ['unspsc', 'cubo'],
  fn: (u, cubo) => {
    const p = dash.params(), fa = iAno(p.anio, cubo), m = new Map();
    if (p.seg === '' || p.seg == null) return [];
    for (const [f, s, y, pl, n, v] of u.r) {
      if (s !== +p.seg || (fa >= 0 && y !== fa) || (p.pl !== '' && p.pl != null && pl !== +p.pl)) continue;
      const t = m.get(f) || [0, 0]; t[0] += n; t[1] += v; m.set(f, t);
    }
    return [...m].map(([f, [n, v]]) => ({id: f, codigo: u.fam[f][0], nombre: u.fam[f][1], contratos: n, valor: v * 1e6}));
  }});
dash.calc('por_departamento', {title: 'Por departamento', description: 'Con los filtros elegidos.', inputs: ['consulta', 'cubo'],
  fn: (r, cubo) => cubo.dep.map((x, i) => ({id: i, nombre: x, contratos: r.dep[i][0], valor: r.dep[i][1] * 1000}))});
dash.calc('por_entidad', {title: 'Por entidad', description: 'Las 500 entidades con mayor valor y las 500 con más contratos, con los filtros elegidos.', inputs: ['consulta', 'cubo'],
  fn: (r, cubo) => {
    const s = new Map();
    for (const j of [2, 1]) r.ent.slice().sort((a, b) => b[j] - a[j]).slice(0, 500).forEach((x) => s.set(x[0], x));
    return [...s.values()].map(([e, n, v]) => ({id: e, nombre: cubo.ent[e][0], nit: cubo.ent[e][1], departamento: cubo.dep[cubo.ent[e][2]], contratos: n, valor: v * 1000}));
  }});
dash.calc('contratistas_general', {title: 'Contratistas', description: 'Los 12 de mayor valor para el año, la plataforma y el departamento elegidos, o para el año y la categoría UNSPSC.', inputs: ['proveedores'],
  fn: (prov) => {
    const p = dash.params(), s = (x) => (x == null ? '' : x);
    return ((prov.l[s(p.seg) !== '' ? `s${p.seg}|${s(p.anio)}` : `${s(p.pl)}|${s(p.anio)}|${s(p.dep)}`] || [[], []])[p.pub ? 1 : 0]).map(([i, ne, n, v], id) => ({id, nombre: prov.pr[i][0], nit: prov.pr[i][1], entidades: ne, contratos: n, valor: v * 1e6}));
  }});
dash.calc('contratistas_entidad', {title: 'Contratistas de la entidad', description: 'Los 8 de mayor valor con la entidad elegida, sumando todos los años y plataformas.', inputs: ['entidad_proveedores'],
  fn: (ep) => {
    const p = dash.params();
    return (p.ent === '' || p.ent == null ? [] : ep.e[+p.ent]).map(([i, n, v], id) => ({id, nombre: ep.pr[i][0], nit: ep.pr[i][1], contratos: n, valor: v * 1e6}));
  }});

const P = () => dash.params(), hay = (x) => x !== '' && x != null;
const col = (i) => dash.colors[i];
const nf = (x, d = 0) => { const [a, b] = Math.abs(x).toFixed(d).split('.'); return (x < 0 ? '-' : '') + a.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + (b && +b ? ',' + b.replace(/0+$/, '') : ''); };
const pesos = (x) => (x >= 1e12 ? `$${nf(x / 1e12, x >= 1e14 ? 0 : 1)} ${x < 1.05e12 ? 'billón' : 'billones'}` : x >= 1e9 ? `$${nf(x / 1e6)} mill.` : x >= 1e6 ? `$${nf(x / 1e6, 1)} mill.` : `$${nf(x)}`);
const grande = (x) => (x >= 1e15 ? '$' + nf(x / 1e12) + ' billones' : pesos(x));
const med = () => (P().med === 'n' ? 'contratos' : 'valor');
const fm = (x) => (med() === 'valor' ? pesos(x) : nf(x));
const el = (t, c, s) => { const e = document.createElement(t); if (c) e.className = c; if (s != null) e.textContent = s; return e; };
const estado = (e, st) => { e.replaceChildren(el('p', 'nota', st === 'error' ? 'No se pudieron cargar estos datos. Recarga la página.' : 'Cargando…')); };
const norm = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

['0', '1', '2'].forEach((i) => document.querySelectorAll('.c' + i).forEach((e) => { e.style.background = col(+i); }));

// ---- texto y cifras
const cifra = (name, f) => dash.draw(name, (e) => { const g = dash.data('totales'); e.textContent = g.status === 'ok' && g.data.length ? f(g.data[0]) : '—'; });
cifra('t_v', (r) => pesos(r.valor_pesos)); cifra('t_n', (r) => nf(r.contratos)); cifra('t_e', (r) => nf(r.entidades));
cifra('t_d', (r) => (r.porcentaje_directa == null ? '—' : nf(r.porcentaje_directa, 1) + ' %'));
dash.draw('alcance', (e) => {
  const g = dash.data('cubo'), p = P(); if (g.status !== 'ok') { e.textContent = '—'; return; }
  const c = g.data, t = [];
  t.push(hay(p.ent) ? c.ent[+p.ent][0] : 'Todas las entidades');
  if (hay(p.dep)) t.push(c.dep[+p.dep]); if (hay(p.pl)) t.push(c.pl[+p.pl]); if (hay(p.mod)) t.push(c.mod[+p.mod].toLowerCase()); if (hay(p.seg)) t.push(c.seg[+p.seg][1].toLowerCase());
  t.push(hay(p.anio) ? (+p.anio ? `año ${p.anio}` : 'antes de 2012') : `${c.anos[1]} a ${c.anos.at(-1)}`);
  e.textContent = t.join(', ');
});

// ---- filtros
const lista = (name, param, todos, ops) => dash.draw(name, (s) => {
  const g = dash.data('cubo');
  s.replaceChildren(new Option(todos, ''), ...(g.status === 'ok' ? ops(g.data) : []).map(([t, v]) => new Option(t, v)));
  s.value = hay(P()[param]) ? String(P()[param]) : '';
  s.onchange = () => dash.setParams({[param]: s.value});
});
lista('f_anio', 'anio', 'Todos los años', (c) => c.anos.slice().reverse().map((a) => (typeof a === 'number' ? [a, a] : ['Antes de 2012 (transporte vigente)', 0])));
lista('f_pl', 'pl', 'Las tres', (c) => c.pl.map((x, i) => [x, i]));
lista('f_dep', 'dep', 'Todo el país', (c) => c.dep.map((x, i) => [x, i]));
lista('f_seg', 'seg', 'Todas', (c) => c.seg.map((x, i) => [(x[0] ? x[0] + ' ' : '') + x[1], i]));
lista('f_mod', 'mod', 'Todas', (c) => c.mod.map((x, i) => [x, i]));
document.querySelectorAll('.med').forEach((b) => b.addEventListener('click', () => dash.setParams({med: b.dataset.med})));
let texto = '', indice = null;
const elegir = (id) => { texto = ''; document.querySelectorAll('#busca').forEach((i) => { i.value = ''; }); dash.setParams({ent: String(id)}); dash.draw('sug'); };
document.querySelectorAll('#busca').forEach((i) => i.addEventListener('input', () => { texto = i.value; dash.draw('sug'); }));
document.querySelectorAll('#limpiar').forEach((b) => b.addEventListener('click', () => { texto = ''; document.querySelectorAll('#busca').forEach((i) => { i.value = ''; }); dash.resetParams(); dash.draw('sug'); }));
document.querySelectorAll('#publicas').forEach((b) => b.addEventListener('click', () => dash.setParams({pub: P().pub ? '' : '1'})));
let todosDep = false, todosSeg = false;
document.querySelectorAll('#masseg').forEach((b) => b.addEventListener('click', () => { todosSeg = !todosSeg; b.setAttribute('aria-pressed', todosSeg); dash.draw('l_seg'); }));
document.querySelectorAll('#masdep').forEach((b) => b.addEventListener('click', () => { todosDep = !todosDep; b.setAttribute('aria-pressed', todosDep); dash.draw('l_dep'); }));
dash.onData(() => {
  document.querySelectorAll('.med').forEach((b) => b.setAttribute('aria-pressed', (P().med === 'n' ? 'n' : 'v') === b.dataset.med));
  document.querySelectorAll('#publicas').forEach((b) => { b.setAttribute('aria-pressed', !!P().pub); b.hidden = hay(P().ent); });
});
dash.draw('sug', (u) => {
  const g = dash.data('cubo'); u.replaceChildren(); if (g.status !== 'ok') return;
  const c = g.data, p = P();
  const linea = (t, sub, f) => { const li = el('li'), b = el('button', '', t); b.type = 'button'; if (sub) { b.append(el('br'), el('small', '', sub)); } b.onclick = f; li.append(b); u.append(li); };
  if (texto.trim().length < 2) { if (hay(p.ent)) linea(c.ent[+p.ent][0], 'Entidad elegida. Toca para quitarla.', () => { dash.setParams({ent: ''}); }); return; }
  if (!indice || indice.length !== c.ent.length) indice = c.ent.map((x) => ' ' + norm(x[0] + ' ' + x[1] + ' ' + (x[3] || '')).replace(/[^a-z0-9ñ]+/g, ' '));
  const w = norm(texto).split(/[^a-z0-9ñ]+/).filter(Boolean), r = [];
  for (let i = 0; i < indice.length && r.length < 30; i++) if (w.every((x) => indice[i].includes(' ' + x))) r.push(i);
  if (!r.length) { const li = el('li', '', 'Ninguna entidad coincide. Prueba con menos palabras.'); li.style.padding = '10px 12px'; u.append(li); return; }
  r.forEach((i) => linea(c.ent[i][0], [c.dep[c.ent[i][2]], c.ent[i][1] && 'NIT ' + c.ent[i][1]].filter(Boolean).join(', '), () => elegir(i)));
});

// ---- listas con barras
const barras = (name, src, o = {}) => dash.draw(name, (box) => {
  const s = typeof src === 'function' ? src() : src, g = dash.data(s);
  if (g.status !== 'ok') { estado(box, g.status); return; }
  const f = med(), todo = d3.sum(g.data, (r) => r[f]);
  let rows = g.data.filter((r) => r.contratos > 0).sort((a, b) => b[f] - a[f]);
  const max = rows.length ? Math.max(1, rows[0][f]) : 1;
  rows = rows.slice(0, o.n ? o.n() : 99); box.replaceChildren();
  if (!rows.length && name === 'l_fam') return;
  if (!rows.length) { box.append(el('p', 'nota', 'Sin contratos con estos filtros.')); return; }
  rows.forEach((r) => {
    const b = el(o.param ? 'button' : 'div', 'fila'); if (o.param) { b.type = 'button'; const on = String(P()[o.param] ?? '') === String(r.id); b.setAttribute('aria-pressed', on); b.onclick = () => dash.setParams({[o.param]: on ? '' : String(r.id)}); }
    const v = el('span', 'vl', fm(r[f])); v.dataset.source = s; v.dataset.field = f; v.dataset.where = 'id=' + r.id;
    const br = el('span', 'br'), i = el('i'); i.style.width = Math.max(0.6, 100 * r[f] / max) + '%'; i.style.background = o.color ? o.color(r) : col(0); br.append(i);
    b.append(el('span', 'nm', (o.cod && r.codigo ? r.codigo + ' ' : '') + r.nombre), v, br, el('small', '', o.sub(r, todo, f)));
    box.append(b);
  });
});
const otro = (r, f) => (f === 'valor' ? `${nf(r.contratos)} ${r.contratos === 1 ? 'contrato' : 'contratos'}` : pesos(r.valor));
const parte = (r, t, f) => `${nf(t ? 100 * r[f] / t : 0, 1)} %, ${otro(r, f)}`;
barras('l_pl', 'por_plataforma', {param: 'pl', color: (r) => col(r.id), sub: parte});
barras('l_mod', 'por_modalidad', {param: 'mod', sub: parte});
barras('l_seg', 'por_unspsc', {param: 'seg', n: () => (todosSeg ? 99 : 12), cod: true, sub: parte});
barras('l_fam', 'familias_unspsc', {n: () => 10, cod: true, sub: parte});
dash.draw('h_fam', (e) => { const g = dash.data('cubo'), p = P(); e.textContent = g.status === 'ok' && hay(p.seg) ? 'Dentro de «' + g.data.seg[+p.seg][1] + '»' : 'Detalle por familia'; });
dash.draw('n_fam', (e) => { const p = P(); e.textContent = !hay(p.seg) ? 'Elige una categoría de la lista para ver qué se compró dentro de ella.' : 'Familias en SECOP I y II. Aplica año y plataforma; los demás filtros no aplican a esta lista.'; });
barras('l_dep', 'por_departamento', {param: 'dep', sub: parte, n: () => (todosDep ? 99 : 8)});
barras('l_ent', 'por_entidad', {param: 'ent', n: () => 12, sub: (r, t, f) => `${r.departamento}, ${otro(r, f)}`});
barras('l_prov', () => (hay(P().ent) ? 'contratistas_entidad' : 'contratistas_general'), {sub: (r, t, f) => [r.nit && 'NIT ' + r.nit, otro(r, f), r.entidades && `${nf(r.entidades)} ${r.entidades === 1 ? 'entidad' : 'entidades'}`].filter(Boolean).join(', ')});
dash.draw('n_prov', (e) => {
  const p = P();
  e.textContent = hay(p.ent) ? 'Los 8 de mayor valor con la entidad elegida, sumando todos los años y plataformas. Los demás filtros no aplican a esta lista.' : (hay(p.seg) ? 'Aplica año y categoría UNSPSC; plataforma y departamento no aplican.' : 'Aplica año, plataforma y departamento.') + (hay(p.mod) ? ' El filtro de modalidad no aplica a esta lista.' : '') + (p.pub ? '' : ' Sin entidades públicas ni fiducias.');
});

// ---- gráfica por año
const vAno = (r) => (r.ano === 'Antes' ? '0' : String(r.ano));
dash.draw('g_ano', (box) => {
  const g = dash.data('por_ano'); if (g.status !== 'ok') { estado(box, g.status); return; }
  const f = med(), ks = ['secop_1', 'secop_2', 'tvec'].map((x) => f + '_' + x), D = g.data, W = Math.max(280, box.clientWidth), H = 270, L = 46, B = 26, T = 22;
  const max = d3.max(D, (r) => d3.sum(ks, (k) => r[k])) || 1, y = d3.scaleLinear([0, max], [H - B, T]).nice(4), x = d3.scaleBand(D.map((r) => r.ano), [L, W - 2]).padding(0.22), sel = P().anio;
  const div = f === 'valor' ? (max >= 1e12 ? 1e12 : max >= 1e9 ? 1e9 : 1e6) : (max >= 2e6 ? 1e6 : max >= 5e3 ? 1e3 : 1);
  const uni = f === 'valor' ? {1e12: 'Billones de pesos', 1e9: 'Miles de millones de pesos', 1e6: 'Millones de pesos'}[div] : {1e6: 'Millones de contratos', 1e3: 'Miles de contratos', 1: 'Contratos'}[div];
  box.replaceChildren(); const s = d3.select(box).append('svg').attr('height', H).attr('viewBox', `0 0 ${W} ${H}`).attr('role', 'img').attr('aria-label', 'Barras apiladas por año y plataforma, de ' + D[0].ano + ' a ' + D.at(-1).ano);
  s.append('text').attr('x', 0).attr('y', 12).text(uni);
  y.ticks(4).forEach((t) => { s.append('line').attr('x1', L).attr('x2', W).attr('y1', y(t)).attr('y2', y(t)).style('stroke', 'var(--cds-chart-grid)'); s.append('text').attr('x', L - 6).attr('y', y(t) + 4).attr('text-anchor', 'end').text(nf(t / div, 1)); });
  const tip = el('div', 'tip'); tip.hidden = true;
  const cada = x.step() < 34 ? 2 : 1;
  D.forEach((r, i) => {
    const gg = s.append('g').style('opacity', hay(sel) && String(sel) !== vAno(r) ? 0.35 : 1); let a = 0;
    ks.forEach((k, j) => { gg.append('rect').attr('x', x(r.ano)).attr('width', x.bandwidth()).attr('y', y(a + r[k])).attr('height', Math.max(0, y(a) - y(a + r[k]))).style('fill', col(j)); a += r[k]; });
    if ((D.length - 1 - i) % cada === 0) s.append('text').attr('x', x(r.ano) + x.bandwidth() / 2).attr('y', H - 8).attr('text-anchor', 'middle').text(r.ano === 'Antes' ? (W < 520 ? '…' : 'Antes') : W < 520 ? '’' + String(r.ano).slice(2) : r.ano);
    const zona = el('button', 'zona'); zona.type = 'button'; zona.setAttribute('aria-label', `${r.ano}: ${fm(a)}`); zona.setAttribute('aria-pressed', String(sel) === vAno(r));
    Object.assign(zona.style, {left: x(r.ano) - x.step() * 0.11 + 'px', width: x.step() + 'px'}); box.append(zona);
    const ver = () => {
      tip.replaceChildren(el('b', '', r.ano === 'Antes' ? 'Antes de 2012, transporte vigente' : r.ano), ...['SECOP I', 'SECOP II', 'TVEC'].map((n, j) => el('div', '', `${n}: ${fm(r[ks[j]])}`)), el('div', '', 'Total: ' + fm(a)));
      tip.hidden = false; tip.style.top = '24px'; tip.style.left = Math.max(0, Math.min(W - 220, x(r.ano) < W / 2 ? x(r.ano) + x.step() : x(r.ano) - 224)) + 'px';
    };
    ['pointerenter', 'focus'].forEach((t) => zona.addEventListener(t, ver)); ['pointerleave', 'blur'].forEach((t) => zona.addEventListener(t, () => { tip.hidden = true; }));
    zona.addEventListener('click', () => dash.setParams({anio: String(sel) === vAno(r) ? '' : vAno(r)}));
  });
  box.append(tip);
});

// ---- tablas de limpieza
const tabla = (name, src, celdas) => dash.draw(name, (tb) => {
  const g = dash.data(src); tb.replaceChildren(); if (g.status !== 'ok') return;
  g.data.forEach((r) => { const tr = el('tr'); celdas(r).forEach(([t, n]) => tr.append(el('td', n ? 'num' : '', t))); tr.dataset.key = r.motivo ?? r.id; tb.append(tr); });
});
tabla('tb_lim', 'limpieza', (r) => [[r.motivo], [nf(+r.registros), 1], [pesos(+r.valor_registrado), 1], [pesos(+r.valor_sumado), 1]]);
tabla('tb_gra', 'grandes', (r) => [[r.fecha], [r.entidad], [r.contratista], [r.plataforma], [pesos(+r.valor), 1]]);

}
