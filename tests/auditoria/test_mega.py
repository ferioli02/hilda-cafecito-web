import sys, os
sys.path.insert(0, "/tmp/hilda_test_env")
os.environ["DATABASE_PATH"] = "/tmp/hilda_test_env/test_mega.db"
os.environ["BACKUP_INTERVALO_HORAS"] = "1000"
if os.path.exists(os.environ["DATABASE_PATH"]):
    os.remove(os.environ["DATABASE_PATH"])

from fastapi.testclient import TestClient
from app.main import app

results = []
def check(desc, cond):
    results.append((desc, cond))
    print(("OK  " if cond else "FAIL"), desc)

with TestClient(app) as client:
    # Pista A
    r = client.post("/api/usuarios/registro", json={"nombre":"Juan","email":"juan@gmail.com","password":"clave123"})
    check("A: registro cliente -> 201", r.status_code == 201)
    r = client.post("/api/auth/login", json={"usuario":"admin","password":"hilda-local-2026"})
    token = r.json()["token"]
    H = {"Authorization": f"Bearer {token}"}
    check("A: login admin -> 200", r.status_code == 200)

    # Dashboard sigue funcionando con la tabla cierres_caja nueva y pedidos.cierre_id
    r = client.get("/api/admin/metrics", headers=H)
    check("regresion: metrics -> 200 con tablas nuevas", r.status_code == 200)

    productos = client.get("/api/productos").json()
    check(f"hay productos sembrados ({len(productos)})", len(productos) > 0)
    pid, precio_real = productos[0]["id"], productos[0]["precio"]

    # Pedido con precio manipulado + caja cerrada (sin caja abierta)
    r = client.post("/api/pedidos", json={
        "cliente_nombre":"Hack","tiempo_retiro":"ya","medio_pago":"Efectivo","total":1,
        "items":[{"producto_id":pid,"nombre_item":"X","cantidad":2,"precio_unitario":1}]
    })
    check("A: precio recalculado server-side sin caja abierta", r.status_code == 201 and r.json()["total"] == precio_real*2)

    # Historial de pedidos del usuario sigue funcionando (no rompe con cierre_id)
    r = client.post("/api/usuarios/login", json={"email":"juan@gmail.com","password":"clave123"})
    user_id = r.json()["id"]
    r = client.get(f"/api/usuarios/{user_id}/pedidos", headers=H)
    check("regresion: historial pedidos usuario -> 200", r.status_code == 200)

    # Pista C: abrir caja, vender, ver reflejado en metrics y en caja actual
    r = client.post("/api/caja/abrir", headers=H)
    check("C: abrir caja -> 200", r.status_code == 200)

    r = client.post("/api/productos", json={
        "id":"croissant-lote", "nombre":"Croissant", "categoria":"pasteleria", "precio":1200,
        "controla_stock":1, "stock_actual":2, "stock_minimo":3
    }, headers=H)
    check("C: crear producto con stock -> 201", r.status_code == 201)

    r = client.get("/api/admin/stock-bajo", headers=H)
    check("C: stock bajo detecta croissant", any(p["id"]=="croissant-lote" for p in r.json()))

    r = client.post("/api/pedidos", json={
        "cliente_nombre":"Venta Mostrador","tiempo_retiro":"Ya estoy en el local","medio_pago":"Efectivo","total":1,
        "items":[{"producto_id":"croissant-lote","nombre_item":"x","cantidad":2,"precio_unitario":1}]
    })
    check("C: venta mostrador vacia el stock -> 201", r.status_code == 201)

    prod = client.get("/api/productos").json()
    croissant = next(p for p in prod if p["id"]=="croissant-lote")
    check("C: stock en 0 tras vender todo", croissant["stock_actual"] == 0)
    check("C: auto-agotado", croissant["disponible"] == 0)

    r = client.get("/api/caja/actual", headers=H)
    d = r.json()
    check(f"C: caja actual ve la venta (total={d.get('total_ingresos')})", d.get("total_ingresos") == 2400)

    r = client.post("/api/caja/cerrar", json={"notas":"fin de dia"}, headers=H)
    check("C: cerrar caja -> 200", r.status_code == 200 and r.json()["total_ingresos"] == 2400)

    # regresion final: logout
    r = client.post("/api/auth/logout", headers=H)
    check("regresion: logout -> 200", r.status_code == 200)
    r = client.get("/api/admin/metrics", headers=H)
    check("regresion: token tras logout -> 401", r.status_code == 401)

print()
fails = [d for d, ok in results if not ok]
print(f"TOTAL: {len(results)} checks, {len(fails)} fallos")
if fails:
    print("FALLOS:", fails); sys.exit(1)
print("TODO OK")
