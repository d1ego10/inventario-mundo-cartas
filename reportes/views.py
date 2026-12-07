from django.shortcuts import render

# Create your views here.
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, HttpResponse
from django.utils import timezone

from usuarios.permisos import es_administrador
from inventario.contacto import opciones_reposicion
from .inventario import obtener_inventario
from .exportar import generar_excel, generar_pdf
from .catalogo import generar_catalogo
from . import respaldos

ALERTAS_EN_PANEL = 20


def verificar_admin(request):
    es_admin = es_administrador(request.user)

    if not es_admin:
        raise PermissionDenied


def fecha_generacion():
    """Devuelve (texto para mostrar, texto para el nombre del archivo)."""
    ahora = timezone.localtime()
    return ahora.strftime("%d/%m/%Y %H:%M:%S"), ahora.strftime("%Y-%m-%d_%H%M")


@login_required
def panel(request):
    verificar_admin(request)

    inventario = obtener_inventario()

    alertas = sorted(
        (f for f in inventario["filas"] if f["estado"] != "Disponible"),
        key=lambda f: (f["stock"], f["nombre"].lower()),
    )

    for fila in alertas[:ALERTAS_EN_PANEL]:
        fila["reposicion"] = opciones_reposicion(fila["producto"])

    return render(request, "reportes/panel.html", {
        "total": inventario["total"],
        "secciones": inventario["secciones"],
        "alertas": alertas[:ALERTAS_EN_PANEL],
        "total_alertas": len(alertas),
        "respaldo": respaldos.estado_respaldos(),
    })


@login_required
def exportar_excel(request):
    verificar_admin(request)

    generado, sufijo = fecha_generacion()

    respuesta = HttpResponse(
        generar_excel(obtener_inventario(), generado),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    respuesta["Content-Disposition"] = (
        f'attachment; filename="inventario_{sufijo}.xlsx"'
    )

    return respuesta


@login_required
def exportar_pdf(request):
    verificar_admin(request)

    generado, sufijo = fecha_generacion()

    respuesta = HttpResponse(
        generar_pdf(obtener_inventario(), generado),
        content_type="application/pdf"
    )
    respuesta["Content-Disposition"] = (
        f'attachment; filename="inventario_{sufijo}.pdf"'
    )

    return respuesta


@login_required
def exportar_catalogo(request):
    """Catálogo para clientes. Con ?stock=si muestra la cantidad exacta."""
    verificar_admin(request)

    con_stock = request.GET.get("stock") == "si"
    ahora = timezone.localtime()

    respuesta = HttpResponse(
        generar_catalogo(
            obtener_inventario(),
            ahora.strftime("%d/%m/%Y"),
            con_stock=con_stock,
        ),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    respuesta["Content-Disposition"] = (
        f'attachment; filename="catalogo_mundo_cartas_{ahora:%Y-%m-%d}.xlsx"'
    )

    return respuesta


@login_required
def descargar_respaldo(request):
    """Zip con la base de datos y las fotos, para guardarlo fuera del notebook."""
    verificar_admin(request)

    archivo = respaldos.generar_zip()
    respaldos.registrar_descarga()

    _, sufijo = fecha_generacion()

    return FileResponse(
        archivo,
        as_attachment=True,
        filename=f"respaldo_mundo_cartas_{sufijo}.zip",
        content_type="application/zip",
    )
