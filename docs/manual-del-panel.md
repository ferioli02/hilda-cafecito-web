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

### Costos y precio sugerido

Debajo de la grilla de productos encontrás la sección desplegable **Costos y precio sugerido** (solo visible para quienes tienen permiso de precios). Sirve para controlar cuánto se gana con cada producto y detectar rápido cuando el precio quedó atrasado.

- **Qué es el margen:** es qué porcentaje del **precio final** es ganancia (después de restar el costo de los insumos). Por ejemplo, si un café cuesta $1.200 hacerlo y buscás un margen del 70%, el precio sugerido es $4.000 (`1.200 / 0,30`): de esos $4.000, el 70% ($2.800) queda para cubrir sueldos, alquiler y ganancia. El sistema redondea el precio sugerido hacia arriba al múltiplo de $100 para no quedar debajo del objetivo.
- **Herencia de márgenes (producto → categoría → general):** cada producto toma el primer margen definido en ese orden. Por ejemplo, un café sin margen propio hereda el de su categoría (`cafes`, 80%); si le cargás un margen propio de 65%, usa ese 65%; y si dejás vacía también la categoría `cafes`, hereda el margen general configurado arriba. Debajo del campo **Margen objetivo %** se indica si el valor viene `de la categoría` o es `general`.
- **Márgenes iniciales por categoría:** arriba de la tabla podés editar el margen general y el de cada categoría (cambiar un margen solo recalcula los precios sugeridos, nunca toca la carta hasta que toques **Aplicar**). Los valores iniciales sugeridos son:
  - **cafes (80%):** el insumo (café, leche, vaso) representa una parte chica del precio.
  - **frios (75%):** bebidas preparadas, que llevan un poco más de insumo que un café (hielo, jarabes, chocolate).
  - **dulce (68%):** pensado para pastelería hecha en Hilda.
  - **salado (62%):** comida, con más costo de insumos y mano de obra.
  - **Productos de reventa** (lo que se compra hecho y se vende igual, como un alfajor o una gaseosa): conviene cargarles un margen propio por producto, alrededor de **45%**.
- **Cómo cargar el costo y el precio de referencia:** desplegá la sección, escribí el costo por unidad en **Costo**, el **Margen objetivo %** si querés uno distinto al heredado, y opcionalmente un **Precio de referencia** (mirando lo que cobra la competencia). Al salir del campo se guarda automáticamente y se recalculan el margen real y el precio sugerido.
- **Qué significa el rojo y el aviso en ámbar:** cuando el **Margen real** aparece en rojo, el precio actual está rindiendo por debajo del margen objetivo de ese producto; en verde, lo cumple o supera. Si el precio sugerido queda más de 15% por encima del **Precio de referencia**, aparece un aviso en ámbar: en ese caso tenés tres caminos posibles — bajar el costo (otro proveedor u otra receta), aceptar un margen menor para ese producto, o diferenciarlo (presentación, tamaño) para justificar el precio.
- **Aplicar precio sugerido:** el botón **Aplicar** pide confirmación y cambia el precio del producto en la carta al instante, tanto en el panel como en el menú público.

### Importar la carta desde un CSV

Para cargar productos nuevos o actualizar precios en bloque desde un archivo CSV (por ejemplo, `datos/carta-bistrosoft.csv`), ejecutá el script desde la raíz del proyecto. Conviene correr primero el modo prueba para revisar el resumen sin escribir en la base, y después aplicar los cambios:

```bash
python -m app.importar_carta datos/carta-bistrosoft.csv            # prueba: muestra qué haría, no escribe nada
python -m app.importar_carta datos/carta-bistrosoft.csv --aplicar  # hace backup y escribe en la base
```

Si algún producto del CSV ya existe en la app (mismo `id`), solo se actualiza su precio: el nombre, la descripción, la foto y los demás campos quedan intactos. En Railway, los mismos comandos se corren dentro del servicio con `railway ssh` (allí `DATABASE_PATH` ya apunta al volumen `/data`).

## Promociones

En **Promos del Día / Mes**, elegí **Nueva Promoción** para cargar título, descripción y etiqueta. Desde la tarjeta podés activarla o pausarla. Solo las promociones activas se muestran en el menú público.

## Opiniones

En **Reseñas de Clientes** podés leer las opiniones recibidas, destacar una y responder como Hilda Cafecito. Las opiniones destacadas se distinguen en el menú público.

## Equipo y clientes

- En **Equipo & Empleados**, creá accesos para el personal y configurá los permisos que muestra el panel. El acceso principal no se puede eliminar desde la lista.
- En **Clientes & Difusión de WhatsApp**, consultá los datos de las cuentas registradas. El botón **Copiar Teléfonos** copia los números disponibles al portapapeles para uso en WhatsApp Business.

