# Pruebas automáticas

Se corren desde la raíz del repo, antes de subir un cambio:

```
python -m unittest discover -s tests/unit -t .
```

Si todo está bien, al final dice `OK`. Si algo se rompió, dice `FAILED` y muestra qué prueba falló y por qué.

- Usan solo `unittest`, que viene con Python: no hay que instalar nada aparte de lo de `requirements.txt`.
- Cada prueba arma su propia base SQLite temporal y la borra al terminar. Nunca tocan `hilda_cafecito.db`.
- Nunca llaman a Mercado Pago: usan un token y un secreto falsos (ver `base.py`), aunque exista el `.env`.

| Archivo | Qué prueba |
|---|---|
| `base.py` | No es una prueba: prepara la base temporal y las variables de entorno |
| `test_precio_sugerido.py` | Precio sugerido y margen real (T15) |
| `test_webhooks.py` | Firma de los avisos de Mercado Pago y referencia `pedido-<id>` (T11) |
| `test_conexion.py` | Que la conexión siempre se cierre y que dos pedidos a la vez no vendan la última unidad dos veces (T20) |
| `test_pedidos.py` | Total calculado en el servidor, stock, cupón, mesas, estados del pedido y que un pago no se "despague" |

Cuando una ficha nueva cambia o agrega algo, suma sus pruebas en esta carpeta (por ejemplo, la T17 de permisos y la T19 de cobros).

Las pruebas de `tests/auditoria/` son otra cosa: scripts que usó Claude para auditar, que necesitan ajustar rutas para correr.
