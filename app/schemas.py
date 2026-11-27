from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional

# --- 1. EMPLEADOS & LOGIN ADMIN ---
class EmpleadoLoginSchema(BaseModel):
    usuario: str
    password: str

class EmpleadoCreateSchema(BaseModel):
    nombre: str
    usuario: str
    password: str
    rol: str = "empleado" # 'superadmin' o 'empleado'
    permiso_stock: Optional[int] = 1
    permiso_precios: Optional[int] = 0
    permiso_metricas: Optional[int] = 0
    permiso_resenas: Optional[int] = 1

class EmpleadoPermisosUpdate(BaseModel):
    permiso_stock: Optional[int] = None
    permiso_precios: Optional[int] = None
    permiso_metricas: Optional[int] = None
    permiso_resenas: Optional[int] = None

# --- 2. PRODUCTOS (ABM) ---
class ProductoBase(BaseModel):
    id: str
    nombre: str
    categoria: str
    precio: int
    badge: Optional[str] = "Especialidad"
    descripcion: Optional[str] = ""
    # max_length generoso: una foto de hasta ~2MB en base64 (lo que ya limita
    # el propio formulario del panel admin) entra bien holgada acá.
    imagen_url: Optional[str] = Field(default="", max_length=3_500_000)
    disponible: Optional[int] = 1

class ProductoCreate(ProductoBase):
    pass

class ProductoUpdate(BaseModel):
    nombre: Optional[str] = None
    categoria: Optional[str] = None
    precio: Optional[int] = None
    badge: Optional[str] = None
    descripcion: Optional[str] = None
    imagen_url: Optional[str] = Field(default=None, max_length=3_500_000)
    disponible: Optional[int] = None

class CambiarStockSchema(BaseModel):
    disponible: int = Field(..., ge=0, le=1)

# --- 3. USUARIOS (CLIENTES) ---
class UsuarioRegistro(BaseModel):
    nombre: str
    email: EmailStr
    password: str
    telefono: Optional[str] = ""

class UsuarioLogin(BaseModel):
    email: EmailStr
    password: str

# --- 4. PEDIDOS ---
class ItemPedidoInput(BaseModel):
    producto_id: str
    nombre_item: str
    cantidad: int = Field(..., gt=0, le=50)  # tope por ítem: evita pedidos absurdos o cargas accidentales
    precio_unitario: int

class PedidoCreateSchema(BaseModel):
    usuario_id: Optional[int] = None
    cliente_nombre: str
    tiempo_retiro: str
    medio_pago: str
    total: int
    notas: Optional[str] = ""
    aplica_cupon: Optional[bool] = False
    items: List[ItemPedidoInput]

# --- 5. OPINIONES ---
class OpinionCreateSchema(BaseModel):
    usuario_id: Optional[int] = None
    cliente_nombre: str
    calificacion: int = Field(..., ge=1, le=5)
    comentario: str

class OpinionRespuestaSchema(BaseModel):
    respuesta: str
    respondido_por: str = "Hilda Cafecito ✔️"

class OpinionToggleSchema(BaseModel):
    aprobada: Optional[int] = None
    destacada: Optional[int] = None

# --- 6. PROMOS ---
class PromoCreateSchema(BaseModel):
    titulo: str
    descripcion: str
    descuento_texto: Optional[str] = "Promo Especial"
    activa: Optional[int] = 1