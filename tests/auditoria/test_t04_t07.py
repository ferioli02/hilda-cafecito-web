import os, sys, io, json, sqlite3, tempfile, traceback
import urllib.request, urllib.error
BASE = "/tmp/hilda_test_env"
sys.path.insert(0, BASE)
FAKE_TOKEN = "TEST-FAKE-TOKEN-123"
DB_PATH = os.path.join(tempfile.gettempdir(), "t04_t07_test.db")
for suf in ("", "-wal", "-shm"):
    if os.path.exists(DB_PATH + suf):
        os.remove(DB_PATH + suf)
os.environ["DATABASE_PATH"] = DB_PATH
os.environ["BACKUP_INTERVALO_HORAS"] = "1000"
os.environ.pop("MP_ACCESS_TOKEN", None)
os.environ.pop("MP_POS_MOSTRADOR", None)

fallos = []; total_checks = 0
def check(cond, msg):
    global total_checks
    total_checks += 1
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond: fallos.append(msg)

def escenario(nombre):
    def deco(fn):
        try: fn()
        except Exception as e:
            check(False, f"[{nombre}] excepcion inesperada: {type(e).__name__}: {e}")
            traceback.print_exc(limit=3)
        return fn
    return deco

class FakeResp:
    def __init__(self, data): self._b = json.dumps(data).encode(); self.status = 200
    def read(self, *a): return self._b
    def getcode(self): return 200
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def close(self): pass

llamadas = []; cola = []
def fake_urlopen(req, data=None, timeout=None, *a, **kw):
    url = req if isinstance(req, str) else req.full_url
    metodo = "GET" if isinstance(req, str) else req.get_method()
    hdrs = {} if isinstance(req, str) else {k.lower(): v for k, v in req.header_items()}
    llamadas.append({"method": metodo, "url": url, "headers": hdrs})
    if not cola: raise AssertionError("fake sin respuesta configurada")
    n = cola.pop(0)
    if isinstance(n, Exception): raise n
    return FakeResp(n)
def preparar(*r):
    llamadas.clear(); cola.clear(); cola.extend(r)

def sql(q, args=()):
    con = sqlite3.connect(DB_PATH); con.row_factory = sqlite3.Row
    try:
        cur = con.execute(q, args); con.commit(); return cur.fetchall()
    finally: con.close()

from fastapi.testclient import TestClient
from app.main import app
import app.mp_qr as mp_qr
urllib.request.urlopen = fake_urlopen
if hasattr(mp_qr, "urlopen"): mp_qr.urlopen = fake_urlopen
from app import rate_limit

POS_URL = "https://api.mercadopago.com/v2/pos?external_id=HILDAMOSTRADOR"
QR_OK = {"data": [{"external_id": "HILDAMOSTRADOR", "qr_response": {"image": "https://x/i.png", "template_document": "https://x/t.pdf", "template_image": "https://x/t.png"}}]}

with TestClient(app) as client:
    rate_limit._intentos.clear()
    lg = client.post("/api/auth/login", json={"usuario": "admin", "password": os.environ.get("ADMIN_SEED_PASSWORD", "hilda-local-2026")})
    H = {"Authorization": f"Bearer {lg.json()['token']}"}
    prod = client.get("/api/productos").json()[0]

    def nuevo_pedido(items=None, mesa_id=None):
        rate_limit._intentos.clear()
        body = {"cliente_nombre": "T07", "tiempo_retiro": "En el local", "medio_pago": "Efectivo", "total": 0,
                "items": items or [{"producto_id": prod["id"], "nombre_item": prod["nombre"], "cantidad": 1, "precio_unitario": prod["precio"]}]}
        if mesa_id is not None: body["mesa_id"] = mesa_id
        r = client.post("/api/pedidos", json=body)
        assert r.status_code == 201, f"crear pedido -> {r.status_code} {r.text}"
        return r.json()["pedido_id"]

    # ---------------- T04 ----------------
    @escenario("T04")
    def _():
        r = client.get("/api/mp/qr-mostrador")
        check(r.status_code == 401, f"T04: sin token admin -> 401, fue {r.status_code}")
        preparar(QR_OK)
        r = client.get("/api/mp/qr-mostrador", headers=H)
        check(r.status_code == 503, f"T04: sin MP_ACCESS_TOKEN -> 503, fue {r.status_code} {r.text[:100]}")
        check("MP_ACCESS_TOKEN" in r.text, "T04: 503 menciona MP_ACCESS_TOKEN")
        os.environ["MP_ACCESS_TOKEN"] = FAKE_TOKEN
        preparar(QR_OK)
        r = client.get("/api/mp/qr-mostrador", headers=H)
        check(r.status_code == 200, f"T04: con caja -> 200, fue {r.status_code} {r.text[:150]}")
        j = r.json() if r.status_code == 200 else {}
        check(j.get("image") == "https://x/i.png" and j.get("template_document") == "https://x/t.pdf" and j.get("template_image") == "https://x/t.png",
              f"T04: devuelve image/template_document/template_image ({j})")
        check(len(llamadas) == 1 and llamadas[0]["method"] == "GET" and llamadas[0]["url"] == POS_URL,
              f"T04: GET {POS_URL} ({[(c['method'], c['url']) for c in llamadas]})")
        check(llamadas and llamadas[0]["headers"].get("authorization") == f"Bearer {FAKE_TOKEN}", "T04: manda Authorization Bearer")
        preparar({"data": []})
        r = client.get("/api/mp/qr-mostrador", headers=H)
        check(r.status_code == 502, f"T04: caja no encontrada (data vacio) -> 502, fue {r.status_code}")
        check(FAKE_TOKEN not in r.text, "T04: la respuesta de error no contiene el token")
        os.environ.pop("MP_ACCESS_TOKEN", None)

    # ---------------- T07 ----------------
    def listar():
        return client.get("/api/admin/pedidos", headers=H)

    @escenario("T07 lista")
    def _():
        r = client.get("/api/admin/pedidos")
        check(r.status_code == 401, f"T07: lista sin token -> 401, fue {r.status_code}")
        r = client.patch("/api/admin/pedidos/1/estado", json={"estado": "listo"})
        check(r.status_code == 401, f"T07: PATCH sin token -> 401, fue {r.status_code}")
        mr = client.post("/api/mesas", json={"numero": "7"}, headers=H)
        mesa_id = mr.json()["id"]
        pid_mesa = nuevo_pedido(mesa_id=mesa_id)
        pid_sin = nuevo_pedido()
        r = listar()
        check(r.status_code == 200, f"T07: lista -> 200, fue {r.status_code} {r.text[:150]}")
        j = r.json()
        check(isinstance(j.get("pedidos"), list) and "ultimo_id" in j, f"T07: trae 'pedidos' y 'ultimo_id' ({list(j)})")
        check(j.get("ultimo_id") == sql("SELECT MAX(id) m FROM pedidos")[0]["m"], f"T07: ultimo_id es el id mas alto ({j.get('ultimo_id')})")
        ids = [p["id"] for p in j["pedidos"]]
        check(ids == sorted(ids), "T07: ordenados por id")
        pm = next((p for p in j["pedidos"] if p["id"] == pid_mesa), None)
        ps = next((p for p in j["pedidos"] if p["id"] == pid_sin), None)
        check(pm is not None and ps is not None, "T07: ambos pedidos nuevos aparecen en la lista")
        campos = ["id", "fecha", "estado", "cliente_nombre", "tiempo_retiro", "medio_pago", "total", "notas", "mp_estado", "mesa_numero", "items"]
        check(pm is not None and all(c in pm for c in campos), f"T07: campos del spec presentes (faltan {[c for c in campos if pm and c not in pm]})")
        check(pm and pm["mesa_numero"] == "7", f"T07: mesa_numero == '7' ({pm and pm.get('mesa_numero')!r})")
        check(ps and ps["mesa_numero"] is None, f"T07: pedido sin mesa -> mesa_numero null ({ps and ps.get('mesa_numero')!r})")
        check(pm and pm["estado"] == "pendiente", "T07: pedido nuevo en 'pendiente'")
        check(pm and isinstance(pm["items"], list) and pm["items"] and "nombre_item" in pm["items"][0] and "cantidad" in pm["items"][0],
              f"T07: items con nombre_item y cantidad ({pm and pm.get('items')})")

    @escenario("T07 transiciones")
    def _():
        pid = nuevo_pedido()
        url = f"/api/admin/pedidos/{pid}/estado"
        r = client.patch(url, json={"estado": "listo"}, headers=H)
        check(r.status_code == 400, f"T07: pendiente->listo -> 400, fue {r.status_code}")
        r = client.patch(url, json={"estado": "volando"}, headers=H)
        check(r.status_code == 422, f"T07: estado invalido -> 422, fue {r.status_code}")
        r = client.patch("/api/admin/pedidos/999999/estado", json={"estado": "listo"}, headers=H)
        check(r.status_code == 404, f"T07: pedido inexistente -> 404, fue {r.status_code}")
        r = client.patch(url, json={"estado": "en_preparacion"}, headers=H)
        check(r.status_code == 200 and r.json().get("estado") == "en_preparacion", f"T07: pendiente->en_preparacion -> 200 y devuelve el pedido ({r.status_code} {r.text[:100]})")
        f = sql("SELECT estado, fecha_confirmado, fecha_entregado FROM pedidos WHERE id=?", (pid,))[0]
        check(f["fecha_confirmado"] is not None, "T07: en_preparacion guarda fecha_confirmado")
        check(f["fecha_entregado"] is None, "T07: todavia sin fecha_entregado")
        r = client.patch(url, json={"estado": "listo"}, headers=H)
        check(r.status_code == 200, f"T07: en_preparacion->listo -> 200, fue {r.status_code}")
        r = client.patch(url, json={"estado": "entregado"}, headers=H)
        check(r.status_code == 200, f"T07: listo->entregado -> 200, fue {r.status_code}")
        f = sql("SELECT estado, fecha_entregado FROM pedidos WHERE id=?", (pid,))[0]
        check(f["estado"] == "entregado" and f["fecha_entregado"] is not None, "T07: entregado guarda fecha_entregado")
        r = client.patch(url, json={"estado": "cancelado"}, headers=H)
        check(r.status_code == 400, f"T07: entregado->cancelado -> 400, fue {r.status_code}")
        check(any(p["id"] == pid for p in listar().json()["pedidos"]), "T07: entregado de hoy aparece en la lista")

    @escenario("T07 cancelar stock")
    def _():
        r = client.post("/api/productos", json={"id": "t07-lote", "nombre": "Lote T07", "categoria": "pasteleria", "precio": 1000,
                                                "controla_stock": 1, "stock_actual": 2, "stock_minimo": 1}, headers=H)
        check(r.status_code == 201, f"T07: crear producto con stock 2 -> 201, fue {r.status_code}")
        pid = nuevo_pedido(items=[{"producto_id": "t07-lote", "nombre_item": "x", "cantidad": 2, "precio_unitario": 1}])
        p = sql("SELECT stock_actual, disponible FROM productos WHERE id='t07-lote'")[0]
        check(p["stock_actual"] == 0 and p["disponible"] == 0, f"T07: tras pedir 2 -> stock 0 y agotado ({dict(p)})")
        r = client.patch(f"/api/admin/pedidos/{pid}/estado", json={"estado": "cancelado"}, headers=H)
        check(r.status_code == 200, f"T07: pendiente->cancelado -> 200, fue {r.status_code} {r.text[:100]}")
        p = sql("SELECT stock_actual, disponible FROM productos WHERE id='t07-lote'")[0]
        check(p["stock_actual"] == 2, f"T07: cancelar devuelve el stock (2) -> {p['stock_actual']}")
        check(p["disponible"] == 1, f"T07: cancelar re-habilita disponible=1 -> {p['disponible']}")
        r = client.patch(f"/api/admin/pedidos/{pid}/estado", json={"estado": "cancelado"}, headers=H)
        check(r.status_code == 400, f"T07: cancelar dos veces -> 400, fue {r.status_code}")
        p = sql("SELECT stock_actual FROM productos WHERE id='t07-lote'")[0]
        check(p["stock_actual"] == 2, f"T07: segunda cancelacion no suma stock otra vez ({p['stock_actual']})")

    @escenario("FINDING historicos")
    def _():
        pid = nuevo_pedido()
        sql("UPDATE pedidos SET fecha = datetime('now','-3 day'), estado='pendiente' WHERE id=?", (pid,))
        aparece = any(p["id"] == pid for p in listar().json()["pedidos"])
        print(f"FINDING: pedido 'pendiente' de hace 3 dias {'APARECE' if aparece else 'NO aparece'} en GET /api/admin/pedidos "
              f"({'inunda la pantalla con todo el historial' if aparece else 'se filtra por antiguedad'})")

print(f"\nTOTAL: {total_checks} checks, {len(fallos)} fallos")
sys.exit(1 if fallos else 0)
