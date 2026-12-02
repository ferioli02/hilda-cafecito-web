import urllib.parse

# Re-exportamos las excepciones desde app/mp_cliente.py para no romper código o
# pruebas que hoy las importan como mp_qr.MercadoPagoError / mp_qr.MercadoPagoNoConfigurado.
from app.mp_cliente import (
    MercadoPagoError,
    MercadoPagoNoConfigurado,
    llamar,
)

MODOS_QR_PERMITIDOS = ("hybrid", "dynamic")


def crear_orden_qr(
    external_pos_id: str,
    modo: str,
    monto: int,
    referencia: str,
    items: list | None = None,
    descripcion: str | None = None,
) -> dict:
    if modo not in MODOS_QR_PERMITIDOS:
        raise ValueError(f"Modo QR inválido '{modo}'. Debe ser 'hybrid' o 'dynamic'.")
    # En Python bool hereda de int, así que lo excluimos explícitamente.
    if isinstance(monto, bool) or not isinstance(monto, int) or monto <= 0:
        raise ValueError("El monto debe ser un entero mayor a 0.")

    # Orders API exige los montos como texto con exactamente dos decimales y
    # que total_amount coincida con la suma de transactions.payments.
    monto_texto = f"{monto:.2f}"
    cuerpo = {
        "type": "qr",
        "total_amount": monto_texto,
        "external_reference": referencia,
        "expiration_time": "PT15M",
        "config": {
            "qr": {
                "external_pos_id": external_pos_id,
                "mode": modo,
            }
        },
        "transactions": {
            "payments": [
                {"amount": monto_texto}
            ]
        },
    }
    if items is not None:
        cuerpo["items"] = items
    if descripcion is not None:
        cuerpo["description"] = descripcion[:150]

    data = llamar("POST", "/v1/orders", cuerpo)
    type_response = data.get("type_response") or {}
    return {
        "order_id": data.get("id"),
        "estado": data.get("status"),
        "qr_data": type_response.get("qr_data"),
    }


def obtener_orden(order_id: str) -> dict:
    order_id_seguro = urllib.parse.quote(order_id, safe="")
    data = llamar("GET", f"/v1/orders/{order_id_seguro}")
    return {
        "order_id": data.get("id"),
        "estado": data.get("status"),
        "detalle_estado": data.get("status_detail"),
    }


def cancelar_orden(order_id: str) -> dict:
    order_id_seguro = urllib.parse.quote(order_id, safe="")
    data = llamar("POST", f"/v1/orders/{order_id_seguro}/cancel")
    return {
        "order_id": data.get("id"),
        "estado": data.get("status"),
        "detalle_estado": data.get("status_detail"),
    }


def obtener_qr_caja(external_pos_id: str) -> dict:
    external_pos_id_seguro = urllib.parse.quote(external_pos_id, safe="")
    data = llamar("GET", f"/v2/pos?external_id={external_pos_id_seguro}")
    puntos_venta = data.get("data") or data.get("results") or []
    punto_venta = next(
        (pos for pos in puntos_venta if pos.get("external_id") == external_pos_id),
        None,
    )
    if not punto_venta:
        raise MercadoPagoError(404, f"No se encontró la caja '{external_pos_id}'")

    qr_response = punto_venta.get("qr_response") or punto_venta.get("qr") or {}
    return {
        "image": qr_response.get("image"),
        "template_document": qr_response.get("template_document"),
        "template_image": qr_response.get("template_image"),
    }
