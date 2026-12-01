# T08: Pantalla de pedidos con aviso cuando llega uno nuevo

**Asignada a:** Claude (subagente), porque Lucio no está y Claude no puede escribir en la terminal ni en VS Code
**Antes de empezar:** leé `AGENTS.md`. Necesita la T07 terminada y auditada.

## Objetivo

Que en el panel se vean los pedidos que van llegando (de mesas y de take-away), con un aviso de sonido y una notificación cuando entra uno nuevo, y que se pueda marcar en qué estado está cada uno. Es la base de la futura comandera.

## Archivo que podés tocar

- `templates/admin.html` (solo este)

## Qué hacer

1. **Pestaña nueva "Pedidos"**, primera en la barra lateral (ícono Lucide `bell`), con un número que muestre cuántos pedidos hay en `pendiente`. Agregala a `switchTab`, a los títulos y a `loadCurrentViewData`, igual que las otras pestañas.
2. **Consulta cada 5 segundos** a `GET /api/admin/pedidos` con `adminFetch`, desde que se inicia sesión y aunque se esté en otra pestaña (así el aviso llega igual). Solo un intervalo a la vez.
3. **Aviso de pedido nuevo:** si `ultimo_id` es mayor que el último visto, sonar un pitido corto (generado con Web Audio, sin archivos externos) y mostrar una notificación del navegador ("Nuevo pedido · Mesa 7" o "Nuevo pedido · Take-away: Juan") si hay permiso. En la primera carga no se avisa nada: solo se guarda el último id.
   - Botón "Activar avisos" que pide permiso con `Notification.requestPermission()`. Ese mismo clic sirve para habilitar el sonido, porque los navegadores no dejan sonar audio sin un clic previo. Si el permiso ya está dado, el botón cambia a "Avisos activados".
4. **Vista:** tres columnas, "Recibidos" (`pendiente`), "En preparación" y "Listos". Cada tarjeta muestra:
   - `#id` y hora;
   - "Mesa N" bien grande, o "Take-away · retira {tiempo_retiro}";
   - los items (`cantidad x nombre`), las notas y el total;
   - el medio de pago y, si `mp_estado` es `processed`, la marca "Pagado".
   - Botones según el estado: "Preparar", "Listo", "Entregado" y "Cancelar" (con `confirm`), que llaman a `PATCH /api/admin/pedidos/{id}/estado` y refrescan la vista.
   - Si el pedido está pagado con Mercado Pago (`mp_estado` es `processed`), el `confirm` de cancelar avisa: "Este pedido ya está pagado con Mercado Pago. Cancelarlo devuelve el stock pero NO devuelve la plata: eso se hace desde Mercado Pago."
   - Abajo, una lista plegable "Entregados y cancelados de hoy".
5. **Seguridad:** `cliente_nombre`, `notas` y `nombre_item` los escribe el cliente, así que pasan por `escapeHtml()` antes de ir a `innerHTML`.

## Cómo saber que está bien

- La consola del navegador no muestra errores.
- Al hacer un pedido desde el menú en otra pestaña, a los pocos segundos aparece en Recibidos, con pitido y notificación (si se activaron).
- No cambiaste nada fuera de `templates/admin.html`.

## Resultado

**Archivo cambiado:** `templates/admin.html` (solo ese).

**Qué hice:**
- Pestaña "Pedidos" (ícono `bell`) primera en la barra lateral, con badge de pedidos `pendiente`; agregada a `switchTab`, a los títulos y a `loadCurrentViewData`. La pestaña inicial sigue siendo Dashboard.
- Un único `setInterval` de 5 s que arranca desde `checkAdminSession()` cuando hay token (con guarda para no duplicarlo) y se detiene en la rama sin sesión (logout/401). La primera carga solo guarda `ultimo_id`; no se encima una consulta con otra.
- Aviso: pitido de dos tonos con Web Audio (AudioContext creado de forma perezosa, se reanuda con el clic en "Activar avisos" o con el primer clic en el panel) y `Notification` protegida con `'Notification' in window` y permiso concedido. El botón pasa a "Avisos activados" si ya hay permiso.
- Tres columnas (Recibidos, En preparación, Listos) con tarjetas (#id y hora, Mesa N grande o Take-away con retiro, items, notas, total, medio de pago, marca "Pagado" si `mp_estado` es `processed`), botones Preparar/Listo/Entregado/Cancelar (con `confirm`, y el aviso de Mercado Pago si está pagado) y lista plegable de entregados y cancelados. Todo texto de cliente pasa por `escapeHtml()`.

**Cómo lo probé:** Playwright contra uvicorn real (puerto 8741): el polling hace unos 2 requests en 11 s aunque se llame `checkAdminSession()` varias veces, la notificación sale al entrar un pedido nuevo (con `Notification` simulado), la tarjeta aparece en Recibidos con el badge, una nota con `<img onerror>` queda escapada, Preparar y Cancelar mueven la tarjeta, el logout frena el polling y no hay errores de página. También `node --check` y los harness anteriores en 0 fallos.

**Notas para la auditoría:** la hora se interpreta como UTC (así guarda `CURRENT_TIMESTAMP` SQLite) y se muestra en hora local del navegador. No se pudo probar el sonido real en un navegador sin interfaz; solo que no tire errores.
