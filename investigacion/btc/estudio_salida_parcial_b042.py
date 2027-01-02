"""Estudio 02-01-2027 · f) "B042 con salida parcial" (solo informa: no cambia la regla en seguimiento).

Las MISMAS entradas y el mismo stop inicial de B042 (sma200 · 0,5 ATR diario · máx. 48 h). Tres gestiones FIJADAS antes de mirar:
  unica5R  : todo a 5R (la regla en seguimiento).
  mitad2R  : mitad en 2R y mitad en 5R; el stop de la mitad que queda no se mueve.
  be2R     : todo a 5R, pero el stop pasa a la entrada cuando el precio llega a 2R.
Se compara consistencia (meses y semanas positivos, peor caída, peor racha), no solo R total. No se elige ninguna.
Velas de 1 h, stop primero si coinciden. Ambigüedad de be2R: en la vela que llega a 2R no se sabe si después volvió a la
entrada. Base: el stop nuevo rige desde la vela siguiente, salvo que esa vela CIERRE del otro lado de la entrada (seguro que
volvió). Pesimista: también sale si esa vela (que no sea la de entrada) tocó la entrada en cualquier momento.
Costo: 2 pb (Exness) y 10 pb; aparte, 2 pb + swap de 20 % anual (supuesto del 01-01), media noche por la mitad que salió.
Control: señal invertida, azar (otra fecha al azar del mismo tramo, misma hora, lado y stop en %) y la misma comparación en ETH.
Uso: python3 investigacion/btc/estudio_salida_parcial_b042.py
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
import estudio_swap_b042 as sw

GEST = ['unica5R', 'mitad2R', 'be2R', 'be2R_pesimista']
MAX_H = b27.MAX_H


def simular(H, L, C, i0, lado, ent, riesgo, gestion):
    """Lista de tramos (peso, R bruto, horas)."""
    fin = min(i0 + MAX_H, len(C) - 1)
    fav, con = (H, L) if lado == 1 else (L, H)
    r = lambda p: lado * (p - ent) / riesgo
    stop, peso, out, be = -1.0, 1.0, [], False
    for j in range(i0, fin + 1):
        h = j - i0 + 1; mx, mn, ci = r(fav[j]), r(con[j]), r(C[j])
        if mn <= stop:
            return out + [(peso, stop, h)]
        if gestion == 'mitad2R' and peso == 1.0 and mx >= 2:
            out.append((0.5, 2.0, h)); peso = 0.5
        if mx >= 5:
            return out + [(peso, 5.0, h)]
        if gestion.startswith('be2R') and not be and mx >= 2:
            be, stop = True, 0.0
            if ci <= 0 or (gestion == 'be2R_pesimista' and j > i0 and mn <= 0):
                return out + [(peso, 0.0, h)]
    return out + [(peso, r(C[fin]), fin - i0 + 1)]


def aplicar(df, h1, gestion):
    H, L, C = (h1[k].to_numpy() for k in 'hlc')
    i = h1.index.searchsorted(pd.DatetimeIndex(df['fecha']))
    legs = [simular(H, L, C, a, l, e, k, gestion) for a, l, e, k in zip(i, df.lado, df.ent, df.riesgo)]
    R = np.array([sum(p * r for p, r, _ in x) for x in legs])
    noc = np.zeros(len(df))
    for k in range(max(len(x) for x in legs)):      # noches de cada tramo, ponderadas por su peso
        t = df.assign(horas=[x[k][2] if k < len(x) else 1 for x in legs])
        noc += sw.noches(t) * np.array([x[k][0] if k < len(x) else 0 for x in legs])
    return R, noc


def netos(df, R, noc, costo, tasa=0):
    return pd.Series(R - (costo + noc * tasa / 365 * 100) / 1e4 * df['ent'].to_numpy() / df['riesgo'].to_numpy(), index=pd.DatetimeIndex(df['fecha']))


def resumen(R):
    s = R.copy(); s.index = s.index.tz_localize(None)
    mes = s.groupby(s.index.to_period('M')).sum(); sem = s.groupby(s.index.to_period('W')).sum(); tri = s.groupby(s.index.to_period('Q')).sum()
    todos = mes.reindex(pd.period_range(mes.index.min(), mes.index.max(), freq='M'), fill_value=0)
    g, p = R[R > 0], R[R <= 0]; rb = g.mean() / -p.mean(); cu = R.cumsum()
    caida = float((cu - np.maximum(cu.cummax(), 0)).min())
    return {'n': len(R), 'por_semana': round(len(R) / ((R.index.max() - R.index.min()).days / 7), 2),
            'aciertos_pct': round((R > 0).mean() * 100, 1), 'RB': round(rb, 2), 'equilibrio_pct': round(100 / (1 + rb), 1),
            'R_medio': round(R.mean(), 3), 't': round(R.mean() / (R.std(ddof=1) / len(R) ** .5), 2), 'R_total': round(R.sum(), 1),
            'desvio_R': round(R.std(ddof=1), 2), 'peor_caida_R': round(caida, 1), 'R_total_sobre_caida': round(R.sum() / -caida, 2),
            'peor_racha': b27.peor_racha(R.round(6).tolist()), 'racha_sin_ganar_menos_0.5R': b27.peor_racha([-1 if x < -.5 else 1 for x in R]),
            'semanas_pos_pct': round((sem > 0).mean() * 100, 1), 'meses_pos_pct': round((mes > 0).mean() * 100, 1),
            'meses_pos_pct_contando_vacios': round((todos > 0).mean() * 100, 1), 'trimestres_pos_pct': round((tri > 0).mean() * 100, 1),
            'peor_mes_R': round(mes.min(), 1), 'n_meses': len(mes), 'meses_pos': int((mes > 0).sum())}


def azar(df, h1, reps, rng):
    """R medio neto 2 pb por gestión con entradas en otra fecha al azar del mismo tramo, misma hora, lado y stop en %."""
    H, L, C = (h1[k].to_numpy() for k in 'hlc'); O = h1['o'].to_numpy()
    f = pd.DatetimeIndex(df['fecha']); a = h1.index.searchsorted(f.min()); b = h1.index.searchsorted(f.max())
    hora = h1.index.hour.to_numpy(); pools = {h: a + np.flatnonzero(hora[a:b] == h) for h in range(24)}
    sp = (df.riesgo / df.ent).to_numpy(); lados = df.lado.to_numpy()
    acc = {g: [] for g in GEST[:3]}
    for _ in range(reps):
        ii = [int(rng.choice(pools[h])) for h in f.hour]
        for g in acc:
            acc[g].append(np.mean([sum(p * r for p, r, _ in simular(H, L, C, i, l, O[i], s * O[i], g)) - 2e-4 / s for i, l, s in zip(ii, lados, sp)]))
    return {g: {'media': round(float(np.mean(x)), 3), 'p95': round(float(np.percentile(x, 95)), 3)} for g, x in acc.items()}


def estudiar(h1, d1, reps=0):
    ctx = b42.contexto(d1); ctx = ctx[ctx.index >= pd.Timestamp('2019-01-01', tz='UTC')]
    reg, inv = (b42.operaciones(h1, ctx, 'sma200', 0.5, '5R', invertida=k) for k in (False, True))
    rng = np.random.default_rng(42); boot = np.random.default_rng(7); res = {}
    for q, x, y in zip(('muestra', 'validacion'), b27.tramos(reg), b27.tramos(inv)):
        r = {}; base = None
        for g in GEST:
            R, noc = aplicar(x, h1, g); Ri, ni = aplicar(y, h1, g)
            if g == 'unica5R':
                assert np.allclose(R, (x.pnl / x.riesgo)), 'la gestión única no reproduce B042'
            N = netos(x, R, noc, 2); r[g] = {'exness_2pb': resumen(N), 'perp_10pb': resumen(netos(x, R, noc, 10)),
                 'exness_swap20': resumen(netos(x, R, noc, 2, 20)), 'invertida_R_medio': round(netos(y, Ri, ni, 2).mean(), 3),
                 'por_anio': N.groupby(N.index.year).sum().round(1).to_dict(),
                 'por_lado': {s: round(N[(x.lado == l).to_numpy()].mean(), 3) for s, l in (('compras', 1), ('ventas', -1))}}
            if base is None:
                base = N
            else:      # diferencia por operación y de meses positivos, con remuestreo de meses enteros
                d = N - base; m = N.index.tz_localize(None).to_period('M')
                M = pd.DataFrame({'d': d.groupby(m).sum(), 'n': d.groupby(m).size(), 'a': N.groupby(m).sum() > 0, 'b': base.groupby(m).sum() > 0})
                k = boot.integers(0, len(M), (4000, len(M))); V = M.to_numpy(float)[k]
                dr = V[:, :, 0].sum(1) / V[:, :, 1].sum(1); dm = (V[:, :, 2] - V[:, :, 3]).mean(1) * 100
                r[g]['contra_unica'] = {'dif_R_medio': round(d.mean(), 3), 'ic95_R': np.percentile(dr, [2.5, 97.5]).round(3).tolist(),
                    'dif_meses_pos_pp': round((M.a.mean() - M.b.mean()) * 100, 1), 'ic95_meses_pp': np.percentile(dm, [2.5, 97.5]).round(1).tolist(),
                    'mejoran': int((d > 1e-9).sum()), 'empeoran': int((d < -1e-9).sum())}
        Ru = aplicar(x, h1, 'unica5R')[0]
        H, L, C = (h1[k].to_numpy() for k in 'hlc'); i = h1.index.searchsorted(pd.DatetimeIndex(x.fecha))
        toca2 = np.array([len(simular(H, L, C, a, l, e, k, 'mitad2R')) == 2 for a, l, e, k in zip(i, x.lado, x.ent, x.riesgo)])
        fin = Ru[toca2]
        r['recorrido'] = {'llegan_2R': int(toca2.sum()), 'pct': round(toca2.mean() * 100, 1), 'de_esas_5R': int((fin > 4.999).sum()),
                          'de_esas_stop': int((fin < -.999).sum()), 'de_esas_tiempo': int(((fin > -.999) & (fin < 4.999)).sum()),
                          'de_esas_R_bruto_medio_final': round(fin.mean(), 2), 'de_esas_tiempo_R_medio': round(fin[(fin > -.999) & (fin < 4.999)].mean(), 2)}
        if reps:
            r['azar'] = azar(x, h1, reps, rng)
        res[q] = r
    return res


def main():
    h1 = motor.cargar('1h'); d1 = motor.cargar('1d')
    h1 = h1[h1.index >= pd.Timestamp('2018-12-01', tz='UTC')]
    res = {'BTC': estudiar(h1, d1, reps=int(os.environ.get('REPS', 200)))}
    def leer(iv):
        df = pd.read_csv(os.path.join(motor.DATOS, f'ETHUSDT_{iv}.csv')); df.index = pd.to_datetime(df.pop('t'), unit='s', utc=True); return df
    if os.path.exists(os.path.join(motor.DATOS, 'ETHUSDT_1h.csv')):
        res['ETH'] = estudiar(leer('1h'), leer('1d'))
    json.dump({'estudio': 'B042 con salida parcial', 'fecha': '2027-01-02', 'gestiones': GEST, 'resultado': res},
              open(os.path.join(BASE, 'estudio_salida_parcial_b042.json'), 'w'), ensure_ascii=False, indent=1, default=float)
    for s in res:
        for q in res[s]:
            r = res[s][q]; print('##', s, q, r['recorrido'], r.get('azar'))
            for g in GEST:
                print(' ', g, r[g]['exness_2pb']); print('     10pb', r[g]['perp_10pb']['R_medio'], 'swap20', {k: r[g]['exness_swap20'][k] for k in ('R_medio', 't', 'meses_pos_pct', 'peor_caida_R')},
                      'inv', r[g]['invertida_R_medio'], r[g]['por_lado'], r[g]['por_anio'], r[g].get('contra_unica'))


if __name__ == '__main__':
    main()
