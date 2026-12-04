from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import F, Sum
from django.http import HttpResponse
from django.utils import timezone

from io import BytesIO
from xml.sax.saxutils import escape
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer

from usuarios.models import Perfil
from inventario.models import Producto


def verificar_admin(request):
    es_admin = request.user.is_superuser or Perfil.objects.filter(
        user=request.user,
        rol__nombre="Administrador"
    ).exists()

    if not es_admin:
        raise PermissionDenied


@login_required
def panel(request):
    verificar_admin(request)
    return render(request, "reportes/panel.html", {
    })





@login_required
def reportes(request):
    verificar_admin(request)

    productos = Producto.objects.filter(activo=True)

    total_productos = productos.count()

    total_unidades = productos.aggregate(
        total=Sum("stock_actual")
    )["total"] or 0

    alertas = productos.filter(
        stock_actual__lte=F("stock_minimo")
    ).order_by("stock_actual", "nombre")

    total_alertas = alertas.count()

    return render(request, "inventario/reportes.html", {
        "total_productos": total_productos,
        "total_unidades": total_unidades,
        "total_alertas": total_alertas,
        "alertas": alertas,
    })
    
    
@login_required
def exportar_excel(request):
    verificar_admin(request)

    productos = Producto.objects.filter(
        activo=True
    ).select_related("categoria").order_by("nombre")

    fecha = timezone.localtime()

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Inventario"

    hoja.append(["Inventario Mundo Cartas"])
    hoja.append(["Generado:", fecha.strftime("%d/%m/%Y %H:%M")])
    hoja.append([])

    hoja.append([
        "ID", "Producto", "Variante", "SKU",
        "Categoría", "Unidad", "Precio original",
        "Descuento (%)", "Precio final",
        "Stock actual", "Stock mínimo"
    ])

    for producto in productos:
        descuento = producto.descuento if producto.descuento_activo else 0

        hoja.append([
            producto.id,
            producto.nombre,
            producto.variante,
            producto.sku,
            producto.categoria.nombre,
            producto.unidad_venta,
            producto.precio,
            descuento,
            producto.precio_final,
            producto.stock_actual,
            producto.stock_minimo,
        ])

    archivo = BytesIO()
    libro.save(archivo)

    respuesta = HttpResponse(
        archivo.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    respuesta["Content-Disposition"] = (
        'attachment; filename="inventario_mundo_cartas.xlsx"'
    )

    return respuesta

@login_required
def exportar_pdf(request):
    verificar_admin(request)

    productos = Producto.objects.filter(
        activo=True
    ).select_related("categoria").order_by("nombre")

    fecha = timezone.localtime()

    respuesta = HttpResponse(content_type="application/pdf")
    respuesta["Content-Disposition"] = (
        'attachment; filename="inventario_mundo_cartas.pdf"'
    )

    documento = SimpleDocTemplate(
        respuesta,
        pagesize=landscape(A4),
        leftMargin=30,
        rightMargin=30,
    )

    estilos = getSampleStyleSheet()

    contenido = [
        Paragraph("Inventario Mundo Cartas", estilos["Title"]),
        Paragraph(
            f"Generado: {fecha.strftime('%d/%m/%Y %H:%M')}",
            estilos["Normal"]
        ),
        Spacer(1, 20),
    ]

    datos = [[
        "Producto", "Variante", "SKU", "Categoría",
        "Unidad", "Precio original", "Descuento",
        "Precio final", "Stock", "Mínimo"
    ]]

    for producto in productos:
        descuento = producto.descuento if producto.descuento_activo else 0

        datos.append([
            Paragraph(escape(producto.nombre), estilos["Normal"]),
            Paragraph(escape(producto.variante), estilos["Normal"]),
            Paragraph(escape(producto.sku), estilos["Normal"]),
            Paragraph(escape(producto.categoria.nombre), estilos["Normal"]),
            producto.unidad_venta,
            f"${producto.precio}",
            f"{descuento}%",
            f"${producto.precio_final}",
            str(producto.stock_actual),
            str(producto.stock_minimo),
        ])

    tabla = Table(
        datos,
        colWidths=[140, 60, 80, 90, 50, 78, 65, 78, 50, 50],
        repeatRows=1
    )

    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))

    contenido.append(tabla)
    documento.build(contenido)

    return respuesta