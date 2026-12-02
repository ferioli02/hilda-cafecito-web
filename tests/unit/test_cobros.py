"""Reglas de cobro centralizadas en app/cobros.py (T19).

Prueba sin levantar servidor ni llamar a Mercado Pago: validación de pagos
aprobados, armado de ítems para QR y Checkout Pro, y flujo de iniciar_cobro_qr
con la base temporal de tests/unit/base.py.
"""
import os
import unittest
from unittest.mock import patch

from tests.unit import base
from app import cobros, crud, mp_cliente, mp_qr
from app.schemas import ItemPedidoInput, PedidoCreateSchema


class PagoCorrespondeAlPedidoTest(unittest.TestCase):
    def setUp(self):
        self.pedido = {"id": 42, "total": 5000}

    def test_monto_justo_y_referencia_correcta(self):
        pago = {"estado": "approved", "referencia": "pedido-42", "monto": 5000}
        self.assertTrue(cobros.pago_corresponde_al_pedido(pago, self.pedido))

    def test_monto_con_tolerancia_de_centavos(self):
        pago = {"estado": "approved", "referencia": "pedido-42", "monto": 5000.004}
        self.assertTrue(cobros.pago_corresponde_al_pedido(pago, self.pedido))

    def test_un_peso_menos_se_rechaza(self):
        pago = {"estado": "approved", "referencia": "pedido-42", "monto": 4999}
        self.assertFalse(cobros.pago_corresponde_al_pedido(pago, self.pedido))

    def test_referencia_de_otro_pedido_se_rechaza(self):
        pago = {"estado": "approved", "referencia": "pedido-99", "monto": 5000}
        self.assertFalse(cobros.pago_corresponde_al_pedido(pago, self.pedido))

    def test_booleano_como_monto_se_rechaza(self):
        # En Python True == 1: un pedido de $1 jamás puede aceptarse con monto=True.
        pedido_un_peso = {"id": 7, "total": 1}
        pago = {"estado": "approved", "referencia": "pedido-7", "monto": True}
        self.assertFalse(cobros.pago_corresponde_al_pedido(pago, pedido_un_peso))

    def test_estado_pending_se_rechaza(self):
        pago = {"estado": "pending", "referencia": "pedido-42", "monto": 5000}
        self.assertFalse(cobros.pago_corresponde_al_pedido(pago, self.pedido))


class ArmarItemsTest(unittest.TestCase):
    def setUp(self):
        self.items = [
            {"producto_id": "espresso", "nombre_item": "Espresso", "cantidad": 2, "precio_unitario": 3000},
            {"producto_id": "medialuna", "nombre_item": "Medialuna", "cantidad": 1, "precio_unitario": 2000},
        ]

    def test_qr_cuando_la_suma_coincide(self):
        pedido = {"id": 10, "total": 8000}
        resultado = cobros.armar_items_qr(pedido, self.items)
        self.assertEqual(
            resultado,
            [
                {
                    "title": "Espresso",
                    "unit_price": "3000.00",
                    "quantity": 2,
                    "unit_measure": "unit",
                    "external_code": "espresso",
                },
                {
                    "title": "Medialuna",
                    "unit_price": "2000.00",
                    "quantity": 1,
                    "unit_measure": "unit",
                    "external_code": "medialuna",
                },
            ],
        )

    def test_qr_con_cupon_que_no_coincide_usa_un_solo_item(self):
        # 10% de descuento sobre $8.000 = $7.200 -> no coincide con la suma de ítems.
        pedido = {"id": 10, "total": 7200}
        resultado = cobros.armar_items_qr(pedido, self.items)
        self.assertEqual(
            resultado,
            [
                {
                    "title": "Pedido #10",
                    "unit_price": "7200.00",
                    "quantity": 1,
                    "unit_measure": "unit",
                    "external_code": "pedido-10",
                }
            ],
        )

    def test_qr_sin_items_usa_un_solo_item(self):
        pedido = {"id": 10, "total": 5000}
        resultado = cobros.armar_items_qr(pedido, [])
        self.assertEqual(
            resultado,
            [
                {
                    "title": "Pedido #10",
                    "unit_price": "5000.00",
                    "quantity": 1,
                    "unit_measure": "unit",
                    "external_code": "pedido-10",
                }
            ],
        )

    def test_checkout_cuando_la_suma_coincide(self):
        pedido = {"id": 10, "total": 8000}
        resultado = cobros.armar_items_checkout(pedido, self.items)
        self.assertEqual(
            resultado,
            [
                {
                    "title": "Espresso",
                    "quantity": 2,
                    "unit_price": 3000,
                    "currency_id": "ARS",
                },
                {
                    "title": "Medialuna",
                    "quantity": 1,
                    "unit_price": 2000,
                    "currency_id": "ARS",
                },
            ],
        )

    def test_checkout_con_cupon_que_no_coincide_usa_un_solo_item(self):
        pedido = {"id": 10, "total": 7200}
        resultado = cobros.armar_items_checkout(pedido, self.items)
        self.assertEqual(
            resultado,
            [
                {
                    "title": "Pedido #10",
                    "quantity": 1,
                    "unit_price": 7200,
                    "currency_id": "ARS",
                }
            ],
        )

    def test_checkout_sin_items_usa_un_solo_item(self):
        pedido = {"id": 10, "total": 5000}
        resultado = cobros.armar_items_checkout(pedido, [])
        self.assertEqual(
            resultado,
            [
                {
                    "title": "Pedido #10",
                    "quantity": 1,
                    "unit_price": 5000,
                    "currency_id": "ARS",
                }
            ],
        )


class IniciarCobroQrTest(base.PruebaConBase):
    def _crear_pedido_prueba(self):
        self.crear_producto("flat-white", 5000)
        res = crud.registrar_comanda(
            PedidoCreateSchema(
                cliente_nombre="Lucio",
                tiempo_retiro="En el local",
                medio_pago="Mercado Pago QR",
                total=5000,
                items=[
                    ItemPedidoInput(
                        producto_id="flat-white",
                        nombre_item="Flat White",
                        cantidad=1,
                        precio_unitario=5000,
                    )
                ],
            )
        )
        return res["pedido_id"]

    def test_reexportacion_de_excepciones_en_mp_qr(self):
        self.assertIs(mp_qr.MercadoPagoError, mp_cliente.MercadoPagoError)
        self.assertIs(mp_qr.MercadoPagoNoConfigurado, mp_cliente.MercadoPagoNoConfigurado)

    def test_pedido_inexistente_lanza_excepcion(self):
        with self.assertRaises(cobros.PedidoNoEncontrado):
            cobros.iniciar_cobro_qr(9999)

    def test_pedido_ya_pagado_lanza_excepcion(self):
        pedido_id = self._crear_pedido_prueba()
        crud.guardar_pago_checkout(pedido_id, "pay-123")
        with self.assertRaises(cobros.PedidoYaPagado):
            cobros.iniciar_cobro_qr(pedido_id)

    def test_sin_access_token_lanza_no_configurado(self):
        pedido_id = self._crear_pedido_prueba()
        guardado = os.environ.pop("MP_ACCESS_TOKEN", None)
        try:
            with self.assertRaises(mp_cliente.MercadoPagoNoConfigurado):
                cobros.iniciar_cobro_qr(pedido_id)
        finally:
            if guardado is not None:
                os.environ["MP_ACCESS_TOKEN"] = guardado

    def test_flujo_ok_guarda_order_y_devuelve_qr(self):
        pedido_id = self._crear_pedido_prueba()
        orden_falsa = {
            "order_id": "ORD-TEST-1",
            "estado": "created",
            "qr_data": "000201010212...",
        }
        with patch("app.mp_qr.crear_orden_qr", return_value=orden_falsa) as mock_crear:
            res = cobros.iniciar_cobro_qr(pedido_id)

        self.assertEqual(res, orden_falsa)
        mock_crear.assert_called_once()
        kwargs = mock_crear.call_args.kwargs
        self.assertEqual(kwargs["referencia"], f"pedido-{pedido_id}")
        self.assertEqual(kwargs["monto"], 5000)

        pedido_en_db = crud.obtener_pedido_para_cobro(pedido_id)
        self.assertEqual(pedido_en_db["mp_order_id"], "ORD-TEST-1")
        self.assertEqual(pedido_en_db["mp_estado"], "created")


if __name__ == "__main__":
    unittest.main()
