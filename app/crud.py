import os
import secrets
import json
from app.database import (
    get_db, conexion, hash_pass, verificar_password, es_hash_sha256_sin_salt,
    MARGENES_CATEGORIA_INICIALES,
)
from app.schemas import (
    EmpleadoCreateSchema, EmpleadoPermisosUpdate, ProductoCreate, ProductoUpdate,
    PedidoCreateSchema, UsuarioRegistro, OpinionCreateSchema, OpinionRespuestaSchema, PromoCreateSchema
)

# Columnas reales de cada tabla que se pueden actualizar dinámicamente. Hoy las
# claves de actualizar_producto/actualizar_permisos_empleado siempre vienen de
# un modelo Pydantic (no son texto libre del cliente), así que no hay forma de
# inyectar SQL por acá en la práctica. Igual nunca armamos la consulta SQL solo
# confiando en eso: si el día de mañana se agrega un campo al schema que no es
# una columna real de la tabla, esto corta en vez de ejecutar algo inesperado.
COLUMNAS_PRODUCTOS_EDITABLES = {
    "nombre", "categoria", "precio", "badge", "descripcion", "imagen_url", "disponible",
    "controla_stock", "stock_actual", "stock_minimo",
}
COLUMNAS_PERMISOS_EMPLEADO = {"permiso_stock", "permiso_precios", "permiso_metricas", "permiso_resenas"}
TRANSICIONES_ESTADO_PEDIDO = {
    "pendiente": {"en_preparacion", "cancelado"},
    "en_preparacion": {"listo", "cancelado"},
    "listo": {"entregado"},
    "entregado": set(),
    "cancelado": set(),
}

# --- AUTENTICACIÓN DE EMPLEADOS & ROLES ---
def autenticar_empleado(usuario: str, password: str):
    with conexion() as conn:
        fila = conn.execute("""
            SELECT id, nombre, usuario, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas, password_hash
            FROM empleados WHERE usuario = ?
        """, (usuario,)).fetchone()
        if not fila or not verificar_password(password, fila["password_hash"]):
            return None
        # Migración silenciosa: si todavía tenía el hash viejo sin salt, lo
        # actualizamos a bcrypt ahora que sabemos que la contraseña es correcta.
        if es_hash_sha256_sin_salt(fila["password_hash"]):
            conn.execute("UPDATE empleados SET password_hash = ? WHERE id = ?", (hash_pass(password), fila["id"]))
        resultado = dict(fila)
        resultado.pop("password_hash")
    return resultado

def crear_sesion(empleado_id: int, rol: str) -> str:
    with conexion() as conn:
        token = secrets.token_hex(32)
        conn.execute(
            "INSERT INTO sesiones (token, empleado_id, rol) VALUES (?, ?, ?)",
            (token, empleado_id, rol)
        )
    return token

def obtener_empleado_por_token(token: str):
    with conexion() as conn:
        fila = conn.execute("""
            SELECT e.id, e.nombre, e.usuario, e.rol, e.permiso_stock, e.permiso_precios, e.permiso_metricas, e.permiso_resenas
            FROM sesiones s
            JOIN empleados e ON e.id = s.empleado_id
            WHERE s.token = ?
        """, (token,)).fetchone()
    return dict(fila) if fila else None

def eliminar_sesion(token: str):
    with conexion() as conn:
        conn.execute("DELETE FROM sesiones WHERE token = ?", (token,))
    return {"status": "ok"}

def crear_empleado(emp: EmpleadoCreateSchema):
    with conexion() as conn:
        cursor = conn.cursor()
        existe = conn.execute("SELECT id FROM empleados WHERE usuario = ?", (emp.usuario,)).fetchone()
        if existe:
            return None
        pwd_hash = hash_pass(emp.password)
        cursor.execute("""
            INSERT INTO empleados (nombre, usuario, password_hash, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (emp.nombre, emp.usuario, pwd_hash, emp.rol, emp.permiso_stock, emp.permiso_precios, emp.permiso_metricas, emp.permiso_resenas))
        emp_id = cursor.lastrowid
    return {"id": emp_id, "nombre": emp.nombre, "usuario": emp.usuario, "rol": emp.rol}

def listar_empleados():
    with conexion() as conn:
        filas = conn.execute("""
            SELECT id, nombre, usuario, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas, created_at
            FROM empleados ORDER BY id ASC
        """).fetchall()
    return [dict(f) for f in filas]

def actualizar_permisos_empleado(empleado_id: int, permisos: EmpleadoPermisosUpdate):
    with conexion() as conn:
        campos, valores = [], []
        for k, v in permisos.dict(exclude_unset=True).items():
            if v is None:
                continue
            if k not in COLUMNAS_PERMISOS_EMPLEADO:
                raise ValueError(f"Campo no permitido: {k}")
            campos.append(f"{k} = ?")
            valores.append(v)
        if not campos:
            return None
        valores.append(empleado_id)
        conn.execute(f"UPDATE empleados SET {', '.join(campos)} WHERE id = ?", tuple(valores))
        fila = conn.execute("""
            SELECT id, nombre, usuario, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas
            FROM empleados WHERE id = ?
        """, (empleado_id,)).fetchone()
    return dict(fila) if fila else None

def eliminar_empleado(empleado_id: int):
    with conexion() as conn:
        if empleado_id == 1:
            return False
        conn.execute("DELETE FROM empleados WHERE id = ?", (empleado_id,))
    return True

# --- PRODUCTOS (DISPONIBLES Y MÁS VENDIDOS ARRIBA, AGOTADOS AL FINAL) ---
def listar_productos(solo_disponibles: bool = False):
    with conexion() as conn:
        query = """
            SELECT 
                p.*, 
                COALESCE(SUM(pi.cantidad), 0) as total_ventas
            FROM productos p
            LEFT JOIN pedido_items pi ON p.id = pi.producto_id
        """
        if solo_disponibles:
            query += " WHERE p.disponible = 1"
        query += " GROUP BY p.id ORDER BY p.disponible DESC, total_ventas DESC, p.categoria, p.nombre ASC;"
    
        filas = conn.execute(query).fetchall()
    return [dict(f) for f in filas]

def obtener_producto_por_id(producto_id: str):
    with conexion() as conn:
        fila = conn.execute("SELECT * FROM productos WHERE id = ?", (producto_id,)).fetchone()
    return dict(fila) if fila else None

def crear_producto(p: ProductoCreate):
    with conexion() as conn:
        conn.execute("""
            INSERT INTO productos (id, nombre, categoria, precio, badge, descripcion, imagen_url, disponible,
                                    controla_stock, stock_actual, stock_minimo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (p.id, p.nombre, p.categoria, p.precio, p.badge, p.descripcion, p.imagen_url, p.disponible,
              p.controla_stock, p.stock_actual, p.stock_minimo))
    return obtener_producto_por_id(p.id)

def actualizar_producto(producto_id: str, p: ProductoUpdate):
    with conexion() as conn:
        campos, valores = [], []
        for k, v in p.dict(exclude_unset=True).items():
            if k not in COLUMNAS_PRODUCTOS_EDITABLES:
                raise ValueError(f"Campo no permitido: {k}")
            campos.append(f"{k} = ?")
            valores.append(v)
        if campos:
            valores.append(producto_id)
            conn.execute(f"UPDATE productos SET {', '.join(campos)} WHERE id = ?", tuple(valores))
    return obtener_producto_por_id(producto_id)

def eliminar_producto(producto_id: str):
    with conexion() as conn:
        conn.execute("DELETE FROM productos WHERE id = ?", (producto_id,))
    return {"status": "eliminado", "id": producto_id}

def actualizar_stock_producto(producto_id: str, nuevo_estado: int):
    with conexion() as conn:
        conn.execute("UPDATE productos SET disponible = ? WHERE id = ?;", (nuevo_estado, producto_id))
    return {"id": producto_id, "disponible": nuevo_estado}

def ajustar_stock_actual(producto_id: str, cantidad: int, modo: str):
    """modo 'sumar': suma (o resta, con cantidad negativa) al stock existente —
    para reponer mercadería. modo 'fijar': establece el valor exacto — para un
    conteo físico. Si el stock queda en 0, el producto se marca agotado
    (disponible=0); si queda arriba de 0, se reactiva (disponible=1) — así
    alcanza con reponer stock para que vuelva a aparecer en el menú."""
    with conexion() as conn:
        prod = conn.execute("SELECT stock_actual FROM productos WHERE id = ?", (producto_id,)).fetchone()
        if not prod:
            return None
        nuevo_stock = (prod["stock_actual"] + cantidad) if modo == "sumar" else cantidad
        nuevo_stock = max(0, nuevo_stock)
        disponible_nuevo = 1 if nuevo_stock > 0 else 0
        conn.execute(
            "UPDATE productos SET stock_actual = ?, disponible = ? WHERE id = ?",
            (nuevo_stock, disponible_nuevo, producto_id)
        )
    return obtener_producto_por_id(producto_id)

def listar_stock_bajo():
    with conexion() as conn:
        filas = conn.execute("""
            SELECT id, nombre, categoria, stock_actual, stock_minimo
            FROM productos
            WHERE controla_stock = 1 AND stock_actual <= stock_minimo
            ORDER BY stock_actual ASC
        """).fetchall()
    return [dict(f) for f in filas]

# --- USUARIOS & HISTORIAL ---
def registrar_usuario(u: UsuarioRegistro):
    with conexion() as conn:
        cursor = conn.cursor()
        existe = conn.execute("SELECT id FROM usuarios WHERE email = ?", (u.email,)).fetchone()
        if existe:
            return None
        pwd_hash = hash_pass(u.password)
        cursor.execute("""
            INSERT INTO usuarios (nombre, email, password_hash, telefono, cupon_bienvenida)
            VALUES (?, ?, ?, ?, 'HILDA-BIENVENIDA-10')
        """, (u.nombre, u.email, pwd_hash, u.telefono))
        user_id = cursor.lastrowid
    return {
        "id": user_id,
        "nombre": u.nombre,
        "email": u.email,
        "telefono": u.telefono,
        "cupon_bienvenida": "HILDA-BIENVENIDA-10",
        "cupon_usado": 0
    }

def login_usuario(email: str, password: str):
    with conexion() as conn:
        fila = conn.execute(
            "SELECT id, nombre, email, telefono, cupon_bienvenida, cupon_usado, password_hash FROM usuarios WHERE email = ?",
            (email,)
        ).fetchone()
        if not fila or not verificar_password(password, fila["password_hash"]):
            return None
        if es_hash_sha256_sin_salt(fila["password_hash"]):
            conn.execute("UPDATE usuarios SET password_hash = ? WHERE id = ?", (hash_pass(password), fila["id"]))
        resultado = dict(fila)
        resultado.pop("password_hash")
    return resultado

def listar_usuarios():
    with conexion() as conn:
        filas = conn.execute("SELECT id, nombre, email, telefono, cupon_bienvenida, created_at FROM usuarios ORDER BY id DESC").fetchall()
    return [dict(f) for f in filas]

def obtener_pedidos_usuario(usuario_id: int):
    with conexion() as conn:
        pedidos = conn.execute("""
            SELECT id, cliente_nombre, tiempo_retiro, medio_pago, total, notas, fecha
            FROM pedidos WHERE usuario_id = ? ORDER BY id DESC LIMIT 10
        """, (usuario_id,)).fetchall()
    
        resultado = []
        for ped in pedidos:
            p_dict = dict(ped)
            items = conn.execute("SELECT nombre_item, cantidad, precio_unitario FROM pedido_items WHERE pedido_id = ?", (ped["id"],)).fetchall()
            p_dict["items"] = [dict(it) for it in items]
            resultado.append(p_dict)
    return resultado

# --- PEDIDOS (VALIDACIÓN ESTRICTA DE STOCK Y PRECIO) ---
def registrar_comanda(pedido: PedidoCreateSchema):
    with conexion() as conn:
        # Reservamos la escritura ANTES de leer el stock. Si queda una sola
        # medialuna y llegan dos pedidos en el mismo segundo (uno de la mesa y
        # otro del mostrador), sin esto los dos leerían "queda 1", los dos
        # pasarían el chequeo y se confirmarían dos pedidos para una medialuna.
        # Con BEGIN IMMEDIATE el segundo pedido espera a que termine el primero
        # (hasta 5 segundos, el timeout de sqlite3) y recién ahí lee el stock,
        # que ya está en 0. Por eso cada error de abajo hace rollback(): libera
        # la reserva enseguida para el pedido que está esperando.
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.cursor()

        # Nunca confiamos en el nombre/precio que manda el cliente: los volvemos
        # a buscar en la base para cada item. Así, si alguien manipula el pedido
        # desde el navegador (DevTools, Postman, etc.) para pagar menos o pedir
        # un producto agotado, el total real que se guarda sigue siendo el correcto.
        #
        # Antes de validar el stock, agrupamos las cantidades por producto: el
        # carrito (mostrador e index) ya junta un mismo producto en un solo ítem,
        # pero el endpoint es público, así que un pedido armado a mano (Postman,
        # DevTools) podría mandar el mismo producto_id repetido en varios ítems
        # para esquivar el chequeo de stock si cada uno se validara por separado.
        cantidad_total_por_producto = {}
        for item in pedido.items:
            cantidad_total_por_producto[item.producto_id] = (
                cantidad_total_por_producto.get(item.producto_id, 0) + item.cantidad
            )

        productos_info = {}
        for producto_id, cantidad_total in cantidad_total_por_producto.items():
            prod = conn.execute(
                "SELECT nombre, precio, disponible, controla_stock, stock_actual FROM productos WHERE id = ?",
                (producto_id,)
            ).fetchone()
            if not prod:
                conn.rollback()
                return {"status": "error", "message": f"El producto '{producto_id}' no existe."}
            if prod["disponible"] == 0:
                conn.rollback()
                return {"status": "error", "message": f"El producto '{prod['nombre']}' se encuentra agotado."}
            if prod["controla_stock"] and prod["stock_actual"] < cantidad_total:
                conn.rollback()
                return {"status": "error", "message": f"No hay stock suficiente de '{prod['nombre']}' (quedan {prod['stock_actual']})."}
            productos_info[producto_id] = prod

        items_validados = []
        subtotal_real = 0
        for item in pedido.items:
            prod = productos_info[item.producto_id]
            subtotal_real += prod["precio"] * item.cantidad
            items_validados.append({
                "producto_id": item.producto_id,
                "nombre_item": prod["nombre"],
                "cantidad": item.cantidad,
                "precio_unitario": prod["precio"],
                "controla_stock": prod["controla_stock"],
            })

        if pedido.aplica_cupon:
            if not pedido.usuario_id:
                conn.rollback()
                return {"status": "error", "message": "Necesitás iniciar sesión para usar tu cupón de bienvenida."}
            usuario = conn.execute("SELECT cupon_usado FROM usuarios WHERE id = ?", (pedido.usuario_id,)).fetchone()
            if not usuario:
                conn.rollback()
                return {"status": "error", "message": "No encontramos tu cuenta para aplicar el cupón."}
            if usuario["cupon_usado"]:
                conn.rollback()
                return {"status": "error", "message": "Ya usaste tu cupón de bienvenida."}

        # 10% de descuento del cupón de bienvenida, calculado acá (no en el navegador).
        total_real = round(subtotal_real * 0.9) if pedido.aplica_cupon else subtotal_real

        # Si vino un mesa_id, lo volvemos a validar acá (igual que el precio): que
        # exista y siga activa. El cliente ya pasó por /api/mesas/validar antes de
        # poder pedir, pero nunca confiamos en un id suelto que manda el navegador.
        mesa_id_real = None
        if pedido.mesa_id is not None:
            mesa = conn.execute(
                "SELECT id FROM mesas WHERE id = ? AND activa = 1", (pedido.mesa_id,)
            ).fetchone()
            if not mesa:
                conn.rollback()
                return {"status": "error", "message": "La mesa indicada no existe o ya no está activa."}
            mesa_id_real = mesa["id"]

        # Si hay una caja abierta, el pedido queda atado a ella (para el cierre de
        # caja). Si no hay ninguna abierta (ej. pedido online fuera de horario),
        # el pedido igual se registra, solo que sin cierre_id asignado.
        caja_abierta = conn.execute(
            "SELECT id FROM cierres_caja WHERE estado = 'abierto' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        cierre_id = caja_abierta["id"] if caja_abierta else None

        cursor.execute("""
            INSERT INTO pedidos (usuario_id, cliente_nombre, tiempo_retiro, medio_pago, total, notas, cierre_id, mesa_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """, (pedido.usuario_id, pedido.cliente_nombre, pedido.tiempo_retiro, pedido.medio_pago, total_real, pedido.notas, cierre_id, mesa_id_real))
        pedido_id = cursor.lastrowid

        for item in items_validados:
            cursor.execute("""
                INSERT INTO pedido_items (pedido_id, producto_id, nombre_item, cantidad, precio_unitario)
                VALUES (?, ?, ?, ?, ?);
            """, (pedido_id, item["producto_id"], item["nombre_item"], item["cantidad"], item["precio_unitario"]))
            if item["controla_stock"]:
                cursor.execute(
                    "UPDATE productos SET stock_actual = MAX(0, stock_actual - ?) WHERE id = ?",
                    (item["cantidad"], item["producto_id"])
                )
                quedan = conn.execute(
                    "SELECT stock_actual FROM productos WHERE id = ?", (item["producto_id"],)
                ).fetchone()["stock_actual"]
                if quedan <= 0:
                    cursor.execute("UPDATE productos SET disponible = 0 WHERE id = ?", (item["producto_id"],))

        if pedido.aplica_cupon:
            cursor.execute("UPDATE usuarios SET cupon_usado = 1 WHERE id = ?", (pedido.usuario_id,))

    return {"status": "ok", "pedido_id": pedido_id, "total": total_real}

# --- COBROS QR (MERCADO PAGO) ---
def obtener_pedido_para_cobro(pedido_id: int):
    with conexion() as conn:
        fila = conn.execute(
            "SELECT id, total, estado, mesa_id, mp_order_id, mp_estado, mp_payment_id FROM pedidos WHERE id = ?",
            (pedido_id,)
        ).fetchone()
    return dict(fila) if fila else None

def obtener_pedido_por_mp_order_id(order_id: str):
    with conexion() as conn:
        fila = conn.execute(
            "SELECT id, total, estado, mesa_id, mp_order_id, mp_estado, mp_payment_id FROM pedidos WHERE mp_order_id = ?",
            (order_id,)
        ).fetchone()
    return dict(fila) if fila else None

def obtener_items_pedido(pedido_id: int):
    with conexion() as conn:
        filas = conn.execute(
            """
            SELECT producto_id, nombre_item, cantidad, precio_unitario
            FROM pedido_items
            WHERE pedido_id = ?
            """,
            (pedido_id,)
        ).fetchall()
    return [dict(fila) for fila in filas]

def listar_pedidos_con_cobro_pendiente():
    with conexion() as conn:
        filas = conn.execute(
            "SELECT id, mp_order_id FROM pedidos WHERE mp_estado = 'created'"
        ).fetchall()
    return [dict(fila) for fila in filas]

def guardar_orden_mp(pedido_id: int, order_id: str, estado: str):
    with conexion() as conn:
        conn.execute(
            "UPDATE pedidos SET mp_order_id = ?, mp_estado = ? WHERE id = ?",
            (order_id, estado, pedido_id)
        )

def actualizar_estado_mp(pedido_id: int, estado: str):
    # Un pedido ya confirmado ('processed') nunca se "despaga" por un aviso tardío
    # (como un QR viejo cancelado o vencido): solo puede cambiar si llega una
    # devolución real ('refunded'). Lo exigimos en el propio UPDATE para que no
    # dependa de quién llame a esta función.
    with conexion() as conn:
        conn.execute(
            """
            UPDATE pedidos
            SET mp_estado = ?
            WHERE id = ?
              AND (mp_estado IS NULL OR mp_estado != 'processed' OR ? = 'refunded')
            """,
            (estado, pedido_id, estado)
        )

def guardar_pago_checkout(pedido_id: int, payment_id: str):
    # En todo el sistema 'processed' significa "pagado", así la pantalla de
    # Pedidos muestra el pedido como "Pagado" igual que un cobro QR del mostrador.
    with conexion() as conn:
        conn.execute(
            "UPDATE pedidos SET mp_payment_id = ?, mp_estado = 'processed' WHERE id = ?",
            (str(payment_id), pedido_id)
        )

def _obtener_pedido_admin(conn, pedido_id: int):
    fila = conn.execute(
        """
        SELECT p.id, p.fecha, p.estado, p.cliente_nombre, p.tiempo_retiro,
               p.medio_pago, p.total, p.notas, p.mp_estado, m.numero AS mesa_numero
        FROM pedidos p
        LEFT JOIN mesas m ON m.id = p.mesa_id
        WHERE p.id = ?
        """,
        (pedido_id,)
    ).fetchone()
    if not fila:
        return None

    pedido = dict(fila)
    items = conn.execute(
        "SELECT nombre_item, cantidad FROM pedido_items WHERE pedido_id = ?",
        (pedido_id,)
    ).fetchall()
    pedido["items"] = [dict(item) for item in items]
    return pedido

def listar_pedidos_admin():
    with conexion() as conn:
        # Solo pedidos de hoy, en cualquier estado. Antes de existir esta pantalla
        # ningún pedido salía de 'pendiente', así que sin este corte aparecería todo
        # el historial como "recibido". Además, un pedido que quedó abierto de un día
        # para el otro ya no sirve en la pantalla del turno.
        # 'localtime' usa la zona horaria del servidor: en un hosting hay que
        # configurarla en America/Argentina/Buenos_Aires.
        filas = conn.execute("""
            SELECT p.id
            FROM pedidos p
            WHERE date(p.fecha, 'localtime') = date('now', 'localtime')
            ORDER BY p.id
        """).fetchall()
        pedidos = [_obtener_pedido_admin(conn, fila["id"]) for fila in filas]
        ultimo_id = conn.execute(
            "SELECT COALESCE(MAX(id), 0) AS ultimo_id FROM pedidos"
        ).fetchone()["ultimo_id"]
    return {"pedidos": pedidos, "ultimo_id": ultimo_id}

def actualizar_estado_pedido(pedido_id: int, nuevo_estado: str):
    with conexion() as conn:
        conn.execute("BEGIN IMMEDIATE")
        pedido = conn.execute(
            "SELECT id, estado, mp_estado FROM pedidos WHERE id = ?",
            (pedido_id,)
        ).fetchone()
        if not pedido:
            conn.rollback()
            return None

        if nuevo_estado not in TRANSICIONES_ESTADO_PEDIDO.get(pedido["estado"], set()):
            conn.rollback()
            raise ValueError("El cambio de estado del pedido no está permitido.")

        # Cancelar en el panel devuelve el stock pero no reembolsa dinero en
        # Mercado Pago; bloqueamos la cancelación si el pedido ya fue pagado.
        if nuevo_estado == "cancelado" and pedido["mp_estado"] == "processed":
            conn.rollback()
            raise ValueError(
                "El pedido ya está pagado: hacé la devolución en Mercado Pago antes de cancelarlo."
            )

        if nuevo_estado == "cancelado":
            items = conn.execute("""
                SELECT pi.producto_id, pi.cantidad
                FROM pedido_items pi
                JOIN productos p ON p.id = pi.producto_id
                WHERE pi.pedido_id = ? AND p.controla_stock = 1
            """, (pedido_id,)).fetchall()
            for item in items:
                conn.execute("""
                    UPDATE productos
                    SET stock_actual = stock_actual + ?,
                        disponible = CASE
                            WHEN stock_actual + ? > 0 THEN 1
                            ELSE disponible
                        END
                    WHERE id = ?
                """, (item["cantidad"], item["cantidad"], item["producto_id"]))

        if nuevo_estado == "en_preparacion":
            conn.execute(
                "UPDATE pedidos SET estado = ?, fecha_confirmado = CURRENT_TIMESTAMP WHERE id = ?",
                (nuevo_estado, pedido_id)
            )
        elif nuevo_estado == "entregado":
            conn.execute(
                "UPDATE pedidos SET estado = ?, fecha_entregado = CURRENT_TIMESTAMP WHERE id = ?",
                (nuevo_estado, pedido_id)
            )
        else:
            conn.execute(
                "UPDATE pedidos SET estado = ? WHERE id = ?",
                (nuevo_estado, pedido_id)
            )

        conn.commit()
        return _obtener_pedido_admin(conn, pedido_id)

# --- OPINIONES CON ANTI-SPAM Y RESPUESTAS OFICIALES ---
def listar_opiniones(solo_aprobadas: bool = True):
    with conexion() as conn:
        if solo_aprobadas:
            query = "SELECT * FROM opiniones WHERE aprobada = 1 ORDER BY destacada DESC, id DESC"
        else:
            query = "SELECT * FROM opiniones ORDER BY id DESC"
        filas = conn.execute(query).fetchall()
    return [dict(f) for f in filas]

def crear_opinion(op: OpinionCreateSchema):
    with conexion() as conn:
        cursor = conn.cursor()

        # Anti-Spam: Si el usuario ya dejó una opinión antes, la actualizamos para que no cree 15 distintas
        if op.usuario_id:
            existente = conn.execute("SELECT id FROM opiniones WHERE usuario_id = ?", (op.usuario_id,)).fetchone()
            if existente:
                conn.execute("""
                    UPDATE opiniones 
                    SET calificacion = ?, comentario = ?, fecha = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (op.calificacion, op.comentario, existente["id"]))
                return {"id": existente["id"], "status": "actualizada"}

        cursor.execute("""
            INSERT INTO opiniones (usuario_id, cliente_nombre, calificacion, comentario, aprobada)
            VALUES (?, ?, ?, ?, 1)
        """, (op.usuario_id, op.cliente_nombre, op.calificacion, op.comentario))
        op_id = cursor.lastrowid
    return {"id": op_id, "status": "creada"}

def responder_opinion_oficial(opinion_id: int, resp: OpinionRespuestaSchema):
    with conexion() as conn:
        conn.execute("""
            UPDATE opiniones 
            SET respuesta_oficial = ?, respondido_por = ?, fecha_respuesta = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (resp.respuesta, resp.respondido_por, opinion_id))
    return {"id": opinion_id, "status": "respondida_oficialmente"}

def toggle_opinion(opinion_id: int, aprobada: int = None, destacada: int = None):
    with conexion() as conn:
        if aprobada is not None:
            conn.execute("UPDATE opiniones SET aprobada = ? WHERE id = ?", (aprobada, opinion_id))
        if destacada is not None:
            conn.execute("UPDATE opiniones SET destacada = ? WHERE id = ?", (destacada, opinion_id))
    return {"id": opinion_id, "status": "actualizado"}

# --- PROMOS ---
def listar_promociones(solo_activas: bool = True):
    with conexion() as conn:
        query = "SELECT * FROM promociones WHERE activa = 1 ORDER BY id DESC" if solo_activas else "SELECT * FROM promociones ORDER BY id DESC"
        filas = conn.execute(query).fetchall()
    return [dict(f) for f in filas]

def crear_promocion(promo: PromoCreateSchema):
    with conexion() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO promociones (titulo, descripcion, descuento_texto, activa)
            VALUES (?, ?, ?, ?)
        """, (promo.titulo, promo.descripcion, promo.descuento_texto, promo.activa))
        p_id = cursor.lastrowid
    return {"id": p_id, "status": "creada"}

def toggle_promocion(promo_id: int, activa: int):
    with conexion() as conn:
        conn.execute("UPDATE promociones SET activa = ? WHERE id = ?", (activa, promo_id))
    return {"id": promo_id, "activa": activa}

# --- MÉTRICAS DASHBOARD ---
def obtener_metricas_dashboard():
    with conexion() as conn:
        resumen = conn.execute("SELECT COUNT(*) as total_pedidos, COALESCE(SUM(total), 0) as total_ingresos FROM pedidos;").fetchone()
        total_pedidos = resumen["total_pedidos"]
        total_ingresos = resumen["total_ingresos"]
        ticket_promedio = round(total_ingresos / total_pedidos) if total_pedidos > 0 else 0

        top_productos = [dict(f) for f in conn.execute("""
            SELECT pi.producto_id, p.nombre, p.categoria, SUM(pi.cantidad) as unidades_pedidas
            FROM pedido_items pi
            JOIN productos p ON pi.producto_id = p.id
            GROUP BY pi.producto_id
            ORDER BY unidades_pedidas DESC
            LIMIT 6;
        """).fetchall()]

        por_medio_pago = [dict(f) for f in conn.execute("""
            SELECT medio_pago, COUNT(*) as cantidad FROM pedidos GROUP BY medio_pago;
        """).fetchall()]

        pedidos_recientes = [dict(f) for f in conn.execute("""
            SELECT id, cliente_nombre, tiempo_retiro, medio_pago, total, notas, fecha
            FROM pedidos ORDER BY id DESC LIMIT 10;
        """).fetchall()]

    return {
        "total_pedidos": total_pedidos,
        "total_ingresos": total_ingresos,
        "ticket_promedio": ticket_promedio,
        "top_productos": top_productos,
        "por_medio_pago": por_medio_pago,
        "pedidos_recientes": pedidos_recientes
    }

# --- CIERRE DE CAJA (snapshot por turno/día, no solo el acumulado en vivo) ---
def _parsear_cierre(fila):
    d = dict(fila)
    if d.get("por_medio_pago"):
        try:
            d["por_medio_pago"] = json.loads(d["por_medio_pago"])
        except (json.JSONDecodeError, TypeError):
            d["por_medio_pago"] = {}
    else:
        d["por_medio_pago"] = {}
    return d

def obtener_caja_abierta():
    with conexion() as conn:
        fila = conn.execute(
            "SELECT * FROM cierres_caja WHERE estado = 'abierto' ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return _parsear_cierre(fila) if fila else None

def obtener_caja_por_id(caja_id: int):
    with conexion() as conn:
        fila = conn.execute("SELECT * FROM cierres_caja WHERE id = ?", (caja_id,)).fetchone()
    return _parsear_cierre(fila) if fila else None

def abrir_caja(empleado_id: int):
    if obtener_caja_abierta():
        return None  # ya hay una caja abierta, hay que cerrarla antes de abrir otra
    with conexion() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO cierres_caja (empleado_apertura_id, estado) VALUES (?, 'abierto')",
            (empleado_id,)
        )
        caja_id = cursor.lastrowid
    return obtener_caja_por_id(caja_id)

def _calcular_totales_caja(conn, caja_id):
    resumen = conn.execute(
        "SELECT COUNT(*) as total_pedidos, COALESCE(SUM(total), 0) as total_ingresos FROM pedidos WHERE cierre_id = ?",
        (caja_id,)
    ).fetchone()
    filas_medio = conn.execute(
        "SELECT medio_pago, COALESCE(SUM(total), 0) as total FROM pedidos WHERE cierre_id = ? GROUP BY medio_pago",
        (caja_id,)
    ).fetchall()
    por_medio = {f["medio_pago"]: f["total"] for f in filas_medio}
    return resumen["total_pedidos"], resumen["total_ingresos"], por_medio

def estado_caja_actual():
    caja = obtener_caja_abierta()
    if not caja:
        return None
    with conexion() as conn:
        total_pedidos, total_ingresos, por_medio = _calcular_totales_caja(conn, caja["id"])
    caja["total_pedidos"] = total_pedidos
    caja["total_ingresos"] = total_ingresos
    caja["por_medio_pago"] = por_medio
    return caja

def cerrar_caja(empleado_id: int, notas: str = ""):
    caja = obtener_caja_abierta()
    if not caja:
        return None
    with conexion() as conn:
        total_pedidos, total_ingresos, por_medio = _calcular_totales_caja(conn, caja["id"])
        conn.execute("""
            UPDATE cierres_caja
            SET estado = 'cerrado', fecha_cierre = CURRENT_TIMESTAMP, empleado_cierre_id = ?,
                total_pedidos = ?, total_ingresos = ?, por_medio_pago = ?, notas = ?
            WHERE id = ?
        """, (empleado_id, total_pedidos, total_ingresos, json.dumps(por_medio), notas, caja["id"]))
    return obtener_caja_por_id(caja["id"])

def listar_cierres_caja(limite: int = 30):
    with conexion() as conn:
        filas = conn.execute(
            "SELECT * FROM cierres_caja WHERE estado = 'cerrado' ORDER BY id DESC LIMIT ?", (limite,)
        ).fetchall()
    return [_parsear_cierre(f) for f in filas]

# --- MESAS (QR por mesa) ---
def obtener_mesa_por_id(mesa_id: int):
    with conexion() as conn:
        fila = conn.execute("SELECT * FROM mesas WHERE id = ?", (mesa_id,)).fetchone()
    return dict(fila) if fila else None

def crear_mesa(numero: str):
    with conexion() as conn:
        existe = conn.execute("SELECT id FROM mesas WHERE numero = ?", (numero,)).fetchone()
        if existe:
            return None
        # token_urlsafe(16) = 128 bits de entropía: adivinarlo a fuerza bruta no
        # es viable, así que no hace falta nada más para que una mesa "no se pueda
        # suplantar" sin haber escaneado su QR físico.
        token = secrets.token_urlsafe(16)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO mesas (numero, token) VALUES (?, ?)", (numero, token))
        mesa_id = cursor.lastrowid
    return obtener_mesa_por_id(mesa_id)

def listar_mesas():
    with conexion() as conn:
        filas = conn.execute("SELECT * FROM mesas ORDER BY CAST(numero AS INTEGER) ASC, numero ASC").fetchall()
    return [dict(f) for f in filas]

def eliminar_mesa(mesa_id: int):
    with conexion() as conn:
        conn.execute("DELETE FROM mesas WHERE id = ?", (mesa_id,))
    return {"status": "eliminada", "id": mesa_id}

def regenerar_token_mesa(mesa_id: int):
    """Invalida el QR impreso actual de esa mesa (por si se pierde, se rompe,
    o alguien le sacó una foto que no debería circular) y genera uno nuevo."""
    with conexion() as conn:
        mesa = conn.execute("SELECT id FROM mesas WHERE id = ?", (mesa_id,)).fetchone()
        if not mesa:
            return None
        nuevo_token = secrets.token_urlsafe(16)
        conn.execute("UPDATE mesas SET token = ? WHERE id = ?", (nuevo_token, mesa_id))
    return obtener_mesa_por_id(mesa_id)

def toggle_mesa(mesa_id: int, activa: int):
    with conexion() as conn:
        conn.execute("UPDATE mesas SET activa = ? WHERE id = ?", (activa, mesa_id))
    return {"id": mesa_id, "activa": activa}

def validar_mesa_token(numero: str, token: str):
    """Usado por el endpoint público que el QR abre: solo devuelve la mesa si
    el número Y el token coinciden y la mesa sigue activa."""
    with conexion() as conn:
        fila = conn.execute(
            "SELECT id, numero FROM mesas WHERE numero = ? AND token = ? AND activa = 1",
            (numero, token)
        ).fetchone()
    return dict(fila) if fila else None

# --- COSTOS Y PRECIO SUGERIDO ---
# Respaldo usado cuando ni el producto, ni su categoría, ni la tabla
# configuracion tienen un margen objetivo cargado (o el valor guardado es inválido).
MARGEN_OBJETIVO_POR_DEFECTO = 70
REDONDEO_PRECIO_SUGERIDO = 100
# Si el precio sugerido supera al precio de referencia en más de este porcentaje,
# el panel muestra un aviso para revisar costo, margen o diferenciación.
UMBRAL_AVISO_REFERENCIA = 15
CLAVE_MARGEN_GENERAL = "margen_objetivo_por_defecto"

def calcular_precio_sugerido(costo: int, margen: int) -> int:
    """Calcula el precio en pesos enteros necesario para cumplir el margen
    objetivo (ganancia sobre el precio final) y lo redondea hacia arriba al
    múltiplo de REDONDEO_PRECIO_SUGERIDO para no quedar por debajo del margen."""
    if margen < 0 or margen > 90:
        raise ValueError("El margen objetivo debe estar entre 0 y 90.")
    if costo <= 0:
        return 0
    # Usamos división entera con techo (-(-a // b)) en vez de float para no
    # perder precisión en los pesos y evitar sorpresas de punto flotante.
    sin_redondeo = -(-(costo * 100) // (100 - margen))
    return -(-sin_redondeo // REDONDEO_PRECIO_SUGERIDO) * REDONDEO_PRECIO_SUGERIDO

def calcular_margen_real(precio: int, costo: int) -> float | None:
    """Devuelve qué porcentaje del precio actual es ganancia, con un decimal.
    Si el precio es 0 o no hay costo cargado, devuelve None en vez de inventar un 100%."""
    if precio <= 0 or costo is None or costo <= 0:
        return None
    return round((precio - costo) * 100 / precio, 1)

def obtener_margen_general(conn=None) -> int:
    """Lee el margen general editable desde configuracion. Si falta o no es un
    entero entre 0 y 90, devuelve la constante de respaldo."""
    cerrar = conn is None
    if cerrar:
        conn = get_db()
    try:
        fila = conn.execute(
            "SELECT valor FROM configuracion WHERE clave = ?",
            (CLAVE_MARGEN_GENERAL,),
        ).fetchone()
    finally:
        if cerrar:
            conn.close()
    if not fila:
        return MARGEN_OBJETIVO_POR_DEFECTO
    try:
        valor = int(fila["valor"])
    except (TypeError, ValueError):
        return MARGEN_OBJETIVO_POR_DEFECTO
    if valor < 0 or valor > 90:
        return MARGEN_OBJETIVO_POR_DEFECTO
    return valor

def guardar_margen_general(margen: int) -> int:
    if margen < 0 or margen > 90:
        raise ValueError("El margen objetivo debe estar entre 0 y 90.")
    with conexion() as conn:
        conn.execute("""
            INSERT INTO configuracion (clave, valor, actualizado_en)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(clave) DO UPDATE SET
                valor = excluded.valor,
                actualizado_en = CURRENT_TIMESTAMP
        """, (CLAVE_MARGEN_GENERAL, str(margen)))
        resultado = obtener_margen_general(conn)
    return resultado

def listar_margenes_categoria():
    with conexion() as conn:
        # Partimos de las categorías reales que existen en productos para mostrar
        # también cualquier categoría nueva creada desde el panel, aunque todavía no
        # tenga fila propia en margenes_categoria.
        filas = conn.execute("""
            SELECT p.categoria, mc.margen, COUNT(*) AS cantidad_productos
            FROM productos p
            LEFT JOIN margenes_categoria mc ON mc.categoria = p.categoria
            GROUP BY p.categoria
            ORDER BY p.categoria ASC
        """).fetchall()
    return [dict(f) for f in filas]

def guardar_margen_categoria(categoria: str, margen: int | None):
    if margen is not None and (margen < 0 or margen > 90):
        raise ValueError("El margen objetivo debe estar entre 0 y 90.")
    with conexion() as conn:
        existe = conn.execute(
            "SELECT COUNT(*) AS cantidad_productos FROM productos WHERE categoria = ?",
            (categoria,),
        ).fetchone()
        if not existe or existe["cantidad_productos"] == 0:
            return None
        # Guardamos NULL en vez de borrar la fila cuando se vacía el margen de una
        # categoría: así el INSERT OR IGNORE del arranque no vuelve a sembrarla.
        conn.execute("""
            INSERT INTO margenes_categoria (categoria, margen, actualizado_en)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(categoria) DO UPDATE SET
                margen = excluded.margen,
                actualizado_en = CURRENT_TIMESTAMP
        """, (categoria, margen))
        fila = conn.execute("""
            SELECT p.categoria, mc.margen, COUNT(*) AS cantidad_productos
            FROM productos p
            LEFT JOIN margenes_categoria mc ON mc.categoria = p.categoria
            WHERE p.categoria = ?
            GROUP BY p.categoria
        """, (categoria,)).fetchone()
    return dict(fila) if fila else None

def _armar_fila_costo(fila, margen_general: int) -> dict:
    d = dict(fila)
    costo = d["costo"]
    margen_objetivo = d["margen_objetivo"]
    margen_categoria = d["margen_categoria"]

    # Herencia de lo más específico a lo más general: producto -> categoría -> general.
    if margen_objetivo is not None:
        margen_aplicado = margen_objetivo
        margen_origen = "producto"
    elif margen_categoria is not None:
        margen_aplicado = margen_categoria
        margen_origen = "categoria"
    else:
        margen_aplicado = margen_general
        margen_origen = "general"

    tiene_costo = costo is not None and costo > 0
    precio_sugerido = (
        calcular_precio_sugerido(costo, margen_aplicado) if tiene_costo else None
    )

    d["margen_aplicado"] = margen_aplicado
    d["margen_origen"] = margen_origen
    d["precio_sugerido"] = precio_sugerido
    d["margen_real"] = (
        calcular_margen_real(d["precio"], costo) if tiene_costo else None
    )

    precio_referencia = d["precio_referencia"]
    if (
        precio_sugerido is not None
        and precio_referencia is not None
        and precio_referencia > 0
    ):
        diferencia = round(
            (precio_sugerido - precio_referencia) * 100 / precio_referencia, 1
        )
        d["diferencia_referencia"] = diferencia
        d["aviso_referencia"] = diferencia > UMBRAL_AVISO_REFERENCIA
    else:
        d["diferencia_referencia"] = None
        d["aviso_referencia"] = None
    return d

def _obtener_costo_producto(conn, producto_id: str, margen_general: int):
    fila = conn.execute("""
        SELECT p.id, p.nombre, p.categoria, p.precio,
               cp.costo, cp.margen_objetivo, cp.precio_referencia,
               mc.margen AS margen_categoria
        FROM productos p
        LEFT JOIN costos_productos cp ON cp.producto_id = p.id
        LEFT JOIN margenes_categoria mc ON mc.categoria = p.categoria
        WHERE p.id = ?
    """, (producto_id,)).fetchone()
    return _armar_fila_costo(fila, margen_general) if fila else None

def listar_costos_productos():
    with conexion() as conn:
        margen_general = obtener_margen_general(conn)
        # LEFT JOIN para incluir también los productos sin costo cargado y traer el
        # margen de su categoría si tiene uno configurado.
        filas = conn.execute("""
            SELECT p.id, p.nombre, p.categoria, p.precio,
                   cp.costo, cp.margen_objetivo, cp.precio_referencia,
                   mc.margen AS margen_categoria
            FROM productos p
            LEFT JOIN costos_productos cp ON cp.producto_id = p.id
            LEFT JOIN margenes_categoria mc ON mc.categoria = p.categoria
            ORDER BY p.categoria ASC, p.nombre ASC
        """).fetchall()
    return [_armar_fila_costo(f, margen_general) for f in filas]

def guardar_costo_producto(
    producto_id: str,
    costo: int,
    margen_objetivo: int | None,
    precio_referencia: int | None = None,
):
    with conexion() as conn:
        existe = conn.execute("SELECT id FROM productos WHERE id = ?", (producto_id,)).fetchone()
        if not existe:
            return None
        # Upsert: crea la fila la primera vez y la actualiza las siguientes para
        # mantener siempre un único registro de costo por producto.
        conn.execute("""
            INSERT INTO costos_productos (producto_id, costo, margen_objetivo, precio_referencia, actualizado_en)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(producto_id) DO UPDATE SET
                costo = excluded.costo,
                margen_objetivo = excluded.margen_objetivo,
                precio_referencia = excluded.precio_referencia,
                actualizado_en = CURRENT_TIMESTAMP
        """, (producto_id, costo, margen_objetivo, precio_referencia))
        margen_general = obtener_margen_general(conn)
        resultado = _obtener_costo_producto(conn, producto_id, margen_general)
    return resultado

def aplicar_precio_sugerido(producto_id: str):
    with conexion() as conn:
        margen_general = obtener_margen_general(conn)
        fila = _obtener_costo_producto(conn, producto_id, margen_general)
        if not fila:
            return None
        if fila["costo"] is None or fila["costo"] <= 0:
            raise ValueError("Cargá el costo antes de aplicar el precio sugerido.")
        # El precio sugerido se calcula en el servidor a partir del costo y el
        # margen heredado (producto -> categoría -> general) guardados en la base.
        nuevo_precio = calcular_precio_sugerido(fila["costo"], fila["margen_aplicado"])
        conn.execute(
            "UPDATE productos SET precio = ? WHERE id = ?",
            (nuevo_precio, producto_id),
        )
        resultado = _obtener_costo_producto(conn, producto_id, margen_general)
    return resultado