"""Estudio d) 31-12 · Cartera con riesgo ajustado: bloque del oro (H029+H035, punto 8 del plan de junio) + B042 (BTC).

Todo fijado ANTES de mirar resultados; las reglas son las de cartera_reglas.py, sin tocar nada:
  - Bloque ORO, riesgo compartido (punto 8): si al entrar una regla la otra está abierta, entra con la MITAD.
    Sensibilidad: 'mitades' (cada regla siempre con 0,5; así la suma nunca supera 1).
  - Parada: si las operaciones del bloque CERRADAS en el trimestre calendario suman <= −8 R (ponderadas por tamaño),
    no hay entradas nuevas hasta el trimestre siguiente. Las abiertas siguen. Solo usa cierres anteriores a la entrada.
  - Riesgo por bloque: el mismo riesgo de caída para cada bloque. f = 6 % / (peor caída del bloque en R, SOLO muestra),
    para que la suma de las dos peores caídas sea 12 % (el techo del punto 7). En la validación no se ajusta nada.
  - Referencias: 1 % por operación en todo; sin parada. Sensibilidad del umbral (−4…−12): se informa, no se elige.
La cuenta se compone: cada operación arriesga f × saldo al entrar y el resultado se anota al cerrar (sin flotante).
Control de la parada: R barajados con el mismo calendario (añadido tras la primera corrida; no cambia nada de lo anterior).
Netos de Exness. Muestra 2021 → 2024-06, validación 2024-07 → hoy. Meses y trimestres por fecha de cierre.
Uso: python3 investigacion/cartera_riesgo.py   (antes: datos.py oro y datos.py btc)
"""
import os, json
import numpy as np, pandas as pd
import cartera_reglas as cr

BASE = os.path.dirname(os.path.abspath(__file__))
OBJ_BLOQUE = 6.0      # % de la cuenta por bloque
PARADA = -8.0


def trim(t):
    return (t.year, (t.month - 1) // 3)


def bloque_oro(R, modo='mitad_si_abierta', parada=PARADA):
    """Devuelve las operaciones del bloque con peso, R ponderado y si la parada las omite."""
    o = pd.concat([R[k].assign(regla=k) for k in ('H029', 'H035')])
    o['cierre'] = o.fecha + pd.to_timedelta(o.horas, unit='h')
    o = o.sort_values(['fecha', 'regla']).reset_index(drop=True)
    hechas, peso, omit = [], [], []
    for r in o.itertuples():
        q = trim(r.fecha)
        acum = sum(x['R'] for x in hechas[-200:] if x['cierre'] <= r.fecha and trim(x['cierre']) == q)
        om = parada is not None and acum <= parada
        otra = any(x['cierre'] > r.fecha and x['regla'] != r.regla for x in hechas[-10:])
        w = 0.5 if (modo == 'mitades' or otra) else 1.0
        if not om:
            hechas.append({'cierre': r.cierre, 'R': w * r.R, 'regla': r.regla})
        peso.append(w); omit.append(om)
    o['Rw'] = o.R * peso; o['omitida'] = omit; o['bloque'] = 'ORO'
    return o


def caida_R(s):
    eq = np.r_[0, s.cumsum()]
    return float((eq - np.maximum.accumulate(eq)).min())


def cuenta(ops, f):
    """Saldo compuesto. f: fracción por bloque. Devuelve serie de resultados (en % del saldo) por cierre."""
    ev = sorted([(r.fecha, 1, i) for i, r in enumerate(ops.itertuples())] +
                [(r.cierre, 0, i) for i, r in enumerate(ops.itertuples())], key=lambda e: (e[0], e[1]))
    Rw, bl = ops.Rw.to_numpy(), ops.bloque.to_numpy()
    s, riesgo, fechas, saldos = 1.0, {}, [], []
    for t, entra, i in ev:
        if entra:
            riesgo[i] = f[bl[i]] * s
        else:
            s += riesgo[i] * Rw[i]; fechas.append(t); saldos.append(s)
    return pd.Series(saldos, index=pd.DatetimeIndex(fechas))


def resumen(ops, f, a, b):
    o = ops[(ops.fecha >= a) & (ops.fecha < b)].sort_values('cierre').reset_index(drop=True)
    eq = cuenta(o, f)
    v = np.r_[1.0, eq.to_numpy()]
    eq.index = eq.index.tz_localize(None)
    fila = {'n': len(o), 'R_total': round(float(o.Rw.sum()), 1), 'peor_caida_R': round(caida_R(o.Rw), 1),
            'peor_caida_pct': round(float((v / np.maximum.accumulate(v) - 1).min() * 100), 1),
            'total_pct': round(float(v[-1] - 1) * 100, 1),
            'anual_pct': round(float(v[-1] ** (365.25 / (b - a).days) - 1) * 100, 1)}
    for nom, fr in (('meses', 'M'), ('trimestres', 'Q')):
        idx = pd.period_range(a.tz_localize(None), (b - pd.Timedelta(days=1)).tz_localize(None), freq=fr)
        fin = eq.groupby(eq.index.to_period(fr)).last().reindex(idx).ffill().fillna(1.0)
        ret = fin / fin.shift(1).fillna(1.0) - 1
        fila[nom + '_pos_pct'] = round(float((ret > 0).mean() * 100)); fila['peor_' + nom] = round(float(ret.min() * 100), 1)
    return fila


def main():
    R = cr.reglas()
    b42 = R['B042'].copy(); b42['cierre'] = b42.fecha + pd.to_timedelta(b42.horas, unit='h')
    b42['Rw'] = b42.R; b42['bloque'] = 'BTC'; b42['regla'] = 'B042'; b42['omitida'] = False
    fin = max(d.fecha.max() for d in (R['H029'], R['H035'], b42)) + pd.Timedelta(hours=1)
    T = {'muestra': (cr.INICIO, cr.CORTE), 'validacion': (cr.CORTE, fin)}
    en = lambda o, t: o[(o.fecha >= T[t][0]) & (o.fecha < T[t][1])]
    act = lambda o: o[~o.omitida]
    res = {'riesgo': {}, 'carteras': {}, 'parada': {}, 'umbral': {}}
    for modo in ('mitad_si_abierta', 'mitades'):
        con, sin = bloque_oro(R, modo), bloque_oro(R, modo, None)
        f = {}
        for nb, o in (('ORO', act(con)), ('BTC', b42)):
            dd = caida_R(en(o, 'muestra').sort_values('cierre').Rw)
            f[nb] = OBJ_BLOQUE / -dd / 100
            res['riesgo'].setdefault(modo, {})[nb] = {'peor_caida_R_muestra': round(dd, 1), 'riesgo_por_op_pct': round(f[nb] * 100, 3)}
        uno = {'ORO': 0.01, 'BTC': 0.01}
        casos = {'cartera ajustada con parada': ([act(con), b42], f), 'cartera ajustada sin parada': ([sin, b42], f),
                 'cartera 1 % con parada': ([act(con), b42], uno), 'cartera 0,5 % con parada': ([act(con), b42], {'ORO': 0.005, 'BTC': 0.005}), 'solo ORO con parada': ([act(con)], f),
                 'solo ORO sin parada': ([sin], f), 'solo BTC': ([b42], f)}
        for k, (l, ff) in casos.items():
            o = pd.concat(l, ignore_index=True)
            res['carteras'].setdefault(modo, {})[k] = {t: resumen(o, ff, *T[t]) for t in T}
        # efecto de la parada: operaciones omitidas, por trimestre de entrada
        q = con.fecha.dt.tz_localize(None).dt.to_period('Q').astype(str)
        om = con[con.omitida]
        res['parada'][modo] = {t: {'omitidas': int(len(en(om, t))), 'R_omitido': round(float(en(om, t).Rw.sum()), 1),
                                   'R_medio_omitidas': round(float(en(om, t).Rw.mean()), 3) if len(en(om, t)) else None,
                                   'R_medio_hechas': round(float(en(act(con), t).Rw.mean()), 3)} for t in T}
        res['parada'][modo]['por_trimestre'] = {k: {'desde': str(g.fecha.min())[:10], 'omitidas': int(len(g)), 'R_omitido': round(float(g.Rw.sum()), 1)}
                                                for k, g in om.groupby(q[om.index])}
        for u in (-4, -6, -8, -10, -12):
            c = bloque_oro(R, modo, u); oo = c[c.omitida]
            res['umbral'].setdefault(modo, {})[u] = {t: {'R_omitido': round(float(en(oo, t).Rw.sum()), 1), 'n': int(len(en(oo, t))),
                'caida_R': round(caida_R(en(act(c), t).sort_values('cierre').Rw), 1)} for t in T}
    # azar: mismo calendario y tamaños, con los R de cada regla barajados dentro de su tramo (300 veces). Si la parada
    # solo aprovecha rachas casuales, el R omitido real no debería ser peor que el de los barajados.
    rng = np.random.default_rng(31)
    sim = {t: [] for t in T}
    for _ in range(300):
        Rb = {}
        for k in ('H029', 'H035'):
            d = R[k].copy(); v = d.R.to_numpy().copy()
            for m in (d.fecha < cr.CORTE, d.fecha >= cr.CORTE):
                ii = np.flatnonzero(m.to_numpy()); v[ii] = v[rng.permutation(ii)]
            d['R'] = v; Rb[k] = d
        c = bloque_oro(Rb); oo = c[c.omitida]
        for t in T:
            sim[t].append(float(en(oo, t).Rw.sum()))
    res['azar_parada'] = {t: {'R_omitido_medio': round(float(np.mean(z)), 1), 'p5': round(float(np.percentile(z, 5)), 1),
                              'pct_barajados_igual_o_peor': round(float(np.mean(np.array(z) <= res['parada']['mitad_si_abierta'][t]['R_omitido']) * 100), 1)}
                          for t, z in sim.items()}
    print('azar de la parada', res['azar_parada'])
    json.dump(res, open(os.path.join(BASE, 'cartera_riesgo_resultado.json'), 'w'), ensure_ascii=False, indent=1)
    for m in res['riesgo']:
        print('\n#', m, res['riesgo'][m])
        for k, z in res['carteras'][m].items():
            for t in T:
                print(f'  {k:28s} {t[:3]}', z[t])
        print('  parada', res['parada'][m]); print('  umbral', res['umbral'][m])


if __name__ == '__main__':
    main()
