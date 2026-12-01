# T01b: Una sola order de cobro QR activa a la vez

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md` y el código de la T01 (`app/mp_qr.py` y los endpoints de cobro en `app/main.py`).

## Problema

La caja del mostrador (`HILDAMOSTRADOR`, modo `hybrid`) admite una sola order activa. Hoy, si una order queda en `created` (por ejemplo, se cerró el navegador en medio de un cobro), queda viva hasta 15 minutos: puede trabar el cobro siguiente o pagarse sin que el sistema se entere. Además, si se pide cobrar dos veces el mismo pedido, se crean dos orders.

## Archivos que podés tocar

- `app/crud.py`
- `app/main.py`

## Qué hacer

1. En `app/crud.py`: `listar_pedidos_con_cobro_pendiente()`, que devuelve `id, mp_order_id` de los pedidos con `mp_estado = 'created'`.
2. En `POST /api/pedidos/{pedido_id}/cobro-qr`, **antes** de crear la order nueva, recorré esos pedidos (incluido el mismo pedido, si tiene una order pendiente) y para cada uno:
   - Consultá la order en Mercado Pago (`mp_qr.obtener_orden`).
   - Si está `processed`, guardá ese estado y **no** la canceles: se pagó.
   - Si sigue `created`, cancelala (`mp_qr.cancelar_orden`) y guardá el estado que devuelva.
   - Si está en otro estado, guardalo tal cual.
   - Si Mercado Pago da error al consultar o cancelar una de ellas, no frenes el cobro nuevo: seguí con la siguiente.
3. Después de ese repaso, volvé a leer el pedido: si quedó `processed` (porque la order vieja se había pagado), respondé 409 "El pedido ya está pagado" sin crear otra.
4. Explicá en un comentario por qué se hace este repaso (una sola order activa por caja en modo hybrid).

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores.
- No cambiaste nada fuera de los dos archivos de la lista.
- Las pruebas las hace Claude en la auditoría.

## Resultado

Archivos cambiados:
- `app/crud.py`
- `app/main.py`

Qué hice:
- Agregué la consulta de pedidos que tienen una order QR en estado `created`.
- Antes de crear una order, consulto las pendientes: registro las pagadas, cancelo las que siguen activas y actualizo los demás estados.
- Los errores al consultar o cancelar una order se registran en el log y no interrumpen la reconciliación; después vuelvo a revisar si el pedido solicitado ya se pagó.
- Probé `python -c "import app.main"`; las pruebas funcionales quedan para la auditoría indicada en la ficha.
