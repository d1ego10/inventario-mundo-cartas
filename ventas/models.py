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
    # Caja abierta cuando se hizo la venta (vacío en ventas anteriores a la caja)
    caja = models.ForeignKey(
        "Caja",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ventas",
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


class Caja(models.Model):
    """
    Turno de caja: se abre con el efectivo inicial (sencillo), registra las
    ventas y movimientos de efectivo, y se cierra contando billetes y monedas.
    Solo puede haber una caja abierta a la vez.
    """
    ESTADOS = [
        ("ABIERTA", "Abierta"),
        ("CERRADA", "Cerrada"),
    ]

    estado = models.CharField(max_length=10, choices=ESTADOS, default="ABIERTA")

    abierta_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cajas_abiertas",
    )
    fecha_apertura = models.DateTimeField(auto_now_add=True)
    monto_inicial = models.DecimalField(max_digits=12, decimal_places=0)
    observacion_apertura = models.TextField(blank=True)

    cerrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="cajas_cerradas",
    )
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    observacion_cierre = models.TextField(blank=True)

    # Conteo al cerrar: {"20000": 3, "500": 12, ...} (denominación: cantidad)
    conteo = models.JSONField(default=dict, blank=True)
    efectivo_contado = models.DecimalField(max_digits=12, decimal_places=0, null=True, blank=True)
    efectivo_esperado = models.DecimalField(max_digits=12, decimal_places=0, null=True, blank=True)
    efectivo_guardado = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        null=True,
        blank=True,
        help_text="Efectivo que se saca de la caja al cerrar.",
    )
    queda_en_caja = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        null=True,
        blank=True,
        help_text="Efectivo que queda para el siguiente turno.",
    )

    # Fotografía de las ventas al cerrar: {"EFECTIVO": {"total": 135500, "cantidad": 12}, ...}
    totales_medios = models.JSONField(default=dict, blank=True)
    total_ventas = models.DecimalField(max_digits=12, decimal_places=0, null=True, blank=True)
    cantidad_ventas = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["estado"],
                condition=models.Q(estado="ABIERTA"),
                name="una_caja_abierta",
            ),
        ]

    @property
    def diferencia(self):
        """Positivo: sobra plata. Negativo: falta."""
        if self.efectivo_contado is None or self.efectivo_esperado is None:
            return None
        return self.efectivo_contado - self.efectivo_esperado

    def __str__(self):
        return f"Caja #{self.id} ({self.get_estado_display()})"


class MovimientoCaja(models.Model):
    """Efectivo que entra o sale de la caja sin ser una venta."""
    TIPOS = [
        ("INGRESO", "Ingreso"),
        ("RETIRO", "Retiro"),
    ]

    caja = models.ForeignKey(Caja, on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=10, choices=TIPOS)
    monto = models.DecimalField(max_digits=12, decimal_places=0)
    motivo = models.CharField(max_length=150)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_tipo_display()} {self.monto} ({self.motivo})"
