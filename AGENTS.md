# Reglas del proyecto: Hilda Cafecito

Este archivo lo leen todas las IAs que trabajan en el repo (Antigravity/Gemini, Copilot y Claude Code). Leelo entero antes de tocar nada.

## Cómo trabajamos

- Claude (desde la app de Claude) diseña y revisa. Las tareas están en `tareas/Txx-*.md`.
- Antes de empezar, mirá el campo **"Asignada a"** de la ficha. Si no sos vos, no la hagas: avisale a Lucio que esa ficha es para otra IA.
- Hacé **solo** lo que pide la ficha de la tarea. No toques archivos que la ficha no nombra: si creés que hace falta, anotalo en el Resultado en vez de hacerlo.
- Al terminar, completá la sección `## Resultado` al final de la ficha con: archivos que cambiaste, qué hiciste (3 a 5 líneas) y cómo lo probaste.
- No hagas commits ni push. Git lo maneja Lucio.
- Todo lo que hace una IA lo audita Claude antes del commit. Si la auditoría pide correcciones, se hacen en el mismo chat y se anotan en el Resultado, en un apartado `### Correcciones`.

## El proyecto

App web de una cafetería: menú público con pedidos (take-away y por QR de mesa), panel de administración (stock, caja, mostrador, mesas, métricas) y, en construcción, cobros con QR de Mercado Pago.

- Backend: Python + FastAPI. Base SQLite con `sqlite3` puro, sin ORM (a propósito: es un proyecto para aprender SQL).
- Frontend: HTML y JavaScript sin frameworks, Tailwind por CDN, íconos Lucide.
- Para levantarlo: `python -m uvicorn app.main:app --reload` desde la raíz del repo (en la compu de Lucio, `uvicorn` solo no está en el PATH).

| Archivo | Qué tiene |
|---|---|
| `app/database.py` | Conexión, creación de tablas y migraciones (`migrar_columnas_faltantes`) |
| `app/crud.py` | Todas las consultas SQL |
| `app/main.py` | Endpoints de la API y rutas HTML |
| `app/schemas.py` | Modelos Pydantic de entrada |
| `app/rate_limit.py` | Límite de intentos por IP (`limitar(...)`) |
| `templates/index.html` | Menú público (clientes) |
| `templates/admin.html` | Panel de administración |

## Reglas que no se negocian

1. **Precios, totales y montos se calculan siempre en el servidor.** Nunca confíes en un número que manda el navegador.
2. **SQL siempre con parámetros `?`.** Nunca armes SQL con f-strings ni concatenando datos del usuario. Si un UPDATE tiene columnas dinámicas, usá una lista permitida (como `COLUMNAS_PRODUCTOS_EDITABLES`).
3. **Cambios en la base:** las columnas nuevas se agregan en `crear_tablas()` y en `migrar_columnas_faltantes()`. Nada que borre datos ni tablas.
4. **Endpoints del panel** llevan `Depends(obtener_empleado_actual)`. Los públicos que se puedan abusar llevan `limitar(...)`.
5. **Texto escrito por un usuario** (nombres, comentarios) pasa por `escapeHtml()` antes de ir a `innerHTML`.
6. **Secretos nunca en el código.** Claves y tokens van en `.env` (no se sube a git) y se leen con `os.environ`. Nunca imprimas un token en logs, errores ni respuestas.
7. **Dependencias nuevas: evitalas.** Preferí la librería estándar de Python. Si una hace falta, anotalo en el Resultado. Nunca fijes una versión exacta de un paquete con partes compiladas: el Python de Lucio es muy nuevo y a veces no hay versión precompilada.
8. **Idioma:** funciones, comentarios y textos de la interfaz en español, con el mismo estilo del código existente.
9. **Comentarios que expliquen el porqué**, no el qué. Lucio está aprendiendo y lee el código.

## Mercado Pago

- Se usa **Orders API**: `POST https://api.mercadopago.com/v1/orders` con `"type": "qr"`. Nunca uses los endpoints viejos `/instore/...`.
- Credenciales de **prueba** en `.env` (ver `.env.example`): `MP_ACCESS_TOKEN`.
- Sucursal creada: `store_id 90675112` (external_id `HILDA-001`).
- Mostrador: caja `HILDAMOSTRADOR`, modo `hybrid` (ya implementado en `app/mp_qr.py`). Los external_id de las cajas solo aceptan letras y números, sin guiones.
- Mesas: el cliente paga desde su celular con **Checkout Pro** (botón "Pagar con Mercado Pago"), no con QR: un QR en la misma pantalla del celular no se puede escanear. La caja `HILDAMESAS` existe pero no se usa por ahora.
- Una caja en modo `hybrid` admite una sola order activa a la vez.
