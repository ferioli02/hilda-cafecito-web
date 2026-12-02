# T16: Importar la carta de Bistrosoft a la app

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`. Tocá solo los archivos de la lista.

## Por qué

Lucio deja Bistrosoft y quiere que la app tenga la carta real: los mismos productos, con los precios de hoy. Claude ya bajó la carta pública de Bistrosoft (118 productos) y la dejó lista en un CSV, con cada producto mapeado a una categoría de la app. Esta ficha es para **cargar ese CSV en la base** con un script, sin escribir los 78 productos a mano en el panel.

## El CSV

Archivo: `datos/carta-bistrosoft.csv` (Lucio lo copia ahí desde los archivos del proyecto antes de que empieces). UTF-8 con BOM, separado por comas. Columnas:

| Columna | Qué es |
|---|---|
| `importar` | `si` o `no`. Las filas con `no` se ignoran (la columna `nota` dice por qué). |
| `id` | Id del producto en la app (texto, como los de `app/seed.py`). |
| `nombre` | Nombre para la carta, ya prolijo ("jyq" pasó a "jamón y queso", etc.). |
| `categoria` | `cafes`, `frios`, `dulce`, `salado` o `flores`. |
| `precio` | Pesos enteros (precio de mostrador en Bistrosoft). |
| `disponible` | `1` o `0`, como estaba en Bistrosoft. |
| `reventa` | `si` si es algo que se compra hecho y se vende igual (agua, gaseosa, sin TACC, flores). |
| `descripcion` | Vacía: Bistrosoft no tenía descripciones. |
| `nota`, `nombre_bistrosoft`, `categoria_bistrosoft`, `sku_bistrosoft` | Solo de referencia. El script no las usa. |

Hay 18 filas cuyo `id` ya existe en `app/seed.py` (espresso, flat-white, avoscon, etc.). Esos productos ya tienen descripción y foto buenas: **no hay que pisarlas**.

## Supuestos (marcados para que Lucio los confirme)

- **S1.** Si el producto ya existe (mismo `id`), se actualiza **solo el precio**. Nombre, categoría, descripción, foto, badge y disponibilidad quedan como están, porque pueden haberse editado desde el panel.
- **S2.** Los productos nuevos entran con la foto por defecto que usa el panel (`https://images.unsplash.com/photo-1510591509098-f4fdc6d0ff04?auto=format&fit=crop&w=800&q=80`), badge `Especialidad` y descripción vacía. Lucio les pone foto y texto después desde el panel.
- **S3.** A los productos con `reventa = si` se les carga un **margen propio de 45%** en `costos_productos` (con `costo = 0`), como dice el manual del panel. Si ya tienen fila en `costos_productos`, no se toca.
- **S4.** Los productos de la app que **no** están en el CSV no se tocan ni se borran (por ejemplo `scon-hierbas`). Nada se borra.
- **S5.** Los adicionales de Bistrosoft (extra shot, leche de almendras, huevo, palta, etc.) **no entran en esta ficha**: la app no tiene adicionales todavía. Están en `adicionales-bistrosoft.csv` para una ficha futura.
- **S6.** **Flores** (ramo chico y ramo grande): en Bistrosoft cada ramo tenía dos precios, efectivo y Mercado Pago ($2.000 más). La app tiene un solo precio por producto, así que se carga **el de Mercado Pago** ($19.000 y $21.000): así nunca se cobra de menos. Si en el mostrador se cobra en efectivo, se hace el descuento a mano. Van en una categoría nueva `flores`, que en el menú público aparece en "Todos" (agregar un botón propio en `index.html` queda fuera de esta ficha).

### Decisiones de Lucio

- 2/12/2026: las flores **sí** van a la app (ver S6).

## Archivos que podés tocar

- `app/importar_carta.py` (nuevo)
- `datos/carta-bistrosoft.csv` (solo leerlo, no lo edites)
- `docs/manual-del-panel.md`, solo para el punto 4

## Qué hacer

### 1. Script `app/importar_carta.py`

Se corre desde la raíz del repo, igual que la app:

```
python -m app.importar_carta datos/carta-bistrosoft.csv            # prueba: muestra qué haría, no escribe nada
python -m app.importar_carta datos/carta-bistrosoft.csv --aplicar  # escribe en la base
```

Usá `argparse` y `csv` de la librería estándar (nada de pandas). Abrí el CSV con `encoding="utf-8-sig"` para que el BOM no se pegue al nombre de la primera columna.

### 2. Qué hace con cada fila (`importar = si`)

1. **Validar** antes de escribir nada, y si alguna fila falla, cortar sin tocar la base y listar todos los errores juntos:
   - `id` no vacío, solo minúsculas, números y guiones.
   - `categoria` dentro de `{"cafes", "frios", "dulce", "salado", "flores"}`.
   - `precio` entero mayor a 0. `disponible` 0 o 1.
   - `id` sin repetir dentro del CSV.
2. Si el `id` **ya existe** en `productos`: `UPDATE productos SET precio = ? WHERE id = ?` (S1). Si el precio es el mismo, contalo como "sin cambios".
3. Si **no existe**: `INSERT INTO productos (id, nombre, categoria, precio, badge, descripcion, imagen_url, disponible) VALUES (?, ?, ?, ?, ?, ?, ?, ?)` con los valores de S2.
4. Si `reventa = si`: `INSERT OR IGNORE INTO costos_productos (producto_id, costo, margen_objetivo) VALUES (?, 0, 45)` (S3).

Reglas:

- Todo con parámetros `?` (regla 2 de `AGENTS.md`).
- **Una sola transacción**: o entra todo o no entra nada. Usá `get_db()` de `app/database.py`, que ya respeta `DATABASE_PATH`.
- Llamá a `crear_tablas()` al principio, por si la base es nueva.
- Con `--aplicar`, llamá a `respaldar_base()` **antes** de escribir, así hay un backup si algo sale mal.
- Al final imprimí un resumen: cuántos nuevos, cuántos con precio actualizado (con precio viejo → nuevo de cada uno), cuántos sin cambios, cuántas filas ignoradas. En modo prueba, aclará al final que no se escribió nada.

### 3. Comentarios

Comentá el porqué de S1 (no pisar lo editado en el panel) y de la transacción única. Lucio lee el código.

### 4. Manual (docs/manual-del-panel.md)

Una sección corta "Importar la carta desde un CSV": los dos comandos, que primero conviene correr la prueba, y que en Railway se corre con `railway ssh` dentro del servicio (ahí `DATABASE_PATH` ya apunta al volumen `/data`).

## Cómo saber que está bien

1. Con una base de prueba vacía (`DATABASE_PATH=prueba.db`): arrancá la app una vez para que siembre `seed.py`, cortala, corré la prueba y después `--aplicar`. El resumen tiene que dar 60 nuevos y 18 existentes con precio actualizado (78 filas con `importar = si`), y la tabla `productos` tiene que quedar con 79 (los 19 del seed + 60; `scon-hierbas` queda como estaba).
2. Corré `--aplicar` **otra vez**: tiene que decir 0 nuevos y todo "sin cambios" (es repetible sin duplicar).
3. Cambiá a mano la descripción de `flat-white` en el panel, volvé a importar: la descripción tiene que seguir igual.
4. Poné una categoría inventada en una fila de una copia del CSV: el script tiene que cortar sin escribir nada.
5. Abrí el menú público: los productos nuevos aparecen en su categoría con la foto por defecto.
6. En "Costos y precio sugerido", el agua, la Coca-Cola y los ramos muestran margen propio 45%.

## Resultado

- **Archivos cambiados:**
  - `app/importar_carta.py` (nuevo)
  - `docs/manual-del-panel.md` (se agregó la sección corta "Importar la carta desde un CSV")
- **Qué se hizo:**
  - Se creó el script CLI `app/importar_carta.py` usando solo librería estándar (`argparse`, `csv`, `re`) y `encoding="utf-8-sig"` para soportar el BOM de `datos/carta-bistrosoft.csv`, con modo prueba por defecto y `--aplicar` para escribir.
  - Valida todas las filas con `importar = si` antes de tocar la base (`id`, `nombre`, `categoria`, `precio > 0`, `disponible` 0/1, `reventa` si/no y duplicados de `id` entre filas a importar) y corta listando todos los errores juntos si algo falla.
  - Llama a `crear_tablas()`, hace backup previo con `respaldar_base()` en `--aplicar` y ejecuta todos los cambios en una única transacción (`with conn`): actualiza solo el precio en existentes (S1), inserta nuevos con foto por defecto, badge `Especialidad` y descripción vacía (S2), y carga margen 45% con `INSERT OR IGNORE` en `costos_productos` para `reventa = si` (S3), sin borrar productos fuera del CSV (S4).
  - Se documentaron los comandos y su uso en Railway con `railway ssh` en `docs/manual-del-panel.md`.
- **Cómo se probó:**
  - Sobre una base temporal nueva (`prueba.db`, fuera del repo para no ensuciarlo) sembrada con `crear_tablas()` y `sembrar_si_vacio()` (19 productos):
    1. Modo prueba (`python -m app.importar_carta datos/carta-bistrosoft.csv`): reportó 60 nuevos, 17 precios actualizados, 1 sin cambios, 40 ignoradas y 6 márgenes de reventa 45% a cargar, dejando la base intacta en 19 productos.
    2. Primer `--aplicar`: generó backup en `backups/` y dejó 79 productos (`scon-hierbas` intacto).
    3. Segundo `--aplicar`: 0 nuevos, 0 precios actualizados, 78 sin cambios y 0 márgenes cargados (repetible).
    4. Se editó manualmente descripción y precio de `flat-white`, y costo/margen de `agua-con-o-sin-gas`, y se reimportó con `--aplicar`: el precio de `flat-white` volvió a $5.400 manteniendo intacta la descripción editada, y la fila manual de `costos_productos` no se pisó.
    5. Con una copia inválida del CSV (categoría inventada, `id` inválido, precio 0, disponible 2 e `id` duplicado): cortó con código de salida 1 listando los 5 errores juntos sin tocar la base.
    6. Se verificó con `crud.listar_productos` y `crud.listar_costos_productos` que los productos nuevos tienen la foto por defecto y badge `Especialidad`, que `ramo-chico` ($19.000) y `ramo-grande` ($21.000) están en `flores`, y que los ítems de reventa (`coca-cola-comun-o-zero`, `ramo-chico`, `ramo-grande`, `scones-de-queso-sin-tacc`, `cookie-sin-tacc`) muestran `margen_objetivo = 45` (`margen_origen = producto`, `costo = 0`).
- **Notas / decisiones a revisar por Lucio:**
  - En la primera importación sobre el seed dieron **17** precios actualizados y **1** sin cambios (en vez de 18 actualizados), porque `capuccino` ya vale $5.000 tanto en `app/seed.py` como en `datos/carta-bistrosoft.csv`, y según la regla del punto 2 si el precio es igual se cuenta como "sin cambios".
  - Los supuestos S1–S6 siguen pendientes de confirmación formal en `### Decisiones de Lucio` (se implementaron todos tal como indica la ficha).
