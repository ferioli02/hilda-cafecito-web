from pydantic import BaseModel, Field
from typing import List, Optional

# --- PRODUCTOS ---
class ProductoBase(BaseModel):
    id: str
    nombre: str
    categoria: str
    precio: int
    badge: Optional[str] = "Especialidad"
    descripcion: Optional[str] = ""
    imagen_url: Optional[str] = ""
    disponible: Optional[int] = 1

class ProductoCreate(ProductoBase):
    pass

class ProductoUpdate(BaseModel):
    nombre: Optional[str] = None
    categoria: Optional[str] = None
    precio: Optional[int] = None
    badge: Optional[str] = None
    descripcion: Optional[str] = None
    imagen_url: Optional[str] = None
    disponible: Optional[int] = None

class CambiarStockSchema(BaseModel):
    disponible: int = Field(..., ge=0, le=1)

# --- USUARIOS (CLIENTES) ---
class UsuarioRegistro(BaseModel):
    nombre: str
    email: str
    password: str
    telefono: Optional[str] = ""

class UsuarioLogin(BaseModel):
    email: str
    password: str

# --- PEDIDOS ---
class ItemPedidoInput(BaseModel):
    producto_id: str
    nombre_item: str
    cantidad: int = Field(..., gt=0)
    precio_unitario: int

class PedidoCreateSchema(BaseModel):
    usuario_id: Optional[int] = None
    cliente_nombre: str
    tiempo_retiro: str
    medio_pago: str
    total: int
    notas: Optional[str] = ""
    items: List[ItemPedidoInput]

# --- OPINIONES ---
class OpinionCreateSchema(BaseModel):
    usuario_id: Optional[int] = None
    cliente_nombre: str
    calificacion: int = Field(..., ge=1, le=5)
    comentario: str

class OpinionToggleSchema(BaseModel):
    aprobada: Optional[int] = None
    destacada: Optional[int] = None

# --- PROMOS ---
class PromoCreateSchema(BaseModel):
    titulo: str
    descripcion: str
    descuento_texto: Optional[str] = "Promo Especial"
    activa: Optional[int] = 1