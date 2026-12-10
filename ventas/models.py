from django.db import models
from django.conf import settings
from inventario.models import Producto

# Create your models here.

class Venta(models.Model):
    MEDIOS_PAGO = [
        ("EFECTIVO", "Efectivo"),
        ("DEBITO", "Débito"),
        ("CREDITO", "Crédito"),
        ("TRANSFERENCIA", "Transferencia"),
        ("CAJA_VECINA", "Caja Vecina"),
        ("CHEQUE", "Cheque"),
    ]

    vendedor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT
    )
    fecha = models.DateTimeField(auto_now_add=True)
    total = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        default=0
    )
    anulada = models.BooleanField(default=False)
    motivo_anulacion = models.TextField(blank=True)
    anulada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ventas_anuladas"
    )
    fecha_anulacion = models.DateTimeField(null=True, blank=True)
    medio_pago = models.CharField(
        max_length=20,
        choices=MEDIOS_PAGO,
        blank=True,
    )
    monto_recibido = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        null=True,
        blank=True,
        help_text="Solo para pagos en efectivo.",
    )

    @property
    def vuelto(self):
        if self.medio_pago != "EFECTIVO" or self.monto_recibido is None:
            return None
        return self.monto_recibido - self.total

    def __str__(self):
        return f"Venta #{self.id}"


class DetalleVenta(models.Model):
    venta = models.ForeignKey(
        Venta,
        on_delete=models.CASCADE,
        related_name="detalles"
    )
    producto = models.ForeignKey(
        Producto,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )
    descripcion = models.CharField(
        max_length=100,
        blank=True,
        help_text="Qué se vendió, solo en ventas rápidas.",
    )
    cantidad = models.PositiveIntegerField()
    precio_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=0
    )
    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=0
    )
    precio_original = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        null=True,
        blank=True
    )

    descuento_aplicado = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    @property
    def es_rapida(self):
        return self.producto_id is None

    @property
    def nombre(self):
        return self.producto.nombre if self.producto_id else self.descripcion

    def __str__(self):
        return f"{self.nombre} - {self.cantidad}"


class SolicitudAnulacion(models.Model):
    """
    Un vendedor pide anular una venta y un administrador la aprueba o rechaza.
    Nunca se borra: queda como registro de lo que pasó.
    """
    ESTADOS = [
        ("PENDIENTE", "Pendiente"),
        ("APROBADA", "Aprobada"),
        ("RECHAZADA", "Rechazada"),
    ]

    venta = models.ForeignKey(
        Venta,
        on_delete=models.PROTECT,
        related_name="solicitudes_anulacion"
    )
    solicitada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="anulaciones_solicitadas"
    )
    fecha_solicitud = models.DateTimeField(auto_now_add=True)
    motivo = models.TextField()
    estado = models.CharField(
        max_length=10,
        choices=ESTADOS,
        default="PENDIENTE"
    )
    revisada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="anulaciones_revisadas"
    )
    fecha_revision = models.DateTimeField(null=True, blank=True)
    comentario_revision = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["venta"],
                condition=models.Q(estado="PENDIENTE"),
                name="una_solicitud_pendiente_por_venta",
            ),
        ]

    def __str__(self):
        return f"Solicitud de anulación venta #{self.venta_id} ({self.estado})"


class IntentoAprobacionFallido(models.Model):
    """Contraseña de administrador incorrecta al intentar aprobar una anulación en el momento."""
    vendedor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="intentos_aprobacion_fallidos"
    )
    venta = models.ForeignKey(
        Venta,
        on_delete=models.PROTECT,
        related_name="intentos_aprobacion_fallidos"
    )
    usuario_ingresado = models.CharField(max_length=150, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Intento fallido de {self.vendedor} en venta #{self.venta_id}"
