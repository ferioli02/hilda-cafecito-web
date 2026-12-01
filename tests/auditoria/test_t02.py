"""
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
window.QRCode = { toCanvas: (canvas, text, opts, cb) => {
  window.__qrDibujado = text;
  if (typeof opts === 'function') opts(null); else if (cb) cb(null);
  return Promise.resolve();
} };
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


# ---------------------------------------------------------------- escenarios
async def esc_A(browser):
    print("\n[A] Opcion 'Mercado Pago QR' en el select")
    cb, page, c = await nueva_pagina(browser, SESION)
    try:
        vals = await page.eval_on_selector_all("#mostradorMedioPago option", "els => els.map(e => e.value)")
        check("Mercado Pago QR" in vals, f"el select tiene la opcion 'Mercado Pago QR' (opciones: {vals})")
    finally:
        await cb.close()


async def esc_B(browser):
    print("\n[B] Efectivo sin cambios")
    cb, page, c = await nueva_pagina(browser, SESION)
    try:
        await agregar_y_confirmar(page, "Efectivo")
        await page.wait_for_timeout(1500)
        check(any("Venta registrada" in d for d in c.dialogs), f"alert 'Venta registrada' (dialogs: {c.dialogs})")
        check(c.n("post") == 0 and c.n("get") == 0 and c.n("cancel") == 0, "ningun request a cobro-qr con Efectivo")
        check(not await visible(page, "Cobrando"), "no hay modal 'Cobrando' con Efectivo")
    finally:
        await cb.close()


async def iniciar_mp(page, c):
    await agregar_y_confirmar(page, "Mercado Pago QR")


async def esc_C(browser):
    print("\n[C] MP QR, camino feliz")
    cb, page, c = await nueva_pagina(browser, SESION)
    try:
        await iniciar_mp(page, c)
        ok = await esperar_texto(page, "Cobrando", 8)
        check(ok, "aparece el modal con 'Cobrando'")
        check(c.n("post") == 1, f"POST cobro-qr llamado una vez (fue {c.n('post')})")
        p = next((r for r in c.reqs if r["kind"] == "post"), None)
        check(p is not None and re.match(r"Bearer\s+\S+", p["auth"] or "") is not None,
              f"POST cobro-qr con Authorization Bearer no vacio ({(p or {}).get('auth', '')[:20]!r})")
        check(p is not None and url_tiene_pedido(c, p),
              f"la URL contiene el pedido real {c.pedido_ids} ({(p or {}).get('url')})")
        qr = await page.evaluate("() => window.__qrDibujado")
        check(qr == "QRDATA123", f"QR dibujado con qr_data (window.__qrDibujado={qr!r})")
        g = next((r for r in c.reqs if r["kind"] == "get"), None)
        if g:
            check(bool(g["auth"]), "GET cobro-qr manda Authorization")
        # aprobar
        c.get_body = {"estado": "processed", "detalle_estado": "accredited"}
        check(await esperar_texto(page, "Pago aprobado", 7), "aparece 'Pago aprobado'")
        cerro = await esperar_texto(page, "Cobrando", 6, estado=False) and await esperar_texto(page, "Pago aprobado", 1, estado=False)
        check(cerro, "el modal se cierra solo (~2 s tras aprobar)")
        await page.wait_for_timeout(500)
        check(await carrito_vacio(page), "el carrito del mostrador quedo vacio")
        await sin_polling(page, c, 7, "tras cerrar")
    finally:
        await cb.close()


async def esc_D(browser):
    print("\n[D] Cobro expirado")
    cb, page, c = await nueva_pagina(browser, SESION)
    try:
        await iniciar_mp(page, c)
        check(await esperar_texto(page, "Cobrando", 8), "aparece el modal con 'Cobrando'")
        c.get_body = {"estado": "expired"}
        pid = c.pedido_ids[-1] if c.pedido_ids else "?"
        ok = await esperar_texto(page, f"#{pid}", 8)
        check(ok, f"mensaje con el numero de pedido #{pid}")
        check(await esperar_texto(page, "No se cobró", 1), "mensaje 'No se cobró'")
        check(await page.evaluate(JS_CLICK, "Cerrar"), "hay boton 'Cerrar' visible y se le hizo click")
        await page.wait_for_timeout(500)
        check(not await visible(page, "Cobrando") and not await visible(page, "No se cobró"), "el modal se cerro")
        await sin_polling(page, c, 7, "tras cerrar")
    finally:
        await cb.close()


async def esc_E(browser):
    print("\n[E] Boton 'Cancelar cobro'")
    cb, page, c = await nueva_pagina(browser, SESION)
    try:
        await iniciar_mp(page, c)
        check(await esperar_texto(page, "Cobrando", 8), "aparece el modal con 'Cobrando'")
        await page.wait_for_timeout(3500)  # deja pasar al menos un ciclo de polling
        check(c.n("get") >= 1, f"el polling consulto GET cobro-qr (veces: {c.n('get')})")
        check(await page.evaluate(JS_CLICK, "Cancelar cobro"), "boton 'Cancelar cobro' encontrado y clickeado")
        await page.wait_for_timeout(1000)
        cr = next((r for r in c.reqs if r["kind"] == "cancel"), None)
        check(cr is not None and cr["method"] == "POST", "POST .../cobro-qr/cancelar realizado")
        check(cr is not None and bool(cr["auth"]), "cancelar manda Authorization")
        check(not await visible(page, "Cobrando"), "el modal se cerro")
        await sin_polling(page, c, 7, "tras cancelar")
    finally:
        await cb.close()


async def esc_F(browser):
    print("\n[F] Backend 503 (MP no configurado)")
    cb, page, c = await nueva_pagina(browser, SESION)
    try:
        c.post_status = 503
        c.post_body = {"detail": "Mercado Pago no está configurado: falta MP_ACCESS_TOKEN en el archivo .env"}
        await iniciar_mp(page, c)
        await page.wait_for_timeout(2500)
        check(any("MP_ACCESS_TOKEN" in d for d in c.dialogs), f"alert con 'MP_ACCESS_TOKEN' (dialogs: {c.dialogs})")
        check(not await visible(page, "Cobrando"), "no hay modal 'Cobrando' abierto")
        await page.wait_for_timeout(3500)
        check(c.n("get") == 0, f"sin polling tras el 503 (GET={c.n('get')})")
    finally:
        await cb.close()


async def esc_H(browser):
    print("\n[H] 'Cerrar' (texto) durante la aprobacion")
    cb, page, c = await nueva_pagina(browser, SESION)
    try:
        await iniciar_mp(page, c)
        check(await esperar_texto(page, "Cobrando", 8), "aparece el modal con 'Cobrando'")
        c.get_body = {"estado": "processed", "detalle_estado": "accredited"}
        check(await esperar_texto(page, "Pago aprobado", 7), "aparece 'Pago aprobado'")
        t_aprob = time.time()
        clic = await page.evaluate(JS_CLICK, "Cerrar")
        check(clic, "boton 'Cerrar' (texto exacto) clickeado durante la ventana de 2 s")
        await page.wait_for_timeout(3500)
        check(not await visible(page, "Pago aprobado") and not await visible(page, "Cobrando"), "el modal esta cerrado")
        check(await carrito_vacio(page), "el carrito del mostrador quedo vacio")
        prods = [r for r in c.reqs if r["kind"] == "prod" and r["t"] >= t_aprob - 0.5]
        check(len(prods) >= 1, f"se re-pidio /api/productos?solo_disponibles=true tras la aprobacion (veces: {len(prods)})")
        await sin_polling(page, c, 7, "tras cerrar")
    finally:
        await cb.close()


JS_X = """
() => {
  const m = document.getElementById('cobroQrModal');
  const b = m && m.querySelector('button[aria-label="Cerrar"]');
  if (!b) return false;
  b.click(); return true;
}
"""


async def esc_I(browser):
    print("\n[I] X (aria-label) del modal")
    cb, page, c = await nueva_pagina(browser, SESION)
    try:
        await iniciar_mp(page, c)
        check(await esperar_texto(page, "Cobrando", 8), "aparece el modal con 'Cobrando'")
        await page.wait_for_timeout(1000)
        check(await page.evaluate(JS_X), "X (aria-label=Cerrar en #cobroQrModal) clickeada mientras espera")
        await page.wait_for_timeout(1200)
        check(c.n("cancel") == 1, f"POST .../cancelar realizado (veces: {c.n('cancel')})")
        check(not await visible(page, "Cobrando"), "el modal se cerro")
        await sin_polling(page, c, 7, "tras la X")
        # contraste: estado final -> sin cancelar
        print("  -- contraste: X tras estado final")
        await page.locator("#mostradorProductosGrid button").first.click()
        await page.wait_for_timeout(200)
        await page.select_option("#mostradorMedioPago", "Mercado Pago QR", timeout=3000)
        c.get_body = {"estado": "created"}
        antes = c.n("cancel")
        await page.click("button[onclick='confirmarVentaMostrador()']")
        check(await esperar_texto(page, "Cobrando", 8), "segundo cobro: aparece el modal")
        c.get_body = {"estado": "expired"}
        check(await esperar_texto(page, "No se cobró", 8), "estado expired: aparece 'No se cobró'")
        check(await page.evaluate(JS_X), "X clickeada tras estado final")
        await page.wait_for_timeout(1200)
        check(not await visible(page, "Cobrando") and not await visible(page, "No se cobró"), "el modal se cerro")
        check(c.n("cancel") == antes, f"no se hizo POST cancelar tras estado final (nuevos: {c.n('cancel') - antes})")
    finally:
        await cb.close()


async def esc_K(browser):
    print("\n[K] Boton 'QR fijo para imprimir'")
    cb, page, c = await nueva_pagina(browser, SESION)
    estado = {"status": 200, "body": {}}
    qreqs = []

    async def h_qr(route):
        qreqs.append({"auth": route.request.headers.get("authorization", ""), "method": route.request.method})
        await route.fulfill(status=estado["status"], content_type="application/json", body=json.dumps(estado["body"]))
    await page.route(re.compile(r".*/api/mp/qr-mostrador(\?.*)?$"), h_qr)
    IMG = "https://example.com/qr/imagen.png"
    PDF = "https://example.com/qr/plantilla.pdf"
    TIMG = "https://example.com/qr/plantilla.png"
    try:
        # 1) OK con https
        estado.update(status=200, body={"image": IMG, "template_document": PDF, "template_image": TIMG})
        check(await page.evaluate(JS_CLICK, "QR fijo para imprimir"), "boton 'QR fijo para imprimir' clickeado")
        ok = await esperar_texto(page, "Plantilla para imprimir", 5)
        check(ok, "el modal del QR fijo esta abierto")
        check(len(qreqs) >= 1 and re.match(r"Bearer\s+\S+", qreqs[0]["auth"] or "") is not None,
              f"GET qr-mostrador con Authorization Bearer ({qreqs[:1]})")
        src = await page.get_attribute("#qrFijoMostradorModal img", "src")
        check(src == IMG, f"img src == URL de la imagen ({src!r})")
        links = await page.eval_on_selector_all("#qrFijoMostradorModal a", "els => els.map(a => ({t: a.textContent.trim(), h: a.getAttribute('href'), tg: a.getAttribute('target'), rel: a.getAttribute('rel') || ''}))")
        pdf_l = next((l for l in links if "PDF" in l["t"]), None)
        img_l = next((l for l in links if "Imagen" in l["t"]), None)
        check(pdf_l is not None and pdf_l["h"] == PDF, f"link PDF href correcto ({pdf_l})")
        check(img_l is not None and img_l["h"] == TIMG, f"link imagen de plantilla href correcto ({img_l})")
        check(all(l["tg"] == "_blank" and "noopener" in l["rel"] for l in links if l in (pdf_l, img_l) and l) and pdf_l and img_l,
              "ambos links con target=_blank y rel con noopener")
        check(await page.evaluate("""() => { const b = document.querySelector('#qrFijoMostradorModal button[aria-label="Cerrar"]'); if (!b) return false; b.click(); return true; }"""),
              "X del modal clickeada")
        await page.wait_for_timeout(500)
        check(not await visible(page, "Plantilla para imprimir"), "la X cierra el modal")

        # 2) http en la imagen
        estado.update(status=200, body={"image": "http://example.com/qr/imagen.png", "template_document": PDF, "template_image": TIMG})
        n = len(c.dialogs)
        await page.evaluate(JS_CLICK, "QR fijo para imprimir")
        await page.wait_for_timeout(1500)
        check(len(c.dialogs) > n, f"URL http -> aparece un alert ({c.dialogs[n:]})")
        check(not await visible(page, "Plantilla para imprimir"), "URL http -> el modal sigue cerrado")

        # 3) 503
        det = "Mercado Pago no está configurado: falta MP_ACCESS_TOKEN en el archivo .env"
        estado.update(status=503, body={"detail": det})
        n = len(c.dialogs)
        await page.evaluate(JS_CLICK, "QR fijo para imprimir")
        await page.wait_for_timeout(1500)
        check(any("MP_ACCESS_TOKEN" in d for d in c.dialogs[n:]), f"503 -> alert con el detail ({c.dialogs[n:]})")
        check(not await visible(page, "Plantilla para imprimir"), "503 -> el modal sigue cerrado")
    finally:
        await cb.close()


async def main():
    proc = None
    try:
        proc = arrancar_server()
        login = api("POST", "/api/auth/login", {"usuario": USER, "password": PASS})
        SESION.update(token=login["token"], empleado=login["empleado"])
        tok = login["token"]
        try:
            api("POST", "/api/caja/abrir", {}, tok)
        except Exception as e:
            print("aviso: abrir caja por API:", e)
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            for esc in (esc_A, esc_B, esc_C, esc_D, esc_E, esc_F, esc_H, esc_I, esc_K):
                try:
                    await esc(browser)
                except Exception as e:
                    fail_scenario(esc.__name__, e)
            await browser.close()

        print("\n[G] Errores de pagina")
        rel = [e for e in all_page_errors
               if not re.search(r"lucide|tailwind|Chart|QRCode", e, re.I)]
        check(not rel, f"sin errores de pagina distintos de CDN ({rel[:3]})")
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
