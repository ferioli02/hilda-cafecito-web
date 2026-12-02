# T19: Las reglas de cobro en un solo lugar

**Asignada a:** Antigravity (Gemini)
**Cuándo:** después de la T17 (las dos tocan `app/main.py`) y con la T18 ya subida (la usás para probar). Puede ir en paralelo con la T20 (Copilot).
**Antes de empezar:** leé `AGENTS.md`. Tocá solo los archivos de la lista.

## Por qué

`main.py` tiene reglas de plata metidas adentro de los endpoints, y algunas están copiadas:

- La regla "este pago aprobado es de este pedido y por este monto" está **dos veces**: en `verificar_pago_mesa` (`main.py`) y en `procesar_notificacion` (`mp_webhooks.py`). Si se corrige una y no la otra, la app puede dar por pagado algo que no lo está.
- El armado de los ítems para Mercado Pago ("uno por producto si la suma da el total; si no, uno solo por el total") está dos veces: cobro QR y Checkout Pro.
- El texto `pedido-{id}` se arma en cinco lugares.
- La reconciliación de orders pendientes de la caja hybrid son unas 50 líneas adentro de `iniciar_cobro_qr`.
- El mismo `try/except MercadoPagoNoConfigurado → 503 / MercadoPagoError → 502` se repite unas 9 veces.
- `mp_checkout.py` importa `_llamar` de `mp_qr.py`, una función privada (el guion bajo lo dice), y la lectura del `.env` está escondida en `mp_qr.py`.

**Esta ficha no cambia lo que hace la app.** Mueve código para que cada regla esté una sola vez.

## Archivos que podés tocar

- `app/mp_cliente.py` (nuevo)
- `app/cobros.py` (nuevo)
- `app/mp_qr.py`, `app/mp_checkout.py`, `app/mp_webhooks.py`
- `app/main.py`
- `tests/unit/test_cobros.py` (nuevo)

No toques `app/crud.py` ni `app/database.py` (T20, Copilot).

## Qué hacer

### 1. `app/mp_cliente.py`: la conexión con Mercado Pago

Mové desde `mp_qr.py`: `_cargar_env_local()` (y su llamada al importar), `MP_API_BASE`, `TIMEOUT_SEGUNDOS`, las excepciones `MercadoPagoNoConfigurado` y `MercadoPagoError`, y `_llamar`, que pasa a llamarse `llamar` (ahora es pública). `mp_qr.py` y `mp_checkout.py` la importan de ahí. Para no romper a quien hoy hace `mp_qr.MercadoPagoError`, `mp_qr.py` re-exporta las dos excepciones (`from app.mp_cliente import MercadoPagoError, MercadoPagoNoConfigurado`), con un comentario que lo explique.

### 2. `app/cobros.py`: las reglas de pago

Sin nada de FastAPI ni HTTP adentro (así se prueba sin levantar el servidor):

- `referencia_pedido(pedido_id) -> str` → `"pedido-{id}"`. Usala en todos los lugares que hoy lo arman a mano (también en `mp_webhooks.py`).
- `armar_items_qr(pedido, items)` y `armar_items_checkout(pedido, items)`: comparten una función que decide si la suma de los ítems da el total. Ojo con los formatos, que **son distintos** y hay que respetarlos: en QR `unit_price` va como texto `"1500.00"` y lleva `unit_measure` y `external_code`; en Checkout Pro va como número y lleva `currency_id: "ARS"`. Si no hay ítems, los dos usan un solo ítem por el total (hoy el QR no lo chequea: anotalo en el Resultado).
- `pago_corresponde_al_pedido(pago, pedido) -> bool`: `estado == "approved"`, la referencia es la del pedido y el monto coincide (la misma comparación de hoy, con tolerancia `< 0.005` y rechazando `bool`). La usan `verificar_pago_mesa` y el webhook.
- `reconciliar_orders_pendientes()`: el bucle que hoy está en `iniciar_cobro_qr`, igual, con sus `logging.warning`.
- `iniciar_cobro_qr(pedido_id) -> dict`: todo lo que hoy hace el endpoint. Para "no existe" y "ya pagado" lanzá excepciones propias de `cobros.py` (`PedidoNoEncontrado`, `PedidoYaPagado`).

### 3. `main.py` más corto

- Dos `@app.exception_handler`: `MercadoPagoNoConfigurado` → 503 con `MP_MSG_NO_CONFIGURADO`, `MercadoPagoError` → 502 con `err.detalle`. Y otros dos para `PedidoNoEncontrado` → 404 y `PedidoYaPagado` → 409. Sacá los `try/except` repetidos de los endpoints.
- **Excepción:** el webhook (`/api/webhooks/mercadopago`) conserva su `try/except` propio, porque a propósito devuelve un 502 genérico sin el detalle y loguea distinto. Comentalo.
- Los `ValueError` que hoy se traducen a 400 siguen igual.
- Ya que estás en `main.py`: `@app.on_event("startup")` está obsoleto en FastAPI. Pasalo a `lifespan` (un `@asynccontextmanager` que hace lo mismo que `startup()` y arranca el ciclo de backups), con un comentario corto.

### 4. Pruebas (`tests/unit/test_cobros.py`)

Seguí el estilo de la T18 (`tests/unit/base.py`). Probá `pago_corresponde_al_pedido` (monto justo, un peso menos, referencia de otro pedido, `True` como monto, estado `pending`) y los dos armados de ítems (con suma que coincide, con cupón que no coincide, sin ítems).

## Cómo saber que está bien

1. `python -m unittest discover -s tests/unit -t .` da todo verde, las pruebas viejas y las nuevas.
2. `main.py` queda sin ningún `except mp_qr.MercadoPagoError` salvo el del webhook.
3. `grep "pedido-"` en `app/` aparece solo en `cobros.py` y en el patrón de `mp_webhooks.py`.
4. Con token falso: iniciar un cobro QR responde lo mismo que antes, sin `MP_ACCESS_TOKEN` da 503, y un pedido pagado da 409.
5. La app arranca, crea las tablas y hace el backup como antes (miralo en el log).

## Resultado

(Antigravity no completó esta sección.)

### Auditoría (Claude, 2/12/2026)

OK, sin correcciones. Archivos: `app/mp_cliente.py` y `app/cobros.py` (nuevos), `app/main.py`, `app/mp_qr.py`, `app/mp_checkout.py`, `app/mp_webhooks.py` y `tests/unit/test_cobros.py`. No tocó `crud.py`, `database.py` ni el panel.

- `mp_cliente.py` tiene la única función `llamar` y las excepciones; `mp_qr.py` y `mp_checkout.py` las re-exportan, así que lo viejo sigue funcionando.
- `cobros.py` tiene la referencia `pedido-<id>`, el armado de ítems (QR con precio como texto, Checkout Pro como número), la validación del pago y el cobro QR con la reconciliación de la caja hybrid. Es el mismo código que estaba en `main.py`, movido sin cambiar reglas.
- En `main.py` ya no hay `except MercadoPagoError` salvo en el webhook, que a propósito devuelve un 502 sin detalle. `"pedido-"` solo aparece en `cobros.py` y en el patrón de `mp_webhooks.py`. El arranque pasó a `lifespan` y ahora frena el ciclo de backups al apagar.
- Probado con TestClient en una copia aparte y Mercado Pago simulado: sin token da 503, pedido inexistente 404, cobro QR OK manda `total_amount` `"5000.00"` y `external_reference` `pedido-1`, consulta guarda `processed`, volver a cobrar da 409, un error de MP da 502 con su detalle. Al arrancar crea tablas, siembra y hace el backup.
- `python -m unittest discover -s tests/unit -t .`: 56 pruebas OK (incluye las de la T20).
