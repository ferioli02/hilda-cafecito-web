# T14: Correcciones de la auditoría de T03, T10, T11 y T13

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`. Son arreglos chicos sobre lo que hiciste anoche; todavía no está commiteado.

## Por qué

Claude auditó T03, T10, T11, T12 y T13 el 1 de diciembre. Todo cumple su ficha, pero aparecieron cuatro problemas que hay que corregir antes de subirlo a GitHub (cada `push` publica en Railway).

## Archivos que podés tocar

- `app/crud.py`
- `app/main.py`
- `app/mp_webhooks.py`
- `docs/deploy-railway.md`
- `README.md`, `docs/arquitectura.md` y `docs/manual-del-panel.md`, solo para el punto 5

## Qué hacer

### 1. Que un pago confirmado no se pueda "despagar"

Hoy, si un pedido se pagó con Checkout Pro (`mp_estado = 'processed'`) y después llega el aviso de que se canceló o venció un cobro QR viejo del mismo pedido, el webhook pisa el estado con `canceled` y el pedido figura **sin pagar**. Lo mismo pasa con `POST /api/pedidos/{id}/cobro-qr/cancelar`.

- En `crud.actualizar_estado_mp`, no cambies el estado si el actual es `processed`, salvo que el nuevo sea `refunded` (una devolución real). Hacelo en el `UPDATE` mismo (`... WHERE id = ? AND (mp_estado IS NULL OR mp_estado != 'processed' OR ? = 'refunded')`), para que no dependa de quién lo llame. Explicá el porqué en un comentario.
- En `cancelar_cobro_qr` (main.py), si el pedido ya está `processed`, respondé 409 "El pedido ya está pagado" sin llamar a Mercado Pago.

### 2. No cancelar un pedido ya pagado

En `crud.actualizar_estado_pedido`, si el nuevo estado es `cancelado` y `mp_estado` es `processed`, hacé `conn.rollback()` y lanzá `ValueError("El pedido ya está pagado: hacé la devolución en Mercado Pago antes de cancelarlo.")`, igual que el chequeo de transiciones que ya existe (para eso sumá `mp_estado` al `SELECT` del principio). Tiene que pasar antes de devolver el stock. El endpoint ya convierte ese error en una respuesta para el panel; confirmá que el mensaje llega.

### 3. Rechazar avisos viejos del webhook

En `mp_webhooks.validar_firma`, después de comprobar la firma, rechazá (devolvé `False`) si `ts` no es un número o está a más de 10 minutos de la hora actual. Ojo: confirmá en la documentación oficial si `ts` viene en segundos o en milisegundos y citala en el Resultado. Así nadie puede reenviar un aviso viejo capturado.

### 4. Límite de intentos detrás del proxy de Railway

En Railway todos los pedidos llegan con la IP del proxy, así que `limitar(...)` comparte el límite entre todos los clientes: alcanza con 5 intentos de cualquiera para bloquear el login del personal un minuto.

- **No cambies el código de `rate_limit.py`.** En `docs/deploy-railway.md`, agregá que el comando de arranque en el panel de Railway tiene que quedar `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"`, explicando por qué, y citá la documentación oficial de uvicorn sobre `--forwarded-allow-ips` (y el riesgo de `*` si la app quedara expuesta sin proxy).

### 5. Documentación al día

T03, T10 y T11 ya están hechas: en `README.md`, `docs/arquitectura.md` y `docs/manual-del-panel.md`, sacá el "en desarrollo" de pagar desde la mesa, de los webhooks y de la guía de Railway. Aclará que el webhook se registra en Mercado Pago cuando la versión nueva esté publicada. En el manual, contá cómo paga el cliente desde la mesa y que un pedido pagado no se puede cancelar desde el panel.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores.
- Con una base temporal y Mercado Pago simulado:
  - un pedido `processed` que recibe un aviso de order `canceled` sigue `processed`; con `refunded`, cambia;
  - cancelar el cobro QR de un pedido pagado da 409;
  - pasar a `cancelado` un pedido pagado da error y no devuelve el stock;
  - un webhook con firma válida pero `ts` de hace una hora da 401.
- No cambiaste nada fuera de los archivos de la lista.

## Resultado

### Archivos cambiados
- `app/crud.py`
- `app/main.py`
- `app/mp_webhooks.py`
- `docs/deploy-railway.md`
- `docs/arquitectura.md`
- `docs/manual-del-panel.md`
- *(Nota: `README.md` ya estaba actualizado al día con Checkout Pro, webhooks, el comando de arranque con `--proxy-headers --forwarded-allow-ips="*"` y el enlace a `docs/deploy-railway.md` sin textos de "en desarrollo", por lo que no hizo falta modificarlo.)*

### Qué se hizo
- **Protección de pagos confirmados:** en `crud.actualizar_estado_mp` se agregó la condición en el `UPDATE` (`WHERE id = ? AND (mp_estado IS NULL OR mp_estado != 'processed' OR ? = 'refunded')`) para que un pedido `processed` nunca vuelva a sin pagar salvo devolución (`refunded`), y en `main.py` (`cancelar_cobro_qr`) se devuelve `409 "El pedido ya está pagado"` sin consultar a Mercado Pago.
- **Bloqueo de cancelación en pedidos pagados:** en `crud.actualizar_estado_pedido` se sumó `mp_estado` al `SELECT` inicial y, si `nuevo_estado == "cancelado"` y `mp_estado == "processed"`, se hace `conn.rollback()` antes de devolver stock y se lanza `ValueError("El pedido ya está pagado: hacé la devolución en Mercado Pago antes de cancelarlo.")`. Se verificó que `PATCH /api/admin/pedidos/{id}/estado` lo devuelve como `400` con `detail` y que `templates/admin.html` muestra ese `data.detail` en un `alert`.
- **Ventana de vigencia en webhooks:** en `mp_webhooks.validar_firma`, luego de validar el HMAC-SHA256, se rechaza con `False` (401 en el endpoint) si `ts` no es numérico o difiere más de 10 minutos de la hora actual. Según la documentación oficial de Mercado Pago (`https://www.mercadopago.com.ar/developers/es/docs/your-integrations/notifications/webhooks`), `ts` se especifica en **milisegundos** (13 dígitos, ej. `1742505638683`), aunque en algunos eventos/ejemplos históricos llega en **segundos** (10 dígitos, ej. `1704908010`), por lo que `_ts_dentro_de_ventana` soporta ambos sin alterar el `ts` original usado en el manifest.
- **Proxy en Railway y documentación:** en `docs/deploy-railway.md` se actualizó el comando de arranque a `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"` explicando el impacto en `rate_limit.py` y el riesgo de `*` sin un proxy delante, citando la documentación oficial de uvicorn (`https://www.uvicorn.org/settings/#http`). No se tocó `app/rate_limit.py`. En `docs/arquitectura.md` y `docs/manual-del-panel.md` se removieron los textos "en desarrollo", se documentó el flujo de pago desde la mesa con Checkout Pro, el registro del webhook al publicar esta versión y que un pedido pagado no se puede cancelar desde el panel.

### Cómo se probó
- `python -c "import app.main"` corrió sin errores.
- Prueba automatizada en base SQLite temporal con Mercado Pago simulado:
  - pedido `processed` que recibe webhook de order `canceled` (y `actualizar_estado_mp("expired")`) conserva `processed`; al recibir `refunded` cambia a `refunded`;
  - `cancelar_cobro_qr` sobre pedido `processed` devuelve `409` sin llamar a Mercado Pago;
  - `cambiar_estado_pedido(..., "cancelado")` sobre pedido `processed` devuelve `400` con el mensaje exacto y deja el stock controlado intacto (7 unidades); luego de pasar a `refunded` sí permite cancelar y repone el stock (10 unidades);
  - webhook con firma HMAC válida pero `ts` de hace 1 hora (en segundos y en milisegundos), futuro (>10 min) o no numérico devuelve `401` sin consultar Mercado Pago; con `ts` actual (en segundos y en milisegundos) se acepta y procesa;
  - verificación de que `docs/deploy-railway.md` incluye el comando con `--proxy-headers --forwarded-allow-ips="*"` y la referencia oficial de uvicorn, y que `README.md`, `docs/arquitectura.md` y `docs/manual-del-panel.md` ya no contienen "en desarrollo".
