# T21: Un panel que no se rompe solo

**Asignada a:** GitHub Copilot (VS Code, modo Agent). Como Copilot no anduvo, la hizo Claude el 2/12.
**Cuándo:** al final, cuando estén terminadas y auditadas la T17 y la T19 (tocan `templates/admin.html` y `app/main.py`) y la T20 (Copilot no puede hacer dos fichas a la vez).
**Antes de empezar:** leé `AGENTS.md`. Tocá solo los archivos de la lista.

## Por qué

1. **Librerías que cambian solas.** El panel y el menú cargan los íconos (`lucide@latest`) y los gráficos (`chart.js` sin versión) pidiendo "la última que haya". Si sale una versión nueva que cambia algo, el panel se puede romper en producción sin que nadie haya tocado el código.
2. **Un archivo gigante.** `templates/admin.html` tiene unas 2.500 líneas, con casi todo el JavaScript en un solo `<script>`: pedidos, caja, stock, costos, mesas, equipo, todo junto. Encontrar algo cuesta, y dos agentes no pueden trabajar en el panel al mismo tiempo sin pisarse.

**Esta ficha no cambia lo que hace el panel.** Solo mueve el JavaScript a archivos y fija versiones.

## Archivos que podés tocar

- `templates/admin.html`, `templates/index.html`
- `static/` (carpeta nueva)
- `app/main.py`, **solo** para agregar el montaje de `/static` (punto 2)

## Qué hacer

### 1. Versiones fijas (hacelo primero, es lo más importante)

En los `<script src>` de `admin.html` y de `index.html`:

- `https://unpkg.com/lucide@latest` → `https://unpkg.com/lucide@0.468.0/dist/umd/lucide.min.js`
- `https://cdn.jsdelivr.net/npm/chart.js` → `https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js`
- `https://cdn.tailwindcss.com` → `https://cdn.tailwindcss.com/3.4.17`
- `qrcode@1.4.4` ya está fijo: dejalo.

Comentá en el HTML por qué van fijas. Si al abrir el panel falta algún ícono con esa versión de Lucide, anotalo en el Resultado (no subas a `@latest`).

### 2. Servir archivos estáticos (main.py)

Una sola línea, después de crear `app`, con su comentario:

```python
from fastapi.staticfiles import StaticFiles
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
```

`StaticFiles` viene con FastAPI: no hay que instalar nada.

### 3. El JavaScript del panel en archivos por pantalla

Mové el contenido del `<script>` grande de `admin.html` a:

| Archivo | Qué va |
|---|---|
| `static/comun.js` | `escapeHtml` (hoy está copiada en `admin.html` y en `index.html`; las dos páginas usan esta) |
| `static/admin/base.js` | sesión y login, `adminFetch`, `switchTab`, `loadCurrentViewData`, permisos de la T17 |
| `static/admin/pedidos.js` | pantalla de Pedidos y polling |
| `static/admin/mostrador.js` | carrito del mostrador y cobro QR (si hoy viven dentro de otra pestaña, van con esa) |
| `static/admin/productos.js` | catálogo, stock, costos y márgenes |
| `static/admin/caja.js`, `mesas.js`, `metricas.js`, `promos.js`, `opiniones.js`, `equipo.js` | cada pantalla |

Reglas:

- **Scripts comunes, no módulos** (`<script src="/static/admin/caja.js">`, sin `type="module"`). El HTML usa `onclick="switchTab('caja')"` y similares, que necesitan funciones globales; con módulos dejarían de andar.
- Cargá `comun.js` y `base.js` primero y el resto después, al final del `<body>`, en ese orden.
- Mové el código **tal cual**: no cambies nombres de funciones ni lógica. Si una función se usa en dos pantallas, va a `base.js`.
- En `index.html`, solo reemplazá su `escapeHtml` por `static/comun.js`. El resto de su script queda donde está.

## Cómo saber que está bien

No tenés terminal, así que **Claude lo prueba en la auditoría** abriendo cada pantalla del panel en un navegador. Lo que se va a revisar:

1. Ninguna URL de CDN dice `latest` ni le falta versión.
2. `admin.html` queda con el HTML y unas pocas líneas de `<script src=...>`.
3. Login, cada pestaña del menú, el cobro QR del mostrador, editar un producto, abrir y cerrar caja y crear una mesa andan igual que antes, sin errores en la consola.
4. El menú público (`/` y `/mesa/...`) se ve y funciona igual.

## Resultado

Hecha por Claude el 2/12/2026.

**Archivos:** `templates/admin.html`, `templates/index.html`, `app/main.py` (montaje de `/static`) y la carpeta nueva `static/` (`comun.js` y `admin/base.js`, `pedidos.js`, `mostrador.js`, `caja.js`, `productos.js`, `mesas.js`, `metricas.js`, `promos.js`, `opiniones.js`, `equipo.js`).

**Qué se hizo:**
- Versiones fijas: Tailwind `3.4.17`, Lucide `0.468.0` y Chart.js `4.4.7`. Ojo: la ficha decía `chart.umd.min.js`, pero ese archivo no existe en la 4.4.7; se usa `dist/chart.umd.js`, que ya viene minificado. Los 28 íconos que usan las dos páginas existen en Lucide 0.468.0.
- El `<script>` grande del panel (unas 1.900 líneas) se pasó a un archivo por pantalla, con un script que copia las líneas tal cual y controla que no se pierda ni se repita ninguna. Las variables globales van al archivo de la pantalla que las usa. `admin.html` quedó en 686 líneas: el HTML y los `<script src>`.
- `escapeHtml` quedó una sola vez, en `static/comun.js`, y la usan el panel y el menú.

**Cómo se probó:**
- `python -m unittest discover -s tests/unit -t .`: 56 pruebas OK.
- En Chromium, con la versión de antes y la de ahora lado a lado, Mercado Pago simulado y las librerías reales de esas versiones: login, las 9 pestañas, gráficos de métricas, editar y guardar un producto, abrir caja, venta en efectivo, cobro QR (modal, QR dibujado y "Pago aprobado"), cerrar caja, crear mesa, pedidos, menú público y página de mesa. Las dos versiones dan exactamente el mismo resultado y ningún error de JavaScript. Lo único distinto son las direcciones de las librerías.
- Tailwind no se pudo cargar desde el servidor de pruebas (bloquea esa dirección): conviene abrir el panel una vez en la compu antes de subir, para ver que los estilos se ven bien.
