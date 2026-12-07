from datetime import date

from django.core.paginator import Paginator
from django.db.models import Q


POR_PAGINA = 15


def paginar(request, queryset, por_pagina=POR_PAGINA):
    """Devuelve la página pedida en ?page= y los filtros actuales sin 'page'."""
    paginator = Paginator(queryset, por_pagina)
    pagina = paginator.get_page(request.GET.get("page"))

    pagina.rango = paginator.get_elided_page_range(
        pagina.number,
        on_each_side=2,
        on_ends=1
    )

    parametros = request.GET.copy()
    parametros.pop("page", None)

    return pagina, parametros.urlencode()


def leer_fecha(texto):
    """Convierte 'AAAA-MM-DD' en fecha; si no es válida devuelve None."""
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return None


def filtrar_por_fechas(request, queryset, campo="fecha"):
    """Aplica ?desde= y ?hasta= sobre un campo de fecha y hora."""
    desde = leer_fecha(request.GET.get("desde"))
    hasta = leer_fecha(request.GET.get("hasta"))

    if desde:
        queryset = queryset.filter(**{f"{campo}__date__gte": desde})

    if hasta:
        queryset = queryset.filter(**{f"{campo}__date__lte": hasta})

    return queryset, desde, hasta


def filtrar_por_categoria(queryset, categoria_id, campo="categoria"):
    """Filtra por una categoría; si es una sección incluye sus subcategorías."""
    if not categoria_id:
        return queryset

    return queryset.filter(
        Q(**{f"{campo}_id": categoria_id}) |
        Q(**{f"{campo}__padre_id": categoria_id})
    )
