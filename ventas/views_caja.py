"""Pantallas de la caja diaria: abrir, movimientos, cerrar e historial."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from inventario.listados import filtrar_por_fechas, paginar
from inventario.templatetags.formato import pesos
from usuarios.permisos import es_administrador, puede_vender

from . import caja as servicio
from .models import Caja
from .views import leer_monto


def verificar_vendedor(request):
    if not puede_vender(request.user):
        raise PermissionDenied


@login_required
def caja_actual(request):
    verificar_vendedor(request)

    caja = servicio.caja_abierta()

    contexto = {
        "caja": caja,
        "es_admin": es_administrador(request.user),
    }

    if caja:
        contexto["resumen"] = servicio.resumen_caja(caja)
        contexto["movimientos"] = caja.movimientos.select_related("usuario").order_by("-fecha", "-id")
    else:
        contexto["monto_sugerido"] = servicio.monto_sugerido()

    return render(request, "ventas/caja.html", contexto)


@login_required
@require_POST
def abrir_caja(request):
    verificar_vendedor(request)

    try:
        servicio.abrir_caja(
            request.user,
            leer_monto(request.POST.get("monto_inicial", "")),
            request.POST.get("observacion", ""),
        )
    except servicio.ErrorCaja as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Caja abierta. Ya se puede vender.")

    destino = request.POST.get("volver")
    return redirect("ventas:nueva" if destino == "venta" else "ventas:caja")


@login_required
@require_POST
def movimiento_caja(request):
    verificar_vendedor(request)

    try:
        movimiento = servicio.registrar_movimiento(
            servicio.caja_abierta(),
            request.user,
            request.POST.get("tipo", ""),
            leer_monto(request.POST.get("monto", "")),
            request.POST.get("motivo", ""),
        )
    except servicio.ErrorCaja as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request,
            f"{movimiento.get_tipo_display()} de {pesos(movimiento.monto)} registrado."
        )

    return redirect("ventas:caja")


def filas_conteo(valores, datos):
    """Filas del formulario de conteo, con lo que ya se había escrito."""
    return [{"valor": valor, "cantidad": datos.get(f"d{valor}", "")} for valor in valores]


@login_required
def cerrar_caja(request):
    verificar_vendedor(request)

    caja = servicio.caja_abierta()

    if caja is None:
        messages.error(request, "No hay una caja abierta.")
        return redirect("ventas:caja")

    if request.method == "POST":
        try:
            conteo, contado = servicio.leer_conteo(request.POST)
            texto_guardado = request.POST.get("efectivo_guardado", "").strip()
            guardado = leer_monto(texto_guardado) if texto_guardado else None

            if texto_guardado and guardado is None:
                raise servicio.ErrorCaja("El efectivo guardado no es un monto válido.")
            caja = servicio.cerrar_caja(
                caja.id,
                request.user,
                conteo,
                contado,
                guardado,
                request.POST.get("observacion", ""),
            )
        except servicio.ErrorCaja as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"Caja #{caja.id} cerrada.")
            return redirect("ventas:caja_detalle", pk=caja.id)

    return render(request, "ventas/caja_cerrar.html", {
        "caja": caja,
        "resumen": servicio.resumen_caja(caja),
        "billetes": filas_conteo(servicio.BILLETES, request.POST),
        "monedas": filas_conteo(servicio.MONEDAS, request.POST),
        "datos": request.POST,
    })


@login_required
def historial_cajas(request):
    if not es_administrador(request.user):
        raise PermissionDenied

    cajas = Caja.objects.select_related("abierta_por", "cerrada_por")
    cajas, desde, hasta = filtrar_por_fechas(request, cajas, campo="fecha_apertura")

    pagina, parametros = paginar(request, cajas.order_by("-fecha_apertura", "-id"))

    return render(request, "ventas/caja_historial.html", {
        "cajas": pagina,
        "pagina": pagina,
        "parametros": parametros,
        "desde": desde,
        "hasta": hasta,
    })


@login_required
def detalle_caja(request, pk):
    verificar_vendedor(request)

    caja = get_object_or_404(
        Caja.objects.select_related("abierta_por", "cerrada_por"),
        pk=pk,
    )

    # El vendedor solo ve las cajas que abrió o cerró él
    es_admin = es_administrador(request.user)

    if not es_admin and request.user.id not in (caja.abierta_por_id, caja.cerrada_por_id):
        raise PermissionDenied

    if caja.estado == "ABIERTA":
        return redirect("ventas:caja")

    return render(request, "ventas/caja_detalle.html", {
        "caja": caja,
        "es_admin": es_admin,
        "medios": servicio.medios_guardados(caja),
        "vendedores": servicio.ventas_por_vendedor(caja.ventas.all()),
        "conteo": servicio.conteo_detallado(caja),
        "movimientos": caja.movimientos.select_related("usuario").order_by("fecha", "id"),
        "ventas": caja.ventas.select_related("vendedor").order_by("fecha", "id"),
    })
