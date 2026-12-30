// Pruebas del vigía sin red: node avisos/cloudflare/prueba.mjs
import assert from 'node:assert/strict';
import { pasada, fmt } from './vigia.js';
const MIN = 60000, T = Date.UTC(2026, 11, 30, 15, 0, 20);
const id = t => t.toString(36) + 'abc';
let copia, precio, enviados, cae;
globalThis.fetch = async (url, o = {}) => {
  const ok = d => new Response(JSON.stringify(d));
  if (cae && url.includes(cae)) return new Response('', { status: 429 });
  if (url.includes('gist.')) return ok({ data: Object.fromEntries(Object.entries(copia).map(([k, v]) => [k, JSON.stringify(v)])) });
  if (url.includes('ntfy.sh')) { enviados.push(JSON.parse(o.body)); return ok({}); }
  if (url.includes('binance')) return ok(precio(+new URL(url).searchParams.get('startTime')).map(v => v.map(String)));
  throw new Error('url inesperada ' + url);
};
// Serie de velas de 1 minuto: f(t) → [apertura, máx, mín, cierre]
const serie = (hasta, f) => desde => { const r = []; for (let t = Math.ceil(desde / MIN) * MIN; t <= hasta; t += MIN) r.push([t, ...f(t)]); return r; };
const base = (alertas = [], pending = [], on = true) => ({ 'atalaya.push': { on, topic: 'canal' }, 'atalaya.alerts': { list: alertas }, 'atalaya.sim': { pending } });
const correr = async (est, ahora) => { enviados = []; const i = await pasada({ ATALAYA_GIST: 'x', GIST_OWNER: 'y' }, est, async () => {}, ahora); return i; };
const nuevo = () => ({ ultimo: T - MIN, bienvenida: 1 });
const plano = p => () => [p, p + 1, p - 1, p];

assert.equal(fmt(48715.5), '48.715,50'); assert.equal(fmt(1.2345), '1,2345'); assert.equal(fmt(1234567), '1.234.567,00'); assert.equal(fmt(0.5), '0,50000');

// alerta de precio: avisa una sola vez
copia = base([{ id: id(T - 60 * MIN), on: true, mkt: 'BTCUSDT', tipo: 'precio', precio: 100 }]);
let e = nuevo(); precio = serie(T, plano(100)); await correr(e, T); assert.equal(enviados.length, 1);
await correr(e, T + MIN); assert.equal(enviados.length, 0);
// no tocada / apagada / creada después del toque
e = nuevo(); precio = serie(T, plano(90)); await correr(e, T); assert.equal(enviados.length, 0);
copia['atalaya.alerts'].list[0].on = false; precio = serie(T, plano(100)); await correr(nuevo(), T); assert.equal(enviados.length, 0);
copia = base([{ id: id(T), on: true, mkt: 'BTCUSDT', tipo: 'precio', precio: 100 }]); await correr(nuevo(), T); assert.equal(enviados.length, 0);
// zona: solo al entrar, no si ya estaba adentro
copia = base([{ id: id(T - 60 * MIN), on: true, mkt: 'BTCUSDT', tipo: 'zona', desde: 99, hasta: 101 }]);
precio = serie(T, plano(100)); await correr(nuevo(), T); assert.equal(enviados.length, 0);
precio = serie(T, t => t > T - MIN ? [98, 100, 98, 100] : [90, 91, 89, 90]); await correr(nuevo(), T); assert.equal(enviados.length, 1);
// si ntfy o la fuente fallan, no se pierde: sale en una pasada posterior aunque el precio ya se haya ido
for (const c of ['ntfy', 'binance']) {
  copia = base([{ id: id(T - 60 * MIN), on: true, mkt: 'BTCUSDT', tipo: 'precio', precio: 100 }]);
  e = nuevo(); precio = serie(T + 9 * MIN, t => t > T - MIN && t <= T ? plano(100)() : plano(90)());
  cae = c; let i = await correr(e, T); assert.equal(enviados.length, 0); assert.equal(i.errores.length, 1);
  await correr(e, T + 4 * MIN); cae = null;
  await correr(e, T + 9 * MIN); assert.equal(enviados.length, 1, c); assert.deepEqual(e.atraso, {});
}
// órdenes: las cuatro combinaciones y el vencimiento
for (const [side, tipo, p, si] of [['buy', 'limit', 95, 0], ['buy', 'limit', 100, 1], ['buy', 'stop', 105, 0], ['buy', 'stop', 100, 1],
  ['sell', 'limit', 105, 0], ['sell', 'limit', 100, 1], ['sell', 'stop', 95, 0], ['sell', 'stop', 100, 1]]) {
  copia = base([], [{ id: 'o', mkt: 'BTCUSDT', side, tipo, price: p, created: T - 60 * MIN }]);
  precio = serie(T, plano(100)); await correr(nuevo(), T); assert.equal(enviados.length, si, side + tipo + p);
}
copia['atalaya.sim'].pending[0].expira = T - 11 * MIN; await correr(nuevo(), T); assert.equal(enviados.length, 0);
// interruptor apagado y bienvenida
copia = base([], [], false); assert.equal((await correr(nuevo(), T)).apagado, true);
copia = base(); e = {}; await correr(e, T); assert.equal(enviados.length, 1); await correr(e, T + MIN); assert.equal(enviados.length, 0);
console.log('Todo bien');
