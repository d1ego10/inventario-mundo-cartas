"""Etiquetas para el menú lateral (base.html)."""
from django import template

from usuarios.permisos import es_administrador, puede_vender

register = template.Library()


@register.simple_tag(takes_context=True)
def activo(context, *rutas):
    """
    Devuelve "active" si la página actual es una de esas rutas.
    Cada ruta es el comienzo de "namespace:nombre", por ejemplo
    "inventario:producto" marca productos, producto_crear, producto_detalle...
    """
    request = context.get("request")
    coincidencia = getattr(request, "resolver_match", None)

    if not coincidencia:
        return ""

    actual = f"{coincidencia.namespace}:{coincidencia.url_name}"
    return "active" if any(actual.startswith(ruta) for ruta in rutas) else ""


@register.simple_tag
def permisos_menu(user):
    return {
        "admin": es_administrador(user),
        "vender": puede_vender(user),
    }


@register.simple_tag
def anulaciones_pendientes():
    from ventas.models import SolicitudAnulacion

    return SolicitudAnulacion.objects.filter(estado="PENDIENTE").count()
