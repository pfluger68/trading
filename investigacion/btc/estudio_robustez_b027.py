"""Estudio 31-12 · Robustez de B027 a parámetros vecinos (no re-optimiza la regla en seguimiento).

Misma regla exacta de B027 (variante T3·5R: orden stop en el extremo previo, primer toque en 1 h, solo en la dirección
del retorno de 20 días de ayer, stop 0,5 ATR(14) diario, máx. 48 h, una por día) variando solo el extremo (de ayer, o de
los últimos 2, 3 y 5 días) y el objetivo (3R, 5R, 7R). 12 celdas, fijadas antes de mirar. NO se elige la mejor: se mira
si el resultado es positivo y parecido en todas (robusta) o solo en la elegida (1 día · 5R).
Para cada celda: señal invertida, azar (misma geometría en velas al azar de otros días) y correlación mensual con B042.
Uso: python3 investigacion/btc/estudio_robustez_b027.py
"""
import os, sys, json
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, '..')); sys.path.insert(0, os.path.join(BASE, 'hipotesis'))
import warnings; warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import motor
motor.usar('btc')
import b027_tendencia_rmultiplo as b27
import b042_ruptura_20d_tortugas as b42

DIAS = [1, 2, 3, 5]
OBJ = ['3R', '5R', '7R']
BROKER = b27.BROKER
CLAVES = ('n', 'por_semana', 'aciertos_pct', 'RB_medio', 'equilibrio_pct', 'R_bruto', 'R_neto_10pb', 'R_neto_exness',
          't_R_exness', 'peor_racha', 'semanas_pos_pct', 'meses_pos_pct', 'pasa_noche_pct', 'R_por_anio')


def mensual(df):
    Rn = (df['pnl'] - BROKER / 1e4 * df['ent']) / df['riesgo']
    return Rn.groupby(df['fecha'].dt.tz_localize(None).dt.to_period('M')).sum()


def corr(a, b, desde=None, hasta=None):
    """Meses sin operaciones cuentan 0, dentro del período común."""
    ini, fin = max(a.index.min(), b.index.min()), min(a.index.max(), b.index.max())
    if desde: ini = max(ini, pd.Period(desde, 'M'))
    if hasta: fin = min(fin, pd.Period(hasta, 'M'))
    ix = pd.period_range(ini, fin, freq='M')
    return round(float(np.corrcoef(a.reindex(ix, fill_value=0), b.reindex(ix, fill_value=0))[0, 1]), 2)


def main():
    h1 = motor.cargar('1h'); d1 = motor.cargar('1d')
    ini = pd.Timestamp('2019-01-01', tz='UTC')
    c42 = b42.contexto(d1); c42 = c42[c42.index >= ini]
    o42 = b42.operaciones(h1, c42, 'sma200', 0.5, '5R')
    m42 = mensual(o42)
    dias42 = {(f.normalize(), l) for f, l in zip(o42['fecha'], o42['lado'])}
    base = b27.contexto(d1)
    tabla = {}
    for N in DIAS:
        ctx = base.copy()
        ctx['h'] = d1['h'].rolling(N).max().shift(1).reindex(ctx.index)
        ctx['l'] = d1['l'].rolling(N).min().shift(1).reindex(ctx.index)
        ctx = ctx[ctx.index >= ini]
        for s in OBJ:
            b27.RNG = np.random.default_rng(27)
            df = b27.operaciones(h1, ctx, 'T3', s)
            inv = b27.operaciones(h1, ctx, 'T3', s, invertida=True)
            m, v = b27.tramos(df); im, iv = b27.tramos(inv)
            sm, sv = b27.stats(m), b27.stats(v)
            az = b27.azar(h1, df, s)
            mm = mensual(df)
            comunes = np.mean([(f.normalize(), l) in dias42 for f, l in zip(df['fecha'], df['lado'])]) * 100
            # corte conocido ANTES de operar (no usar 'días que B042 operó': eso mira si el precio siguió de largo):
            # ¿el nivel de hoy ya es el extremo de 20 días a favor de la SMA 200 (entrada idéntica a B042) o no?
            hi20, lo20 = c42['hi20'].reindex(ctx.index), c42['lo20'].reindex(ctx.index)
            igual = ((ctx['mom20'] > 0) & (ctx['h'] >= hi20) & (ctx['c'] > ctx['sma200'])) | \
                    ((ctx['mom20'] <= 0) & (ctx['l'] <= lo20) & (ctx['c'] < ctx['sma200']))
            es42 = igual.reindex(df['fecha'].dt.normalize()).to_numpy()
            propio = df[~es42]
            pm, pv = b27.tramos(propio)
            x = {'muestra': {c: sm[c] for c in CLAVES}, 'validacion': {c: sv[c] for c in CLAVES},
                 'invertida': {'muestra': b27.stats(im)['R_neto_exness'], 'validacion': b27.stats(iv)['R_neto_exness']},
                 'azar': {q: az[q]['R_exness'] for q in ('muestra', 'validacion')},
                 'corr_mensual_b042': {'todo': corr(mm, m42), 'muestra': corr(mm, m42, hasta='2024-06'),
                                       'validacion': corr(mm, m42, desde='2024-07')},
                 'ops_en_dia_b042_pct': round(float(comunes), 1),
                 'nivel_distinto_b042': {'muestra': b27.stats(pm)['R_neto_exness'], 'validacion': b27.stats(pv)['R_neto_exness'],
                                         'n': [len(pm), len(pv)]},
                 'nivel_igual_b042': {q: {c: st[c] for c in ('n', 'R_neto_exness')} for q, st in
                                      zip(('muestra', 'validacion'), map(b27.stats, b27.tramos(df[es42])))}}
            tabla[f'{N}d·{s}'] = x
            print(f"{N}d {s} | M n={sm['n']} ac={sm['aciertos_pct']} RB={sm['RB_medio']} R={sm['R_neto_exness']} 10pb={sm['R_neto_10pb']} t={sm['t_R_exness']} racha={sm['peor_racha']} m+={sm['meses_pos_pct']} s+={sm['semanas_pos_pct']}"
                  f" | V n={sv['n']} ac={sv['aciertos_pct']} RB={sv['RB_medio']} R={sv['R_neto_exness']} 10pb={sv['R_neto_10pb']} t={sv['t_R_exness']} racha={sv['peor_racha']} m+={sv['meses_pos_pct']} s+={sv['semanas_pos_pct']}"
                  f" | inv {list(x['invertida'].values())} azar {list(x['azar'].values())} corr {list(x['corr_mensual_b042'].values())} dia42 {x['ops_en_dia_b042_pct']} propio {list(x['nivel_distinto_b042'].values())} igual {[list(y.values()) for y in x['nivel_igual_b042'].values()]}")
    resumen = {}
    for q in ('muestra', 'validacion'):
        rs = [x[q]['R_neto_exness'] for x in tabla.values()]
        resumen[q] = {'positivas': sum(r > 0 for r in rs), 'positivas_10pb': sum(x[q]['R_neto_10pb'] > 0 for x in tabla.values()),
                      'de': len(rs), 'mediana_R': round(float(np.median(rs)), 3), 'min_R': min(rs), 'max_R': max(rs),
                      't_max': max(x[q]['t_R_exness'] for x in tabla.values()),
                      'superan_azar': sum(x[q]['R_neto_exness'] > x['azar'][q] for x in tabla.values()),
                      'mediana_meses_pos': round(float(np.median([x[q]['meses_pos_pct'] for x in tabla.values()])), 1),
                      'invertida_negativa': sum(x['invertida'][q] < 0 for x in tabla.values())}
    print(json.dumps(resumen, ensure_ascii=False))
    for k in ('1d·5R', '5d·5R'):
        print(k, tabla[k]['muestra']['R_por_anio'], tabla[k]['validacion']['R_por_anio'])
    json.dump({'estudio': 'Robustez de B027 a parámetros vecinos', 'fecha': '2026-12-31', 'celdas': len(tabla),
               'tabla': tabla, 'resumen': resumen},
              open(os.path.join(BASE, 'estudio_robustez_b027.json'), 'w'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
