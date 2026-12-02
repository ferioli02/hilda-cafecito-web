from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import List, Literal, Optional

# --- 1. EMPLEADOS & LOGIN ADMIN ---
class EmpleadoLoginSchema(BaseModel):
    usuario: str
    password: str

class EmpleadoCreateSchema(BaseModel):
    nombre: str
    usuario: str
    password: str
    rol: Literal["empleado", "superadmin"] = "empleado"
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
    # Stock real: por defecto apagado (controla_stock=0), el producto sigue
    # funcionando como siempre con el interruptor manual "disponible". Un
    # negocio puede prenderlo solo en los productos que quiera contar de
    # verdad (ej. alfajores de una tanda limitada), dejando el resto
    # (café, bebidas preparadas) sin la carga de llevar un conteo.
    controla_stock: Optional[int] = 0
    stock_actual: Optional[int] = 0
    stock_minimo: Optional[int] = 5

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
    controla_stock: Optional[int] = None
    stock_actual: Optional[int] = None
    stock_minimo: Optional[int] = None

class CambiarStockSchema(BaseModel):
    disponible: int = Field(..., ge=0, le=1)

class AjustarStockActualSchema(BaseModel):
    cantidad: int
    modo: str = Field(default="sumar", pattern="^(sumar|fijar)$")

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
    # Si el pedido vino de un QR de mesa, acá llega el id de esa mesa (el
    # cliente ya la validó contra su token en /api/mesas/validar antes de
    # poder pedir). El precio y el total se siguen recalculando server-side
    # como siempre, esto solo ata el pedido a la mesa correcta.
    mesa_id: Optional[int] = None

class PedidoEstadoUpdateSchema(BaseModel):
    estado: str = Field(
        ...,
        pattern="^(pendiente|en_preparacion|listo|entregado|cancelado)$",
    )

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

# --- 7. CIERRE DE CAJA ---
class CerrarCajaSchema(BaseModel):
    notas: Optional[str] = ""

# --- 8. MESAS (QR por mesa: pedir y, más adelante, pagar) ---
class MesaCreateSchema(BaseModel):
    numero: str = Field(..., min_length=1, max_length=20)

class CheckoutProMesaSchema(BaseModel):
    numero: str = Field(..., min_length=1, max_length=20)
    token: str = Field(..., min_length=1)

class VerificarPagoMesaSchema(CheckoutProMesaSchema):
    payment_id: str = Field(..., min_length=1)

    @field_validator("payment_id", mode="before")
    @classmethod
    def normalizar_payment_id(cls, valor):
        # Mercado Pago devuelve payment_id como número o texto según el origen;
        # lo normalizamos a texto no vacío (excluyendo bool, que hereda de int).
        if isinstance(valor, bool):
            raise ValueError("payment_id inválido")
        if isinstance(valor, int):
            return str(valor)
        if isinstance(valor, str):
            return valor.strip()
        return valor

# --- 9. COSTOS Y PRECIO SUGERIDO ---
class CostoProductoUpdate(BaseModel):
    costo: int = Field(..., ge=0, le=10_000_000)
    # Tope de 90%: más arriba da precios absurdos y 100% dividiría por cero.
    margen_objetivo: Optional[int] = Field(default=None, ge=0, le=90)
    precio_referencia: Optional[int] = Field(default=None, ge=0, le=10_000_000)

class MargenGeneralUpdate(BaseModel):
    margen: int = Field(..., ge=0, le=90)

class MargenCategoriaUpdate(BaseModel):
    margen: Optional[int] = Field(default=None, ge=0, le=90)