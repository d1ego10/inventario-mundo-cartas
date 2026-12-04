from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from django.db import transaction
from django.db.models import Q, F
from django.views.decorators.http import require_POST

from usuarios.permisos import es_administrador
from .listados import paginar, filtrar_por_fechas
from .models import Categoria, Producto, MovimientoInventario, Proveedor
from .forms import (
    CategoriaForm,
    ProductoForm,
    ProductoEditarForm,
    MovimientoForm,
    ProveedorForm,
)
#exevel

# Create your views here.

@login_required
def inicio(request):
    es_admin = es_administrador(request.user)

    if es_admin:
        return redirect("reportes:panel")

    return redirect("ventas:nueva")

def verificar_admin(request):
    es_admin = es_administrador(request.user)

    if not es_admin:
        raise PermissionDenied


@login_required
def listar_categorias(request):
    verificar_admin(request)

    categorias = Categoria.objects.all()

    buscar = request.GET.get("buscar", "").strip()

    if buscar:
        categorias = categorias.filter(nombre__icontains=buscar)

    pagina, parametros = paginar(request, categorias.order_by("nombre"))

    return render(request, "inventario/categoria_listar.html", {
        "categorias": pagina,
        "pagina": pagina,
        "parametros": parametros,
        "buscar": buscar,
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
    es_admin = es_administrador(request.user)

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
                    proveedor=form.cleaned_data["proveedor"],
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
        "producto", "usuario", "proveedor"
    )

    buscar = request.GET.get("buscar", "").strip()
    tipo = request.GET.get("tipo", "")
    proveedor = request.GET.get("proveedor", "")

    if buscar:
        movimientos = movimientos.filter(
            Q(producto__nombre__icontains=buscar) |
            Q(producto__sku__icontains=buscar)
        )

    if tipo in ("ENTRADA", "SALIDA"):
        movimientos = movimientos.filter(tipo=tipo)

    proveedor_id = int(proveedor) if proveedor.isdigit() else None

    if proveedor_id:
        movimientos = movimientos.filter(proveedor_id=proveedor_id)

    movimientos, desde, hasta = filtrar_por_fechas(request, movimientos)

    pagina, parametros = paginar(
        request,
        movimientos.order_by("-fecha", "-id")
    )

    return render(request, "inventario/movimiento_listar.html", {
        "movimientos": pagina,
        "pagina": pagina,
        "parametros": parametros,
        "proveedores": Proveedor.objects.all().order_by("nombre"),
        "buscar": buscar,
        "tipo_seleccionado": tipo,
        "proveedor_seleccionado": proveedor_id,
        "desde": desde,
        "hasta": hasta,
    })
    
@login_required
def listar_productos(request):
    es_admin = es_administrador(request.user)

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
    elif estado == "activo" and es_admin:
        productos = productos.filter(activo=True)
    elif estado == "inactivo" and es_admin:
        productos = productos.filter(activo=False)

    if descuento == "si":
        productos = productos.filter(
            descuento_activo=True,
            descuento__gt=0
        )

    pagina, parametros = paginar(request, productos.order_by("nombre"))

    return render(request, "inventario/producto_listar.html", {
        "productos": pagina,
        "pagina": pagina,
        "parametros": parametros,
        "categorias": Categoria.objects.all().order_by("nombre"),
        "es_admin": es_admin,
        "buscar": buscar,
        "categoria_seleccionada": categoria_id,
        "estado_seleccionado": estado,
        "descuento_seleccionado": descuento,
    })
    

    
    



@login_required
@require_POST
def reactivar_producto(request, pk):
    verificar_admin(request)

    producto = get_object_or_404(Producto, pk=pk, activo=False)

    producto.activo = True
    producto.save(update_fields=["activo"])

    return redirect("inventario:productos")


@login_required
def listar_proveedores(request):
    verificar_admin(request)

    proveedores = Proveedor.objects.all()

    buscar = request.GET.get("buscar", "").strip()
    estado = request.GET.get("estado", "")

    if buscar:
        proveedores = proveedores.filter(
            Q(nombre__icontains=buscar) |
            Q(rut__icontains=buscar)
        )

    if estado == "activo":
        proveedores = proveedores.filter(activo=True)
    elif estado == "inactivo":
        proveedores = proveedores.filter(activo=False)

    pagina, parametros = paginar(request, proveedores.order_by("nombre"))

    return render(request, "inventario/proveedor_listar.html", {
        "proveedores": pagina,
        "pagina": pagina,
        "parametros": parametros,
        "buscar": buscar,
        "estado_seleccionado": estado,
    })


@login_required
def crear_proveedor(request):
    verificar_admin(request)

    form = ProveedorForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("inventario:proveedores")

    return render(request, "inventario/proveedor_form.html", {
        "form": form
    })


@login_required
def editar_proveedor(request, pk):
    verificar_admin(request)

    proveedor = get_object_or_404(Proveedor, pk=pk)

    form = ProveedorForm(
        request.POST if request.method == "POST" else None,
        instance=proveedor
    )

    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("inventario:proveedores")

    return render(request, "inventario/proveedor_form.html", {
        "form": form,
        "editando": True,
    })


@login_required
@require_POST
def desactivar_proveedor(request, pk):
    verificar_admin(request)

    proveedor = get_object_or_404(Proveedor, pk=pk, activo=True)
    proveedor.activo = False
    proveedor.save(update_fields=["activo"])

    return redirect("inventario:proveedores")


@login_required
@require_POST
def reactivar_proveedor(request, pk):
    verificar_admin(request)

    proveedor = get_object_or_404(Proveedor, pk=pk, activo=False)
    proveedor.activo = True
    proveedor.save(update_fields=["activo"])

    return redirect("inventario:proveedores")


