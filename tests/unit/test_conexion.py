"""T20: conexiones que siempre se cierran y pedidos de a uno por vez."""
import threading
import unittest

from tests.unit.base import PruebaConBase
from tests.unit.test_pedidos import armar_pedido
from app import crud, database


class UltimaMedialunaTest(PruebaConBase):
    def test_dos_pedidos_a_la_vez_por_la_ultima_unidad(self):
        # Queda una sola medialuna y dos clientes la piden en el mismo instante.
        # La barrera hace que los dos hilos arranquen juntos; sin BEGIN IMMEDIATE
        # los dos podían leer "queda 1" y los dos salían confirmados.
        self.crear_producto("medialuna", 1200, controla_stock=1, stock_actual=1)
        barrera = threading.Barrier(2)
        resultados = []

        def pedir():
            barrera.wait()
            resultados.append(crud.registrar_comanda(armar_pedido([("medialuna", 1)])))

        hilos = [threading.Thread(target=pedir) for _ in range(2)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()

        estados = sorted(r["status"] for r in resultados)
        self.assertEqual(estados, ["error", "ok"])
        self.assertEqual(self.consultar_uno("SELECT COUNT(*) AS n FROM pedidos")["n"], 1)
        prod = self.consultar_uno("SELECT stock_actual FROM productos WHERE id = 'medialuna'")
        self.assertEqual(prod["stock_actual"], 0)

    def test_muchos_pedidos_a_la_vez_nunca_venden_de_mas(self):
        self.crear_producto("medialuna", 1200, controla_stock=1, stock_actual=3)
        barrera = threading.Barrier(8)
        resultados = []

        def pedir():
            barrera.wait()
            resultados.append(crud.registrar_comanda(armar_pedido([("medialuna", 1)])))

        hilos = [threading.Thread(target=pedir) for _ in range(8)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()

        self.assertEqual(sum(r["status"] == "ok" for r in resultados), 3)
        prod = self.consultar_uno("SELECT stock_actual FROM productos WHERE id = 'medialuna'")
        self.assertEqual(prod["stock_actual"], 0)


class ConexionTest(PruebaConBase):
    def test_si_algo_falla_no_queda_nada_a_medias(self):
        with self.assertRaises(RuntimeError):
            with database.conexion() as conn:
                conn.execute(
                    "INSERT INTO mesas (numero, token) VALUES ('99', 'token-99')"
                )
                raise RuntimeError("falla en el medio")
        fila = self.consultar_uno("SELECT COUNT(*) AS n FROM mesas WHERE numero = '99'")
        self.assertEqual(fila["n"], 0)

    def test_al_salir_guarda_los_cambios(self):
        with database.conexion() as conn:
            conn.execute("INSERT INTO mesas (numero, token) VALUES ('98', 'token-98')")
        fila = self.consultar_uno("SELECT COUNT(*) AS n FROM mesas WHERE numero = '98'")
        self.assertEqual(fila["n"], 1)

    def test_el_resto_del_crud_sigue_andando(self):
        # Recorrido corto por funciones de varias secciones que pasaron al `with`.
        mesa = crud.crear_mesa("5")
        self.assertEqual(mesa["numero"], "5")
        self.assertIsNone(crud.crear_mesa("5"))  # repetida
        self.assertTrue(crud.regenerar_token_mesa(mesa["id"])["token"] != mesa["token"])
        caja = crud.abrir_caja(1)
        self.assertEqual(caja["estado"], "abierto")
        self.assertIsNone(crud.abrir_caja(1))  # ya hay una abierta
        self.crear_producto("espresso", 2500)
        crud.registrar_comanda(armar_pedido([("espresso", 2)]))
        self.assertEqual(crud.estado_caja_actual()["total_ingresos"], 5000)
        cerrada = crud.cerrar_caja(1, "fin del turno")
        self.assertEqual(cerrada["total_ingresos"], 5000)
        self.assertEqual(crud.guardar_margen_general(65), 65)
        fila = crud.guardar_costo_producto("espresso", 1000, None)
        # espresso está en "cafes", que arranca con margen 80%: 1000 / 0,20 = 5000.
        self.assertEqual(fila["precio_sugerido"], 5000)
        self.assertEqual(crud.aplicar_precio_sugerido("espresso")["precio"], 5000)
        self.assertEqual(crud.obtener_producto_por_id("espresso")["precio"], 5000)
        empleado = crud.autenticar_empleado("admin", "clave-de-las-pruebas")
        self.assertEqual(empleado["rol"], "superadmin")
        token = crud.crear_sesion(empleado["id"], empleado["rol"])
        self.assertEqual(crud.obtener_empleado_por_token(token)["usuario"], "admin")


if __name__ == "__main__":
    unittest.main()
