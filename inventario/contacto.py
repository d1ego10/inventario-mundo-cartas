"""Enlaces para pedir reposición a un proveedor por su canal de contacto."""
from urllib.parse import quote

from .models import MovimientoInventario, Proveedor


def numero_whatsapp(telefono):
    """
    Convierte un teléfono chileno al formato de wa.me (solo dígitos, con 56).
    "9 1234 5678" -> "56912345678". Devuelve "" si no se puede.
    """
    digitos = "".join(c for c in telefono or "" if c.isdigit())

    if len(digitos) == 9 and digitos.startswith("9"):
        return "56" + digitos

    if len(digitos) == 8:
        return "569" + digitos

    if len(digitos) >= 10:
        return digitos

    return ""


def mensaje_reposicion(producto):
    nombre = producto.nombre

    if producto.variante:
        nombre += f" ({producto.variante})"

    return (
        "Hola, te escribo de Mundo Cartas. "
        f"Necesito reponer {nombre}, SKU {producto.sku}. "
        f"Stock actual: {producto.stock_actual}."
    )


def enlace_por_canal(proveedor, canal, mensaje, asunto):
    """Devuelve el enlace del canal o None si el proveedor no tiene ese dato."""
    if canal == "WHATSAPP":
        numero = numero_whatsapp(proveedor.telefono)
        if numero:
            return f"https://wa.me/{numero}?text={quote(mensaje)}"

    elif canal == "CORREO":
        if proveedor.correo:
            return (
                f"mailto:{proveedor.correo}"
                f"?subject={quote(asunto)}&body={quote(mensaje)}"
            )

    elif canal == "INSTAGRAM":
        if proveedor.instagram:
            return f"https://ig.me/m/{quote(proveedor.instagram)}"

    elif canal == "FACEBOOK":
        if proveedor.facebook:
            return f"https://m.me/{quote(proveedor.facebook)}"

    return None


def proveedor_de_reposicion(producto):
    """
    El proveedor habitual del producto. Si no tiene, el de la última
    entrada registrada (sugerido).
    Devuelve (proveedor, es_sugerido).
    """
    if producto.proveedor_id and producto.proveedor.activo:
        return producto.proveedor, False

    ultima_entrada = (
        MovimientoInventario.objects
        .filter(
            producto=producto,
            tipo="ENTRADA",
            proveedor__isnull=False,
            proveedor__activo=True,
        )
        .select_related("proveedor")
        .order_by("-fecha", "-id")
        .first()
    )

    if ultima_entrada:
        return ultima_entrada.proveedor, True

    return None, False


def opciones_reposicion(producto):
    """
    Todo lo que necesita la plantilla para el botón "Pedir reposición".
    El primer canal de la lista es el principal (el preferido, o el
    primero disponible: WhatsApp, Correo, Instagram, Facebook).
    """
    proveedor, es_sugerido = proveedor_de_reposicion(producto)

    if not proveedor:
        return None

    mensaje = mensaje_reposicion(producto)
    asunto = f"Reposición: {producto.nombre}"

    orden = [valor for valor, _ in Proveedor.CANALES]

    if proveedor.canal_preferido in orden:
        orden.remove(proveedor.canal_preferido)
        orden.insert(0, proveedor.canal_preferido)

    nombres = dict(Proveedor.CANALES)
    canales = []

    for canal in orden:
        url = enlace_por_canal(proveedor, canal, mensaje, asunto)

        if url:
            canales.append({
                "canal": canal,
                "nombre": nombres[canal],
                "url": url,
                # Instagram y Facebook no aceptan texto en el enlace:
                # el botón copia el mensaje para pegarlo en el chat.
                "copiar": canal in ("INSTAGRAM", "FACEBOOK"),
            })

    return {
        "proveedor": proveedor,
        "es_sugerido": es_sugerido,
        "mensaje": mensaje,
        "principal": canales[0] if canales else None,
        "otros": canales[1:],
    }
