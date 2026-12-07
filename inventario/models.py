from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db.models.functions import Coalesce

from decimal import Decimal, ROUND_HALF_UP
# Create your models here.
class CategoriaQuerySet(models.QuerySet):
    def ordenadas(self):
        """Cada sección seguida de sus subcategorías, en orden alfabético."""
        return (
            self.select_related("padre")
            .annotate(nombre_seccion=Coalesce("padre__nombre", "nombre"))
            .order_by(
                "nombre_seccion",
                models.F("padre").asc(nulls_first=True),
                "nombre",
            )
        )


class Categoria(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField(blank=True)
    padre = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="subcategorias",
        verbose_name="sección"
    )

    objects = CategoriaQuerySet.as_manager()

    @property
    def es_seccion(self):
        return self.padre_id is None

    @property
    def seccion(self):
        """La sección a la que pertenece (ella misma si es una sección)."""
        return self.padre if self.padre_id else self

    @property
    def ruta(self):
        if self.padre_id:
            return f"{self.padre.nombre} › {self.nombre}"
        return self.nombre

    def __str__(self):
        return self.ruta


class Producto(models.Model):
    IDIOMAS = [
        ("ES", "Español"),
        ("EN", "Inglés"),
        ("JA", "Japonés"),
        ("OTRO", "Otro"),
    ]

    nombre = models.CharField(max_length=150)
    variante = models.CharField(max_length=100, blank=True)
    idioma = models.CharField(max_length=10, choices=IDIOMAS, blank=True)
    edicion = models.CharField(max_length=100, blank=True)
    descripcion = models.TextField(blank=True)
    sku = models.CharField(max_length=50, unique=True)
    codigo_barras = models.CharField(
        max_length=50,
        unique=True,
        null=True,
        blank=True
    )
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.PROTECT
    )
    unidad_venta = models.CharField(max_length=30, default="unidad")
    precio = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        validators=[MinValueValidator(0)]
    )
    descuento = models.PositiveIntegerField(
        default=0,
        validators=[MaxValueValidator(100)]
    )
    descuento_activo = models.BooleanField(default=False)
    
    stock_actual = models.PositiveIntegerField(default=0)
    stock_minimo = models.PositiveIntegerField(default=0)
    imagen = models.ImageField(upload_to="productos/", blank=True)
    activo = models.BooleanField(default=True)
    proveedor = models.ForeignKey(
        "Proveedor",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="productos"
    )
    @property
    def precio_final(self):
        if not self.descuento_activo:
            return self.precio

        rebaja = self.precio * self.descuento / 100

        return (self.precio - rebaja).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP
        )

    def __str__(self):
        return f"{self.nombre} - {self.sku}"


class MovimientoInventario(models.Model):
    TIPOS = [
        ("ENTRADA", "Entrada"),
        ("SALIDA", "Salida"),
    ]

    producto = models.ForeignKey(
        Producto,
        on_delete=models.PROTECT,
        related_name="movimientos"
    )
    tipo = models.CharField(max_length=10, choices=TIPOS)
    cantidad = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )
    motivo = models.CharField(max_length=200)
    proveedor = models.ForeignKey(
        "Proveedor",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movimientos"
    )
    stock_resultante = models.PositiveIntegerField()
    venta = models.ForeignKey(
        "ventas.Venta",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos"
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT
    )
    fecha = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.tipo} - {self.producto.nombre}"
    
    
class Proveedor(models.Model):
    CANALES = [
        ("WHATSAPP", "WhatsApp"),
        ("CORREO", "Correo"),
        ("INSTAGRAM", "Instagram"),
        ("FACEBOOK", "Facebook"),
    ]

    nombre = models.CharField(max_length=100)
    rut = models.CharField(max_length=12, unique=True)
    telefono = models.CharField(max_length=20, blank=True)
    correo = models.EmailField(blank=True)
    instagram = models.CharField(max_length=60, blank=True)
    facebook = models.CharField(max_length=100, blank=True)
    canal_preferido = models.CharField(
        max_length=20,
        choices=CANALES,
        blank=True
    )
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre
