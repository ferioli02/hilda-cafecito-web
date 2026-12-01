import os, sys, io, json, shutil, sqlite3, subprocess, tempfile, traceback
import urllib.request, urllib.error

BASE = "/tmp/hilda_test_env"
sys.path.insert(0, BASE)
FAKE_TOKEN = "TEST-FAKE-TOKEN-123"
ADMIN_PW = os.environ.get("ADMIN_SEED_PASSWORD", "hilda-local-2026")

# Copia de la base vieja (anterior a T01) ANTES de que nada la toque
OLD_DB_SRC = os.path.join(BASE, "test_mega.db")
OLD_DB_COPY = os.path.join(tempfile.gettempdir(), "t01_old_copy.db")
if os.path.exists(OLD_DB_COPY):
    os.remove(OLD_DB_COPY)
tiene_vieja = os.path.exists(OLD_DB_SRC)
if tiene_vieja:
    shutil.copy(OLD_DB_SRC, OLD_DB_COPY)
    # test_mega.db puede haberse regenerado despues de T01: la devolvemos al estado "viejo"
    _c = sqlite3.connect(OLD_DB_COPY)
    for _col in ("mp_order_id", "mp_estado"):
        try:
            _c.execute(f"ALTER TABLE pedidos DROP COLUMN {_col}")
        except Exception:
            pass
    _c.commit(); _c.close()

DB_PATH = os.path.join(tempfile.gettempdir(), "t01_test.db")
for suf in ("", "-wal", "-shm"):
    if os.path.exists(DB_PATH + suf):
        os.remove(DB_PATH + suf)
os.environ["DATABASE_PATH"] = DB_PATH
os.environ["BACKUP_INTERVALO_HORAS"] = "1000"
os.environ.pop("MP_ACCESS_TOKEN", None)
os.environ.pop("MP_POS_MOSTRADOR", None)

fallos = []
total_checks = 0
def check(cond, msg):
    global total_checks
    total_checks += 1
    if cond:
        print(f"OK   {msg}")
    else:
        print(f"FAIL {msg}")
        fallos.append(msg)

def escenario(nombre):
    """Decorador: ejecuta la funcion y convierte excepciones en FAIL."""
    def deco(fn):
        try:
            fn()
        except Exception as e:
            check(False, f"[{nombre}] excepcion inesperada: {type(e).__name__}: {e}")
            traceback.print_exc(limit=3)
        return fn
    return deco

# ---------------- Fake HTTP layer ----------------
class FakeResp:
    def __init__(self, data, status=200):
        self._b = json.dumps(data).encode()
        self.status = status
        self.code = status
    def read(self, *a): return self._b
    def getcode(self): return self.status
    def info(self): return {}
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def close(self): pass

llamadas = []      # lista de dicts
cola = []          # respuestas de POST /v1/orders (creacion): dict -> JSON, Exception -> raise
mp_estados = {}    # order_id -> status que devuelve GET (default "created")
get_falla = set()  # order_id cuyo GET levanta HTTP 500
cancel_falla = set()
API = "https://api.mercadopago.com"

def _resp_error(url, code):
    return urllib.error.HTTPError(url, code, "Err", {}, io.BytesIO(b'{"message":"bad"}'))

def fake_urlopen(req, data=None, timeout=None, *a, **kw):
    if isinstance(req, str):
        url, metodo, hdrs, body = req, ("POST" if data else "GET"), {}, data
    else:
        url = req.full_url
        metodo = req.get_method()
        hdrs = {k.lower(): v for k, v in req.header_items()}
        body = req.data if req.data is not None else data
    js = None
    if body:
        try:
            js = json.loads(body.decode() if isinstance(body, bytes) else body)
        except Exception:
            js = "<no-json>"
    llamadas.append({"method": metodo, "url": url, "headers": hdrs, "json": js})
    path = url[len(API):] if url.startswith(API) else url
    if metodo == "POST" and path == "/v1/orders":
        if not cola:
            raise AssertionError("fake_urlopen: creacion de order sin respuesta configurada")
        nxt = cola.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return FakeResp(nxt)
    if metodo == "GET" and path.startswith("/v1/orders/"):
        oid = path.split("/")[3]
        if oid in get_falla:
            raise _resp_error(url, 500)
        return FakeResp({"id": oid, "status": mp_estados.get(oid, "created"), "status_detail": "accredited" if mp_estados.get(oid) == "processed" else None})
    if metodo == "POST" and path.startswith("/v1/orders/") and path.endswith("/cancel"):
        oid = path.split("/")[3]
        if oid in cancel_falla:
            raise _resp_error(url, 500)
        mp_estados[oid] = "canceled"
        return FakeResp({"id": oid, "status": "canceled"})
    raise AssertionError(f"fake_urlopen: llamada no prevista {metodo} {url}")

def preparar(*respuestas):
    """Limpia el registro y configura las respuestas de creacion de order."""
    llamadas.clear()
    cola.clear()
    cola.extend(respuestas)

def creaciones():
    return [c for c in llamadas if c["method"] == "POST" and c["url"] == API + "/v1/orders"]

def http_error():
    return urllib.error.HTTPError("https://api.mercadopago.com/v1/orders", 400, "Bad Request", {}, io.BytesIO(b'{"message":"bad"}'))

def limpiar_pendientes():
    """Aisla escenarios: deja ningun pedido con mp_estado='created'."""
    con = sqlite3.connect(DB_PATH)
    con.execute("UPDATE pedidos SET mp_estado='canceled' WHERE mp_estado='created'")
    con.commit(); con.close()

def set_order(pid, oid, estado="created"):
    con = sqlite3.connect(DB_PATH)
    con.execute("UPDATE pedidos SET mp_order_id=?, mp_estado=? WHERE id=?", (oid, estado, pid))
    con.commit(); con.close()

def db_fila(pedido_id):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        return con.execute("SELECT * FROM pedidos WHERE id=?", (pedido_id,)).fetchone()
    finally:
        con.close()

# ---------------- Check 1b: migracion sobre base vieja (subproceso) ----------------
@escenario("migracion base vieja")
def _():
    if not tiene_vieja:
        check(False, "base vieja test_mega.db no existe para probar migracion")
        return
    con = sqlite3.connect(OLD_DB_COPY)
    antes = [r[1] for r in con.execute("PRAGMA table_info(pedidos)")]
    con.close()
    check("mp_order_id" not in antes and "mp_estado" not in antes,
          "base vieja: antes de migrar NO tiene mp_order_id ni mp_estado (precondicion)")
    code = ("import sys; sys.path.insert(0, %r)\n"
            "from fastapi.testclient import TestClient\n"
            "from app.main import app\n"
            "with TestClient(app) as c: pass\n") % BASE
    env = dict(os.environ, DATABASE_PATH=OLD_DB_COPY)
    env.pop("MP_ACCESS_TOKEN", None)
    p = subprocess.run([sys.executable, "-c", code], env=env, cwd=BASE, capture_output=True, text=True, timeout=120)
    check(p.returncode == 0, f"base vieja: la app arranca sobre la base vieja (rc={p.returncode}) {p.stderr[-300:]}")
    con = sqlite3.connect(OLD_DB_COPY)
    despues = [r[1] for r in con.execute("PRAGMA table_info(pedidos)")]
    con.close()
    check("mp_order_id" in despues, "base vieja migrada: existe columna mp_order_id")
    check("mp_estado" in despues, "base vieja migrada: existe columna mp_estado")

# ---------------- Static check (13) ----------------
@escenario("static")
def _():
    src = open(os.path.join(BASE, "app", "mp_qr.py")).read()
    import re
    imports = "\n".join(l for l in src.splitlines() if re.match(r"\s*(import|from)\s", l))
    for lib in ("requests", "httpx", "mercadopago"):
        check(not re.search(rf"\b{lib}\b", imports), f"mp_qr.py no importa '{lib}'")
    check("/instore/" not in src, "mp_qr.py no usa la API vieja /instore/")
    check("X-Allow-Cancelable-Status" not in src, "mp_qr.py no usa X-Allow-Cancelable-Status")

# ---------------- App ----------------
if os.path.exists(os.path.join(BASE, ".env")):
    check(False, "existe /tmp/hilda_test_env/.env: borrarlo antes de correr el test")

app = None
mp_qr = None
try:
    from fastapi.testclient import TestClient
    from app.main import app
except Exception as e:
    check(False, f"importar app.main fallo: {type(e).__name__}: {e}")

if app is not None:
    urllib.request.urlopen = fake_urlopen
    try:
        import app.mp_qr as mp_qr
        if hasattr(mp_qr, "urlopen"):
            mp_qr.urlopen = fake_urlopen
    except Exception as e:
        check(False, f"importar app.mp_qr fallo: {type(e).__name__}: {e}")

    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"usuario": "admin", "password": ADMIN_PW})
        H = {"Authorization": f"Bearer {login.json()['token']}"}
        prod = client.get("/api/productos").json()[0]

        def nuevo_pedido(cant=1):
            try:
                from app import rate_limit
                rate_limit._intentos.clear()  # el limitador en memoria (10 pedidos/min) no es parte de lo que se prueba
            except Exception:
                pass
            r = client.post("/api/pedidos", json={
                "cliente_nombre": "Test T01", "tiempo_retiro": "En el local", "medio_pago": "Mercado Pago",
                "total": 0,
                "items": [{"producto_id": prod["id"], "nombre_item": prod["nombre"], "cantidad": cant, "precio_unitario": prod["precio"]}]})
            assert r.status_code == 201, f"crear pedido -> {r.status_code} {r.text}"
            return r.json()["pedido_id"]

        def hdr(call, nombre):
            return call["headers"].get(nombre.lower())

        pedidos = {}

        # 1. columnas en base nueva
        @escenario("columnas")
        def _():
            con = sqlite3.connect(DB_PATH)
            cols = [r[1] for r in con.execute("PRAGMA table_info(pedidos)")]
            con.close()
            check("mp_order_id" in cols, "base nueva: columna pedidos.mp_order_id existe")
            check("mp_estado" in cols, "base nueva: columna pedidos.mp_estado existe")

        # 2. 401 sin token
        @escenario("401")
        def _():
            pid = nuevo_pedido()
            for metodo, ruta in (("post", f"/api/pedidos/{pid}/cobro-qr"),
                                 ("get", f"/api/pedidos/{pid}/cobro-qr"),
                                 ("post", f"/api/pedidos/{pid}/cobro-qr/cancelar")):
                preparar({"id": "X", "status": "created"})
                r = getattr(client, metodo)(ruta)
                check(r.status_code == 401, f"sin token admin {metodo.upper()} {ruta.split('/api')[1]} -> 401, fue {r.status_code}")
                check(len(llamadas) == 0, f"sin token admin {metodo.upper()} no llama a Mercado Pago")

        # 3. 503 sin token MP
        @escenario("503")
        def _():
            os.environ.pop("MP_ACCESS_TOKEN", None)
            pid = nuevo_pedido()
            preparar({"id": "X", "status": "created"})
            r = client.post(f"/api/pedidos/{pid}/cobro-qr", headers=H)
            check(r.status_code == 503, f"sin MP_ACCESS_TOKEN POST cobro-qr -> 503, fue {r.status_code} {r.text[:150]}")
            check("MP_ACCESS_TOKEN" in r.text, "503: el detalle menciona MP_ACCESS_TOKEN")
            check(len(llamadas) == 0, "503: no se llamo a Mercado Pago")

        os.environ["MP_ACCESS_TOKEN"] = FAKE_TOKEN

        def items_db(pid):
            con = sqlite3.connect(DB_PATH)
            con.row_factory = sqlite3.Row
            try:
                return [dict(r) for r in con.execute("SELECT producto_id, nombre_item, cantidad, precio_unitario FROM pedido_items WHERE pedido_id=?", (pid,))]
            finally:
                con.close()

        # 4/6/7 + T05. camino feliz
        @escenario("feliz")
        def _():
            pid = nuevo_pedido(2)
            pedidos["feliz"] = pid
            total = db_fila(pid)["total"]
            preparar({"id": "ORD01TEST", "status": "created", "type_response": {"qr_data": "00020101TESTQR"}})
            r = client.post(f"/api/pedidos/{pid}/cobro-qr", headers=H)
            check(r.status_code == 200, f"POST cobro-qr -> 200, fue {r.status_code} {r.text[:200]}")
            j = r.json() if r.status_code == 200 else {}
            check(j.get("order_id") == "ORD01TEST", f"respuesta order_id == ORD01TEST ({j.get('order_id')})")
            check(j.get("estado") == "created", f"respuesta estado == created ({j.get('estado')})")
            check(j.get("qr_data") == "00020101TESTQR", f"respuesta qr_data correcto ({j.get('qr_data')})")
            check(len(llamadas) == 1, f"sin pendientes: exactamente 1 llamada a MP (fueron {len(llamadas)})")
            c = creaciones()[0]
            b = c["json"] or {}
            check(c["method"] == "POST", f"MP: metodo POST ({c['method']})")
            check(c["url"] == "https://api.mercadopago.com/v1/orders", f"MP: URL exacta ({c['url']})")
            check(hdr(c, "Authorization") == f"Bearer {FAKE_TOKEN}", "MP: header Authorization Bearer <token>")
            check(bool(hdr(c, "X-Idempotency-Key")), "MP: header X-Idempotency-Key presente y no vacio")
            check(hdr(c, "Content-Type") == "application/json", f"MP: Content-Type application/json ({hdr(c, 'Content-Type')})")
            check(b.get("type") == "qr", f"body type == qr ({b.get('type')})")
            esperado = f"{total}.00"
            check(b.get("total_amount") == esperado, f"body total_amount == '{esperado}' (total de la DB) -> {b.get('total_amount')!r}")
            try:
                pay = b["transactions"]["payments"][0]["amount"]
            except Exception:
                pay = None
            check(pay == b.get("total_amount") and pay is not None, f"payments[0].amount == total_amount ({pay!r})")
            check(b.get("external_reference") == f"pedido-{pid}", f"external_reference == pedido-{pid} ({b.get('external_reference')})")
            check(b.get("expiration_time") == "PT15M", f"expiration_time == PT15M ({b.get('expiration_time')})")
            qr = (b.get("config") or {}).get("qr") or {}
            check(qr.get("external_pos_id") == "HILDAMOSTRADOR", f"config.qr.external_pos_id == HILDAMOSTRADOR ({qr.get('external_pos_id')})")
            check(qr.get("mode") == "hybrid", f"config.qr.mode == hybrid ({qr.get('mode')})")
            check("payer" not in b, "body no tiene 'payer'")
            # T05: items + description
            check(b.get("description") == f"Hilda Cafecito - Pedido #{pid}", f"description == 'Hilda Cafecito - Pedido #{pid}' ({b.get('description')!r})")
            its = b.get("items")
            check(isinstance(its, list) and len(its) == len(items_db(pid)) and len(its) > 0, f"T05: un item por producto ({its})")
            if isinstance(its, list) and its:
                dbi = {str(x["producto_id"]): x for x in items_db(pid)}
                ok_campos = True
                for it in its:
                    d = dbi.get(str(it.get("external_code")))
                    if (not d or it.get("title") != d["nombre_item"]
                            or it.get("unit_price") != f"{d['precio_unitario']:.2f}"
                            or it.get("quantity") != d["cantidad"] or not isinstance(it.get("quantity"), int)
                            or it.get("unit_measure") != "unit"):
                        ok_campos = False
                check(ok_campos, f"T05: cada item con title=nombre, unit_price '0.00', quantity int, unit_measure unit, external_code=producto_id ({its})")
                from decimal import Decimal
                suma = sum(Decimal(it["unit_price"]) * it["quantity"] for it in its)
                check(suma == Decimal(b.get("total_amount", "-1")), f"T05: sum(unit_price*quantity) == total_amount ({suma} vs {b.get('total_amount')})")
            fila = db_fila(pid)
            check(fila["mp_order_id"] == "ORD01TEST", f"DB mp_order_id == ORD01TEST ({fila['mp_order_id']})")
            check(fila["mp_estado"] == "created", f"DB mp_estado == created ({fila['mp_estado']})")

            # 7. idempotency keys distintas (en otro pedido: re-pedir el mismo cancelaria ORD01TEST)
            k1 = hdr(c, "X-Idempotency-Key")
            pid2 = nuevo_pedido()
            preparar({"id": "ORD01B", "status": "created", "type_response": {"qr_data": "QRB"}})
            r2 = client.post(f"/api/pedidos/{pid2}/cobro-qr", headers=H)
            check(r2.status_code == 200, f"segundo POST cobro-qr (otro pedido) -> 200, fue {r2.status_code}")
            cs = creaciones()
            k2 = hdr(cs[0], "X-Idempotency-Key") if cs else None
            check(bool(k1) and bool(k2) and k1 != k2, f"dos POST seguidos -> X-Idempotency-Key distintas ({k1} vs {k2})")

        # T05: cupon -> un solo item "Pedido #id"
        @escenario("T05 cupon")
        def _():
            limpiar_pendientes()
            email = "t01cupon@test.com"
            client.post("/api/usuarios/registro", json={"nombre": "Cupon", "email": email, "password": "clave123"})
            lg = client.post("/api/usuarios/login", json={"email": email, "password": "clave123"})
            uid = lg.json()["id"]
            r = client.post("/api/pedidos", json={
                "usuario_id": uid, "aplica_cupon": True, "cliente_nombre": "Cupon", "tiempo_retiro": "En el local",
                "medio_pago": "Mercado Pago", "total": 0,
                "items": [{"producto_id": prod["id"], "nombre_item": prod["nombre"], "cantidad": 1, "precio_unitario": prod["precio"]}]})
            check(r.status_code == 201, f"T05: pedido con cupon -> 201, fue {r.status_code} {r.text[:120]}")
            pid = r.json()["pedido_id"]
            total = db_fila(pid)["total"]
            sub = sum(x["precio_unitario"] * x["cantidad"] for x in items_db(pid))
            check(total != sub, f"T05: con cupon total ({total}) != suma de items ({sub})")
            preparar({"id": "ORDCUP", "status": "created", "type_response": {"qr_data": "QRC"}})
            r = client.post(f"/api/pedidos/{pid}/cobro-qr", headers=H)
            check(r.status_code == 200, f"T05: cobro-qr con cupon -> 200, fue {r.status_code} {r.text[:120]}")
            b = (creaciones()[0]["json"] if creaciones() else {}) or {}
            its = b.get("items")
            check(isinstance(its, list) and len(its) == 1 and its[0].get("title") == f"Pedido #{pid}", f"T05: un solo item 'Pedido #{pid}' ({its})")
            if isinstance(its, list) and its:
                check(its[0].get("unit_price") == f"{total}.00" and its[0].get("quantity") == 1,
                      f"T05: item unico por el total ({its[0].get('unit_price')} x {its[0].get('quantity')})")
            check(b.get("total_amount") == f"{total}.00", f"T05: total_amount == total con descuento ({b.get('total_amount')})")
            check(b.get("description") == f"Hilda Cafecito - Pedido #{pid}", "T05: description con cupon correcta")

        # T01b: reconciliacion de orders pendientes
        @escenario("T01b reconciliacion")
        def _():
            limpiar_pendientes()
            pA, pB, pN = nuevo_pedido(), nuevo_pedido(), nuevo_pedido()
            set_order(pA, "ORD_A", "created"); mp_estados["ORD_A"] = "created"
            set_order(pB, "ORD_B", "created"); mp_estados["ORD_B"] = "processed"
            preparar({"id": "ORD_N", "status": "created", "type_response": {"qr_data": "QRN"}})
            r = client.post(f"/api/pedidos/{pN}/cobro-qr", headers=H)
            check(r.status_code == 200, f"T01b: cobro con pendientes -> 200, fue {r.status_code} {r.text[:150]}")
            urls = [(c["method"], c["url"]) for c in llamadas]
            check(("GET", API + "/v1/orders/ORD_A") in urls, "T01b: consulta la order pendiente A")
            check(("GET", API + "/v1/orders/ORD_B") in urls, "T01b: consulta la order pendiente B")
            check(("POST", API + "/v1/orders/ORD_A/cancel") in urls, "T01b: cancela A (seguia created)")
            check(("POST", API + "/v1/orders/ORD_B/cancel") not in urls, "T01b: NO cancela B (ya estaba processed)")
            check(db_fila(pA)["mp_estado"] == "canceled", f"T01b: DB A canceled ({db_fila(pA)['mp_estado']})")
            check(db_fila(pB)["mp_estado"] == "processed", f"T01b: DB B processed ({db_fila(pB)['mp_estado']})")
            cr = [k for k, c in enumerate(llamadas) if c in creaciones()]
            ult_recon = max([k for k, c in enumerate(llamadas) if c not in creaciones()] or [-1])
            check(len(cr) == 1 and cr[0] > ult_recon, "T01b: la order nueva se crea DESPUES de reconciliar")
            check(db_fila(pN)["mp_order_id"] == "ORD_N" and db_fila(pN)["mp_estado"] == "created", "T01b: pedido nuevo con ORD_N created")

            # el mismo pedido con order pendiente: se cancela la vieja y se crea una nueva
            limpiar_pendientes()
            pS = nuevo_pedido()
            set_order(pS, "ORD_S1", "created"); mp_estados["ORD_S1"] = "created"
            preparar({"id": "ORD_S2", "status": "created", "type_response": {"qr_data": "QRS"}})
            r = client.post(f"/api/pedidos/{pS}/cobro-qr", headers=H)
            urls = [(c["method"], c["url"]) for c in llamadas]
            check(r.status_code == 200 and ("POST", API + "/v1/orders/ORD_S1/cancel") in urls, "T01b: mismo pedido con order pendiente -> cancela la vieja")
            check(db_fila(pS)["mp_order_id"] == "ORD_S2" and db_fila(pS)["mp_estado"] == "created", f"T01b: mismo pedido queda con la nueva order ({db_fila(pS)['mp_order_id']})")

            # el pedido pedido ya estaba pagado en MP -> 409 sin crear
            limpiar_pendientes()
            pP = nuevo_pedido()
            set_order(pP, "ORD_P", "created"); mp_estados["ORD_P"] = "processed"
            preparar({"id": "ORD_P2", "status": "created", "type_response": {"qr_data": "X"}})
            r = client.post(f"/api/pedidos/{pP}/cobro-qr", headers=H)
            check(r.status_code == 409, f"T01b: pedido pagado en MP -> 409, fue {r.status_code}")
            check(len(creaciones()) == 0, "T01b: 409 sin crear order nueva")
            check(("POST", API + "/v1/orders/ORD_P/cancel") not in [(c["method"], c["url"]) for c in llamadas], "T01b: 409 sin cancelar la order pagada")
            check(db_fila(pP)["mp_estado"] == "processed", f"T01b: DB actualizada a processed ({db_fila(pP)['mp_estado']})")

            # GET de una pendiente falla con 500 -> igual crea la nueva
            limpiar_pendientes()
            pE, pM = nuevo_pedido(), nuevo_pedido()
            set_order(pE, "ORD_E", "created"); get_falla.add("ORD_E")
            preparar({"id": "ORD_M", "status": "created", "type_response": {"qr_data": "QRM"}})
            r = client.post(f"/api/pedidos/{pM}/cobro-qr", headers=H)
            get_falla.discard("ORD_E")
            check(r.status_code == 200, f"T01b: GET pendiente da 500 -> igual 200, fue {r.status_code} {r.text[:120]}")
            check(len(creaciones()) == 1 and db_fila(pM)["mp_order_id"] == "ORD_M", "T01b: la order nueva se creo igual")
            check(db_fila(pE)["mp_estado"] == "created", "T01b: la pendiente que fallo queda sin tocar")

        # 5. el cliente no puede cambiar el monto
        @escenario("monto cliente")
        def _():
            limpiar_pendientes()
            pid = nuevo_pedido(3)
            total = db_fila(pid)["total"]
            preparar({"id": "ORD03TEST", "status": "created", "type_response": {"qr_data": "QR3"}})
            r = client.post(f"/api/pedidos/{pid}/cobro-qr", headers=H, json={"total": 1, "monto": 1})
            check(r.status_code == 200, f"POST con body trucho -> 200, fue {r.status_code} {r.text[:150]}")
            cs = creaciones()
            ta = cs[0]["json"].get("total_amount") if cs and isinstance(cs[0]["json"], dict) else None
            check(ta == f"{total}.00", f"el monto sale de la DB, no del cliente ({ta!r} vs '{total}.00')")

        # 8/9. GET y luego 409
        @escenario("get y 409")
        def _():
            pid = pedidos.get("feliz")
            if pid is None:
                check(False, "no hay pedido del camino feliz para GET")
                return
            limpiar_pendientes()
            preparar()
            mp_estados["ORD01TEST"] = "processed"
            r = client.get(f"/api/pedidos/{pid}/cobro-qr", headers=H)
            check(r.status_code == 200, f"GET cobro-qr -> 200, fue {r.status_code} {r.text[:150]}")
            j = r.json() if r.status_code == 200 else {}
            check(len(llamadas) == 1, f"GET: 1 llamada a MP (fueron {len(llamadas)})")
            if llamadas:
                check(llamadas[0]["method"] == "GET", f"GET: metodo GET ({llamadas[0]['method']})")
                check(llamadas[0]["url"] == "https://api.mercadopago.com/v1/orders/ORD01TEST", f"GET: URL ({llamadas[0]['url']})")
            check(j.get("estado") == "processed", f"GET: estado processed ({j.get('estado')})")
            check(db_fila(pid)["mp_estado"] == "processed", f"GET: DB mp_estado == processed ({db_fila(pid)['mp_estado']})")
            preparar({"id": "ORD09", "status": "created", "type_response": {"qr_data": "X"}})
            r = client.post(f"/api/pedidos/{pid}/cobro-qr", headers=H)
            check(r.status_code == 409, f"POST cobro-qr en pedido ya pagado -> 409, fue {r.status_code}")
            check(len(creaciones()) == 0, "409: no se creo order en Mercado Pago")

        # 10. cancelar
        @escenario("cancelar")
        def _():
            limpiar_pendientes()
            pid = nuevo_pedido()
            preparar({"id": "ORD02TEST", "status": "created", "type_response": {"qr_data": "QR2"}})
            client.post(f"/api/pedidos/{pid}/cobro-qr", headers=H)
            preparar()
            r = client.post(f"/api/pedidos/{pid}/cobro-qr/cancelar", headers=H)
            check(r.status_code == 200, f"cancelar -> 200, fue {r.status_code} {r.text[:150]}")
            check(len(llamadas) == 1, f"cancelar: 1 llamada a MP (fueron {len(llamadas)})")
            if llamadas:
                c = llamadas[0]
                check(c["method"] == "POST", f"cancelar: metodo POST ({c['method']})")
                check(c["url"] == "https://api.mercadopago.com/v1/orders/ORD02TEST/cancel", f"cancelar: URL ({c['url']})")
                check(bool(hdr(c, "X-Idempotency-Key")), "cancelar: tiene X-Idempotency-Key")
                check(hdr(c, "X-Allow-Cancelable-Status") is None, "cancelar: NO manda X-Allow-Cancelable-Status")
            j = r.json() if r.status_code == 200 else {}
            check(j.get("estado") == "canceled", f"cancelar: estado canceled ({j.get('estado')})")
            check(db_fila(pid)["mp_estado"] == "canceled", f"cancelar: DB mp_estado == canceled ({db_fila(pid)['mp_estado']})")

        # 11. 404
        @escenario("404")
        def _():
            preparar({"id": "X", "status": "created"})
            r = client.post("/api/pedidos/999999/cobro-qr", headers=H)
            check(r.status_code == 404 and r.json().get("detail") != "Not Found", f"POST cobro-qr pedido inexistente -> 404 propio del endpoint (no ruta inexistente), fue {r.status_code} {r.text[:80]}")
            check(len(llamadas) == 0, "404: no se llamo a Mercado Pago")
            pid = nuevo_pedido()
            preparar({"id": "X", "status": "created"})
            r = client.get(f"/api/pedidos/{pid}/cobro-qr", headers=H)
            check(r.status_code == 404 and r.json().get("detail") != "Not Found", f"GET cobro-qr sin order previa -> 404 propio del endpoint, fue {r.status_code} {r.text[:80]}")
            check(len(llamadas) == 0, "404 GET: no se llamo a Mercado Pago")

        # 12. error de MP
        @escenario("502")
        def _():
            limpiar_pendientes()
            pid = nuevo_pedido()
            preparar(http_error())
            r = client.post(f"/api/pedidos/{pid}/cobro-qr", headers=H)
            check(r.status_code == 502, f"error HTTP 400 de MP -> 502, fue {r.status_code} {r.text[:150]}")
            check(FAKE_TOKEN not in r.text, "502: la respuesta no contiene el token")
            check(len(creaciones()) == 1, f"502: se intento crear la order en MP (fueron {len(creaciones())})")

os.environ.pop("MP_ACCESS_TOKEN", None)
print(f"\nTOTAL: {total_checks} checks, {len(fallos)} fallos")
sys.exit(1 if fallos else 0)
