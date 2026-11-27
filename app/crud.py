import os
import secrets
from app.database import get_db, hash_pass, verificar_password, es_hash_sha256_sin_salt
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
COLUMNAS_PRODUCTOS_EDITABLES = {"nombre", "categoria", "precio", "badge", "descripcion", "imagen_url", "disponible"}
COLUMNAS_PERMISOS_EMPLEADO = {"permiso_stock", "permiso_precios", "permiso_metricas", "permiso_resenas"}

# --- AUTENTICACIÓN DE EMPLEADOS & ROLES ---
def autenticar_empleado(usuario: str, password: str):
    conn = get_db()
    fila = conn.execute("""
        SELECT id, nombre, usuario, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas, password_hash
        FROM empleados WHERE usuario = ?
    """, (usuario,)).fetchone()
    if not fila or not verificar_password(password, fila["password_hash"]):
        conn.close()
        return None
    # Migración silenciosa: si todavía tenía el hash viejo sin salt, lo
    # actualizamos a bcrypt ahora que sabemos que la contraseña es correcta.
    if es_hash_sha256_sin_salt(fila["password_hash"]):
        conn.execute("UPDATE empleados SET password_hash = ? WHERE id = ?", (hash_pass(password), fila["id"]))
        conn.commit()
    resultado = dict(fila)
    resultado.pop("password_hash")
    conn.close()
    return resultado

def crear_sesion(empleado_id: int, rol: str) -> str:
    conn = get_db()
    token = secrets.token_hex(32)
    conn.execute(
        "INSERT INTO sesiones (token, empleado_id, rol) VALUES (?, ?, ?)",
        (token, empleado_id, rol)
    )
    conn.commit()
    conn.close()
    return token

def obtener_empleado_por_token(token: str):
    conn = get_db()
    fila = conn.execute("""
        SELECT e.id, e.nombre, e.usuario, e.rol, e.permiso_stock, e.permiso_precios, e.permiso_metricas, e.permiso_resenas
        FROM sesiones s
        JOIN empleados e ON e.id = s.empleado_id
        WHERE s.token = ?
    """, (token,)).fetchone()
    conn.close()
    return dict(fila) if fila else None

def eliminar_sesion(token: str):
    conn = get_db()
    conn.execute("DELETE FROM sesiones WHERE token = ?", (token,))
    conn.commit()
    conn.close()
    return {"status": "ok"}

def crear_empleado(emp: EmpleadoCreateSchema):
    conn = get_db()
    cursor = conn.cursor()
    existe = conn.execute("SELECT id FROM empleados WHERE usuario = ?", (emp.usuario,)).fetchone()
    if existe:
        conn.close()
        return None
    pwd_hash = hash_pass(emp.password)
    cursor.execute("""
        INSERT INTO empleados (nombre, usuario, password_hash, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (emp.nombre, emp.usuario, pwd_hash, emp.rol, emp.permiso_stock, emp.permiso_precios, emp.permiso_metricas, emp.permiso_resenas))
    conn.commit()
    emp_id = cursor.lastrowid
    conn.close()
    return {"id": emp_id, "nombre": emp.nombre, "usuario": emp.usuario, "rol": emp.rol}

def listar_empleados():
    conn = get_db()
    filas = conn.execute("""
        SELECT id, nombre, usuario, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas, created_at
        FROM empleados ORDER BY id ASC
    """).fetchall()
    conn.close()
    return [dict(f) for f in filas]

def actualizar_permisos_empleado(empleado_id: int, permisos: EmpleadoPermisosUpdate):
    conn = get_db()
    campos, valores = [], []
    for k, v in permisos.dict(exclude_unset=True).items():
        if v is None:
            continue
        if k not in COLUMNAS_PERMISOS_EMPLEADO:
            conn.close()
            raise ValueError(f"Campo no permitido: {k}")
        campos.append(f"{k} = ?")
        valores.append(v)
    if not campos:
        conn.close()
        return None
    valores.append(empleado_id)
    conn.execute(f"UPDATE empleados SET {', '.join(campos)} WHERE id = ?", tuple(valores))
    conn.commit()
    fila = conn.execute("""
        SELECT id, nombre, usuario, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas
        FROM empleados WHERE id = ?
    """, (empleado_id,)).fetchone()
    conn.close()
    return dict(fila) if fila else None

def eliminar_empleado(empleado_id: int):
    conn = get_db()
    if empleado_id == 1:
        conn.close()
        return False
    conn.execute("DELETE FROM empleados WHERE id = ?", (empleado_id,))
    conn.commit()
    conn.close()
    return True

# --- PRODUCTOS (DISPONIBLES Y MÁS VENDIDOS ARRIBA, AGOTADOS AL FINAL) ---
def listar_productos(solo_disponibles: bool = False):
    conn = get_db()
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
    conn.close()
    return [dict(f) for f in filas]

def obtener_producto_por_id(producto_id: str):
    conn = get_db()
    fila = conn.execute("SELECT * FROM productos WHERE id = ?", (producto_id,)).fetchone()
    conn.close()
    return dict(fila) if fila else None

def crear_producto(p: ProductoCreate):
    conn = get_db()
    conn.execute("""
        INSERT INTO productos (id, nombre, categoria, precio, badge, descripcion, imagen_url, disponible)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (p.id, p.nombre, p.categoria, p.precio, p.badge, p.descripcion, p.imagen_url, p.disponible))
    conn.commit()
    conn.close()
    return obtener_producto_por_id(p.id)

def actualizar_producto(producto_id: str, p: ProductoUpdate):
    conn = get_db()
    campos, valores = [], []
    for k, v in p.dict(exclude_unset=True).items():
        if k not in COLUMNAS_PRODUCTOS_EDITABLES:
            conn.close()
            raise ValueError(f"Campo no permitido: {k}")
        campos.append(f"{k} = ?")
        valores.append(v)
    if campos:
        valores.append(producto_id)
        conn.execute(f"UPDATE productos SET {', '.join(campos)} WHERE id = ?", tuple(valores))
        conn.commit()
    conn.close()
    return obtener_producto_por_id(producto_id)

def eliminar_producto(producto_id: str):
    conn = get_db()
    conn.execute("DELETE FROM productos WHERE id = ?", (producto_id,))
    conn.commit()
    conn.close()
    return {"status": "eliminado", "id": producto_id}

def actualizar_stock_producto(producto_id: str, nuevo_estado: int):
    conn = get_db()
    conn.execute("UPDATE productos SET disponible = ? WHERE id = ?;", (nuevo_estado, producto_id))
    conn.commit()
    conn.close()
    return {"id": producto_id, "disponible": nuevo_estado}

# --- USUARIOS & HISTORIAL ---
def registrar_usuario(u: UsuarioRegistro):
    conn = get_db()
    cursor = conn.cursor()
    existe = conn.execute("SELECT id FROM usuarios WHERE email = ?", (u.email,)).fetchone()
    if existe:
        conn.close()
        return None
    pwd_hash = hash_pass(u.password)
    cursor.execute("""
        INSERT INTO usuarios (nombre, email, password_hash, telefono, cupon_bienvenida)
        VALUES (?, ?, ?, ?, 'HILDA-BIENVENIDA-10')
    """, (u.nombre, u.email, pwd_hash, u.telefono))
    conn.commit()
    user_id = cursor.lastrowid
    conn.close()
    return {
        "id": user_id,
        "nombre": u.nombre,
        "email": u.email,
        "telefono": u.telefono,
        "cupon_bienvenida": "HILDA-BIENVENIDA-10",
        "cupon_usado": 0
    }

def login_usuario(email: str, password: str):
    conn = get_db()
    fila = conn.execute(
        "SELECT id, nombre, email, telefono, cupon_bienvenida, cupon_usado, password_hash FROM usuarios WHERE email = ?",
        (email,)
    ).fetchone()
    if not fila or not verificar_password(password, fila["password_hash"]):
        conn.close()
        return None
    if es_hash_sha256_sin_salt(fila["password_hash"]):
        conn.execute("UPDATE usuarios SET password_hash = ? WHERE id = ?", (hash_pass(password), fila["id"]))
        conn.commit()
    resultado = dict(fila)
    resultado.pop("password_hash")
    conn.close()
    return resultado

def listar_usuarios():
    conn = get_db()
    filas = conn.execute("SELECT id, nombre, email, telefono, cupon_bienvenida, created_at FROM usuarios ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(f) for f in filas]

def obtener_pedidos_usuario(usuario_id: int):
    conn = get_db()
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
    conn.close()
    return resultado

# --- PEDIDOS (VALIDACIÓN ESTRICTA DE STOCK Y PRECIO) ---
def registrar_comanda(pedido: PedidoCreateSchema):
    conn = get_db()
    cursor = conn.cursor()

    # Nunca confiamos en el nombre/precio que manda el cliente: los volvemos
    # a buscar en la base para cada item. Así, si alguien manipula el pedido
    # desde el navegador (DevTools, Postman, etc.) para pagar menos o pedir
    # un producto agotado, el total real que se guarda sigue siendo el correcto.
    items_validados = []
    subtotal_real = 0
    for item in pedido.items:
        prod = conn.execute(
            "SELECT nombre, precio, disponible FROM productos WHERE id = ?",
            (item.producto_id,)
        ).fetchone()
        if not prod:
            conn.close()
            return {"status": "error", "message": f"El producto '{item.producto_id}' no existe."}
        if prod["disponible"] == 0:
            conn.close()
            return {"status": "error", "message": f"El producto '{prod['nombre']}' se encuentra agotado."}
        subtotal_real += prod["precio"] * item.cantidad
        items_validados.append({
            "producto_id": item.producto_id,
            "nombre_item": prod["nombre"],
            "cantidad": item.cantidad,
            "precio_unitario": prod["precio"],
        })

    if pedido.aplica_cupon:
        if not pedido.usuario_id:
            conn.close()
            return {"status": "error", "message": "Necesitás iniciar sesión para usar tu cupón de bienvenida."}
        usuario = conn.execute("SELECT cupon_usado FROM usuarios WHERE id = ?", (pedido.usuario_id,)).fetchone()
        if not usuario:
            conn.close()
            return {"status": "error", "message": "No encontramos tu cuenta para aplicar el cupón."}
        if usuario["cupon_usado"]:
            conn.close()
            return {"status": "error", "message": "Ya usaste tu cupón de bienvenida."}

    # 10% de descuento del cupón de bienvenida, calculado acá (no en el navegador).
    total_real = round(subtotal_real * 0.9) if pedido.aplica_cupon else subtotal_real

    cursor.execute("""
        INSERT INTO pedidos (usuario_id, cliente_nombre, tiempo_retiro, medio_pago, total, notas)
        VALUES (?, ?, ?, ?, ?, ?);
    """, (pedido.usuario_id, pedido.cliente_nombre, pedido.tiempo_retiro, pedido.medio_pago, total_real, pedido.notas))
    pedido_id = cursor.lastrowid

    for item in items_validados:
        cursor.execute("""
            INSERT INTO pedido_items (pedido_id, producto_id, nombre_item, cantidad, precio_unitario)
            VALUES (?, ?, ?, ?, ?);
        """, (pedido_id, item["producto_id"], item["nombre_item"], item["cantidad"], item["precio_unitario"]))

    if pedido.aplica_cupon:
        cursor.execute("UPDATE usuarios SET cupon_usado = 1 WHERE id = ?", (pedido.usuario_id,))

    conn.commit()
    conn.close()
    return {"status": "ok", "pedido_id": pedido_id, "total": total_real}

# --- OPINIONES CON ANTI-SPAM Y RESPUESTAS OFICIALES ---
def listar_opiniones(solo_aprobadas: bool = True):
    conn = get_db()
    if solo_aprobadas:
        query = "SELECT * FROM opiniones WHERE aprobada = 1 ORDER BY destacada DESC, id DESC"
    else:
        query = "SELECT * FROM opiniones ORDER BY id DESC"
    filas = conn.execute(query).fetchall()
    conn.close()
    return [dict(f) for f in filas]

def crear_opinion(op: OpinionCreateSchema):
    conn = get_db()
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
            conn.commit()
            conn.close()
            return {"id": existente["id"], "status": "actualizada"}

    cursor.execute("""
        INSERT INTO opiniones (usuario_id, cliente_nombre, calificacion, comentario, aprobada)
        VALUES (?, ?, ?, ?, 1)
    """, (op.usuario_id, op.cliente_nombre, op.calificacion, op.comentario))
    conn.commit()
    op_id = cursor.lastrowid
    conn.close()
    return {"id": op_id, "status": "creada"}

def responder_opinion_oficial(opinion_id: int, resp: OpinionRespuestaSchema):
    conn = get_db()
    conn.execute("""
        UPDATE opiniones 
        SET respuesta_oficial = ?, respondido_por = ?, fecha_respuesta = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (resp.respuesta, resp.respondido_por, opinion_id))
    conn.commit()
    conn.close()
    return {"id": opinion_id, "status": "respondida_oficialmente"}

def toggle_opinion(opinion_id: int, aprobada: int = None, destacada: int = None):
    conn = get_db()
    if aprobada is not None:
        conn.execute("UPDATE opiniones SET aprobada = ? WHERE id = ?", (aprobada, opinion_id))
    if destacada is not None:
        conn.execute("UPDATE opiniones SET destacada = ? WHERE id = ?", (destacada, opinion_id))
    conn.commit()
    conn.close()
    return {"id": opinion_id, "status": "actualizado"}

# --- PROMOS ---
def listar_promociones(solo_activas: bool = True):
    conn = get_db()
    query = "SELECT * FROM promociones WHERE activa = 1 ORDER BY id DESC" if solo_activas else "SELECT * FROM promociones ORDER BY id DESC"
    filas = conn.execute(query).fetchall()
    conn.close()
    return [dict(f) for f in filas]

def crear_promocion(promo: PromoCreateSchema):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO promociones (titulo, descripcion, descuento_texto, activa)
        VALUES (?, ?, ?, ?)
    """, (promo.titulo, promo.descripcion, promo.descuento_texto, promo.activa))
    conn.commit()
    p_id = cursor.lastrowid
    conn.close()
    return {"id": p_id, "status": "creada"}

def toggle_promocion(promo_id: int, activa: int):
    conn = get_db()
    conn.execute("UPDATE promociones SET activa = ? WHERE id = ?", (activa, promo_id))
    conn.commit()
    conn.close()
    return {"id": promo_id, "activa": activa}

# --- MÉTRICAS DASHBOARD ---
def obtener_metricas_dashboard():
    conn = get_db()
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

    conn.close()
    return {
        "total_pedidos": total_pedidos,
        "total_ingresos": total_ingresos,
        "ticket_promedio": ticket_promedio,
        "top_productos": top_productos,
        "por_medio_pago": por_medio_pago,
        "pedidos_recientes": pedidos_recientes
    }