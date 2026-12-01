import hashlib
import hmac
import logging
import os
import re
import time

from app import crud, mp_checkout, mp_qr

logger = logging.getLogger("hilda")

TIPOS_ORDEN = {"order", "orders"}
TIPOS_PAGO = {"payment"}
TOLERANCIA_TS_SEGUNDOS = 600  # 10 minutos
_PATRON_REFERENCIA_PEDIDO = re.compile(r"^pedido-(\d+)$")


class WebhookNoConfigurado(Exception):
    """Falta MP_WEBHOOK_SECRET en las variables de entorno o en .env."""


def _parsear_x_signature(x_signature: str) -> tuple[str | None, str | None]:
    """Extrae ts y v1 del header x-signature (formato: 'ts=<timestamp>,v1=<hash>')."""
    ts = None
    v1 = None
    for parte in x_signature.split(","):
        if "=" not in parte:
            continue
        clave, valor = parte.split("=", 1)
        clave = clave.strip()
        valor = valor.strip()
        if clave == "ts":
            ts = valor
        elif clave == "v1":
            v1 = valor
    return ts, v1


def calcular_firma(data_id: str, x_request_id: str, ts: str, secreto: str) -> str:
    """Calcula el HMAC-SHA256 hexadecimal sobre el manifest oficial de Mercado Pago."""
    # Según la documentación oficial de Mercado Pago, si data.id es alfanumérico
    # (por ejemplo los IDs de Orders API) debe ir en minúsculas en el manifest.
    data_id_normalizado = data_id.lower() if data_id.isalnum() else data_id
    manifest = f"id:{data_id_normalizado};request-id:{x_request_id};ts:{ts};"
    return hmac.new(
        secreto.encode("utf-8"),
        manifest.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _ts_dentro_de_ventana(ts: str) -> bool:
    """Comprueba que ts sea numérico y esté dentro de ±10 minutos de la hora actual.
    En la documentación oficial de Mercado Pago ts figura en milisegundos
    (13 dígitos, ej. 1742505638683), aunque algunos eventos y ejemplos históricos
    lo envían en segundos (10 dígitos, ej. 1704908010); soportamos ambos formatos."""
    if not ts.isdigit():
        return False
    valor = int(ts)
    ts_segundos = valor / 1000.0 if valor >= 10**11 else float(valor)
    return abs(time.time() - ts_segundos) <= TOLERANCIA_TS_SEGUNDOS


def validar_firma(
    x_signature: str | None,
    x_request_id: str | None,
    data_id: str | None,
) -> bool:
    """Valida la firma HMAC-SHA256 del webhook y la vigencia de ts antes de procesar."""
    secreto = os.environ.get("MP_WEBHOOK_SECRET", "").strip()
    if not secreto:
        raise WebhookNoConfigurado(
            "Webhook de Mercado Pago no configurado: falta MP_WEBHOOK_SECRET en el archivo .env"
        )

    if not x_signature or not x_request_id or not data_id:
        return False

    ts, v1 = _parsear_x_signature(x_signature)
    if not ts or not v1:
        return False

    firma_esperada = calcular_firma(data_id, x_request_id.strip(), ts, secreto)
    # compare_digest evita ataques de temporización al comparar firmas criptográficas.
    if not hmac.compare_digest(firma_esperada.lower(), v1.lower()):
        return False

    # Rechazamos avisos viejos (o con ts inválido) para impedir que alguien
    # reenvíe una notificación vieja previamente capturada (ataque de replay).
    return _ts_dentro_de_ventana(ts)


def extraer_pedido_id_de_referencia(referencia: str | None) -> int | None:
    if not referencia or not isinstance(referencia, str):
        return None
    match = _PATRON_REFERENCIA_PEDIDO.match(referencia.strip())
    if not match:
        return None
    return int(match.group(1))


def procesar_notificacion(tipo: str | None, data_id: str) -> dict:
    """Procesa un aviso ya autenticado consultando siempre la API de Mercado Pago.
    Nunca confiamos en el body del webhook para decidir si un pedido está pagado."""
    tipo_norm = (tipo or "").strip().lower()

    if tipo_norm in TIPOS_ORDEN:
        orden = mp_qr.obtener_orden(data_id)
        referencia = orden.get("external_reference") or orden.get("referencia")
        pedido = None
        pedido_id = extraer_pedido_id_de_referencia(referencia)
        if pedido_id is not None:
            pedido = crud.obtener_pedido_para_cobro(pedido_id)
        if not pedido:
            # Respaldo: hoy mp_qr.obtener_orden no devuelve external_reference,
            # así que buscamos también por mp_order_id guardado al crear el cobro.
            pedido = crud.obtener_pedido_por_mp_order_id(orden.get("order_id") or data_id)
        if not pedido:
            logger.warning("Webhook MP (order): no se encontró pedido asociado a la orden recibida.")
            return {"status": "ignorado", "motivo": "pedido_no_encontrado"}

        nuevo_estado = orden.get("estado")
        if nuevo_estado and pedido["mp_estado"] != nuevo_estado:
            crud.actualizar_estado_mp(pedido["id"], nuevo_estado)
            pedido_actualizado = crud.obtener_pedido_para_cobro(pedido["id"])
            if pedido_actualizado and pedido_actualizado["mp_estado"] == nuevo_estado:
                logger.info("Webhook MP (order): pedido #%s actualizado a estado '%s'", pedido["id"], nuevo_estado)
            else:
                logger.info(
                    "Webhook MP (order): pedido #%s ya estaba pagado; se conservó 'processed' ante '%s'",
                    pedido["id"], nuevo_estado,
                )
        return {"status": "ok", "tipo": "order", "pedido_id": pedido["id"], "estado": nuevo_estado}

    if tipo_norm in TIPOS_PAGO:
        pago = mp_checkout.obtener_pago(data_id)
        referencia = pago.get("referencia")
        pedido_id = extraer_pedido_id_de_referencia(referencia)
        if pedido_id is None:
            logger.warning("Webhook MP (payment): referencia externa sin formato pedido-<id>.")
            return {"status": "ignorado", "motivo": "referencia_invalida"}

        pedido = crud.obtener_pedido_para_cobro(pedido_id)
        if not pedido:
            logger.warning("Webhook MP (payment): no se encontró el pedido #%s.", pedido_id)
            return {"status": "ignorado", "motivo": "pedido_no_encontrado"}

        # Idempotencia: si ya figura pagado, no duplicamos actualizaciones.
        if pedido["mp_estado"] == "processed":
            return {"status": "ok", "tipo": "payment", "pedido_id": pedido["id"], "estado": "approved"}

        estado_pago = pago.get("estado")
        monto_pago = pago.get("monto")
        monto_coincide = (
            monto_pago is not None
            and not isinstance(monto_pago, bool)
            and isinstance(monto_pago, (int, float))
            and abs(float(monto_pago) - float(pedido["total"])) < 0.005
        )
        if estado_pago == "approved" and referencia == f"pedido-{pedido['id']}" and monto_coincide:
            crud.guardar_pago_checkout(pedido["id"], data_id)
            logger.info("Webhook MP (payment): pedido #%s marcado como pagado.", pedido["id"])
        return {"status": "ok", "tipo": "payment", "pedido_id": pedido["id"], "estado": estado_pago}

    return {"status": "ignorado", "tipo": tipo_norm or "desconocido"}
