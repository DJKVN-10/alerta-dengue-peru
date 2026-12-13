"""Sistema de Alerta Temprana de Dengue – tablero (prototipo).
Ejecutar desde la carpeta del proyecto:
    .venv/bin/streamlit run 07_tablero/app.py
Funciona sin internet (mapas con límites provinciales locales, sin teselas).
"""
import pathlib
import json
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import vistas as V
import panel as PN

st.set_page_config(page_title='Alerta temprana de dengue – Perú', page_icon='🦟', layout='wide',
                   initial_sidebar_state='collapsed')
st.markdown("""<style>
.block-container {padding-top: 2.8rem; padding-bottom: .5rem; max-width: 1640px;}
button[role="tab"] p {font-size: 1.1rem !important; font-weight: 600;}
.kpi {border-top: 6px solid; border-radius: 10px; background: #fafafa; padding: 10px 16px 8px 16px; height: 100%;}
.kpi .n {font-size: 2.6rem; font-weight: 700; line-height: 1.1;}
.kpi .l {font-size: .98rem; color: #444;}
.accion {background: #f6f4ef; border-left: 8px solid; border-radius: 8px; padding: 12px 18px; font-size: 1.05rem;}
.gancho {background: #1D2129; color: #fff; border-radius: 12px; padding: 22px 28px; font-size: 1.35rem; line-height: 1.5;}
.gancho b {color: #ffb36b;}
.st-key-sem_ant button, .st-key-sem_sig button {padding: 0 !important; min-width: 0 !important; min-height: 2.4rem; width: 100%;}
</style>""", unsafe_allow_html=True)


@st.cache_data
def cargar():
    return V.cargar()


@st.cache_data
def tabla_nuevas():
    return pd.read_csv(V.DATA / 'alerta_nuevas.csv').set_index('modelo')


@st.cache_resource
def animacion(modelo):
    D = cargar()
    return V.fig_animacion(D['geo'], D['semaforo'], modelo)


@st.cache_data(max_entries=64)
def panel(modelo, t):
    D = cargar()
    return PN.panel_html(D['semaforo'], D['geo'], D['enso'], modelo, t)


D = cargar()
S_all, H, PR, GEO = D['semaforo'], D['historico'], D['pronosticos'], D['geo']
ss = st.session_state
SEMANAS = S_all[['t', 'ano', 'semana', 'inicio']].drop_duplicates('t').sort_values('t')
TS = SEMANAS.t.tolist()
ETQ = {r.t: V.etiqueta_semana(r.ano, r.semana, r.inicio) for r in SEMANAS.itertuples()}
T_DEMO = int(SEMANAS[(SEMANAS.ano == 2023) & (SEMANAS.semana == 6)].t.iloc[0])
FASE = S_all.drop_duplicates('t').set_index('t').fase
T_VIVO = int(FASE[FASE == 'vivo'].index[0]) if (FASE == 'vivo').any() else TS[-1]
VIVO = json.loads((V.DATA / 'pronostico_vivo_2026.json').read_text()) if (V.DATA / 'pronostico_vivo_2026.json').exists() else {}
ss.setdefault('t_sel', T_DEMO)


def ir_vivo():
    ss.t_sel = T_VIVO


def mover(d):
    ss.t_sel = TS[min(len(TS) - 1, max(0, TS.index(ss.t_sel) + d))]


# ---------------- Cabecera compacta: título + controles en una franja ----------------
c0, c1, c2, c3, c4, c5 = st.columns([2.6, 0.32, 2.6, 0.32, 1.9, 1.3], vertical_alignment='center')
c0.markdown("<div style='font-size:.8rem;font-weight:700;letter-spacing:.06em;color:#1F4E79'>ALERTA TEMPRANA DE DENGUE · "
            "PERÚ</div><div style='font-size:1.5rem;font-weight:800;line-height:1.1'>¿Dónde habrá brote en 4 semanas?</div>"
            , unsafe_allow_html=True)
_f = FASE.get(ss.t_sel, 'validacion')
_b = {'validacion': ('#FBEFC8', '#7A5A00', 'Modo repetición · validación 2023–2025'),
      'prueba_2026': ('#E3EEF9', '#1F4E79', 'Prueba 2026 · un año que el modelo nunca vio'),
      'vivo': ('#7a1621', '#ffffff', f"● EN VIVO · datos del CDC hasta la SE{VIVO.get('semana_ultima', '')} de 2026")}[_f]
c0.markdown(f"<span style='font-size:.8rem;background:{_b[0]};color:{_b[1]};border-radius:99px;padding:2px 10px'>{_b[2]}</span>",
            unsafe_allow_html=True)
if _f != 'vivo':
    c0.button('● Ir al pronóstico en vivo', on_click=ir_vivo, type='primary')
c1.button('◀', help='Semana anterior', on_click=mover, args=(-1,), key='sem_ant')
c2.select_slider('Semana de emisión', options=TS, key='t_sel', format_func=ETQ.get)
c3.button('▶', help='Semana siguiente', on_click=mover, args=(1,), key='sem_sig')
etiqueta = c4.selectbox('Modelo', list(V.MODOS.values()))
modelo = {v: k for k, v in V.MODOS.items()}[etiqueta]
ver_real = c5.toggle('Mostrar lo que ocurrió', help='Revela los casos observados después de la semana elegida.')

t_sel = ss.t_sel
S = S_all[S_all.modelo == modelo]
w = S[S.t == t_sel].copy()
w['orden'] = w.estado.map({n: i for i, n in enumerate(V.ESTADOS)})
w = w.sort_values(['orden', 'pron_4'], ascending=[True, False])
sem = SEMANAS[SEMANAS.t == t_sel].iloc[0]
obj4, obj8 = sem.inicio + pd.Timedelta(weeks=4), sem.inicio + pd.Timedelta(weeks=8)

tabs = st.tabs(['Semáforo', 'Provincia', '¿Acertó el modelo?', 'Clima 2026', '▶ Evolución', '🎬 Presentación'])

# ======================= 1. SEMÁFORO (panel editorial) =======================
with tabs[0]:
    if FASE.get(t_sel) == 'vivo' and 'total_mensual_4' in VIVO:
        f_ = lambda n: f'{n:,}'.replace(',', ' ')
        st.error(f"**Pronóstico en vivo** con los casos del CDC hasta la semana {VIVO['semana_ultima']} de 2026 "
                 f"(corte {VIVO['corte_sala']}). Esta semana: **{f_(VIVO['total_actual'])}** casos en las 34 provincias. "
                 f"Esperados la semana del {V.fecha(pd.Timestamp(VIVO['obj_4']))}: **entre {f_(min(VIVO['total_estatico_4'], VIVO['total_mensual_4']))} "
                 f"y {f_(max(VIVO['total_estatico_4'], VIVO['total_mensual_4']))}**; la del {V.fecha(pd.Timestamp(VIVO['obj_8']))}: "
                 f"**entre {f_(min(VIVO['total_estatico_8'], VIVO['total_mensual_8']))} y {f_(max(VIVO['total_estatico_8'], VIVO['total_mensual_8']))}** "
                 "(ensamble sin actualizar y reentrenado este mes: dos versiones del modelo, no un intervalo de confianza). **Use el estado de cada provincia, no la cifra exacta:** "
                 "en 2026 el modelo subestimó la ola costera cerca de la mitad.", icon='🔴')
    st.iframe(panel(modelo, t_sel), height=830)
    with st.expander('Tabla completa de las 34 provincias y descarga'):
        tabla = pd.DataFrame({'Estado': w.estado.map(V.NOMBRE_E), 'Provincia': w.provincia.map(V.nom),
                              'Departamento': w.departamento.map(V.nom), 'Casos semana': w.casos_actuales.round(0),
                              'Umbral hoy': w.umbral_hoy.round(0), 'Pronóstico 4 sem': w.pron_4.round(0),
                              'Umbral 4 sem': w.umbral_4.round(0), 'Pronóstico 8 sem': w.pron_8.round(0),
                              'Umbral 8 sem': w.umbral_8.round(0), 'Acción recomendada': w.estado.map(V.ACCION_E)})
        if ver_real:
            tabla.insert(6, 'Real a 4 sem', w.real_4.round(0).values)  # vacío si aún no ocurre
        st.dataframe(tabla, hide_index=True, width='stretch')
        st.download_button('Descargar (CSV)', tabla.to_csv(index=False).encode('utf-8-sig'),
                           file_name=f'semaforo_{sem.ano}_SE{sem.semana:02d}.csv', mime='text/csv')

# ======================= 2. PROVINCIA =======================
with tabs[1]:
    etq_prov = {r.prov: f'{V.nom(r.provincia)} ({V.nom(r.departamento)})' for r in w.itertuples()}
    opciones = sorted(etq_prov, key=etq_prov.get)
    ss.setdefault('prov_sel', '2001')
    if ss.prov_sel not in opciones:
        ss.prov_sel = opciones[0]
    a0, a1 = st.columns([1, 2.4], vertical_alignment='center')
    p_sel = a0.selectbox('Provincia', opciones, key='prov_sel', format_func=etq_prov.get)
    fila = w[w.prov == p_sel].iloc[0]
    col = V.COLOR_E[fila.estado]
    a1.markdown(f"<div class='accion' style='border-color:{col}'><b style='color:{col}'>{V.NOMBRE_E[fila.estado]}</b> · "
                f"{V.TEXTO_E[fila.estado]}<br><b>Qué hacer:</b> {V.ACCION_E[fila.estado]}</div>", unsafe_allow_html=True)
    a, b = st.columns([2.6, 1])
    hp = H[H.prov == fila.prov].sort_values('t')
    pf = PR[(PR.prov == fila.prov) & (PR.t == t_sel)].merge(hp[['t', 'inicio']], left_on='t_obj', right_on='t')
    a.plotly_chart(V.fig_detalle(hp, pf, fila, sem.inicio, t_sel, modelo, ver_real, alto=460), width='stretch',
                   config={'displayModeBar': False})
    b.metric('Casos esta semana', f'{fila.casos_actuales:.0f}', f'umbral hoy {fila.umbral_hoy:.0f}', delta_color='off')
    b.metric(f'Esperados semana del {V.fecha(obj4)}', f'{fila.pron_4:.0f}', f'umbral {fila.umbral_4:.0f}', delta_color='off')
    b.metric(f'Esperados semana del {V.fecha(obj8)}', f'{fila.pron_8:.0f}', f'umbral {fila.umbral_8:.0f}', delta_color='off')
    if FASE.get(t_sel) == 'vivo' and (V.DATA / 'pronostico_vivo_rango.csv').exists() and modelo == 'ensamble':
        rg = pd.read_csv(V.DATA / 'pronostico_vivo_rango.csv', dtype={'prov': str}).set_index('prov').loc[fila.prov]
        b.caption(f"Rango (sin actualizar ↔ reentrenado): {min(rg.estatico_4, rg.mensual_4):.0f}–{max(rg.estatico_4, rg.mensual_4):.0f} "
                  f"a 4 semanas y {min(rg.estatico_8, rg.mensual_8):.0f}–{max(rg.estatico_8, rg.mensual_8):.0f} a 8 semanas.")
    if ver_real:
        b.metric(f'Lo que ocurrió el {V.fecha(obj4)}', 'aún no ocurre' if pd.isna(fila.real_4) else f'{fila.real_4:.0f}')
    b.caption(f'Clima tomado en {V.nom(fila.distrito_clima)} (distrito con más casos de la provincia).')

# ======================= 3. ¿ACERTÓ EL MODELO? =======================
with tabs[2]:
    AN = tabla_nuevas()
    nuevas = w[w.estado == 'ALERTA']
    st.markdown('#### Lo que de verdad anticipa el sistema: las **alertas nuevas**')
    st.markdown('Una provincia que ya está en epidemia seguirá así unas semanas: acertar ahí es fácil. La prueba exigente '
                'es avisar **antes**, cuando la provincia todavía está tranquila.')
    k = st.columns(4)
    datos = [(f"{AN.loc[modelo, 'por_semana']:.1f}".replace('.', ','), 'alertas nuevas por semana, en promedio', V.COLOR_E['ALERTA']),
             (f"{AN.loc[modelo, 'confirmadas_%']:.0f} %", 'de esas alertas se confirmaron 4 semanas después', '#5aa469'),
             (f"{AN.loc[modelo, 'rojo_ya_en_epidemia_%']:.0f} %", 'de las provincias con pronóstico sobre el umbral ya estaban en epidemia', V.COLOR_E['EPIDEMIA']),
             ('0', 'alertas nuevas emitiría "repetir lo de hoy" (nunca anticipa)', '#9e9e9e')]
    for c, (n_, l_, cc) in zip(k, datos):
        c.markdown(f"<div class='kpi' style='border-color:{cc}'><div class='n'>{n_}</div><div class='l'>{l_}</div></div>",
                   unsafe_allow_html=True)
    st.markdown(f'**En la semana elegida** hubo **{len(nuevas)}** alerta(s) nueva(s)' +
                (f": {', '.join(nuevas.provincia.map(V.nom))}." if len(nuevas) else '.') +
                (' Todavía no se sabe si se confirmarán: es un pronóstico hacia adelante.' if nuevas.real_epidemia_4.isna().any() and len(nuevas) else
                 f" Cuatro semanas después, **{int(nuevas.real_epidemia_4.sum())}** de ellas estaban en epidemia."
                 if ver_real and len(nuevas) else (' Active «Mostrar lo que ocurrió» para ver si se confirmaron.' if len(nuevas) else '')))
    st.divider()
    if (V.DATA / 'validacion_2026_error.csv').exists():
        e26 = pd.read_csv(V.DATA / 'validacion_2026_reentreno.csv').query("esquema == 'mensual'").set_index(['modelo', 'h'])
        a26 = pd.read_csv(V.DATA / 'validacion_2026_alertas.csv').set_index('modelo')
        br26 = pd.read_csv(V.DATA / 'validacion_2026_brotes.csv')
        st.markdown('#### Prueba en 2026: un año que el modelo nunca vio')
        st.markdown('Repetido lunes a lunes con los casos 2026 de la sala situacional del CDC '
                    f"(hasta la SE{VIVO.get('semana_ultima', 44)}), reentrenando el modelo el primer lunes de cada mes "
                    'solo con lo que ya se sabía ese día, como se haría en la práctica.')
        k = st.columns(4)
        d26 = (e26.loc[(modelo, 4), 'vs_persistencia_%'] if (modelo, 4) in e26.index else None)
        ee = pd.read_csv(V.DATA / 'validacion_2026_reentreno.csv').set_index(['esquema', 'modelo', 'h'])
        m_txt = modelo if ('mensual', modelo, 4) in ee.index else 'ensamble'
        d_est, d_men = (-ee.loc[(e_, m_txt, 4), 'vs_persistencia_%'] for e_ in ('estatico', 'mensual'))
        datos = [(f"{a26.loc[modelo, 'rojo_acierta_%']:.0f} %", 'con pronóstico sobre el umbral (granate o rojo) terminaron en epidemia', V.COLOR_E['EPIDEMIA']),
                 (f"{a26.loc[modelo, 'confirmadas_%']:.0f} %", f"de {int(a26.loc[modelo, 'alertas_nuevas'])} alertas nuevas se confirmaron", '#5aa469'),
                 (f"{a26.loc[modelo, 'anticipados_4sem_%']:.0f} %", f"de {int(a26.loc[modelo, 'brotes'])} inicios de brote anticipados a 4 semanas", V.COLOR_E['ALERTA']),
                 ((f"{-d26:.0f} % mayor" if d26 < 0 else f"{d26:.0f} % menor") if d26 is not None else 's/d',
                  'error a 4 semanas que repetir lo de hoy' if d26 is not None else 'error no evaluado en 2026 para este modelo',
                  '#9e9e9e')]
        for c, (n_, l_, cc) in zip(k, datos):
            c.markdown(f"<div class='kpi' style='border-color:{cc}'><div class='n'>{n_}</div><div class='l'>{l_}</div></div>",
                       unsafe_allow_html=True)
        st.warning('**Lo que 2026 enseñó:** de enero a junio el modelo igualó o superó a la persistencia, pero en la epidemia '
                   'costera de julio–noviembre (Trujillo, Chiclayo, Piura), fuera de la temporada habitual y con El Niño '
                   'costero en +5 °C, pronosticó cerca de la mitad de los casos: aprendió que en la costa el dengue baja '
                   'después de junio. Reentrenarlo cada mes redujo el error a 4 semanas '
                   f'({V.MODOS[m_txt].split(" (")[0]}: de {d_est:.0f} % a {d_men:.0f} % mayor que la persistencia) pero no corrigió la subestimación. **Sirve para decidir dónde actuar; no para dimensionar '
                   'cuántos casos habrá en un año extremo.**')
        st.divider()
    st.markdown('**Validación completa 2023–2025** (34 provincias, semanas que el modelo no vio al entrenarse)')
    st.info(D['validacion'][modelo])
    cu = D['alerta_curva_compromiso']
    fig = go.Figure()
    for m, c in (('ensamble', V.AZUL), ('lightgbm', '#f47230'), ('binomial_negativa', '#00b894')):
        g = cu[(cu.h == 8) & (cu.modelo == m)].sort_values('k')
        fig.add_trace(go.Scatter(x=g['tasa_falsa_alarma_%'], y=g['brotes_anticipados_%'], mode='lines+markers',
                                 name=V.MODOS[m].split(' (')[0], line=dict(color=c, width=3), marker=dict(size=9),
                                 customdata=g.k, hovertemplate='k = %{customdata}<br>Falsas alarmas: %{x:.0f} %'
                                                               '<br>Brotes anticipados: %{y:.0f} %<extra></extra>'))
    fig.update_layout(height=360, plot_bgcolor='white', font=dict(size=14), margin=dict(l=10, r=10, t=40, b=10),
                      title='Si se dispara la alerta antes (k < 1), se anticipan más brotes pero con más falsas alarmas',
                      xaxis_title='Falsas alarmas semanales (%)', yaxis_title='Inicios de brote anticipados a 8 sem (%)',
                      legend=dict(orientation='h', y=-0.28))
    fig.update_xaxes(gridcolor=V.GRID); fig.update_yaxes(gridcolor=V.GRID)
    st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})

# ======================= 4. CLIMA 2026 =======================
with tabs[3]:
    e = D['enso'].copy(); e['fecha'] = pd.to_datetime(dict(year=e.anio, month=e.mes, day=1))
    ult = e.iloc[-1]; max23 = e[e.anio == 2023].nino12_anom.max()
    st.markdown(f"<div class='gancho'>Hoy el mar frente a Piura está <b>{ult.nino12_anom:+.1f} °C</b> sobre lo normal "
                f"({V.MES[int(ult.mes)]} {int(ult.anio)}). En 2023 llegó a <b>{max23:+.1f} °C</b> y el Perú tuvo "
                f"<b>256 641 casos</b> de dengue. ¿Llegaremos tarde otra vez?</div>", unsafe_allow_html=True)
    st.caption(f"Datos: NOAA CPC (Niño 1+2) hasta {V.MES[int(ult.mes)].lower()[:3]}-{int(ult.anio)} y NASA POWER hasta el 25-nov-2026. "
               "Los casos de 2026 no están en los datos abiertos del CDC; se tomaron de su sala situacional "
               f"(hasta la SE{VIVO.get('semana_ultima', 44)}) para el modo en vivo.")
    e = e[e.fecha >= '2022-01-01']
    a, b = st.columns(2)
    fe = go.Figure(go.Bar(x=e.fecha, y=e.nino12_anom, marker_color=['#c2410c' if v > 1 else ('#f0a36b' if v > 0 else V.AZUL)
                                                                     for v in e.nino12_anom],
                          hovertemplate='%{x|%m/%Y}: %{y:+.2f} °C<extra></extra>'))
    fe.add_hline(y=1, line=dict(color=V.INK2, dash='dot', width=1), annotation_text='+1 °C: El Niño costero',
                 annotation_position='top left', annotation_font_color=V.INK2)
    fe.update_layout(title='Anomalía de temperatura del mar, región Niño 1+2 (°C)', height=360, plot_bgcolor='white',
                     margin=dict(l=10, r=10, t=40, b=10), font=dict(size=14))
    fe.update_yaxes(gridcolor=V.GRID)
    a.plotly_chart(fe, width='stretch', config={'displayModeBar': False})
    cr = D['clima_reciente']; cr = cr[cr.prov == ss.get('prov_sel', '2001')]
    fc = go.Figure(go.Bar(x=cr.inicio, y=cr.lluvia_mm, marker_color=V.AZUL,
                          hovertemplate='%{x|%d/%m/%Y}: %{y:.0f} mm<extra></extra>'))
    fc.update_layout(title=f'Lluvia semanal en {V.nom(cr.provincia.iloc[0]) if len(cr) else ""} (mm) · provincia elegida '
                           'en la pestaña Provincia', height=360, plot_bgcolor='white',
                     margin=dict(l=10, r=10, t=40, b=10), font=dict(size=14))
    fc.update_yaxes(gridcolor=V.GRID)
    b.plotly_chart(fc, width='stretch', config={'displayModeBar': False})

# ======================= 5. ▶ EVOLUCIÓN =======================
with tabs[4]:
    st.markdown('Presione **▶ Reproducir** para ver el semáforo semana a semana desde diciembre de 2022 hasta '
                'noviembre de 2026 (2023–2025: validación; 2026: prueba en un año no visto). Granate: en epidemia · rojo: alerta nueva · naranja, amarillo y verde: sin epidemia.')
    st.plotly_chart(animacion(modelo), width='stretch', config={'displayModeBar': False})

# ======================= 6. 🎬 PRESENTACIÓN =======================
with tabs[5]:
    REPRO = pathlib.Path(__file__).parent / 'static' / 'presentacion_alerta_dengue.html'
    st.markdown('### La historia del proyecto en un video interactivo')
    st.markdown('Se abre a pantalla completa en una pestaña nueva, con capítulos, subtítulos y escenas animadas con los '
                'datos reales. Funciona sin internet.')
    if REPRO.exists():
        st.link_button('🎬  Abrir la presentación', 'app/static/presentacion_alerta_dengue.html', type='primary')
    st.markdown('**Atajos:** <kbd>Espacio</kbd> reproducir/pausar · <kbd>←</kbd>/<kbd>→</kbd> ±5 s · <kbd>N</kbd>/<kbd>P</kbd> '
                'capítulo siguiente/anterior · <kbd>1</kbd>–<kbd>8</kbd> ir a un capítulo · <kbd>F</kbd> pantalla completa · '
                '<kbd>C</kbd> subtítulos.', unsafe_allow_html=True)
    video = pathlib.Path(__file__).parent / 'respaldo' / 'presentacion_alerta_dengue.mp4'
    if video.exists():
        with st.expander('🎞 Versión en video MP4 (respaldo para la exposición)'):
            st.video(str(video))

with st.expander('Metodología, fuentes y validación'):
    st.markdown(f"""
- **Casos:** CDC Perú – Vigilancia epidemiológica de dengue (Plataforma Nacional de Datos Abiertos), 2015–2025; 2026
  (SE1–SE{VIVO.get('semana_ultima', 44)}) de la sala situacional de enfermedades metaxénicas del CDC, idéntica al CSV en 2021–2025.
  Verificación posterior sin reentrenar con el corte del 28-11-2026 (SE47): las 3 alertas nuevas terminaron en epidemia
  (informe, Tabla 17).
- **Clima:** NASA POWER (temperatura, lluvia, humedad) en el distrito con más casos de cada provincia.
- **El Niño:** NOAA CPC, anomalía Niño 1+2 (usada con 5 semanas de retraso, como en la práctica).
- **Mapa:** límites provinciales del Perú (juaneladio/peru-geojson, licencia MPL-2.0).
- **Modelos:** entrenados con ventana expansiva (≤2022→2023, ≤2023→2024, ≤2024→2025); en 2026, ensamble y LightGBM
  reentrenados el primer lunes de cada mes solo con lo ya conocido (la binomial negativa, entrenada con ≤2025).
- **Umbral de epidemia:** canal endémico (Bortman, 1999), cuartil 3 por semana epidemiológica, mínimo 5 casos.
- **Estados:** *en epidemia* si los casos de esta semana ya superan su umbral; *alerta nueva* si hoy está bajo el umbral
  pero el pronóstico a 4 semanas lo supera; *naranja* si lo supera el de 8 semanas; *amarillo* si el de 4 semanas supera
  la mediana histórica; *verde* en otro caso.
- **Validación del modelo elegido ({V.MODOS[modelo]}):** {D['validacion'][modelo]}
- **Advertencia:** los datos de validación son consolidados; en operación real las últimas semanas llegan incompletas.
""")
