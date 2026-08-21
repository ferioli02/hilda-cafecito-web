from app.database import get_db
from app.schemas import (
    ProductoCreate, ProductoUpdate, PedidoCreateSchema,
    UsuarioRegistro, OpinionCreateSchema, PromoCreateSchema
)
import hashlib

def hash_pass(password: str) -> str:
    """Encripta la contraseña con SHA-256 para no guardarla en texto plano."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

# --- PRODUCTOS (MÁS VENDIDOS PRIMERO) ---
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

# --- USUARIOS (CLIENTES) ---
def registrar_usuario(u: UsuarioRegistro):
    conn = get_db()
    cursor = conn.cursor()
    existe = conn.execute("SELECT id FROM usuarios WHERE email = ?", (u.email,)).fetchone()
    if existe:
        conn.close()
        return None
    pwd_hash = hash_pass(u.password)
    cursor.execute("""
        INSERT INTO usuarios (nombre, email, password_hash, telefono)
        VALUES (?, ?, ?, ?)
    """, (u.nombre, u.email, pwd_hash, u.telefono))
    conn.commit()
    user_id = cursor.lastrowid
    conn.close()
    return {"id": user_id, "nombre": u.nombre, "email": u.email}

def login_usuario(email: str, password: str):
    conn = get_db()
    pwd_hash = hash_pass(password)
    fila = conn.execute("SELECT id, nombre, email, telefono FROM usuarios WHERE email = ? AND password_hash = ?", (email, pwd_hash)).fetchone()
    conn.close()
    return dict(fila) if fila else None

def listar_usuarios():
    conn = get_db()
    filas = conn.execute("SELECT id, nombre, email, telefono, created_at FROM usuarios ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(f) for f in filas]

# --- PEDIDOS & COMANDAS ---
def registrar_comanda(pedido: PedidoCreateSchema):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO pedidos (usuario_id, cliente_nombre, tiempo_retiro, medio_pago, total, notas)
        VALUES (?, ?, ?, ?, ?, ?);
    """, (pedido.usuario_id, pedido.cliente_nombre, pedido.tiempo_retiro, pedido.medio_pago, pedido.total, pedido.notas))
    pedido_id = cursor.lastrowid

    for item in pedido.items:
        cursor.execute("""
            INSERT INTO pedido_items (pedido_id, producto_id, nombre_item, cantidad, precio_unitario)
            VALUES (?, ?, ?, ?, ?);
        """, (pedido_id, item.producto_id, item.nombre_item, item.cantidad, item.precio_unitario))

    conn.commit()
    conn.close()
    return {"status": "ok", "pedido_id": pedido_id}

# --- OPINIONES & RESEÑAS ---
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
    cursor.execute("""
        INSERT INTO opiniones (usuario_id, cliente_nombre, calificacion, comentario, aprobada)
        VALUES (?, ?, ?, ?, 1)
    """, (op.usuario_id, op.cliente_nombre, op.calificacion, op.comentario))
    conn.commit()
    op_id = cursor.lastrowid
    conn.close()
    return {"id": op_id, "status": "creada"}

def toggle_opinion(opinion_id: int, aprobada: int = None, destacada: int = None):
    conn = get_db()
    if aprobada is not None:
        conn.execute("UPDATE opiniones SET aprobada = ? WHERE id = ?", (aprobada, opinion_id))
    if destacada is not None:
        conn.execute("UPDATE opiniones SET destacada = ? WHERE id = ?", (destacada, opinion_id))
    conn.commit()
    conn.close()
    return {"id": opinion_id, "status": "actualizado"}

# --- PROMOS DEL DÍA / MES ---
def listar_promociones(solo_activas: bool = True):
    conn = get_db()
    if solo_activas:
        filas = conn.execute("SELECT * FROM promociones WHERE activa = 1 ORDER BY id DESC").fetchall()
    else:
        filas = conn.execute("SELECT * FROM promociones ORDER BY id DESC").fetchall()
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

# --- MÉTRICAS DEL DASHBOARD ---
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