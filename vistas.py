"""Vistas compartidas del sistema de alerta (tablero, HTML de respaldo y video).
Todas las figuras funcionan sin internet: el mapa usa los límites provinciales locales, sin teselas.
"""
import json
import pathlib
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

DATA = pathlib.Path(__file__).resolve().parent / 'data'
FIGS = pathlib.Path(__file__).resolve().parent.parent / '06_resultados' / 'figuras'

# ---------- Paleta (semáforo de estado + datos, coherente con el informe) ----------
NIVELES = ['ROJO', 'NARANJA', 'AMARILLO', 'VERDE']
COLOR = {'ROJO': '#d7301f', 'NARANJA': '#f08c3a', 'AMARILLO': '#f2c230', 'VERDE': '#5aa469'}
TEXTO_NIVEL = {'ROJO': 'Epidemia esperada en ~4 semanas', 'NARANJA': 'Epidemia esperada en ~8 semanas',
               'AMARILLO': 'Sobre lo habitual, bajo el umbral', 'VERDE': 'Dentro de lo esperado'}
ACCION = {
    'ROJO': 'Activar plan de contingencia: camas, personal y unidades de febriles; fumigación focalizada.',
    'NARANJA': 'Preparar insumos y sueros, alertar a establecimientos e intensificar el control larvario.',
    'AMARILLO': 'Control larvario focalizado, recojo de inservibles y comunicación de riesgo.',
    'VERDE': 'Vigilancia rutinaria y campañas de eliminación de criaderos (el verde no suspende la vigilancia).',
}
# Estados operativos (separan lo que ya ocurre de lo que el sistema anticipa)
ESTADOS = ['EPIDEMIA', 'ALERTA', 'NARANJA', 'AMARILLO', 'VERDE']
COLOR_E = {'EPIDEMIA': '#7a1621', 'ALERTA': '#e5484d', 'NARANJA': '#ee9440', 'AMARILLO': '#efc75e', 'VERDE': '#7db88a'}
NOMBRE_E = {'EPIDEMIA': 'En epidemia', 'ALERTA': 'Alerta nueva', 'NARANJA': 'Naranja', 'AMARILLO': 'Amarillo',
            'VERDE': 'Verde'}
TEXTO_E = {'EPIDEMIA': 'ya supera su umbral esta semana', 'ALERTA': 'hoy tranquila; superaría su umbral en ~4 semanas',
           'NARANJA': 'superaría su umbral en ~8 semanas', 'AMARILLO': 'sobre lo habitual, bajo el umbral',
           'VERDE': 'dentro de lo esperado'}
ACCION_E = {
    'EPIDEMIA': 'Responder: plan de contingencia (camas, personal, unidades de febriles) y fumigación focalizada.',
    'ALERTA': 'Actuar antes del brote: control larvario intensivo, recojo de inservibles, insumos y aviso a establecimientos.',
    'NARANJA': 'Prepararse: asegurar insumos y sueros e intensificar el control larvario.',
    'AMARILLO': 'Vigilar de cerca: recojo de inservibles y mensajes a la población.',
    'VERDE': 'Rutina: vigilancia normal (verde no significa bajar la guardia).',
}
INK, INK2, GRIS, GRID, AZUL = '#1a1a1a', '#666666', '#e6e6e6', '#ececec', '#257de0'
MES = dict(enumerate(['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'], 1))
TILDES = {'SAN MARTIN': 'San Martín', 'MARISCAL CACERES': 'Mariscal Cáceres', 'DATEM DEL MARANON': 'Datem del Marañón',
          'DATEM DEL MARAÑON': 'Datem del Marañón', 'MORROPON': 'Morropón', 'CHEPEN': 'Chepén',
          'MARISCAL RAMON CASTILLA': 'Mariscal Ramón Castilla', 'VIRU': 'Virú', 'SANCHEZ CARRION': 'Sánchez Carrión',
          'BOLIVAR': 'Bolívar', 'FERRENAFE': 'Ferreñafe', 'FERREÑAFE': 'Ferreñafe', 'GRAN CHIMU': 'Gran Chimú',
          'PURUS': 'Purús'}
MODOS = {'ensamble': 'Ensamble LightGBM + SARIMA (recomendado)', 'lightgbm': 'LightGBM',
         'binomial_negativa': 'Binomial negativa (modo sensible)'}


def nom(x):
    return TILDES.get(x, str(x).title())


def fecha(d):
    return f'{d.day:02d} {MES[d.month]} {d.year}'


def etiqueta_semana(ano, semana, inicio):
    return f'{ano}-SE{semana:02d} ({inicio.day:02d} {MES[inicio.month]})'


def cargar():
    d = {n: pd.read_parquet(DATA / f'{n}.parquet') for n in
         ('semaforo', 'historico', 'pronosticos', 'clima_reciente', 'enso')}
    d['validacion'] = json.loads((DATA / 'validacion.json').read_text())
    d['geo'] = json.loads((DATA / 'provincias.geojson').read_text())
    for f in ('alerta_curva_compromiso', 'alerta_desempeno_semanal', 'alerta_semaforo', 'modelo_metricas',
              'alerta_brotes_resumen'):
        d[f] = pd.read_csv(DATA / f'{f}.csv')
    return d


# ---------- Mapa coroplético (sin teselas) ----------
_CODIGO = {'VERDE': 0, 'AMARILLO': 1, 'NARANJA': 2, 'ALERTA': 3, 'EPIDEMIA': 4}
_ESCALA = []
for _i, _e in enumerate(['VERDE', 'AMARILLO', 'NARANJA', 'ALERTA', 'EPIDEMIA']):
    _ESCALA += [[_i / 5, COLOR_E[_e]], [(_i + 1) / 5, COLOR_E[_e]]]


def _ids(geo):
    return [f['properties']['FIRST_IDPR'] for f in geo['features']]


def traza_base(geo):
    """Todas las provincias del Perú en gris (referencia)."""
    ids = _ids(geo)
    return go.Choropleth(geojson=geo, featureidkey='properties.FIRST_IDPR', locations=ids, z=[0] * len(ids),
                         colorscale=[[0, '#f3f3f3'], [1, '#f3f3f3']], showscale=False, hoverinfo='skip',
                         marker_line_color='#cfcfcf', marker_line_width=0.4)


def _texto(w):
    return [f"<b>{nom(r.provincia)}</b> ({nom(r.departamento)})<br>{NOMBRE_E[r.estado]} · {TEXTO_E[r.estado]}"
           f"<br>Casos esta semana: {r.casos_actuales:.0f} (umbral hoy {r.umbral_hoy:.0f})<br>Pronóstico 4 sem: {r.pron_4:.0f} (umbral {r.umbral_4:.0f})"
           f"<br>Pronóstico 8 sem: {r.pron_8:.0f} (umbral {r.umbral_8:.0f})" for r in w.itertuples()]


def traza_semaforo(geo, w):
    """Provincias de estudio coloreadas por estado (geojson reducido a esas provincias)."""
    ids = set(w.prov)
    sub = {'type': 'FeatureCollection', 'features': [f for f in geo['features'] if f['properties']['FIRST_IDPR'] in ids]}
    txt = _texto(w)
    return go.Choropleth(geojson=sub, featureidkey='properties.FIRST_IDPR', locations=w.prov.tolist(),
                         z=[v + 0.5 for v in w.estado.map(_CODIGO)], zmin=0, zmax=5, colorscale=_ESCALA, showscale=False,
                         text=txt, hovertemplate='%{text}<extra></extra>',
                         marker_line_color='white', marker_line_width=0.8)


def _geo_layout(fig, **kw):
    fig.update_geos(visible=False, projection_type='mercator', bgcolor='rgba(0,0,0,0)',
                    lonaxis_range=[-82.2, -69.3], lataxis_range=[-11.6, 0.4], **kw)


def fig_mapa(geo, w, alto=560):
    fig = go.Figure([traza_base(geo), traza_semaforo(geo, w)])
    _geo_layout(fig)
    fig.update_layout(height=alto, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor='rgba(0,0,0,0)')
    return fig


# ---------- Mapa 3D (pydeck/deck.gl, incluido en Streamlit; sin teselas, funciona sin internet) ----------
def _rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def _anillos(g):
    """Anillos exteriores de un Polygon/MultiPolygon como listas [lon, lat]."""
    polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
    return [p[0] for p in polys]


def _centro(anillo):
    """Centroide de un anillo (fórmula del área)."""
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(anillo, anillo[1:] + anillo[:1]):
        k = x0 * y1 - x1 * y0; a += k; cx += (x0 + x1) * k; cy += (y0 + y1) * k
    return [cx / (3 * a), cy / (3 * a)] if a else list(map(float, anillo[0]))


def deck_3d(geo, w, altura='casos', max_casos=5000.0):
    """Mapa del semáforo (provincias coloreadas por estado) con una torre por provincia:
    altura = casos de la semana o pronóstico a 4 semanas (escala raíz, comparable entre semanas)."""
    import pydeck as pdk
    ids = set(w.prov)
    fila = w.set_index('prov')
    col = 'casos_actuales' if altura == 'casos' else 'pron_4'
    base, prov, torres = [], [], []
    for f in geo['features']:
        p = f['properties']['FIRST_IDPR']; an = _anillos(f['geometry'])
        if p not in ids:
            base += [{'polygon': r} for r in an]
            continue
        r = fila.loc[p]; v = max(float(r[col]), 0.0); rgb = _rgb(COLOR_E[r.estado])
        info = {'nombre': nom(r.provincia), 'dep': nom(r.departamento), 'estado': NOMBRE_E[r.estado],
                'casos': f'{r.casos_actuales:.0f}', 'umbral': f'{r.umbral_hoy:.0f}',
                'p4': f'{r.pron_4:.0f}', 'u4': f'{r.umbral_4:.0f}', 'p8': f'{r.pron_8:.0f}'}
        prov += [{'polygon': a, 'color': rgb + [150], **info} for a in an]
        grande = max(an, key=len)
        torres.append({'pos': _centro(grande), 'elev': 4000 + 430000 * (v / max_casos) ** 0.5, 'color': rgb, **info})
    capas = [
        pdk.Layer('PolygonLayer', base, get_polygon='polygon', get_fill_color=[236, 233, 227, 200],
                  get_line_color=[255, 255, 255], line_width_min_pixels=0.5),
        pdk.Layer('PolygonLayer', prov, get_polygon='polygon', get_fill_color='color', get_line_color=[255, 255, 255],
                  line_width_min_pixels=1, pickable=True, auto_highlight=True, highlight_color=[37, 125, 224, 120]),
        pdk.Layer('ColumnLayer', torres, get_position='pos', get_elevation='elev', get_fill_color='color',
                  radius=15000, disk_resolution=24, extruded=True, pickable=True, auto_highlight=True,
                  highlight_color=[37, 125, 224, 230], material={'ambient': 0.5, 'diffuse': 0.6, 'shininess': 24}),
    ]
    vista = pdk.ViewState(latitude=-7.9, longitude=-77.6, zoom=5.45, pitch=48, bearing=-16)
    tip = {'html': '<b>{nombre}</b> ({dep})<br>{estado}<br>Casos esta semana: {casos} (umbral {umbral})'
                   '<br>Pronóstico 4 sem: {p4} (umbral {u4})<br>Pronóstico 8 sem: {p8}',
           'style': {'backgroundColor': 'rgba(20,20,20,.9)', 'color': 'white', 'fontSize': '14px'}}
    return pdk.Deck(layers=capas, initial_view_state=vista, map_style=None, tooltip=tip)


# ---------- Animación "▶ Evolución" ----------
def fig_animacion(geo, S, modelo, alto=640, paso=1):
    s = S[S.modelo == modelo].sort_values(['t', 'prov'])
    ts = sorted(s.t.unique())[::paso]
    fig = make_subplots(rows=1, cols=2, column_widths=[0.62, 0.38], horizontal_spacing=0.04,
                        specs=[[{'type': 'choropleth'}, {'type': 'xy'}]])

    def barras(w):
        k = w.estado.value_counts().reindex(ESTADOS, fill_value=0)
        return go.Bar(x=[NOMBRE_E[n] for n in ESTADOS], y=k.values, marker_color=[COLOR_E[n] for n in ESTADOS],
                      text=k.values, textposition='outside', textfont=dict(size=16), cliponaxis=False,
                      hoverinfo='skip', showlegend=False)

    def titulo(w):
        r = w.iloc[0]
        return (f"<b>Semáforo emitido la semana {r.semana} de {r.ano}</b>  ·  {fecha(r.inicio)}"
                f"<br><span style='font-size:14px;color:{INK2}'>{MODOS[modelo]} · casos reales hasta esa semana</span>")

    w0 = s[s.t == ts[0]]
    fig.add_trace(traza_base(geo), 1, 1)
    fig.add_trace(traza_semaforo(geo, w0), 1, 1)
    fig.add_trace(barras(w0), 1, 2)
    orden = w0.prov.tolist()  # mismo orden de provincias en todos los cuadros: solo cambian color y texto

    def solo_color(w):
        w = w.set_index('prov').loc[orden].reset_index()
        return go.Choropleth(z=[v + 0.5 for v in w.estado.map(_CODIGO)], text=_texto(w))
    fig.frames = [go.Frame(name=str(t), data=[solo_color(s[s.t == t]), barras(s[s.t == t])], traces=[1, 2],
                           layout=dict(title_text=titulo(s[s.t == t]))) for t in ts]
    etq = {t: etiqueta_semana(*s[s.t == t][['ano', 'semana', 'inicio']].iloc[0]) for t in ts}
    _geo_layout(fig)
    boton = lambda lab, frames, args: dict(label=lab, method='animate', args=[frames, args])
    fig.update_layout(
        height=alto, title=dict(text=titulo(w0), x=0.01, font=dict(size=20)), margin=dict(l=10, r=10, t=80, b=10),
        paper_bgcolor='white', plot_bgcolor='white', font=dict(size=14, color=INK),
        yaxis=dict(range=[0, 36], title='Provincias', gridcolor=GRID), xaxis=dict(tickfont=dict(size=14)),
        updatemenus=[dict(type='buttons', direction='left', x=0.0, y=-0.02, xanchor='left', yanchor='top',
                          pad=dict(r=8, t=8), showactive=False, buttons=[
            boton('▶ Reproducir', None, dict(frame=dict(duration=450, redraw=True), fromcurrent=True, transition=dict(duration=0))),
            boton('⏸ Pausa', [None], dict(frame=dict(duration=0, redraw=False), mode='immediate')),
            boton('▶▶ Rápido', None, dict(frame=dict(duration=150, redraw=True), fromcurrent=True, transition=dict(duration=0))),
        ])],
        sliders=[dict(active=0, currentvalue_visible=False, x=0.25, y=-0.02, len=0.75, xanchor='left', yanchor='top', pad=dict(t=8),
                      ticklen=3, font=dict(size=11),
                      steps=[dict(label=etq[t], method='animate',
                                  args=[[str(t)], dict(mode='immediate', frame=dict(duration=0, redraw=True))])
                             for t in ts])])
    return fig


# ---------- Detalle por provincia ----------
def fig_detalle(hp, pf, fila, sem_inicio, t_sel, modelo, ver_real, alto=400):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=hp.inicio, y=hp.umbral, line=dict(width=0), fill='tozeroy', fillcolor=GRIS,
                             name='Bajo el umbral epidémico (canal endémico)', hoverinfo='skip', line_shape='hvh'))
    fig.add_trace(go.Scatter(x=hp.inicio, y=hp.mediana, line=dict(color='#b5b5b5', width=1, dash='dot'),
                             name='Mediana histórica', line_shape='hvh'))
    pasado = hp[hp.t <= t_sel]
    fig.add_trace(go.Scatter(x=pasado.inicio, y=pasado.casos, line=dict(color=INK, width=2.2), name='Casos observados'))
    if ver_real:
        fut = hp[hp.t >= t_sel]
        fig.add_trace(go.Scatter(x=fut.inicio, y=fut.casos, line=dict(color=INK, width=1.6, dash='dash'),
                                 name='Lo que ocurrió después'))
    fig.add_trace(go.Scatter(x=[sem_inicio] + pf.inicio.tolist(), y=[fila.casos_actuales] + pf[modelo].tolist(),
                             mode='lines+markers', line=dict(color=AZUL, width=3),
                             marker=dict(size=11, color=AZUL, line=dict(color='white', width=2)),
                             name='Pronóstico a 4 y 8 semanas'))
    fig.add_vline(x=sem_inicio, line=dict(color=INK2, width=1, dash='dot'))
    fig.update_layout(height=alto, margin=dict(l=10, r=10, t=10, b=10), hovermode='x unified', plot_bgcolor='white',
                      font=dict(size=14), yaxis_title='Casos por semana',
                      legend=dict(orientation='h', y=1.14, x=0, font=dict(size=13)),
                      xaxis=dict(range=[sem_inicio - pd.Timedelta(weeks=40), sem_inicio + pd.Timedelta(weeks=20)]))
    fig.update_xaxes(gridcolor=GRID); fig.update_yaxes(gridcolor=GRID, rangemode='tozero')
    return fig
