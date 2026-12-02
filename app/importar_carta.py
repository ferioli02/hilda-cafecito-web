import argparse
import csv
import os
import re
import sys

from app.database import DB_NAME, crear_tablas, get_db, respaldar_base

CATEGORIAS_VALIDAS = {"cafes", "frios", "dulce", "salado", "flores"}
PATRON_ID = re.compile(r"^[a-z0-9-]+$")

# Valores por defecto para productos nuevos (S2): el dueño carga foto real y
# descripción después desde el panel de administración.
FOTO_POR_DEFECTO = (
    "https://images.unsplash.com/photo-1510591509098-f4fdc6d0ff04"
    "?auto=format&fit=crop&w=800&q=80"
)
BADGE_POR_DEFECTO = "Especialidad"

# Margen objetivo inicial para productos de reventa (S3), igual que en el manual.
MARGEN_REVENTA = 45

COLUMNAS_OBLIGATORIAS = {
    "importar",
    "id",
    "nombre",
    "categoria",
    "precio",
    "disponible",
    "reventa",
}


def formatear_pesos(valor: int) -> str:
    return f"${valor:,}".replace(",", ".")


def leer_y_validar_csv(ruta_csv: str):
    """Lee el CSV completo y valida todas las filas con importar = si antes de
    tocar la base. Si hay errores, devuelve la lista entera para mostrarlos juntos."""
    filas_validas = []
    ignoradas = 0
    errores = []
    ids_vistos = {}

    # utf-8-sig descarta el BOM de UTF-8 al inicio del archivo para que la
    # primera columna se lea como "importar" y no como "\ufeffimportar".
    with open(ruta_csv, mode="r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if not lector.fieldnames:
            return [], 0, ["El archivo CSV está vacío o no tiene encabezados."]

        faltantes = sorted(COLUMNAS_OBLIGATORIAS - set(lector.fieldnames))
        if faltantes:
            return [], 0, [f"Faltan columnas obligatorias en el CSV: {', '.join(faltantes)}."]

        for num_linea, fila in enumerate(lector, start=2):
            importar = (fila.get("importar") or "").strip().lower()
            if importar == "no":
                ignoradas += 1
                continue
            if importar != "si":
                errores.append(
                    f"Línea {num_linea}: valor inválido en 'importar' ({importar!r}); "
                    "debe ser 'si' o 'no'."
                )
                continue

            errores_fila = []
            prod_id = (fila.get("id") or "").strip()
            nombre = (fila.get("nombre") or "").strip()
            categoria = (fila.get("categoria") or "").strip()
            precio_raw = (fila.get("precio") or "").strip()
            disponible_raw = (fila.get("disponible") or "").strip()
            reventa_raw = (fila.get("reventa") or "").strip().lower()
            descripcion = (fila.get("descripcion") or "").strip()

            etiqueta = prod_id or "sin id"

            if not prod_id:
                errores_fila.append(f"Línea {num_linea}: 'id' no puede estar vacío.")
            elif not PATRON_ID.fullmatch(prod_id):
                errores_fila.append(
                    f"Línea {num_linea}: 'id' inválido ({prod_id!r}); "
                    "solo minúsculas, números y guiones."
                )
            elif prod_id in ids_vistos:
                errores_fila.append(
                    f"Línea {num_linea}: 'id' repetido en el CSV ({prod_id!r}, "
                    f"ya apareció en la línea {ids_vistos[prod_id]})."
                )
            else:
                ids_vistos[prod_id] = num_linea

            if not nombre:
                errores_fila.append(f"Línea {num_linea} ({etiqueta}): 'nombre' no puede estar vacío.")

            if categoria not in CATEGORIAS_VALIDAS:
                permitidas = ", ".join(sorted(CATEGORIAS_VALIDAS))
                errores_fila.append(
                    f"Línea {num_linea} ({etiqueta}): categoría inválida ({categoria!r}); "
                    f"permitidas: {permitidas}."
                )

            precio = None
            try:
                precio = int(precio_raw)
                if precio <= 0:
                    raise ValueError
            except ValueError:
                errores_fila.append(
                    f"Línea {num_linea} ({etiqueta}): 'precio' inválido ({precio_raw!r}); "
                    "debe ser un entero mayor a 0."
                )

            disponible = None
            if disponible_raw not in {"0", "1"}:
                errores_fila.append(
                    f"Línea {num_linea} ({etiqueta}): 'disponible' inválido ({disponible_raw!r}); "
                    "debe ser 0 o 1."
                )
            else:
                disponible = int(disponible_raw)

            es_reventa = False
            if reventa_raw not in {"si", "no"}:
                errores_fila.append(
                    f"Línea {num_linea} ({etiqueta}): 'reventa' inválido ({reventa_raw!r}); "
                    "debe ser 'si' o 'no'."
                )
            else:
                es_reventa = reventa_raw == "si"

            if errores_fila:
                errores.extend(errores_fila)
                continue

            filas_validas.append(
                {
                    "id": prod_id,
                    "nombre": nombre,
                    "categoria": categoria,
                    "precio": precio,
                    "disponible": disponible,
                    "reventa": es_reventa,
                    "descripcion": descripcion,
                }
            )

    return filas_validas, ignoradas, errores


def importar_carta(ruta_csv: str, aplicar: bool = False) -> int:
    if not os.path.isfile(ruta_csv):
        print(f"Error: no se encontró el archivo CSV '{ruta_csv}'.")
        return 1

    # Validamos todo el CSV antes de abrir o crear la base: si hay cualquier
    # fila mal formada, cortamos acá sin escribir ni respaldar nada.
    filas, ignoradas, errores = leer_y_validar_csv(ruta_csv)
    if errores:
        print(f"Se encontraron {len(errores)} error(es) en '{ruta_csv}'. No se tocó la base:")
        for err in errores:
            print(f"  - {err}")
        return 1

    # Aseguramos que existan todas las tablas y columnas por si la base es nueva.
    crear_tablas()

    if aplicar:
        # Backup previo por si hay que volver atrás después de importar.
        respaldar_base()

    conn = get_db()
    try:
        existentes = {
            fila["id"]: {"precio": fila["precio"], "nombre": fila["nombre"]}
            for fila in conn.execute("SELECT id, nombre, precio FROM productos").fetchall()
        }
        costos_existentes = {
            fila["producto_id"]
            for fila in conn.execute("SELECT producto_id FROM costos_productos").fetchall()
        }

        nuevos = []
        actualizados = []
        sin_cambios = []
        reventa_nuevos = []

        for prod in filas:
            if prod["id"] in existentes:
                actual = existentes[prod["id"]]
                if actual["precio"] != prod["precio"]:
                    actualizados.append(
                        (prod["id"], actual["nombre"], actual["precio"], prod["precio"])
                    )
                else:
                    sin_cambios.append((prod["id"], actual["nombre"], actual["precio"]))
            else:
                nuevos.append(prod)

            if prod["reventa"] and prod["id"] not in costos_existentes:
                reventa_nuevos.append(prod["id"])

        if aplicar:
            # Una sola transacción (`with conn`): SQLite agrupa todos los INSERT
            # y UPDATE y recién hace COMMIT si el bloque termina sin errores.
            # Si algo falla a mitad de la carga, hace ROLLBACK automático y la
            # base queda intacta en vez de quedar con la carta cargada a medias.
            with conn:
                for prod in filas:
                    if prod["id"] in existentes:
                        # S1: para productos que ya existen solo actualizamos el
                        # precio. Nombre, categoría, descripción, foto, badge y
                        # disponibilidad pueden haberse editado desde el panel (o
                        # venir con buenas fotos y textos del seed), así que no
                        # los pisamos al reimportar.
                        if existentes[prod["id"]]["precio"] != prod["precio"]:
                            conn.execute(
                                "UPDATE productos SET precio = ? WHERE id = ?",
                                (prod["precio"], prod["id"]),
                            )
                    else:
                        conn.execute(
                            """
                            INSERT INTO productos (
                                id, nombre, categoria, precio, badge,
                                descripcion, imagen_url, disponible
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                prod["id"],
                                prod["nombre"],
                                prod["categoria"],
                                prod["precio"],
                                BADGE_POR_DEFECTO,
                                prod["descripcion"],
                                FOTO_POR_DEFECTO,
                                prod["disponible"],
                            ),
                        )

                    if prod["reventa"]:
                        # S3: los productos de reventa arrancan con margen propio
                        # del 45% (y costo 0 hasta cargarlo en el panel). INSERT OR
                        # IGNORE evita pisar una fila que ya se editó en el panel.
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO costos_productos (
                                producto_id, costo, margen_objetivo
                            )
                            VALUES (?, 0, ?)
                            """,
                            (prod["id"], MARGEN_REVENTA),
                        )
    finally:
        conn.close()

    modo = "APLICADO" if aplicar else "MODO PRUEBA"
    print(f"=== Resumen de importación ({modo}) ===")
    print(f"Archivo CSV:   {ruta_csv}")
    print(f"Base de datos: {DB_NAME}")
    print()
    print(f"- Productos nuevos:            {len(nuevos)}")
    print(f"- Precios actualizados:        {len(actualizados)}")
    print(f"- Sin cambios:                 {len(sin_cambios)}")
    print(f"- Filas ignoradas (no):        {ignoradas}")
    etiqueta_reventa = "cargados" if aplicar else "a cargar"
    print(f"- Márgenes reventa 45% ({etiqueta_reventa}): {len(reventa_nuevos)}")

    if actualizados:
        print()
        print("Precios actualizados:")
        for prod_id, nombre, precio_viejo, precio_nuevo in actualizados:
            print(
                f"  - {prod_id} ({nombre}): "
                f"{formatear_pesos(precio_viejo)} -> {formatear_pesos(precio_nuevo)}"
            )

    print()
    if aplicar:
        print("Cambios aplicados correctamente en la base de datos.")
    else:
        print("MODO PRUEBA: no se escribió nada en la base de datos.")
        print(f"Para aplicar los cambios, corré: python -m app.importar_carta {ruta_csv} --aplicar")

    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Importa productos y precios a la carta de Hilda Cafecito desde un CSV."
    )
    parser.add_argument(
        "csv_path",
        help="Ruta al archivo CSV con la carta (por ejemplo, datos/carta-bistrosoft.csv).",
    )
    parser.add_argument(
        "--aplicar",
        action="store_true",
        help="Escribe los cambios en la base de datos (sin este flag solo muestra una prueba).",
    )
    args = parser.parse_args()
    sys.exit(importar_carta(args.csv_path, aplicar=args.aplicar))


if __name__ == "__main__":
    main()
