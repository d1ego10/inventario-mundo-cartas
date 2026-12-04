from django import forms
from .models import Categoria, Producto, MovimientoInventario, Proveedor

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

def limpiar_codigo_barras(codigo):
    """Quita espacios y deja vacío como None (así no choca con unique)."""
    codigo = (codigo or "").strip()

    if not codigo:
        return None

    if " " in codigo:
        raise forms.ValidationError(
            "El código de barras no puede tener espacios."
        )

    return codigo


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
            "descripcion",
            "sku",
            "codigo_barras",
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
            "descripcion": "Descripción (opcional)",
            "sku": "Código SKU",
            "codigo_barras": "Código de barras (opcional)",
            "unidad_venta": "Unidad de venta",
            "stock_minimo": "Stock mínimo",
            "imagen": "Imagen (opcional)",
            "descuento_activo": "Activar descuento",
            "descuento": "Descuento (%)",
        }
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "codigo_barras": forms.TextInput(attrs={
                "placeholder": "Escanea o escribe el código",
                "autocomplete": "off",
            }),
            "descuento": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 0,
                "max": 100,
                "step": 1,
            }),
        }

        error_messages = {
            "codigo_barras": {
                "unique": "Ya hay otro producto con este código de barras.",
            },
        }

    def clean_codigo_barras(self):
        return limpiar_codigo_barras(self.cleaned_data.get("codigo_barras"))
#para nuev form
class ProductoEditarForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = [
            "nombre",
            "variante",
            "descripcion",
            "sku",
            "codigo_barras",
            "categoria",
            "unidad_venta",
            "precio",
            "descuento_activo",
            "descuento",
            "stock_minimo",
            "imagen",
        ]
        labels = {
            "descripcion": "Descripción (opcional)",
            "codigo_barras": "Código de barras (opcional)",
            "descuento_activo": "Activar descuento",
            "descuento": "Descuento (%)",
        }
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "codigo_barras": forms.TextInput(attrs={
                "placeholder": "Escanea o escribe el código",
                "autocomplete": "off",
            }),
            "descuento": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 0,
                "max": 100,
                "step": 1,
            }),
        }

        error_messages = {
            "codigo_barras": {
                "unique": "Ya hay otro producto con este código de barras.",
            },
        }

    def clean_codigo_barras(self):
        return limpiar_codigo_barras(self.cleaned_data.get("codigo_barras"))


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