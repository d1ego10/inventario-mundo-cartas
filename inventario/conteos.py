"""
Toma de inventario (conteo físico).

Mientras el conteo está en curso se registra lo contado de cada producto.
Junto con la cantidad se guarda el stock que tenía el sistema en ese
momento: si después se vende algo, esa venta no aparece como diferencia.

Al cerrar, cada diferencia queda como un movimiento "Ajuste por conteo".
"""
from django.db import transaction
from django.utils import timezone

from .listados import filtrar_por_categoria
from .models import ConteoInventario, DetalleConteo, MovimientoInventario, Producto


class ErrorConteo(Exception):
    pass


def productos_del_alcance(categoria):
    productos = Producto.objects.filter(activo=True)
    if categoria:
        productos = filtrar_por_categoria(productos, categoria.pk)
    return productos


@transaction.atomic
def iniciar_conteo(categoria, usuario, observacion=""):
    if ConteoInventario.objects.filter(estado="EN_CURSO").exists():
        raise ErrorConteo("Ya hay un conteo en curso. Ciérralo o cancélalo antes de empezar otro.")

    conteo = ConteoInventario.objects.create(
        categoria=categoria,
        iniciado_por=usuario,
        observacion=observacion,
    )

    DetalleConteo.objects.bulk_create([
        DetalleConteo(conteo=conteo, producto=producto)
        for producto in productos_del_alcance(categoria)
    ])

    return conteo


def buscar_detalle(conteo, codigo):
    """Busca por código de barras o SKU exacto (lo que manda la pistola)."""
    codigo = codigo.strip()

    if not codigo:
        raise ErrorConteo("Escanea o escribe un código.")

    producto = (
        Producto.objects.filter(codigo_barras=codigo).first()
        or Producto.objects.filter(sku__iexact=codigo).first()
    )

    if not producto:
        raise ErrorConteo(f"No hay ningún producto con el código \"{codigo}\".")

    detalle = conteo.detalles.filter(producto=producto).first()

    if detalle:
        return detalle

    # Producto creado después de empezar el conteo, pero de esta sección
    if producto.activo and productos_del_alcance(conteo.categoria).filter(pk=producto.pk).exists():
        return DetalleConteo.objects.create(conteo=conteo, producto=producto)

    if not producto.activo:
        raise ErrorConteo(f"\"{producto.nombre}\" está desactivado.")

    raise ErrorConteo(f"\"{producto.nombre}\" no es de {conteo.alcance}; no entra en este conteo.")


@transaction.atomic
def registrar_cantidad(detalle, cantidad, sumar, usuario):
    """sumar=True suma a lo ya contado (escaneo); False reemplaza (corrección)."""
    detalle = DetalleConteo.objects.select_for_update().select_related("producto").get(pk=detalle.pk)

    if cantidad < 0:
        raise ErrorConteo("La cantidad no puede ser negativa.")

    if sumar:
        detalle.cantidad_contada = (detalle.cantidad_contada or 0) + cantidad
    else:
        detalle.cantidad_contada = cantidad

    detalle.stock_al_contar = detalle.producto.stock_actual
    detalle.fecha_conteo = timezone.now()
    detalle.contado_por = usuario
    detalle.save()

    return detalle


@transaction.atomic
def quitar_conteo(detalle):
    """Deja el producto como 'no contado' (si se contó por error)."""
    detalle.cantidad_contada = None
    detalle.stock_al_contar = None
    detalle.fecha_conteo = None
    detalle.contado_por = None
    detalle.save()
    return detalle


def movidos_despues_de_contar(conteo):
    """Ids de detalles cuyo producto tuvo movimientos después de contarlo."""
    ids = set()

    for detalle in conteo.detalles.filter(cantidad_contada__isnull=False):
        if MovimientoInventario.objects.filter(
            producto_id=detalle.producto_id,
            fecha__gt=detalle.fecha_conteo,
        ).exists():
            ids.add(detalle.pk)

    return ids


def resumen_conteo(detalles):
    """detalles: lista de DetalleConteo con producto cargado."""
    resumen = {
        "total": len(detalles),
        "contados": 0,
        "no_contados": 0,
        "con_diferencia": 0,
        "faltan": 0,
        "sobran": 0,
        "valor_faltante": 0,
        "valor_sobrante": 0,
    }

    for detalle in detalles:
        diferencia = detalle.diferencia_actual

        if diferencia is None:
            resumen["no_contados"] += 1
            continue

        resumen["contados"] += 1

        if diferencia:
            resumen["con_diferencia"] += 1
            valor = abs(diferencia) * detalle.producto.precio_final

            if diferencia < 0:
                resumen["faltan"] += -diferencia
                resumen["valor_faltante"] += valor
            else:
                resumen["sobran"] += diferencia
                resumen["valor_sobrante"] += valor

    return resumen


@transaction.atomic
def cerrar_conteo(conteo, usuario, no_contados_en_cero=False, observacion=""):
    conteo = ConteoInventario.objects.select_for_update().get(pk=conteo.pk)

    if conteo.estado != "EN_CURSO":
        raise ErrorConteo("Este conteo ya no está en curso.")

    ajustes = 0
    motivo = f"Ajuste por conteo #{conteo.pk}"

    for detalle in conteo.detalles.select_related("producto"):
        producto = Producto.objects.select_for_update().get(pk=detalle.producto_id)

        if not detalle.contado:
            if not no_contados_en_cero:
                continue
            # No se encontró en la tienda: cuenta como 0
            detalle.cantidad_contada = 0
            detalle.stock_al_contar = producto.stock_actual
            detalle.fecha_conteo = timezone.now()
            detalle.contado_por = usuario

        diferencia = detalle.cantidad_contada - detalle.stock_al_contar
        detalle.diferencia = diferencia
        detalle.save()

        nuevo_stock = max(0, producto.stock_actual + diferencia)
        ajuste = nuevo_stock - producto.stock_actual

        if not ajuste:
            continue

        producto.stock_actual = nuevo_stock
        producto.save(update_fields=["stock_actual"])

        MovimientoInventario.objects.create(
            producto=producto,
            tipo="ENTRADA" if ajuste > 0 else "SALIDA",
            cantidad=abs(ajuste),
            motivo=motivo,
            stock_resultante=nuevo_stock,
            conteo=conteo,
            usuario=usuario,
        )
        ajustes += 1

    conteo.estado = "CERRADO"
    conteo.cerrado_por = usuario
    conteo.fecha_cierre = timezone.now()
    if observacion:
        conteo.observacion = "\n".join(t for t in (conteo.observacion, observacion) if t)
    conteo.save()

    return ajustes


def cancelar_conteo(conteo, usuario, observacion=""):
    if conteo.estado != "EN_CURSO":
        raise ErrorConteo("Este conteo ya no está en curso.")

    conteo.estado = "CANCELADO"
    conteo.cerrado_por = usuario
    conteo.fecha_cierre = timezone.now()
    if observacion:
        conteo.observacion = "\n".join(t for t in (conteo.observacion, observacion) if t)
    conteo.save()
