"""
Auditoria independiente de T06 + T08 (panel de pedidos, URL publica de QR de mesas).
Uso: cd /tmp/hilda_test_env && python3 test_t08.py     (tarda ~1.5 min, tiempos reales)
Backend real en 8732 (DB /tmp/t08_test.db); /api/admin/pedidos NO se mockea.
"""
import asyncio, json, os, re, sqlite3, subprocess, sys, time, urllib.request
from playwright.async_api import async_playwright

BASE = "/tmp/hilda_test_env"
PORT = 8732
URL = f"http://127.0.0.1:{PORT}"
DB = "/tmp/t08_test.db"
USER, PASS = "admin", "hilda-local-2026"
total = fallos = 0
errores = []


def check(cond, msg):
    global total, fallos
    total += 1
    if not cond:
        fallos += 1
    print(("  OK   " if cond else "  FAIL ") + msg)


STUBS = """
window.tailwind = {}; window.lucide = { createIcons(){} };
window.Chart = function(){ return { destroy(){}, update(){} }; };
window.__qrs = [];
window.QRCode = { toCanvas: (c, t, o, cb) => { window.__qrs.push(t); if (typeof o === 'function') o(null); else if (cb) cb(null); return Promise.resolve(); } };
window.__notifs = [];
window.Notification = function(title, opts){ window.__notifs.push(title); };
Notification.permission = 'granted';
Notification.requestPermission = () => Promise.resolve('granted');
"""


def api(method, path, body=None, token=None):
    req = urllib.request.Request(URL + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"{}")


def arrancar(app_url=None, fresh=True):
    if fresh:
        for suf in ("", "-wal", "-shm"):
            try: os.remove(DB + suf)
            except FileNotFoundError: pass
    try: os.remove(os.path.join(BASE, ".env"))
    except FileNotFoundError: pass
    env = dict(os.environ, DATABASE_PATH=DB, BACKUP_INTERVALO_HORAS="1000", PYTHONPATH=BASE)
    env.pop("MP_ACCESS_TOKEN", None); env.pop("APP_URL", None)
    if app_url:
        env["APP_URL"] = app_url
    log = open("/tmp/t08_server.log", "w")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--host", "127.0.0.1"],
                            cwd=BASE, env=env, stdout=log, stderr=log)
    for _ in range(60):
        try:
            urllib.request.urlopen(URL + "/health", timeout=1)
            return proc
        except Exception:
            if proc.poll() is not None:
                raise RuntimeError("uvicorn termino al arrancar")
            time.sleep(0.5)
    raise RuntimeError("sin /health")


def parar(proc):
    if proc:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()


def login():
    l = api("POST", "/api/auth/login", {"usuario": USER, "password": PASS})
    return l["token"], l["empleado"]


def sql(q, args=()):
    c = sqlite3.connect(DB, timeout=10)
    try:
        r = c.execute(q, args).fetchall()
        c.commit()
        return r
    finally:
        c.close()


def crear_pedido(prod, nombre="Cliente", notas="", mesa_id=None, cant=1):
    body = {"cliente_nombre": nombre, "tiempo_retiro": "Ya estoy en el local", "medio_pago": "Efectivo",
            "total": prod["precio"] * cant, "notas": notas,
            "items": [{"producto_id": prod["id"], "nombre_item": prod["nombre"], "cantidad": cant,
                       "precio_unitario": prod["precio"]}]}
    if mesa_id:
        body["mesa_id"] = mesa_id
    return api("POST", "/api/pedidos", body)["pedido_id"]


async def abrir(browser, sesion):
    ctx = await browser.new_context()
    page = await ctx.new_page()
    st = {"dialogs": [], "listados": [], "ctx": ctx}
    page.on("pageerror", lambda e: errores.append(str(e)))
    async def on_dialog(d):
        st["dialogs"].append((d.type, d.message)); await d.accept()
    page.on("dialog", lambda d: asyncio.ensure_future(on_dialog(d)))
    page.on("request", lambda r: st["listados"].append(time.time())
            if r.method == "GET" and re.search(r"/api/admin/pedidos(\?.*)?$", r.url) else None)
    await page.add_init_script(STUBS)
    await page.add_init_script(
        "try{sessionStorage.setItem('hilda_admin_token',%s);sessionStorage.setItem('hilda_user_data',%s);}catch(e){}"
        % (json.dumps(sesion[0]), json.dumps(json.dumps(sesion[1]))))
    await page.route(lambda u: not u.startswith(URL), lambda r: asyncio.ensure_future(r.abort()))
    await page.goto(URL + "/gestion-hilda")
    await page.wait_for_timeout(1500)
    return page, st


async def esperar(page, fn, timeout=9.0):
    fin = time.time() + timeout
    while time.time() < fin:
        try:
            if await fn(): return True
        except Exception:
            pass
        await page.wait_for_timeout(250)
    return False


def tarjeta(page, col, pid):
    return page.locator(f"#pedidosCol-{col} > div", has_text=f"#{pid} ·")


async def en_col(page, col, pid):
    return await tarjeta(page, col, pid).count() > 0


async def en_cerrados(page, pid):
    return await page.locator("#pedidosCerrados > div", has_text=f"#{pid} ·").count() > 0


async def main_tests(browser):
    token, emp = login()
    sesion = (token, emp)
    api("POST", "/api/caja/abrir", {}, token)
    prods = api("GET", "/api/productos?solo_disponibles=true")
    prod = prods[0]
    sql("UPDATE productos SET controla_stock=1, stock_actual=50, stock_minimo=0 WHERE id=?", (prod["id"],))
    # pedidos previos al login del panel
    previos = [crear_pedido(prod, "Previo A"), crear_pedido(prod, "Previo B")]

    page, st = await abrir(browser, sesion)

    print("\n[1] Pestana y badge")
    primero = await page.evaluate("() => document.querySelector('nav button').id")
    check(primero == "tabBtn-pedidos", f"'Pedidos' es el primer boton del sidebar ({primero})")
    badge = await page.evaluate("() => { const b = document.getElementById('pedidosBadge'); return {t: b.innerText, h: b.classList.contains('hidden')}; }")
    check(badge["t"] == "2" and not badge["h"], f"badge muestra 2 pendientes ({badge})")
    check(await page.evaluate("() => window.__notifs.length") == 0, "ninguna notificacion por pedidos previos al login")

    print("\n[2] Polling cada ~5 s tras cambiar de pestana 5 veces")
    for t in ("productos", "caja", "mesas", "promos", "dashboard"):
        await page.click(f"#tabBtn-{t}")
        await page.wait_for_timeout(150)
    await page.wait_for_timeout(100)
    t0 = time.time()
    antes = len(st["listados"])
    await page.wait_for_timeout(16000)
    n = len([x for x in st["listados"] if x >= t0])
    check(3 <= n <= 4, f"GET /api/admin/pedidos en 16 s: {n} (esperado 3-4)")

    print("\n[3] Pedido nuevo con XSS")
    await page.click("#tabBtn-pedidos")
    await page.wait_for_timeout(500)
    nombre = "<img src=x onerror=window.__xss=1>"
    notas = "<script>window.__xss2=1</script>"
    px = crear_pedido(prod, nombre, notas)
    ok = await esperar(page, lambda: en_col(page, "pendiente", px), 8)
    check(ok, f"pedido #{px} aparece en Recibidos en <= 8 s")
    await page.wait_for_timeout(6500)
    txt = await page.inner_text("#pedidosCol-pendiente")
    check(nombre in txt and notas in txt, "el texto crudo se muestra escapado")
    check(await page.evaluate("() => window.__xss") is None and await page.evaluate("() => window.__xss2") is None,
          "window.__xss y __xss2 siguen undefined")
    nots = await page.evaluate("() => window.__notifs")
    check(len(nots) == 1 and nots[0].startswith("Nuevo pedido · Take-away: "), f"exactamente 1 notificacion ({nots})")

    print("\n[4] Pedido de mesa")
    mesa = api("POST", "/api/mesas", {"numero": "12"}, token)
    pm = crear_pedido(prod, "Cliente mesa", "", mesa_id=mesa["id"])
    ok = await esperar(page, lambda: en_col(page, "pendiente", pm), 8)
    check(ok, f"pedido de mesa #{pm} aparece")
    check("Mesa 12" in (await tarjeta(page, "pendiente", pm).inner_text()), "la tarjeta dice 'Mesa 12'")
    nots = await page.evaluate("() => window.__notifs")
    check(len(nots) == 2 and "Mesa 12" in nots[-1], f"notificacion de mesa ({nots[-1:]})")

    print("\n[5] Botones de estado y cancelar")
    pq = crear_pedido(prod, "Flujo", cant=3)
    check(await esperar(page, lambda: en_col(page, "pendiente", pq), 8), f"pedido #{pq} en Recibidos")
    await tarjeta(page, "pendiente", pq).locator("button:has-text('Preparar')").click()
    check(await esperar(page, lambda: en_col(page, "en_preparacion", pq), 4) and not await en_col(page, "pendiente", pq),
          "Preparar -> En preparacion")
    await tarjeta(page, "en_preparacion", pq).locator("button:has-text('Listo')").click()
    check(await esperar(page, lambda: en_col(page, "listo", pq), 4), "Listo -> Listos")
    await tarjeta(page, "listo", pq).locator("button:has-text('Entregado')").click()
    check(await esperar(page, lambda: en_cerrados(page, pq), 4), "Entregado -> lista 'Entregados y cancelados de hoy'")
    check(not any([await en_col(page, c, pq) for c in ("pendiente", "en_preparacion", "listo")]), "ya no esta en las columnas")

    pr = crear_pedido(prod, "Cancelar", cant=2)
    stock_antes = sql("SELECT stock_actual FROM productos WHERE id=?", (prod["id"],))[0][0]
    check(await esperar(page, lambda: en_col(page, "pendiente", pr), 8), f"pedido #{pr} en Recibidos")
    n_d = len(st["dialogs"])
    await tarjeta(page, "pendiente", pr).locator("button:has-text('Cancelar')").click()
    check(await esperar(page, lambda: en_cerrados(page, pr), 4), "Cancelar -> lista de cerrados")
    conf = [d for d in st["dialogs"][n_d:] if d[0] == "confirm"]
    check(len(conf) == 1, f"se pidio confirm ({conf})")
    stock_desp = sql("SELECT stock_actual FROM productos WHERE id=?", (prod["id"],))[0][0]
    check(stock_desp == stock_antes + 2, f"stock restaurado ({stock_antes} -> {stock_desp})")

    pp = crear_pedido(prod, "Pagado")
    sql("UPDATE pedidos SET mp_estado='processed' WHERE id=?", (pp,))
    check(await esperar(page, lambda: en_col(page, "pendiente", pp), 8), f"pedido pagado #{pp} en Recibidos")
    await page.wait_for_timeout(5500)  # que el polling traiga mp_estado
    n_d = len(st["dialogs"])
    await tarjeta(page, "pendiente", pp).locator("button:has-text('Cancelar')").click()
    await page.wait_for_timeout(800)
    conf = [d[1] for d in st["dialogs"][n_d:] if d[0] == "confirm"]
    check(conf and "NO devuelve la plata" in conf[0], f"confirm de pedido pagado ({conf[:1]})")
    await page.context.close()


async def t06(browser):
    print("\n[6a] T06 sin APP_URL")
    token, emp = login()
    sesion = (token, emp)
    cfg = api("GET", "/api/admin/config", None, token)
    check(cfg == {"app_url": None}, f"config sin APP_URL: {cfg}")
    try:
        api("POST", "/api/mesas", {"numero": "3"}, token)
    except Exception:
        pass
    page, st = await abrir(browser, sesion)
    await page.click("#tabBtn-mesas")
    await page.wait_for_timeout(1500)
    aviso = await page.evaluate("""() => { const a = document.getElementById('mesasAvisoUrl');
      for (let n=a;n&&n!==document.documentElement;n=n.parentElement){ if(n.classList.contains('hidden')||getComputedStyle(n).display==='none') return false;} return true; }""")
    check(aviso, "aviso amarillo visible sin APP_URL")
    origin = await page.evaluate("() => location.origin")
    qrs = await page.evaluate("() => window.__qrs")
    check(len(qrs) > 0 and all(q.startswith(origin + "/mesa/") for q in qrs), f"QR URLs empiezan con el origen ({qrs[:2]})")
    await page.context.close()


async def t06b(browser):
    print("\n[6b] T06 con APP_URL")
    token, emp = login()
    sesion = (token, emp)
    cfg = api("GET", "/api/admin/config", None, token)
    check(cfg == {"app_url": "https://hildacafecito.com.ar"}, f"config con APP_URL: {cfg}")
    page, st = await abrir(browser, sesion)
    await page.click("#tabBtn-mesas")
    await page.wait_for_timeout(1500)
    aviso = await page.evaluate("""() => { const a = document.getElementById('mesasAvisoUrl');
      for (let n=a;n&&n!==document.documentElement;n=n.parentElement){ if(n.classList.contains('hidden')||getComputedStyle(n).display==='none') return false;} return true; }""")
    check(not aviso, "el aviso no aparece con APP_URL publica")
    qrs = await page.evaluate("() => window.__qrs")
    txt = await page.inner_text("#mesasGrid")
    check(len(qrs) > 0 and all(q.startswith("https://hildacafecito.com.ar/mesa/") for q in qrs), f"QR URLs publicas ({qrs[:1]})")
    check("https://hildacafecito.com.ar/mesa/" in txt and "ar//mesa" not in txt, "la URL mostrada en la tarjeta es publica")
    await page.context.close()


async def main():
    proc = None
    try:
        proc = arrancar()
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            for f in (main_tests, t06):
                try:
                    await f(browser)
                except Exception as e:
                    check(False, f"{f.__name__}: excepcion {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
            parar(proc)
            proc = arrancar("https://hildacafecito.com.ar/", fresh=False)
            try:
                await t06b(browser)
            except Exception as e:
                check(False, f"t06b: excepcion {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
            await browser.close()
        print("\n[G] Errores de pagina")
        rel = [e for e in errores if not re.search(r"lucide|tailwind|Chart", e, re.I)]
        check(not rel, f"sin errores de pagina ({rel[:3]})")
    finally:
        parar(proc)
    print(f"\nTOTAL: {total} checks, {fallos} fallos")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    asyncio.run(main())
