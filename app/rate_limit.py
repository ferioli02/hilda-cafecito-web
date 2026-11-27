import time
from collections import defaultdict
from fastapi import Request, HTTPException

# Guarda, por clave (endpoint + IP), los timestamps de los últimos intentos.
# Vive en memoria: se reinicia si el servidor se reinicia, y no se comparte
# entre varios procesos/servidores. Para un sitio chico como este alcanza
# para frenar fuerza bruta en el login y spam de pedidos/reseñas. Si el
# negocio crece a varios servidores, esto habría que pasarlo a algo
# compartido (Redis, por ejemplo).
_intentos = defaultdict(list)


def limitar(request: Request, clave: str, max_intentos: int, ventana_segundos: int):
    ip = request.client.host if request.client else "desconocido"
    bucket_key = f"{clave}:{ip}"
    ahora = time.time()

    intentos = _intentos[bucket_key]
    intentos[:] = [t for t in intentos if ahora - t < ventana_segundos]

    if len(intentos) >= max_intentos:
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos. Esperá un momento y volvé a intentar."
        )

    intentos.append(ahora)
