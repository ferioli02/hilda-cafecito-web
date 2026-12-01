# T11: Avisos automáticos de Mercado Pago (webhooks) con firma

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`. Hacela después de la T10.

## Objetivo

Que Mercado Pago le avise solo al sistema cuando un cobro QR o un pago de Checkout Pro cambia de estado, en vez de depender de que alguien tenga la pantalla abierta. Hoy no se puede registrar porque la app no está publicada: esta tarea deja el receptor hecho y probado localmente.

## Archivos que podés tocar

- `app/mp_webhooks.py` (nuevo)
- `app/main.py`
- `app/crud.py`
- `.env.example`

## Qué hacer

1. **Endpoint público** `POST /api/webhooks/mercadopago`, con `limitar(...)`.
2. **Validación de firma, obligatoria antes de hacer cualquier cosa.** Verificá este formato contra la documentación oficial de notificaciones de Mercado Pago Argentina y citá la URL en el Resultado:
   - El header `x-signature` trae `ts=<timestamp>,v1=<hash>`, y además viene el header `x-request-id`.
   - `data.id` sale del parámetro de la URL `data.id`. Si es alfanumérico, va en minúsculas.
   - El texto a firmar es `id:<data.id>;request-id:<x-request-id>;ts:<ts>;`.
   - Se firma con HMAC-SHA256, usando como clave `MP_WEBHOOK_SECRET` (de `.env`), en hexadecimal, y se compara con `hmac.compare_digest`.
   - Si falta el secreto, 503. Si la firma no coincide o falta algún dato, 401, sin procesar nada.
3. **Procesamiento.** Nunca confíes en el body: siempre consultá la API con el id.
   - Notificación de una **order** (cobro QR, Orders API): `mp_qr.obtener_orden` → buscá el pedido por `external_reference` (`pedido-<id>`) → actualizá `mp_estado`.
   - Notificación de un **payment** (Checkout Pro): `mp_checkout.obtener_pago` → si está `approved`, la referencia coincide y el monto es igual al total del pedido → `guardar_pago_checkout`.
   - Confirmá en la documentación oficial cómo se llama cada tipo de notificación (`type` / `topic`) y anotalo en el Resultado.
   - Otros tipos: responder 200 y no hacer nada.
4. **Idempotente:** recibir dos veces el mismo aviso no tiene que romper ni duplicar nada.
5. **Errores:** si la consulta a Mercado Pago falla, respondé con un error (5xx) para que Mercado Pago reintente, y dejalo en el log sin datos sensibles.
6. `.env.example`: agregá `MP_WEBHOOK_SECRET=` con un comentario que diga de dónde se saca (panel de la app → Webhooks → clave secreta).
7. **No registres** el webhook en Mercado Pago: eso se hace cuando la app esté publicada.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores.
- Una prueba local en la que vos calculás una firma válida y una inválida, con las llamadas a Mercado Pago simuladas: la válida se procesa y la inválida da 401.
- No cambiaste nada fuera de los archivos de la lista.

## Resultado

### Archivos cambiados
- `app/mp_webhooks.py` (nuevo)
- `app/main.py`
- `app/crud.py`
- `.env.example`
- *(Nota: la ficha `T11-webhooks-mercadopago.md` estaba en `../Claude outputs/` y se copió a `tareas/T11-webhooks-mercadopago.md` para completar este Resultado dentro del repo.)*

### Qué se hizo
- Se creó `app/mp_webhooks.py` con la validación obligatoria de firma HMAC-SHA256 (`validar_firma` y `calcular_firma`, comparando con `hmac.compare_digest`, normalizando `data.id` alfanumérico a minúsculas para el manifest `id:<data.id>;request-id:<x-request-id>;ts:<ts>;`) y el procesamiento idempotente `procesar_notificacion`.
- En `app/main.py` se agregó el endpoint público `POST /api/webhooks/mercadopago` con `limitar(...)`, que valida `MP_WEBHOOK_SECRET` (503 si falta) y la firma (401 si es inválida o faltan datos) antes de procesar nada, y devuelve 502/503 ante fallos al consultar Mercado Pago (logueando solo el código HTTP, sin datos sensibles) para que Mercado Pago reintente.
- En `app/crud.py` se agregó `obtener_pedido_por_mp_order_id(order_id)` como respaldo para localizar pedidos QR por `mp_order_id`, y en `.env.example` se agregó `MP_WEBHOOK_SECRET=` con su comentario.
- No se registró ningún webhook en Mercado Pago.

### Documentación oficial verificada y tipos de notificación
- Documentación oficial de Webhooks y validación de `x-signature` (Mercado Pago Argentina): https://www.mercadopago.com.ar/developers/es/docs/your-integrations/notifications/webhooks
- Tipos de notificación confirmados (`type` / `topic`):
  - **Orders API (cobro QR):** en el panel de Webhooks el evento es **Order (Mercado Pago)** (`orders`) y la notificación llega con `type` / `topic` = `order` o `orders` (por ejemplo `"type": "order"`, `"action": "order.processed"`). El receptor acepta ambos (`order` y `orders`).
  - **Checkout Pro (pagos):** `type` / `topic` = `payment`.
  - **Otros tipos** (por ejemplo `merchant_order`): responden `200` sin hacer nada.

### Cómo se probó
- `python -c "import app.main"` corrió sin errores.
- Prueba local automatizada en base SQLite temporal simulando la API de Mercado Pago: falta de secreto (503), firmas inválidas o datos faltantes (401 sin consultar la API), firma válida con `data.id` alfanumérico en mayúsculas (`order`/`orders`) actualizando `mp_estado` tanto por `external_reference` como por `mp_order_id`, firma válida `payment` verificando `approved` + referencia + monto exacto, idempotencia ante avisos duplicados, tipos desconocidos ignorados con 200, y error 502 ante falla de Mercado Pago sin filtrar `MP_WEBHOOK_SECRET` ni `MP_ACCESS_TOKEN` en logs.

### Nota / decisión para Lucio y Claude
- `app/mp_qr.py` no estaba en la lista de archivos permitidos de T11, así que no se modificó. Actualmente `mp_qr.obtener_orden()` devuelve `order_id`, `estado` y `detalle_estado`, pero no incluye `external_reference`. Por eso `mp_webhooks.py` usa `external_reference` si `obtener_orden` lo devuelve y, si no viene, cae automáticamente a buscar el pedido por `mp_order_id` (`crud.obtener_pedido_por_mp_order_id`). Si quieren que también busque siempre por `external_reference` con el código real de `mp_qr.py`, alcanza con agregar `"external_reference": data.get("external_reference")` en `mp_qr.obtener_orden()` en un ajuste posterior.
