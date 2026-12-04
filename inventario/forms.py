from django import forms
from .models import Categoria
from .models import Producto
from .models import MovimientoInventario, Producto
from .models import Proveedor

class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ["nombre", "descripcion"]
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "descripcion": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3
            }),
        }

class ProductoForm(forms.ModelForm):
    stock_inicial = forms.IntegerField(
        min_value=0,
        initial=0,
        label="Stock inicial"
    )

    class Meta:
        model = Producto
        fields = [
            "nombre",
            "variante",
            "sku",
            "categoria",
            "unidad_venta",
            "precio",
            "descuento_activo",
            "descuento",
            "stock_minimo",
            "imagen",
        ]
        labels = {
            "variante": "Variante o edición",
            "sku": "Código SKU",
            "unidad_venta": "Unidad de venta",
            "stock_minimo": "Stock mínimo",
            "imagen": "Imagen (opcional)",
            "descuento_activo": "Activar descuento",
            "descuento": "Descuento (%)",
        }
        widgets = {
            "descuento": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 0,
                "max": 100,
                "step": 1,
            }),
        }
#para nuev form
class ProductoEditarForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = [
            "nombre",
            "variante",
            "sku",
            "categoria",
            "unidad_venta",
            "precio",
            "descuento_activo",
            "descuento",
            "stock_minimo",
            "imagen",
        ]
        labels = {
            "descuento_activo": "Activar descuento",
            "descuento": "Descuento (%)",
        }
        widgets = {
            "descuento": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 0,
                "max": 100,
                "step": 1,
            }),
        }


class MovimientoForm(forms.ModelForm):
    class Meta:
        model = MovimientoInventario
        fields = ["producto", "tipo", "proveedor", "cantidad", "motivo"]

        labels = {
            "producto": "Producto",
            "tipo": "Movimiento",
            "proveedor": "Proveedor (solo entradas)",
            "cantidad": "Cantidad de unidades",
            "motivo": "Motivo / referencia",
        }

        widgets = {
            "producto": forms.Select(attrs={"class": "form-select"}),
            "tipo": forms.Select(attrs={"class": "form-select"}),
            "proveedor": forms.Select(attrs={"class": "form-select"}),
            "cantidad": forms.NumberInput(attrs={"class": "form-control"}),
            "motivo": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["producto"].queryset = Producto.objects.filter(
            activo=True
        ).order_by("nombre")

        self.fields["producto"].label_from_instance = (
            lambda producto: f"{producto.nombre} - {producto.sku} "
                             f"(Stock: {producto.stock_actual})"
        )

        self.fields["proveedor"].queryset = Proveedor.objects.filter(
            activo=True
        ).order_by("nombre")
        self.fields["proveedor"].required = False

    def clean(self):
        cleaned_data = super().clean()
        tipo = cleaned_data.get("tipo")
        proveedor = cleaned_data.get("proveedor")

        if tipo == "SALIDA" and proveedor:
            self.add_error(
                "proveedor",
                "Las salidas no llevan proveedor."
            )

        return cleaned_data

class ProveedorForm(forms.ModelForm):
    class Meta:
        model = Proveedor
        fields = ["nombre", "rut", "telefono", "correo", "activo"]

    def clean_nombre(self):
        nombre = self.cleaned_data["nombre"].strip()
        if not nombre:
            raise forms.ValidationError("El nombre no puede estar vacío.")
        return nombre

    def clean_rut(self):
        rut = self.cleaned_data["rut"].strip().upper()
        if "-" not in rut:
            raise forms.ValidationError("Ingresa el RUT con guion, ej: 12345678-9")
        return rut