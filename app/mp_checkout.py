import urllib.parse

from app.cobros import referencia_pedido
# Usamos el cliente compartido app/mp_cliente.py y re-exportamos sus excepciones
# por compatibilidad con llamadas que las referencien desde mp_checkout.
from app.mp_cliente import MercadoPagoError, MercadoPagoNoConfigurado, llamar


def crear_preferencia(
    pedido_id: int,
    items: list,
    total: int | float,
    base_retorno: str,
) -> dict:
    """Crea una preferencia de Checkout Pro para pagar un pedido desde el celular."""
    if isinstance(total, bool) or not isinstance(total, (int, float)) or total <= 0:
        raise ValueError("El total del pedido debe ser mayor a 0.")
    if not items:
        raise ValueError("La preferencia debe incluir al menos un ítem.")

    items_mp = []
    for item in items:
        precio = item["unit_price"]
        # En Checkout Pro unit_price va como número (no texto como en Orders API QR).
        if isinstance(precio, bool) or not isinstance(precio, (int, float)):
            precio = float(precio)
        items_mp.append({
            "title": str(item["title"]),
            "quantity": int(item["quantity"]),
            "unit_price": precio,
            "currency_id": "ARS",
        })

    cuerpo = {
        "items": items_mp,
        "external_reference": referencia_pedido(pedido_id),
        "back_urls": {
            "success": f"{base_retorno}&pago=ok",
            "failure": f"{base_retorno}&pago=error",
            "pending": f"{base_retorno}&pago=pendiente",
        },
        "statement_descriptor": "HILDACAFECITO",
    }

    # Con direcciones locales Mercado Pago rechaza la preferencia entera si se envía auto_return.
    if base_retorno.startswith("https://") and "localhost" not in base_retorno and "127.0.0.1" not in base_retorno:
        cuerpo["auto_return"] = "approved"

    # Preferencias de Checkout Pro va en /checkout/preferences (sin /v1).
    data = llamar("POST", "/checkout/preferences", cuerpo)
    return {
        "preference_id": data.get("id"),
        "init_point": data.get("init_point"),
    }


def obtener_pago(payment_id: str | int) -> dict:
    """Consulta un pago en Mercado Pago para verificar su estado real en el servidor."""
    payment_id_seguro = urllib.parse.quote(str(payment_id), safe="")
    data = llamar("GET", f"/v1/payments/{payment_id_seguro}")
    return {
        "estado": data.get("status"),
        "referencia": data.get("external_reference"),
        "monto": data.get("transaction_amount"),
    }
