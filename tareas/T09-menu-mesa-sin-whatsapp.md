# T09: Menú de mesa sin WhatsApp

**Asignada a:** Claude (subagente), porque Lucio no está y Claude no puede escribir en la terminal ni en VS Code
**Antes de empezar:** leé `AGENTS.md`. Hacela después de la T08.

## Problema

Cuando el cliente entra desde el QR de una mesa, el pedido ya se guarda en el sistema y ahora va a aparecer en la pantalla de Pedidos del panel, pero igual se abre WhatsApp. En la mesa eso sobra.

## Archivo que podés tocar

- `templates/index.html` (solo este)

## Qué hacer

Todo esto aplica **solo cuando hay mesa** (`mesaActual` distinto de `null`). El take-away sin mesa queda exactamente como está, con WhatsApp.

1. El botón del carrito dice "Enviar pedido a la cocina" (sin el ícono ni el color de WhatsApp).
2. Después de que `POST /api/pedidos` responde bien: **no** abrir WhatsApp; vaciar el carrito, cerrar el modal del carrito y mostrar un modal de confirmación con el estilo de los demás: "¡Pedido #X recibido! Te lo llevamos a la Mesa N", el total, y el texto "Podés pagar en la caja. Muy pronto también desde acá con Mercado Pago."
3. Ocultar el cartel "Take-Away Express / Pedí 10 minutos antes y retirá sin fila", que en la mesa no tiene sentido.
4. Si el `POST` falla, mostrar el error como ahora y no vaciar el carrito.

## Cómo saber que está bien

- Desde `/mesa/<numero>?token=...` el pedido se envía sin abrir WhatsApp y aparece la confirmación.
- Desde `/` (sin mesa), todo sigue igual que antes, con WhatsApp.
- La consola del navegador no muestra errores.
- No cambiaste nada fuera de `templates/index.html`.

## Resultado

**Archivos cambiados:** `templates/index.html` (solo ese).

**Qué hice:**
- Le puse ids al cartel Take-Away, al botón de envío (con su ícono y su texto) y agregué un modal de confirmación con el mismo estilo que los demás.
- En `aplicarContextoMesa()` (que corre después de validar la mesa) el botón pasa a "Enviar pedido a la cocina", sin ícono ni verde de WhatsApp, y se oculta el cartel Take-Away.
- En `sendOrderWhatsApp()`, después del POST exitoso y si `mesaActual` no es null (se chequea al hacer clic), se vacía el carrito, se cierra el modal del carrito y se muestra "¡Pedido #X recibido!", la Mesa N, el total que devolvió el servidor y el texto del pago en caja; no se abre WhatsApp. Si el POST falla, queda el alert de siempre y el carrito intacto. Sin mesa el flujo no cambió.

**Cómo lo probé:** `node --check` de los bloques `<script>` y `test_t09.py` (Playwright contra uvicorn en el puerto 8742): mesa válida, take-away en `/` y token inválido. Los 22 chequeos pasan y no hay errores de página.
