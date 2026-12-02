# T20: Conexiones que siempre se cierran y la última medialuna

**Asignada a:** GitHub Copilot (VS Code, modo Agent)
**Cuándo:** ya. Toca solo `app/database.py` y `app/crud.py`, que ninguna otra ficha abierta toca.
**Antes de empezar:** leé `AGENTS.md`. Tocá solo los archivos de la lista.

## Por qué

1. **Conexiones que quedan abiertas.** `crud.py` abre la base con `get_db()` y la cierra a mano con `conn.close()` unas 58 veces. Si una consulta tira un error en el medio, el `close()` no se ejecuta y la conexión queda abierta. Con el tiempo eso puede dejar la base trabada ("database is locked").
2. **La última medialuna.** `registrar_comanda` primero pregunta cuánto stock hay y después lo descuenta. Si dos personas piden la última unidad al mismo tiempo (una desde la mesa y otra en el mostrador), las dos pueden pasar el chequeo y quedan dos pedidos para una medialuna.

Es lo que se ve en Base de Datos: transacciones y aislamiento.

## Archivos que podés tocar

- `app/database.py`
- `app/crud.py`

**No toques** `app/main.py`, `app/importar_carta.py` ni nada más: otros agentes están trabajando ahí. No cambies el nombre, los parámetros ni lo que devuelve ninguna función de `crud.py`, porque `main.py` y las pruebas las usan tal cual.

## Qué hacer

### 1. `conexion()` en database.py

Agregá, sin borrar `get_db()` (lo usan `importar_carta.py` y otros):

```python
from contextlib import contextmanager

@contextmanager
def conexion():
    conn = get_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
```

Con un comentario que explique el porqué: el `finally` cierra la conexión pase lo que pase, y si algo falla se deshace todo lo que se escribió a medias (`rollback`).

### 2. Usarla en crud.py

Cambiá cada función de `crud.py` del patrón

```python
conn = get_db()
...
conn.commit()
conn.close()
return algo
```

a

```python
with conexion() as conn:
    ...
    return algo
```

- Sacá los `conn.commit()` y `conn.close()` sueltos, incluidos los que están antes de cada `return` temprano: el `with` ya los hace.
- Hacelo **sección por sección** (empleados, productos, usuarios, pedidos, cobros, opiniones, promos, métricas, caja, mesas, costos) y revisá cada una antes de pasar a la siguiente.
- Las funciones que reciben `conn` como parámetro (`_obtener_pedido_admin`, `_calcular_totales_caja`, `obtener_margen_general(conn=None)`, `_obtener_costo_producto`) no abren conexión propia cuando se la pasan: dejalas así.
- Cuidado con las funciones que hoy devuelven un error **sin** hacer commit (por ejemplo, `registrar_comanda` cuando falta stock): con el `with`, el commit igual corre, pero como no se escribió nada no cambia nada. Está bien.

### 3. Pedido de a uno por vez (`registrar_comanda`)

- Apenas abre la conexión, antes de leer el stock: `conn.execute("BEGIN IMMEDIATE")`. Eso le pide a SQLite reservar la escritura desde el principio: si llega otro pedido al mismo tiempo, espera a que termine este (hasta 5 segundos, el `timeout` por defecto de `sqlite3.connect`). Así el chequeo y el descuento de stock pasan como una sola operación.
- Cuando hay un error de validación (sin stock, producto agotado, cupón usado, mesa inactiva), hacé `conn.rollback()` antes de devolver el error, para liberar la reserva.
- Lo que devuelve no cambia: `{"status": "error", "message": ...}` o `{"status": "ok", "pedido_id": ..., "total": ...}`.
- Comentá el porqué con el ejemplo de la última medialuna.

### 4. `actualizar_estado_pedido` ya lo hace

Esa función ya usa `BEGIN IMMEDIATE` con `try/finally` (de la T07). Pasala al `with conexion()` como las demás, pero conservá su `BEGIN IMMEDIATE` y sus `rollback()`.

## Cómo saber que está bien

No tenés terminal, así que **Claude lo prueba en la auditoría**. Anotá en el Resultado cualquier función que no hayas podido pasar al `with` y por qué. Lo que se va a probar:

1. `python -m unittest discover -s tests/unit -t .` sigue en verde.
2. Una prueba nueva con dos hilos que piden a la vez la última unidad de un producto con `controla_stock = 1`: exactamente un pedido sale `ok` y el otro dice "No hay stock suficiente".
3. `grep -n "conn.close()" app/crud.py` ya no aparece fuera de `database.py`.
4. La app arranca y el panel funciona: pedidos, caja, stock, mesas, costos.

## Resultado

(lo completa quien implementa)
