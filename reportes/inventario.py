"""
Datos del inventario actual agrupados por sección y subcategoría.
Los usan el panel de Reportes, el Excel y el PDF para mostrar lo mismo.
"""
from decimal import Decimal

from inventario.models import Producto


def estado_stock(producto):
    if producto.stock_actual == 0:
        return "Agotado"

    if producto.stock_actual <= producto.stock_minimo:
        return "Stock bajo"

    return "Disponible"


def fila_producto(producto):
    """Todos los datos de un producto listos para mostrar o exportar."""
    categoria = producto.categoria
    seccion = categoria.seccion
    precio_final = producto.precio_final

    return {
        "producto": producto,
        "sku": producto.sku,
        "codigo_barras": producto.codigo_barras or "",
        "nombre": producto.nombre,
        "seccion": seccion.nombre,
        "subcategoria": categoria.nombre if categoria.padre_id else "",
        "idioma": producto.get_idioma_display() if producto.idioma else "",
        "edicion": producto.edicion,
        "variante": producto.variante,
        "unidad": producto.unidad_venta,
        "proveedor": producto.proveedor.nombre if producto.proveedor_id else "",
        "precio": producto.precio,
        "descuento": producto.descuento if producto.descuento_activo else 0,
        "precio_final": precio_final,
        "stock": producto.stock_actual,
        "stock_minimo": producto.stock_minimo,
        "estado": estado_stock(producto),
        "valor": precio_final * producto.stock_actual,
    }


def resumir(filas):
    return {
        "productos": len(filas),
        "unidades": sum(f["stock"] for f in filas),
        "valor": sum((f["valor"] for f in filas), Decimal("0")),
        "bajos": sum(1 for f in filas if f["estado"] == "Stock bajo"),
        "agotados": sum(1 for f in filas if f["estado"] == "Agotado"),
    }


def obtener_inventario():
    """
    Devuelve:
    - filas: todos los productos activos (ordenados por sección,
      subcategoría y nombre).
    - secciones: lista de {"seccion", "id", "filas", "resumen",
      "subcategorias": [{"nombre", "id", "resumen"}]}.
    - total: resumen de todo el inventario.
    """
    productos = Producto.objects.filter(activo=True).select_related(
        "categoria__padre", "proveedor"
    )

    filas = [fila_producto(p) for p in productos]
    filas.sort(key=lambda f: (
        f["seccion"].lower(),
        f["subcategoria"].lower(),
        f["nombre"].lower(),
        f["idioma"],
        f["sku"],
    ))

    secciones = []

    for fila in filas:
        seccion = fila["producto"].categoria.seccion

        if not secciones or secciones[-1]["id"] != seccion.id:
            secciones.append({
                "seccion": seccion.nombre,
                "id": seccion.id,
                "filas": [],
            })

        secciones[-1]["filas"].append(fila)

    for seccion in secciones:
        seccion["resumen"] = resumir(seccion["filas"])

        por_subcategoria = {}

        for fila in seccion["filas"]:
            if fila["subcategoria"]:
                categoria = fila["producto"].categoria
                por_subcategoria.setdefault(
                    categoria.id, (categoria.nombre, [])
                )[1].append(fila)

        seccion["subcategorias"] = [
            {"id": id_, "nombre": nombre, "resumen": resumir(lista)}
            for id_, (nombre, lista) in por_subcategoria.items()
        ]

    return {
        "filas": filas,
        "secciones": secciones,
        "total": resumir(filas),
    }
