"""Prueba T09: menú de mesa sin WhatsApp. Levanta uvicorn en 8742 y usa Playwright."""
import asyncio, os, subprocess, sys, time, json, urllib.request
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8742"
ENV = dict(os.environ, DATABASE_PATH="/tmp/t09.db", BACKUP_INTERVALO_HORAS="1000", PYTHONPATH="/tmp/hilda_test_env")

def api(path, data=None, token=None):
    req = urllib.request.Request(BASE + path, method="POST" if data is not None else "GET",
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    return json.load(urllib.request.urlopen(req))

STUB = """window.tailwind = {}; window.lucide = {createIcons(){}};
window.__opens = []; window.open = (...a) => { window.__opens.push(a); return null; };"""

fails = []
def check(name, cond):
    print(("OK  " if cond else "FAIL"), name)
    if not cond: fails.append(name)

async def flujo(browser, url):
    page = await browser.new_page()
    errs, posts = [], []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" and "ERR_" not in m.text and "Failed to load resource" not in m.text else None)
    page.on("request", lambda r: posts.append(r.post_data) if r.method == "POST" and r.url.endswith("/api/pedidos") else None)
    page.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
    await page.add_init_script(STUB)
    await page.goto(url)
    await page.wait_for_function("typeof MENU !== 'undefined' && MENU.length > 0", timeout=10000)
    await page.wait_for_timeout(500)
    return page, errs, posts

async def agregar_y_enviar(page):
    await page.evaluate("addToCart(MENU.find(p => p.disponible !== 0).id)")
    await page.evaluate("openCartModal()")
    await page.evaluate("document.getElementById('sendOrderBtn').click()")
    await page.wait_for_timeout(1000)

async def main():
    if os.path.exists("/tmp/t09.db"): os.remove("/tmp/t09.db")
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8742"],
        cwd="/tmp/hilda_test_env", env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try: urllib.request.urlopen(BASE + "/"); break
            except Exception: time.sleep(0.2)
        tok = api("/api/auth/login", {"usuario": "admin", "password": "hilda-local-2026"})
        tok = tok.get("token") or tok.get("access_token")
        mesa = api("/api/mesas", {"numero": "7"}, tok)
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            # (a) mesa válida
            page, errs, posts = await flujo(browser, f"{BASE}/mesa/7?token={mesa['token']}")
            lbl = await page.inner_text("#sendOrderLabel")
            check("a: botón dice 'Enviar pedido a la cocina'", lbl == "Enviar pedido a la cocina")
            cls = await page.get_attribute("#sendOrderBtn", "class")
            check("a: botón sin verde WhatsApp", "25D366" not in cls)
            check("a: ícono WhatsApp oculto", "hidden" in await page.get_attribute("#sendOrderIcon", "class"))
            check("a: banner take-away oculto", "hidden" in await page.get_attribute("#takeAwayBanner", "class"))
            await agregar_y_enviar(page)
            check("a: hubo POST /api/pedidos", len(posts) == 1)
            body = json.loads(posts[0]) if posts else {}
            check("a: POST lleva mesa_id", body.get("mesa_id") == 1 or bool(body.get("mesa_id")))
            check("a: window.open NO llamado", await page.evaluate("window.__opens.length") == 0)
            check("a: modal confirmación visible (sin hidden)", "hidden" not in await page.get_attribute("#mesaConfirmModal", "class"))
            tit = await page.inner_text("#mesaConfirmTitulo"); msg = await page.inner_text("#mesaConfirmMesa")
            check("a: muestra #id", tit.startswith("¡Pedido #") and "recibido" in tit)
            check("a: muestra Mesa 7", "Mesa 7" in msg)
            check("a: total mostrado", "$" in await page.inner_text("#mesaConfirmTotal"))
            check("a: carrito vacío", await page.evaluate("cart.length") == 0)
            check("a: modal carrito cerrado", "hidden" in await page.get_attribute("#cartModal", "class"))
            check("a: sin errores de página", not errs)
            if errs: print(errs)
            await page.close()
            # (b) take-away
            page, errs, posts = await flujo(browser, BASE + "/")
            check("b: botón WhatsApp intacto", await page.inner_text("#sendOrderLabel") == "Enviar Comanda a WhatsApp")
            check("b: banner visible", "hidden" not in await page.get_attribute("#takeAwayBanner", "class"))
            await agregar_y_enviar(page)
            opens = await page.evaluate("window.__opens")
            check("b: POST hecho", len(posts) == 1)
            check("b: window.open con wa.me", len(opens) == 1 and "wa.me" in opens[0][0])
            check("b: sin modal de confirmación", "hidden" in await page.get_attribute("#mesaConfirmModal", "class"))
            check("b: sin errores de página", not errs)
            await page.close()
            # (c) token inválido
            page, errs, posts = await flujo(browser, f"{BASE}/mesa/7?token=invalido")
            check("c: texto normal con token inválido", await page.inner_text("#sendOrderLabel") == "Enviar Comanda a WhatsApp")
            await agregar_y_enviar(page)
            opens = await page.evaluate("window.__opens")
            check("c: cae al flujo WhatsApp", len(opens) == 1 and "wa.me" in opens[0][0])
            await page.close()
            await browser.close()
    finally:
        srv.kill()
    print("RESULTADO:", "TODO OK" if not fails else f"FALLAS: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(main())
