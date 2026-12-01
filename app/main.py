from fastapi import FastAPI, HTTPException, status, Depends, Header, Request
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
import os
import asyncio
import logging

from app.database import crear_tablas, get_db, respaldar_base
from app.seed import sembrar_si_vacio
from app.schemas import (
    EmpleadoLoginSchema, EmpleadoCreateSchema, EmpleadoPermisosUpdate,
    ProductoCreate, ProductoUpdate, CambiarStockSchema, AjustarStockActualSchema,
    PedidoCreateSchema, UsuarioRegistro, UsuarioLogin,
    OpinionCreateSchema, OpinionRespuestaSchema, OpinionToggleSchema, PromoCreateSchema,
    CerrarCajaSchema, MesaCreateSchema, PedidoEstadoUpdateSchema
)
from app import crud, mp_qr
from app.rate_limit import limitar

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# Cada cuántas horas se hace un backup automático de la base mientras el
# servidor sigue corriendo (además del backup que ya se hace al arrancar).
BACKUP_INTERVALO_HORAS = float(os.environ.get("BACKUP_INTERVALO_HORAS", "24"))

app = FastAPI(
    title="Hilda Cafecito API & Menú Digital",
    description="Backend Full-Stack en Python con SQLite.",
    version="3.0.0"
)

# Orígenes permitidos para llamar a la API. Por defecto solo el propio sitio
# en desarrollo local; en producción se setea ALLOWED_ORIGINS con el dominio
# real (mismo patrón que ADMIN_SEED_PASSWORD: variable de entorno, sin tocar código).
ALLOWED_ORIGINS = [
    origen.strip() for origen in os.environ.get(
        "ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
    ).split(",") if origen.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

async def _ciclo_backups():
    while True:
        respaldar_base()
        await asyncio.sleep(BACKUP_INTERVALO_HORAS * 3600)

@app.on_event("startup")
def startup():
    crear_tablas()
    sembrar_si_vacio()
    asyncio.create_task(_ciclo_backups())  # hace un backup ya mismo y después cada BACKUP_INTERVALO_HORAS

# --- SALUD DEL SERVICIO (para el hosting / monitoreo) ---
@app.get("/health")
def health_check():
    try:
        conn = get_db()
        conn.execute("SELECT 1")
        conn.close()
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Base de datos no disponible: {e}")

# --- AUTENTICACIÓN POR TOKEN DE SESIÓN ---
def obtener_empleado_actual(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="No autenticado")
    token = authorization.split(" ", 1)[1]
    empleado = crud.obtener_empleado_por_token(token)
    if not empleado:
        raise HTTPException(status_code=401, detail="Sesión inválida o expirada")
    return empleado

# --- VISTAS HTML ---

# 1. Menú público del cliente
@app.get("/", response_class=HTMLResponse)
def ver_menu():
    ruta = os.path.join(TEMPLATES_DIR, "index.html")
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()

# 2. RUTA SECRETA DEL PANEL ADMIN (/gestion-hilda)
@app.get("/gestion-hilda", response_class=HTMLResponse)
def ver_panel_privado():
    ruta = os.path.join(TEMPLATES_DIR, "admin.html")
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()

# 3. MENÚ ABIERTO DESDE EL QR DE UNA MESA — misma página que el menú público;
# el propio JS de index.html lee ?numero y ?token de la URL y llama a
# /api/mesas/validar antes de permitir pedir.
@app.get("/mesa/{numero}", response_class=HTMLResponse)
def ver_menu_mesa(numero: str):
    ruta = os.path.join(TEMPLATES_DIR, "index.html")
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()

# --- ENDPOINTS DE AUTENTICACIÓN Y ROLES (RBAC) ---
@app.post("/api/auth/login")
def login_empleado(creds: EmpleadoLoginSchema, request: Request):
    limitar(request, "login_empleado", max_intentos=5, ventana_segundos=60)
    empleado = crud.autenticar_empleado(creds.usuario, creds.password)
    if not empleado:
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
    token = crud.crear_sesion(empleado["id"], empleado["rol"])
    return {"status": "ok", "empleado": empleado, "token": token}

@app.post("/api/auth/logout")
def logout_empleado(authorization: str = Header(None)):
    if authorization and authorization.startswith("Bearer "):
        crud.eliminar_sesion(authorization.split(" ", 1)[1])
    return {"status": "ok"}

@app.get("/api/empleados", dependencies=[Depends(obtener_empleado_actual)])
def listar_equipo():
    return crud.listar_empleados()

@app.post("/api/empleados", status_code=status.HTTP_201_CREATED, dependencies=[Depends(obtener_empleado_actual)])
def agregar_empleado(emp: EmpleadoCreateSchema):
    nuevo = crud.crear_empleado(emp)
    if not nuevo:
        raise HTTPException(status_code=400, detail="El nombre de usuario ya está en uso")
    return nuevo

@app.patch("/api/empleados/{empleado_id}/permisos", dependencies=[Depends(obtener_empleado_actual)])
def modificar_permisos_empleado(empleado_id: int, permisos: EmpleadoPermisosUpdate):
    emp = crud.actualizar_permisos_empleado(empleado_id, permisos)
    if not emp:
        raise HTTPException(status_code=404, detail="Empleado no encontrado o sin cambios para aplicar")
    return emp

@app.delete("/api/empleados/{empleado_id}", dependencies=[Depends(obtener_empleado_actual)])
def borrar_empleado(empleado_id: int):
    ok = crud.eliminar_empleado(empleado_id)
    if not ok:
        raise HTTPException(status_code=400, detail="No se puede eliminar el Superadmin principal")
    return {"status": "eliminado"}

# --- PRODUCTOS (ABM) ---
@app.get("/api/productos")
def listar_productos(solo_disponibles: bool = False):
    return crud.listar_productos(solo_disponibles=solo_disponibles)

@app.post("/api/productos", status_code=status.HTTP_201_CREATED, dependencies=[Depends(obtener_empleado_actual)])
def crear_producto(p: ProductoCreate):
    return crud.crear_producto(p)

@app.put("/api/productos/{producto_id}", dependencies=[Depends(obtener_empleado_actual)])
def modificar_producto(producto_id: str, p: ProductoUpdate):
    prod = crud.actualizar_producto(producto_id, p)
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return prod

@app.delete("/api/productos/{producto_id}", dependencies=[Depends(obtener_empleado_actual)])
def borrar_producto(producto_id: str):
    return crud.eliminar_producto(producto_id)

@app.patch("/api/productos/{producto_id}/stock", dependencies=[Depends(obtener_empleado_actual)])
def cambiar_stock(producto_id: str, payload: CambiarStockSchema):
    return crud.actualizar_stock_producto(producto_id, payload.disponible)

@app.patch("/api/productos/{producto_id}/stock-actual", dependencies=[Depends(obtener_empleado_actual)])
def ajustar_stock_actual(producto_id: str, payload: AjustarStockActualSchema):
    prod = crud.ajustar_stock_actual(producto_id, payload.cantidad, payload.modo)
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return prod

@app.get("/api/admin/stock-bajo", dependencies=[Depends(obtener_empleado_actual)])
def stock_bajo():
    return crud.listar_stock_bajo()

# --- PEDIDOS & COMANDAS ---
@app.post("/api/pedidos", status_code=status.HTTP_201_CREATED)
def crear_pedido(pedido: PedidoCreateSchema, request: Request):
    limitar(request, "crear_pedido", max_intentos=10, ventana_segundos=60)
    res = crud.registrar_comanda(pedido)
    if res.get("status") == "error":
        raise HTTPException(status_code=400, detail=res.get("message"))
    return res

# --- COBROS CON QR DE MERCADO PAGO (MOSTRADOR) ---
MP_MSG_NO_CONFIGURADO = "Mercado Pago no está configurado: falta MP_ACCESS_TOKEN en el archivo .env"

@app.get("/api/mp/qr-mostrador", dependencies=[Depends(obtener_empleado_actual)])
def obtener_qr_fijo_mostrador():
    pos_mostrador = os.environ.get("MP_POS_MOSTRADOR", "HILDAMOSTRADOR")
    try:
        return mp_qr.obtener_qr_caja(pos_mostrador)
    except mp_qr.MercadoPagoNoConfigurado:
        raise HTTPException(status_code=503, detail=MP_MSG_NO_CONFIGURADO)
    except mp_qr.MercadoPagoError as err:
        raise HTTPException(status_code=502, detail=err.detalle)

@app.post("/api/pedidos/{pedido_id}/cobro-qr", dependencies=[Depends(obtener_empleado_actual)])
def iniciar_cobro_qr(pedido_id: int):
    pedido = crud.obtener_pedido_para_cobro(pedido_id)
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    if pedido["mp_estado"] == "processed":
        raise HTTPException(status_code=409, detail="El pedido ya está pagado")

    # La caja en modo hybrid admite una sola order activa, por eso reconciliamos
    # las pendientes antes de crear una nueva y evitamos dejar cobros huérfanos.
    for pendiente in crud.listar_pedidos_con_cobro_pendiente():
        try:
            orden_pendiente = mp_qr.obtener_orden(pendiente["mp_order_id"])
        except mp_qr.MercadoPagoNoConfigurado:
            logging.warning(
                "No se pudo consultar la order pendiente del pedido %s: Mercado Pago no está configurado",
                pendiente["id"],
            )
            continue
        except mp_qr.MercadoPagoError as err:
            logging.warning(
                "No se pudo consultar la order pendiente del pedido %s (estado HTTP %s)",
                pendiente["id"], err.status,
            )
            continue

        estado = orden_pendiente["estado"]
        if estado == "processed":
            crud.actualizar_estado_mp(pendiente["id"], estado)
        elif estado == "created":
            try:
                orden_pendiente = mp_qr.cancelar_orden(pendiente["mp_order_id"])
            except mp_qr.MercadoPagoNoConfigurado:
                logging.warning(
                    "No se pudo cancelar la order pendiente del pedido %s: Mercado Pago no está configurado",
                    pendiente["id"],
                )
                continue
            except mp_qr.MercadoPagoError as err:
                logging.warning(
                    "No se pudo cancelar la order pendiente del pedido %s (estado HTTP %s)",
                    pendiente["id"], err.status,
                )
                continue
            crud.actualizar_estado_mp(pendiente["id"], orden_pendiente["estado"])
        else:
            crud.actualizar_estado_mp(pendiente["id"], estado)

    pedido = crud.obtener_pedido_para_cobro(pedido_id)
    if pedido["mp_estado"] == "processed":
        raise HTTPException(status_code=409, detail="El pedido ya está pagado")

    # El monto sale siempre del pedido guardado en la base, nunca del navegador.
    pos_mostrador = os.environ.get("MP_POS_MOSTRADOR", "HILDAMOSTRADOR")
    items_pedido = crud.obtener_items_pedido(pedido["id"])
    suma_items = sum(item["precio_unitario"] * item["cantidad"] for item in items_pedido)
    if suma_items == pedido["total"]:
        items_mp = [
            {
                "title": item["nombre_item"],
                "unit_price": f"{item['precio_unitario']:.2f}",
                "quantity": item["cantidad"],
                "unit_measure": "unit",
                "external_code": str(item["producto_id"]),
            }
            for item in items_pedido
        ]
    else:
        items_mp = [
            {
                "title": f"Pedido #{pedido['id']}",
                "unit_price": f"{pedido['total']:.2f}",
                "quantity": 1,
                "unit_measure": "unit",
                "external_code": f"pedido-{pedido['id']}",
            }
        ]
    descripcion = f"Hilda Cafecito - Pedido #{pedido['id']}"
    try:
        orden = mp_qr.crear_orden_qr(
            external_pos_id=pos_mostrador,
            modo="hybrid",
            monto=pedido["total"],
            referencia=f"pedido-{pedido['id']}",
            items=items_mp,
            descripcion=descripcion,
        )
    except mp_qr.MercadoPagoNoConfigurado:
        raise HTTPException(status_code=503, detail=MP_MSG_NO_CONFIGURADO)
    except mp_qr.MercadoPagoError as err:
        raise HTTPException(status_code=502, detail=err.detalle)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    crud.guardar_orden_mp(pedido["id"], orden["order_id"], orden["estado"])
    return {
        "order_id": orden["order_id"],
        "estado": orden["estado"],
        "qr_data": orden["qr_data"],
    }

@app.get("/api/pedidos/{pedido_id}/cobro-qr", dependencies=[Depends(obtener_empleado_actual)])
def consultar_cobro_qr(pedido_id: int):
    pedido = crud.obtener_pedido_para_cobro(pedido_id)
    if not pedido or not pedido["mp_order_id"]:
        raise HTTPException(status_code=404, detail="El pedido no tiene una orden de cobro QR")

    try:
        orden = mp_qr.obtener_orden(pedido["mp_order_id"])
    except mp_qr.MercadoPagoNoConfigurado:
        raise HTTPException(status_code=503, detail=MP_MSG_NO_CONFIGURADO)
    except mp_qr.MercadoPagoError as err:
        raise HTTPException(status_code=502, detail=err.detalle)

    crud.actualizar_estado_mp(pedido["id"], orden["estado"])
    return {
        "estado": orden["estado"],
        "detalle_estado": orden["detalle_estado"],
    }

@app.post("/api/pedidos/{pedido_id}/cobro-qr/cancelar", dependencies=[Depends(obtener_empleado_actual)])
def cancelar_cobro_qr(pedido_id: int):
    pedido = crud.obtener_pedido_para_cobro(pedido_id)
    if not pedido or not pedido["mp_order_id"]:
        raise HTTPException(status_code=404, detail="El pedido no tiene una orden de cobro QR")

    try:
        orden = mp_qr.cancelar_orden(pedido["mp_order_id"])
    except mp_qr.MercadoPagoNoConfigurado:
        raise HTTPException(status_code=503, detail=MP_MSG_NO_CONFIGURADO)
    except mp_qr.MercadoPagoError as err:
        raise HTTPException(status_code=502, detail=err.detalle)

    crud.actualizar_estado_mp(pedido["id"], orden["estado"])
    return {
        "order_id": orden["order_id"],
        "estado": orden["estado"],
        "detalle_estado": orden["detalle_estado"],
    }

@app.get("/api/admin/metrics", dependencies=[Depends(obtener_empleado_actual)])
def obtener_metricas():
    return crud.obtener_metricas_dashboard()

# El panel necesita saber la dirección pública para armar los QR de las mesas:
# el navegador solo conoce desde dónde se abrió el panel (a veces 127.0.0.1).
@app.get("/api/admin/config", dependencies=[Depends(obtener_empleado_actual)])
def obtener_config_admin():
    app_url = os.environ.get("APP_URL", "").strip().rstrip("/")
    return {"app_url": app_url or None}

@app.get("/api/admin/pedidos", dependencies=[Depends(obtener_empleado_actual)])
def listar_pedidos_admin():
    return crud.listar_pedidos_admin()

@app.patch("/api/admin/pedidos/{pedido_id}/estado", dependencies=[Depends(obtener_empleado_actual)])
def cambiar_estado_pedido(pedido_id: int, payload: PedidoEstadoUpdateSchema):
    try:
        pedido = crud.actualizar_estado_pedido(pedido_id, payload.estado)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    return pedido

# --- CIERRE DE CAJA ---
@app.post("/api/caja/abrir")
def abrir_caja_endpoint(empleado: dict = Depends(obtener_empleado_actual)):
    caja = crud.abrir_caja(empleado["id"])
    if not caja:
        raise HTTPException(status_code=400, detail="Ya hay una caja abierta. Cerrala antes de abrir otra.")
    return caja

@app.post("/api/caja/cerrar")
def cerrar_caja_endpoint(payload: CerrarCajaSchema, empleado: dict = Depends(obtener_empleado_actual)):
    caja = crud.cerrar_caja(empleado["id"], payload.notas)
    if not caja:
        raise HTTPException(status_code=400, detail="No hay ninguna caja abierta para cerrar.")
    return caja

@app.get("/api/caja/actual", dependencies=[Depends(obtener_empleado_actual)])
def caja_actual_endpoint():
    caja = crud.estado_caja_actual()
    if not caja:
        return {"abierta": False}
    caja["abierta"] = True
    return caja

@app.get("/api/caja/historial", dependencies=[Depends(obtener_empleado_actual)])
def historial_caja_endpoint():
    return crud.listar_cierres_caja()

# --- MESAS (QR por mesa) ---
@app.post("/api/mesas", status_code=status.HTTP_201_CREATED, dependencies=[Depends(obtener_empleado_actual)])
def crear_mesa_endpoint(payload: MesaCreateSchema):
    mesa = crud.crear_mesa(payload.numero)
    if not mesa:
        raise HTTPException(status_code=400, detail="Ya existe una mesa con ese número.")
    return mesa

@app.get("/api/mesas", dependencies=[Depends(obtener_empleado_actual)])
def listar_mesas_endpoint():
    return crud.listar_mesas()

@app.delete("/api/mesas/{mesa_id}", dependencies=[Depends(obtener_empleado_actual)])
def eliminar_mesa_endpoint(mesa_id: int):
    return crud.eliminar_mesa(mesa_id)

@app.post("/api/mesas/{mesa_id}/regenerar-qr", dependencies=[Depends(obtener_empleado_actual)])
def regenerar_qr_mesa_endpoint(mesa_id: int):
    mesa = crud.regenerar_token_mesa(mesa_id)
    if not mesa:
        raise HTTPException(status_code=404, detail="Mesa no encontrada")
    return mesa

@app.patch("/api/mesas/{mesa_id}/activa", dependencies=[Depends(obtener_empleado_actual)])
def toggle_mesa_endpoint(mesa_id: int, activa: int):
    return crud.toggle_mesa(mesa_id, activa)

# Pública: la abre el propio navegador del cliente al escanear el QR, antes
# de poder pedir. Rate-limiteada igual que el resto de los endpoints públicos
# (el token tiene 128 bits de entropía, pero no cuesta nada tener las dos capas).
@app.get("/api/mesas/validar")
def validar_mesa_endpoint(numero: str, token: str, request: Request):
    limitar(request, "validar_mesa", max_intentos=30, ventana_segundos=60)
    mesa = crud.validar_mesa_token(numero, token)
    if not mesa:
        raise HTTPException(status_code=404, detail="QR de mesa inválido o mesa deshabilitada.")
    return mesa

# --- USUARIOS (CLIENTES) ---
@app.post("/api/usuarios/registro", status_code=status.HTTP_201_CREATED)
def registro(u: UsuarioRegistro, request: Request):
    limitar(request, "registro_usuario", max_intentos=5, ventana_segundos=60)
    user = crud.registrar_usuario(u)
    if not user:
        raise HTTPException(status_code=400, detail="El correo electrónico ya está registrado")
    return user

@app.post("/api/usuarios/login")
def login(u: UsuarioLogin, request: Request):
    limitar(request, "login_usuario", max_intentos=5, ventana_segundos=60)
    user = crud.login_usuario(u.email, u.password)
    if not user:
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    return user

@app.get("/api/usuarios", dependencies=[Depends(obtener_empleado_actual)])
def obtener_usuarios():
    return crud.listar_usuarios()

@app.get("/api/usuarios/{usuario_id}/pedidos", dependencies=[Depends(obtener_empleado_actual)])
def historial_pedidos(usuario_id: int):
    return crud.obtener_pedidos_usuario(usuario_id)

# --- OPINIONES ---
@app.get("/api/opiniones")
def obtener_opiniones(solo_aprobadas: bool = True):
    return crud.listar_opiniones(solo_aprobadas=solo_aprobadas)

@app.post("/api/opiniones", status_code=status.HTTP_201_CREATED)
def enviar_opinion(op: OpinionCreateSchema, request: Request):
    limitar(request, "crear_opinion", max_intentos=5, ventana_segundos=60)
    return crud.crear_opinion(op)

@app.post("/api/opiniones/{opinion_id}/responder", dependencies=[Depends(obtener_empleado_actual)])
def responder_opinion(opinion_id: int, resp: OpinionRespuestaSchema):
    return crud.responder_opinion_oficial(opinion_id, resp)

@app.patch("/api/opiniones/{opinion_id}", dependencies=[Depends(obtener_empleado_actual)])
def moderar_opinion(opinion_id: int, data: OpinionToggleSchema):
    return crud.toggle_opinion(opinion_id, data.aprobada, data.destacada)

# --- PROMOS ---
@app.get("/api/promociones")
def obtener_promos(solo_activas: bool = True):
    return crud.listar_promociones(solo_activas=solo_activas)

@app.post("/api/promociones", status_code=status.HTTP_201_CREATED, dependencies=[Depends(obtener_empleado_actual)])
def crear_promo(p: PromoCreateSchema):
    return crud.crear_promocion(p)

@app.patch("/api/promociones/{promo_id}/toggle", dependencies=[Depends(obtener_empleado_actual)])
def cambiar_estado_promo(promo_id: int, activa: int):
    return crud.toggle_promocion(promo_id, activa)