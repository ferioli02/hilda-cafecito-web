import sqlite3
import os
import hashlib
import bcrypt
import shutil
import logging
from datetime import datetime

logger = logging.getLogger("hilda")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_NAME = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "hilda_cafecito.db"))

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def hash_pass(password: str) -> str:
    """Hash con salt automático (bcrypt genera y guarda la salt dentro del propio hash)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def es_hash_sha256_sin_salt(hash_guardado: str) -> bool:
    """Los hashes viejos (antes de agregar salt) son SHA-256 sin salt: siempre
    64 caracteres hexadecimales. Los de bcrypt empiezan con '$2b$' y miden 60."""
    return len(hash_guardado) == 64 and all(c in "0123456789abcdef" for c in hash_guardado.lower())

def verificar_password(password: str, hash_guardado: str) -> bool:
    if es_hash_sha256_sin_salt(hash_guardado):
        return hashlib.sha256(password.encode("utf-8")).hexdigest() == hash_guardado
    return bcrypt.checkpw(password.encode("utf-8"), hash_guardado.encode("utf-8"))

def migrar_columnas_faltantes(conn):
    columnas_esperadas = {
        "usuarios": {
            "cupon_bienvenida": "TEXT DEFAULT 'HILDA-BIENVENIDA-10'",
            "cupon_usado": "INTEGER DEFAULT 0",
        },
        "pedidos": {
            "usuario_id": "INTEGER",
            "fecha_confirmado": "TIMESTAMP",
            "fecha_entregado": "TIMESTAMP",
            "cupon_aplicado": "INTEGER DEFAULT 0",
            "cierre_id": "INTEGER",
            "mesa_id": "INTEGER",
            "mp_order_id": "TEXT",
            "mp_estado": "TEXT",
        },
        "productos": {
            "controla_stock": "INTEGER DEFAULT 0",
            "stock_actual": "INTEGER DEFAULT 0",
            "stock_minimo": "INTEGER DEFAULT 5",
        },
    }
    for tabla, columnas in columnas_esperadas.items():
        existentes = {fila["name"] for fila in conn.execute(f"PRAGMA table_info({tabla})")}
        for columna, definicion in columnas.items():
            if columna not in existentes:
                try:
                    conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion}")
                    logger.info(f"Migración: agregada columna '{columna}' a '{tabla}'")
                except sqlite3.OperationalError as e:
                    if "duplicate column name" not in str(e):
                        raise

def rotar_password_admin_si_es_default(conn):
    hash_password_vieja = hashlib.sha256("hilda2026".encode("utf-8")).hexdigest()
    fila = conn.execute("SELECT password_hash FROM empleados WHERE id = 1").fetchone()
    if fila and fila["password_hash"] == hash_password_vieja:
        nueva_password = os.environ.get("ADMIN_SEED_PASSWORD", "hilda-local-2026")
        nuevo_hash = hash_pass(nueva_password)
        conn.execute("UPDATE empleados SET password_hash = ? WHERE id = 1", (nuevo_hash,))
        logger.info("Seguridad: contraseña del superadmin rotada desde ADMIN_SEED_PASSWORD")

def crear_tablas():
    conn = get_db()
    cursor = conn.cursor()

    # 1. TABLA: EMPLEADOS Y ADMINISTRADORES (Roles y Permisos)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS empleados (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        usuario TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        rol TEXT NOT NULL, -- 'superadmin' o 'empleado'
        permiso_stock INTEGER DEFAULT 1,
        permiso_precios INTEGER DEFAULT 0,
        permiso_metricas INTEGER DEFAULT 0,
        permiso_resenas INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 2. PRODUCTOS
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS productos (
        id TEXT PRIMARY KEY,
        nombre TEXT NOT NULL,
        categoria TEXT NOT NULL,
        precio INTEGER NOT NULL,
        badge TEXT DEFAULT 'Especialidad',
        descripcion TEXT,
        imagen_url TEXT,
        disponible INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 3. USUARIOS (Clientes)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        telefono TEXT,
        cupon_bienvenida TEXT DEFAULT 'HILDA-BIENVENIDA-10',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 4. PEDIDOS
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pedidos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER,
        cliente_nombre TEXT NOT NULL,
        tiempo_retiro TEXT NOT NULL,
        medio_pago TEXT NOT NULL,
        total INTEGER NOT NULL,
        notas TEXT,
        estado TEXT DEFAULT 'pendiente',
        mp_order_id TEXT,
        mp_estado TEXT,
        fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
    );
    """)

    # 5. ITEMS DEL PEDIDO
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pedido_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pedido_id INTEGER NOT NULL,
        producto_id TEXT NOT NULL,
        nombre_item TEXT NOT NULL,
        cantidad INTEGER NOT NULL,
        precio_unitario INTEGER NOT NULL,
        FOREIGN KEY (pedido_id) REFERENCES pedidos(id) ON DELETE CASCADE,
        FOREIGN KEY (producto_id) REFERENCES productos(id)
    );
    """)

    # 6. OPINIONES (con respuesta oficial verificada)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS opiniones (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER,
        cliente_nombre TEXT NOT NULL,
        calificacion INTEGER NOT NULL CHECK(calificacion >= 1 AND calificacion <= 5),
        comentario TEXT NOT NULL,
        respuesta_oficial TEXT,
        respondido_por TEXT,
        fecha_respuesta TIMESTAMP,
        aprobada INTEGER DEFAULT 1,
        destacada INTEGER DEFAULT 0,
        fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
    );
    """)

    # 7. PROMOS
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS promociones (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        titulo TEXT NOT NULL,
        descripcion TEXT NOT NULL,
        descuento_texto TEXT,
        activa INTEGER DEFAULT 1,
        fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 8. SESIONES (tokens de login del panel admin)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sesiones (
        token TEXT PRIMARY KEY,
        empleado_id INTEGER NOT NULL,
        rol TEXT NOT NULL,
        creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (empleado_id) REFERENCES empleados(id) ON DELETE CASCADE
    );
    """)

    # 9. CIERRES DE CAJA (un registro por turno/día, no solo el acumulado en vivo)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cierres_caja (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha_apertura TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        fecha_cierre TIMESTAMP,
        estado TEXT DEFAULT 'abierto', -- 'abierto' | 'cerrado'
        empleado_apertura_id INTEGER,
        empleado_cierre_id INTEGER,
        total_pedidos INTEGER,
        total_ingresos INTEGER,
        por_medio_pago TEXT, -- JSON: {"Efectivo": 1000, "Mercado Pago": 500, ...}
        notas TEXT,
        FOREIGN KEY (empleado_apertura_id) REFERENCES empleados(id) ON DELETE SET NULL,
        FOREIGN KEY (empleado_cierre_id) REFERENCES empleados(id) ON DELETE SET NULL
    );
    """)

    # 10. MESAS (QR por mesa: el token es el secreto que va en la URL del QR,
    # así nadie puede "ser" la mesa 5 sin haber escaneado el papel físico)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mesas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero TEXT UNIQUE NOT NULL,
        token TEXT UNIQUE NOT NULL,
        activa INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # Creamos el Superadmin inicial por defecto
    pwd_superadmin_default = os.environ.get("ADMIN_SEED_PASSWORD", "hilda-local-2026")
    pwd_superadmin = hash_pass(pwd_superadmin_default)
    cursor.execute("""
        INSERT OR IGNORE INTO empleados (id, nombre, usuario, password_hash, rol, permiso_stock, permiso_precios, permiso_metricas, permiso_resenas)
        VALUES (1, 'Dueño / Super Admin', 'admin', ?, 'superadmin', 1, 1, 1, 1);
    """, (pwd_superadmin,))

    migrar_columnas_faltantes(conn)
    rotar_password_admin_si_es_default(conn)

    conn.commit()
    conn.close()
    logger.info("Base de datos y tablas SQL actualizadas exitosamente.")

def respaldar_base():
    """Copia la base SQLite a hilda-app/backups/ con fecha y hora en el nombre.
    Se llama al arrancar el servidor y después periódicamente (ver main.py).
    Guarda solo los últimos MAX_BACKUPS para no llenar el disco con el tiempo."""
    if not os.path.exists(DB_NAME):
        return
    carpeta_backups = os.path.join(BASE_DIR, "backups")
    os.makedirs(carpeta_backups, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = os.path.join(carpeta_backups, f"hilda_cafecito_{timestamp}.db")
    try:
        shutil.copy2(DB_NAME, destino)
        logger.info(f"Backup de la base creado: {destino}")
    except OSError as e:
        logger.warning(f"No se pudo crear el backup de la base: {e}")
        return

    MAX_BACKUPS = 14
    backups = sorted(
        f for f in os.listdir(carpeta_backups)
        if f.startswith("hilda_cafecito_") and f.endswith(".db")
    )
    for viejo in backups[:-MAX_BACKUPS]:
        try:
            os.remove(os.path.join(carpeta_backups, viejo))
        except OSError:
            pass

if __name__ == "__main__":
    crear_tablas()