# Manual del panel de administración

Esta guía es para el personal de Hilda Cafecito. Abrí en el navegador la dirección del servidor seguida de `/gestion-hilda`. Ingresá con las credenciales que te entregó la persona responsable y cerrá la sesión al terminar si otras personas usan ese equipo.

## Abrir y cerrar la caja

1. Entrá en **Caja & Venta Mostrador**.
2. Si no hay una caja abierta, elegí **Abrir Caja**. El panel muestra el estado y los totales del turno.
3. Al finalizar el turno, elegí **Cerrar Caja** y confirmá. El panel guarda un resumen del turno con cantidad de pedidos, ingresos y totales por medio de pago.

No cierres la caja mientras todavía se estén registrando ventas del turno.

## Registrar una venta de mostrador

1. En **Caja & Venta Mostrador**, buscá los productos y agregalos al carrito. Ajustá las cantidades antes de confirmar.
2. Revisá el total y elegí el medio de pago: Efectivo, Cuenta DNI, Mercado Pago / Transferencia o Mercado Pago QR.
3. Elegí **Confirmar Venta**. La venta queda registrada como un pedido y el panel actualiza la caja y los productos.

### Cobrar con Mercado Pago QR

Al elegir **Mercado Pago QR**, el sistema registra primero el pedido y después inicia el cobro. La ventana queda abierta mientras se consulta el estado del pago.

- El cliente puede escanear el QR fijo impreso del mostrador. Si no lo tiene a mano, puede usar el QR que aparece en la pantalla.
- Si el pago se aprueba, aparece **Pago aprobado** y la venta se completa en el panel.
- Si el cobro se cancela o vence, el pedido permanece registrado sin pagar. Cobralo con otro medio.
- **Cancelar cobro** o la X mientras el cobro está pendiente cancela la order e intenta cerrar la ventana.
- Si Mercado Pago no está configurado o devuelve un error, el panel muestra el detalle y no abre la ventana del cobro.

Para ver o descargar el QR fijo y sus plantillas, usá **QR fijo para imprimir** en la misma sección. Ese QR es el del punto de venta configurado para el mostrador.

## Atender pedidos

Abrí **Pedidos**. La pantalla consulta nuevos pedidos automáticamente cada cinco segundos, incluso cuando estás en otra pestaña del panel. Para habilitar el pitido y las notificaciones del navegador, tocá **Activar avisos** y aceptá el permiso si el navegador lo solicita.

Los pedidos se agrupan por etapa:

1. En **Recibidos**, revisá mesa o retiro, artículos, notas, medio de pago y total. Elegí **Preparar** para empezar o **Cancelar** si no se puede atender.
2. En **En preparación**, elegí **Listo** cuando termine la preparación. También se puede cancelar esta etapa.
3. En **Listos**, elegí **Entregado** al entregar el pedido.
4. **Entregados y cancelados de hoy** aparece en una lista plegable al pie.

Los pedidos de mesa muestran el número de mesa; los take-away indican el tiempo de retiro. Si figura **Pagado**, el pago con Mercado Pago fue aprobado (ya sea desde el mostrador con QR o desde la mesa con Checkout Pro). Un pedido ya pagado **no se puede cancelar desde el panel** ni devuelve stock automáticamente: primero hay que gestionar la devolución en Mercado Pago.

## Administrar mesas y sus QR

1. Entrá en **Mesas (QR)** y escribí el número o nombre de la mesa para crearla.
2. Cada tarjeta muestra el QR y el enlace correspondiente. Activá o desactivá una mesa según necesites.
3. **Imprimir QR de las mesas** prepara carteles A4 de las mesas activas, dos por fila. Si la dirección es local, el panel advierte que esos enlaces no abrirán desde el celular de un cliente; confirmá solo si estás imprimiendo para probar.
4. Si se pierde o se daña el cartel de una mesa, elegí **Regenerar QR**. Esto invalida el QR anterior: reemplazá el papel viejo por el nuevo.

Para que los QR funcionen desde los celulares, configurá `APP_URL` con la dirección pública de la aplicación, sin barra final. No imprimas para uso en el café mientras aparece el aviso de dirección local.

### Cómo paga el cliente desde la mesa

1. El cliente escanea el QR de su mesa, arma el pedido y lo envía a la cocina.
2. En la ventana de confirmación del pedido aparece el botón **Pagar con Mercado Pago**. Al tocarlo, se abre Mercado Pago en su celular (Checkout Pro) con el total real del pedido.
3. Cuando completa el pago y vuelve al menú, el sistema verifica la operación contra Mercado Pago y el pedido pasa a mostrarse como **Pagado** en la pantalla de **Pedidos**.
4. Si el cliente prefiere no pagar en ese momento, puede cerrar el aviso y pagar en la caja cuando quiera: el pedido llega a la cocina de todas formas.

*(Nota: cuando esta versión esté publicada, también se registrará el webhook de Mercado Pago para que el panel reciba las confirmaciones de pago de manera automática aunque el cliente cierre el navegador.)*

## Productos y stock

En **Catálogo & Stock (ABM)**:

- **Nuevo Producto** permite cargar nombre, categoría, precio, descripción, etiqueta e imagen. La imagen debe ser de hasta 2 MB.
- Usá el control de disponibilidad para pausar un producto agotado o volver a ofrecerlo.
- Si un producto tiene control de stock real activado, el panel muestra la cantidad y permite sumar o restar unidades. El aviso de stock bajo aparece cuando la cantidad llega al mínimo configurado.
- En ventas, el sistema descuenta el stock de los productos que lo controlan. Al cancelar un pedido, devuelve esas unidades.
- Los botones de edición y eliminación permiten mantener actualizado el catálogo. Revisá el producto antes de eliminarlo.

## Promociones

En **Promos del Día / Mes**, elegí **Nueva Promoción** para cargar título, descripción y etiqueta. Desde la tarjeta podés activarla o pausarla. Solo las promociones activas se muestran en el menú público.

## Opiniones

En **Reseñas de Clientes** podés leer las opiniones recibidas, destacar una y responder como Hilda Cafecito. Las opiniones destacadas se distinguen en el menú público.

## Equipo y clientes

- En **Equipo & Empleados**, creá accesos para el personal y configurá los permisos que muestra el panel. El acceso principal no se puede eliminar desde la lista.
- En **Clientes & Difusión de WhatsApp**, consultá los datos de las cuentas registradas. El botón **Copiar Teléfonos** copia los números disponibles al portapapeles para uso en WhatsApp Business.

