import json
import os
import urllib.error
import urllib.request
import uuid

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MP_API_BASE = "https://api.mercadopago.com"
TIMEOUT_SEGUNDOS = 15


def _cargar_env_local():
    """Carga variables del archivo .env de la raíz sin pisar las ya definidas
    en el entorno (por ejemplo, en producción o en tests)."""
    ruta_env = os.path.join(BASE_DIR, ".env")
    if not os.path.isfile(ruta_env):
        return
    with open(ruta_env, "r", encoding="utf-8") as archivo:
        for linea in archivo:
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            clave = clave.strip()
            valor = valor.strip()
            # Si alguien escribió el valor entre comillas en .env, las sacamos.
            if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ('"', "'"):
                valor = valor[1:-1]
            if clave:
                os.environ.setdefault(clave, valor)


_cargar_env_local()


class MercadoPagoNoConfigurado(Exception):
    """Falta MP_ACCESS_TOKEN en las variables de entorno o en el archivo .env."""


class MercadoPagoError(Exception):
    """Error devuelto por la API de Mercado Pago o problema de red al llamarla."""

    def __init__(self, status: int, detalle: str):
        self.status = status
        self.detalle = detalle
        super().__init__(f"Error de Mercado Pago ({status}): {detalle}")


def llamar(metodo: str, ruta: str, cuerpo=None) -> dict:
    token = os.environ.get("MP_ACCESS_TOKEN", "").strip()
    if not token:
        raise MercadoPagoNoConfigurado(
            "Mercado Pago no está configurado: falta MP_ACCESS_TOKEN en el archivo .env"
        )

    metodo = metodo.upper()
    url = f"{MP_API_BASE}{ruta}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    if metodo == "POST":
        # Orders API requiere una clave de idempotencia única por cada POST
        # para evitar duplicar cobros ante reintentos de red.
        headers["X-Idempotency-Key"] = str(uuid.uuid4())

    if cuerpo is not None:
        data = json.dumps(cuerpo).encode("utf-8")
    elif metodo == "POST":
        # Enviamos cuerpo vacío explícito para que urllib incluya Content-Length: 0.
        data = b""
    else:
        data = None

    req = urllib.request.Request(url, data=data, headers=headers, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEGUNDOS) as resp:
            texto = resp.read().decode("utf-8")
            return json.loads(texto) if texto else {}
    except urllib.error.HTTPError as err:
        try:
            cuerpo_error = err.read().decode("utf-8", errors="replace") if err.fp else ""
        finally:
            err.close()
        # Usamos 'from None' para no encadenar detalles internos de la request
        # que puedan contener el header Authorization.
        raise MercadoPagoError(err.code, cuerpo_error or str(err.reason)) from None
    except urllib.error.URLError as err:
        raise MercadoPagoError(0, f"No se pudo conectar con Mercado Pago: {err.reason}") from None
    except TimeoutError:
        raise MercadoPagoError(0, "Tiempo de espera agotado al conectar con Mercado Pago") from None
