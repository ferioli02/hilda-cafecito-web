import os, sys
sys.path.insert(0, "/tmp/hilda_test_env")
os.environ["DATABASE_PATH"] = "/tmp/hilda_test_env/test_split.db"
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
    token = login.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Producto con stock real = 5
    r = client.post("/api/productos", json={
        "id": "split-test", "nombre": "Split Test", "categoria": "Testing",
        "precio": 100, "controla_stock": 1, "stock_actual": 5, "stock_minimo": 1
    }, headers=headers)
    check(r.status_code == 201, "crear producto con stock=5 -> 201")

    # Pedido con el MISMO producto repetido en dos items distintos sumando 6
    # (más que el stock real de 5): debe rechazarse.
    r = client.post("/api/pedidos", json={
        "cliente_nombre": "Tester", "tiempo_retiro": "ya", "medio_pago": "Efectivo",
        "total": 0,
        "items": [
            {"producto_id": "split-test", "nombre_item": "x", "cantidad": 3, "precio_unitario": 100},
            {"producto_id": "split-test", "nombre_item": "x", "cantidad": 3, "precio_unitario": 100},
        ]
    })
    check(r.status_code == 400, f"pedido partido en 2 items (3+3=6 > stock 5) -> 400, fue {r.status_code}")

    # Verificamos que el stock NO se haya descontado (el pedido fue rechazado)
    prod = client.get("/api/productos").json()
    st = next(p for p in prod if p["id"] == "split-test")
    check(st["stock_actual"] == 5, f"stock sigue en 5 tras el rechazo, es {st['stock_actual']}")

    # Un pedido partido que SÍ entra en el stock (3+2=5) debe aceptarse
    r = client.post("/api/pedidos", json={
        "cliente_nombre": "Tester", "tiempo_retiro": "ya", "medio_pago": "Efectivo",
        "total": 0,
        "items": [
            {"producto_id": "split-test", "nombre_item": "x", "cantidad": 3, "precio_unitario": 100},
            {"producto_id": "split-test", "nombre_item": "x", "cantidad": 2, "precio_unitario": 100},
        ]
    })
    check(r.status_code == 201, f"pedido partido en 2 items (3+2=5 == stock 5) -> 201, fue {r.status_code}")

    prod = client.get("/api/productos").json()
    st = next(p for p in prod if p["id"] == "split-test")
    check(st["stock_actual"] == 0, f"stock en 0 tras vender exactamente el total, es {st['stock_actual']}")
    check(st["disponible"] == 0, "producto se marca agotado tras vaciar el stock")

print(f"\nTOTAL: fallos={len(fallos)}")
if fallos:
    sys.exit(1)
