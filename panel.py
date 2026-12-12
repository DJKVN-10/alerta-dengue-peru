"""Panel editorial del semáforo (HTML + SVG autónomo, sin internet) para una semana y un modelo.
Basado en el diseño 1600×900; se escala al ancho disponible. Lo usa la pestaña "Semáforo" del tablero.
"""
import functools
import html
import math
import pathlib
import pandas as pd

import vistas as V

CSS = (pathlib.Path(__file__).parent / 'panel.css').read_text()
EXTRA_CSS = """
:root{--epi:#7a1621;--ale:#e5484d}
.pv.alerta{stroke:#1D2129;stroke-width:2.6;stroke-dasharray:6 3;animation:pulso 1.6s ease-in-out infinite}
@keyframes pulso{50%{stroke-width:4.5;opacity:.78}}
.badge.nueva{color:#fff;background:var(--ale);border-radius:4px;padding:1px 6px;font-size:11px}
.badge.curso{color:#fff;background:var(--epi);border-radius:4px;padding:1px 6px;font-size:11px}
.lscale5{display:grid;grid-template-columns:repeat(5,1fr);gap:2px}.lscale5 span{height:12px;border-radius:2px}
.lticks5{display:grid;grid-template-columns:repeat(5,1fr);font-size:10.5px;text-align:center;margin-top:2px;line-height:1.1}
.big.cero{color:var(--ink3)}
.headline .epi{display:block;margin-top:4px;font-size:15px;color:var(--ink2)}
.headline .epi b{color:var(--epi)}
.vacio{font-size:15px;color:var(--ink2);padding:30px 6px}
html,body{overflow:hidden}
.headline p{font-size:19px}.headline .sub{display:block;font-size:15px;margin-top:2px}
.ev b{white-space:nowrap}
.nm{line-height:1.2}.nm .dp{margin-top:1px}.nm .dp .badge{padding:0 4px;font-size:10px;margin:0 4px 0 0;line-height:1.35;vertical-align:1px}.locwrap small{display:none}
"""
LON0, LON1, LAT0, LAT1 = -83.4, -69.9, -10.95, 0.15
KX = math.cos(math.radians(5.5))
MW = 720
SC = MW / ((LON1 - LON0) * KX)
MH = round((LAT1 - LAT0) * SC)
VAR = {'EPIDEMIA': 'var(--epi)', 'ALERTA': 'var(--ale)', 'NARANJA': 'var(--na)', 'AMARILLO': 'var(--am)', 'VERDE': 'var(--ve)'}


def pj(lon, lat):
    return ((lon - LON0) * KX * SC, (LAT1 - lat) * SC)


def _polys(g):
    return [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']


def _path(g, f=pj, prec=1):
    out = []
    for poly in _polys(g):
        for ring in poly:
            pts, last = [], None
            for lon, lat in ring:
                x, y = f(lon, lat)
                p = (round(x, prec), round(y, prec))
                if p != last:
                    pts.append(p); last = p
            if len(pts) >= 3:
                out.append('M' + 'L'.join(f'{x:g},{y:g}' for x, y in pts) + 'Z')
    return ''.join(out)


@functools.lru_cache(maxsize=1)
def _geometria(geo_json_id, provs):
    """Trayectos SVG precalculados (contexto, provincias de estudio, centroides, mapa localizador)."""
    geo = _GEO[geo_json_id]
    ctx, est, cent, loc = [], {}, {}, []
    LS = 4.2
    pjl = lambda lon, lat: ((lon + 81.4) * LS, (0.1 - lat) * LS)
    for ft in geo['features']:
        pid, g = ft['properties']['FIRST_IDPR'], ft['geometry']
        xs = [c[0] for poly in _polys(g) for r in poly for c in r]; ys = [c[1] for poly in _polys(g) for r in poly for c in r]
        loc.append(f'<path d="{_path(g, pjl, 0)}" class="{"lon" if pid in provs else "loff"}"/>')
        if max(xs) < LON0 or min(xs) > LON1 or max(ys) < LAT0 or min(ys) > LAT1:
            continue
        if pid in provs:
            est[pid] = _path(g); cent[pid] = pj(sum(xs) / len(xs), sum(ys) / len(ys))
        else:
            ctx.append(f'<path d="{_path(g)}"/>')
    rx0, ry0 = pjl(LON0, LAT1); rx1, ry1 = pjl(LON1, LAT0)
    locator = (f'<svg class="locator" viewBox="-2 -2 {13.4 * LS:.0f} {18.8 * LS:.0f}" width="62">' + ''.join(loc) +
               f'<rect x="{rx0:.1f}" y="{ry0:.1f}" width="{rx1 - rx0:.1f}" height="{ry1 - ry0:.1f}" class="lrect"/></svg>')
    return ''.join(ctx), est, cent, locator


_GEO = {}
SEA = {'2401': ('Tumbes', -3.55), '2006': ('Sullana', -4.45), '2005': ('Paita', -4.95), '2001': ('Piura', -5.45),
       '1401': ('Chiclayo', -6.75), '1301': ('Trujillo', -8.05)}
IN = {'2004': ('Morropón', 14, -6), '1601': ('Maynas (Iquitos)', 10, 4), '1602': ('Alto Amazonas', 10, -6),
      '2209': ('San Martín (Tarapoto)', 12, 6), '2501': ('Coronel Portillo (Pucallpa)', 12, 4)}


def panel_html(S, geo, enso, modelo, t):
    _GEO[id(geo)] = geo
    s = S[S.modelo == modelo]
    w = s[s.t == t].copy()
    prev = s[s.t == t - 1].set_index('prov').estado
    w['prev'] = w.prov.map(prev)
    w['ratio'] = w.pron_4 / w.umbral_4
    w['nom'] = w.provincia.map(V.nom); w['dep'] = w.departamento.map(V.nom)
    r0 = w.iloc[0]
    obj4 = r0.inicio + pd.Timedelta(weeks=4)
    ctx, est, cent, locator = _geometria(id(geo), tuple(sorted(w.prov)))
    by = w.set_index('prov')

    # ---------- mapa ----------
    act = []
    for pid, d in est.items():
        r = by.loc[pid]
        tip = (f"{r.nom} ({r.dep}) · {V.NOMBRE_E[r.estado]}: {V.TEXTO_E[r.estado]} · hoy {r.casos_actuales:.0f} casos "
               f"(umbral {r.umbral_hoy:.0f}) · pronóstico a 4 sem {r.pron_4:.0f} (umbral {r.umbral_4:.0f})")
        cls = 'pv alerta' if r.estado == 'ALERTA' else 'pv'
        act.append(f'<path class="{cls}" d="{d}" fill="{VAR[r.estado]}"><title>{html.escape(tip)}</title></path>')
    labels = []
    tx = pj(-81.75, 0)[0]
    for pid, (tt, la) in SEA.items():
        if pid not in cent: continue
        x, y = cent[pid]; ty = pj(0, la)[1]
        labels.append(f'<polyline points="{tx + 4:.1f},{ty:.1f} {tx + 14:.1f},{ty:.1f} {x:.1f},{y:.1f}" class="lead"/>'
                      f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.8" class="dot"/>'
                      f'<text x="{tx:.1f}" y="{ty + 5:.1f}" text-anchor="end" class="lbl">{tt}</text>')
    for pid, (tt, dx, dy) in IN.items():
        if pid not in cent: continue
        x, y = cent[pid]
        labels.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.8" class="dot"/>'
                      f'<text x="{x + dx:.1f}" y="{y + dy + 5:.1f}" class="lbl">{tt}</text>')
    paises = ''.join(f'<text x="{pj(lo, la)[0]:.0f}" y="{pj(lo, la)[1]:.0f}" class="{"mar" if n.startswith("O") else "pais"}">{n}</text>'
                     for n, lo, la in [('ECUADOR', -78.6, -1.3), ('BRASIL', -70.9, -6.5),
                                       ('Océano Pacífico', -82.6, -2.2)])
    mapa = (f'<svg viewBox="0 0 {MW} {MH}" class="map" role="img" aria-label="Mapa del semáforo por provincia">'
            f'<g class="ctx">{ctx}</g><g>{"".join(act)}</g><g>{paises}</g><g>{"".join(labels)}</g></svg>')

    # ---------- titular y cambios ----------
    n = w.estado.value_counts().reindex(V.ESTADOS, fill_value=0)
    nuevas = w[w.estado == 'ALERTA'].sort_values('ratio', ascending=False)
    if len(nuevas):
        nombres = ', '.join(nuevas.nom.head(4)) + (f' y {len(nuevas) - 4} más' if len(nuevas) > 4 else '')
        big = f'<span class="big">{len(nuevas)}</span>'
        frase = (f'<p>alerta{"s" if len(nuevas) > 1 else ""} nueva{"s" if len(nuevas) > 1 else ""}: hoy tranquila{"s" if len(nuevas) > 1 else ""}, '
                 f'superaría{"n" if len(nuevas) > 1 else ""} su <b>umbral de epidemia</b> hacia el <b>{V.fecha(obj4)}</b>.'
                 f'<span class="sub">{nombres}.</span>')
    else:
        big = '<span class="big cero">0</span>'
        frase = '<p><b>Sin alertas nuevas</b> esta semana: ninguna provincia tranquila superaría su umbral en 4 semanas.'
    frase += f'<span class="epi">Además, <b>{n["EPIDEMIA"]}</b> provincias ya están <b>en epidemia</b> (superan su umbral hoy).</span></p>'
    seg = ''.join(f'<div class="seg" style="flex:{n[k]};background:{VAR[k]}"></div>' for k in V.ESTADOS if n[k])
    leyenda = ''.join(f'<span><i style="background:{VAR[k]}"></i><b>{n[k]}</b> {V.NOMBRE_E[k].lower()}</span>' for k in V.ESTADOS)
    cambios = []
    for etiqueta, cond, cls in (('▲ Nuevas alertas', (w.estado == 'ALERTA') & (w.prev != 'ALERTA'), 'up'),
                                ('▲ Entraron en epidemia', (w.estado == 'EPIDEMIA') & (w.prev != 'EPIDEMIA'), 'up'),
                                ('▼ Salieron de epidemia', (w.estado != 'EPIDEMIA') & (w.prev == 'EPIDEMIA'), 'dn')):
        x = w[cond & w.prev.notna()]
        if len(x):
            cambios.append(f'<div><span class="{cls}">{etiqueta}</span> {", ".join(x.nom.head(5))}'
                           f'{f" y {len(x) - 5} más" if len(x) > 5 else ""}</div>')
    cambios = ''.join(cambios) or '<div>Sin cambios de estado respecto a la semana anterior.</div>'

    # ---------- ranking ----------
    epis = w[w.estado == 'EPIDEMIA'].sort_values('pron_4', ascending=False)
    top = pd.concat([nuevas, epis]).head(12)
    LX1 = 222; lmin, lmax = math.log10(3), math.log10(max(400, top.pron_4.max() * 1.2 if len(top) else 400))
    lx = lambda v: (math.log10(max(v, 3)) - lmin) / (lmax - lmin) * LX1
    filas = []
    for i, r in enumerate(top.itertuples(), 1):
        badge = '<span class="badge nueva">NUEVA</span>' if r.estado == 'ALERTA' else '<span class="badge curso">EN CURSO</span>'
        ux, px = lx(r.umbral_4), lx(r.pron_4); col = VAR[r.estado]
        bar = (f'<svg class="bul" viewBox="0 0 {LX1 + 8} 22" width="{LX1 + 8}" height="22">'
               f'<line x1="0" x2="{LX1}" y1="11" y2="11" class="trk"/>'
               f'<line x1="{ux:.1f}" x2="{px:.1f}" y1="11" y2="11" stroke="{col}" stroke-width="6" stroke-linecap="round"/>'
               f'<line x1="{ux:.1f}" x2="{ux:.1f}" y1="3" y2="19" class="umb"/>'
               f'<circle cx="{px:.1f}" cy="11" r="6" fill="{col}" stroke="var(--card)" stroke-width="2"/></svg>')
        filas.append(f'<div class="row"><div class="rk">{i}</div>'
                     f'<div class="nm"><b>{r.nom}</b><span class="dp">{badge} {r.dep}</span></div>'
                     f'<div class="bx">{bar}</div>'
                     f'<div class="vv"><b>{r.pron_4:,.0f}</b><span> / {r.umbral_4:,.0f}</span></div>'
                     f'<div class="xx">×{r.ratio:.1f}</div></div>'.replace(',', ' '))
    if not filas:
        filas = ['<div class="vacio">Ninguna provincia en alerta ni en epidemia esta semana.</div>']
    resto = len(nuevas) + len(epis) - len(top)
    eje = ''.join(f'<span style="left:{lx(v):.0f}px">{v}</span>' for v in (5, 10, 50, 100, 300, 1000) if lx(v) <= LX1)

    # ---------- El Niño (mes de la semana elegida y contexto 2026) ----------
    e = enso.copy(); e['f'] = pd.to_datetime(dict(year=e.anio, month=e.mes, day=1))
    ref = pd.Timestamp(r0.inicio.year, r0.inicio.month, 1)
    ven = e[(e.f > ref - pd.DateOffset(months=18)) & (e.f <= ref)].reset_index(drop=True)
    cur = float(ven.nino12_anom.iloc[-1]) if len(ven) else float('nan')
    EW, EH, y0_, y1_ = 200, 46, -2.5, 5.5
    ey = lambda v: EH - (v - y0_) / (y1_ - y0_) * EH
    pts = ' '.join(f'{i / max(len(ven) - 1, 1) * EW:.1f},{ey(v):.1f}' for i, v in enumerate(ven.nino12_anom))
    spark = (f'<svg viewBox="-2 -4 {EW + 4} {EH + 8}" width="{EW + 4}" height="{EH + 8}" class="spark">'
             f'<line x1="0" x2="{EW}" y1="{ey(0):.1f}" y2="{ey(0):.1f}" class="zero"/>'
             f'<line x1="0" x2="{EW}" y1="{ey(1):.1f}" y2="{ey(1):.1f}" class="nino"/>'
             f'<polyline points="{pts}" class="sl"/><circle cx="{EW}" cy="{ey(cur):.1f}" r="3.5" class="sd"/></svg>')
    ult = e.iloc[-1]

    acciones = ''.join(f'<div class="a"><i style="background:{VAR[k]}"></i><div><b>{V.NOMBRE_E[k]}</b>'
                       f'<p>{V.ACCION_E[k]}</p></div></div>' for k in V.ESTADOS)
    ley5 = (''.join(f'<span style="background:{VAR[k]}"></span>' for k in V.ESTADOS),
            ''.join(f'<span>{V.NOMBRE_E[k]}</span>' for k in V.ESTADOS))
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><style>{CSS}{EXTRA_CSS}</style></head>
<body><div class="stage" id="stage">
<section class="lead">
  <div class="headline">{big}{frase}</div>
  <div class="dist"><div class="segbar">{seg}</div><div class="segleg">{leyenda}</div></div>
  <div class="changes"><div class="ct">Qué cambió desde la semana pasada</div>{cambios}</div>
</section>
<main>
  <section class="card mapcard">
    <div class="cardh"><h2>Estado por provincia · semana {r0.semana} de {r0.ano}</h2>
      <span class="hint">Contorno punteado que late = alerta nueva (lo que el sistema anticipa)</span></div>
    <div class="mapwrap">{mapa}
      <div class="legend"><div class="lt">Estado de cada provincia</div>
        <div class="lscale5">{ley5[0]}</div><div class="lticks5">{ley5[1]}</div>
        <div class="lchg"><i class="g"></i> Fuera del estudio</div></div>
      <div class="locwrap">{locator}<small>Zona mostrada</small></div>
    </div>
  </section>
  <section class="card rankcard">
    <div class="cardh"><h2>Dónde actuar primero</h2><span class="hint">Primero las alertas nuevas; luego las epidemias en curso con más casos esperados</span></div>
    <div class="rhead"><div></div><div>Provincia</div><div class="axis">{eje}<em>casos/semana esperados (escala log)</em></div><div>Esperados / umbral</div><div></div></div>
    <div class="rows">{"".join(filas)}</div>
    <div class="more">{f"+ {resto} provincias más en alerta o en epidemia · ver la tabla completa abajo" if resto > 0 else ""}</div>
    <div class="keyrow"><span><i class="kb"></i> pronóstico a 4 semanas</span><span><i class="ku"></i> umbral de epidemia</span></div>
  </section>
  <aside class="side">
    <div class="card act"><h2>Qué hacer según el estado</h2>{acciones}</div>
    <div class="card enso"><h2>Mar frente a Piura (Niño 1+2)</h2>
      <div class="ev"><b>{cur:+.1f} °C</b><span>sobre lo normal en {V.MES[ref.month]} {ref.year}</span></div>{spark}
      <p>Por encima de +1 °C hay <b>El Niño costero</b>. Último dato: <b>{ult.nino12_anom:+.1f} °C</b> en {V.MES[int(ult.mes)]} {int(ult.anio)}.</p></div>
  </aside>
</main>
<footer>{'PRONÓSTICO EN VIVO' if getattr(r0, 'fase', '') == 'vivo' else 'Modo repetición'}: con datos hasta la semana {r0.semana} de {r0.ano}. Datos: CDC Perú (casos), NASA POWER (clima), NOAA (El Niño). Umbral de epidemia = canal endémico (cuartil 3, mínimo 5 casos). Pronóstico: {V.MODOS[modelo]}. Prototipo académico, no es un aviso oficial.</footer>
</div>
<script>
const st = document.getElementById('stage');
function fit(){{ const k = Math.min(innerWidth / 1600, 1.4); st.style.transform = `scale(${{k}})`; st.style.transformOrigin = '0 0';
  document.body.style.height = (900 * k) + 'px'; }}
addEventListener('resize', fit); fit();
</script></body></html>'''
