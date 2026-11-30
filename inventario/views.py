from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from usuarios.models import Perfil
from .models import Categoria
from .forms import CategoriaForm
from django.db.models import Q, F, Sum
from .models import Categoria, Producto, MovimientoInventario
from .forms import ProductoForm
from django.db import transaction
from django.views.decorators.http import require_POST
from .forms import ProductoEditarForm
from .forms import MovimientoForm
#exevel
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer

# Create your views here.

@login_required
def inicio(request):
    es_admin = request.user.is_superuser or Perfil.objects.filter(
        user=request.user,
        rol__nombre="Administrador"
    ).exists()

    if es_admin:
        return reportes(request)

    return redirect("ventas:nueva")

def verificar_admin(request):
    es_admin = request.user.is_superuser or Perfil.objects.filter(
        user=request.user,
        rol__nombre="Administrador"
    ).exists()

    if not es_admin:
        raise PermissionDenied


@login_required
def listar_categorias(request):
    verificar_admin(request)

    categorias = Categoria.objects.all().order_by("nombre")

    return render(request, "inventario/categoria_listar.html", {
        "categorias": categorias
    })


@login_required
def crear_categoria(request):
    verificar_admin(request)

    form = CategoriaForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("inventario:categorias")

    return render(request, "inventario/categoria_form.html", {
        "form": form
    })


@login_required
def editar_categoria(request, pk):
    verificar_admin(request)

    categoria = get_object_or_404(Categoria, pk=pk)

    form = CategoriaForm(
        request.POST if request.method == "POST" else None,
        instance=categoria
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("inventario:categorias")

    return render(request, "inventario/categoria_form.html", {
        "form": form
    })


@login_required
def detalle_producto(request, pk):
    es_admin = request.user.is_superuser or Perfil.objects.filter(
        user=request.user,
        rol__nombre="Administrador"
    ).exists()

    productos = Producto.objects.select_related("categoria")

    if not es_admin:
        productos = productos.filter(activo=True)

    producto = get_object_or_404(productos, pk=pk)

    movimientos = []

    if es_admin:
        movimientos = producto.movimientos.select_related(
            "usuario"
        ).order_by("-fecha", "-id")

    return render(request, "inventario/producto_detalle.html", {
        "producto": producto,
        "movimientos": movimientos,
        "es_admin": es_admin,
    })


@login_required
def crear_producto(request):
    verificar_admin(request)

    form = ProductoForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
    )

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            producto = form.save(commit=False)
            stock = form.cleaned_data["stock_inicial"]
            producto.stock_actual = stock
            producto.save()

            if stock > 0:
                MovimientoInventario.objects.create(
                    producto=producto,
                    tipo="ENTRADA",
                    cantidad=stock,
                    motivo="Stock inicial",
                    stock_resultante=stock,
                    usuario=request.user,
                )

        return redirect("inventario:productos")

    return render(request, "inventario/producto_form.html", {
        "form": form
    })
    
    

@login_required
def editar_producto(request, pk):
    verificar_admin(request)

    producto = get_object_or_404(Producto, pk=pk, activo=True)

    form = ProductoEditarForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=producto
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("inventario:productos")

    return render(request, "inventario/producto_form.html", {
        "form": form,
        "editando": True,
    })


@login_required
@require_POST
def desactivar_producto(request, pk):
    verificar_admin(request)

    producto = get_object_or_404(Producto, pk=pk, activo=True)
    producto.activo = False
    producto.save()

    return redirect("inventario:productos")


@login_required
def registrar_movimiento(request):
    verificar_admin(request)

    form = MovimientoForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and form.is_valid():

        with transaction.atomic():
            producto = Producto.objects.select_for_update().get(
                pk=form.cleaned_data["producto"].pk,
                activo=True
            )

            tipo = form.cleaned_data["tipo"]
            cantidad = form.cleaned_data["cantidad"]
            motivo = form.cleaned_data["motivo"]

            if tipo == "SALIDA" and cantidad > producto.stock_actual:
                form.add_error(
                    "cantidad",
                    "No hay stock suficiente para esta salida."
                )
            else:
                if tipo == "ENTRADA":
                    producto.stock_actual += cantidad
                else:
                    producto.stock_actual -= cantidad

                producto.save(update_fields=["stock_actual"])

                MovimientoInventario.objects.create(
                    producto=producto,
                    tipo=tipo,
                    cantidad=cantidad,
                    motivo=motivo,
                    stock_resultante=producto.stock_actual,
                    usuario=request.user
                )

                return redirect("inventario:movimientos")

    return render(request, "inventario/movimiento_form.html", {
        "form": form
    })


@login_required
def listar_movimientos(request):
    verificar_admin(request)

    movimientos = MovimientoInventario.objects.select_related(
        "producto", "usuario"
    ).order_by("-fecha", "-id")

    return render(request, "inventario/movimiento_listar.html", {
        "movimientos": movimientos
    })
    
@login_required
def listar_productos(request):
    es_admin = Perfil.objects.filter(
        user=request.user,
        rol__nombre="Administrador"
    ).exists()

    productos = Producto.objects.select_related("categoria")

    if not es_admin:
        productos = productos.filter(activo=True)

    buscar = request.GET.get("buscar", "").strip()
    categoria = request.GET.get("categoria", "")
    estado = request.GET.get("estado", "")
    descuento = request.GET.get("descuento", "")

    if buscar:
        productos = productos.filter(
            Q(nombre__icontains=buscar) |
            Q(sku__icontains=buscar)
        )

    categoria_id = int(categoria) if categoria.isdigit() else None

    if categoria_id:
        productos = productos.filter(categoria_id=categoria_id)

    if estado == "agotado":
        productos = productos.filter(
            activo=True,
            stock_actual=0
        )
    elif estado == "bajo":
        productos = productos.filter(
            activo=True,
            stock_actual__gt=0,
            stock_actual__lte=F("stock_minimo")
        )
    elif estado == "disponible":
        productos = productos.filter(
            activo=True,
            stock_actual__gt=F("stock_minimo")
        )
    if descuento == "si":
        productos = productos.filter(
            descuento_activo=True,
            descuento__gt=0
        )

    return render(request, "inventario/producto_listar.html", {
        "productos": productos.order_by("nombre"),
        "categorias": Categoria.objects.all().order_by("nombre"),
        "es_admin": es_admin,
        "buscar": buscar,
        "categoria_seleccionada": categoria_id,
        "estado_seleccionado": estado,
        "descuento_seleccionado": descuento,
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
@require_POST
def reactivar_producto(request, pk):
    verificar_admin(request)

    producto = get_object_or_404(Producto, pk=pk, activo=False)

    producto.activo = True
    producto.save(update_fields=["activo"])

    return redirect("inventario:productos")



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