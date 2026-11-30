# T06: Los QR de las mesas apuntan a la dirección pública

**Asignada a:** Copilot (modo agente en VS Code)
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

(Lo completa la IA al terminar.)
