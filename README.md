# Hilda Cafecito

App web de la cafetería **Hilda Cafecito**. Los clientes ven el menú y piden desde el celular (para llevar o sentados en una mesa, escaneando un QR), y el personal atiende los pedidos, cobra y maneja el negocio desde un panel privado.

Está hecha con Python (FastAPI) y SQLite, sin frameworks en el frontend. Está publicada en [hildacafecito.com.ar](https://hildacafecito.com.ar), en Railway.

## Qué hace

**Para los clientes** (`/`)

- Menú con búsqueda, categorías, promociones activas, carrito y datos del café.
- Pedido take-away: se guarda en el sistema y arma un resumen para mandar por WhatsApp.
- Cuenta de cliente con historial de pedidos y cupón de bienvenida del 10%.
- Opiniones sobre el café.

**Mesas con QR** (`/mesa/{numero}?token=...`)

- Cada mesa tiene su QR impreso. Al escanearlo, el menú sabe en qué mesa está el cliente y el pedido llega directo a la pantalla de Pedidos.
- El QR lleva un token secreto de la mesa, que el servidor valida. Si un cartel se pierde, se regenera el QR desde el panel y el viejo deja de funcionar.
- Después de pedir, el cliente puede pagar desde su celular con **Mercado Pago (Checkout Pro)**.

**Panel del personal** (`/gestion-hilda`, con usuario y contraseña)

- **Pedidos en vivo:** la pantalla busca pedidos nuevos cada 5 segundos, con pitido y notificación del navegador. Los pedidos pasan por Recibido → En preparación → Listo → Entregado. Cancelar devuelve el stock.
- **Caja y mostrador:** abrir y cerrar caja, vender en el mostrador y cobrar en efectivo, Cuenta DNI, transferencia o **QR de Mercado Pago**.
- **Mesas:** crear mesas, activarlas o desactivarlas, regenerar su QR e imprimir los carteles en A4.
- Productos y stock, promociones, reseñas, clientes, equipo con permisos y métricas.

## Pagos con Mercado Pago

Hay dos formas de cobrar, según dónde esté el cliente:

| Dónde | Cómo paga | Qué usa |
|---|---|---|
| Mostrador | Escanea el QR fijo de la caja (o el que aparece en pantalla) | Orders API, `POST /v1/orders` con `"type": "qr"`, caja `HILDAMOSTRADOR` en modo `hybrid` |
| Mesa | Toca "Pagar con Mercado Pago" en su celular | Checkout Pro |

En la mesa no se usa QR porque el cliente ya está en el celular: no puede escanear un QR que está en su propia pantalla.

Algunas cosas que conviene saber:

- **El total lo calcula siempre el servidor**, con los precios de la base. Nunca se usa un monto que mande el navegador.
- La caja del mostrador admite **una sola order activa a la vez**. Antes de crear un cobro nuevo, el servidor revisa y cancela la anterior si quedó pendiente.
- Mercado Pago avisa los pagos por **webhook** en `POST /api/webhooks/mercadopago`. El servidor comprueba la firma (`x-signature`) con `MP_WEBHOOK_SECRET` antes de creerle. El webhook se registra en el panel de Mercado Pago Developers cuando la versión nueva esté publicada.
- Hoy todo usa la **cuenta de prueba**. Para cobrar de verdad hay que crear la sucursal y la caja otra vez en la cuenta real y cambiar el token.

## Cómo correrla en tu compu

Necesitás Python 3 instalado.

1. Copiá `.env.example` con el nombre `.env` y completá lo que vayas a usar (ver la tabla de abajo). Para probar el menú y el panel no hace falta completar nada.
2. Instalá las dependencias:

   ```bash
   python -m pip install -r requirements.txt
   ```

3. Desde la carpeta del proyecto, levantá el servidor:

   ```bash
   python -m uvicorn app.main:app --reload
   ```

   Se usa `python -m uvicorn` y no `uvicorn` a secas porque en algunas compus (como la de Lucio) `uvicorn` no queda en el PATH. `--reload` reinicia el servidor solo cada vez que guardás un archivo.

4. Abrí en el navegador:
   - Menú: <http://127.0.0.1:8000>
   - Panel: <http://127.0.0.1:8000/gestion-hilda> (usuario `admin`)

La primera vez que arranca, la app crea la base `hilda_cafecito.db` con sus tablas, carga productos de ejemplo y hace un backup. Después hace un backup automático cada 24 horas y guarda los últimos 14.

Para que los QR de las mesas abran desde un celular, el celular tiene que poder llegar al servidor: en tu compu solo funcionan en la misma red, así que para probarlos de verdad usá la versión publicada.

## Variables de entorno

Se cargan en `.env` cuando trabajás en tu compu, y en la pestaña **Variables** del servicio en Railway para producción. El archivo `.env` no se sube a git (está en `.gitignore`). **Nunca escribas tokens ni contraseñas en el código, en el README ni en ningún archivo que se suba.**

| Variable | Para qué sirve | ¿Es secreta? |
|---|---|---|
| `MP_ACCESS_TOKEN` | Token de Mercado Pago para crear cobros y consultar pagos | Sí |
| `MP_WEBHOOK_SECRET` | Clave para comprobar que un aviso viene de verdad de Mercado Pago | Sí |
| `ADMIN_SEED_PASSWORD` | Contraseña del usuario `admin`. Si el admin todavía tiene la de desarrollo, al arrancar la cambia por esta | Sí |
| `MP_POS_MOSTRADOR` | Caja de Mercado Pago del mostrador (`HILDAMOSTRADOR`) | No |
| `MP_POS_MESAS` | Caja reservada para mesas (`HILDAMESAS`), hoy sin uso | No |
| `APP_URL` | Dirección pública, sin barra al final. Se usa en los QR de las mesas y en la vuelta de Checkout Pro | No |
| `DATABASE_PATH` | Dónde está el archivo de la base. Si falta, usa `hilda_cafecito.db` en la carpeta del proyecto | No |
| `BACKUPS_DIR` | Carpeta de los backups. Si falta, usa `backups/` al lado de la base | No |
| `BACKUP_INTERVALO_HORAS` | Cada cuántas horas hacer backup (por defecto 24) | No |
| `TZ` | Zona horaria, `America/Argentina/Buenos_Aires`, para que los horarios y el corte del día den bien | No |
| `ALLOWED_ORIGINS` | Dominios que pueden llamar a la API (CORS), separados por coma | No |

## Publicarla en Railway

La app corre en Railway y **cada push a `main` se publica sola**. Por eso nada se sube sin revisar antes.

- **Build:** Railway detecta que es Python y la arma solo (Railpack). No hacen falta `Procfile`, `Dockerfile` ni `railway.json`, y es mejor no agregarlos para no pisar la configuración del panel.
- **Comando de arranque:** se configura en el panel de Railway (Settings → Start Command), no en el repo:

  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"
  ```

  Railway elige el puerto y lo pasa en `$PORT`. Las dos opciones del final hacen que la app vea la IP real de cada cliente y no la del proxy de Railway; sin eso, el límite de intentos (por ejemplo, del login) se comparte entre todos.
- **Volumen en `/data`:** el disco del contenedor se borra en cada deploy, y con él se perdería la base. Por eso hay un volumen montado en `/data` y las variables apuntan ahí:
  - `DATABASE_PATH=/data/hilda_cafecito.db`
  - `BACKUPS_DIR=/data/backups`
- **Dominio:** `hildacafecito.com.ar`, conectado a Railway a través de Cloudflare.
- **Logs:** la app escribe sus logs en la salida estándar, así se ven en Railway → Deployments → Deploy Logs.

El paso a paso completo, con cómo comprobar en los logs que la contraseña del admin se cambió, está en [docs/deploy-railway.md](docs/deploy-railway.md).

## Cómo está organizado

```text
.
├── app/
│   ├── main.py          # Endpoints de la API y páginas HTML
│   ├── crud.py          # Todas las consultas SQL
│   ├── database.py      # Conexión, tablas, migraciones y backups
│   ├── schemas.py       # Qué datos acepta cada endpoint (Pydantic)
│   ├── rate_limit.py    # Límite de intentos por IP
│   ├── mp_qr.py         # Cobro QR del mostrador (Orders API)
│   ├── mp_checkout.py   # Pago desde la mesa (Checkout Pro)
│   ├── mp_webhooks.py   # Avisos de Mercado Pago y su firma
│   └── seed.py          # Productos de ejemplo para la primera vez
├── templates/
│   ├── index.html       # Menú público (clientes y mesas)
│   └── admin.html       # Panel del personal
├── docs/                # Manual del panel, arquitectura y deploy
├── tareas/              # Fichas de trabajo (Txx-*.md) y ESTADO.md
├── tests/auditoria/     # Pruebas que se usaron para auditar cada ficha
├── .env.example         # Plantilla de variables, sin secretos
└── requirements.txt     # Dependencias de Python
```

## Decisiones del proyecto

- **SQL a mano, sin ORM.** Es a propósito: el proyecto también sirve para aprender SQL. Todas las consultas usan parámetros `?` y nunca se arma SQL pegando texto del usuario.
- **Sin frameworks en el frontend.** HTML y JavaScript, con Tailwind, Lucide, Chart.js y QRCode por CDN.
- **Pocas dependencias.** Para hablar con Mercado Pago no se usa su SDK: alcanza con la librería estándar de Python.
- **Lo que escribe un usuario** (nombres, notas, comentarios) se escapa antes de mostrarlo en el panel.

## Cómo se trabaja en el repo

El código lo escriben asistentes de IA siguiendo fichas de tarea:

1. Claude diseña cada cambio en una ficha `tareas/Txx-*.md`, que dice qué hacer y qué archivos se pueden tocar.
2. Antigravity o Copilot la implementan y anotan el resultado al final de la ficha.
3. Claude audita el trabajo.
4. Lucio hace el commit y el push.

Las reglas que siguen todos están en [AGENTS.md](AGENTS.md), y el estado actual del proyecto en [tareas/ESTADO.md](tareas/ESTADO.md).

## Más documentación

- [Manual del panel](docs/manual-del-panel.md): guía para el personal del café.
- [Arquitectura](docs/arquitectura.md): diagramas de los flujos y tablas de la base.
- [Deploy en Railway](docs/deploy-railway.md): variables, comando de arranque y cómo revisar los logs.
