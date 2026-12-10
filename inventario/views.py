from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from django.http import HttpResponse, JsonResponse

from datetime import timedelta

from django.db import transaction
from django.db.models import Q, F, Sum, Count, Max
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.views.decorators.http import require_POST

from usuarios.permisos import es_administrador
from ventas.models import (
    Venta,
    DetalleVenta,
    SolicitudAnulacion,
    IntentoAprobacionFallido,
)
from .listados import paginar, filtrar_por_fechas, filtrar_por_categoria
from .contacto import opciones_reposicion
from reportes import respaldos
from . import carga_masiva
from . import conteos
from .models import (
    Categoria,
    Producto,
    MovimientoInventario,
    Proveedor,
    ConteoInventario,
)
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

    if not es_admin:
        return redirect("ventas:nueva")

    # Copia de la base una vez al día, la primera vez que el admin entra
    _, error_respaldo = respaldos.respaldo_automatico_seguro()

    hoy = timezone.localdate()
    inicio_mes = hoy.replace(day=1)
    inicio_semana = hoy - timedelta(days=6)

    ventas = Venta.objects.filter(anulada=False)

    resumen_hoy = ventas.filter(fecha__date=hoy).aggregate(
        cantidad=Count("id"),
        total=Sum("total")
    )
    resumen_mes = ventas.filter(fecha__date__gte=inicio_mes).aggregate(
        cantidad=Count("id"),
        total=Sum("total")
    )

    productos = Producto.objects.filter(activo=True)
    alertas = productos.filter(
        stock_actual__lte=F("stock_minimo")
    ).select_related("proveedor").order_by("stock_actual", "nombre")

    alertas_con_contacto = list(alertas[:5])

    for producto in alertas_con_contacto:
        producto.reposicion = opciones_reposicion(producto)

    # Gráfico 1: monto vendido por día en los últimos 7 días
    ventas_por_dia = (
        ventas.filter(fecha__date__gte=inicio_semana)
        .annotate(dia=TruncDate("fecha"))
        .values("dia")
        .annotate(total=Sum("total"))
    )
    total_por_dia = {
        fila["dia"]: int(fila["total"] or 0) for fila in ventas_por_dia
    }
    dias = [inicio_semana + timedelta(days=i) for i in range(7)]

    grafico_semana = {
        "etiquetas": [dia.strftime("%d/%m") for dia in dias],
        "valores": [total_por_dia.get(dia, 0) for dia in dias],
    }

    # Gráfico 2: top 5 productos más vendidos del mes (unidades)
    mas_vendidos = (
        DetalleVenta.objects.filter(
            venta__anulada=False,
            venta__fecha__date__gte=inicio_mes,
            producto__isnull=False,
        )
        .values("producto__nombre")
        .annotate(unidades=Sum("cantidad"))
        .order_by("-unidades", "producto__nombre")[:5]
    )

    grafico_top = {
        "etiquetas": [fila["producto__nombre"] for fila in mas_vendidos],
        "valores": [fila["unidades"] for fila in mas_vendidos],
    }

    return render(request, "inventario/inicio.html", {
        "ventas_hoy_cantidad": resumen_hoy["cantidad"],
        "ventas_hoy_total": resumen_hoy["total"] or 0,
        "ventas_mes_cantidad": resumen_mes["cantidad"],
        "ventas_mes_total": resumen_mes["total"] or 0,
        "total_productos": productos.count(),
        "total_alertas": alertas.count(),
        "alertas": alertas_con_contacto,
        "ultimas_ventas": Venta.objects.select_related(
            "vendedor"
        ).order_by("-fecha", "-id")[:5],
        "ultimos_movimientos": MovimientoInventario.objects.select_related(
            "producto"
        ).order_by("-fecha", "-id")[:5],
        "grafico_semana": grafico_semana,
        "grafico_top": grafico_top,
        "anulaciones_pendientes": SolicitudAnulacion.objects.filter(
            estado="PENDIENTE"
        ).count(),
        # Contraseñas de administrador mal ingresadas por vendedores (7 días)
        "intentos_fallidos": (
            IntentoAprobacionFallido.objects
            .filter(fecha__date__gte=inicio_semana)
            .values("vendedor__username")
            .annotate(cantidad=Count("id"), ultimo=Max("fecha"))
            .order_by("-ultimo")
        ),
        "respaldo": respaldos.estado_respaldos(),
        "error_respaldo": error_respaldo,
    })

def verificar_admin(request):
    es_admin = es_administrador(request.user)

    if not es_admin:
        raise PermissionDenied


@login_required
def listar_categorias(request):
    verificar_admin(request)

    categorias = Categoria.objects.ordenadas().annotate(
        cantidad_productos=Count("producto", distinct=True)
    )

    buscar = request.GET.get("buscar", "").strip()

    if buscar:
        categorias = categorias.filter(
            Q(nombre__icontains=buscar) |
            Q(padre__nombre__icontains=buscar)
        )

    pagina, parametros = paginar(request, categorias)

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

    productos = Producto.objects.select_related(
        "categoria__padre", "proveedor"
    )

    if not es_admin:
        productos = productos.filter(activo=True)

    producto = get_object_or_404(productos, pk=pk)

    movimientos = []
    total_movimientos = 0
    reposicion = None

    if es_admin:
        reposicion = opciones_reposicion(producto)
        total_movimientos = producto.movimientos.count()
        movimientos = producto.movimientos.select_related(
            "usuario", "proveedor", "venta"
        ).order_by("-fecha", "-id")[:10]

    return render(request, "inventario/producto_detalle.html", {
        "producto": producto,
        "movimientos": movimientos,
        "total_movimientos": total_movimientos,
        "reposicion": reposicion,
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

    # Datos para el buscador por SKU, código de barras o nombre
    productos_busqueda = [
        {
            "id": producto.id,
            "sku": producto.sku,
            "codigo": producto.codigo_barras or "",
            "nombre": producto.nombre,
        }
        for producto in form.fields["producto"].queryset
    ]

    return render(request, "inventario/movimiento_form.html", {
        "form": form,
        "productos_busqueda": productos_busqueda
    })


@login_required
def listar_movimientos(request):
    verificar_admin(request)

    movimientos = MovimientoInventario.objects.select_related(
        "producto", "usuario", "proveedor", "venta"
    )

    buscar = request.GET.get("buscar", "").strip()
    tipo = request.GET.get("tipo", "")
    proveedor = request.GET.get("proveedor", "")
    producto = request.GET.get("producto", "")

    if buscar:
        # Código escaneado con la pistola (o SKU exacto): filtra por ese producto
        exacto = list(Producto.objects.filter(
            Q(codigo_barras=buscar) | Q(sku__iexact=buscar)
        )[:2])

        if len(exacto) == 1:
            parametros = request.GET.copy()
            parametros.pop("buscar", None)
            parametros.pop("page", None)
            parametros["producto"] = exacto[0].pk
            return redirect(f"{request.path}?{parametros.urlencode()}")

        movimientos = movimientos.filter(
            Q(producto__nombre__icontains=buscar) |
            Q(producto__sku__icontains=buscar) |
            Q(producto__codigo_barras__icontains=buscar)
        )

    # Filtro exacto por producto (viene desde el detalle del producto)
    producto_filtrado = None

    if producto.isdigit():
        producto_filtrado = Producto.objects.filter(pk=int(producto)).first()

    if producto_filtrado:
        movimientos = movimientos.filter(producto=producto_filtrado)

    sin_producto = request.GET.copy()
    sin_producto.pop("producto", None)
    sin_producto.pop("page", None)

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
        "producto_filtrado": producto_filtrado,
        "parametros_sin_producto": sin_producto.urlencode(),
        "desde": desde,
        "hasta": hasta,
    })
    
@login_required
def listar_productos(request):
    es_admin = es_administrador(request.user)

    productos = Producto.objects.select_related("categoria__padre")

    if not es_admin:
        productos = productos.filter(activo=True)

    buscar = request.GET.get("buscar", "").strip()
    categoria = request.GET.get("categoria", "")
    estado = request.GET.get("estado", "")
    descuento = request.GET.get("descuento", "")
    idioma = request.GET.get("idioma", "")

    if buscar:
        # Código escaneado con la pistola (o SKU exacto): va directo al producto
        exacto = list(productos.filter(
            Q(codigo_barras=buscar) | Q(sku__iexact=buscar)
        )[:2])

        if len(exacto) == 1:
            return redirect("inventario:producto_detalle", pk=exacto[0].pk)

        productos = productos.filter(
            Q(nombre__icontains=buscar) |
            Q(sku__icontains=buscar) |
            Q(codigo_barras__icontains=buscar) |
            Q(edicion__icontains=buscar)
        )

    if idioma in dict(Producto.IDIOMAS):
        productos = productos.filter(idioma=idioma)

    categoria_id = int(categoria) if categoria.isdigit() else None

    productos = filtrar_por_categoria(productos, categoria_id)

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
        "categorias": Categoria.objects.ordenadas(),
        "es_admin": es_admin,
        "buscar": buscar,
        "categoria_seleccionada": categoria_id,
        "estado_seleccionado": estado,
        "descuento_seleccionado": descuento,
        "idiomas": Producto.IDIOMAS,
        "idioma_seleccionado": idioma,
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




SESION_CARGA = "carga_masiva"


@login_required
def plantilla_carga(request):
    verificar_admin(request)

    con_productos = request.GET.get("con") == "productos"
    contenido = carga_masiva.generar_plantilla(con_productos=con_productos)
    nombre = "productos_actuales" if con_productos else "plantilla_productos"

    respuesta = HttpResponse(
        contenido,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    respuesta["Content-Disposition"] = (
        f'attachment; filename="{nombre}_{timezone.localdate():%Y-%m-%d}.xlsx"'
    )
    return respuesta


@login_required
def carga_productos(request):
    verificar_admin(request)

    if request.method == "POST":
        archivo = request.FILES.get("archivo")

        if not archivo:
            messages.error(request, "Elige un archivo Excel para subir.")
            return redirect("inventario:producto_carga")

        try:
            filas = carga_masiva.leer_archivo(archivo)
        except carga_masiva.ErrorArchivo as error:
            request.session.pop(SESION_CARGA, None)
            messages.error(request, str(error))
            return redirect("inventario:producto_carga")

        request.session[SESION_CARGA] = {"archivo": archivo.name, "filas": filas}
        return redirect("inventario:producto_carga")

    carga = request.session.get(SESION_CARGA)
    contexto = {"carga": carga}

    # La vista previa se calcula de nuevo cada vez: refleja los datos de ahora
    if carga:
        resultados, resumen = carga_masiva.validar_filas(carga["filas"])
        contexto.update({
            "resultados": resultados,
            "resumen": resumen,
            "por_guardar": resumen["crear"] + resumen["actualizar"],
        })

    return render(request, "inventario/producto_carga.html", contexto)


@login_required
@require_POST
def confirmar_carga(request):
    verificar_admin(request)

    carga = request.session.get(SESION_CARGA)

    if not carga:
        messages.error(request, "No hay ninguna carga pendiente. Sube el archivo de nuevo.")
        return redirect("inventario:producto_carga")

    # Se valida otra vez justo antes de guardar
    resultados, resumen = carga_masiva.validar_filas(carga["filas"])
    creados, actualizados = carga_masiva.aplicar_carga(resultados, request.user)
    request.session.pop(SESION_CARGA, None)

    texto = f"Carga masiva lista: {creados} producto(s) creado(s) y {actualizados} actualizado(s)."
    if resumen["error"]:
        texto += f" {resumen['error']} fila(s) con errores no se guardaron."
    messages.success(request, texto)

    return redirect("inventario:productos")


@login_required
@require_POST
def cancelar_carga(request):
    verificar_admin(request)
    request.session.pop(SESION_CARGA, None)
    return redirect("inventario:producto_carga")


# ------------------------------------------------------- toma de inventario

@login_required
def listar_conteos(request):
    verificar_admin(request)

    lista = ConteoInventario.objects.select_related(
        "categoria__padre", "iniciado_por", "cerrado_por"
    ).annotate(
        total=Count("detalles"),
        contados=Count("detalles", filter=Q(detalles__cantidad_contada__isnull=False)),
        con_diferencia=Count(
            "detalles",
            filter=Q(detalles__diferencia__isnull=False) & ~Q(detalles__diferencia=0),
        ),
    ).order_by("-fecha_inicio")

    pagina, parametros = paginar(request, lista)

    return render(request, "inventario/conteo_listar.html", {
        "conteos": pagina,
        "parametros": parametros,
        "en_curso": ConteoInventario.objects.filter(estado="EN_CURSO").first(),
        "categorias": Categoria.objects.ordenadas(),
    })


@login_required
@require_POST
def iniciar_conteo(request):
    verificar_admin(request)

    categoria = None
    categoria_id = request.POST.get("categoria")

    if categoria_id:
        categoria = get_object_or_404(Categoria, pk=categoria_id)

    try:
        conteo = conteos.iniciar_conteo(
            categoria,
            request.user,
            request.POST.get("observacion", "").strip(),
        )
    except conteos.ErrorConteo as error:
        messages.error(request, str(error))
        return redirect("inventario:conteos")

    return redirect("inventario:conteo_detalle", pk=conteo.pk)


def detalles_ordenados(conteo):
    return list(
        conteo.detalles.select_related(
            "producto__categoria__padre", "contado_por"
        ).order_by(
            "producto__categoria__padre__nombre",
            "producto__categoria__nombre",
            "producto__nombre",
        )
    )


@login_required
def detalle_conteo(request, pk):
    verificar_admin(request)

    conteo = get_object_or_404(
        ConteoInventario.objects.select_related("categoria__padre", "iniciado_por", "cerrado_por"),
        pk=pk,
    )
    detalles = detalles_ordenados(conteo)

    if conteo.estado == "EN_CURSO":
        return render(request, "inventario/conteo_contar.html", {
            "conteo": conteo,
            "detalles": detalles,
            "resumen": conteos.resumen_conteo(detalles),
        })

    # Cerrado o cancelado: primero los que tuvieron diferencia
    detalles.sort(key=lambda d: (not d.diferencia, d.diferencia is None))

    return render(request, "inventario/conteo_detalle.html", {
        "conteo": conteo,
        "detalles": detalles,
        "resumen": conteos.resumen_conteo(detalles),
    })


def datos_detalle(detalle):
    return {
        "id": detalle.pk,
        "nombre": detalle.producto.nombre,
        "sku": detalle.producto.sku,
        "contada": detalle.cantidad_contada,
        "diferencia": detalle.diferencia_actual,
        "stock": detalle.stock_al_contar if detalle.contado else detalle.producto.stock_actual,
    }


@login_required
@require_POST
def registrar_conteo(request, pk):
    """Lo llama el JS de la pantalla de conteo; responde JSON."""
    verificar_admin(request)

    conteo = get_object_or_404(ConteoInventario, pk=pk)

    if conteo.estado != "EN_CURSO":
        return JsonResponse({"ok": False, "error": "Este conteo ya no está en curso."}, status=400)

    modo = request.POST.get("modo", "sumar")

    try:
        if request.POST.get("detalle"):
            detalle = get_object_or_404(conteo.detalles, pk=request.POST["detalle"])
        else:
            detalle = conteos.buscar_detalle(conteo, request.POST.get("codigo", ""))

        if modo == "quitar":
            detalle = conteos.quitar_conteo(detalle)
        else:
            try:
                cantidad = int(request.POST.get("cantidad", "1"))
            except ValueError:
                raise conteos.ErrorConteo("La cantidad tiene que ser un número entero.")

            detalle = conteos.registrar_cantidad(
                detalle, cantidad, sumar=(modo == "sumar"), usuario=request.user
            )
    except conteos.ErrorConteo as error:
        return JsonResponse({"ok": False, "error": str(error)}, status=400)

    contados = conteo.detalles.filter(cantidad_contada__isnull=False).count()

    return JsonResponse({
        "ok": True,
        "detalle": datos_detalle(detalle),
        "contados": contados,
        "total": conteo.detalles.count(),
    })


@login_required
def cerrar_conteo(request, pk):
    verificar_admin(request)

    conteo = get_object_or_404(
        ConteoInventario.objects.select_related("categoria__padre"),
        pk=pk,
    )

    if conteo.estado != "EN_CURSO":
        return redirect("inventario:conteo_detalle", pk=conteo.pk)

    if request.method == "POST":
        try:
            ajustes = conteos.cerrar_conteo(
                conteo,
                request.user,
                no_contados_en_cero=request.POST.get("no_contados_en_cero") == "si",
                observacion=request.POST.get("observacion", "").strip(),
            )
        except conteos.ErrorConteo as error:
            messages.error(request, str(error))
            return redirect("inventario:conteo_detalle", pk=conteo.pk)

        messages.success(
            request,
            f"Conteo #{conteo.pk} cerrado. Se ajustó el stock de {ajustes} producto(s).",
        )
        return redirect("inventario:conteo_detalle", pk=conteo.pk)

    detalles = detalles_ordenados(conteo)
    movidos = conteos.movidos_despues_de_contar(conteo)

    for detalle in detalles:
        detalle.movido = detalle.pk in movidos

    return render(request, "inventario/conteo_cerrar.html", {
        "conteo": conteo,
        "resumen": conteos.resumen_conteo(detalles),
        "con_diferencia": [d for d in detalles if d.diferencia_actual],
        "no_contados": [d for d in detalles if not d.contado],
        "movidos": [d for d in detalles if d.movido],
    })


@login_required
@require_POST
def cancelar_conteo(request, pk):
    verificar_admin(request)

    conteo = get_object_or_404(ConteoInventario, pk=pk)

    try:
        conteos.cancelar_conteo(conteo, request.user, request.POST.get("observacion", "").strip())
    except conteos.ErrorConteo as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"Conteo #{conteo.pk} cancelado. No se cambió ningún stock.")

    return redirect("inventario:conteos")
