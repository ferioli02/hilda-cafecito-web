# T15b: Márgenes editables desde el panel (general y por categoría) y precio de referencia

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md` y la ficha `T15-precio-sugerido.md` (esta es una continuación). La T15 está auditada pero **todavía no se subió**: trabajá sobre lo que hay en la carpeta.

## Por qué

Con la T15, el margen objetivo de **cada producto** ya se puede cambiar desde el panel. Pero si un producto no tiene margen propio usa un 70% fijo en el código (`MARGEN_OBJETIVO_POR_DEFECTO`), y eso no tiene sentido para todo: un café cuesta muy poco hacerlo y aguanta un margen alto, mientras que algo de reventa (un alfajor comprado, una gaseosa) deja mucho menos. Lucio quiere:

1. Cambiar el **margen general** desde el panel.
2. Tener un **margen por categoría**, también editable.
3. Cargar a mano un **precio de referencia** por producto (lo que cobra la competencia) y que el panel avise si el precio sugerido queda muy por encima.

## Cómo se elige el margen de un producto (herencia)

De lo más específico a lo más general, se usa el primero que exista:

1. El margen propio del producto (`costos_productos.margen_objetivo`, ya existe).
2. El margen de su categoría (`margenes_categoria.margen`, nuevo; `NULL` = no tiene).
3. El margen general (`configuracion`, clave `margen_objetivo_por_defecto`, nuevo).
4. Si tampoco está, la constante `MARGEN_OBJETIVO_POR_DEFECTO = 70`.

Cada fila de costos tiene que decir de dónde salió su margen, en un campo `margen_origen`: `"producto"`, `"categoria"` o `"general"`.

## Supuestos (marcados para que Lucio los confirme)

Las categorías que hay hoy en la base son `cafes`, `frios`, `dulce` y `salado`. Márgenes iniciales sugeridos (constante `MARGENES_CATEGORIA_INICIALES` en `crud.py`):

| Categoría | Margen inicial | Por qué |
|---|---|---|
| `cafes` | 80% | El insumo (café, leche, vaso) es una parte chica del precio. |
| `frios` | 75% | Bebidas preparadas: un poco más de insumo que un café (hielo, jarabes, chocolate). **Supuesto**: no son de reventa. |
| `dulce` | 68% | **Supuesto**: pastelería hecha en Hilda. |
| `salado` | 62% | Comida: más insumo y más mano de obra. |

Productos de **reventa** (algo que se compra hecho y se vende igual): no hay categoría propia, así que se manejan con margen propio por producto. El manual sugiere alrededor de 45%.

Si Lucio cambia algo antes de que empieces, va a estar en "Decisiones de Lucio".

### Decisiones de Lucio

(vacío por ahora)

## Archivos que podés tocar

- `app/database.py`
- `app/crud.py`
- `app/schemas.py`
- `app/main.py`
- `templates/admin.html`
- `docs/manual-del-panel.md`, solo para el punto 7

## Qué hacer

### 1. Base (database.py)

En `crear_tablas()`:

```sql
CREATE TABLE IF NOT EXISTS configuracion (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL,
    actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS margenes_categoria (
    categoria TEXT PRIMARY KEY,
    margen INTEGER,                   -- NULL = usar el margen general
    actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

- `configuracion` es una tabla clave-valor para ajustes del negocio que se cambian desde el panel, así no hace falta una tabla nueva por cada ajuste. No insertes filas: si falta la clave, se usa la constante.
- En `margenes_categoria`, después de crearla, cargá los márgenes iniciales con `INSERT OR IGNORE` (uno por categoría de la tabla de arriba). Explicá el porqué en un comentario: `OR IGNORE` no pisa lo que Lucio ya cambió, y para "sacarle" el margen a una categoría se pone `margen = NULL` en vez de borrar la fila, así el arranque siguiente no lo vuelve a cargar.
- Columna nueva `precio_referencia INTEGER` (puede ser `NULL`) en `costos_productos`: en el `CREATE TABLE` de la T15 **y** en `migrar_columnas_faltantes()` (regla 3 de `AGENTS.md`). Revisá en qué orden se llaman `crear_tablas()` y `migrar_columnas_faltantes()`: si la migración corre antes de que exista la tabla, el `ALTER TABLE` falla. Que funcione en los dos casos (base nueva y base que ya tiene `costos_productos` sin la columna).

### 2. Consultas (crud.py)

- `MARGEN_OBJETIVO_POR_DEFECTO = 70` queda como respaldo (actualizá su comentario). Agregá `MARGENES_CATEGORIA_INICIALES` (la tabla de arriba) y `UMBRAL_AVISO_REFERENCIA = 15` (en %).
- `obtener_margen_general(conn) -> int`: lee la clave `margen_objetivo_por_defecto`. Si falta o el valor no es un entero entre 0 y 90, devolvé la constante.
- `guardar_margen_general(margen) -> int`: upsert en `configuracion`.
- `listar_margenes_categoria()`: todas las categorías que existen en `productos` (`SELECT DISTINCT categoria`), con `LEFT JOIN margenes_categoria`, y para cada una su `margen` (puede ser `null`) y cuántos productos tiene.
- `guardar_margen_categoria(categoria, margen)`: upsert; `margen` puede ser `None`. Si la categoría no existe en `productos`, devolvé `None` (el endpoint da 404).
- Las consultas de costos (`listar_costos_productos`, `_obtener_costo_producto`) suman `LEFT JOIN margenes_categoria mc ON mc.categoria = p.categoria` y traen `mc.margen AS margen_categoria` y `cp.precio_referencia`.
- `_armar_fila_costo(fila, margen_general)` aplica la herencia y agrega `margen_aplicado` y `margen_origen`. Con precio de referencia y precio sugerido cargados, agregá `diferencia_referencia` (en %, un decimal: `(sugerido - referencia) / referencia * 100`) y `aviso_referencia` (`true` si esa diferencia supera `UMBRAL_AVISO_REFERENCIA`). Si falta alguno de los dos, ambos en `null`.
- `listar_costos_productos`, `guardar_costo_producto` y `aplicar_precio_sugerido` leen el margen general **una vez** con `obtener_margen_general(conn)` y se lo pasan. `aplicar_precio_sugerido` tiene que usar el margen heredado que sale de la base.
- `guardar_costo_producto` guarda también `precio_referencia`.

Todo con parámetros `?`.

### 3. Esquemas (schemas.py)

- `CostoProductoUpdate`: sumá `precio_referencia: Optional[int] = Field(default=None, ge=0, le=10_000_000)`.
- `MargenGeneralUpdate`: `margen: int = Field(..., ge=0, le=90)`.
- `MargenCategoriaUpdate`: `margen: Optional[int] = Field(default=None, ge=0, le=90)`.

### 4. Endpoints (main.py)

Todos con `Depends(requerir_permiso_precios)`:

- `GET /api/admin/costos`: `margen_por_defecto` ahora sale de `obtener_margen_general`.
- `GET /api/admin/margenes` → `{"general": N, "categorias": [...]}`.
- `PUT /api/admin/margenes/general` con `MargenGeneralUpdate`.
- `PUT /api/admin/margenes/categoria/{categoria}` con `MargenCategoriaUpdate`; 404 si la categoría no existe.

**Ojo con las rutas:** no las pongas abajo de `/api/admin/costos/...`, porque `PUT /api/admin/costos/{producto_id}` las atraparía como si fueran el id de un producto. Por eso van en `/api/admin/margenes/...`.

### 5. Panel: márgenes (admin.html)

En la sección "Costos y precio sugerido", arriba de la tabla, un bloque **"Márgenes objetivo"**:

- **General:** input (entero de 0 a 90) con el valor actual y botón "Guardar".
- **Por categoría:** una fila por categoría con su nombre (por `escapeHtml()`), cuántos productos tiene, un input (vacío = usa el general, con el general como placeholder) y "Guardar".
- Al guardar cualquiera de los dos: validá el rango antes de mandar, hacé el `PUT` con `adminFetch` y **recargá la tabla de costos**, porque cambian los sugeridos y los colores. Si el servidor da error, mostrá su `detail` y volvé el input al valor anterior.
- Debajo, en chico: "Cambiar un margen no cambia ningún precio de la carta: solo los precios sugeridos. Los precios cambian cuando tocás Aplicar."
- Actualizá el texto explicativo ("Con N%, de cada $1.000...") con el margen general.

### 6. Panel: tabla de costos (admin.html)

- En la columna "Margen objetivo %", el placeholder es el margen heredado (`margen_aplicado`), y abajo del input, en chico, de dónde sale: "de la categoría" o "general". Si el producto tiene margen propio, no muestres nada.
- Columna nueva **"Precio de referencia"** (input opcional, se guarda junto con costo y margen en el mismo `PUT`).
- Si `aviso_referencia` es `true`, al lado del precio sugerido un aviso en ámbar: "N% arriba de la referencia". Que el texto salga del número del servidor.

### 7. Manual (docs/manual-del-panel.md)

En "Costos y precio sugerido", sumá:

- La herencia del margen (producto, categoría, general) con un ejemplo.
- Los márgenes iniciales por categoría y el porqué de cada uno (tabla de arriba), y que los de reventa conviene cargarlos con margen propio, alrededor de 45%.
- El precio de referencia: se carga a mano mirando a la competencia. Si el sugerido queda muy arriba, hay tres caminos: bajar el costo (otro proveedor, otra receta), aceptar un margen menor en ese producto, o diferenciarlo (presentación, tamaño) para justificar el precio.

**No instales nada, no uses git, no borres archivos ni datos.** Si algo necesita una decisión, anotalo en el Resultado y seguí con lo demás.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores.
- Con una base temporal (no la de Lucio):
  - Base nueva: `margenes_categoria` tiene `cafes 80`, `frios 75`, `dulce 68` y `salado 62`. `GET /api/admin/margenes` da `general: 70`.
  - Una base que ya tiene `costos_productos` **sin** `precio_referencia` arranca y gana la columna.
  - Reiniciar la app no pisa un margen de categoría cambiado ni uno puesto en `NULL`.
  - Herencia, con un producto de `cafes` con costo $1.200:
    - sin margen propio da origen `categoria`, 80% y sugiere $6.000;
    - con margen propio 65 da origen `producto` y $3.500 (3.428,6 redondeado arriba);
    - con la categoría en `NULL` y el general en 60 da origen `general` y $3.000.
  - `aplicar` usa el margen heredado.
  - Precio de referencia $5.000 con sugerido $6.000: `diferencia_referencia` 20.0 y `aviso_referencia` `true`. Con referencia $5.500 (diferencia 9,1%): `false`.
  - Margen 91 o -1 da 422. Una categoría inexistente da 404. Sin token, 401. Sin permiso de precios, 403.
  - Guardar el margen general dos veces deja **una** fila en `configuracion`.
  - Ningún precio de `productos` cambia al guardar márgenes.
  - `GET /api/productos` (público) sigue sin `costo`, `margen` ni `precio_referencia`.
- No cambiaste nada fuera de los archivos de la lista.

## Resultado

- **Archivos cambiados:** `app/database.py`, `app/crud.py`, `app/schemas.py`, `app/main.py`, `templates/admin.html`, `docs/manual-del-panel.md`.
- **Qué se hizo:** Se agregaron en `database.py` las tablas `configuracion` y `margenes_categoria` (sembrada con `INSERT OR IGNORE` para `cafes 80`, `frios 75`, `dulce 68`, `salado 62`) y la columna `precio_referencia` en `costos_productos` tanto en `crear_tablas()` como en `migrar_columnas_faltantes()`. En `crud.py` se incorporaron `MARGENES_CATEGORIA_INICIALES`, `UMBRAL_AVISO_REFERENCIA = 15`, la gestión de margen general y por categoría, la herencia `producto → categoria → general` (`margen_origen` y `margen_aplicado` usados también en `aplicar_precio_sugerido`), y el cálculo de `diferencia_referencia` y `aviso_referencia`. En `schemas.py` y `main.py` se amplió `CostoProductoUpdate` con `precio_referencia`, se sumaron `MargenGeneralUpdate`, `MargenCategoriaUpdate` y los endpoints `/api/admin/margenes`, `/api/admin/margenes/general` y `/api/admin/margenes/categoria/{categoria}` protegidos con `requerir_permiso_precios`. En `admin.html` se agregó el bloque **Márgenes objetivo** (general y por categoría con recarga automática de la tabla), el origen del margen heredado debajo del input, la columna **Precio de referencia** y el aviso en ámbar cuando el sugerido supera el umbral; además se amplió `docs/manual-del-panel.md` con herencia, márgenes iniciales (incluyendo reventa ~45%) y precio de referencia. Se aplicaron los supuestos iniciales de la ficha ("Decisiones de Lucio" estaba vacío).
- **Cómo se probó:** Se ejecutó `python -c "import app.main"` sin errores, se validó la sintaxis JS de `templates/admin.html` con `node --check`, y se corrieron pruebas sobre dos bases SQLite temporales (sin tocar `hilda_cafecito.db`): base nueva (márgenes iniciales, `GET /api/admin/margenes` con `general: 70`, herencia `categoria` 80% → $6.000, `producto` 65% → $3.500 y `general` 60% → $3.000, `aplicar` con margen heredado, precio de referencia $5.000 → `20.0`/`True` y $5.500 → `9.1`/`False`, validaciones 422/404/401/403, fila única en `configuracion`, persistencia de cambios y `NULL` tras reiniciar `crear_tablas()`, sin cambios en `productos.precio` al editar márgenes, y `GET /api/productos` sin campos sensibles) y base migrada (con `costos_productos` sin `precio_referencia`, verificando que la migración agrega la columna preservando los datos previos). (Nota: en este entorno sin `httpx` instalado ni sockets locales habilitados, las rutas, dependencias y esquemas FastAPI/Pydantic se probaron en proceso contra las bases temporales.)
