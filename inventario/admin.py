from django.contrib import admin

from .models import Proveedor

# Register your models here.


@admin.register(Proveedor)
class ProveedorAdmin(admin.ModelAdmin):
    list_display = ("nombre", "rut", "telefono", "correo", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre", "rut")
