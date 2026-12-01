# T04: QR fijo del mostrador para imprimir

**Asignada a:** Antigravity (Gemini)
**Antes de empezar:** leé `AGENTS.md`. Hacela después de la T05.

## Objetivo

Que no haya que girar la notebook para cobrar. La caja `HILDAMOSTRADOR` ya tiene un QR fijo (estático) propio: como cobramos en modo `hybrid`, cuando el cliente escanea ese QR impreso le aparece el monto de la venta que se está cobrando. Falta poder ver y descargar ese QR desde el panel para imprimirlo.

## Archivos que podés tocar

- `app/mp_qr.py`
- `app/main.py`
- `templates/admin.html`

## Qué hacer

1. `mp_qr.obtener_qr_caja(external_pos_id)`: `GET /v2/pos?external_id=<id>` (solo lectura). Según el ejemplo de la documentación, la lista viene en `data`; si no viene ahí, probá `results`. Del elemento cuyo `external_id` coincida, devolvé `qr_response` con `image`, `template_document` y `template_image`. Si no lo encontrás, `MercadoPagoError(404, ...)`.
2. `main.py`: `GET /api/mp/qr-mostrador`, con `Depends(obtener_empleado_actual)`, que usa la caja `MP_POS_MOSTRADOR`. Mismo manejo de errores 503 y 502 que los endpoints de cobro.
3. `admin.html`, en la vista Mostrador: un botón "QR fijo para imprimir" que llama a ese endpoint con `adminFetch` y abre una ventana con la imagen (`image`) y dos enlaces que abren en pestaña nueva: "Plantilla para imprimir (PDF)" (`template_document`) y "Imagen de la plantilla" (`template_image`).
4. En la ventana de cobro de la T02, cambiá el texto a: "Cobrando $X: el cliente escanea el QR impreso del mostrador. Si no lo tiene a mano, también puede escanear este:". El QR de la pantalla queda como respaldo.
5. Podés probar el endpoint con una llamada real de solo lectura usando las credenciales de prueba del `.env`.

## Cómo saber que está bien

- `python -c "import app.main"` corre sin errores y la consola del navegador no muestra errores.
- No cambiaste nada fuera de los tres archivos de la lista.

## Resultado

Archivos cambiados:
- `app/mp_qr.py`
- `app/main.py`
- `templates/admin.html`

Qué hice:
- Añadí la consulta de solo lectura del QR fijo de la caja y el endpoint autenticado para el mostrador.
- Agregué en la vista Mostrador un botón y una ventana con el QR, el PDF y la imagen de plantilla; los enlaces se aceptan solo con HTTPS.
- Actualicé el texto del cobro para indicar que el QR en pantalla es una alternativa al QR impreso.
- Probé `python -c "import app.main"` y casos simulados de extracción por `data`/`results` y de caja ausente; no hice una llamada real a Mercado Pago.
