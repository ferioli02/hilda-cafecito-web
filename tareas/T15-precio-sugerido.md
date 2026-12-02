# T15: Precio sugerido por producto (costo + margen)

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`. Nadie más está trabajando en el repo esta vez, pero igual tocá solo los archivos de la lista.

## Por qué

Hoy el precio de cada producto se carga a mano y nadie ve cuánto se gana con él. Con la inflación, el costo de los insumos sube y el precio queda atrasado sin que se note. Queremos que el panel muestre, para cada producto, **cuánto cuesta hacerlo, cuánto se gana con el precio actual y qué precio habría que cobrar** para llegar al margen que queremos. Es la Pista E del PRD ("Precio sugerido por producto").

## Cómo se calcula (leelo, es la parte importante)

Hay dos formas de hablar de "ganancia" y se confunden seguido:

- **Recargo (markup)**: cuánto se le suma al costo. "Costo por 3" es un recargo del 200%.
- **Margen**: qué parte del **precio** es ganancia. Es lo que se usa para analizar el negocio, y es lo que usamos acá.

Con margen objetivo `m` (en %), el precio que lo cumple es:

```
precio_sugerido = costo / (1 - m / 100)
```

Ejemplo: un café que cuesta $1.200 hacer, con margen objetivo 70%: `1200 / 0,30 = $4.000`. Si en cambio se hiciera "costo por 3" saldría $3.600, que es un margen del 66,7%, no del 70%.

Y el margen real con el precio que hay hoy:

```
margen_real = (precio - costo) / precio * 100
```

Reglas del cálculo:

1. Todo en pesos enteros (las columnas de precio ya son `INTEGER`). Para no perder precisión, calculá con enteros: `ceil(costo * 100 / (100 - m))`. Usá `math.ceil` o el truco `-(-a // b)`; **no** uses `float` para el precio.
2. Redondeá el precio sugerido **hacia arriba** al múltiplo de **$100** (constante `REDONDEO_PRECIO_SUGERIDO = 100`), porque así se ponen los precios en la carta y redondear para abajo te deja por debajo del margen.
3. El margen objetivo va de 0 a 90 (validalo con Pydantic). Más de 90 da precios absurdos y 100 divide por cero.
4. `margen_real` con un decimal. Si el precio es 0 o no hay costo cargado, devolvé `null` (no inventes un 100%).

## Supuestos (marcados para que Lucio los confirme)

- **S1.** El costo es **un solo número por producto**: lo que cuesta hacer una unidad (insumos: café, leche, vaso, etc.), cargado a mano. Calcularlo desde una receta con insumos y cantidades queda para otra ficha.
- **S2.** Margen objetivo **por defecto: 70%**, en la constante `MARGEN_OBJETIVO_POR_DEFECTO = 70` de `crud.py`. Cada producto puede tener el suyo; si no tiene, usa el de defecto.
- **S3.** El precio se considera **final**, sin separar IVA ni la comisión de Mercado Pago. Si más adelante se quiere descontar la comisión, se agrega como otro porcentaje.

Si Lucio cambia alguno antes de que empieces, va a estar escrito acá abajo, en "Decisiones de Lucio".

### Decisiones de Lucio

(vacío por ahora)

## Archivos que podés tocar

- `app/database.py`
- `app/crud.py`
- `app/schemas.py`
- `app/main.py`
- `templates/admin.html`
- `docs/manual-del-panel.md`, solo para el punto 6

## Qué hacer

### 1. Tabla nueva `costos_productos` (database.py)

En `crear_tablas()`, una tabla aparte, **no columnas nuevas en `productos`**:

```sql
CREATE TABLE IF NOT EXISTS costos_productos (
    producto_id TEXT PRIMARY KEY,
    costo INTEGER NOT NULL DEFAULT 0,
    margen_objetivo INTEGER,          -- NULL = usar el margen por defecto
    actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (producto_id) REFERENCES productos(id) ON DELETE CASCADE
);
```

Poné un comentario que explique el porqué: `GET /api/productos` es **público** (lo usa el menú de los clientes) y devuelve `p.*`. Si el costo fuera una columna de `productos`, cualquiera vería cuánto nos cuesta cada cosa. En una tabla aparte, el menú público no cambia y el costo solo sale por endpoints del panel.

Como es una tabla nueva con `CREATE TABLE IF NOT EXISTS`, no hace falta tocar `migrar_columnas_faltantes()`: se crea sola al arrancar, también en Railway.

### 2. Consultas (crud.py)

- Constantes `MARGEN_OBJETIVO_POR_DEFECTO = 70` y `REDONDEO_PRECIO_SUGERIDO = 100`.
- `calcular_precio_sugerido(costo: int, margen: int) -> int` y `calcular_margen_real(precio: int, costo: int) -> float | None`, funciones puras (sin base), con las reglas de arriba. Así se pueden probar solas.
- `listar_costos_productos()`: un `SELECT` de `productos` con `LEFT JOIN costos_productos` (para que salgan también los productos sin costo cargado), con `id, nombre, categoria, precio, costo, margen_objetivo`. En Python agregá a cada fila `margen_aplicado` (el suyo o el de defecto), `precio_sugerido` (solo si hay costo mayor a 0) y `margen_real`. Ordená por categoría y nombre.
- `guardar_costo_producto(producto_id, costo, margen_objetivo)`: `INSERT ... ON CONFLICT(producto_id) DO UPDATE SET ...` (un "upsert": crea la fila la primera vez y la actualiza las siguientes), poniendo `actualizado_en = CURRENT_TIMESTAMP`. Si el producto no existe, devolvé `None`. Devolvé la fila ya calculada, igual que en el listado.
- `aplicar_precio_sugerido(producto_id)`: lee el costo y el margen **de la base**, calcula el sugerido **en el servidor** y hace `UPDATE productos SET precio = ? WHERE id = ?`. Si no hay costo cargado, `ValueError("Cargá el costo antes de aplicar el precio sugerido.")`. Devolvé la fila calculada.

Todo con parámetros `?`.

### 3. Esquemas (schemas.py)

`CostoProductoUpdate` con `costo: int = Field(..., ge=0, le=10_000_000)` y `margen_objetivo: Optional[int] = Field(default=None, ge=0, le=90)`.

### 4. Endpoints (main.py)

- `GET /api/admin/costos` → `crud.listar_costos_productos()`. Incluí en la respuesta el margen por defecto, por ejemplo `{"margen_por_defecto": 70, "productos": [...]}`, para que el panel lo muestre.
- `PUT /api/admin/costos/{producto_id}` con `CostoProductoUpdate` → 404 si el producto no existe.
- `POST /api/admin/costos/{producto_id}/aplicar` → 400 con el mensaje del `ValueError`, 404 si no existe. **No recibe ningún precio del navegador**: el precio sale del cálculo del servidor (regla 1 de `AGENTS.md`).

Los tres con `Depends(obtener_empleado_actual)` y, además, que el empleado sea `superadmin` o tenga `permiso_precios = 1`; si no, 403 "No tenés permiso para ver costos y precios". Hacelo con una función chica `requerir_permiso_precios` que use `obtener_empleado_actual`, así se puede reusar. Comentá el porqué: los costos son información sensible del negocio, no alcanza con estar logueado.

### 5. Panel (admin.html)

En la vista **Catálogo & Stock**, debajo de la grilla de productos, una sección **"Costos y precio sugerido"** (que se pueda plegar, cerrada al entrar):

- Arriba, una línea: "Margen objetivo por defecto: 70%" (el valor que manda el servidor) y una explicación corta: "El margen es qué parte del precio es ganancia. Con 70%, de cada $1.000 que cobrás, $700 te quedan para cubrir sueldos, alquiler y ganancia."
- Una tabla con: Producto, Precio actual, Costo (input), Margen objetivo % (input, vacío = por defecto, con el placeholder del valor por defecto), Margen real, Precio sugerido, y un botón **"Aplicar"**.
- Al salir de un input (o con un botón "Guardar" por fila), `PUT` con `adminFetch` y redibujá la fila con lo que devuelve el servidor. **No calcules el precio sugerido en el navegador**: mostrá siempre el que manda el servidor.
- Margen real en **rojo** si está por debajo del margen aplicado, en verde si lo cumple, y "—" si no hay costo.
- "Aplicar" pide `confirm("¿Cambiar el precio de X de $A a $B?")`, llama al `POST .../aplicar`, y después recarga la tabla y la grilla de productos.
- Nombres de producto por `escapeHtml()`. Montos con el mismo formato de pesos que ya usa el panel.
- Si el endpoint responde 403, la sección muestra "No tenés permiso para ver costos" y no rompe el resto de la vista.

### 6. Manual (docs/manual-del-panel.md)

Una sección corta "Costos y precio sugerido": qué es el margen (con el ejemplo del café de $1.200), cómo cargar el costo, qué significa el rojo, y que "Aplicar" cambia el precio de la carta al instante.

**No instales nada, no uses git, no borres archivos ni datos.** Si algo necesita una decisión, anotalo en el Resultado y seguí con lo demás.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores.
- Con una base temporal (no la de Lucio):
  - `calcular_precio_sugerido(1200, 70)` da `4000`; `(1000, 65)` da `2900` (2857,1 redondeado arriba a $100); `(0, 70)` da `0`.
  - `calcular_margen_real(4000, 1200)` da `70.0`; con precio 0, `None`.
  - `GET /api/productos` (público) **no** tiene `costo` ni `margen_objetivo` en ninguna fila.
  - Sin token, los tres endpoints dan 401; con un empleado sin `permiso_precios`, 403.
  - Guardar costo dos veces del mismo producto deja **una** fila en `costos_productos`.
  - `aplicar` sin costo da 400; con costo, cambia `productos.precio` al sugerido y el menú público muestra el precio nuevo.
  - Un producto sin costo cargado aparece en el listado con `precio_sugerido` y `margen_real` en `null`.
- No cambiaste nada fuera de los archivos de la lista.

## Resultado

- **Archivos cambiados:** `app/database.py`, `app/crud.py`, `app/schemas.py`, `app/main.py`, `templates/admin.html`, `docs/manual-del-panel.md`.
- **Qué se hizo:** Se creó la tabla aparte `costos_productos` en `crear_tablas()` para no exponer costos en `GET /api/productos`. En `crud.py` se agregaron `MARGEN_OBJETIVO_POR_DEFECTO = 70`, `REDONDEO_PRECIO_SUGERIDO = 100`, las funciones puras `calcular_precio_sugerido` (aritmética entera con redondeo hacia arriba a $100) y `calcular_margen_real`, y las operaciones SQL (`listar_costos_productos`, upsert `guardar_costo_producto` y `aplicar_precio_sugerido` server-side). En `schemas.py` y `main.py` se sumó `CostoProductoUpdate`, la dependencia `requerir_permiso_precios` (401 sin sesión, 403 sin `permiso_precios` ni `superadmin`) y los tres endpoints bajo `/api/admin/costos`. En `admin.html` se agregó la sección plegable (cerrada al entrar) **Costos y precio sugerido** dentro de **Catálogo & Stock** con guardado por fila desde el servidor, semáforo rojo/verde de margen real, confirmación al aplicar y manejo de 403; además se documentó la función en `docs/manual-del-panel.md`. Se aplicaron los supuestos S1–S3 de la ficha (la sección "Decisiones de Lucio" estaba vacía).
- **Cómo se probó:** Se ejecutó `python -c "import app.main"` sin errores, se validó la sintaxis del JS de `templates/admin.html` con `node --check`, y se corrió una batería de pruebas sobre una base SQLite temporal (sin tocar `hilda_cafecito.db`) verificando los cálculos puros (`(1200, 70) -> 4000`, `(1000, 65) -> 2900`, `(0, 70) -> 0`, `calcular_margen_real(4000, 1200) -> 70.0` y `None` con precio 0), ausencia de `costo`/`margen_objetivo` en `GET /api/productos`, registro de dependencias y respuestas 401/403/404/400/422, unicidad del upsert en `costos_productos`, listado con `null` para productos sin costo, y actualización del precio en `productos` y el menú público al aplicar. (Nota: en este entorno sin `httpx` instalado ni sockets locales habilitados, los endpoints y dependencias de FastAPI se probaron invocando las rutas, dependencias y esquemas Pydantic en proceso contra la base temporal.)
