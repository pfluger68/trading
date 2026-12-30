# Avisos al celular en Cloudflare

Revisa el precio cada minuto y avisa por ntfy. Reemplaza a `avisos/vigia.py` en GitHub Actions, que corría con horas de atraso.

1. En dash.cloudflare.com: **Workers & Pages → Create application**, conectar GitHub y elegir este repositorio.
2. Nombre del proyecto: `atalaya-avisos`. Build command: vacío. Deploy command: `npx wrangler deploy`. Root directory: `avisos/cloudflare`.
3. Después del primer despliegue: **Settings → Variables and Secrets → Add**, tipo **Secret**, nombre `ATALAYA_GIST`
   (el mismo valor que muestra Atalaya en "Avisos al celular").
4. Llega al celular el aviso "Avisos de Atalaya funcionando". Recién ahí se apaga la tarea de GitHub.

La dirección del Worker muestra la última pasada y los errores (sin precios, canal ni secreto).
Pruebas sin red: `node avisos/cloudflare/prueba.mjs`.
