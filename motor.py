"""Motor de operación del tablero: cargar un corte nuevo de la sala situacional del CDC, completar el clima
(NASA POWER) y El Niño 1+2 (NOAA CPC), (re)entrenar el ensamble y pronosticar con el corte y el modelo vigentes.

Misma receta que 05_src/09, 10 y 14: variables de 04_modelos.py, LightGBM tweedie + SARIMA(2,0,1)+Fourier sobre
log1p, ensamble = promedio; la última semana publicada se excluye (incompleta); semáforo con el canal endémico
2015–2025. Sin fuga: al entrenar solo se usan filas cuyo objetivo (t + h) ya ocurrió en la semana de entrenamiento.

Archivos (en data/operacion/): cortes/corte_AAAA-MM-DD.csv (prov, ano, semana, casos), modelos/<nombre>/
(lgbm_h4.txt, lgbm_h8.txt, sarima.json, meta.json), clima_semanal.csv y enso.csv (actualizaciones descargadas).
"""
import datetime as dt, json, pathlib, urllib.request, warnings
import numpy as np
import pandas as pd

warnings.filterwarnings('ignore')
DATA = pathlib.Path(__file__).resolve().parent / 'data'
OPER = DATA / 'operacion'
CORTES, MODELOS = OPER / 'cortes', OPER / 'modelos'
HORIZONTES = (4, 8)
POWER = 'T2M,T2M_MAX,T2M_MIN,PRECTOTCORR,RH2M'
URL_ENSO = 'https://www.cpc.ncep.noaa.gov/data/indices/sstoi.indices'
CLIMA = ['temp_media', 'temp_max', 'temp_min', 'lluvia_mm', 'humedad_rel']


# ------------------------------------------------------------------ datos base
def base():
    b = pd.read_parquet(DATA / 'base_provincia_semana.parquet')
    b['inicio'] = pd.to_datetime(b.inicio); b['fin'] = pd.to_datetime(b.fin)
    return b


def provincias():
    return pd.read_csv(DATA / 'provincias_estudio.csv', dtype={'prov': str, 'ubigeo_clima': str})


def canal():
    return pd.read_csv(DATA / 'canal_endemico_2026.csv', dtype={'prov': str}).set_index(['prov', 'sem52'])


def cortes():
    """Cortes guardados, del más reciente al más antiguo: [(fecha, ruta)]."""
    CORTES.mkdir(parents=True, exist_ok=True)
    return sorted(((p.stem.split('_')[-1], p) for p in CORTES.glob('corte_*.csv')), reverse=True)


def modelos():
    """Modelos guardados: {nombre: meta}, del entrenado más recientemente al más antiguo."""
    MODELOS.mkdir(parents=True, exist_ok=True)
    m = {p.name: json.loads((p / 'meta.json').read_text()) for p in MODELOS.iterdir() if (p / 'meta.json').exists()}
    return dict(sorted(m.items(), key=lambda kv: kv[1]['t_entrenamiento'], reverse=True))


# ------------------------------------------------------------------ validación de un corte
def leer_corte(archivo):
    """Lee el CSV subido. Acepta columnas prov/ubigeo, ano/anio/año, semana/se, casos/total."""
    d = pd.read_csv(archivo, dtype=str)
    d.columns = [c.strip().lower() for c in d.columns]
    ren = {'ubigeo': 'prov', 'anio': 'ano', 'año': 'ano', 'se': 'semana', 'total': 'casos'}
    d = d.rename(columns={k: v for k, v in ren.items() if k in d.columns and v not in d.columns})
    falta = [c for c in ('prov', 'ano', 'semana', 'casos') if c not in d.columns]
    if falta:
        raise ValueError(f'Faltan columnas: {", ".join(falta)}. Formato esperado: prov, ano, semana, casos.')
    d['prov'] = d.prov.str.strip().str[:4].str.zfill(4)
    for c in ('ano', 'semana', 'casos'):
        d[c] = pd.to_numeric(d[c], errors='coerce')
    return d[['prov', 'ano', 'semana', 'casos']]


def validar(d, b, anterior=None):
    """Devuelve (errores, avisos, resumen). Un corte es válido si no hay errores."""
    err, avi = [], []
    provs = set(canal().index.get_level_values('prov'))   # las 34 provincias de estudio
    if d[['ano', 'semana', 'casos']].isna().any().any():
        err.append(f'{int(d[["ano", "semana", "casos"]].isna().any(axis=1).sum())} filas con año, semana o casos vacíos o no numéricos.')
    d = d.dropna()
    if (d.casos < 0).any(): err.append('Hay casos negativos.')
    if (d.casos % 1 != 0).any(): err.append('Hay casos con decimales.')
    faltan, sobran = provs - set(d.prov), set(d.prov) - provs
    if faltan: err.append(f'Falta{"n" if len(faltan) > 1 else ""} {len(faltan)} provincia{"s" if len(faltan) > 1 else ""}: {", ".join(sorted(faltan))}.')
    if sobran: avi.append(f'Se ignoran {len(sobran)} códigos que no son provincias de estudio: {", ".join(sorted(sobran)[:8])}.')
    d = d[d.prov.isin(provs)]
    if d.duplicated(['prov', 'ano', 'semana']).any(): err.append('Hay filas repetidas (misma provincia, año y semana).')
    if d.empty:
        return err or ['El archivo no tiene datos de las provincias de estudio.'], avi, {}
    anio0 = int(d.ano.min())
    if anio0 < 2026: err.append('El corte debe empezar en 2026 (2015–2025 ya están en la base de datos abiertos).')
    d = d.assign(k=d.ano * 100 + d.semana)
    ult = d.k.max()
    n_sem = d.groupby('prov').k.nunique()
    if n_sem.nunique() > 1:
        err.append('No todas las provincias tienen el mismo número de semanas: ' +
                   ', '.join(f'{p} ({n})' for p, n in n_sem[n_sem != n_sem.max()].items()) + '.')
    a, s = divmod(int(ult), 100)
    res = dict(anio=a, semana_publicada=s, semanas=int(n_sem.max()), total_ultima=int(d[d.k == ult].casos.sum()),
               total=int(d.casos.sum()))
    if anterior is not None:
        ant = anterior.assign(k=anterior.ano * 100 + anterior.semana)
        m = d.merge(ant, on=['prov', 'ano', 'semana'], suffixes=('', '_ant'))
        nuevas = len(set(d.k) - set(ant.k))
        rev = m[m.casos != m.casos_ant]
        res.update(semanas_nuevas=nuevas, filas_revisadas=len(rev), casos_agregados_revision=int((rev.casos - rev.casos_ant).sum()))
        if ult < ant.k.max(): avi.append('Este corte llega a una semana anterior al corte vigente.')
        if nuevas == 0: avi.append('No trae semanas nuevas respecto del corte vigente (solo revisiones).')
        if (rev.casos < rev.casos_ant).any():
            avi.append(f'{int((rev.casos < rev.casos_ant).sum())} filas bajan respecto del corte anterior (depuración del CDC).')
    return err, avi, res


def guardar_corte(d, fecha):
    CORTES.mkdir(parents=True, exist_ok=True)
    p = CORTES / f'corte_{fecha}.csv'
    d.astype({'ano': int, 'semana': int, 'casos': int}).sort_values(['prov', 'ano', 'semana']).to_csv(p, index=False)
    return p


# ------------------------------------------------------------------ base + corte (+ clima y El Niño)
def armar(corte_csv):
    """Base 2015–2025 + casos del corte (hasta la penúltima semana publicada), con el calendario extendido si
    el corte pasa del fin de la base. Devuelve (b, info)."""
    from epiweeks import Week
    b = base(); k = pd.read_csv(corte_csv, dtype={'prov': str})
    provs = sorted(k.prov.unique())
    k['key'] = k.ano * 100 + k.semana
    pub = int(k.key.max()); a_pub, s_pub = divmod(pub, 100)
    ult = Week(a_pub, s_pub) - 1                                   # la última publicada está incompleta
    b = b[b.prov.isin(provs)]
    fin_base = b.fin.max()
    if pd.Timestamp(ult.enddate()) > fin_base:                    # extender el calendario
        fijas = b.drop_duplicates('prov')[['prov', 'departamento', 'provincia', 'poblacion_2020', 'alt_clima',
                                           'distrito_clima', 'zona']]
        w = Week.fromdate((fin_base + pd.Timedelta(days=1)).date()); filas = []; t = int(b.t.max())
        while pd.Timestamp(w.startdate()) <= pd.Timestamp(ult.startdate()):
            t += 1; filas.append(dict(ano=w.year, semana=w.week, inicio=pd.Timestamp(w.startdate()),
                                      fin=pd.Timestamp(w.enddate()), t=t)); w += 1
        nuevo = fijas.merge(pd.DataFrame(filas), how='cross')
        nuevo['mes'] = (nuevo.inicio + pd.Timedelta(days=3)).dt.to_period('M').astype(str)
        b = pd.concat([b, nuevo], ignore_index=True)
    b = b.sort_values(['prov', 't']).reset_index(drop=True)
    b['key'] = b.ano * 100 + b.semana
    k26 = k.set_index(['prov', 'key']).casos
    en = (b.ano >= 2026) & (b.key <= ult.year * 100 + ult.week)
    b.loc[en, 'casos'] = [k26[(p, x)] for p, x in zip(b.prov[en], b.key[en])]
    b = b[(b.ano < 2026) | en].reset_index(drop=True)
    b = completar_covariables(b)
    info = dict(semana_publicada=f'{a_pub}-SE{s_pub:02d}', semana_ultima=f'{ult.year}-SE{ult.week:02d}',
                inicio_ultima=str(ult.startdate()), fin_ultima=str(ult.enddate()), t_ult=int(b.t.max()))
    return b, info


def completar_covariables(b):
    """Rellena clima y El Niño con las actualizaciones descargadas (si existen)."""
    pc = OPER / 'clima_semanal.csv'
    if pc.exists():
        c = pd.read_csv(pc, dtype={'prov': str}).set_index(['prov', 'ano', 'semana'])
        idx = pd.MultiIndex.from_arrays([b.prov, b.ano, b.semana])
        for v in CLIMA:
            nuevo = c[v].reindex(idx).values
            b[v] = np.where(pd.isna(b[v]) & ~pd.isna(nuevo), nuevo, b[v])
    pe = OPER / 'enso.csv'
    if pe.exists():
        e = pd.read_csv(pe).set_index('mes').nino12_anom
        nuevo = b.mes.map(e)
        b['nino12_anom'] = b.nino12_anom.where(b.nino12_anom.notna(), nuevo)
    return b


def estado_covariables(b):
    """Última semana con clima y último mes con Niño 1+2 en la base armada."""
    cl = b.dropna(subset=['temp_media']).sort_values('t').iloc[-1]
    en = b.dropna(subset=['nino12_anom']).sort_values('t').iloc[-1]
    return dict(clima_hasta=f"{int(cl.ano)}-SE{int(cl.semana):02d}", nino_hasta=str(en.mes),
                clima_completo=bool(b[b.t == b.t.max()].temp_media.notna().all()))


def descargar_clima(b, prov_df, dias_atras=45):
    """NASA POWER diario para las semanas sin clima (y las últimas `dias_atras` días, que NASA revisa)."""
    from epiweeks import Week
    falta = b[b.temp_media.isna()]
    ini = min(falta.inicio.min() if len(falta) else b.fin.max(), b.fin.max() - pd.Timedelta(days=dias_atras))
    fin = min(b.fin.max(), pd.Timestamp(dt.date.today()))
    filas = []
    for r in prov_df[prov_df.prov.isin(b.prov.unique())].itertuples():
        url = ('https://power.larc.nasa.gov/api/temporal/daily/point?'
               f'parameters={POWER}&community=AG&longitude={r.lon_clima:.4f}&latitude={r.lat_clima:.4f}'
               f'&start={ini:%Y%m%d}&end={fin:%Y%m%d}&format=JSON')
        p = json.load(urllib.request.urlopen(url, timeout=90))['properties']['parameter']
        d = pd.DataFrame(p).replace(-999.0, np.nan)
        d.index = pd.to_datetime(d.index, format='%Y%m%d')
        ew = [Week.fromdate(x) for x in d.index.date]
        d['ano'], d['semana'] = [w.year for w in ew], [w.week for w in ew]
        w = d.groupby(['ano', 'semana']).agg(temp_media=('T2M', 'mean'), temp_max=('T2M_MAX', 'mean'),
                                             temp_min=('T2M_MIN', 'mean'), lluvia_mm=('PRECTOTCORR', 'sum'),
                                             humedad_rel=('RH2M', 'mean'), dias=('T2M', 'count')).reset_index()
        w = w[w.dias == 7].drop(columns='dias')          # solo semanas completas (como en la base)
        w['prov'] = r.prov; filas.append(w)
    nuevo = pd.concat(filas)
    pc = OPER / 'clima_semanal.csv'
    if pc.exists():
        viejo = pd.read_csv(pc, dtype={'prov': str})
        nuevo = pd.concat([viejo, nuevo]).drop_duplicates(['prov', 'ano', 'semana'], keep='last')
    OPER.mkdir(parents=True, exist_ok=True); nuevo.to_csv(pc, index=False)
    return len(nuevo)


def descargar_enso():
    txt = urllib.request.urlopen(URL_ENSO, timeout=60).read().decode()
    filas = [l.split() for l in txt.splitlines()[1:] if l.strip()]
    e = pd.DataFrame([(f'{int(f[0])}-{int(f[1]):02d}', float(f[3])) for f in filas], columns=['mes', 'nino12_anom'])
    OPER.mkdir(parents=True, exist_ok=True); e.to_csv(OPER / 'enso.csv', index=False)
    return e.mes.iloc[-1]


# ------------------------------------------------------------------ modelo
def features(b, h, provs):  # idéntica a 04_modelos.py / 09 / 10 / 14
    b = b.copy(); b['y'] = b.casos.astype(float); b['ly'] = np.log1p(b.y)
    g = b.groupby('prov', group_keys=False)
    f = pd.DataFrame(index=b.index)
    for i in range(4): f[f'ly_lag{i}'] = g.ly.shift(i)
    for w in (4, 8, 13): f[f'ly_rm{w}'] = g.ly.transform(lambda s: s.rolling(w).mean())
    f['ly_tend4'] = f.ly_lag0 - g.ly.shift(4)
    f['ly_anio_ant'] = g.ly.transform(lambda s: s.rolling(5, center=True).mean().shift(52 - h))
    for v, agg in (('temp_media', 'mean'), ('temp_min', 'mean'), ('humedad_rel', 'mean'), ('lluvia_mm', 'sum')):
        for a, z in ((0, 4), (4, 8), (8, 12)):
            f[f'{v}_{a}_{z}'] = g[v].transform(lambda s: s.shift(a).rolling(z - a).agg(agg))
    f['nino12'] = g.nino12_anom.shift(5)
    f['nino12_cambio8'] = f.nino12 - g.nino12_anom.shift(13)
    sem_obj = g.semana.shift(-h).fillna((b.semana + h - 1) % 52 + 1)
    f['sin52'], f['cos52'] = np.sin(2 * np.pi * sem_obj / 52), np.cos(2 * np.pi * sem_obj / 52)
    f['selva'] = (b.zona == 'selva').astype(int)
    f['log_pob'] = np.log(b.poblacion_2020)
    f['alt'] = b.alt_clima
    g0 = b.groupby('prov', group_keys=False)
    f['y_obj'] = g0.y.shift(-h); f['t_obj'] = b.t + h; f['ano_obj'] = g0.ano.shift(-h)
    f[['prov', 't', 'ano', 'semana', 'y']] = b[['prov', 't', 'ano', 'semana', 'y']]
    f['prov_cat'] = pd.Categorical(b.prov, categories=provs)
    return f


NO_FEAT = ('y_obj', 't_obj', 'ano_obj', 'prov', 't', 'ano', 'semana', 'y', 'prov_cat')


def fourier(sem):
    sem = np.asarray(sem, float)
    return pd.DataFrame({f'{fn}{i}': fn_(2 * np.pi * i * sem / 52) for i in (1, 2)
                         for fn, fn_ in (('s', np.sin), ('c', np.cos))})


def entrenar(b, t_tr, nombre, descripcion, corte, avance=None):
    """Entrena LightGBM (h = 4 y 8) y SARIMA por provincia con lo conocido hasta la semana t_tr y lo guarda."""
    import lightgbm as lgb
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    provs = sorted(b.prov.unique()); out = MODELOS / nombre; out.mkdir(parents=True, exist_ok=True)
    for i, h in enumerate(HORIZONTES):
        F = features(b, h, provs); FEAT = [c for c in F.columns if c not in NO_FEAT]
        trn = F[(F.ano_obj >= 2016) & (F.t_obj <= t_tr)].dropna(subset=FEAT + ['y_obj'])
        m = lgb.LGBMRegressor(objective='tweedie', tweedie_variance_power=1.3, n_estimators=600, learning_rate=0.03,
                              num_leaves=31, min_child_samples=30, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                              verbose=-1, random_state=42, n_jobs=2)
        m.fit(trn[FEAT + ['prov_cat']], trn.y_obj, categorical_feature=['prov_cat'])
        m.booster_.save_model(str(out / f'lgbm_h{h}.txt'))
        if avance: avance((i + 1) / (len(HORIZONTES) + len(provs)), f'LightGBM a {h} semanas: listo')
    par = {}
    bb = b.assign(ly=np.log1p(b.casos.astype(float)))
    for j, p in enumerate(provs):
        s = bb[bb.prov == p].set_index('t'); ex = fourier(s.semana).set_index(s.index)
        m_tr = (s.ano >= 2015) & (s.index <= t_tr)
        par[p] = SARIMAX(s.ly[m_tr], exog=ex[m_tr], order=(2, 0, 1), trend='c').fit(disp=0).params.tolist()
        if avance: avance((len(HORIZONTES) + j + 1) / (len(HORIZONTES) + len(provs)), f'SARIMA {j + 1}/{len(provs)}')
    (out / 'sarima.json').write_text(json.dumps(par))
    sem = b.drop_duplicates('t').set_index('t').loc[t_tr]
    meta = dict(nombre=nombre, descripcion=descripcion, t_entrenamiento=int(t_tr),
                entrenado_hasta=f"{int(sem.ano)}-SE{int(sem.semana):02d}", fecha_datos=str(pd.Timestamp(sem.inicio).date()),
                corte=corte, creado=dt.datetime.now().isoformat(timespec='seconds'))
    (out / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    return meta


def pronosticar(b, nombre):
    """Pronóstico en vivo desde la última semana completa con el modelo `nombre`. Devuelve (tabla, resumen)."""
    import lightgbm as lgb
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    mdir = MODELOS / nombre; meta = json.loads((mdir / 'meta.json').read_text())
    provs = sorted(b.prov.unique()); t_ult = int(b.t.max())
    cal = b.drop_duplicates('t').set_index('t')
    ini = pd.Timestamp(cal.loc[t_ult].inicio)
    from epiweeks import Week
    w0 = Week(int(cal.loc[t_ult].ano), int(cal.loc[t_ult].semana))
    obj = {h: w0 + h for h in HORIZONTES}
    res = {p: {} for p in provs}
    par = json.loads((mdir / 'sarima.json').read_text())
    bb = b.assign(ly=np.log1p(b.casos.astype(float)))
    for p in provs:
        s = bb[bb.prov == p].set_index('t'); ex = fourier(s.semana).set_index(s.index)
        full = SARIMAX(s.ly, exog=ex, order=(2, 0, 1), trend='c').smooth(np.array(par[p]))
        for h in HORIZONTES:
            sem_fut = (s.semana.loc[t_ult] + np.arange(1, h + 1) - 1) % 52 + 1
            pr = full.get_prediction(start=t_ult + 1, end=t_ult + h, dynamic=True, exog=fourier(sem_fut).values)
            res[p][f'sarima_{h}'] = max(np.expm1(pr.predicted_mean.iloc[-1] + pr.var_pred_mean.iloc[-1] / 2), 0)
    faltan = []
    for h in HORIZONTES:
        F = features(b, h, provs); FEAT = [c for c in F.columns if c not in NO_FEAT]
        tst = F[F.t == t_ult]
        faltan += [c for c in FEAT if tst[c].isna().any()]
        m = lgb.Booster(model_file=str(mdir / f'lgbm_h{h}.txt'))
        lg = np.clip(m.predict(tst[FEAT + ['prov_cat']]), 0, None)
        for p, v in zip(tst.prov, lg):
            res[p][f'lgbm_{h}'] = v; res[p][f'pron_{h}'] = (v + res[p][f'sarima_{h}']) / 2
    can = canal(); nomb = b.drop_duplicates('prov').set_index('prov')
    V = pd.DataFrame(res).T.rename_axis('prov').reset_index()
    V['departamento'] = V.prov.map(nomb.departamento); V['provincia'] = V.prov.map(nomb.provincia)
    ult = b[b.t == t_ult].set_index('prov')
    V['casos_actuales'] = V.prov.map(ult.casos.astype(float))
    V['umbral_hoy'] = [can.umbral[(p, min(int(cal.loc[t_ult].semana), 52))] for p in V.prov]
    for h in HORIZONTES:
        V[f'umbral_{h}'] = [can.umbral[(p, min(obj[h].week, 52))] for p in V.prov]
    V['mediana_4'] = [can.mediana[(p, min(obj[4].week, 52))] for p in V.prov]
    nivel = np.select([V.pron_4 > V.umbral_4, V.pron_8 > V.umbral_8, V.pron_4 > V.mediana_4], ['ROJO', 'NARANJA', 'AMARILLO'], 'VERDE')
    V['estado'] = np.select([V.casos_actuales > V.umbral_hoy, nivel == 'ROJO'], ['EPIDEMIA', 'ALERTA'], nivel)
    resumen = dict(modelo=meta, emision=f"{w0.year}-SE{w0.week:02d}", emision_inicio=str(ini.date()),
                   obj_4=f'{obj[4].year}-SE{obj[4].week:02d}', obj_4_inicio=str(obj[4].startdate()),
                   obj_8=f'{obj[8].year}-SE{obj[8].week:02d}', obj_8_inicio=str(obj[8].startdate()),
                   total_actual=int(V.casos_actuales.sum()), total_4=int(round(V.pron_4.sum())), total_8=int(round(V.pron_8.sum())),
                   estados=V.estado.value_counts().to_dict(), variables_faltantes=sorted(set(faltan)))
    return V, resumen
