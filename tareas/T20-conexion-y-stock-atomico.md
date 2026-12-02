# T20: Conexiones que siempre se cierran y la última medialuna

**Asignada a:** Claude (Copilot no pudo arrancar por un error de modelo)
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

Lo que se prueba:

1. `python -m unittest discover -s tests/unit -t .` sigue en verde.
2. Una prueba nueva con dos hilos que piden a la vez la última unidad de un producto con `controla_stock = 1`: exactamente un pedido sale `ok` y el otro dice "No hay stock suficiente".
3. `grep -n "conn.close()" app/crud.py` ya no aparece fuera de `database.py`.
4. La app arranca y el panel funciona: pedidos, caja, stock, mesas, costos.

## Resultado

**Hecha por Claude el 2/12/2026.**

Archivos: `app/database.py`, `app/crud.py`, `tests/unit/test_conexion.py` (nuevo) y una línea en `tests/unit/README.md`.

- `database.py`: nuevo `conexion()` (context manager con commit al salir, rollback si hay error y `close()` en el `finally`). `get_db()` queda igual, porque lo usan `crear_tablas`, las migraciones y `app/importar_carta.py`.
- `crud.py`: las 57 funciones que abrían la base pasaron a `with conexion() as conn:`. Se sacaron los `commit()` y `close()` sueltos; no cambió ningún nombre, parámetro ni valor devuelto. Las funciones que terminan llamando a otra función de `crud` (por ejemplo `crear_producto` → `obtener_producto_por_id`) hacen esa llamada **después** del `with`, para que la otra conexión ya vea lo guardado.
- `registrar_comanda`: arranca con `BEGIN IMMEDIATE` y hace `rollback()` en cada error de validación, con el comentario de la última medialuna. Devuelve lo mismo que antes.
- `actualizar_estado_pedido`: ya tenía `BEGIN IMMEDIATE`; pasó al `with` conservando sus `rollback()`.
- Quedó un solo `conn.close()` en `crud.py`, a propósito: `obtener_margen_general(conn=None)` recibe la conexión de quien la llama y solo cierra la que abre ella misma.

Cómo se probó:
- `python -m unittest discover -s tests/unit -t .`: 39 pruebas OK (las 34 de la T18 y 5 nuevas).
- La prueba nueva de dos hilos que piden a la vez la última medialuna da un pedido `ok` y otro "No hay stock suficiente". Con el `crud.py` anterior esa misma prueba **falla** (los dos salen confirmados), así que de verdad cubre el problema. Otra con 8 pedidos a la vez y 3 unidades vende exactamente 3. Las corrí 5 veces seguidas, todas OK.
- Una prueba de recorrido usa mesas, caja (abrir, totales, cerrar), márgenes, costos, aplicar precio, login y sesión con el código nuevo.
- La batería de permisos de la auditoría de la T17 (36 chequeos por la API) sigue toda OK con este `crud.py`.
