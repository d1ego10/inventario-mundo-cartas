from django.shortcuts import render, redirect, get_object_or_404
from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from urllib.parse import urlencode

from django.contrib.auth import authenticate, get_user_model

from usuarios.permisos import es_administrador, puede_vender
from inventario.models import Categoria, Producto, MovimientoInventario
from inventario.listados import (
    paginar,
    filtrar_por_fechas,
    filtrar_por_categoria,
)
from inventario.templatetags.formato import pesos
from .caja import monto_sugerido, totales_por_medio
from .models import (
    Caja,
    Venta,
    DetalleVenta,
    SolicitudAnulacion,
    IntentoAprobacionFallido,
)

PRODUCTOS_POR_PAGINA = 12

# Ventas rápidas: cosas que no están en el inventario
LARGO_DESCRIPCION_RAPIDA = 100
MAX_CANTIDAD_RAPIDA = 999

# Botones de acceso rápido en "Venta rápida"
SUGERENCIAS_RAPIDAS = ["Torneo", "Bebida", "Snack", "Impresión"]

# Intentos fallidos de contraseña de administrador permitidos por día
# antes de bloquear "aprobar ahora" para ese vendedor.
MAX_INTENTOS_ADMIN = 3

# Create your views here.
def verificar_vendedor(request):
    permitido = puede_vender(request.user)

    if not permitido:
        raise PermissionDenied


def leer_monto(texto):
    """Convierte "27.000", "$27000" o "27000" en Decimal. Devuelve None si no es válido."""
    limpio = texto.replace("$", "").replace(".", "").replace(" ", "").strip()

    if not limpio.isdigit():
        return None

    return Decimal(limpio)


def leer_items_rapidos(request):
    """
    Ítems de venta rápida guardados en la sesión, ya validados.
    Cada uno: {"id", "descripcion", "cantidad", "precio", "subtotal"}.
    """
    items = []

    for item in request.session.get("venta_rapida", []):
        try:
            cantidad = int(item["cantidad"])
            precio = Decimal(str(item["precio"]))
            descripcion = str(item["descripcion"]).strip()
        except (KeyError, TypeError, ValueError, ArithmeticError):
            continue

        if not descripcion or cantidad <= 0 or precio <= 0:
            continue

        items.append({
            "id": item.get("id"),
            "descripcion": descripcion,
            "cantidad": cantidad,
            "precio": precio,
            "subtotal": precio * cantidad,
        })

    return items


def volver_a_nueva_venta(request):
    """Vuelve a Nueva venta en la misma página y con los mismos filtros."""
    siguiente = request.POST.get("next", "")

    if siguiente and url_has_allowed_host_and_scheme(
        siguiente,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        return redirect(siguiente)

    return redirect("ventas:nueva")


@login_required
def nueva_venta(request):
    verificar_vendedor(request)

    productos = Producto.objects.filter(
        activo=True
    ).select_related("categoria__padre").order_by("nombre")

    buscar = request.GET.get("buscar", "").strip()
    categoria = request.GET.get("categoria", "")
    idioma = request.GET.get("idioma", "")
    incluir_agotados = request.GET.get("agotados") == "si"

    if buscar:
        productos = productos.filter(
            Q(nombre__icontains=buscar) |
            Q(sku__icontains=buscar) |
            Q(codigo_barras__icontains=buscar) |
            Q(edicion__icontains=buscar)
        )

    if idioma in dict(Producto.IDIOMAS):
        productos = productos.filter(idioma=idioma)

    categoria_id = int(categoria) if categoria.isdigit() else None

    # Si es una sección, incluye los productos de sus subcategorías
    productos = filtrar_por_categoria(productos, categoria_id)

    if not incluir_agotados:
        productos = productos.filter(stock_actual__gt=0)

    pagina, parametros = paginar(request, productos, PRODUCTOS_POR_PAGINA)

    # Parámetros para los botones de categoría (sin categoría ni página)
    sin_categoria = request.GET.copy()
    sin_categoria.pop("categoria", None)
    sin_categoria.pop("page", None)

    # Botones: secciones con productos activos (propios o de sus
    # subcategorías) y, al elegir una sección, sus subcategorías.
    ids_con_productos = set(
        Categoria.objects.filter(producto__activo=True)
        .values_list("id", flat=True)
    )
    todas = list(Categoria.objects.ordenadas())

    secciones = [
        c for c in todas
        if c.es_seccion and (
            c.id in ids_con_productos
            or any(
                s.padre_id == c.id and s.id in ids_con_productos
                for s in todas
            )
        )
    ]

    seleccionada = next((c for c in todas if c.id == categoria_id), None)
    seccion_actual = seleccionada.seccion if seleccionada else None

    subcategorias = [
        c for c in todas
        if seccion_actual
        and c.padre_id == seccion_actual.id
        and c.id in ids_con_productos
    ]

    carrito = request.session.get("carrito", {})
    items = []
    total = Decimal("0")

    for producto in Producto.objects.filter(
        pk__in=carrito.keys()
    ):
        cantidad = carrito[str(producto.id)]
        subtotal = producto.precio_final * cantidad

        items.append({
            "producto": producto,
            "cantidad": cantidad,
            "subtotal": subtotal,
        })

        total += subtotal

    rapidos = leer_items_rapidos(request)
    total += sum(item["subtotal"] for item in rapidos)

    return render(request, "ventas/nueva_venta.html", {
        "productos": pagina,
        "pagina": pagina,
        "parametros": parametros,
        "secciones": secciones,
        "subcategorias": subcategorias,
        "seccion_actual": seccion_actual,
        "categoria_seleccionada": categoria_id,
        "parametros_sin_categoria": sin_categoria.urlencode(),
        "incluir_agotados": incluir_agotados,
        "idiomas": Producto.IDIOMAS,
        "idioma_seleccionado": idioma,
        "caja": Caja.objects.filter(estado="ABIERTA").first(),
        "monto_sugerido": monto_sugerido(),
        "items": items,
        "rapidos": rapidos,
        "hay_carrito": bool(items or rapidos),
        "sugerencias_rapidas": SUGERENCIAS_RAPIDAS,
        "total": total,
        "medios_pago": Venta.MEDIOS_PAGO,
        "unidades": (
            sum(item["cantidad"] for item in items)
            + sum(item["cantidad"] for item in rapidos)
        ),
        "buscar": buscar,
    })


@login_required
@require_POST
def escanear_producto(request):
    """
    Recibe lo que escribe el lector de código de barras (o el vendedor).
    1. Si coincide exacto con un código de barras o un SKU: agrega 1 al carrito.
    2. Si no: muestra el catálogo filtrado por ese texto.
    """
    verificar_vendedor(request)

    codigo = request.POST.get("codigo", "").strip()

    if not codigo:
        return redirect("ventas:nueva")

    coincidencia = Q(codigo_barras=codigo) | Q(sku__iexact=codigo)
    producto = Producto.objects.filter(coincidencia, activo=True).first()

    if not producto:
        inactivo = Producto.objects.filter(coincidencia, activo=False).first()

        if inactivo:
            messages.error(
                request,
                f"El producto {inactivo.nombre} está desactivado y no se puede vender."
            )
            return redirect("ventas:nueva")

        url = reverse("ventas:nueva") + "?" + urlencode({"buscar": codigo})
        return redirect(url)

    carrito = request.session.get("carrito", {})
    clave = str(producto.id)
    nueva_cantidad = carrito.get(clave, 0) + 1

    if nueva_cantidad > producto.stock_actual:
        messages.error(
            request,
            f"No hay stock suficiente de {producto.nombre} "
            f"(stock: {producto.stock_actual})."
        )
    else:
        carrito[clave] = nueva_cantidad
        request.session["carrito"] = carrito
        messages.success(
            request,
            f"Agregado: {producto.nombre} ({nueva_cantidad} en el carrito)."
        )

    return redirect("ventas:nueva")


@login_required
@require_POST
def agregar_producto(request, pk):
    verificar_vendedor(request)

    producto = get_object_or_404(
        Producto, pk=pk, activo=True
    )

    try:
        cantidad = int(request.POST.get("cantidad", 1))
    except ValueError:
        cantidad = 0

    carrito = request.session.get("carrito", {})
    clave = str(pk)
    nueva_cantidad = carrito.get(clave, 0) + cantidad

    if cantidad <= 0:
        messages.error(request, "Cantidad inválida.")
    elif nueva_cantidad > producto.stock_actual:
        messages.error(request, "No hay stock suficiente.")
    else:
        carrito[clave] = nueva_cantidad
        request.session["carrito"] = carrito

    return volver_a_nueva_venta(request)


@login_required
@require_POST
def actualizar_carrito(request, pk):
    verificar_vendedor(request)

    producto = get_object_or_404(
        Producto, pk=pk, activo=True
    )

    try:
        cantidad = int(request.POST.get("cantidad", 1))
    except ValueError:
        cantidad = 0

    if cantidad <= 0:
        messages.error(request, "Cantidad no disponible.")
    elif cantidad > producto.stock_actual:
        messages.error(
            request,
            f"Solo hay {producto.stock_actual} unidades de {producto.nombre}."
        )
    else:
        carrito = request.session.get("carrito", {})
        carrito[str(pk)] = cantidad
        request.session["carrito"] = carrito

    return volver_a_nueva_venta(request)


@login_required
@require_POST
def quitar_producto(request, pk):
    verificar_vendedor(request)

    carrito = request.session.get("carrito", {})
    carrito.pop(str(pk), None)
    request.session["carrito"] = carrito

    return volver_a_nueva_venta(request)


@login_required
@require_POST
def agregar_rapido(request):
    """Agrega al carrito algo que no está en el inventario."""
    verificar_vendedor(request)

    descripcion = " ".join(request.POST.get("descripcion", "").split())
    cantidad_texto = request.POST.get("cantidad", "1").strip() or "1"
    precio = leer_monto(request.POST.get("precio", ""))

    if not descripcion:
        messages.error(request, "Escribe qué se vendió.")
        return volver_a_nueva_venta(request)

    if len(descripcion) > LARGO_DESCRIPCION_RAPIDA:
        messages.error(
            request,
            f"La descripción puede tener hasta {LARGO_DESCRIPCION_RAPIDA} caracteres."
        )
        return volver_a_nueva_venta(request)

    if not cantidad_texto.isdigit() or not 1 <= int(cantidad_texto) <= MAX_CANTIDAD_RAPIDA:
        messages.error(request, "La cantidad debe ser un número entre 1 y 999.")
        return volver_a_nueva_venta(request)

    if precio is None or precio <= 0:
        messages.error(request, "Indica el precio de lo que se vendió.")
        return volver_a_nueva_venta(request)

    rapidos = request.session.get("venta_rapida", [])
    siguiente_id = max((item.get("id", 0) for item in rapidos), default=0) + 1

    rapidos.append({
        "id": siguiente_id,
        "descripcion": descripcion,
        "cantidad": int(cantidad_texto),
        "precio": str(precio),
    })
    request.session["venta_rapida"] = rapidos

    messages.success(request, f"Agregado: {descripcion} (venta rápida).")

    return volver_a_nueva_venta(request)


@login_required
@require_POST
def quitar_rapido(request, item_id):
    verificar_vendedor(request)

    request.session["venta_rapida"] = [
        item for item in request.session.get("venta_rapida", [])
        if item.get("id") != item_id
    ]

    return volver_a_nueva_venta(request)


@login_required
@require_POST
def vaciar_carrito(request):
    verificar_vendedor(request)

    request.session.pop("carrito", None)
    request.session.pop("venta_rapida", None)

    return volver_a_nueva_venta(request)


@login_required
@require_POST
def confirmar_venta(request):
    verificar_vendedor(request)

    carrito = request.session.get("carrito", {})
    rapidos = leer_items_rapidos(request)

    if not carrito and not rapidos:
        messages.error(request, "El carrito está vacío.")
        return redirect("ventas:nueva")

    medio_pago = request.POST.get("medio_pago", "")
    medios_validos = dict(Venta.MEDIOS_PAGO)

    if medio_pago not in medios_validos:
        messages.error(request, "Debes elegir el medio de pago.")
        return redirect("ventas:nueva")

    monto_recibido = None

    if medio_pago == "EFECTIVO":
        monto_recibido = leer_monto(request.POST.get("monto_recibido", ""))

        if monto_recibido is None:
            messages.error(request, "Indica con cuánto paga el cliente.")
            return redirect("ventas:nueva")

    try:
        with transaction.atomic():
            # Toda venta queda en la caja abierta; sin caja no se vende
            caja = Caja.objects.select_for_update().filter(estado="ABIERTA").first()

            if caja is None:
                raise ValueError("No hay una caja abierta. Abre la caja antes de vender.")

            venta = Venta.objects.create(
                vendedor=request.user,
                medio_pago=medio_pago,
                monto_recibido=monto_recibido,
                caja=caja,
            )
            total = Decimal("0")

            for producto_id, cantidad in carrito.items():
                if not isinstance(cantidad, int) or cantidad <= 0:
                    raise ValueError("Cantidad inválida.")

                producto = Producto.objects.get(
                    pk=producto_id,
                    activo=True
                )

                actualizado = Producto.objects.filter(
                    pk=producto.pk,
                    activo=True,
                    stock_actual__gte=cantidad
                ).update(
                    stock_actual=F("stock_actual") - cantidad
                )

                if not actualizado:
                    raise ValueError(
                        f"Stock insuficiente para {producto.nombre}."
                    )

                producto.refresh_from_db()

                subtotal = producto.precio_final * cantidad

                DetalleVenta.objects.create(
                    venta=venta,
                    producto=producto,
                    cantidad=cantidad,
                    precio_original=producto.precio,
                    descuento_aplicado=(
                        producto.descuento if producto.descuento_activo else 0
                    ),
                    precio_unitario=producto.precio_final,
                    subtotal=subtotal,
                )   

                MovimientoInventario.objects.create(
                    producto=producto,
                    tipo="SALIDA",
                    cantidad=cantidad,
                    motivo=f"Venta #{venta.id}",
                    stock_resultante=producto.stock_actual,
                    venta=venta,
                    usuario=request.user,
                )

                total += subtotal

            # Ventas rápidas: quedan registradas pero no mueven stock
            for item in rapidos:
                DetalleVenta.objects.create(
                    venta=venta,
                    producto=None,
                    descripcion=item["descripcion"],
                    cantidad=item["cantidad"],
                    precio_original=item["precio"],
                    descuento_aplicado=0,
                    precio_unitario=item["precio"],
                    subtotal=item["subtotal"],
                )

                total += item["subtotal"]

            if monto_recibido is not None and monto_recibido < total:
                raise ValueError(
                    f"El monto recibido ({pesos(monto_recibido)}) "
                    f"es menor que el total ({pesos(total)})."
                )

            venta.total = total
            venta.save()

    except Producto.DoesNotExist:
        messages.error(
            request,
            "Uno de los productos ya no está disponible."
        )
        return redirect("ventas:nueva")

    except ValueError as error:
        messages.error(request, str(error))
        return redirect("ventas:nueva")

    request.session.pop("carrito", None)
    request.session.pop("venta_rapida", None)

    mensaje = (
        f"Venta #{venta.id} registrada correctamente "
        f"({venta.get_medio_pago_display()})."
    )

    if venta.vuelto is not None:
        mensaje += f" Vuelto: {pesos(venta.vuelto)}."

    messages.success(request, mensaje)

    return redirect("ventas:nueva")

@login_required
def historial_ventas(request):
    verificar_vendedor(request)

    es_admin = es_administrador(request.user)

    ventas = Venta.objects.select_related("vendedor").annotate(
        anulacion_pendiente=Exists(
            SolicitudAnulacion.objects.filter(
                venta=OuterRef("pk"),
                estado="PENDIENTE",
            )
        )
    )

    if not es_admin:
        ventas = ventas.filter(vendedor=request.user)

    # Resumen del día (como el de Transbank: se reinicia cada día).
    # El vendedor ve lo suyo; el administrador ve todo o el vendedor elegido.
    vendedor_resumen = request.GET.get("vendedor", "")
    ventas_hoy = ventas.filter(fecha__date=timezone.localdate())

    if es_admin and vendedor_resumen.isdigit():
        ventas_hoy = ventas_hoy.filter(vendedor_id=int(vendedor_resumen))

    medios_hoy = totales_por_medio(ventas_hoy)
    resumen_hoy = {
        "total": sum(m["total"] for m in medios_hoy),
        "cantidad": sum(m["cantidad"] for m in medios_hoy),
        "anuladas": ventas_hoy.filter(anulada=True).count(),
        "medios": [m for m in medios_hoy if m["cantidad"]],
    }

    caja = request.GET.get("caja", "")
    caja_id = int(caja) if caja.isdigit() else None

    if caja_id:
        ventas = ventas.filter(caja_id=caja_id)

    estado = request.GET.get("estado", "")
    vendedor = request.GET.get("vendedor", "")
    medio_pago = request.GET.get("medio_pago", "")

    if estado == "registrada":
        ventas = ventas.filter(anulada=False)
    elif estado == "anulada":
        ventas = ventas.filter(anulada=True)
    elif estado == "pendiente":
        ventas = ventas.filter(anulacion_pendiente=True)

    if medio_pago == "SIN_REGISTRAR":
        ventas = ventas.filter(medio_pago="")
    elif medio_pago in dict(Venta.MEDIOS_PAGO):
        ventas = ventas.filter(medio_pago=medio_pago)

    vendedor_id = int(vendedor) if vendedor.isdigit() else None

    if es_admin and vendedor_id:
        ventas = ventas.filter(vendedor_id=vendedor_id)

    ventas, desde, hasta = filtrar_por_fechas(request, ventas)

    pagina, parametros = paginar(request, ventas.order_by("-fecha", "-id"))

    vendedores = []

    if es_admin:
        vendedores = get_user_model().objects.filter(
            venta__isnull=False
        ).distinct().order_by("username")

    return render(request, "ventas/historial.html", {
        "ventas": pagina,
        "pagina": pagina,
        "parametros": parametros,
        "es_admin": es_admin,
        "vendedores": vendedores,
        "estado_seleccionado": estado,
        "vendedor_seleccionado": vendedor_id,
        "medios_pago": Venta.MEDIOS_PAGO,
        "medio_pago_seleccionado": medio_pago,
        "desde": desde,
        "hasta": hasta,
        "resumen_hoy": resumen_hoy,
        "caja_filtrada": caja_id,
    })


def ventas_siguientes(venta, limite=5):
    """Ventas del mismo vendedor hechas después, el mismo día (para revisar cambios)."""
    return (
        Venta.objects
        .filter(
            vendedor_id=venta.vendedor_id,
            fecha__gt=venta.fecha,
            fecha__date=timezone.localdate(venta.fecha),
        )
        .prefetch_related("detalles__producto")
        .order_by("fecha", "id")[:limite]
    )


def motivo_no_anulable(venta):
    """Devuelve el motivo por el que no se puede anular, o None si se puede."""
    if venta.anulada:
        return "Esta venta ya fue anulada."

    if venta.detalles.filter(producto__activo=False).exists():
        return "No se puede anular la venta porque contiene productos desactivados."

    return None


def ejecutar_anulacion(venta, usuario, motivo):
    """
    Devuelve el stock, deja los movimientos enlazados y marca la venta como
    anulada. Si había una solicitud pendiente, queda aprobada por "usuario".
    Debe llamarse dentro de transaction.atomic() con la venta bloqueada.
    """
    ahora = timezone.now()

    for detalle in venta.detalles.select_related("producto"):
        producto = detalle.producto

        # Las ventas rápidas no tienen stock que devolver
        if producto is None:
            continue

        Producto.objects.filter(pk=producto.pk).update(
            stock_actual=F("stock_actual") + detalle.cantidad
        )

        producto.refresh_from_db()

        MovimientoInventario.objects.create(
            producto=producto,
            tipo="ENTRADA",
            cantidad=detalle.cantidad,
            motivo=f"Anulación venta #{venta.id}: {motivo}",
            stock_resultante=producto.stock_actual,
            venta=venta,
            usuario=usuario,
        )

    venta.anulada = True
    venta.motivo_anulacion = motivo
    venta.anulada_por = usuario
    venta.fecha_anulacion = ahora
    venta.save(update_fields=[
        "anulada",
        "motivo_anulacion",
        "anulada_por",
        "fecha_anulacion",
    ])

    venta.solicitudes_anulacion.filter(estado="PENDIENTE").update(
        estado="APROBADA",
        revisada_por=usuario,
        fecha_revision=ahora,
    )


def intentos_fallidos_hoy(usuario):
    return IntentoAprobacionFallido.objects.filter(
        vendedor=usuario,
        fecha__date=timezone.localdate(),
    ).count()


def redirigir_a_siguiente(request, por_defecto):
    siguiente = request.POST.get("next", "")

    if siguiente and url_has_allowed_host_and_scheme(
        siguiente,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        return redirect(siguiente)

    return redirect(por_defecto)


@login_required
def detalle_venta(request, pk):
    verificar_vendedor(request)

    es_admin = es_administrador(request.user)

    ventas = Venta.objects.select_related("vendedor", "anulada_por")

    if not es_admin:
        ventas = ventas.filter(vendedor=request.user)

    venta = get_object_or_404(ventas, pk=pk)

    detalles = venta.detalles.select_related("producto")

    solicitudes = venta.solicitudes_anulacion.select_related(
        "solicitada_por", "revisada_por"
    ).order_by("fecha_solicitud", "id")

    solicitud_pendiente = next(
        (s for s in solicitudes if s.estado == "PENDIENTE"), None
    )
    solicitud_rechazada = next(
        (s for s in solicitudes if s.estado == "RECHAZADA"), None
    )

    es_de_hoy = timezone.localdate(venta.fecha) == timezone.localdate()

    puede_solicitar = (
        not es_admin
        and venta.vendedor_id == request.user.id
        and not venta.anulada
        and not solicitud_pendiente
        and not solicitud_rechazada
        and es_de_hoy
    )

    return render(request, "ventas/detalle.html", {
        "venta": venta,
        "detalles": detalles,
        "es_admin": es_admin,
        "solicitudes": solicitudes,
        "solicitud_pendiente": solicitud_pendiente,
        "solicitud_rechazada": solicitud_rechazada,
        "puede_solicitar": puede_solicitar,
        "aprobacion_bloqueada": (
            puede_solicitar
            and intentos_fallidos_hoy(request.user) >= MAX_INTENTOS_ADMIN
        ),
        "es_de_hoy": es_de_hoy,
        "ventas_siguientes": (
            ventas_siguientes(venta) if es_admin and solicitud_pendiente else []
        ),
    })

@login_required
@require_POST
def anular_venta(request, pk):
    es_admin = es_administrador(request.user)

    if not es_admin:
        raise PermissionDenied

    motivo = request.POST.get("motivo", "").strip()

    if not motivo:
        messages.error(request, "Debes indicar el motivo de anulación.")
        return redirect("ventas:detalle", pk=pk)

    with transaction.atomic():
        venta = get_object_or_404(
            Venta.objects.select_for_update(),
            pk=pk
        )

        error = motivo_no_anulable(venta)

        if error:
            messages.error(request, error)
            return redirect("ventas:detalle", pk=pk)

        ejecutar_anulacion(venta, request.user, motivo)

    messages.success(request, "Venta anulada correctamente.")
    return redirect("ventas:detalle", pk=pk)


@login_required
@require_POST
def solicitar_anulacion(request, pk):
    """
    El vendedor pide anular una de sus ventas del día.
    Si el administrador está presente, puede aprobarla en el momento
    escribiendo su usuario y contraseña (sin cerrar la sesión del vendedor).
    """
    verificar_vendedor(request)

    motivo = request.POST.get("motivo", "").strip()
    usuario_admin = request.POST.get("admin_usuario", "").strip()
    clave_admin = request.POST.get("admin_password", "")

    with transaction.atomic():
        venta = get_object_or_404(
            Venta.objects.select_for_update(),
            pk=pk,
            vendedor=request.user,
        )

        if venta.anulada:
            error = "Esta venta ya fue anulada."
        elif venta.solicitudes_anulacion.filter(estado="PENDIENTE").exists():
            error = "Esta venta ya tiene una solicitud de anulación pendiente."
        elif venta.solicitudes_anulacion.filter(estado="RECHAZADA").exists():
            error = (
                "La solicitud de anulación de esta venta fue rechazada. "
                "Para anularla habla con el administrador."
            )
        elif timezone.localdate(venta.fecha) != timezone.localdate():
            error = (
                "Solo puedes solicitar anular ventas de hoy. "
                "Para ventas anteriores habla con el administrador."
            )
        elif not motivo:
            error = "Debes indicar el motivo de la anulación."
        else:
            error = None

        if error:
            messages.error(request, error)
            return redirect("ventas:detalle", pk=pk)

        administrador = None

        if usuario_admin or clave_admin:
            if intentos_fallidos_hoy(request.user) >= MAX_INTENTOS_ADMIN:
                messages.error(
                    request,
                    "\"Aprobar ahora\" está bloqueado por hoy por intentos fallidos. "
                    "Envía la solicitud sin contraseña para que quede pendiente."
                )
                return redirect("ventas:detalle", pk=pk)

            administrador = authenticate(
                request,
                username=usuario_admin,
                password=clave_admin,
            )

            if not administrador or not es_administrador(administrador):
                IntentoAprobacionFallido.objects.create(
                    vendedor=request.user,
                    venta=venta,
                    usuario_ingresado=usuario_admin[:150],
                )
                restantes = MAX_INTENTOS_ADMIN - intentos_fallidos_hoy(request.user)

                if restantes > 0:
                    aviso = f"Te quedan {restantes} intento(s) por hoy."
                else:
                    aviso = "\"Aprobar ahora\" quedó bloqueado por hoy."

                messages.error(
                    request,
                    "Usuario o contraseña de administrador incorrectos. "
                    f"La solicitud no se envió. {aviso}"
                )
                return redirect("ventas:detalle", pk=pk)

            error = motivo_no_anulable(venta)

            if error:
                messages.error(request, error)
                return redirect("ventas:detalle", pk=pk)

        SolicitudAnulacion.objects.create(
            venta=venta,
            solicitada_por=request.user,
            motivo=motivo,
        )

        if administrador:
            ejecutar_anulacion(venta, administrador, motivo)

    if administrador:
        messages.success(
            request,
            f"Venta #{venta.id} anulada. Aprobada por {administrador.username}."
        )
    else:
        messages.warning(
            request,
            f"Solicitud enviada. La venta #{venta.id} queda pendiente "
            "hasta que el administrador la revise."
        )

    return redirect("ventas:detalle", pk=pk)


@login_required
def solicitudes_anulacion(request):
    if not es_administrador(request.user):
        raise PermissionDenied

    estado = request.GET.get("estado", "PENDIENTE")

    solicitudes = SolicitudAnulacion.objects.select_related(
        "venta__vendedor", "solicitada_por", "revisada_por"
    )

    if estado in dict(SolicitudAnulacion.ESTADOS):
        solicitudes = solicitudes.filter(estado=estado)

    # Filtros: fecha de la venta (la que se compara con las cámaras) y vendedor
    solicitudes, desde, hasta = filtrar_por_fechas(
        request, solicitudes, campo="venta__fecha"
    )

    vendedor = request.GET.get("vendedor", "")
    vendedor_id = int(vendedor) if vendedor.isdigit() else None

    if vendedor_id:
        solicitudes = solicitudes.filter(venta__vendedor_id=vendedor_id)

    vendedores = get_user_model().objects.filter(
        venta__solicitudes_anulacion__isnull=False
    ).distinct().order_by("username")

    # Las pestañas de estado conservan los demás filtros
    filtros_sin_estado = request.GET.copy()
    filtros_sin_estado.pop("estado", None)
    filtros_sin_estado.pop("page", None)

    pagina, parametros = paginar(
        request,
        solicitudes.order_by("-fecha_solicitud", "-id"),
    )

    for solicitud in pagina:
        solicitud.productos = solicitud.venta.detalles.select_related("producto")
        solicitud.ventas_siguientes = ventas_siguientes(solicitud.venta)

    return render(request, "ventas/solicitudes_anulacion.html", {
        "solicitudes": pagina,
        "pagina": pagina,
        "parametros": parametros,
        "estados": SolicitudAnulacion.ESTADOS,
        "estado_seleccionado": estado,
        "desde": desde,
        "hasta": hasta,
        "vendedores": vendedores,
        "vendedor_seleccionado": vendedor_id,
        "filtros_sin_estado": filtros_sin_estado.urlencode(),
    })


@login_required
@require_POST
def aprobar_solicitud(request, pk):
    if not es_administrador(request.user):
        raise PermissionDenied

    with transaction.atomic():
        solicitud = get_object_or_404(
            SolicitudAnulacion.objects.select_for_update(),
            pk=pk,
        )
        venta = Venta.objects.select_for_update().get(pk=solicitud.venta_id)

        if solicitud.estado != "PENDIENTE":
            messages.error(request, "Esta solicitud ya fue revisada.")
            return redirigir_a_siguiente(request, "ventas:solicitudes")

        error = motivo_no_anulable(venta)

        if error:
            messages.error(request, error)
            return redirigir_a_siguiente(request, "ventas:solicitudes")

        ejecutar_anulacion(venta, request.user, solicitud.motivo)

    messages.success(request, f"Anulación de la venta #{venta.id} aprobada.")
    return redirigir_a_siguiente(request, "ventas:solicitudes")


@login_required
@require_POST
def rechazar_solicitud(request, pk):
    if not es_administrador(request.user):
        raise PermissionDenied

    comentario = request.POST.get("comentario", "").strip()

    with transaction.atomic():
        solicitud = get_object_or_404(
            SolicitudAnulacion.objects.select_for_update(),
            pk=pk,
        )

        if solicitud.estado != "PENDIENTE":
            messages.error(request, "Esta solicitud ya fue revisada.")
            return redirigir_a_siguiente(request, "ventas:solicitudes")

        solicitud.estado = "RECHAZADA"
        solicitud.revisada_por = request.user
        solicitud.fecha_revision = timezone.now()
        solicitud.comentario_revision = comentario
        solicitud.save(update_fields=[
            "estado",
            "revisada_por",
            "fecha_revision",
            "comentario_revision",
        ])

    messages.success(
        request,
        f"Solicitud rechazada. La venta #{solicitud.venta_id} sigue registrada."
    )
    return redirigir_a_siguiente(request, "ventas:solicitudes")