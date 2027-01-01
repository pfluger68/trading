"""Estudio e) 01-01-2027 · Noticias fuertes de EE. UU. y las reglas del oro (H029 y H035). Solo informa: no cambia reglas.

Fijado ANTES de mirar resultados:
  - Calendario con fechas EXACTAS: empleo (NFP) e IPC de los archivos de la BLS (bls.gov/bls/news-release/empsit.htm y cpi.htm,
    consultados el 01-01-2027; IPC del 10-12-2026 de usinflationcalculator.com), con los atrasos por los cierres del gobierno de
    2025-26; Fed del calendario ya usado en H022. Hora: 8:30 de Nueva York (empleo, IPC) y 14:00 (Fed), pasada a UTC.
    La vela del dato es la de 1 h que lo contiene (12 o 13 UTC; 18 o 19 UTC).
  - Reglas exactas de H029 (ema·3R·24h) y H035 (ema·atr·48h), R neto de Exness, por separado y como bloque (suma simple).
  - Grupos: 'abre en el dato' (entra en la apertura de la vela del dato o en la de la siguiente, o sea, con la vela del dato como
    señal); 'abierta en el dato' (entró antes y seguía abierta al abrir esa vela); 'resto'.
  - Las operaciones largas se cruzan con más noticias y además son las que ganan: comparar el R final de las abiertas con el resto
    está sesgado. Por eso, para las abiertas se mide el R que queda desde la apertura de la vela del dato (R final − R en ese punto).
  - Filtros (solo se informan): F1 no abrir en la vela del dato ni en la siguiente; F2 cerrar a la apertura de la vela del dato;
    F1+F2. Aproximación: no se agregan las operaciones que el filtro liberaría.
  - Azar: 1000 calendarios falsos (cada dato corrido al azar entre −10 y +10 días hábiles, misma hora, sin caer en día de dato).
    p = fracción de calendarios falsos con un R filtrado tan extremo como el real (dos colas).
  - Deslizamiento: la medición supone stop exacto; se cuenta cuántos stops caen en la vela del dato y cuánto costarían 10 y 20 pb más.
Uso: python3 investigacion/noticias_oro.py   (antes: datos.py oro)
"""
import os, sys, json
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE); sys.path.insert(0, os.path.join(BASE, 'hipotesis'))
import warnings; warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import motor
import h029_continuacion_retroceso_ema20 as h29
import h035_ruptura_extremo20_tendencia as h35

NFP = """2021-01-08 2021-02-05 2021-03-05 2021-04-02 2021-05-07 2021-06-04 2021-07-02 2021-08-06 2021-09-03 2021-10-08 2021-11-05 2021-12-03
2022-01-07 2022-02-04 2022-03-04 2022-04-01 2022-05-06 2022-06-03 2022-07-08 2022-08-05 2022-09-02 2022-10-07 2022-11-04 2022-12-02
2023-01-06 2023-02-03 2023-03-10 2023-04-07 2023-05-05 2023-06-02 2023-07-07 2023-08-04 2023-09-01 2023-10-06 2023-11-03 2023-12-08
2024-01-05 2024-02-02 2024-03-08 2024-04-05 2024-05-03 2024-06-07 2024-07-05 2024-08-02 2024-09-06 2024-10-04 2024-11-01 2024-12-06
2025-01-10 2025-02-07 2025-03-07 2025-04-04 2025-05-02 2025-06-06 2025-07-03 2025-08-01 2025-09-05 2025-11-20 2025-12-16
2026-01-09 2026-02-11 2026-03-06 2026-04-03 2026-05-08 2026-06-05 2026-07-02 2026-08-07 2026-09-04 2026-10-02 2026-11-06 2026-12-04""".split()
IPC = """2021-01-13 2021-02-10 2021-03-10 2021-04-13 2021-05-12 2021-06-10 2021-07-13 2021-08-11 2021-09-14 2021-10-13 2021-11-10 2021-12-10
2022-01-12 2022-02-10 2022-03-10 2022-04-12 2022-05-11 2022-06-10 2022-07-13 2022-08-10 2022-09-13 2022-10-13 2022-11-10 2022-12-13
2023-01-12 2023-02-14 2023-03-14 2023-04-12 2023-05-10 2023-06-13 2023-07-12 2023-08-10 2023-09-13 2023-10-12 2023-11-14 2023-12-12
2024-01-11 2024-02-13 2024-03-12 2024-04-10 2024-05-15 2024-06-12 2024-07-11 2024-08-14 2024-09-11 2024-10-10 2024-11-13 2024-12-11
2025-01-15 2025-02-12 2025-03-12 2025-04-10 2025-05-13 2025-06-11 2025-07-15 2025-08-12 2025-09-11 2025-10-24 2025-12-18
2026-01-13 2026-02-13 2026-03-11 2026-04-10 2026-05-12 2026-06-10 2026-07-14 2026-08-12 2026-09-11 2026-10-14 2026-11-10 2026-12-10""".split()
FED = """2021-01-27 2021-03-17 2021-04-28 2021-06-16 2021-07-28 2021-09-22 2021-11-03 2021-12-15
2022-01-26 2022-03-16 2022-05-04 2022-06-15 2022-07-27 2022-09-21 2022-11-02 2022-12-14
2023-02-01 2023-03-22 2023-05-03 2023-06-14 2023-07-26 2023-09-20 2023-11-01 2023-12-13
2024-01-31 2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18
2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09""".split()
INICIO = pd.Timestamp('2021-01-01', tz='UTC'); CORTE = pd.Timestamp(motor.CORTE, tz='UTC')
REPS = 1000
RNG = np.random.default_rng(101)


def vela(fecha, hora):
    return pd.Timestamp(f'{fecha} {hora}', tz='America/New_York').tz_convert('UTC').floor('h')


def marcar(o, O, ks):
    """Con las velas de dato ks: 'abre' (máscara), 'abierta' (máscara) y R al abrir la primera vela de dato con la operación abierta."""
    j, n = o.i.to_numpy(), o.horas.to_numpy().astype(int)
    abre = np.isin(j, ks) | np.isin(j - 1, ks)
    p = np.searchsorted(ks, j, side='right')                    # primer dato estrictamente posterior a la entrada
    k = np.where(p < len(ks), ks[np.minimum(p, len(ks) - 1)], 10**9)
    abierta = k <= j + n - 1                                    # seguía abierta al abrir la vela del dato
    kk = np.minimum(k, len(O) - 1)
    R_en = (o.lado.to_numpy() * (O[kk] - o.ent.to_numpy()) - o.costo.to_numpy()) / o.riesgo.to_numpy()
    return abre, abierta, R_en, k


def filtros(o, O, ks, tr):
    """Mejora en R de cada filtro frente a no filtrar, por tramo."""
    abre, ab, Ren, _ = marcar(o, O, ks); R = o.R.to_numpy(); out = {}
    for t, m in tr.items():
        f1 = -R[abre & m].sum(); f2 = (Ren - R)[ab & m].sum(); f12 = f1 + (Ren - R)[ab & ~abre & m].sum()
        out[t] = (f1, f2, f12)
    return out


def est(r):
    r = np.asarray(r, float)
    if len(r) < 2:
        return {'n': len(r), 'R_medio': round(float(r.mean()), 2) if len(r) else None}
    return {'n': len(r), 'aciertos_pct': round(float((r > 0).mean() * 100), 1), 'R_medio': round(float(r.mean()), 3),
            't': round(float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))), 2), 'R_total': round(float(r.sum()), 1)}


def main():
    x = h29.preparar('oro'); broker = motor.ACTIVOS['oro']['costo_broker']
    ops = {'H029': h29.operaciones(x, 'ema', '3R', 24, 'oro')}
    ops['H035'] = h35.operaciones(h35.preparar(), 'ema', 'atr', 48)
    for o in ops.values():
        o['costo'] = broker / 1e4 * o.ent; o['R'] = (o.pnl - o.costo) / o.riesgo
    ops = {k: o[o.fecha >= INICIO].reset_index(drop=True) for k, o in ops.items()}
    ops['BLOQUE'] = pd.concat([ops['H029'], ops['H035']], ignore_index=True)
    O = x.o.to_numpy(); rango = np.log(x.h / x.l).to_numpy(); idx = x.index
    pos = pd.Series(np.arange(len(x)), index=idx)
    ev = {'NFP': [vela(f, '08:30') for f in NFP], 'IPC': [vela(f, '08:30') for f in IPC], 'FED': [vela(f, '14:00') for f in FED]}
    faltan = [str(t) for v in ev.values() for t in v if t not in pos.index]
    K = {k: np.array(sorted(pos[t] for t in v if t in pos.index)) for k, v in ev.items()}
    K['TODAS'] = np.unique(np.concatenate(list(K.values())))
    res = {'faltan_velas': faltan, 'control_fechas': {}, 'grupos': {}, 'filtros': {}, 'stops': {}}
    for k in ('NFP', 'IPC', 'FED'):   # control de fechas sin mirar direcciones: la vela del dato debe ser mucho más grande
        q = [rango[p] / np.median([rango[p - 24 * d] for d in range(1, 29) if p - 24 * d >= 0 and idx[p - 24 * d].dayofweek < 5][:20]) for p in K[k]]
        res['control_fechas'][k] = {'n': len(q), 'rango_mediano_x': round(float(np.median(q)), 2), 'pct_mas_1,5x': round(float(np.mean(np.array(q) > 1.5) * 100))}
    # calendarios falsos
    dias = pd.DatetimeIndex(sorted({t for t in idx.normalize() if t.dayofweek < 5})); reales = {idx[p].normalize() for p in K['TODAS']}
    horas = [(dias.get_loc(idx[p].normalize()), idx[p].hour) for p in K['TODAS']]
    falsos = []
    for _ in range(REPS):
        c = []
        for d, h in horas:
            while True:
                s = d + int(RNG.integers(-10, 11))
                if 0 <= s < len(dias) and dias[s] not in reales and dias[s] + pd.Timedelta(hours=h) in pos.index:
                    break
            c.append(pos[dias[s] + pd.Timedelta(hours=h)])
        falsos.append(np.unique(c))
    for nom, o in ops.items():
        m = (o.fecha < CORTE).to_numpy(); tr = {'muestra': m, 'validacion': ~m}; R = o.R.to_numpy()
        res['grupos'][nom] = {}
        for e in ('TODAS', 'NFP', 'IPC', 'FED'):
            abre, ab, Ren, k = marcar(o, O, K[e])
            res['grupos'][nom][e] = {t: {'abre en el dato': est(R[abre & q]), 'abierta: R final': est(R[ab & ~abre & q]),
                'abierta: R desde el dato': est((R - Ren)[ab & ~abre & q]), 'resto': est(R[~abre & ~ab & q])} for t, q in tr.items()}
        abre, ab, Ren, k = marcar(o, O, K['TODAS'])
        real = filtros(o, O, K['TODAS'], tr); fal = [filtros(o, O, c, tr) for c in falsos]
        res['filtros'][nom] = {t: {'sin_filtro_R': round(float(R[q].sum()), 1), **{f: {'cambio_R': round(float(real[t][i]), 1),
            'azar_medio': round(float(np.mean([z[t][i] for z in fal])), 1),
            'pct_azar_menor': round(float(np.mean([z[t][i] < real[t][i] for z in fal]) * 100), 1)}
            for i, f in enumerate(('F1 no abrir', 'F2 cerrar antes', 'F1+F2'))}} for t, q in tr.items()}
        # stops dentro de una vela de dato (la última vela de la operación es de dato y cerró en −1R)
        fin = (o.i + o.horas - 1).to_numpy(); st = (np.abs(o.pnl + o.riesgo) < 1e-9).to_numpy() & np.isin(fin, K['TODAS'])
        pbR = (o.ent * 1e-4 / o.riesgo).to_numpy()
        res['stops'][nom] = {t: {'stops_en_vela_de_dato': int((st & q).sum()), 'de_stops_totales': int(((np.abs(o.pnl + o.riesgo) < 1e-9).to_numpy() & q).sum()),
                                 'costo_R_10pb': round(float(pbR[st & q].sum() * 10), 1), 'costo_R_20pb': round(float(pbR[st & q].sum() * 20), 1)} for t, q in tr.items()}
    json.dump(res, open(os.path.join(BASE, 'noticias_oro_resultado.json'), 'w'), ensure_ascii=False, indent=1)
    print('faltan', faltan, res['control_fechas'])
    for nom in ops:
        print('\n##', nom)
        for e, z in res['grupos'][nom].items():
            for t in z:
                print(f' {e:5s} {t[:3]}', ' | '.join(f"{g}: {list(s.values())}" for g, s in z[t].items()))
        for t in ('muestra', 'validacion'):
            print('  filtros', t, res['filtros'][nom][t]); print('  stops', t, res['stops'][nom][t])


if __name__ == '__main__':
    main()
