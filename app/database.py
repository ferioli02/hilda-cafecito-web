import sqlite3
import os
import hashlib
import bcrypt
import shutil
import logging
from contextlib import contextmanager
from datetime import datetime

logger = logging.getLogger("hilda")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_NAME = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "hilda_cafecito.db"))
PASSWORD_DESARROLLO_DEFAULT = "hilda-local-2026"

# Márgenes objetivo iniciales sugeridos para las categorías del menú.
# Se siembran con INSERT OR IGNORE al arrancar; si el dueño cambia uno o lo
# deja en NULL (para heredar el margen general), los arranques siguientes no lo pisan.
MARGENES_CATEGORIA_INICIALES = {
    "cafes": 80,
    "frios": 75,
    "dulce": 68,
    "salado": 62,
}

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

@contextmanager
def conexion():
    """Abre una conexión para usar con `with conexion() as conn:`.

    Antes, cada función abría la base con get_db() y la cerraba a mano con
    conn.close(). Si una consulta fallaba en el medio, ese close() no llegaba a
    ejecutarse y la conexión quedaba abierta, lo que con el tiempo puede dejar
    la base trabada ("database is locked"). Acá el `finally` la cierra pase lo
    que pase, y si algo falla se deshace todo lo que se escribió a medias
    (rollback), así nunca queda guardado un pedido sin sus ítems, por ejemplo.

    get_db() sigue existiendo para quien necesite manejar la conexión a mano
    (crear_tablas, el script de importar la carta, las migraciones).
    """
    conn = get_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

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
            "mp_payment_id": "TEXT",
        },
        "productos": {
            "controla_stock": "INTEGER DEFAULT 0",
            "stock_actual": "INTEGER DEFAULT 0",
            "stock_minimo": "INTEGER DEFAULT 5",
        },
        "costos_productos": {
            "precio_referencia": "INTEGER",
        },
    }
    for tabla, columnas in columnas_esperadas.items():
        existentes = {fila["name"] for fila in conn.execute(f"PRAGMA table_info({tabla})")}
        if not existentes:
            continue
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
    if not fila:
        return

    admin_seed = os.environ.get("ADMIN_SEED_PASSWORD", "")
    # Caso 1: migración desde la contraseña inicial vieja (hash SHA-256 sin salt).
    if fila["password_hash"] == hash_password_vieja:
        nueva_password = admin_seed or PASSWORD_DESARROLLO_DEFAULT
        nuevo_hash = hash_pass(nueva_password)
        conn.execute("UPDATE empleados SET password_hash = ? WHERE id = 1", (nuevo_hash,))
        logger.info("Seguridad: contraseña del superadmin rotada desde ADMIN_SEED_PASSWORD")
        return

    # Caso 2: si en producción se arrancó con la contraseña de desarrollo y luego
    # se configura ADMIN_SEED_PASSWORD con otra clave, la rotamos automáticamente.
    if (
        admin_seed
        and admin_seed != PASSWORD_DESARROLLO_DEFAULT
        and verificar_password(PASSWORD_DESARROLLO_DEFAULT, fila["password_hash"])
    ):
        nuevo_hash = hash_pass(admin_seed)
        conn.execute("UPDATE empleados SET password_hash = ? WHERE id = 1", (nuevo_hash,))
        logger.info("Seguridad: contraseña de desarrollo del superadmin rotada desde ADMIN_SEED_PASSWORD")

def superadmin_usa_password_desarrollo() -> bool:
    """Devuelve True si el superadmin (id 1) todavía tiene la contraseña de desarrollo."""
    conn = get_db()
    fila = conn.execute("SELECT password_hash FROM empleados WHERE id = 1").fetchone()
    conn.close()
    if not fila:
        return False
    return verificar_password(PASSWORD_DESARROLLO_DEFAULT, fila["password_hash"])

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
        mp_payment_id TEXT,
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

    # 11. COSTOS DE PRODUCTOS (tabla aparte, no columnas en productos)
    # GET /api/productos es público (lo usa el menú de los clientes) y devuelve
    # p.*. Si el costo estuviera en productos, cualquiera vería cuánto cuesta
    # hacer cada ítem. En una tabla aparte, el menú público no cambia y los
    # costos solo salen por endpoints protegidos del panel.
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS costos_productos (
        producto_id TEXT PRIMARY KEY,
        costo INTEGER NOT NULL DEFAULT 0,
        margen_objetivo INTEGER,          -- NULL = usar el margen de la categoría o el general
        precio_referencia INTEGER,        -- NULL = sin precio de referencia cargado
        actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (producto_id) REFERENCES productos(id) ON DELETE CASCADE
    );
    """)

    # 12. CONFIGURACIÓN DEL NEGOCIO
    # Tabla clave-valor para ajustes que se editan desde el panel (como el
    # margen objetivo general), evitando crear una tabla nueva por cada ajuste.
    # No sembramos filas acá: si falta una clave, la app usa su constante de respaldo.
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS configuracion (
        clave TEXT PRIMARY KEY,
        valor TEXT NOT NULL,
        actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 13. MÁRGENES OBJETIVO POR CATEGORÍA
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS margenes_categoria (
        categoria TEXT PRIMARY KEY,
        margen INTEGER,                   -- NULL = usar el margen general
        actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # INSERT OR IGNORE no pisa un margen que ya se editó desde el panel.
    # Además, para "sacarle" el margen a una categoría guardamos margen = NULL
    # en vez de borrar la fila, así el próximo arranque no vuelve a cargarlo.
    for categoria, margen in MARGENES_CATEGORIA_INICIALES.items():
        cursor.execute(
            "INSERT OR IGNORE INTO margenes_categoria (categoria, margen) VALUES (?, ?)",
            (categoria, margen),
        )

    # Creamos el Superadmin inicial por defecto
    pwd_superadmin_default = os.environ.get("ADMIN_SEED_PASSWORD") or PASSWORD_DESARROLLO_DEFAULT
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

def obtener_carpeta_backups() -> str:
    """Usa BACKUPS_DIR si está definida; si no, una carpeta 'backups' al lado de
    la base (en Railway queda dentro del volumen /data y en local sigue en hilda-app/backups)."""
    backups_dir = os.environ.get("BACKUPS_DIR", "").strip()
    if backups_dir:
        return backups_dir
    return os.path.join(os.path.dirname(os.path.abspath(DB_NAME)), "backups")

def respaldar_base():
    """Copia la base SQLite a la carpeta de backups configurada con fecha y hora.
    Se llama al arrancar el servidor y después periódicamente (ver main.py).
    Guarda solo los últimos MAX_BACKUPS para no llenar el disco con el tiempo."""
    if not os.path.exists(DB_NAME):
        return
    carpeta_backups = obtener_carpeta_backups()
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