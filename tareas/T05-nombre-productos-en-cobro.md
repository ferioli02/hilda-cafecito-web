# T05: Que el cobro muestre los productos en vez de "default item"

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`. Hacela después de la T01b.

## Problema

Al escanear el QR, la app de Mercado Pago muestra "default item" porque la order no lleva productos.

## Archivos que podés tocar

- `app/mp_qr.py`
- `app/crud.py`
- `app/main.py`

## Qué hacer

1. `crud.py`: `obtener_items_pedido(pedido_id)`, que devuelve `producto_id, nombre_item, cantidad, precio_unitario` desde `pedido_items`. Esos precios ya los validó el servidor al crear el pedido.
2. `mp_qr.crear_orden_qr` recibe dos parámetros opcionales más, `items` y `descripcion`, y los agrega al body solo si vienen. Según el ejemplo de la documentación oficial (`/developers/es/docs/qr-code/payment-processing`), cada item es:
   ```json
   { "title": "Tostado", "unit_price": "5000.00", "quantity": 1, "unit_measure": "unit", "external_code": "tostado" }
   ```
   `unit_price` va como texto con 2 decimales y `quantity` como número.
3. En `POST /api/pedidos/{pedido_id}/cobro-qr`, armá los items con los datos de la base:
   - Si la suma de `precio_unitario * cantidad` es **igual** al `total` del pedido, mandá un item por producto.
   - Si **no** es igual (por ejemplo, porque se aplicó el cupón de descuento), mandá un solo item `"Pedido #<id>"` por el total. Así la suma de los items nunca difiere de `total_amount`.
   - `descripcion`: `"Hilda Cafecito - Pedido #<id>"`. Máximo 150 caracteres y sin datos personales del cliente.
   - `total_amount` y `transactions.payments[0].amount` siguen siendo el total de la base, como ahora.
4. Podés validar que Mercado Pago acepta el body con **una** llamada real usando las credenciales de prueba del `.env`, siempre que canceles esa order enseguida. Si la rechaza por algún campo de los items, sacá ese campo y anotalo en el Resultado.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores.
- No cambiaste nada fuera de los tres archivos de la lista.

## Resultado

Archivos cambiados:
- `app/crud.py`
- `app/mp_qr.py`
- `app/main.py`

Qué hice:
- Agregué la lectura de los productos guardados del pedido y permití incluir `items` y `description` opcionales en la order QR.
- Envié un item por producto cuando el subtotal coincide con el total; si difiere, envío un item resumen por el total del pedido.
- La descripción contiene solo el nombre del comercio y el número de pedido, limitada a 150 caracteres.
- Probé `python -c "import app.main"` y verifiqué el body con `_llamar` simulado; no hice una llamada real a Mercado Pago.
