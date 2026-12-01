# Despliegue de Hilda Cafecito en Railway

Esta guía resume cómo está armado actualmente el despliegue en producción y qué variables falta cargar en el panel de Railway para dejarlo firme.

## Cómo está armado el despliegue actual

- **Servicio y origen:** el servicio `hilda-cafecito-web` se despliega automáticamente desde la rama `main` de GitHub.
- **Constructor (Railpack):** Railway construye la app Python automáticamente con **Railpack** sin necesidad de `Dockerfile`, `Procfile`, `railway.json` ni `nixpacks.toml` — no hay que agregar archivos de arranque al repositorio para no pisar la configuración actual. Fuente oficial: [Railpack](https://docs.railway.com/reference/railpack) y [Python en Railpack](https://railpack.com/languages/python).
- **Comando de arranque y puerto:** el comando de arranque está configurado en **Settings → Start Command** del servicio en Railway y tiene que quedar así:
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"
  ```
  El servicio escucha en el puerto asignado por Railway (`8080`, inyectado en `$PORT`). Railpack ejecuta el comando de arranque dentro de un shell, por eso `$PORT` se expande automáticamente. Fuente oficial: [Start Command](https://docs.railway.com/guides/start-command).

  **¿Por qué `--proxy-headers --forwarded-allow-ips="*"`?** En Railway todo el tráfico llega a través de su proxy inverso, así que sin estas opciones FastAPI ve siempre la IP interna del proxy en vez de la IP real del cliente. Como `rate_limit.py` limita intentos por IP, sin esto todos los usuarios compartirían el mismo contador (por ejemplo, 5 intentos fallidos de cualquiera bloquearían el login del panel para todo el personal). Con `--proxy-headers` y `--forwarded-allow-ips="*"` uvicorn lee `X-Forwarded-For` y `X-Forwarded-Proto` enviados por el proxy.

  > **Advertencia de seguridad sobre `*`:** la documentación oficial de uvicorn ([Settings — HTTP](https://www.uvicorn.org/settings/#http)) aclara que `--forwarded-allow-ips="*"` confía en los headers `X-Forwarded-*` de cualquier origen. En Railway es seguro porque el contenedor solo recibe tráfico a través del proxy interno de Railway; **nunca** uses `*` si la app quedara expuesta directamente a internet sin un proxy confiable delante, porque cualquier cliente podría falsificar `X-Forwarded-For` y esquivar el límite de intentos.
- **Volumen persistente para SQLite:** hay un volumen montado en `/data` y `DATABASE_PATH` apunta ahí (por ejemplo `/data/hilda_cafecito.db`), de modo que la base SQLite sobrevive a los redespliegues. Los volúmenes se montan en tiempo de ejecución (no en build) y solo admiten una instancia activa por servicio. Fuente oficial: [Volumes (guía)](https://docs.railway.com/guides/volumes) y [Volumes (referencia)](https://docs.railway.com/reference/volumes).
- **Dominio:** `hildacafecito.com.ar` conectado a Railway a través de Cloudflare.
- **Logs:** la app envía sus logs de `logging` a `sys.stdout` para que Railway clasifique correctamente los mensajes `INFO` y deje resaltados solo los errores reales. Fuente oficial: [Logs en Railway](https://docs.railway.com/guides/logs).

## Variables a cargar en el panel de Railway

Se cargan en el servicio `hilda-cafecito-web` → pestaña **Variables** (y luego se aplica el redespliegue). Fuente oficial: [Variables (guía)](https://docs.railway.com/guides/variables) y [Variables (referencia)](https://docs.railway.com/reference/variables).

| Variable | Valor recomendado | Para qué sirve | Fuente oficial |
|---|---|---|---|
| `BACKUPS_DIR` | `/data/backups` | Guarda los backups automáticos de SQLite dentro del volumen persistente `/data` (antes quedaban en `/app/backups` y se perdían en cada despliegue). Si no se define, la app igualmente crea `backups` al lado de `DATABASE_PATH`. | [Volumes](https://docs.railway.com/guides/volumes) |
| `TZ` | `America/Argentina/Buenos_Aires` | Define la zona horaria del contenedor para que `localtime` en SQLite y el corte diario de la pantalla de Pedidos coincidan con la hora argentina. | [Variables](https://docs.railway.com/guides/variables) |
| `APP_URL` | `https://hildacafecito.com.ar` | Dirección pública de la app (sin barra final). Se usa en los QR de las mesas, en las URLs de retorno de Checkout Pro y para activar la alerta si el admin conserva la contraseña de desarrollo. | [Variables](https://docs.railway.com/guides/variables) |
| `ALLOWED_ORIGINS` | `https://hildacafecito.com.ar` | Restringe los orígenes permitidos por CORS al dominio público de producción. | [Variables](https://docs.railway.com/guides/variables) |
| `ADMIN_SEED_PASSWORD` | *(contraseña fuerte y única)* | Al arrancar, si el superadmin (`id = 1`) todavía tenía la contraseña de desarrollo, el sistema la reemplaza automáticamente por este valor. Si el superadmin ya tenía otra contraseña, no la sobrescribe. | [Variables](https://docs.railway.com/reference/variables) |

### Cuando se pase a producción con Mercado Pago

Una vez creadas la sucursal y la caja en la **cuenta real** de Mercado Pago (ver `tareas/ESTADO.md`) y registrado el webhook en el panel de Mercado Pago Developers, cargar también en **Variables** de Railway:

| Variable | Valor | Para qué sirve | Fuente oficial |
|---|---|---|---|
| `MP_ACCESS_TOKEN` | Token de **producción** de la app | Autentica los cobros QR (Orders API) y Checkout Pro contra Mercado Pago. | [Variables](https://docs.railway.com/guides/variables) |
| `MP_WEBHOOK_SECRET` | Clave secreta de Webhooks | Valida la firma HMAC-SHA256 (`x-signature`) de los avisos automáticos que llegan a `/api/webhooks/mercadopago`. | [Variables](https://docs.railway.com/guides/variables) |

> Nunca escribas contraseñas ni tokens en el repositorio ni en los logs: siempre van en la pestaña **Variables** de Railway (o en `.env` local, ignorado por git).

## Cómo confirmar en los logs que la contraseña se rotó

1. Cargá `ADMIN_SEED_PASSWORD` (con una contraseña fuerte) y `APP_URL=https://hildacafecito.com.ar` en **Variables** y redesplegá el servicio.
2. Abrí los logs del despliegue en Railway:
   - Desde el panel web: servicio `hilda-cafecito-web` → pestaña **Deployments** → clic en el último despliegue → **Deploy Logs** (o desde **Observability → Log Explorer**).
   - O desde la terminal con la CLI de Railway: `railway logs --deployment`.
   - Fuente oficial: [Logs en Railway](https://docs.railway.com/guides/logs).
3. Buscá las líneas de arranque de la app:
   - Si la rotación funcionó, vas a ver en nivel `INFO` (sin mostrar nunca la contraseña):
     ```text
     Seguridad: contraseña de desarrollo del superadmin rotada desde ADMIN_SEED_PASSWORD
     ```
   - Si la contraseña **no** se rotó y sigue siendo la de desarrollo con `APP_URL` en `https://`, vas a ver una advertencia visible:
     ```text
     ALERTA DE SEGURIDAD: el superadmin sigue usando la contraseña de desarrollo en HTTPS...
     ```
   - También podés confirmar que el backup se guardó en el volumen buscando:
     ```text
     Backup de la base creado: /data/backups/hilda_cafecito_...
     ```
4. Por último, probá iniciar sesión en `/gestion-hilda` con el usuario `admin` y la nueva contraseña.
