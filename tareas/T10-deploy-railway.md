# T10: Dejar firme el despliegue en Railway

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`. Hacela después de la T03.

## Situación

Lucio ya tiene la app corriendo en Railway, con el dominio conectado a través de Cloudflare. Claude lo revisó con el conector de Railway:

- El servicio `hilda-cafecito-web` se despliega solo desde `main` en GitHub, con el constructor Railpack y en el puerto 8080.
- El comando de arranque está configurado en el panel de Railway, no en el repo: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Hay un **volumen montado en `/data`**, y `DATABASE_PATH` está cargada. Los logs confirman que la base sobrevive a los despliegues.
- **Problema 1:** los backups se guardan en `/app/backups`, que está dentro del contenedor y se borra en cada despliegue.
- **Problema 2:** no está cargada `ADMIN_SEED_PASSWORD`, así que el admin de producción tiene la contraseña de desarrollo (`hilda-local-2026`), y no hay forma de cambiarla.
- **Problema 3:** como Python escribe los logs en stderr, Railway marca todos los `INFO` como errores, y así se pierden los errores de verdad.

## Archivos que podés tocar

- `app/database.py`
- `app/main.py`, solo para los puntos 3 y 6
- `.env.example`
- `docs/deploy-railway.md` (nuevo)

## Qué hacer

1. **Leé la documentación oficial de Railway** (docs.railway.com) sobre volúmenes, variables de entorno y cómo arranca una app Python. Citá las URLs en el Resultado. No inventes configuraciones. **No agregues** archivos de arranque (`Procfile`, `railway.json`, `nixpacks.toml`): la app ya arranca bien y no hay que romperlo.
2. **Backups en el volumen.** Que vayan a `BACKUPS_DIR` si está definida y, si no, a una carpeta `backups` al lado de la base (la carpeta de `DATABASE_PATH`). En la compu de Lucio, sin variables nuevas, todo tiene que quedar igual que ahora.
3. **Rotar la contraseña de desarrollo.** En `rotar_password_admin_si_es_default` (en `database.py`), además del caso que ya existe: si `ADMIN_SEED_PASSWORD` está definida, es distinta de `hilda-local-2026` y la contraseña actual del superadmin (id 1) sigue siendo `hilda-local-2026` (comprobalo con `verificar_password`), cambiala por `ADMIN_SEED_PASSWORD`. Así, cargando esa variable en Railway y redesplegando, se cambia sola. En el log, nunca la contraseña. Además, si `APP_URL` empieza con `https://` y la contraseña sigue siendo la de desarrollo, que al arrancar se registre una advertencia bien visible.
4. **`.env.example`:** agregá, cada una con un comentario de una línea, `BACKUPS_DIR`, `TZ=America/Argentina/Buenos_Aires`, `ALLOWED_ORIGINS` y `ADMIN_SEED_PASSWORD` (aclarando que en producción tiene que ser una contraseña fuerte).
5. **`docs/deploy-railway.md`:** cómo está armado el despliegue (lo de "Situación") y qué variables faltan cargar en el panel de Railway: `BACKUPS_DIR=/data/backups`, `TZ`, `APP_URL=https://hildacafecito.com.ar`, `ADMIN_SEED_PASSWORD` y, cuando se pase a producción con Mercado Pago, `MP_ACCESS_TOKEN` y `MP_WEBHOOK_SECRET`. Cada punto con la fuente oficial al lado, y cómo ver los logs para confirmar que la contraseña se rotó (sin mostrarla).
6. **Logs a stdout:** configurá `logging.basicConfig` para que escriba en `sys.stdout`, así Railway deja de marcar los `INFO` como errores.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores y la app arranca igual que antes en la compu.
- Probá la rotación con una base temporal: con la contraseña de desarrollo y `ADMIN_SEED_PASSWORD=otra` se rota; con cualquier otra contraseña, no se toca.
- No cambiaste nada fuera de los archivos de la lista.

## Resultado

### Archivos cambiados
- `app/database.py`
- `app/main.py`
- `.env.example`
- `docs/deploy-railway.md` (nuevo)
- *(Nota: la ficha `T10-deploy-railway.md` estaba en `../Claude outputs/` y se copió a `tareas/T10-deploy-railway.md` para completar este Resultado dentro del repo.)*

### Qué se hizo
- En `app/database.py` se agregó `obtener_carpeta_backups()` para usar `BACKUPS_DIR` si está definida y, si no, la subcarpeta `backups` al lado de `DATABASE_PATH` (en local sigue siendo `hilda-app/backups`; en Railway queda en `/data/backups`).
- Se amplió `rotar_password_admin_si_es_default` (manteniendo el caso legacy SHA-256) para rotar automáticamente la contraseña de desarrollo del superadmin (`id = 1`) cuando `ADMIN_SEED_PASSWORD` está definida con otro valor, sin registrar nunca la contraseña en los logs, y se agregó `superadmin_usa_password_desarrollo()`.
- En `app/main.py` se configuró `logging.basicConfig(..., stream=sys.stdout)` para que Railway deje de marcar los `INFO` como errores, y en `startup()` se registra una advertencia visible si `APP_URL` empieza con `https://` y el superadmin conserva la contraseña de desarrollo.
- Se actualizaron `.env.example` con `BACKUPS_DIR`, `TZ=America/Argentina/Buenos_Aires`, `ALLOWED_ORIGINS` y `ADMIN_SEED_PASSWORD`, y se creó `docs/deploy-railway.md` sin agregar archivos de arranque (`Procfile`, `railway.json`, `nixpacks.toml`).

### Fuentes oficiales consultadas
- Volúmenes: https://docs.railway.com/guides/volumes y https://docs.railway.com/reference/volumes
- Variables de entorno: https://docs.railway.com/guides/variables y https://docs.railway.com/reference/variables
- Railpack / Python / Start Command: https://docs.railway.com/reference/railpack, https://railpack.com/languages/python y https://docs.railway.com/guides/start-command
- Logs: https://docs.railway.com/guides/logs

### Cómo se probó
- `python -c "import app.main"` corrió sin errores y se verificó en subproceso que los `INFO` salen por `stdout` y no por `stderr`.
- Con base y directorios temporales: se comprobó el fallback local (`hilda-app/backups`), el fallback junto a `DATABASE_PATH` (`/data/backups`), el uso de `BACKUPS_DIR`, la rotación de `hilda-local-2026` hacia `ADMIN_SEED_PASSWORD` sin exponer la clave en logs, que una contraseña ya cambiada no se pisa, que el caso legacy SHA-256 sigue funcionando y que `startup()` emite la advertencia visible con `APP_URL=https://...` si sigue la clave de desarrollo.

### Pendiente para Lucio
- Cargar en el panel de Railway (**Variables**) `BACKUPS_DIR=/data/backups`, `TZ=America/Argentina/Buenos_Aires`, `APP_URL=https://hildacafecito.com.ar`, `ALLOWED_ORIGINS=https://hildacafecito.com.ar` y una contraseña fuerte en `ADMIN_SEED_PASSWORD`, luego redesplegar y revisar los logs según `docs/deploy-railway.md`.
