# T09: Menú de mesa sin WhatsApp

**Asignada a:** Copilot (modo agente en VS Code)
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

(Lo completa la IA al terminar.)
