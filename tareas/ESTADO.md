# Estado del proyecto (para retomar en una conversación nueva)

Última actualización: 2 de diciembre de 2026 (tarde), por Claude.

## Cómo trabajamos

- Claude diseña, escribe las fichas (`tareas/Txx-*.md`) y audita. Antigravity (Gemini, en la terminal) y Copilot (en VS Code) implementan. Lucio comitea.
- Nada se comitea sin la auditoría de Claude. Las reglas están en `AGENTS.md`.
- Las pruebas de auditoría que armó Claude están en `tests/auditoria/` (scripts de referencia: hay que ajustarles las rutas para correrlos).

## Hecho y auditado

- Mesas con QR para pedir (token por mesa, validado en el servidor).
- Cobro con QR de Mercado Pago en el mostrador, en modo `hybrid` (T01, T01b, T02, T04, T05): una sola order activa, productos en el cobro y QR fijo para imprimir.
- Pantalla de Pedidos con pitido y notificación, estados y cancelación que devuelve el stock (T07, T08).
- Menú de mesa sin WhatsApp (T09) y QR de mesas con la dirección pública si está `APP_URL` (T06).
- App publicada en Railway (proyecto `overflowing-spirit`, servicio `hilda-cafecito-web`, volumen en `/data`), dominio `hildacafecito.com.ar` vía Cloudflare.
- Pagar desde la mesa con Checkout Pro (T03), Railway firme (T10), webhooks de Mercado Pago con firma (T11), imprimir los QR de las mesas (T12), README y `docs/` (T13), y las correcciones de la auditoría (T14): auditadas el 1/12/2026.
- Precio sugerido por producto (T15, Antigravity): tabla `costos_productos` aparte (el costo no sale en el menú público), endpoints `/api/admin/costos` solo para superadmin o con permiso de precios, y sección "Costos y precio sugerido" en Catálogo & Stock. Auditada el 1/12/2026. Supuestos: costo cargado a mano y precio final sin IVA ni comisión.
- Márgenes editables y precio de referencia (T15b, Antigravity): margen general (tabla `configuracion`) y por categoría (tabla `margenes_categoria`, arranca con cafes 80, frios 75, dulce 68, salado 62) editables desde el panel. Cada producto usa su margen propio, si no el de su categoría, si no el general. Precio de referencia de la competencia por producto, con aviso si el sugerido lo supera en más de 15%. Auditada el 2/12/2026.
- El PRD con lo que falta está en el doc "Hilda Cafecito — Auditoría y Plan de Mejoras", pestaña "PRD y Backlog".

## Datos de Mercado Pago (cuenta de PRUEBA)

- App "Hilda Cafecito Web", App ID `1608863837843083`. El token de prueba va en `.env`, nunca en el código.
- Vendedor de prueba `3887167506`; sucursal `store_id 90675112` (`HILDA-001`); cajas `HILDAMOSTRADOR` (hybrid) y `HILDAMESAS` (sin uso).
- Comprador de prueba `3887167510` (`TESTUSER5498365285772496999`), con $50.000 de saldo ficticio. La contraseña se ve en el panel de cuentas de prueba.
- Al pasar a producción hay que crear la sucursal y la caja de nuevo **en la cuenta real**, e imprimir el QR definitivo.

## Decisiones tomadas

- Mesas: se paga desde el celular con **Checkout Pro**, **después de pedir** (ficha T03).
- Hosting: **Railway**, con un volumen para la base SQLite. Dominio `hildacafecito.com.ar` (NIC.ar). Hay que configurar `TZ=America/Argentina/Buenos_Aires`.

## En curso: mejoras de organización (T16 a T21)

Lucio eligió hacer las cinco mejoras de la revisión de arquitectura (2/12/2026). Se reparten para que nadie toque los archivos de otro al mismo tiempo:

| Ficha | Quién | Archivos | Cuándo arranca |
|---|---|---|---|
| T16 carta de Bistrosoft | Antigravity | `app/importar_carta.py`, `docs/manual-del-panel.md` | auditada OK, commiteada el 2/12 (falta push) |
| T17 permisos en el servidor (urgente) | Antigravity | `app/main.py`, `app/schemas.py`, `templates/admin.html` | auditada OK el 2/12, en el commit del 2/12 |
| T18 pruebas automáticas | Claude | `tests/unit/` | hecha el 2/12 (34 pruebas OK), en el commit del 2/12 |
| T19 cobros en un solo lugar | Antigravity | `app/main.py`, `app/mp_*.py`, `app/cobros.py`, `app/mp_cliente.py` | auditada OK el 2/12, commiteada (falta push) |
| T20 conexiones y stock de a uno | Claude (Copilot no anduvo) | `app/database.py`, `app/crud.py` | hecha el 2/12, commiteada (falta push) |
| T21 panel en partes y versiones fijas | Claude (Copilot no anduvo) | `templates/`, `static/`, una línea de `app/main.py` | hecha por Claude el 2/12 (56 pruebas OK y panel probado), falta commitear |

Cada ficha se audita antes del commit, como siempre.

## Pendiente

1. **Lucio en Railway** (antes o justo después del push de T03 a T14): cargar `ADMIN_SEED_PASSWORD` fuerte (urgente), `APP_URL=https://hildacafecito.com.ar`, `TZ=America/Argentina/Buenos_Aires`, `BACKUPS_DIR=/data/backups` y `ALLOWED_ORIGINS=https://hildacafecito.com.ar`. Cambiar el comando de arranque como dice `docs/deploy-railway.md`. Revisar en los logs que la contraseña se rotó.
2. **Prueba real del cobro QR:** pagar con el comprador de prueba, logueado en la app de Mercado Pago **como usuario de prueba**. Y abrir una vez el pago de Checkout Pro desde una mesa, sin pagar.
3. **Registrar el webhook** en Mercado Pago y cargar `MP_WEBHOOK_SECRET` en Railway, ya con la versión nueva publicada.
4. Comandera (impresora de cocina): más adelante.
5. Cola de tareas para lanzar Antigravity sin que Claude tenga que escribir en la terminal: falta ver `agy --help`.
