# Estado del proyecto (para retomar en una conversación nueva)

Última actualización: 1 de diciembre de 2026, por Claude.

## Cómo trabajamos

- Claude diseña, escribe las fichas (`tareas/Txx-*.md`) y audita. Antigravity (Gemini, en la terminal) y Copilot (en VS Code) implementan. Lucio comitea.
- Nada se comitea sin la auditoría de Claude. Las reglas están en `AGENTS.md`.
- Las pruebas de auditoría que armó Claude están en `tests/auditoria/` (scripts de referencia: hay que ajustarles las rutas para correrlos).

## Hecho y auditado

- Mesas con QR para pedir (token por mesa, validado en el servidor).
- Cobro con QR de Mercado Pago en el mostrador, en modo `hybrid` (T01, T01b, T02, T04, T05): una sola order activa, productos en el cobro y QR fijo para imprimir.
- Pantalla de Pedidos con pitido y notificación, estados y cancelación que devuelve el stock (T07, T08).
- Menú de mesa sin WhatsApp (T09) y QR de mesas con la dirección pública si está `APP_URL` (T06).

## Datos de Mercado Pago (cuenta de PRUEBA)

- App "Hilda Cafecito Web", App ID `1608863837843083`. El token de prueba va en `.env`, nunca en el código.
- Vendedor de prueba `3887167506`; sucursal `store_id 90675112` (`HILDA-001`); cajas `HILDAMOSTRADOR` (hybrid) y `HILDAMESAS` (sin uso).
- Comprador de prueba `3887167510` (`TESTUSER5498365285772496999`), con $50.000 de saldo ficticio. La contraseña se ve en el panel de cuentas de prueba.
- Al pasar a producción hay que crear la sucursal y la caja de nuevo **en la cuenta real**, e imprimir el QR definitivo.

## Decisiones tomadas

- Mesas: se paga desde el celular con **Checkout Pro**, **después de pedir** (ficha T03).
- Hosting: **Railway**, con un volumen para la base SQLite. Dominio `hildacafecito.com.ar` (NIC.ar). Hay que configurar `TZ=America/Argentina/Buenos_Aires`.

## Pendiente

1. **T03** (pagar desde la mesa): ficha lista, para Antigravity.
2. **Prueba real del cobro QR:** pagar con el comprador de prueba, logueado en la app de Mercado Pago **como usuario de prueba**.
3. **T10, preparar el deploy en Railway:** comando de arranque, volumen, ruta de la base y de los backups configurables, versión de Python, variables (`APP_URL`, `MP_ACCESS_TOKEN`, `ADMIN_SEED_PASSWORD` fuerte, `ALLOWED_ORIGINS`, `TZ`), dominio vía Cloudflare. Falta verificar los docs actuales de Railway antes de escribir la ficha.
4. Webhooks de Mercado Pago (con firma) una vez publicado.
5. Comandera (impresora de cocina): más adelante.
6. Cola de tareas para lanzar Antigravity sin que Claude tenga que escribir en la terminal: falta ver `agy --help`.
