"""Base común de las pruebas: cada prueba usa su propia base SQLite temporal.

Las variables de entorno se cargan ACÁ, antes de importar cualquier cosa de
`app`, por dos motivos:
- `app/database.py` lee DATABASE_PATH al importarse: así nunca se toca la base
  real (hilda_cafecito.db).
- `app/mp_qr.py` lee el archivo .env al importarse, pero sin pisar lo que ya
  está definido. Al definir antes un token y un secreto falsos, las pruebas
  nunca usan las credenciales reales de Mercado Pago, aunque exista el .env.
"""
import atexit
import os
import shutil
import sqlite3
import tempfile
import unittest

CARPETA_TEMPORAL = tempfile.mkdtemp(prefix="hilda-pruebas-")
# Al terminar la corrida se borra todo lo temporal, aunque alguna prueba falle.
atexit.register(shutil.rmtree, CARPETA_TEMPORAL, True)
os.environ["DATABASE_PATH"] = os.path.join(CARPETA_TEMPORAL, "inicial.db")
os.environ["MP_ACCESS_TOKEN"] = "TEST-TOKEN-FALSO-DE-LAS-PRUEBAS"
os.environ["MP_WEBHOOK_SECRET"] = "secreto-de-prueba"
os.environ["ADMIN_SEED_PASSWORD"] = "clave-de-las-pruebas"

from app import database  # noqa: E402  (tiene que ir después de las variables)


class PruebaConBase(unittest.TestCase):
    """Crea una base nueva y vacía para cada prueba y la borra al terminar.

    `get_db()` lee `database.DB_NAME` cada vez que abre una conexión, así que
    cambiar esa variable alcanza para que todo `crud.py` use la base temporal.
    """

    def setUp(self):
        descriptor, self.ruta_db = tempfile.mkstemp(suffix=".db", dir=CARPETA_TEMPORAL)
        os.close(descriptor)
        os.remove(self.ruta_db)  # crear_tablas() la crea de cero
        self._db_anterior = database.DB_NAME
        database.DB_NAME = self.ruta_db
        database.crear_tablas()

    def tearDown(self):
        database.DB_NAME = self._db_anterior
        if os.path.exists(self.ruta_db):
            os.remove(self.ruta_db)

    # --- Ayudas para armar datos de prueba con SQL directo ---

    def ejecutar(self, sql, parametros=()):
        conn = sqlite3.connect(self.ruta_db)
        try:
            cursor = conn.execute(sql, parametros)
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def consultar_uno(self, sql, parametros=()):
        conn = sqlite3.connect(self.ruta_db)
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute(sql, parametros).fetchone()
        finally:
            conn.close()

    def crear_producto(self, producto_id, precio, disponible=1, controla_stock=0, stock_actual=0):
        self.ejecutar(
            """
            INSERT INTO productos (id, nombre, categoria, precio, disponible, controla_stock, stock_actual)
            VALUES (?, ?, 'cafes', ?, ?, ?, ?)
            """,
            (producto_id, producto_id.replace("-", " ").title(), precio, disponible, controla_stock, stock_actual),
        )

    def crear_mesa(self, numero="1", activa=1):
        return self.ejecutar(
            "INSERT INTO mesas (numero, token, activa) VALUES (?, ?, ?)",
            (numero, f"token-mesa-{numero}", activa),
        )

    def crear_usuario(self, cupon_usado=0):
        return self.ejecutar(
            "INSERT INTO usuarios (nombre, email, password_hash, cupon_usado) VALUES (?, ?, 'x', ?)",
            ("Cliente de prueba", f"cliente{cupon_usado}@ejemplo.com", cupon_usado),
        )

