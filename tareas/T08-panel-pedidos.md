# T08: Pantalla de pedidos con aviso cuando llega uno nuevo

**Asignada a:** Copilot (modo agente en VS Code)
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
   - Abajo, una lista plegable "Entregados y cancelados de hoy".
5. **Seguridad:** `cliente_nombre`, `notas` y `nombre_item` los escribe el cliente, así que pasan por `escapeHtml()` antes de ir a `innerHTML`.

## Cómo saber que está bien

- La consola del navegador no muestra errores.
- Al hacer un pedido desde el menú en otra pestaña, a los pocos segundos aparece en Recibidos, con pitido y notificación (si se activaron).
- No cambiaste nada fuera de `templates/admin.html`.

## Resultado

(Lo completa la IA al terminar.)
