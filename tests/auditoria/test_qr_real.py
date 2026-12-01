"""
(Derivado de test_t02.py) QR reales con qrcode 1.4.4.
Harness de revision de T02 (cobro con QR de Mercado Pago en el Mostrador).

Uso:   cd /tmp/hilda_test_env && python3 test_t02.py
Copiar antes el admin.html de Copilot a /tmp/hilda_test_env/templates/admin.html.

- Levanta uvicorn real en el puerto 8732 (DB temporal /tmp/t02_test.db).
- POST /api/pedidos va al servidor real; los endpoints cobro-qr se interceptan
  en el navegador con page.route y devuelven JSON enlatado por escenario.
- Se esperan segundos reales (sin reloj falso): el polling es cada 3 s y asi
  no depende de como Copilot programe el setInterval. Corre en ~1-2 minutos.
- Los modales se localizan por texto visible ("Cobrando", "Pago aprobado",
  "Cancelar cobro", "Cerrar"). Visible = algun elemento "hoja" con ese texto
  cuyo ancestro no tenga clase `hidden` ni display:none (Tailwind no carga aca).
"""
import asyncio, json, os, re, subprocess, sys, time, traceback
import urllib.request
from playwright.async_api import async_playwright

BASE = os.environ.get("T02_BASE", "/tmp/hilda_test_env")
PORT = 8732
URL = f"http://127.0.0.1:{PORT}"
DB = "/tmp/t02_test.db"
USER, PASS = "admin", "hilda-local-2026"

total = 0
fallos = 0


def check(cond, msg):
    global total, fallos
    total += 1
    if cond:
        print(f"  OK   {msg}")
    else:
        fallos += 1
        print(f"  FAIL {msg}")


def fail_scenario(nombre, exc):
    global total, fallos
    total += 1
    fallos += 1
    print(f"  FAIL {nombre}: excepcion {type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}")


STUBS = """
window.tailwind = {};
window.lucide = { createIcons(){} };
window.Chart = function(){ return { destroy(){}, update(){} }; };
"""

# Busca el elemento "hoja" que contiene el texto y dice si algun ancestro lo oculta.
JS_VISIBLE = """
(txt) => {
  const all = Array.from(document.body.querySelectorAll('*'))
    .filter(e => !['SCRIPT','STYLE','OPTION','SELECT'].includes(e.tagName));
  const hojas = all.filter(e => (e.textContent || '').includes(txt) &&
    !Array.from(e.children).some(c => (c.textContent || '').includes(txt)));
  for (const e of hojas) {
    let ok = true;
    for (let n = e; n && n !== document.documentElement; n = n.parentElement) {
      if (n.classList.contains('hidden')) { ok = false; break; }
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden') { ok = false; break; }
    }
    if (ok) return true;
  }
  return false;
}
"""

JS_CLICK = """
(txt) => {
  const vis = (b) => {
    for (let n = b; n && n !== document.documentElement; n = n.parentElement) {
      if (n.classList.contains('hidden')) return false;
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    }
    return true;
  };
  const bs = Array.from(document.querySelectorAll('button, a, [role=button]')).filter(vis);
  // primero coincidencia exacta (evita "Cerrar Caja"), luego "contiene" excluyendo "Caja"
  let b = bs.find(x => (x.textContent || '').trim() === txt)
       || bs.find(x => (x.textContent || '').includes(txt) && !/caja/i.test(x.textContent.replace(txt, '')));
  if (b) { b.click(); return true; }
  return false;
}
"""


def api(method, path, body=None, token=None):
    req = urllib.request.Request(URL + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"{}")


def arrancar_server():
    for suf in ("", "-wal", "-shm"):
        try:
            os.remove(DB + suf)
        except FileNotFoundError:
            pass
    try:
        os.remove(os.path.join(BASE, ".env"))
    except FileNotFoundError:
        pass
    env = dict(os.environ, DATABASE_PATH=DB, BACKUP_INTERVALO_HORAS="1000", PYTHONPATH=BASE)
    env.pop("MP_ACCESS_TOKEN", None)
    log = open("/tmp/t02_server.log", "w")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT),
                             "--host", "127.0.0.1"], cwd=BASE, env=env, stdout=log, stderr=log)
    for _ in range(60):
        try:
            urllib.request.urlopen(URL + "/health", timeout=1)
            return proc
        except Exception:
            if proc.poll() is not None:
                raise RuntimeError("uvicorn termino al arrancar, ver /tmp/t02_server.log")
            time.sleep(0.5)
    raise RuntimeError("el servidor no respondio /health")


class Ctx:
    """Estado de un escenario: mocks y registros."""
    def __init__(self):
        self.reqs = []          # {kind, method, url, auth, t}
        self.dialogs = []
        self.pedido_ids = []
        self.errors = []
        self.post_status = 200
        self.post_body = {"order_id": "ORDX", "estado": "created", "qr_data": "QRDATA123"}
        self.get_body = {"estado": "created"}

    def n(self, kind):
        return len([r for r in self.reqs if r["kind"] == kind])


all_page_errors = []
SESION = {}


async def nueva_pagina(browser, token_state):
    ctx_b = await browser.new_context()
    page = await ctx_b.new_page()
    c = Ctx()
    await page.add_init_script(STUBS)

    def on_err(exc):
        c.errors.append(str(exc))
        all_page_errors.append(str(exc))
    page.on("pageerror", on_err)

    async def on_dialog(d):
        c.dialogs.append(d.message)
        await d.accept()
    page.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))

    async def on_resp(r):
        try:
            if r.request.method == "POST" and re.search(r"/api/pedidos/?(\?.*)?$", r.url):
                j = await r.json()
                c.pedido_ids.append(j.get("pedido_id"))
        except Exception:
            pass
    page.on("response", lambda r: asyncio.ensure_future(on_resp(r)))

    # CDN fuera: abortar rapido
    await page.route(lambda u: not u.startswith(URL), lambda route: asyncio.ensure_future(route.abort()))

    def on_req(rq):
        if rq.method == "GET" and "/api/productos?solo_disponibles=true" in rq.url:
            c.reqs.append({"kind": "prod", "method": "GET", "url": rq.url, "auth": "", "t": time.time()})
    page.on("request", on_req)

    def registrar(kind, route):
        rq = route.request
        c.reqs.append({"kind": kind, "method": rq.method, "url": rq.url,
                       "auth": rq.headers.get("authorization", ""), "t": time.time()})

    async def h_cobro(route):
        rq = route.request
        if rq.method == "POST":
            registrar("post", route)
            await route.fulfill(status=c.post_status, content_type="application/json",
                                body=json.dumps(c.post_body))
        elif rq.method == "GET":
            registrar("get", route)
            await route.fulfill(status=200, content_type="application/json",
                                body=json.dumps(c.get_body))
        else:
            await route.continue_()

    async def h_cancel(route):
        registrar("cancel", route)
        await route.fulfill(status=200, content_type="application/json",
                            body=json.dumps({"estado": "canceled"}))

    await page.route(re.compile(r".*/api/pedidos/[^/]+/cobro-qr(\?.*)?$"), h_cobro)
    await page.route(re.compile(r".*/api/pedidos/[^/]+/cobro-qr/cancelar(\?.*)?$"), h_cancel)

    # Sesion inyectada (login por API una sola vez: el login tiene rate limit)
    await page.add_init_script(
        "try{sessionStorage.setItem('hilda_admin_token',%s);sessionStorage.setItem('hilda_user_data',%s);}catch(e){}"
        % (json.dumps(token_state["token"]), json.dumps(json.dumps(token_state["empleado"]))))
    await page.goto(URL + "/gestion-hilda")
    await page.wait_for_timeout(800)
    await page.click("#tabBtn-caja")
    await page.wait_for_selector("#mostradorProductosGrid button", state="attached", timeout=8000)
    await page.wait_for_timeout(300)
    return ctx_b, page, c


async def visible(page, txt):
    return await page.evaluate(JS_VISIBLE, txt)


async def esperar_texto(page, txt, timeout=8.0, estado=True):
    fin = time.time() + timeout
    while time.time() < fin:
        if (await visible(page, txt)) == estado:
            return True
        await page.wait_for_timeout(200)
    return (await visible(page, txt)) == estado


async def agregar_y_confirmar(page, medio):
    await page.locator("#mostradorProductosGrid button").first.click()
    await page.wait_for_timeout(200)
    await page.select_option("#mostradorMedioPago", medio, timeout=3000)
    await page.click("button[onclick='confirmarVentaMostrador()']")


async def carrito_vacio(page):
    return await page.evaluate("() => mostradorCarrito.length === 0")


def url_tiene_pedido(c, req):
    return bool(c.pedido_ids) and f"/api/pedidos/{c.pedido_ids[-1]}/cobro-qr" in req["url"]


async def sin_polling(page, c, espera=7.0, msg=""):
    await page.wait_for_timeout(600)
    antes = c.n("get")
    await page.wait_for_timeout(int(espera * 1000))
    check(c.n("get") == antes, f"{msg}: no hubo mas GET cobro-qr durante {espera:.0f}s (polling detenido; nuevos={c.n('get') - antes})")



QR_LIB = open("/tmp/qrcode-1.4.4.min.js", encoding="utf-8").read()
QR_URL = "https://cdn.jsdelivr.net/npm/qrcode@1.4.4/build/qrcode.min.js"
EMV = "00020101021243650016COM.MERCADOLIBRE02013063638f1192a-5fd1-4180-a180-8bcae3556bc35204000053030325802AR5925HILDA CAFECITO6009LA PLATA62070503***6304B8F1"
SESION = {}
errores = []

JS_PIX = """
(sel) => {
  const c = document.querySelector(sel);
  if (!c) return {existe: false};
  let oculto = false;
  for (let n = c; n && n !== document.documentElement; n = n.parentElement) {
    if (n.classList.contains('hidden') || getComputedStyle(n).display === 'none') { oculto = true; break; }
  }
  const out = {existe: true, w: c.width, h: c.height, oculto, oscuros: 0, claros: 0};
  if (c.width > 0 && c.height > 0) {
    const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    for (let i = 0; i < d.length; i += 4) {
      if (d[i+3] === 0) continue;
      if (d[i] < 50) out.oscuros++; else if (d[i] > 200) out.claros++;
    }
  }
  return out;
}
"""


async def pagina(browser, mock_cobro):
    cb = await browser.new_context()
    page = await cb.new_page()
    page.on("pageerror", lambda e: errores.append(str(e)))
    page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
    await page.add_init_script(STUBS)
    await page.add_init_script(
        "try{sessionStorage.setItem('hilda_admin_token',%s);sessionStorage.setItem('hilda_user_data',%s);}catch(e){}"
        % (json.dumps(SESION["token"]), json.dumps(json.dumps(SESION["empleado"]))))
    await page.route(lambda u: not u.startswith(URL) and u != QR_URL, lambda r: asyncio.ensure_future(r.abort()))
    await page.route(QR_URL, lambda r: asyncio.ensure_future(
        r.fulfill(status=200, content_type="application/javascript", body=QR_LIB)))
    if mock_cobro:
        async def h(route):
            if route.request.method == "POST":
                await route.fulfill(status=200, content_type="application/json",
                                    body=json.dumps({"order_id": "ORDX", "estado": "created", "qr_data": EMV}))
            else:
                await route.fulfill(status=200, content_type="application/json", body=json.dumps({"estado": "created"}))
        await page.route(re.compile(r".*/api/pedidos/[^/]+/cobro-qr(\?.*)?$"), h)
        await page.route(re.compile(r".*/api/pedidos/[^/]+/cobro-qr/cancelar(\?.*)?$"),
                         lambda r: asyncio.ensure_future(r.fulfill(status=200, content_type="application/json", body="{}")))
    await page.goto(URL + "/gestion-hilda")
    await page.wait_for_timeout(1000)
    return cb, page


def pix_ok(p):
    return p.get("existe") and p["w"] > 0 and p["oscuros"] > 0 and p["claros"] > 0


async def esc_1_2(browser):
    print("\n[1-2] Libreria y QR de Mesas")
    cb, page = await pagina(browser, False)
    try:
        t = await page.evaluate("() => typeof (window.QRCode && window.QRCode.toCanvas)")
        check(t == "function", f"typeof QRCode.toCanvas === 'function' (fue {t!r})")
        await page.click("#tabBtn-mesas")
        await page.wait_for_timeout(500)
        await page.fill("#nuevaMesaNumero", "7")
        await page.click("#view-mesas button[type=submit]")
        await page.wait_for_selector("#mesasGrid canvas", timeout=8000)
        await page.wait_for_timeout(800)
        p = await page.evaluate(JS_PIX, "#mesasGrid canvas")
        check(pix_ok(p), f"canvas de la mesa con QR dibujado ({p})")
    finally:
        await cb.close()


async def esc_3(browser):
    print("\n[3] QR real en el modal de cobro")
    cb, page = await pagina(browser, True)
    try:
        await page.click("#tabBtn-caja")
        await page.wait_for_selector("#mostradorProductosGrid button", state="attached", timeout=8000)
        await page.wait_for_timeout(300)
        await page.locator("#mostradorProductosGrid button").first.click()
        await page.select_option("#mostradorMedioPago", "Mercado Pago QR", timeout=3000)
        await page.click("button[onclick='confirmarVentaMostrador()']")
        check(await esperar_texto(page, "Cobrando", 8), "aparece el modal 'Cobrando'")
        await page.wait_for_timeout(800)
        p = await page.evaluate(JS_PIX, "#cobroQrModal canvas")
        check(p.get("existe") and not p["oculto"], f"canvas del modal visible (no hidden) ({p})")
        check(pix_ok(p), "canvas del modal con pixeles oscuros y claros")
    finally:
        await cb.close()


async def main():
    proc = None
    try:
        proc = arrancar_server()
        login = api("POST", "/api/auth/login", {"usuario": USER, "password": PASS})
        SESION.update(token=login["token"], empleado=login["empleado"])
        try:
            api("POST", "/api/caja/abrir", {}, login["token"])
        except Exception as e:
            print("aviso caja:", e)
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            for esc in (esc_1_2, esc_3):
                try:
                    await esc(browser)
                except Exception as e:
                    fail_scenario(esc.__name__, e)
            await browser.close()
        print("\n[4] Errores de pagina")
        rel = [e for e in errores if not re.search(r"lucide|tailwind|Chart", e, re.I)]
        check(not rel, f"sin errores de pagina ({rel[:3]})")
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
    print(f"\nTOTAL: {total} checks, {fallos} fallos")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    asyncio.run(main())
