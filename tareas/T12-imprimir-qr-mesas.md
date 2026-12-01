# T12: Imprimir los QR de todas las mesas

**Asignada a:** Copilot (modo agente en VS Code)
**Antes de empezar:** leé `AGENTS.md`. Antigravity está trabajando al mismo tiempo en el backend y en `index.html`: no los toques.

## Objetivo

Poder imprimir de una vez los carteles con el QR de cada mesa, para pegarlos en las mesas del café.

## Archivo que podés tocar

- `templates/admin.html` (solo este)

## Qué hacer

1. En la vista Mesas, un botón **"Imprimir QR de las mesas"**.
2. Al tocarlo:
   - pedí las mesas como ya hace la vista (con `adminFetch`) y quedate solo con las **activas**;
   - armá cada link con `urlMesa()`, que ya respeta `APP_URL`;
   - si el link apunta a la compu (la misma condición del aviso amarillo de la T06), mostrá un `confirm`: "Estos QR todavía apuntan a esta compu y no van a abrir desde el celular de un cliente. ¿Imprimir igual para probar?".
3. Abrí una ventana nueva (`window.open`) con una página para imprimir:
   - fondo blanco, dos carteles por fila en hoja A4;
   - cada cartel con "Hilda Cafecito", **"Mesa N"** bien grande, el QR como imagen (`QRCode.toDataURL`, que ya está cargada en el panel) y el texto "Escaneá para ver el menú y pedir";
   - usá `@media print` para que cada cartel no se corte entre dos hojas;
   - el número de mesa pasa por `escapeHtml()`.
4. Cuando terminen de cargar las imágenes, llamá a `print()` en esa ventana.

**No ejecutes comandos en la terminal:** solo editá el archivo. Las pruebas las hace Claude.

## Cómo saber que está bien

- Con dos mesas activas y una desactivada, salen dos carteles.
- No cambiaste nada fuera de `templates/admin.html`.

## Resultado

Archivos cambiados:
- `templates/admin.html`
- `tareas/T12-imprimir-qr-mesas.md`

Qué hice:
- Agregué el botón para imprimir QR desde la vista Mesas y limité los carteles a las mesas activas, generando cada QR desde `urlMesa()`.
- Si la URL base es local, pido confirmación antes de imprimir; la ventana emergente se abre durante el clic para evitar el bloqueo del navegador.
- Preparé una página A4 con dos carteles por fila, números de mesa escapados y `print()` al terminar de cargar las imágenes.
- No ejecuté comandos ni hice pruebas de terminal, tal como se indicó; la ficha deja las pruebas a cargo de Claude.
