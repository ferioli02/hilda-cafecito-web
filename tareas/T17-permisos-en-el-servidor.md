# T17: Permisos de empleados validados en el servidor

**Asignada a:** Antigravity (Gemini)
**Cuándo:** cuando Antigravity termine la T16. Puede ir en paralelo con la T18 (Claude) y la T20 (Copilot): no tocan los mismos archivos.
**Antes de empezar:** leé `AGENTS.md`. Tocá solo los archivos de la lista.

## Por qué

El panel guarda permisos por empleado (`permiso_stock`, `permiso_precios`, `permiso_metricas`, `permiso_resenas`) pero el servidor **no los revisa**: casi todos los endpoints del panel solo piden `obtener_empleado_actual`, o sea "estar logueado". La única excepción son costos y márgenes (T15, con `requerir_permiso_precios`). Consecuencias reales hoy:

- `POST /api/empleados` lo puede usar cualquier empleado, y `EmpleadoCreateSchema.rol` acepta cualquier texto, incluido `"superadmin"`. Un barista puede crearse una cuenta de dueño.
- `PATCH /api/empleados/{id}/permisos`: cualquier empleado se puede dar todos los permisos.
- `PUT /api/productos/{id}` cambia el precio sin `permiso_precios`, así que esquiva lo que protege la T15.
- `GET /api/opiniones?solo_aprobadas=false` es **público**: cualquiera ve las reseñas que todavía no se aprobaron.

Es la regla 1 de `AGENTS.md` aplicada a permisos: lo que decide el navegador (ocultar un botón) es comodidad; la llave de verdad está en el servidor.

## Supuestos (marcados para que Lucio los confirme)

- **S1.** La lista de clientes registrados (`/api/usuarios` y su historial) tiene datos personales (nombre, email): solo **superadmin**.
- **S2.** Las promociones cambian lo que se cobra: piden **`permiso_precios`**.
- **S3.** Pedidos, caja (abrir, cerrar, ver), mesas, cobros con QR, el QR fijo y `/api/admin/config` siguen pidiendo solo estar logueado: son el trabajo diario del mostrador.

### Decisiones de Lucio

- 2/12/2026: S1, S2 y S3 confirmados tal como están.

## Archivos que podés tocar

- `app/main.py`
- `app/schemas.py` (solo el punto 3)
- `templates/admin.html`

No toques `app/crud.py` ni `app/database.py`: los está cambiando Copilot en la T20.

## Qué hacer

### 1. Dos dependencias nuevas (main.py)

Reemplazá `requerir_permiso_precios` por una función que fabrica la dependencia según el permiso, y agregá una para superadmin:

```python
PERMISOS_EMPLEADO = {"permiso_stock", "permiso_precios", "permiso_metricas", "permiso_resenas"}

def requerir_permiso(nombre: str):
    if nombre not in PERMISOS_EMPLEADO:
        raise ValueError(f"Permiso desconocido: {nombre}")  # error de programación, salta al arrancar
    def _dependencia(empleado: dict = Depends(obtener_empleado_actual)):
        if empleado.get("rol") != "superadmin" and empleado.get(nombre) != 1:
            raise HTTPException(status_code=403, detail=MENSAJES_SIN_PERMISO[nombre])
        return empleado
    return _dependencia

def requerir_superadmin(empleado: dict = Depends(obtener_empleado_actual)): ...
```

- `MENSAJES_SIN_PERMISO`: un texto claro por permiso, por ejemplo "No tenés permiso para cambiar precios ni el catálogo". Para costos/márgenes mantené el texto actual ("No tenés permiso para ver costos y precios").
- Comentá el porqué de la fábrica: una sola regla, y el permiso queda escrito en la línea del `@app...` de cada endpoint, así se ve de un vistazo quién puede qué.

### 2. Qué pide cada endpoint

| Endpoint | Regla nueva |
|---|---|
| `GET /api/empleados`, `POST /api/empleados`, `PATCH /api/empleados/{id}/permisos`, `DELETE /api/empleados/{id}` | `requerir_superadmin` |
| `GET /api/usuarios`, `GET /api/usuarios/{id}/pedidos` | `requerir_superadmin` (S1) |
| `POST /api/productos`, `PUT /api/productos/{id}`, `DELETE /api/productos/{id}` | `requerir_permiso("permiso_precios")` |
| costos y márgenes (`/api/admin/costos...`, `/api/admin/margenes...`) | `requerir_permiso("permiso_precios")` (mismo comportamiento que hoy) |
| `POST /api/promociones`, `PATCH /api/promociones/{id}/toggle` | `requerir_permiso("permiso_precios")` (S2) |
| `PATCH /api/productos/{id}/stock`, `PATCH /api/productos/{id}/stock-actual`, `GET /api/admin/stock-bajo` | `requerir_permiso("permiso_stock")` |
| `GET /api/admin/metrics` | `requerir_permiso("permiso_metricas")` |
| `POST /api/opiniones/{id}/responder`, `PATCH /api/opiniones/{id}` | `requerir_permiso("permiso_resenas")` |
| Todo lo demás del panel | sin cambios (S3) |

Ojo con `POST /api/caja/abrir` y `cerrar`: ya usan `empleado: dict = Depends(...)` como parámetro, no los toques.

### 3. Rol válido al crear empleados (schemas.py)

En `EmpleadoCreateSchema`, `rol` solo puede ser `"empleado"` o `"superadmin"` (un `field_validator` o `Literal`). Hoy acepta cualquier texto.

### 4. Reseñas sin aprobar fuera del endpoint público

- `GET /api/opiniones` (público) devuelve **siempre** solo las aprobadas. Dejá el parámetro `solo_aprobadas` para no romper a nadie, pero ignoralo (comentá por qué).
- Endpoint nuevo `GET /api/admin/opiniones` con `requerir_permiso("permiso_resenas")` que devuelve todas (`crud.listar_opiniones(solo_aprobadas=False)`, ya existe).
- En `admin.html`, `loadAdminOpiniones()` pasa a usar `adminFetch('/api/admin/opiniones')`.

### 5. El panel muestra solo lo que cada uno puede usar (admin.html)

Al loguearse ya se guarda `hilda_user_data` en `sessionStorage` con el rol y los permisos.

- Una función `puede(permiso)` que devuelve `true` si es superadmin o si tiene ese permiso en 1.
- Al entrar al panel, ocultá (`classList.add('hidden')`) los botones del menú lateral que no corresponden: `tabBtn-dashboard` sin `permiso_metricas`; `tabBtn-opiniones` sin `permiso_resenas`; `tabBtn-promos` sin `permiso_precios`; `tabBtn-equipo` y `tabBtn-usuarios` si no es superadmin.
- Hoy la pestaña inicial es `dashboard`. Si el empleado no puede ver métricas, que arranque en `pedidos`.
- En Catálogo & Stock: sin `permiso_precios`, ocultá crear, editar y borrar producto; sin `permiso_stock`, ocultá los controles de stock.
- Si igual llega un 403 (por ejemplo, el superadmin le sacó un permiso mientras estaba logueado), mostrá el `detail` del servidor en un `alert` en vez de fallar en silencio. Podés hacerlo en `adminFetch`, que ya maneja el 401.
- Comentá que ocultar es comodidad, y que el control real está en el servidor.

## Cómo saber que está bien

Con el servidor andando y una base de prueba (`DATABASE_PATH=prueba.db`), creá desde el superadmin un empleado `barista` con solo `permiso_stock`. Logueado como `barista` (con `curl` o el panel):

1. `POST /api/empleados` con `rol: "superadmin"` → **403**.
2. `PATCH /api/empleados/{su id}/permisos` dándose `permiso_precios` → **403**.
3. `PUT /api/productos/espresso` con otro precio → **403**, y el precio no cambia.
4. `PATCH /api/productos/espresso/stock` → **200** (tiene `permiso_stock`).
5. `GET /api/admin/metrics` → **403**. `GET /api/usuarios` → **403**.
6. `GET /api/opiniones?solo_aprobadas=false` sin sesión → solo aprobadas.
7. Como superadmin, todo lo anterior responde 200 como antes, y `POST /api/empleados` con `rol: "jefe"` da 422.
8. En el panel como `barista`: no ve Métricas, Reseñas, Promos, Equipo ni Clientes; arranca en Pedidos; en el catálogo puede pausar stock pero no editar productos.
9. Pedidos, caja y mesas siguen andando para `barista`.

## Resultado

- **Archivos cambiados:**
  - `app/main.py`
  - `app/schemas.py`
  - `templates/admin.html`
  - (No se tocaron `app/crud.py` ni `app/database.py`.)
- **Qué se hizo:**
  - En `app/main.py` se reemplazó `requerir_permiso_precios` por la fábrica `requerir_permiso(nombre, mensaje=None)` con `PERMISOS_EMPLEADO` y `MENSAJES_SIN_PERMISO` (conservando `"No tenés permiso para ver costos y precios"` en los endpoints de costos/márgenes) y se agregó `requerir_superadmin`.
  - Se aplicaron las dependencias en todos los endpoints según la tabla: empleados y usuarios a `requerir_superadmin`; productos ABM, costos/márgenes y promociones a `permiso_precios`; stock y stock bajo a `permiso_stock`; métricas a `permiso_metricas`; moderación/respuesta de reseñas a `permiso_resenas`. Pedidos, caja, mesas, cobros QR y `/api/admin/config` quedaron con `obtener_empleado_actual` (S3).
  - En `app/main.py` se hizo que `GET /api/opiniones` devuelva siempre solo reseñas aprobadas (ignorando `solo_aprobadas`) y se creó `GET /api/admin/opiniones` protegido con `permiso_resenas`.
  - En `app/schemas.py` se restringió `EmpleadoCreateSchema.rol` a `Literal["empleado", "superadmin"] = "empleado"`.
  - En `templates/admin.html` se agregaron `puede(permiso)`, `esSuperadmin()` y `aplicarPermisosEnPanel()` para ocultar pestañas y controles de catálogo/stock según permisos, arrancar en `pedidos` si falta `permiso_metricas`, consultar `/api/admin/opiniones` en `loadAdminOpiniones()` y mostrar en `alert` el `detail` del servidor cuando `adminFetch()` recibe `403`.
- **Cómo se probó:**
  - Con una base temporal nueva (`prueba_t17_sync.db`) sembrada con `seed.py` se creó un empleado `barista` (solo `permiso_stock=1`) y otro `sinperm` (todos en 0) y se verificó contra las rutas registradas de `app.main.app`:
    - `barista` recibe `403` en empleados (GET/POST/PATCH/DELETE), usuarios, productos ABM, costos/márgenes (verificando el mensaje exacto `"No tenés permiso para ver costos y precios"`), promociones, métricas y opiniones admin/moderación; pasa con `200` en stock y mantiene acceso en pedidos, caja, mesas y config.
    - `sinperm` recibe `403` también en los 3 endpoints de stock.
    - `superadmin` pasa todos los endpoints protegidos.
    - `GET /api/opiniones?solo_aprobadas=false` devuelve solo la reseña aprobada mientras `GET /api/admin/opiniones` devuelve aprobadas y sin aprobar.
    - `EmpleadoCreateSchema` acepta `"empleado"` y `"superadmin"` y rechaza `"jefe"` con `ValidationError` (422 en FastAPI).
    - `requerir_permiso("permiso_inexistente")` lanza `ValueError` al definir la ruta.
  - Se corrió `python -m unittest discover -s tests/unit -t .` (39 tests OK).

### Auditoría (Claude, 2/12/2026)

OK, sin correcciones. Probado con TestClient en una copia aparte con un empleado que solo tiene permiso de stock: 403 en empleados, precios, productos, promos, métricas, clientes, costos y reseñas; 200 en stock, pedidos, caja y mesas; 422 con `rol: "jefe"`. En el panel (Chromium) ese empleado arranca en Pedidos y no ve lo que no puede usar; el superadmin ve todo como antes.
