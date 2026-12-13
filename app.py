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
import motor as MO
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
      'prueba_2026': ('#E3EEF9', '#1F4E79', 'Prueba 2026 · fuera de muestra'),
      'vivo': ('#7a1621', '#ffffff', f"● EN VIVO · datos del CDC hasta la SE{VIVO.get('semana_ultima', '')} de 2026")}[_f]
c0.markdown(f"<span style='font-size:.8rem;background:{_b[0]};color:{_b[1]};border-radius:99px;padding:2px 10px'>{_b[2]}</span>",
            unsafe_allow_html=True)
c0.markdown("<div style='font-size:.85rem;margin-top:4px'><a href='app/static/landing_alerta_dengue.html' target='_blank'>🌐 Página del proyecto</a> · "
            "<a href='app/static/presentacion_alerta_dengue.html' target='_blank'>🎬 Presentación</a></div>", unsafe_allow_html=True)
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

# El tablero es la herramienta de trabajo (operar cada lunes); la historia, el explorador 3D y el método están en la
# página del proyecto (static/landing_alerta_dengue.html), enlazada en la cabecera.
tab_sem, tab_prov, tab_op, tab_des = st.tabs(['Semáforo', 'Provincia', '🔄 Actualizar y pronosticar', 'Desempeño'])

# ======================= 1. SEMÁFORO (panel editorial) =======================
with tab_sem:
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

# ======================= 1a. ACTUALIZAR Y PRONOSTICAR =======================
@st.cache_data(show_spinner=False)
def armar_corte(ruta, _firma):
    return MO.armar(ruta)


@st.cache_data(show_spinner=False)
def pronostico_op(ruta, modelo_op, _firma):
    b, _ = MO.armar(ruta)
    return MO.pronosticar(b, modelo_op)


def firma():  # invalida la caché cuando cambian los cortes, el clima, El Niño o los modelos
    fs = [*MO.CORTES.glob('*.csv'), *MO.MODELOS.glob('*/meta.json'), MO.OPER / 'clima_semanal.csv', MO.OPER / 'enso.csv']
    return tuple(sorted((str(f), f.stat().st_mtime) for f in fs if f.exists()))


with tab_op:
    st.markdown('Cargue el **corte nuevo de la sala situacional del CDC**, complete el clima y El Niño, reentrene si hace falta '
                'y emita el **pronóstico con el corte y el modelo vigentes**. La receta es la misma del informe.')
    CS, MS = MO.cortes(), MO.modelos()
    if not CS or not MS:
        st.warning('No hay cortes o modelos guardados en data/operacion/.')
    else:
        b_op, info_op = armar_corte(str(CS[0][1]), firma())
        cov = MO.estado_covariables(b_op)
        m_vig = next(iter(MS.values()))
        e1, e2, e3, e4 = st.columns(4)
        e1.metric('Corte vigente del CDC', pd.Timestamp(CS[0][0]).strftime('%d/%m/%Y'), f"datos completos hasta {info_op['semana_ultima']}", delta_color='off', delta_arrow='off')
        e2.metric('Modelo más reciente', m_vig['entrenado_hasta'], f"entrenado con el corte {m_vig['corte']}", delta_color='off', delta_arrow='off')
        e3.metric('Clima (NASA POWER)', cov['clima_hasta'], 'completo' if cov['clima_completo'] else 'falta la última semana', delta_color='off', delta_arrow='off')
        e4.metric('El Niño 1+2 (NOAA)', cov['nino_hasta'], 'se usa con 5 semanas de retraso', delta_color='off', delta_arrow='off')

        st.markdown('#### ① Cargar datos nuevos')
        u1, u2 = st.columns([2, 1])
        with u2:
            st.markdown('**Formato:** CSV con `prov, ano, semana, casos` (código de provincia de 4 dígitos, una fila por provincia y '
                        'semana de 2026 en adelante: confirmados + probables). Es lo que exporta `extraer_sala.js` desde la sala situacional.')
            st.download_button('Descargar plantilla (corte vigente)', CS[0][1].read_bytes(), file_name=CS[0][1].name, mime='text/csv')
        with u1:
            subido = st.file_uploader('Corte de la sala situacional (CSV)', type='csv', key='corte_csv')
            fecha_c = st.date_input('Fecha de corte de los datos', value=pd.Timestamp.today().date(), format='DD/MM/YYYY')
        if subido is not None:
            try:
                d_new = MO.leer_corte(subido)
                err, avi, res = MO.validar(d_new, b_op, anterior=pd.read_csv(CS[0][1], dtype={'prov': str}))
            except Exception as ex:
                err, avi, res = [str(ex)], [], {}
            for x in err: st.error(x, icon='⛔')
            for x in avi: st.warning(x, icon='⚠️')
            if res:
                st.success(f"Corte con **{res['semanas']} semanas** hasta la **{res['anio']}-SE{res['semana_publicada']:02d}** "
                           f"(esa semana se excluirá por incompleta); {res['total']:,} casos en total".replace(',', ' ') +
                           (f"; **{res['semanas_nuevas']} semanas nuevas** y {res['filas_revisadas']} filas revisadas respecto del corte vigente."
                            if 'semanas_nuevas' in res else '.'))
            if not err and st.button('💾 Guardar como corte vigente', type='primary'):
                MO.guardar_corte(d_new[d_new.prov.isin(set(b_op.prov))], fecha_c.isoformat())
                st.cache_data.clear(); st.rerun()

        st.markdown('#### ② Completar clima y El Niño')
        c1, c2 = st.columns([1, 2.4], vertical_alignment='center')
        if c1.button('🌦 Descargar clima y El Niño', help='NASA POWER (34 puntos) y NOAA CPC. Requiere internet; ~1 minuto.'):
            with st.spinner('Descargando NASA POWER y NOAA CPC…'):
                try:
                    n = MO.descargar_clima(b_op, MO.provincias()); ult = MO.descargar_enso()
                    st.cache_data.clear(); st.success(f'Clima actualizado ({n} provincia-semanas) y El Niño hasta {ult}.'); st.rerun()
                except Exception as ex:
                    st.error(f'No se pudo descargar: {ex}')
        c2.caption('Hace falta cuando el corte nuevo llega a semanas sin clima. El clima de la semana de emisión debe estar '
                   'completo; El Niño se usa con 5 semanas de retraso y, si aún no se publica el mes, se avisa.')

        st.markdown('#### ③ Entrenar')
        t1, t2 = st.columns([1, 2.4], vertical_alignment='center')
        if t1.button('🧠 Reentrenar con el corte vigente', help='LightGBM a 4 y 8 semanas + SARIMA de las 34 provincias. 1–3 minutos.'):
            barra = st.progress(0.0, 'Entrenando…')
            sem_u = b_op.drop_duplicates('t').set_index('t').loc[info_op['t_ult']]
            nombre = f"reentrenado_{int(sem_u.ano)}-SE{int(sem_u.semana):02d}"
            MO.entrenar(b_op, info_op['t_ult'], nombre, f"Reentrenado con todo lo conocido hasta {info_op['semana_ultima']}",
                        CS[0][0], avance=lambda f, txt: barra.progress(min(f, 1.0), txt))
            st.cache_data.clear(); st.rerun()
        t2.caption('Solo usa semanas cuyo resultado ya ocurrió (sin fuga). Recomendado una vez al mes, como en el esquema '
                   'mensual del informe. Los modelos guardados se listan abajo.')

        st.markdown('#### ④ Pronosticar')
        p1, p2 = st.columns([1.6, 2])
        modelo_op = p1.selectbox('Modelo', list(MS), format_func=lambda n: f"{MS[n]['entrenado_hasta']} · {MS[n]['descripcion']}")
        p2.caption(f"Emisión desde la última semana completa del corte vigente (**{info_op['semana_ultima']}**, que empieza el "
                   f"{pd.Timestamp(info_op['inicio_ultima']):%d/%m/%Y}); objetivos a 4 y 8 semanas.")
        try:
            V_op, R_op = pronostico_op(str(CS[0][1]), modelo_op, firma())
        except Exception as ex:
            V_op, R_op = None, None
            st.error(f'No se pudo pronosticar: {ex}. Complete el clima y El Niño (paso ②).')
        if R_op:
            if R_op['variables_faltantes']:
                st.warning('Faltan variables en la semana de emisión: ' + ', '.join(R_op['variables_faltantes']) + ' (paso ②).')
            f_ = lambda n: f'{n:,}'.replace(',', ' ')
            k1, k2, k3, k4 = st.columns(4)
            k1.metric(f"Casos {R_op['emision']}", f_(R_op['total_actual']), 'última semana completa', delta_color='off', delta_arrow='off')
            k2.metric(f"Semana del {pd.Timestamp(R_op['obj_4_inicio']):%d/%m/%Y}", f_(R_op['total_4']), f"{R_op['obj_4']} · a 4 semanas", delta_color='off', delta_arrow='off')
            k3.metric(f"Semana del {pd.Timestamp(R_op['obj_8_inicio']):%d/%m/%Y}", f_(R_op['total_8']), f"{R_op['obj_8']} · a 8 semanas", delta_color='off', delta_arrow='off')
            k4.metric('Alertas nuevas', R_op['estados'].get('ALERTA', 0), f"{R_op['estados'].get('EPIDEMIA', 0)} provincias en epidemia", delta_color='off', delta_arrow='off')
            st.caption('Total de las 34 provincias. En 2026 el modelo pronosticó cerca de la mitad de lo ocurrido: use el **estado** de cada '
                       'provincia; la cifra es un mínimo.')
            wo = V_op.assign(orden=V_op.estado.map({'ALERTA': 0, 'NARANJA': 1, 'AMARILLO': 2, 'EPIDEMIA': 3, 'VERDE': 4})).sort_values(['orden', 'pron_4'], ascending=[True, False])
            g1, g2 = st.columns([1.1, 1])
            g1.plotly_chart(V.fig_mapa(GEO, wo, alto=520), width='stretch', config={'displayModeBar': False})
            tabla_op = pd.DataFrame({'Estado': wo.estado.map(V.NOMBRE_E), 'Provincia': wo.provincia.map(V.nom),
                                     'Departamento': wo.departamento.map(V.nom), 'Casos hoy': wo.casos_actuales.round(0),
                                     'Umbral hoy': wo.umbral_hoy.round(1), 'Pronóstico 4 sem': wo.pron_4.round(0),
                                     'Umbral 4 sem': wo.umbral_4.round(1), 'Pronóstico 8 sem': wo.pron_8.round(0),
                                     'Acción': wo.estado.map(V.ACCION_E)})
            g2.dataframe(tabla_op, hide_index=True, width='stretch', height=520)
            st.download_button('Descargar pronóstico (CSV)', tabla_op.to_csv(index=False).encode('utf-8-sig'),
                               file_name=f"pronostico_{R_op['emision']}_{modelo_op}.csv", mime='text/csv')
        with st.expander('Cortes y modelos guardados'):
            st.markdown('**Cortes:** ' + ' · '.join(f'{pd.Timestamp(f):%d/%m/%Y}' for f, _ in CS))
            st.dataframe(pd.DataFrame([{'Modelo': n, 'Entrenado hasta': m['entrenado_hasta'], 'Corte usado': m['corte'],
                                        'Descripción': m['descripcion'], 'Creado': m['creado']} for n, m in MS.items()]),
                         hide_index=True, width='stretch')
            st.caption('En Streamlit Cloud los archivos nuevos duran hasta que la app se reinicia; para dejarlos fijos, súbalos '
                       'al repositorio (carpeta data/operacion/).')

# ======================= 2. PROVINCIA =======================
with tab_prov:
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
    b.metric('Casos esta semana', f'{fila.casos_actuales:.0f}', f'umbral hoy {fila.umbral_hoy:.0f}', delta_color='off', delta_arrow='off')
    b.metric(f'Esperados semana del {V.fecha(obj4)}', f'{fila.pron_4:.0f}', f'umbral {fila.umbral_4:.0f}', delta_color='off', delta_arrow='off')
    b.metric(f'Esperados semana del {V.fecha(obj8)}', f'{fila.pron_8:.0f}', f'umbral {fila.umbral_8:.0f}', delta_color='off', delta_arrow='off')
    if FASE.get(t_sel) == 'vivo' and (V.DATA / 'pronostico_vivo_rango.csv').exists() and modelo == 'ensamble':
        rg = pd.read_csv(V.DATA / 'pronostico_vivo_rango.csv', dtype={'prov': str}).set_index('prov').loc[fila.prov]
        b.caption(f"Rango (sin actualizar ↔ reentrenado): {min(rg.estatico_4, rg.mensual_4):.0f}–{max(rg.estatico_4, rg.mensual_4):.0f} "
                  f"a 4 semanas y {min(rg.estatico_8, rg.mensual_8):.0f}–{max(rg.estatico_8, rg.mensual_8):.0f} a 8 semanas.")
    if ver_real:
        b.metric(f'Lo que ocurrió el {V.fecha(obj4)}', 'aún no ocurre' if pd.isna(fila.real_4) else f'{fila.real_4:.0f}')
    b.caption(f'Clima tomado en {V.nom(fila.distrito_clima)} (distrito con más casos de la provincia).')
    cr = D['clima_reciente']; cr = cr[cr.prov == fila.prov]
    if len(cr):
        fc = go.Figure(go.Bar(x=cr.inicio, y=cr.lluvia_mm, marker_color=V.AZUL, name='Lluvia (mm)',
                              hovertemplate='%{x|%d/%m/%Y}: %{y:.0f} mm<extra></extra>'))
        fc.add_trace(go.Scatter(x=cr.inicio, y=cr.temp_media, yaxis='y2', mode='lines', name='Temperatura media (°C)',
                                line=dict(color='#c2410c', width=2.5), hovertemplate='%{x|%d/%m/%Y}: %{y:.1f} °C<extra></extra>'))
        fc.update_layout(title=f'Clima reciente en {V.nom(fila.provincia)}: lluvia semanal y temperatura (NASA POWER)', height=300,
                         plot_bgcolor='white', margin=dict(l=10, r=10, t=40, b=10), font=dict(size=13),
                         yaxis=dict(title='mm', gridcolor=V.GRID), yaxis2=dict(title='°C', overlaying='y', side='right', showgrid=False),
                         legend=dict(orientation='h', y=-0.25))
        st.plotly_chart(fc, width='stretch', config={'displayModeBar': False})

# ======================= 4. DESEMPEÑO =======================
with tab_des:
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
        st.markdown('#### Prueba 2026 (fuera de muestra)')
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
        st.caption('En la epidemia costera de julio–noviembre, con El Niño costero, el modelo pronosticó cerca de la mitad de los '
                   'casos: sirve para decidir **dónde** actuar, no para dimensionar **cuántos** casos habrá. '
                   'Explicación completa en la <a href="app/static/landing_alerta_dengue.html#sec-prueba" target="_blank">página del proyecto</a>.', unsafe_allow_html=True)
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

with st.expander('Metodología, fuentes y validación'):
    st.markdown(f"""
- **Datos:** casos del CDC Perú (datos abiertos 2015–2025 y sala situacional 2026), clima NASA POWER y El Niño 1+2 de NOAA CPC.
- **Modelo:** {V.MODOS[modelo]}; umbral de epidemia = canal endémico 2015–2025 (cuartil 3, mínimo 5 casos).
- **Estados:** *en epidemia* si los casos de esta semana superan su umbral; *alerta nueva* si hoy está bajo el umbral pero el
  pronóstico a 4 semanas lo supera; *naranja* si lo supera el de 8 semanas; *amarillo* si el de 4 semanas supera la mediana.
- **Validación del modelo elegido:** {D['validacion'][modelo]}
- Método completo, límites y fuentes: <a href="app/static/landing_alerta_dengue.html#sec-metodo" target="_blank">página del proyecto</a>.
""", unsafe_allow_html=True)
