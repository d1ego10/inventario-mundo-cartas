"""
Caja diaria: apertura con efectivo inicial, movimientos de efectivo,
resumen de ventas por medio de pago y cierre con conteo de billetes y monedas.
"""
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.utils import timezone

from .models import Caja, MovimientoCaja, Venta

# Billetes y monedas chilenos en circulación, de mayor a menor
BILLETES = [20000, 10000, 5000, 2000, 1000]
MONEDAS = [500, 100, 50, 10]
DENOMINACIONES = BILLETES + MONEDAS


class ErrorCaja(Exception):
    """Algo que no se puede hacer con la caja; el mensaje es para el usuario."""


def caja_abierta():
    return Caja.objects.filter(estado="ABIERTA").select_related("abierta_por").first()


def monto_sugerido():
    """Lo que quedó en caja al cerrar la última vez (para abrir la siguiente)."""
    ultima = Caja.objects.filter(estado="CERRADA").order_by("-fecha_cierre", "-id").first()
    return ultima.queda_en_caja if ultima and ultima.queda_en_caja is not None else None


def abrir_caja(usuario, monto_inicial, observacion=""):
    if monto_inicial is None or monto_inicial < 0:
        raise ErrorCaja("Indica con cuánto efectivo se abre la caja.")

    try:
        with transaction.atomic():
            if Caja.objects.filter(estado="ABIERTA").exists():
                raise ErrorCaja("Ya hay una caja abierta.")

            return Caja.objects.create(
                abierta_por=usuario,
                monto_inicial=monto_inicial,
                observacion_apertura=observacion.strip(),
            )
    except IntegrityError:
        raise ErrorCaja("Ya hay una caja abierta.")


def registrar_movimiento(caja, usuario, tipo, monto, motivo):
    motivo = " ".join(motivo.split())

    if caja is None or caja.estado != "ABIERTA":
        raise ErrorCaja("No hay una caja abierta.")

    if tipo not in dict(MovimientoCaja.TIPOS):
        raise ErrorCaja("Elige si es un ingreso o un retiro.")

    if monto is None or monto <= 0:
        raise ErrorCaja("Indica el monto.")

    if not motivo:
        raise ErrorCaja("Escribe el motivo del movimiento.")

    if len(motivo) > 150:
        raise ErrorCaja("El motivo puede tener hasta 150 caracteres.")

    if tipo == "RETIRO" and monto > efectivo_esperado(caja):
        raise ErrorCaja("No hay tanto efectivo en la caja para retirar.")

    return MovimientoCaja.objects.create(
        caja=caja,
        tipo=tipo,
        monto=monto,
        motivo=motivo,
        usuario=usuario,
    )


def totales_por_medio(ventas):
    """
    Total y cantidad de ventas (no anuladas) por medio de pago, en el orden
    de Venta.MEDIOS_PAGO. Incluye todos los medios, aunque estén en cero.
    """
    filas = {
        fila["medio_pago"]: fila
        for fila in ventas.filter(anulada=False)
        .values("medio_pago")
        .annotate(total=Sum("total"), cantidad=Count("id"))
    }

    medios = [
        {
            "codigo": codigo,
            "nombre": nombre,
            "total": (filas.get(codigo) or {}).get("total") or Decimal("0"),
            "cantidad": (filas.get(codigo) or {}).get("cantidad") or 0,
        }
        for codigo, nombre in Venta.MEDIOS_PAGO
    ]

    if "" in filas:
        medios.append({
            "codigo": "",
            "nombre": "Sin registrar",
            "total": filas[""]["total"] or Decimal("0"),
            "cantidad": filas[""]["cantidad"],
        })

    return medios


def ventas_por_vendedor(ventas):
    """
    Lo que vendió cada vendedor (ventas no anuladas), de mayor a menor,
    con el detalle por medio de pago.
    """
    nombres = dict(Venta.MEDIOS_PAGO)
    vendedores = {}

    filas = (
        ventas.filter(anulada=False)
        .values("vendedor__username", "medio_pago")
        .annotate(total=Sum("total"), cantidad=Count("id"))
    )

    for fila in filas:
        vendedor = vendedores.setdefault(fila["vendedor__username"], {
            "nombre": fila["vendedor__username"],
            "total": Decimal("0"),
            "cantidad": 0,
            "medios": [],
        })
        vendedor["total"] += fila["total"] or Decimal("0")
        vendedor["cantidad"] += fila["cantidad"]
        vendedor["medios"].append({
            "nombre": nombres.get(fila["medio_pago"], "Sin registrar"),
            "total": fila["total"] or Decimal("0"),
        })

    resultado = sorted(vendedores.values(), key=lambda v: (-v["total"], v["nombre"]))
    total_general = sum(v["total"] for v in resultado)

    for vendedor in resultado:
        vendedor["medios"].sort(key=lambda m: -m["total"])
        vendedor["porcentaje"] = (
            round(vendedor["total"] * 100 / total_general) if total_general else 0
        )

    return resultado


def suma_movimientos(caja, tipo):
    return caja.movimientos.filter(tipo=tipo).aggregate(
        total=Sum("monto")
    )["total"] or Decimal("0")


def efectivo_esperado(caja):
    """Inicial + ventas en efectivo + ingresos - retiros."""
    ventas_efectivo = caja.ventas.filter(
        anulada=False, medio_pago="EFECTIVO"
    ).aggregate(total=Sum("total"))["total"] or Decimal("0")

    return (
        caja.monto_inicial
        + ventas_efectivo
        + suma_movimientos(caja, "INGRESO")
        - suma_movimientos(caja, "RETIRO")
    )


def resumen_caja(caja):
    """Todo lo que muestra la pantalla de caja, calculado en el momento."""
    medios = totales_por_medio(caja.ventas.all())
    validas = caja.ventas.filter(anulada=False)

    return {
        "medios": medios,
        "total_ventas": sum(m["total"] for m in medios),
        "cantidad_ventas": validas.count(),
        "anuladas": caja.ventas.filter(anulada=True).count(),
        "vendedores": ventas_por_vendedor(caja.ventas.all()),
        "ventas_efectivo": next(m["total"] for m in medios if m["codigo"] == "EFECTIVO"),
        "ingresos": suma_movimientos(caja, "INGRESO"),
        "retiros": suma_movimientos(caja, "RETIRO"),
        "efectivo_esperado": efectivo_esperado(caja),
    }


def leer_conteo(datos):
    """
    Lee del formulario las cantidades de cada billete y moneda
    (campos "d20000", "d500"...). Devuelve ({"20000": 3, ...}, total).
    """
    conteo = {}
    total = Decimal("0")

    for valor in DENOMINACIONES:
        texto = (datos.get(f"d{valor}") or "").strip()

        if not texto:
            continue

        if not texto.isdigit():
            raise ErrorCaja(f"La cantidad de ${valor:,} no es válida.".replace(",", "."))

        cantidad = int(texto)

        if cantidad > 100000:
            raise ErrorCaja(f"La cantidad de ${valor:,} es demasiado grande.".replace(",", "."))

        if cantidad:
            conteo[str(valor)] = cantidad
            total += valor * cantidad

    return conteo, total


def cerrar_caja(caja_id, usuario, conteo, efectivo_contado, efectivo_guardado, observacion=""):
    with transaction.atomic():
        caja = Caja.objects.select_for_update().get(pk=caja_id)

        if caja.estado != "ABIERTA":
            raise ErrorCaja("Esta caja ya fue cerrada.")

        # Opcional: si no se indica, todo el efectivo queda en la caja
        if efectivo_guardado is None:
            efectivo_guardado = Decimal("0")

        if efectivo_guardado < 0:
            raise ErrorCaja("El efectivo guardado no puede ser negativo.")

        if efectivo_guardado > efectivo_contado:
            raise ErrorCaja("No puedes guardar más efectivo del que contaste.")

        resumen = resumen_caja(caja)

        caja.estado = "CERRADA"
        caja.cerrada_por = usuario
        caja.fecha_cierre = timezone.now()
        caja.observacion_cierre = observacion.strip()
        caja.conteo = conteo
        caja.efectivo_contado = efectivo_contado
        caja.efectivo_esperado = resumen["efectivo_esperado"]
        caja.efectivo_guardado = efectivo_guardado
        caja.queda_en_caja = efectivo_contado - efectivo_guardado
        caja.totales_medios = {
            m["codigo"] or "SIN_REGISTRAR": {"total": str(m["total"]), "cantidad": m["cantidad"]}
            for m in resumen["medios"]
        }
        caja.total_ventas = resumen["total_ventas"]
        caja.cantidad_ventas = resumen["cantidad_ventas"]
        caja.save()

        return caja


def medios_guardados(caja):
    """Totales por medio de una caja cerrada, tal como quedaron al cerrar."""
    nombres = dict(Venta.MEDIOS_PAGO)
    nombres["SIN_REGISTRAR"] = "Sin registrar"

    return [
        {
            "codigo": codigo,
            "nombre": nombres.get(codigo, codigo),
            "total": Decimal(datos.get("total", "0")),
            "cantidad": datos.get("cantidad", 0),
        }
        for codigo, datos in caja.totales_medios.items()
    ]


def conteo_detallado(caja):
    """Filas del conteo: billetes y monedas con su cantidad y subtotal."""
    filas = []

    for valor in DENOMINACIONES:
        cantidad = int(caja.conteo.get(str(valor), 0))
        filas.append({
            "valor": valor,
            "tipo": "Billete" if valor in BILLETES else "Moneda",
            "cantidad": cantidad,
            "subtotal": valor * cantidad,
        })

    return filas
