"""Pedidos: el servidor recalcula todo y cuida el stock.

Regla 1 de AGENTS.md: precios, totales y montos se calculan en el servidor.
Estas pruebas mandan pedidos "tramposos" (total o precio inventado, el mismo
producto repetido para esquivar el stock) y revisan que la base guarde lo real.
"""
import unittest

from tests.unit.base import PruebaConBase
from app import crud
from app.schemas import PedidoCreateSchema


def armar_pedido(items, **extra):
    datos = {
        "cliente_nombre": "Ana",
        "tiempo_retiro": "ahora",
        "medio_pago": "efectivo",
        "total": 1,  # el navegador puede mandar cualquier cosa: se ignora
        "items": [
            {"producto_id": pid, "nombre_item": "lo que sea", "cantidad": cant, "precio_unitario": 1}
            for pid, cant in items
        ],
    }
    datos.update(extra)
    return PedidoCreateSchema(**datos)


class RegistrarComandaTest(PruebaConBase):
    def setUp(self):
        super().setUp()
        self.crear_producto("espresso", 2500)
        self.crear_producto("medialuna", 1200, controla_stock=1, stock_actual=3)

    def test_total_y_precios_salen_de_la_base(self):
        resultado = crud.registrar_comanda(armar_pedido([("espresso", 2), ("medialuna", 1)]))
        self.assertEqual(resultado["status"], "ok")
        self.assertEqual(resultado["total"], 2 * 2500 + 1200)
        item = self.consultar_uno(
            "SELECT nombre_item, precio_unitario FROM pedido_items WHERE producto_id = 'espresso'"
        )
        self.assertEqual(item["precio_unitario"], 2500)
        self.assertEqual(item["nombre_item"], "Espresso")

    def test_descuenta_stock_y_agota_en_cero(self):
        crud.registrar_comanda(armar_pedido([("medialuna", 3)]))
        prod = self.consultar_uno("SELECT stock_actual, disponible FROM productos WHERE id = 'medialuna'")
        self.assertEqual(prod["stock_actual"], 0)
        self.assertEqual(prod["disponible"], 0)

    def test_sin_stock_suficiente_no_guarda_nada(self):
        resultado = crud.registrar_comanda(armar_pedido([("medialuna", 4)]))
        self.assertEqual(resultado["status"], "error")
        self.assertIn("stock", resultado["message"])
        self.assertEqual(self.consultar_uno("SELECT COUNT(*) AS n FROM pedidos")["n"], 0)

    def test_mismo_producto_repetido_no_esquiva_el_stock(self):
        # 2 + 2 = 4 medialunas, pero quedan 3: cada ítem por separado pasaría.
        resultado = crud.registrar_comanda(armar_pedido([("medialuna", 2), ("medialuna", 2)]))
        self.assertEqual(resultado["status"], "error")

    def test_producto_inexistente_o_agotado(self):
        self.crear_producto("tostado", 5000, disponible=0)
        self.assertEqual(crud.registrar_comanda(armar_pedido([("no-existe", 1)]))["status"], "error")
        self.assertEqual(crud.registrar_comanda(armar_pedido([("tostado", 1)]))["status"], "error")

    def test_cupon_descuenta_10_y_se_usa_una_sola_vez(self):
        usuario_id = self.crear_usuario()
        pedido = armar_pedido([("espresso", 1)], aplica_cupon=True, usuario_id=usuario_id)
        resultado = crud.registrar_comanda(pedido)
        self.assertEqual(resultado["total"], 2250)  # 2500 menos 10%
        segundo = crud.registrar_comanda(pedido)
        self.assertEqual(segundo["status"], "error")

    def test_cupon_sin_sesion_se_rechaza(self):
        resultado = crud.registrar_comanda(armar_pedido([("espresso", 1)], aplica_cupon=True))
        self.assertEqual(resultado["status"], "error")

    def test_mesa_inactiva_se_rechaza(self):
        mesa_activa = self.crear_mesa("1")
        mesa_inactiva = self.crear_mesa("2", activa=0)
        ok = crud.registrar_comanda(armar_pedido([("espresso", 1)], mesa_id=mesa_activa))
        self.assertEqual(ok["status"], "ok")
        mal = crud.registrar_comanda(armar_pedido([("espresso", 1)], mesa_id=mesa_inactiva))
        self.assertEqual(mal["status"], "error")


class EstadoPedidoTest(PruebaConBase):
    def setUp(self):
        super().setUp()
        self.crear_producto("medialuna", 1200, controla_stock=1, stock_actual=2)
        self.pedido_id = crud.registrar_comanda(armar_pedido([("medialuna", 2)]))["pedido_id"]

    def test_camino_normal(self):
        for estado in ("en_preparacion", "listo", "entregado"):
            pedido = crud.actualizar_estado_pedido(self.pedido_id, estado)
            self.assertEqual(pedido["estado"], estado)

    def test_saltos_no_permitidos(self):
        with self.assertRaises(ValueError):
            crud.actualizar_estado_pedido(self.pedido_id, "entregado")
        crud.actualizar_estado_pedido(self.pedido_id, "cancelado")
        with self.assertRaises(ValueError):
            crud.actualizar_estado_pedido(self.pedido_id, "en_preparacion")

    def test_cancelar_devuelve_el_stock(self):
        crud.actualizar_estado_pedido(self.pedido_id, "cancelado")
        prod = self.consultar_uno("SELECT stock_actual, disponible FROM productos WHERE id = 'medialuna'")
        self.assertEqual(prod["stock_actual"], 2)
        self.assertEqual(prod["disponible"], 1)

    def test_no_se_cancela_un_pedido_pagado(self):
        crud.actualizar_estado_mp(self.pedido_id, "processed")
        with self.assertRaises(ValueError):
            crud.actualizar_estado_pedido(self.pedido_id, "cancelado")

    def test_pedido_inexistente(self):
        self.assertIsNone(crud.actualizar_estado_pedido(9999, "cancelado"))


class EstadoMercadoPagoTest(PruebaConBase):
    """Un pedido pagado ('processed') nunca se "despaga" por un aviso tardío."""

    def setUp(self):
        super().setUp()
        self.crear_producto("espresso", 2500)
        self.pedido_id = crud.registrar_comanda(armar_pedido([("espresso", 1)]))["pedido_id"]

    def estado(self):
        return crud.obtener_pedido_para_cobro(self.pedido_id)["mp_estado"]

    def test_un_qr_cancelado_no_pisa_un_pago(self):
        crud.actualizar_estado_mp(self.pedido_id, "processed")
        crud.actualizar_estado_mp(self.pedido_id, "canceled")
        self.assertEqual(self.estado(), "processed")

    def test_una_devolucion_si_cambia_el_estado(self):
        crud.actualizar_estado_mp(self.pedido_id, "processed")
        crud.actualizar_estado_mp(self.pedido_id, "refunded")
        self.assertEqual(self.estado(), "refunded")

    def test_pago_desde_la_mesa_queda_como_processed(self):
        crud.guardar_pago_checkout(self.pedido_id, 123456789)
        pedido = crud.obtener_pedido_para_cobro(self.pedido_id)
        self.assertEqual(pedido["mp_estado"], "processed")


if __name__ == "__main__":
    unittest.main()
