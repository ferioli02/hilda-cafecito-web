from fastapi import FastAPI, HTTPException, status
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
import os

from app.database import crear_tablas
from app.schemas import (
    ProductoCreate, ProductoUpdate, CambiarStockSchema,
    PedidoCreateSchema, UsuarioRegistro, UsuarioLogin,
    OpinionCreateSchema, OpinionToggleSchema, PromoCreateSchema
)
from app import crud

app = FastAPI(
    title="Hilda Cafecito API & Menú Digital",
    description="Backend Full-Stack en Python con SQLite.",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

@app.on_event("startup")
def startup():
    crear_tablas()

# --- VISTAS HTML ---
@app.get("/", response_class=HTMLResponse)
def ver_menu():
    ruta = os.path.join(TEMPLATES_DIR, "index.html")
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()

@app.get("/admin", response_class=HTMLResponse)
def ver_admin():
    ruta = os.path.join(TEMPLATES_DIR, "admin.html")
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()

# --- PRODUCTOS (ABM) ---
@app.get("/api/productos")
def listar_productos(solo_disponibles: bool = False):
    return crud.listar_productos(solo_disponibles=solo_disponibles)

@app.post("/api/productos", status_code=status.HTTP_201_CREATED)
def crear_producto(p: ProductoCreate):
    return crud.crear_producto(p)

@app.put("/api/productos/{producto_id}")
def modificar_producto(producto_id: str, p: ProductoUpdate):
    prod = crud.actualizar_producto(producto_id, p)
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return prod

@app.delete("/api/productos/{producto_id}")
def borrar_producto(producto_id: str):
    return crud.eliminar_producto(producto_id)

@app.patch("/api/productos/{producto_id}/stock")
def cambiar_stock(producto_id: str, payload: CambiarStockSchema):
    return crud.actualizar_stock_producto(producto_id, payload.disponible)

# --- PEDIDOS & MÉTRICAS ---
@app.post("/api/pedidos", status_code=status.HTTP_201_CREATED)
def crear_pedido(pedido: PedidoCreateSchema):
    return crud.registrar_comanda(pedido)

@app.get("/api/admin/metrics")
def obtener_metricas():
    return crud.obtener_metricas_dashboard()

# --- USUARIOS ---
@app.post("/api/usuarios/registro", status_code=status.HTTP_201_CREATED)
def registro(u: UsuarioRegistro):
    user = crud.registrar_usuario(u)
    if not user:
        raise HTTPException(status_code=400, detail="El correo electrónico ya está registrado")
    return user

@app.post("/api/usuarios/login")
def login(u: UsuarioLogin):
    user = crud.login_usuario(u.email, u.password)
    if not user:
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    return user

@app.get("/api/usuarios")
def obtener_usuarios():
    return crud.listar_usuarios()

# --- OPINIONES (FORO DE RESEÑAS) ---
@app.get("/api/opiniones")
def obtener_opiniones(solo_aprobadas: bool = True):
    return crud.listar_opiniones(solo_aprobadas=solo_aprobadas)

@app.post("/api/opiniones", status_code=status.HTTP_201_CREATED)
def enviar_opinion(op: OpinionCreateSchema):
    return crud.crear_opinion(op)

@app.patch("/api/opiniones/{opinion_id}")
def moderar_opinion(opinion_id: int, data: OpinionToggleSchema):
    return crud.toggle_opinion(opinion_id, data.aprobada, data.destacada)

# --- PROMOS ---
@app.get("/api/promociones")
def obtener_promos(solo_activas: bool = True):
    return crud.listar_promociones(solo_activas=solo_activas)

@app.post("/api/promociones", status_code=status.HTTP_201_CREATED)
def crear_promo(p: PromoCreateSchema):
    return crud.crear_promocion(p)

@app.patch("/api/promociones/{promo_id}/toggle")
def cambiar_estado_promo(promo_id: int, activa: int):
    return crud.toggle_promocion(promo_id, activa)