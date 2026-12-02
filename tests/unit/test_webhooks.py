"""Firma de los avisos de Mercado Pago (T11).

Si la firma no se valida bien, cualquiera podría mandar un aviso falso de
"pago aprobado". Estas pruebas no llaman a Mercado Pago: calculan la firma
con el secreto de prueba que define tests/unit/base.py.
"""
import os
import time
import unittest

from tests.unit import base  # noqa: F401
from app import mp_webhooks

SECRETO = os.environ["MP_WEBHOOK_SECRET"]


def firmar(data_id, request_id, ts):
    v1 = mp_webhooks.calcular_firma(data_id, request_id, ts, SECRETO)
    return f"ts={ts},v1={v1}"


class ValidarFirmaTest(unittest.TestCase):
    def setUp(self):
        self.ts_ahora = str(int(time.time() * 1000))  # MP manda ts en milisegundos

    def test_firma_correcta(self):
        cabecera = firmar("123456", "req-1", self.ts_ahora)
        self.assertTrue(mp_webhooks.validar_firma(cabecera, "req-1", "123456"))

    def test_acepta_ts_en_segundos(self):
        ts = str(int(time.time()))
        cabecera = firmar("123456", "req-1", ts)
        self.assertTrue(mp_webhooks.validar_firma(cabecera, "req-1", "123456"))

    def test_id_alfanumerico_va_en_minusculas(self):
        # Los ids de Orders API tienen letras: MP los firma en minúsculas.
        cabecera = firmar("ORD01ABC", "req-1", self.ts_ahora)
        self.assertTrue(mp_webhooks.validar_firma(cabecera, "req-1", "ORD01ABC"))

    def test_firma_de_otro_pago_se_rechaza(self):
        # Una firma válida para el pago 111 no sirve para el pago 222.
        cabecera = firmar("111", "req-1", self.ts_ahora)
        self.assertFalse(mp_webhooks.validar_firma(cabecera, "req-1", "222"))

    def test_firma_con_otro_secreto_se_rechaza(self):
        v1 = mp_webhooks.calcular_firma("123456", "req-1", self.ts_ahora, "otro-secreto")
        self.assertFalse(mp_webhooks.validar_firma(f"ts={self.ts_ahora},v1={v1}", "req-1", "123456"))

    def test_aviso_viejo_se_rechaza(self):
        # Un aviso capturado hace una hora no se puede reenviar (replay).
        ts_viejo = str(int((time.time() - 3600) * 1000))
        cabecera = firmar("123456", "req-1", ts_viejo)
        self.assertFalse(mp_webhooks.validar_firma(cabecera, "req-1", "123456"))

    def test_datos_faltantes_se_rechazan(self):
        cabecera = firmar("123456", "req-1", self.ts_ahora)
        self.assertFalse(mp_webhooks.validar_firma(None, "req-1", "123456"))
        self.assertFalse(mp_webhooks.validar_firma(cabecera, None, "123456"))
        self.assertFalse(mp_webhooks.validar_firma(cabecera, "req-1", None))
        self.assertFalse(mp_webhooks.validar_firma("v1=algo", "req-1", "123456"))

    def test_sin_secreto_configurado_avisa(self):
        guardado = os.environ.pop("MP_WEBHOOK_SECRET")
        try:
            with self.assertRaises(mp_webhooks.WebhookNoConfigurado):
                mp_webhooks.validar_firma("ts=1,v1=x", "req-1", "123456")
        finally:
            os.environ["MP_WEBHOOK_SECRET"] = guardado


class ReferenciaPedidoTest(unittest.TestCase):
    def test_referencias_validas(self):
        self.assertEqual(mp_webhooks.extraer_pedido_id_de_referencia("pedido-42"), 42)
        self.assertEqual(mp_webhooks.extraer_pedido_id_de_referencia(" pedido-7 "), 7)

    def test_referencias_invalidas(self):
        for referencia in (None, "", "pedido-", "pedido-abc", "otra-42", "pedido-1-2", 42):
            with self.subTest(referencia=referencia):
                self.assertIsNone(mp_webhooks.extraer_pedido_id_de_referencia(referencia))


if __name__ == "__main__":
    unittest.main()
