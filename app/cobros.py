"""Reglas de cobro de Hilda Cafecito (sin dependencias de FastAPI ni HTTP).

Centraliza en un solo lugar el armado de referencias, ítems para Mercado Pago,
validación de pagos aprobados y el flujo de cobro QR en caja hybrid para evitar
duplicar reglas críticas de plata entre main.py y los webhooks.
"""
import logging
import os

from app import crud, mp_qr
from app.mp_cliente import MercadoPagoError, MercadoPagoNoConfigurado

logger = logging.getLogger("hilda")


class PedidoNoEncontrado(Exception):
    """El pedido buscado para cobrar no existe en la base."""


class PedidoYaPagado(Exception):
    """El pedido ya figura cobrado (mp_estado == 'processed')."""


def referencia_pedido(pedido_id: int) -> str:
    return f"pedido-{pedido_id}"


def _items_coinciden_con_total(pedido: dict, items: list) -> bool:
    """Devuelve True solo si hay ítems y su suma coincide exactamente con el total.
    Cuando hay descuentos (como un cupón) o faltan ítems, se manda un único ítem
    por el total real para que Mercado Pago no rechace el cobro por diferencia."""
    if not items:
        return False
    suma_items = sum(item["precio_unitario"] * item["cantidad"] for item in items)
    return suma_items == pedido["total"]


def armar_items_qr(pedido: dict, items: list) -> list[dict]:
    """Arma los ítems para Orders API QR (unit_price como texto con dos decimales,
    con unit_measure y external_code)."""
    if _items_coinciden_con_total(pedido, items):
        return [
            {
                "title": item["nombre_item"],
                "unit_price": f"{item['precio_unitario']:.2f}",
                "quantity": item["cantidad"],
                "unit_measure": "unit",
                "external_code": str(item["producto_id"]),
            }
            for item in items
        ]
    return [
        {
            "title": f"Pedido #{pedido['id']}",
            "unit_price": f"{pedido['total']:.2f}",
            "quantity": 1,
            "unit_measure": "unit",
            "external_code": referencia_pedido(pedido["id"]),
        }
    ]


def armar_items_checkout(pedido: dict, items: list) -> list[dict]:
    """Arma los ítems para Checkout Pro (unit_price numérico y currency_id ARS)."""
    if _items_coinciden_con_total(pedido, items):
        return [
            {
                "title": item["nombre_item"],
                "quantity": item["cantidad"],
                "unit_price": item["precio_unitario"],
                "currency_id": "ARS",
            }
            for item in items
        ]
    return [
        {
            "title": f"Pedido #{pedido['id']}",
            "quantity": 1,
            "unit_price": pedido["total"],
            "currency_id": "ARS",
        }
    ]


def pago_corresponde_al_pedido(pago: dict, pedido: dict) -> bool:
    """Valida que el pago devuelto por Mercado Pago esté aprobado, corresponda a
    este pedido por su referencia y coincida con el total guardado en la base."""
    if pago.get("estado") != "approved":
        return False
    if pago.get("referencia") != referencia_pedido(pedido["id"]):
        return False
    monto_pago = pago.get("monto")
    # En Python bool hereda de int (True == 1), por eso lo rechazamos aparte.
    if monto_pago is None or isinstance(monto_pago, bool) or not isinstance(monto_pago, (int, float)):
        return False
    return abs(float(monto_pago) - float(pedido["total"])) < 0.005


def reconciliar_orders_pendientes() -> None:
    """La caja en modo hybrid admite una sola order activa, por eso reconciliamos
    las pendientes antes de crear una nueva y evitamos dejar cobros huérfanos."""
    for pendiente in crud.listar_pedidos_con_cobro_pendiente():
        try:
            orden_pendiente = mp_qr.obtener_orden(pendiente["mp_order_id"])
        except MercadoPagoNoConfigurado:
            logger.warning(
                "No se pudo consultar la order pendiente del pedido %s: Mercado Pago no está configurado",
                pendiente["id"],
            )
            continue
        except MercadoPagoError as err:
            logger.warning(
                "No se pudo consultar la order pendiente del pedido %s (estado HTTP %s)",
                pendiente["id"], err.status,
            )
            continue

        estado = orden_pendiente["estado"]
        if estado == "processed":
            crud.actualizar_estado_mp(pendiente["id"], estado)
        elif estado == "created":
            try:
                orden_pendiente = mp_qr.cancelar_orden(pendiente["mp_order_id"])
            except MercadoPagoNoConfigurado:
                logger.warning(
                    "No se pudo cancelar la order pendiente del pedido %s: Mercado Pago no está configurado",
                    pendiente["id"],
                )
                continue
            except MercadoPagoError as err:
                logger.warning(
                    "No se pudo cancelar la order pendiente del pedido %s (estado HTTP %s)",
                    pendiente["id"], err.status,
                )
                continue
            crud.actualizar_estado_mp(pendiente["id"], orden_pendiente["estado"])
        else:
            crud.actualizar_estado_mp(pendiente["id"], estado)


def iniciar_cobro_qr(pedido_id: int) -> dict:
    pedido = crud.obtener_pedido_para_cobro(pedido_id)
    if not pedido:
        raise PedidoNoEncontrado("Pedido no encontrado")
    if pedido["mp_estado"] == "processed":
        raise PedidoYaPagado("El pedido ya está pagado")

    reconciliar_orders_pendientes()

    pedido = crud.obtener_pedido_para_cobro(pedido_id)
    if not pedido:
        raise PedidoNoEncontrado("Pedido no encontrado")
    if pedido["mp_estado"] == "processed":
        raise PedidoYaPagado("El pedido ya está pagado")

    # El monto sale siempre del pedido guardado en la base, nunca del navegador.
    pos_mostrador = os.environ.get("MP_POS_MOSTRADOR", "HILDAMOSTRADOR")
    items_pedido = crud.obtener_items_pedido(pedido["id"])
    items_mp = armar_items_qr(pedido, items_pedido)
    descripcion = f"Hilda Cafecito - Pedido #{pedido['id']}"

    orden = mp_qr.crear_orden_qr(
        external_pos_id=pos_mostrador,
        modo="hybrid",
        monto=pedido["total"],
        referencia=referencia_pedido(pedido["id"]),
        items=items_mp,
        descripcion=descripcion,
    )
    crud.guardar_orden_mp(pedido["id"], orden["order_id"], orden["estado"])
    return {
        "order_id": orden["order_id"],
        "estado": orden["estado"],
        "qr_data": orden["qr_data"],
    }
