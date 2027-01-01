"""Estudio 01-01-2027 · e) "Swap y costo real de B042" (no cambia la regla en seguimiento).

Las MISMAS operaciones de B042 (sma200 · 0,5 ATR diario · 5R · máx. 48 h), restando el swap de cada noche que cruzan.
Escenarios FIJADOS antes de mirar resultados (Exness no publica la cifra en una página legible; cambia a diario):
  0 (cuenta sin swap), 10, 20, 30 y 50 % anual sobre el valor de la posición, cobrado igual a compras y ventas
  (conservador: ninguna recibe interés). Caso central: 20 %. Costo de entrada+salida: 2 pb (Exness) y, aparte, 10 pb.
Noches: corte a las 17:00 de Nueva York (21 UTC en verano, 22 UTC en invierno), de lunes a viernes, TRIPLE el viernes
(Exness: BTCUSD cobra triple la noche del viernes); sábado y domingo no se cobran.
Con velas de 1 h la hora exacta de salida no se conoce: se cobra el corte si la vela de salida es la del corte o posterior
(conservador); el corte coincide con la apertura de una vela, así que una salida en la vela que empieza a esa hora paga.
Si la entrada ocurre en la vela que empieza en el corte, esa noche no se cobra (entró después).
Uso: python3 investigacion/btc/estudio_swap_b042.py
"""
import os, sys, json
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, '..')); sys.path.insert(0, os.path.join(BASE, 'hipotesis'))
import warnings; warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import motor
motor.usar('btc')
import b042_ruptura_20d_tortugas as b42
import b027_tendencia_rmultiplo as b27

TASAS = [0, 10, 20, 30, 50]
COSTOS = {'exness_2pb': 2.0, 'perp_10pb': 10.0}


def cortes(desde, hasta):
    """Instantes UTC de las 17:00 de Nueva York y sus noches cobradas (1, 3 el viernes, 0 sábado y domingo)."""
    d = pd.date_range(desde, hasta, freq='D')
    t = pd.DatetimeIndex([pd.Timestamp(x.year, x.month, x.day, 17, tz='America/New_York') for x in d])
    return t.tz_convert('UTC'), np.array([{4: 3, 5: 0, 6: 0}.get(x.dayofweek, 1) for x in t])


def noches(df):
    t, peso = cortes('2018-12-31', '2027-12-31')
    acum = np.concatenate([[0], np.cumsum(peso)])
    ent = pd.DatetimeIndex(df['fecha'])
    sal = ent + pd.to_timedelta(df['horas'] - 1, unit='h')      # apertura de la vela de salida
    return acum[t.searchsorted(sal, side='right')] - acum[t.searchsorted(ent, side='right')]


def medir(df, tasa, costo):
    pb = costo + df['noches'] * tasa / 365 * 100                # % anual -> pb por noche
    R = (df['pnl'] - pb / 1e4 * df['ent']) / df['riesgo']
    mes = R.groupby(df['fecha'].dt.tz_localize(None).dt.to_period('M')).sum()
    sem = R.groupby(df['fecha'].dt.tz_localize(None).dt.to_period('W')).sum()
    g, p = R[R > 0], R[R <= 0]; rb = g.mean() / -p.mean(); cu = R.cumsum()
    return {'n': len(df), 'aciertos_pct': round((R > 0).mean() * 100, 1), 'RB': round(rb, 2), 'equilibrio_pct': round(100 / (1 + rb), 1),
            'R_medio': round(R.mean(), 3), 't': round(R.mean() / (R.std(ddof=1) / len(R) ** .5), 2), 'R_total': round(R.sum(), 1),
            'semanas_pos_pct': round((sem > 0).mean() * 100, 1), 'meses_pos_pct': round((mes > 0).mean() * 100, 1),
            'peor_racha': b27.peor_racha(R.tolist()), 'peor_caida_R': round(float((cu - np.maximum(cu.cummax(), 0)).min()), 1)}


def main():
    h1 = motor.cargar('1h'); d1 = motor.cargar('1d')
    h1 = h1[h1.index >= pd.Timestamp('2018-12-01', tz='UTC')]
    ctx = b42.contexto(d1); ctx = ctx[ctx.index >= pd.Timestamp('2019-01-01', tz='UTC')]
    res = {}
    for nombre, inv in (('regla', False), ('invertida', True)):
        df = b42.operaciones(h1, ctx, 'sma200', 0.5, '5R', invertida=inv); df['noches'] = noches(df)
        for q, x in zip(('muestra', 'validacion'), b27.tramos(df)):
            r = {c: {f'{t}%': medir(x, t, k) for t in TASAS} for c, k in COSTOS.items()}
            if not inv:
                bruto = (x['pnl'] / x['riesgo']); Rn = bruto - 2 / 1e4 * x['ent'] / x['riesgo']
                por_pct = (x['noches'] / 365 / 100 * x['ent'] / x['riesgo']).mean()   # R por cada 1 % anual
                r['noches'] = {'distribucion': {int(k): int(v) for k, v in x['noches'].value_counts().sort_index().items()},
                               'media': round(x['noches'].mean(), 2), 'paga_pct': round((x['noches'] > 0).mean() * 100, 1),
                               'media_ganadoras': round(x.loc[bruto > 0, 'noches'].mean(), 2), 'media_perdedoras': round(x.loc[bruto <= 0, 'noches'].mean(), 2),
                               'tasa_anual_que_la_deja_en_cero_pct': round(Rn.mean() / por_pct, 0)}
                r['por_lado_20%'] = {s: medir(x[x.lado == l], 20, 2.0) for s, l in (('compras', 1), ('ventas', -1))}
                r['por_anio_20%'] = {int(a): medir(y, 20, 2.0)['R_medio'] for a, y in x.groupby(x.fecha.dt.year)}
                r['stop_pb_mediana'] = round(x['stop_pb'].median())
            res.setdefault(nombre, {})[q] = r
    json.dump({'estudio': 'Swap y costo real de B042', 'fecha': '2027-01-01', 'resultado': res},
              open(os.path.join(BASE, 'estudio_swap_b042.json'), 'w'), ensure_ascii=False, indent=1, default=float)
    for q in ('muestra', 'validacion'):
        r = res['regla'][q]
        for c in COSTOS:
            for t in TASAS:
                print(q, c, t, r[c][f'{t}%'], 'inv', res['invertida'][q][c][f'{t}%']['R_medio'])
        print({k: r[k] for k in ('noches', 'por_lado_20%', 'por_anio_20%', 'stop_pb_mediana')})


if __name__ == '__main__':
    main()
