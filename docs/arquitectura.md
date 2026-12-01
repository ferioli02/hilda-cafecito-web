# Arquitectura de Hilda Cafecito

## Componentes

```mermaid
flowchart LR
    Cliente[Navegador del cliente<br/>menú y pedidos]
    Panel[Navegador del personal<br/>panel privado]
    API[FastAPI<br/>rutas HTML y API]
    DB[(SQLite<br/>hilda_cafecito.db)]
    MP[Mercado Pago<br/>Orders API QR y Checkout Pro]

    Cliente -->|HTML del menú y API pública| API
    Panel -->|HTML del panel y API con sesión| API
    API <-->|sqlite3 y SQL parametrizado| DB
    API <-->|orders QR, preferencias y verificación de pagos| MP
    MP -->|webhooks firmados x-signature| API
    Cliente -->|pago desde el celular| MP
```

FastAPI sirve `templates/index.html` para `/` y `/mesa/{numero}`, y `templates/admin.html` para `/gestion-hilda`. El JavaScript del navegador se comunica con la API. El backend usa SQLite directamente mediante `sqlite3`; no hay ORM. El navegador del panel solicita endpoints administrativos con un token de sesión.

## Secuencia: pedido desde una mesa

El QR contiene el número y un token único de la mesa. El pedido se guarda antes de cualquier pago y va directo a la cocina; en la confirmación el cliente puede pagar desde su celular con Checkout Pro o pagar luego en la caja.

```mermaid
sequenceDiagram
    actor Cliente
    participant Menu as Navegador del cliente
    participant API as FastAPI
    participant DB as SQLite
    participant Panel as Panel de Pedidos

    Cliente->>Menu: Escanea /mesa/{numero}?token=...
    Menu->>API: GET /mesa/{numero}
    API-->>Menu: Página del menú
    Menu->>API: GET /api/mesas/validar?numero&token
    API->>DB: Busca número, token y mesa activa
    DB-->>API: Mesa válida
    API-->>Menu: id y número de mesa
    Cliente->>Menu: Envía carrito y notas
    Menu->>API: POST /api/pedidos (mesa_id)
    API->>DB: Revalida productos, precios, stock y mesa
    API->>DB: Guarda pedido e ítems; descuenta stock controlado
    API-->>Menu: pedido_id y total calculado
    Panel->>API: Consulta pedidos cada 5 segundos
    API->>DB: Lee pedidos del día e ítems
    API-->>Panel: Pedido nuevo para la comandera
    Menu-->>Cliente: Confirmación del pedido
```

## Secuencia: cobro QR en el mostrador

Este flujo usa Mercado Pago Orders API en modo `hybrid`. Se registra el pedido en el sistema antes de iniciar el cobro. La caja híbrida admite una sola order activa: el backend revisa las pendientes antes de crear otra.

```mermaid
sequenceDiagram
    actor Personal
    actor Cliente
    participant Panel as Panel de Mostrador
    participant API as FastAPI
    participant DB as SQLite
    participant MP as Mercado Pago Orders API

    Personal->>Panel: Arma carrito y elige Mercado Pago QR
    Panel->>API: POST /api/pedidos
    API->>DB: Recalcula precios y total, guarda pedido e ítems
    API-->>Panel: pedido_id y total
    Panel->>API: POST /api/pedidos/{id}/cobro-qr (Bearer)
    API->>DB: Lee pedido, ítems y orders pendientes
    API->>MP: Consulta/cancela orders anteriores si corresponde
    API->>MP: Crea order QR híbrida con total e ítems guardados
    MP-->>API: order_id, estado y qr_data
    API->>DB: Guarda order_id y estado
    API-->>Panel: Datos de cobro
    Panel-->>Cliente: Muestra instrucciones y QR en pantalla
    Cliente->>MP: Escanea QR fijo del mostrador o el QR de respaldo
    Panel->>API: GET /api/pedidos/{id}/cobro-qr cada 3 segundos
    API->>MP: Consulta estado de la order
    MP-->>API: Estado actualizado
    API->>DB: Guarda estado de Mercado Pago
    API-->>Panel: Estado del pago
```

La aplicación también permite consultar el QR fijo de la caja para mostrarlo y abrir sus plantillas. El QR de pantalla es una alternativa para el cliente, no reemplaza el cartel fijo.

## Secuencia: pago desde la mesa (Checkout Pro) y webhooks

Después de confirmar el pedido en la mesa, el cliente puede tocar **Pagar con Mercado Pago** desde su celular. Además, el backend cuenta con el receptor `POST /api/webhooks/mercadopago` para recibir avisos automáticos de Mercado Pago (tanto de cobros QR como de Checkout Pro); el webhook se registra en el panel de Mercado Pago una vez publicada esta versión.

```mermaid
sequenceDiagram
    actor Cliente
    participant Menu as Navegador del cliente
    participant API as FastAPI
    participant DB as SQLite
    participant MP as Mercado Pago Checkout Pro

    Cliente->>Menu: Envía pedido desde la mesa
    Menu->>API: POST /api/pedidos (mesa_id)
    API->>DB: Guarda pedido pendiente
    API-->>Menu: Confirma pedido (#id y total)
    Cliente->>Menu: Toca "Pagar con Mercado Pago"
    Menu->>API: POST /api/pedidos/{id}/checkout-pro (numero, token)
    API->>DB: Valida mesa, pertenencia del pedido, ítems y total
    API->>MP: POST /checkout/preferences
    MP-->>API: init_point
    API-->>Menu: init_point
    Menu->>MP: Redirige al cliente a Checkout Pro
    Cliente->>MP: Completa el pago
    MP-->>Menu: Regresa a /mesa/{numero}?token=...&pedido=...&payment_id=...
    Menu->>API: POST /api/pedidos/{id}/verificar-pago
    API->>MP: GET /v1/payments/{payment_id}
    MP-->>API: Estado, referencia y monto real
    API->>DB: Guarda mp_payment_id y mp_estado = 'processed' si coincide
    API-->>Menu: Resultado del pago (limpia parámetros con history.replaceState)
```

## Base de datos

La base se crea y migra desde `app/database.py`. Columnas principales:

| Tabla | Columnas principales |
|---|---|
| `empleados` | `id`, `nombre`, `usuario`, `password_hash`, `rol`, `permiso_stock`, `permiso_precios`, `permiso_metricas`, `permiso_resenas`, `created_at` |
| `productos` | `id`, `nombre`, `categoria`, `precio`, `badge`, `descripcion`, `imagen_url`, `disponible`, `controla_stock`, `stock_actual`, `stock_minimo`, `created_at` |
| `usuarios` | `id`, `nombre`, `email`, `password_hash`, `telefono`, `cupon_bienvenida`, `cupon_usado`, `created_at` |
| `pedidos` | `id`, `usuario_id`, `cliente_nombre`, `tiempo_retiro`, `medio_pago`, `total`, `notas`, `estado`, `fecha`, `fecha_confirmado`, `fecha_entregado`, `mesa_id`, `cierre_id`, `cupon_aplicado`, `mp_order_id`, `mp_estado`, `mp_payment_id` |
| `pedido_items` | `id`, `pedido_id`, `producto_id`, `nombre_item`, `cantidad`, `precio_unitario` |
| `opiniones` | `id`, `usuario_id`, `cliente_nombre`, `calificacion`, `comentario`, `respuesta_oficial`, `respondido_por`, `fecha_respuesta`, `aprobada`, `destacada`, `fecha` |
| `promociones` | `id`, `titulo`, `descripcion`, `descuento_texto`, `activa`, `fecha` |
| `sesiones` | `token`, `empleado_id`, `rol`, `creado_en` |
| `cierres_caja` | `id`, `fecha_apertura`, `fecha_cierre`, `estado`, empleados de apertura/cierre, totales, `por_medio_pago`, `notas` |
| `mesas` | `id`, `numero`, `token`, `activa`, `created_at` |

## Decisiones de seguridad

- **Precios y totales:** al registrar pedidos, el backend vuelve a consultar precios y disponibilidad en SQLite, valida el stock y calcula el total y el cupón. Para iniciar un cobro QR o una preferencia de Checkout Pro usa el total y los ítems guardados, no valores confiados al navegador.
- **Acceso al panel:** los endpoints administrativos requieren un token Bearer asociado a una sesión válida. El cliente no recibe acceso a esos endpoints por el hecho de conocer la dirección del panel.
- **Identidad de mesa:** cada mesa tiene un token aleatorio. El endpoint de validación y los de Checkout Pro exigen que coincidan número y token, que la mesa siga activa y que el pedido pertenezca a esa mesa. Desactivar o regenerar el QR invalida la validación correspondiente.
- **SQL:** las consultas que reciben valores usan parámetros `?`; los identificadores dinámicos de columnas se limitan a listas permitidas.
- **Mercado Pago y protección de pagos:** los tokens y secretos se cargan desde variables de entorno o `.env`, nunca se devuelven en respuestas ni se imprimen en logs. Nunca se confía en parámetros de retorno de la URL ni en el body de un webhook: siempre se consulta la API de Mercado Pago y se validan estado, referencia y monto. Un pedido ya confirmado (`processed`) no puede sobrescribirse con estados tardíos (salvo `refunded`) ni cancelarse desde el panel sin devolución previa.
- **Webhooks con firma:** `POST /api/webhooks/mercadopago` verifica la firma HMAC-SHA256 del header `x-signature` con `hmac.compare_digest` y rechaza avisos con más de 10 minutos de diferencia respecto a la hora actual antes de procesar nada. El webhook se registra en Mercado Pago una vez publicada esta versión.
- **Abuso de endpoints públicos:** login, creación de pedidos, registro de clientes, reseñas, validación de mesa, Checkout Pro y webhooks tienen límites de intentos en memoria por dirección IP. En Railway se habilita `--proxy-headers --forwarded-allow-ips="*"` en uvicorn para identificar la IP real detrás del proxy (ver `docs/deploy-railway.md`).
- **Texto del cliente:** el menú y el panel escapan nombres, notas y comentarios con `escapeHtml()` antes de insertarlos en HTML.

