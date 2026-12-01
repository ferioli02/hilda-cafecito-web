# T03: Pagar desde la mesa con Mercado Pago (Checkout Pro)

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`.

## Objetivo

El cliente ya mandó el pedido desde la mesa (T09) y ve la confirmación "¡Pedido #X recibido!". Ahí aparece el botón **"Pagar con Mercado Pago"**: lo lleva a la pantalla de pago de Mercado Pago en su celular y, al volver, el sistema confirma el pago. Lucio eligió **pagar después de pedir**: el pedido va a la cocina igual, pague o no desde acá.

Es **Checkout Pro** (API de preferencias), no el QR del mostrador.

## Archivos que podés tocar

- `app/mp_checkout.py` (nuevo)
- `app/database.py`
- `app/crud.py`
- `app/main.py`
- `app/schemas.py`
- `templates/index.html`

## Qué hacer

### 1. `app/mp_checkout.py`

Reutilizá `_llamar`, `MercadoPagoError` y `MercadoPagoNoConfigurado` de `app/mp_qr.py` (importalos y explicá en un comentario por qué se comparten: misma API, mismo token, mismo manejo de errores).

- `crear_preferencia(pedido_id, items, total, base_retorno) -> dict`: `POST /checkout/preferences` (**sin** `v1` en la ruta). Body:
  - `items`: lista de `{"title": str, "quantity": int, "unit_price": número, "currency_id": "ARS"}`. Ojo: acá `unit_price` va como **número**, no como texto (distinto del QR).
  - `external_reference`: `"pedido-<id>"`
  - `back_urls`: `success`, `failure` y `pending`, que son `base_retorno` más `&pago=ok`, `&pago=error` y `&pago=pendiente`.
  - `statement_descriptor`: `"HILDACAFECITO"`
  - `auto_return: "approved"` **solo si** `base_retorno` empieza con `https://` y no contiene `localhost` ni `127.0.0.1`. Con direcciones locales, Mercado Pago rechaza la preferencia entera. Escribí esa condición en la misma línea o justo arriba de donde agregás `auto_return`, con los textos `"localhost"` y `"127.0.0.1"` a la vista.
  - Sin `notification_url` por ahora: necesita una dirección pública y va en otra tarea.
  - Devolvé `{"preference_id": id, "init_point": init_point}`. **Nunca** uses `sandbox_init_point`: no existe más.
- `obtener_pago(payment_id) -> dict`: `GET /v1/payments/<id>`. Devolvé `{"estado": status, "referencia": external_reference, "monto": transaction_amount}`.

### 2. Base de datos

Columna nueva `mp_payment_id TEXT` en `pedidos`, en `crear_tablas()` y en `migrar_columnas_faltantes()`.

### 3. `app/crud.py`

`guardar_pago_checkout(pedido_id, payment_id)` guarda `mp_payment_id` y pone `mp_estado = 'processed'`. Explicá en un comentario que `processed` significa "pagado" en todo el sistema, así la pantalla de Pedidos lo marca "Pagado" igual que un cobro con QR.

### 4. `app/main.py`: dos endpoints públicos, protegidos por el token de la mesa

Los dos llevan `limitar(request, ..., max_intentos=10, ventana_segundos=60)` y un schema nuevo con `numero` y `token` (el segundo también con `payment_id`). En los dos:

- Validá la mesa con `crud.validar_mesa_token(numero, token)`. Si no es válida, 403.
- El pedido tiene que existir (si no, 404), ser de **esa** mesa (`mesa_id` igual; si no, 403) y no estar cancelado (si lo está, 409).

Endpoints:

- `POST /api/pedidos/{pedido_id}/checkout-pro`:
  - Si ya está pagado (`mp_estado == "processed"`), 409.
  - Items: igual que en el cobro QR (T05), uno por producto si la suma da el total y, si no, uno solo `"Pedido #<id>"` por el total. Todo sale de la base.
  - `base_retorno` = `APP_URL` (sin barra final), o `str(request.base_url)` sin barra final si no hay `APP_URL`, seguido de `/mesa/<numero>?token=<token>&pedido=<id>`. Usá `urllib.parse.quote` para el número y el token.
  - Devuelve `{"init_point": ...}`. Errores de Mercado Pago: 503 y 502, como en el cobro QR.
- `POST /api/pedidos/{pedido_id}/verificar-pago`:
  - Consulta el pago en Mercado Pago. **Nunca** confíes en lo que viene en la URL.
  - Solo si `estado == "approved"`, `referencia == "pedido-<id>"` y `monto` es igual al `total` del pedido, llamás a `guardar_pago_checkout`.
  - Devuelve `{"estado": ...}`. Si el pedido ya estaba pagado, devolvé `{"estado": "approved"}` sin consultar de nuevo.

### 5. `templates/index.html` (solo en el contexto de mesa)

- Guardá el `pedido_id` de la última confirmación.
- En `#mesaConfirmModal`, reemplazá el texto "Podés pagar en la caja. Muy pronto también desde acá con Mercado Pago." por:
  - un botón **"Pagar con Mercado Pago"** con el atributo `data-mp-checkout-cta="checkout-pro"`, que llama a `checkout-pro` con `numero` y `token` y hace `window.location.href = init_point`;
  - debajo, en chico: "O pagás en la caja cuando quieras."
  - Si el endpoint da error, mostrá el `detail` en un `alert`.
- Al volver de Mercado Pago: si la URL trae `pedido` y `payment_id` (o `collection_id`), **después** de validar la mesa, llamá a `verificar-pago` y mostrá un modal con el estilo de los demás:
  - aprobado: "¡Pago aprobado! Gracias.";
  - si no: "El pago no se completó. Podés intentar de nuevo o pagar en la caja."
  - Después sacá esos parámetros de la URL con `history.replaceState`, dejando solo el `token`.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores y `node --check` pasa en los `<script>` de `index.html`.
- Podés hacer **una** prueba real con las credenciales de prueba del `.env`: crear una preferencia y abrir el `init_point` en el navegador para ver que Mercado Pago la acepta, **sin pagar**.
- No cambiaste nada fuera de los archivos de la lista.

## Resultado

### Archivos cambiados
- `app/mp_checkout.py` (nuevo)
- `app/database.py`
- `app/crud.py`
- `app/schemas.py`
- `app/main.py`
- `templates/index.html`

### Qué se hizo
- Se creó `app/mp_checkout.py` reutilizando `_llamar`, `MercadoPagoError` y `MercadoPagoNoConfigurado` de `app/mp_qr.py`, con `crear_preferencia` (`POST /checkout/preferences`, `unit_price` numérico, `currency_id: "ARS"`, `statement_descriptor: "HILDACAFECITO"`, `back_urls`, `auto_return: "approved"` solo para `https://` sin `localhost` ni `127.0.0.1`, devolviendo `preference_id` e `init_point`) y `obtener_pago` (`GET /v1/payments/<id>`).
- Se agregó la columna `mp_payment_id TEXT` en `pedidos` tanto en `crear_tablas()` como en `migrar_columnas_faltantes()`, y en `app/crud.py` se sumó `guardar_pago_checkout` (marca `mp_estado = 'processed'` igual que el QR) y se amplió `obtener_pedido_para_cobro` con `estado` y `mp_payment_id`.
- En `app/schemas.py` y `app/main.py` se agregaron los endpoints públicos con rate limit `POST /api/pedidos/{pedido_id}/checkout-pro` y `POST /api/pedidos/{pedido_id}/verificar-pago`, validando el token de mesa, pertenencia del pedido a la mesa, que no esté cancelado y verificando estado, referencia y monto real contra la API de Mercado Pago (sin volver a consultar si ya estaba pagado).
- En `templates/index.html` se reemplazó el texto provisorio de `#mesaConfirmModal` por el botón "Pagar con Mercado Pago" (`data-mp-checkout-cta="checkout-pro"`) y la aclaración "O pagás en la caja cuando quieras.", se agregó el modal de resultado `#mesaPagoModal` y la verificación automática al volver de Mercado Pago con `pedido` y `payment_id`/`collection_id`, limpiando luego la URL con `history.replaceState` para dejar solo `token`.

### Cómo se probó
- `python -c "import app.main"` corrió sin errores.
- `node --check` pasó sin errores en los 2 bloques `<script>` de `templates/index.html`.
- Prueba automatizada en base SQLite temporal con `urllib.request.urlopen` simulado: migración de `mp_payment_id`, validaciones 403/404/409/503/502/429 en ambos endpoints, generación de preferencia local (sin `auto_return`) y HTTPS (con `auto_return="approved"`), verificación estricta de referencia y monto en `verificar-pago` e idempotencia al ya estar pagado.
- Nota: la prueba real contra `api.mercadopago.com` con `.env` no pudo ejecutarse porque este entorno corre sin salida a internet (se verificó igualmente que `.env` carga `MP_ACCESS_TOKEN`). Queda pendiente para Lucio abrir el `init_point` una vez desde su compu (sin pagar) si quiere comprobarlo en vivo.
