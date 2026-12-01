# T07: Pedidos que llegan (backend)

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`. Hacela después de la T04.

## Problema

Los pedidos se guardan en la tabla `pedidos`, pero el panel no tiene forma de verlos ni de marcar en qué estado están: hoy la columna `estado` siempre queda en `pendiente`, y `fecha_confirmado` y `fecha_entregado` no se usan nunca.

## Archivos que podés tocar

- `app/crud.py`
- `app/main.py`
- `app/schemas.py`

## Qué hacer

1. **Estados de un pedido:** `pendiente` (recién llegado), `en_preparacion`, `listo`, `entregado` y `cancelado`. Únicos cambios permitidos:
   - `pendiente` → `en_preparacion` o `cancelado`
   - `en_preparacion` → `listo` o `cancelado`
   - `listo` → `entregado`

   Al pasar a `en_preparacion` se guarda `fecha_confirmado`; al pasar a `entregado`, `fecha_entregado` (las dos con `CURRENT_TIMESTAMP`).
2. **Al cancelar,** devolvé el stock: para cada item del pedido cuyo producto tenga `controla_stock = 1`, sumá la cantidad a `stock_actual` y, si queda mayor a 0, poné `disponible = 1`. Todo en una sola transacción.
3. `GET /api/admin/pedidos`, con `Depends(obtener_empleado_actual)`:
   - Devuelve los pedidos en `pendiente`, `en_preparacion` y `listo`, más los `entregado` y `cancelado` del día. Ordenados por `id`.
   - Cada pedido trae: `id, fecha, estado, cliente_nombre, tiempo_retiro, medio_pago, total, notas, mp_estado, mesa_numero` (con `LEFT JOIN mesas`; `null` si no es de mesa) y `items` (lista con `nombre_item` y `cantidad`).
   - Agregá también `ultimo_id`: el id más alto de toda la tabla `pedidos`. El panel lo usa para darse cuenta de que llegó algo nuevo.
4. `PATCH /api/admin/pedidos/{pedido_id}/estado`, con `Depends(obtener_empleado_actual)` y body `{"estado": "..."}`:
   - Validá el estado con un schema nuevo en `schemas.py` que solo acepte los 5 estados (con `pattern`).
   - 404 si el pedido no existe; 400 si el cambio no está permitido.
   - Devuelve el pedido actualizado.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores.
- No cambiaste nada fuera de los tres archivos de la lista.

## Resultado

Archivos cambiados:
- `app/crud.py`
- `app/main.py`
- `app/schemas.py`

Qué hice:
- Añadí la lista autenticada de pedidos activos y los entregados/cancelados del día, con sus ítems, mesa y `ultimo_id`.
- Implementé el PATCH autenticado con validación de los cinco estados y las transiciones permitidas; se guardan las fechas de confirmación y entrega.
- Al cancelar, el cambio de estado y la devolución de stock controlado se realizan en una transacción.
- Probé importación, estados válidos/inválidos, transiciones, timestamps, listado y restitución de stock con una base SQLite temporal.

### Correcciones

- (Claude, en la auditoría) `listar_pedidos_admin` ahora trae solo los pedidos de hoy, en cualquier estado. Antes traía todos los `pendiente` sin límite de fecha, y como hasta la T07 ningún pedido salía de ese estado, la pantalla de Pedidos se iba a llenar con todo el historial.
