# T02: Cobro con QR de Mercado Pago (pantalla del mostrador)

**Asignada a:** Copilot (modo agente en VS Code)
**Depende de:** T01 terminada y revisada por Claude.
**Antes de empezar:** leé `AGENTS.md`.

## Objetivo

En la vista Mostrador del panel, poder elegir "Mercado Pago QR" como medio de pago: se registra la venta, se pide el cobro al backend y aparece una ventana que espera el pago.

## Archivo que podés tocar

- `templates/admin.html` (solo este)

## Qué hacer

1. En el `<select id="mostradorMedioPago">`, agregá la opción `Mercado Pago QR` (con ese mismo value).
2. En `confirmarVentaMostrador()`: si el medio es `Mercado Pago QR`, después de registrar el pedido (como ya hace hoy) llamá a `POST /api/pedidos/{pedido_id}/cobro-qr` usando `adminFetch` (manda el token del panel) y abrí la ventana de cobro. Con los otros medios, todo sigue exactamente igual.
3. Ventana de cobro: un modal nuevo, con el mismo estilo de los modales que ya existen.
   - Texto grande: "Cobrando $X: el cliente escanea el QR del mostrador con la app de Mercado Pago".
   - Si la respuesta trae `qr_data`, dibujalo en un `<canvas>` con `QRCode.toCanvas` (la librería ya está cargada en el `<head>`), como alternativa al QR impreso.
   - Cada 3 segundos, `GET /api/pedidos/{id}/cobro-qr`:
     - `processed`: mensaje verde "Pago aprobado", cerrar a los 2 segundos, vaciar el carrito y refrescar caja y productos (lo mismo que se hace hoy después de vender).
     - `canceled` o `expired`: mensaje rojo "No se cobró. El pedido #X quedó registrado sin pagar: cobralo con otro medio." y un botón "Cerrar".
   - Botón "Cancelar cobro": `POST /api/pedidos/{id}/cobro-qr/cancelar` y cerrar.
   - Al cerrar la ventana, por el motivo que sea, frená la consulta con `clearInterval` para que no quede corriendo de fondo.
4. Si el backend responde 503 (Mercado Pago no configurado) o 502, mostrá el `detail` en un `alert` y no abras la ventana.

## Cómo saber que está bien

- La consola del navegador no muestra errores al abrir el panel ni al cobrar.
- Vender en Efectivo funciona igual que antes.
- No cambiaste nada fuera de `templates/admin.html`.

## Resultado

Archivos cambiados:
- `templates/admin.html`
- `tareas/T02-cobro-qr-mostrador-ui.md`

Qué hice:
- Agregué la opción "Mercado Pago QR" al medio de pago del mostrador.
- Implementé el flujo posterior a registrar la venta: inicio el cobro con `adminFetch`, muestro el QR en un modal y consulto el estado cada 3 segundos.
- Mostré los estados aprobado, cancelado/vencido y agregué cancelación y limpieza de intervalos; 503/502 muestran el `detail` sin abrir el modal.
- Validé que los cambios quedaron solo en los archivos indicados y probé la carga de la ruta `/gestion-hilda`.

### Correcciones

- Al detectar `processed`, `finalizarVentaMostrador()` se ejecuta inmediatamente y el `setTimeout` de 2 segundos solo cierra el modal.
- La X superior cancela la order y cierra mientras el cobro sigue pendiente; al estar en un estado final cierra normalmente.
- Si `QRCode.toCanvas` falla, se oculta el canvas y el modal permanece abierto.
- Se simplificó el manejo de errores de inicio del cobro QR.
