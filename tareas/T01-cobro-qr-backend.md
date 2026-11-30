# T01: Cobro con QR de Mercado Pago (backend del mostrador)

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`.

## Objetivo

Que el panel pueda cobrar un pedido del mostrador con QR de Mercado Pago. El backend crea una order en Mercado Pago por el total del pedido (sacado de la base, nunca del navegador), consulta su estado y la puede cancelar. En esta tarea **no** se toca el HTML.

## Archivos que podés tocar

- `app/mp_qr.py` (nuevo)
- `app/database.py`
- `app/crud.py`
- `app/main.py`

## Qué hacer

### 1. `app/mp_qr.py`: cliente de Mercado Pago

Usá solo la librería estándar (`urllib.request`, `json`, `uuid`, `os`). Nada de `requests` ni del SDK.

- Al importar el módulo, si existe un archivo `.env` en la raíz del repo, cargá sus líneas `CLAVE=valor` en `os.environ` con `os.environ.setdefault` (así no pisa variables que ya existan). Ignorá líneas vacías y las que empiezan con `#`.
- Dos excepciones: `MercadoPagoNoConfigurado` (falta `MP_ACCESS_TOKEN`) y `MercadoPagoError`, con `status` y `detalle` (el cuerpo que devolvió Mercado Pago).
- Una función interna `_llamar(metodo, ruta, cuerpo=None)` contra `https://api.mercadopago.com`, con los headers `Authorization: Bearer <token>` y `Content-Type: application/json`. En los POST agregá `X-Idempotency-Key` con un `uuid4` nuevo. Timeout de 15 segundos. Si Mercado Pago responde un error HTTP, levantá `MercadoPagoError`. **Nunca** pongas el token en un mensaje de error ni en un log.
- `crear_orden_qr(external_pos_id: str, modo: str, monto: int, referencia: str) -> dict`
  - `modo` solo puede ser `"hybrid"` o `"dynamic"`, y `monto` tiene que ser un entero mayor a 0. Si no, `ValueError`.
  - Body exacto. Los montos van como texto con 2 decimales y los dos tienen que ser iguales:
    ```json
    {
      "type": "qr",
      "total_amount": "1500.00",
      "external_reference": "pedido-42",
      "expiration_time": "PT15M",
      "config": { "qr": { "external_pos_id": "HILDAMOSTRADOR", "mode": "hybrid" } },
      "transactions": { "payments": [ { "amount": "1500.00" } ] }
    }
    ```
  - No agregues `payer` ni `items`.
  - Devolvé `{"order_id": <id>, "estado": <status>, "qr_data": <type_response.qr_data, o None si no viene>}`.
- `obtener_orden(order_id: str) -> dict`: `GET /v1/orders/{order_id}`. Devolvé `{"order_id", "estado", "detalle_estado"}` (a partir de `status` y `status_detail`).
- `cancelar_orden(order_id: str) -> dict`: `POST /v1/orders/{order_id}/cancel`, con la misma forma de respuesta. **No** mandes el header `X-Allow-Cancelable-Status` (es solo para Point).

Estados posibles de una order: `created`, `processed` (pagada), `canceled`, `expired`, `refunded`.

### 2. Base de datos

En la tabla `pedidos`, dos columnas nuevas: `mp_order_id TEXT` y `mp_estado TEXT`. Agregalas en `migrar_columnas_faltantes()`.

### 3. `app/crud.py`

- `obtener_pedido_para_cobro(pedido_id)`: devuelve `id, total, mesa_id, mp_order_id, mp_estado`, o `None` si no existe.
- `guardar_orden_mp(pedido_id, order_id, estado)`
- `actualizar_estado_mp(pedido_id, estado)`

### 4. `app/main.py`: tres endpoints, todos con `Depends(obtener_empleado_actual)`

- `POST /api/pedidos/{pedido_id}/cobro-qr`: cobra con la caja del mostrador (`os.environ.get("MP_POS_MOSTRADOR", "HILDAMOSTRADOR")`, modo `hybrid`) por el `total` **de la base**, con referencia `pedido-{id}`. Guarda `mp_order_id` y `mp_estado`. Respuestas: 404 si el pedido no existe; 409 si ya está pagado (`mp_estado == "processed"`); si no, `{order_id, estado, qr_data}`.
- `GET /api/pedidos/{pedido_id}/cobro-qr`: consulta el estado en Mercado Pago, lo guarda y devuelve `{estado, detalle_estado}`. 404 si el pedido no tiene order.
- `POST /api/pedidos/{pedido_id}/cobro-qr/cancelar`: cancela, guarda el estado y lo devuelve.
- En los tres: `MercadoPagoNoConfigurado` → 503 con el mensaje *"Mercado Pago no está configurado: falta MP_ACCESS_TOKEN en el archivo .env"*. `MercadoPagoError` → 502 con el mensaje de Mercado Pago.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores desde la raíz del repo.
- El servidor arranca con `uvicorn app.main:app --reload`.
- No cambiaste nada fuera de los cuatro archivos de la lista.
- Las pruebas contra Mercado Pago las hace Claude en la revisión: no hace falta que llames a la API real.

## Resultado

- **Archivos modificados/creados:** `app/mp_qr.py` (nuevo), `app/database.py`, `app/crud.py`, `app/main.py`.
- **Qué se hizo:**
  - Se implementó el cliente de Orders API QR de Mercado Pago en `app/mp_qr.py` usando solo la librería estándar, con carga automática de `.env` (`setdefault`), manejo seguro de errores (`MercadoPagoNoConfigurado` y `MercadoPagoError` sin exponer el token), `X-Idempotency-Key` por POST y funciones `crear_orden_qr`, `obtener_orden` y `cancelar_orden`.
  - Se agregaron las columnas `mp_order_id` y `mp_estado` en `pedidos` tanto en `crear_tablas()` como en `migrar_columnas_faltantes()` en `app/database.py`.
  - Se agregaron `obtener_pedido_para_cobro`, `guardar_orden_mp` y `actualizar_estado_mp` en `app/crud.py` con consultas SQL parametrizadas.
  - Se expusieron los tres endpoints autenticados en `app/main.py` (`POST /api/pedidos/{pedido_id}/cobro-qr`, `GET /api/pedidos/{pedido_id}/cobro-qr` y `POST /api/pedidos/{pedido_id}/cobro-qr/cancelar`), tomando siempre el `total` desde la base y traduciendo errores a 404, 409, 502 y 503 según la ficha.
- **Cómo se probó:**
  - Se ejecutó `python -c "import app.main"` desde la raíz del repo sin errores y se verificó la carga de la app con `uvicorn.Config('app.main:app').load()` y el arranque de `uvicorn app.main:app --reload`.
  - Se corrieron 8 tests unitarios con `unittest` (sobre una base SQLite temporal y mocks de `urllib.request.urlopen`, sin llamar a la API real de Mercado Pago) validando: carga de `.env`, validaciones de `crear_orden_qr`, cuerpo JSON exacto, headers (`Authorization`, `X-Idempotency-Key`, ausencia de `X-Allow-Cancelable-Status`), no filtración del token en errores, migración de columnas faltantes, registro de rutas con `obtener_empleado_actual` y respuestas 200/404/409/502/503 de los tres endpoints.
  - Se verificó con `git status --short` que solo se tocaron los archivos indicados en la ficha (sin commits ni push).
