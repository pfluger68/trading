// Vigía de alertas de Atalaya en Cloudflare Workers: corre cada minuto y avisa al celular (ntfy) cuando el precio
// llega a algo que puso el usuario: alertas a mano (precio o zona) y órdenes pendientes del simulador. Nunca el
// Plan del día ni las zonas automáticas. Misma lógica que avisos/vigia.py (que corría en GitHub, con horas de atraso).
//
// Secreto: ATALAYA_GIST (id del gist con la copia sincronizada). El canal de ntfy sale de esa copia; nunca se
// escribe en los registros ni en la página de estado, porque el repositorio y la dirección del Worker son públicos.

const ATALAYA = 'https://pfluger68.github.io/trading/atalaya/';
const MIN = 60000, HORA = 60 * MIN, DIA = 24 * HORA;
const VENTANA_MAX = 6 * HORA;      // no mirar más de 6 h hacia atrás
const MARGEN = 2 * MIN;

export const MERCADOS = {
  ...Object.fromEntries(['BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT', 'ADAUSDT', 'TRXUSDT',
    'AVAXUSDT', 'LINKUSDT', 'PAXGUSDT'].map(s => [s, ['binance', s]])),
  EURUSD: ['kraken', 'ZEURZUSD'], GBPUSD: ['kraken', 'ZGBPZUSD'], USDCHF: ['kraken', 'USDCHF'], USDCAD: ['kraken', 'ZUSDZCAD'],
  AUDUSD: ['kraken', 'AUDUSD'], EURGBP: ['kraken', 'EURGBP'], EURCHF: ['kraken', 'EURCHF'],
  USDJPY: ['hyper', 'xyz:JPY'], XAUUSD: ['hyper', 'xyz:GOLD'], XAGUSD: ['hyper', 'xyz:SILVER'],
  WTIUSD: ['hyper', 'xyz:CL'], BRENTUSD: ['hyper', 'xyz:BRENTOIL'],
};
const NOMBRES = { BTCUSDT: 'BTC/USDT', ETHUSDT: 'ETH/USDT', XAUUSD: 'XAU/USD (oro)', XAGUSD: 'XAG/USD (plata)',
  WTIUSD: 'WTI (petróleo)', BRENTUSD: 'Brent (petróleo)', PAXGUSDT: 'PAXG/USDT', USDJPY: 'USD/JPY', EURUSD: 'EUR/USD', GBPUSD: 'GBP/USD' };

async function pedir(url, opciones = {}) {
  const r = await fetch(url, { ...opciones, headers: { 'User-Agent': 'atalaya-vigia', ...(opciones.headers || {}) },
    signal: AbortSignal.timeout(10000) });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r;
}

async function leerCopia(env, ahora) {
  const r = await pedir(`https://gist.githubusercontent.com/${env.GIST_OWNER}/${env.ATALAYA_GIST.trim()}/raw/atalaya.json?t=${ahora}`);
  return r.json();
}

// Velas de 1 minuto [t_ms, apertura, máximo, mínimo, cierre] desde desde_ms (incluye la que está en curso).
export async function velas(mercado, desde, ahora) {
  const [fuente, sim] = MERCADOS[mercado];
  if (fuente === 'binance') {
    const d = await (await pedir(`https://data-api.binance.vision/api/v3/klines?symbol=${sim}&interval=1m&startTime=${desde}&limit=1000`)).json();
    return d.map(x => [+x[0], +x[1], +x[2], +x[3], +x[4]]);
  }
  if (fuente === 'kraken') {
    const d = await (await pedir(`https://api.kraken.com/0/public/OHLC?pair=${sim}&interval=1&since=${Math.floor(desde / 1000) - 60}`)).json();
    if (d.error?.length) throw new Error('Kraken: ' + d.error[0]);
    const filas = Object.entries(d.result).find(([k]) => k !== 'last')[1];
    return filas.map(x => [x[0] * 1000, +x[1], +x[2], +x[3], +x[4]]).filter(v => v[0] >= desde);
  }
  const d = await (await pedir('https://api.hyperliquid.xyz/info', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ type: 'candleSnapshot', req: { coin: sim, interval: '1m', startTime: desde, endTime: ahora } }) })).json();
  return d.map(x => [+x.t, +x.o, +x.h, +x.l, +x.c]);
}

// Atalaya arma el id con Date.now() en base 36 más 3 letras al azar.
const creadaMs = a => parseInt(String(a.id || '').slice(0, -3), 36) || 0;
const minutoSiguiente = t => (Math.floor(t / MIN) + 1) * MIN;

export function fmt(x) {
  const [ent, dec] = Math.abs(x).toFixed(x >= 100 ? 2 : x >= 1 ? 4 : 5).split('.');
  return ent.replace(/\B(?=(\d{3})+$)/g, '.') + ',' + dec;
}

async function avisar(canal, titulo, texto, mercado) {
  await pedir('https://ntfy.sh/', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ topic: canal, title: titulo, message: texto, tags: ['bell'], priority: 4, click: `${ATALAYA}${mercado ? '#' + mercado : ''}` }) });
}

// Una pasada. `estado` se modifica; `guardar` lo persiste (se llama apenas sale cada aviso, para no repetirlo).
export async function pasada(env, estado, guardar, ahora = Date.now()) {
  const inf = { alertas: 0, ordenes: 0, enviados: 0, errores: [] };
  if (!env.ATALAYA_GIST) { inf.errores.push('Falta el secreto ATALAYA_GIST'); return inf; }
  let copia;
  try { copia = await leerCopia(env, ahora); }
  catch (e) { inf.errores.push('No pude leer la copia de Atalaya: ' + e.message); return inf; }  // no avanza: se recupera después
  const datos = copia.data || {}, leer = k => JSON.parse(datos[k] || '{}');
  const push = leer('atalaya.push'), canal = push.topic;
  const avisadas = estado.avisadas ||= {}, atraso = estado.atraso ||= {};
  const ultimo = estado.ultimo || ahora - 20 * MIN;
  if (!push.on || !canal) { estado.ultimo = ahora; estado.atraso = {}; inf.apagado = true; await guardar(); return inf; }

  if (!estado.bienvenida) {
    try {
      await avisar(canal, 'Avisos de Atalaya funcionando', 'El vigía nuevo ya revisa tus alertas cada minuto.', '');
      estado.bienvenida = ahora; await guardar();
    } catch (e) { inf.errores.push('ntfy: ' + e.message); }
  }

  const cache = {}, fallo = new Set();
  const inicio = m => Math.max((atraso[m] ?? ultimo) - MARGEN, ahora - VENTANA_MAX);
  const traer = m => cache[m] ||= velas(m, inicio(m), ahora);
  const revisar = async (m, clave, desdeCreada, toca) => {
    if (avisadas[clave]) return;
    try {
      const desde = Math.max(inicio(m), desdeCreada);
      const msg = toca((await traer(m)).filter(v => v[0] >= desde));
      if (!msg) return;
      await avisar(canal, msg[0], msg[1], m);
      avisadas[clave] = ahora; inf.enviados++; await guardar();
    } catch (e) { fallo.add(m); inf.errores.push(`${m}: ${e.message}`); }  // se reintenta en la próxima pasada
  };

  const alertas = (leer('atalaya.alerts').list || []).filter(a => a.on && MERCADOS[a.mkt] && ['precio', 'zona'].includes(a.tipo));
  const ordenes = (leer('atalaya.sim').pending || []).filter(o => MERCADOS[o.mkt]);
  inf.alertas = alertas.length; inf.ordenes = ordenes.length;
  const hoy = new Date(ahora).toISOString().slice(0, 10);

  for (const a of alertas) {
    const nombre = NOMBRES[a.mkt] || a.mkt, nota = a.nota ? ' · ' + a.nota : '';
    await revisar(a.mkt, a.tipo === 'precio' ? a.id : `${a.id}:${hoy}`, minutoSiguiente(creadaMs(a)), vs => {
      if (!vs.length) return null;
      const precio = fmt(vs.at(-1)[4]);
      if (a.tipo === 'precio') {
        const p = +a.precio;
        if (!vs.some(v => v[3] <= p && p <= v[2])) return null;
        return [`${nombre} ${vs[0][1] < p ? 'subió a' : 'bajó a'} ${fmt(p)}`, `Tu alerta de ${nombre} en ${fmt(p)} se tocó. Precio ahora: ${precio}.${nota}`];
      }
      const lo = +a.desde, hi = +a.hasta, dentro = vs.map(v => v[3] <= hi && v[2] >= lo);
      if (!dentro.some((d, k) => d && k > 0 && !dentro[k - 1])) return null;
      return [`${nombre} entró en tu zona ${fmt(lo)}–${fmt(hi)}`, `El precio entró en tu zona de ${nombre}. Precio ahora: ${precio}.${nota}`];
    });
  }

  for (const o of ordenes) {
    if (o.expira && ahora > o.expira + 10 * MIN) continue;
    const p = +o.price, compra = o.side === 'buy', limite = o.tipo === 'limit', nombre = NOMBRES[o.mkt] || o.mkt;
    const baja = compra === limite;   // compra límite o venta stop: se activan cuando el precio baja hasta p
    await revisar(o.mkt, 'orden:' + o.id, minutoSiguiente(+o.created || 0), vs => {
      if (!vs.some(v => (!o.expira || v[0] < o.expira) && (baja ? v[3] <= p : v[2] >= p))) return null;
      const n = x => x == null ? '—' : fmt(+x);
      return [`${nombre}: se activó tu ${compra ? 'compra' : 'venta'} en ${fmt(p)}`,
        `Tu orden pendiente del simulador se activó. SL ${n(o.sl)} · TP ${n(o.tp)}. Precio ahora: ${fmt(vs.at(-1)[4])}.`];
    });
  }

  // Los mercados que fallaron se retoman desde donde quedaron; los demás avanzan.
  estado.atraso = Object.fromEntries([...fallo].map(m => [m, atraso[m] ?? ultimo]));
  estado.ultimo = ahora;
  for (const [k, t] of Object.entries(avisadas)) if (ahora - t > 30 * DIA) delete avisadas[k];
  await guardar();
  return inf;
}

// Memoria única y consistente: evita avisos repetidos entre una pasada y la siguiente.
export class Vigia {
  constructor(state, env) { this.storage = state.storage; this.env = env; }
  async fetch(req) {
    if (new URL(req.url).pathname === '/estado') return Response.json((await this.storage.get('informe')) || { pasada: null });
    if (this.corriendo) return new Response('ocupado');
    this.corriendo = true;
    try {
      const estado = (await this.storage.get('estado')) || {};
      const inf = await pasada(this.env, estado, () => this.storage.put('estado', estado));
      const informe = { pasada: new Date().toISOString(), ...inf };
      await this.storage.put('informe', informe);
      console.log(JSON.stringify(informe));
      return Response.json(informe);
    } finally { this.corriendo = false; }
  }
}

const vigia = env => env.VIGIA.get(env.VIGIA.idFromName('unico'));

export default {
  async scheduled(evento, env) { await vigia(env).fetch('https://vigia/correr'); },
  // Página de estado (solo lectura): última pasada, cantidad de alertas y errores. Sin precios ni canal.
  async fetch(req, env) { return vigia(env).fetch('https://vigia/estado'); },
};
