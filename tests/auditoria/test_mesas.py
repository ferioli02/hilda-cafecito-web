import os, sys
sys.path.insert(0, "/tmp/hilda_test_env")
os.environ["DATABASE_PATH"] = "/tmp/hilda_test_env/test_mesas.db"
os.environ["BACKUP_INTERVALO_HORAS"] = "1000"
if os.path.exists(os.environ["DATABASE_PATH"]):
    os.remove(os.environ["DATABASE_PATH"])

from fastapi.testclient import TestClient
from app.main import app

fallos = []
def check(cond, msg):
    if cond:
        print(f"OK   {msg}")
    else:
        print(f"FAIL {msg}")
        fallos.append(msg)

with TestClient(app) as client:
    login = client.post("/api/auth/login", json={"usuario": "admin", "password": os.environ.get("ADMIN_SEED_PASSWORD", "hilda-local-2026")})
    token_admin = login.json()["token"]
    headers = {"Authorization": f"Bearer {token_admin}"}

    # Crear mesa
    r = client.post("/api/mesas", json={"numero": "5"}, headers=headers)
    check(r.status_code == 201, f"crear mesa '5' -> 201, fue {r.status_code}")
    mesa = r.json()
    check("token" in mesa and len(mesa["token"]) > 15, "la mesa trae un token largo")
    mesa_id = mesa["id"]
    token_mesa = mesa["token"]

    # No permite duplicar numero
    r = client.post("/api/mesas", json={"numero": "5"}, headers=headers)
    check(r.status_code == 400, f"mesa numero duplicado -> 400, fue {r.status_code}")

    # Sin auth no se puede crear
    r = client.post("/api/mesas", json={"numero": "9"})
    check(r.status_code == 401, f"crear mesa sin token admin -> 401, fue {r.status_code}")

    # Validar con token correcto
    r = client.get(f"/api/mesas/validar?numero=5&token={token_mesa}")
    check(r.status_code == 200, f"validar mesa con token correcto -> 200, fue {r.status_code}")
    check(r.json()["id"] == mesa_id, "validar devuelve el id correcto de la mesa")

    # Validar con token incorrecto
    r = client.get(f"/api/mesas/validar?numero=5&token=token-trucho")
    check(r.status_code == 404, f"validar mesa con token incorrecto -> 404, fue {r.status_code}")

    # Pagina publica /mesa/{numero}
    r = client.get("/mesa/5")
    check(r.status_code == 200 and "<html" in r.text.lower(), "GET /mesa/5 sirve el index.html")

    # Crear pedido atado a la mesa
    productos = client.get("/api/productos").json()
    prod = productos[0]
    r = client.post("/api/pedidos", json={
        "cliente_nombre": "Mesa 5", "tiempo_retiro": "En el local", "medio_pago": "Efectivo",
        "total": 0, "mesa_id": mesa_id,
        "items": [{"producto_id": prod["id"], "nombre_item": prod["nombre"], "cantidad": 1, "precio_unitario": prod["precio"]}]
    })
    check(r.status_code == 201, f"pedido con mesa_id valido -> 201, fue {r.status_code} {r.text}")
    pedido_id = r.json()["pedido_id"]

    # Pedido con mesa_id inexistente debe rechazarse
    r = client.post("/api/pedidos", json={
        "cliente_nombre": "Mesa Fantasma", "tiempo_retiro": "En el local", "medio_pago": "Efectivo",
        "total": 0, "mesa_id": 99999,
        "items": [{"producto_id": prod["id"], "nombre_item": prod["nombre"], "cantidad": 1, "precio_unitario": prod["precio"]}]
    })
    check(r.status_code == 400, f"pedido con mesa_id inexistente -> 400, fue {r.status_code}")

    # Listar mesas (admin)
    r = client.get("/api/mesas", headers=headers)
    check(r.status_code == 200 and len(r.json()) == 1, "listar mesas -> 1 mesa creada")

    # Regenerar QR invalida el token viejo
    r = client.post(f"/api/mesas/{mesa_id}/regenerar-qr", headers=headers)
    check(r.status_code == 200, f"regenerar qr -> 200, fue {r.status_code}")
    nuevo_token = r.json()["token"]
    check(nuevo_token != token_mesa, "el token nuevo es distinto al viejo")
    r = client.get(f"/api/mesas/validar?numero=5&token={token_mesa}")
    check(r.status_code == 404, "el token viejo ya no valida tras regenerar")
    r = client.get(f"/api/mesas/validar?numero=5&token={nuevo_token}")
    check(r.status_code == 200, "el token nuevo si valida")

    # Desactivar mesa bloquea la validacion y el pedido
    r = client.patch(f"/api/mesas/{mesa_id}/activa?activa=0", headers=headers)
    check(r.status_code == 200, f"desactivar mesa -> 200, fue {r.status_code}")
    r = client.get(f"/api/mesas/validar?numero=5&token={nuevo_token}")
    check(r.status_code == 404, "mesa desactivada no valida mas")
    r = client.post("/api/pedidos", json={
        "cliente_nombre": "Mesa 5", "tiempo_retiro": "En el local", "medio_pago": "Efectivo",
        "total": 0, "mesa_id": mesa_id,
        "items": [{"producto_id": prod["id"], "nombre_item": prod["nombre"], "cantidad": 1, "precio_unitario": prod["precio"]}]
    })
    check(r.status_code == 400, f"pedido a mesa desactivada -> 400, fue {r.status_code}")

    # Reactivar y borrar
    client.patch(f"/api/mesas/{mesa_id}/activa?activa=1", headers=headers)
    r = client.delete(f"/api/mesas/{mesa_id}", headers=headers)
    check(r.status_code == 200, f"eliminar mesa -> 200, fue {r.status_code}")
    r = client.get("/api/mesas", headers=headers)
    check(len(r.json()) == 0, "la mesa ya no aparece listada tras borrarla")

print(f"\nTOTAL: fallos={len(fallos)}")
if fallos:
    sys.exit(1)
