from app.database import get_db

# Lista de tuplas con los productos reales de Hilda Cafecito
# Cada tupla contiene: (id, nombre, categoria, precio, badge, descripcion, imagen_url, disponible)
PRODUCTOS_INICIALES = [
    # --- CAFETERÍA ---
    (
        "espresso",
        "Espresso",
        "cafes",
        3000,
        "Puro",
        "Extracción pura de café de especialidad origen Brasil (notas de chocolate, avellanas y caramelo).",
        "https://images.unsplash.com/photo-1510591509098-f4fdc6d0ff04?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "espresso-doble",
        "Espresso Doble",
        "cafes",
        4000,
        "Intenso",
        "Doble shot de espresso puro sin agregado de agua.",
        "https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "flat-white",
        "Flat White",
        "cafes",
        5000,
        "Favorito",
        "Doble shot de espresso con leche emulsionada y microespuma sedosa (180ml).",
        "https://images.unsplash.com/photo-1577968897966-3d4325b36b61?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "capuccino",
        "Capuccino",
        "cafes",
        5000,
        "Clásico",
        "Shot de espresso, leche y abundante espuma con lluvia de cacao o canela.",
        "https://images.unsplash.com/photo-1534778101976-62847782c213?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "latte-saborizado",
        "Latte Saborizado",
        "cafes",
        6000,
        "Sirope",
        "Espresso con leche y sirope a elección: Vainilla, Caramelo, Dulce de Leche, Avellana o Pistacho.",
        "https://images.unsplash.com/photo-1517701550927-30cf4ba1dba5?auto=format&fit=crop&w=800&q=80",
        1
    ),

    # --- FRÍOS & BEBIDAS ---
    (
        "espresso-orange",
        "Espresso Orange",
        "frios",
        5000,
        "Tendencia",
        "Jugo natural de naranja recién exprimido con un shot de espresso de especialidad sobre hielo.",
        "https://images.unsplash.com/photo-1517256064527-09c73fc73e38?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "iced-latte",
        "Iced Latte",
        "frios",
        5000,
        "Refrescante",
        "Leche fría, hielo y shot de espresso doble vertido en el momento.",
        "https://images.unsplash.com/photo-1517701550927-30cf4ba1dba5?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "submarino",
        "Submarino",
        "frios",
        5000,
        "Tradicional",
        "Leche bien caliente servida con barra de chocolate para derretir.",
        "https://images.unsplash.com/photo-1542990253-0d0f5be5f0ed?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "chocolatada",
        "Chocolatada",
        "frios",
        4000,
        "Dulce",
        "Leche con cacao dulce especial, fría o caliente.",
        "https://images.unsplash.com/photo-1572442388796-11668a67e53d?auto=format&fit=crop&w=800&q=80",
        1
    ),

    # --- LO DULCE ---
    (
        "budin-hamburgues",
        "Budín Hamburgués con DDL",
        "dulce",
        4000,
        "Nuevo ✨",
        "Budín húmedo tipo hamburgués con abundante corazón de dulce de leche.",
        "https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "cookie-lemon-pie",
        "Cookie Lemon Pie",
        "dulce",
        4000,
        "Nueva ✨",
        "Cookie artesanal con curd de limón y toque crujiente.",
        "https://images.unsplash.com/photo-1499636136210-6f4ee915583e?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "alfajor-pistacho",
        "Alfajor de Pistacho",
        "dulce",
        4000,
        "Estrella",
        "Sablé de vainilla con tropezones de pistachos tostados y ganache de chocolate blanco.",
        "https://images.unsplash.com/photo-1558961363-fa8fdf82db35?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "fosforito-ddl",
        "Fosforito con DDL",
        "dulce",
        3000,
        "Agridulce",
        "Hojaldre agridulce glaseado relleno de abundante dulce de leche.",
        "https://images.unsplash.com/photo-1587314168485-3236d6710814?auto=format&fit=crop&w=800&q=80",
        1
    ),

    # --- LO SALADO ---
    (
        "avoscon",
        "Avoscon",
        "salado",
        6500,
        "Nuevo ✨",
        "Scon de queso casero con palta fresca, huevo revuelto y mix de semillas.",
        "https://images.unsplash.com/photo-1525351484163-7529414344d8?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "avocroissant",
        "Avocroissant",
        "salado",
        7000,
        "Nuevo ✨",
        "Croissant hojaldrado relleno de palta cremosa, huevo revuelto y queso untable.",
        "https://images.unsplash.com/photo-1555507036-ab1f4038808a?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "tostado-chipa",
        "Tostado de Chipa",
        "salado",
        5500,
        "Sin TACC · Nuevo ✨",
        "Pan de masa de chipa tostado a la plancha con jamón natural y queso fundido.",
        "https://images.unsplash.com/photo-1565299585323-38d6b0865b47?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "avocado-toast",
        "Avocado Toast Completo",
        "salado",
        6500,
        "Healthy",
        "Tostada de pan de masa madre, palta fresca, huevos revueltos, queso untable, cherrys y semillas.",
        "https://images.unsplash.com/photo-1525351484163-7529414344d8?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "mini-brunch",
        "Mini Brunch Hilda",
        "salado",
        8500,
        "Completo",
        "2 tostadas de masa madre, palta, huevos revueltos, jamón natural, queso Tybo, dip queso untable y cherrys.",
        "https://images.unsplash.com/photo-1525351484163-7529414344d8?auto=format&fit=crop&w=800&q=80",
        1
    ),
    (
        "scon-hierbas",
        "Scon de Hierbas & Parmesano",
        "salado",
        3500,
        "Artesanal",
        "Scon horneado con queso parmesano, manteca y hierbas aromáticas.",
        "https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=800&q=80",
        1
    )
]

def sembrar_productos():
    conn = get_db()
    cursor = conn.cursor()

    # Consulta SQL con parámetros seguros (?) para prevenir Inyecciones SQL (SQL Injection)
    query_sql = """
    INSERT OR REPLACE INTO productos (id, nombre, categoria, precio, badge, descripcion, imagen_url, disponible)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?);
    """

    # executemany ejecuta la consulta para toda la lista en una sola transacción
    cursor.executemany(query_sql, PRODUCTOS_INICIALES)
    
    # Confirmamos los cambios en el archivo .db
    conn.commit()

    # Hacemos un conteo de control con SQL para verificar cuántos productos hay en total
    cursor.execute("SELECT COUNT(*) as total FROM productos;")
    total = cursor.fetchone()["total"]
    
    conn.close()
    print(f"¡Semilla completada! Total de productos en la base de datos: {total}")

def sembrar_si_vacio():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) as total FROM productos").fetchone()["total"]
    conn.close()
    if total == 0:
        print("Seed automático: la tabla productos está vacía, cargando productos iniciales...")
        sembrar_productos()
    else:
        print(f"Seed automático: ya hay {total} productos, no se toca nada.")
        
if __name__ == "__main__":
    sembrar_productos()