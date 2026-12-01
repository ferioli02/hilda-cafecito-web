# T06: Los QR de las mesas apuntan a la dirección pública

**Asignada a:** Claude (subagente), porque Lucio no está y Claude no puede escribir en la terminal ni en VS Code
**Antes de empezar:** leé `AGENTS.md`. Hacela cuando Antigravity termine T01b, T05 y T04, porque se tocan archivos en común.

## Problema

`urlMesa()` en `admin.html` arma el link del QR con `window.location.origin`. Si el panel se abre en la compu (`http://127.0.0.1:8000`), el QR apunta a la compu, y desde el celular de un cliente eso no abre nada.

## Archivos que podés tocar

- `app/main.py`
- `templates/admin.html`
- `.env.example`

## Qué hacer

1. `.env.example`: agregá `APP_URL=`, con un comentario que diga que es la dirección pública de la app, sin barra al final (por ejemplo `https://hildacafecito.com`).
2. `main.py`: `GET /api/admin/config`, con `Depends(obtener_empleado_actual)`, que devuelve `{"app_url": <APP_URL sin barra final, o null si no está definida>}`. Leelo con `os.environ` (el `.env` ya lo carga `app/mp_qr.py` al importarse).
3. `admin.html`:
   - Al cargar la vista Mesas, pedí esa config una sola vez y guardala.
   - `urlMesa()` usa `app_url` si existe y, si no, `window.location.origin` (como ahora).
   - Si la dirección que se va a usar contiene `127.0.0.1`, `localhost` o empieza con `http://192.168.`, mostrá arriba de la grilla de mesas un aviso amarillo: "Estos QR apuntan a esta compu y no van a abrir desde el celular de un cliente. No los imprimas hasta configurar APP_URL con la dirección pública."

## Cómo saber que está bien

- Sin `APP_URL`, todo funciona como antes y aparece el aviso.
- Con `APP_URL=https://hildacafecito.com` en el `.env` (y reiniciando el servidor), los QR nuevos apuntan a `https://hildacafecito.com/mesa/...` y el aviso no aparece.
- No cambiaste nada fuera de los tres archivos de la lista.

## Resultado

**Archivos cambiados:** `app/main.py`, `templates/admin.html`, `.env.example`.

**Qué hice:**
- `.env.example`: agregué `APP_URL=` con un comentario que explica que es la dirección pública, sin barra final.
- `main.py`: nuevo `GET /api/admin/config` (con `Depends(obtener_empleado_actual)`) que devuelve `{"app_url": ...}` leyendo `APP_URL` con `os.environ`, sin la barra final, o `null` si está vacía.
- `admin.html`: `cargarConfigAdmin()` pide la config una sola vez al abrir Mesas; `urlMesa()` usa `app_url` o, si no hay, `window.location.origin`. Si la base contiene `127.0.0.1`, `localhost` o empieza con `http://192.168.`, se muestra el aviso amarillo sobre la grilla.

**Cómo lo probé:** con un script de Playwright contra uvicorn real (puerto 8741): sin `APP_URL` la config da `null`, sin token da 401 y aparece el aviso; con `APP_URL=https://hildacafecito.com/` la config devuelve la dirección sin barra, el aviso queda oculto y los QR/URL de la mesa apuntan a `https://hildacafecito.com/mesa/7?token=...`. Además `node --check` del JS, import de `app.main` y los harness `test_t02`, `test_qr_real`, `test_t04_t07` y `test_mesas` siguen en 0 fallos.
