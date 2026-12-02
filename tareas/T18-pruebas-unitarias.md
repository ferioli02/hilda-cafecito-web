# T18: Pruebas automáticas que se corren desde el repo

**Asignada a:** Claude
**Cuándo:** ya. Solo crea archivos nuevos en `tests/unit/`, así que no choca con ninguna otra ficha.
**Antes de empezar:** leé `AGENTS.md`.

## Por qué

Las pruebas de `tests/auditoria/` esperan una copia del código en `/tmp/hilda_test_env`: sirven de referencia, pero nadie las puede correr con un comando. Como cada push a `main` se publica solo en Railway, hoy un error se descubre en el café. Queremos un comando que corra en segundos en la compu de Lucio y diga verde o rojo **antes** de subir. Además es la red de seguridad para la T19 y la T20, que mueven código de lugar.

## Reglas

- Solo `unittest` de la librería estándar: **nada para instalar** (regla 7 de `AGENTS.md`).
- Cada prueba usa una base temporal: `DATABASE_PATH` apunta a un archivo en `tempfile` **antes** de importar `app`, porque `app/database.py` lee esa variable al importarse. Nunca se toca `hilda_cafecito.db`.
- Nunca se llama a Mercado Pago de verdad: token falso y, si hace falta, se reemplaza la llamada HTTP.
- Se corre desde la raíz del repo con:

```
python -m unittest discover -s tests/unit -t .
```

## Archivos

- `tests/__init__.py` y `tests/unit/__init__.py` (vacíos, para que Python encuentre los módulos)
- `tests/unit/base.py`: prepara la base temporal y la variables de entorno
- `tests/unit/test_*.py`
- `tests/unit/README.md`: cómo se corren y qué cubren

## Qué cubrir (lo que ya existe hoy, sin cambiar código de la app)

1. **Precio sugerido (T15/T15b):** `calcular_precio_sugerido` y `calcular_margen_real` con los ejemplos de las fichas ($1.200 al 70% → $4.000; redondeo hacia arriba a $100; margen `None` sin precio).
2. **Firma de webhooks (T11):** `calcular_firma`, `validar_firma` (firma buena, mala, vencida, datos faltantes) y `extraer_pedido_id_de_referencia`.
3. **Pedidos:** `registrar_comanda` contra la base temporal: el total sale de la base y no del navegador, stock insuficiente, producto repetido en varios ítems, cupón, mesa inactiva.
4. **Estados del pedido:** transiciones válidas e inválidas y que cancelar devuelve el stock.
5. **Un pago confirmado no se "despaga":** `actualizar_estado_mp` no pisa `processed` salvo con `refunded`.

Las pruebas de permisos (T17), de cobros (T19) y de la carrera de stock (T20) las agrega cada una de esas fichas en esta misma carpeta.

## Resultado

**Hecha por Claude el 2/12/2026.**

Archivos nuevos: `tests/__init__.py`, `tests/unit/__init__.py`, `tests/unit/base.py`, `tests/unit/test_precio_sugerido.py`, `tests/unit/test_webhooks.py`, `tests/unit/test_pedidos.py`, `tests/unit/README.md`. No se tocó ningún archivo de `app/`.

- `base.py` define las variables de entorno antes de importar `app` (base temporal, token y secreto de Mercado Pago falsos) y le da a cada prueba una base SQLite nueva, cambiando `database.DB_NAME`.
- 34 pruebas: precio sugerido y margen (8), firma de webhooks y referencia (10), pedidos, estados y pagos (16).
- Cubre lo que pide la ficha, incluido el producto repetido para esquivar el stock y que un QR cancelado no pisa un pago.

Cómo se probó: `python -m unittest discover -s tests/unit -t .` sobre el código de `main` (commit d1a598c), con Python 3.13: 34 pruebas OK en unos 8 segundos (casi todo es bcrypt al crear el superadmin de cada base).

Nota: no se subió con un pull request, porque las reglas de `AGENTS.md` dicen que el git lo maneja Lucio. Los archivos se copiaron a la carpeta `hilda-app` para que entren en su próximo commit.
