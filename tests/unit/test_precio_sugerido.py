"""Precio sugerido y margen real (T15 y T15b).

Son funciones puras: no tocan la base, así que no necesitan PruebaConBase,
pero igual importamos `base` para que las variables de entorno estén listas.
"""
import unittest

from tests.unit import base  # noqa: F401
from app import crud


class PrecioSugeridoTest(unittest.TestCase):
    def test_ejemplo_de_la_ficha(self):
        # $1.200 de costo con 70% de margen: 1200 / 0,30 = $4.000 justo.
        self.assertEqual(crud.calcular_precio_sugerido(1200, 70), 4000)

    def test_redondea_hacia_arriba_a_100(self):
        # 1000 / 0,35 = 2857,14... -> se redondea para ARRIBA, a 2900.
        # Redondear para abajo dejaría el margen por debajo del objetivo.
        self.assertEqual(crud.calcular_precio_sugerido(1000, 65), 2900)

    def test_margen_cero_devuelve_el_costo_redondeado(self):
        self.assertEqual(crud.calcular_precio_sugerido(1250, 0), 1300)

    def test_sin_costo_no_sugiere_precio(self):
        self.assertEqual(crud.calcular_precio_sugerido(0, 70), 0)

    def test_margen_fuera_de_rango_es_error(self):
        # 100% dividiría por cero; más de 90% da precios absurdos.
        for margen in (-1, 91, 100):
            with self.subTest(margen=margen):
                with self.assertRaises(ValueError):
                    crud.calcular_precio_sugerido(1000, margen)


class MargenRealTest(unittest.TestCase):
    def test_margen_con_un_decimal(self):
        # (3600 - 1200) / 3600 = 66,666...% -> 66,7
        self.assertEqual(crud.calcular_margen_real(3600, 1200), 66.7)

    def test_sin_precio_o_sin_costo_devuelve_none(self):
        # Nunca inventamos un 100% de margen cuando falta un dato.
        self.assertIsNone(crud.calcular_margen_real(0, 1200))
        self.assertIsNone(crud.calcular_margen_real(3600, 0))
        self.assertIsNone(crud.calcular_margen_real(3600, None))

    def test_precio_por_debajo_del_costo_da_negativo(self):
        self.assertEqual(crud.calcular_margen_real(1000, 1200), -20.0)


if __name__ == "__main__":
    unittest.main()
