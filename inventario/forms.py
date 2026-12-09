from django import forms
from django.db.models import Q
from .models import Categoria, Producto, MovimientoInventario, Proveedor
from .contacto import numero_whatsapp

class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ["nombre", "padre", "descripcion"]
        labels = {
            "padre": "Sección",
        }
        help_texts = {
            "padre": (
                "Déjalo vacío si esta categoría es una sección (ej: TCG). "
                "Elige una sección si es una subcategoría (ej: Pokémon dentro de TCG)."
            ),
        }
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "padre": forms.Select(attrs={"class": "form-select"}),
            "descripcion": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Solo dos niveles: la sección tiene que ser una categoría sin padre.
        secciones = Categoria.objects.filter(padre__isnull=True)

        if self.instance.pk:
            secciones = secciones.exclude(pk=self.instance.pk)

        self.fields["padre"].queryset = secciones.order_by("nombre")
        self.fields["padre"].empty_label = "— Ninguna (es una sección) —"

    def clean_padre(self):
        padre = self.cleaned_data.get("padre")

        if (
            padre
            and self.instance.pk
            and self.instance.subcategorias.exists()
        ):
            raise forms.ValidationError(
                "Esta categoría tiene subcategorías, así que no puede quedar "
                "dentro de otra sección."
            )

        return padre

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


def limpiar_usuario_red(valor, dominio):
    """
    Deja solo el usuario de Instagram o Facebook.
    "@tienda", "instagram.com/tienda/" o "https://www.instagram.com/tienda"
    quedan como "tienda".
    """
    valor = (valor or "").strip()

    if dominio in valor:
        valor = valor.split(dominio, 1)[1]

    valor = valor.strip("/").lstrip("@").split("?")[0].split("/")[0]

    if " " in valor:
        raise forms.ValidationError("El usuario no puede tener espacios.")

    return valor


def limitar_proveedores(campo, producto):
    """Solo proveedores activos (y el que ya tenía el producto, aunque esté inactivo)."""
    filtro = Q(activo=True)

    if producto.proveedor_id:
        filtro |= Q(pk=producto.proveedor_id)

    campo.queryset = Proveedor.objects.filter(filtro).order_by("nombre")
    campo.required = False


def aplicar_bootstrap(form):
    """Pone las clases de Bootstrap a todos los campos del formulario."""
    for campo in form.fields.values():
        widget = campo.widget

        if isinstance(widget, forms.CheckboxInput):
            widget.attrs["class"] = "form-check-input"
        elif isinstance(widget, forms.Select):
            widget.attrs["class"] = "form-select"
        else:
            widget.attrs["class"] = "form-control"


def preparar_campos_producto(form):
    """Clases de Bootstrap y textos en español para el formulario de producto."""
    aplicar_bootstrap(form)

    form.fields["categoria"].label = "Categoría"
    form.fields["categoria"].empty_label = "— Elige una categoría —"
    form.fields["proveedor"].empty_label = "— Sin proveedor —"
    form.fields["idioma"].choices = [("", "— No aplica —")] + list(Producto.IDIOMAS)
    form.fields["descripcion"].widget.attrs["rows"] = 3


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
            "idioma",
            "edicion",
            "descripcion",
            "sku",
            "codigo_barras",
            "categoria",
            "unidad_venta",
            "precio",
            "descuento_activo",
            "descuento",
            "stock_minimo",
            "proveedor",
            "imagen",
        ]
        labels = {
            "variante": "Variante (color, tamaño, etc.)",
            "idioma": "Idioma (opcional)",
            "edicion": "Edición o set (opcional)",
            "proveedor": "Proveedor habitual (opcional)",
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].queryset = Categoria.objects.ordenadas()
        limitar_proveedores(self.fields["proveedor"], self.instance)
        preparar_campos_producto(self)

    def clean_codigo_barras(self):
        return limpiar_codigo_barras(self.cleaned_data.get("codigo_barras"))
#para nuev form
class ProductoEditarForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = [
            "nombre",
            "variante",
            "idioma",
            "edicion",
            "descripcion",
            "sku",
            "codigo_barras",
            "categoria",
            "unidad_venta",
            "precio",
            "descuento_activo",
            "descuento",
            "stock_minimo",
            "proveedor",
            "imagen",
        ]
        labels = {
            "variante": "Variante (color, tamaño, etc.)",
            "idioma": "Idioma (opcional)",
            "edicion": "Edición o set (opcional)",
            "descripcion": "Descripción (opcional)",
            "proveedor": "Proveedor habitual (opcional)",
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].queryset = Categoria.objects.ordenadas()
        limitar_proveedores(self.fields["proveedor"], self.instance)
        preparar_campos_producto(self)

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

        self.fields["producto"].empty_label = "— Elige un producto —"
        self.fields["producto"].label_from_instance = (
            lambda producto: f"{producto.nombre}"
                             f"{' (' + producto.get_idioma_display() + ')' if producto.idioma else ''}"
                             f" - {producto.sku} "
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
        fields = [
            "nombre",
            "rut",
            "telefono",
            "correo",
            "instagram",
            "facebook",
            "canal_preferido",
            "activo",
        ]
        labels = {
            "telefono": "Teléfono / WhatsApp",
            "instagram": "Instagram (usuario)",
            "facebook": "Facebook (usuario de la página)",
            "canal_preferido": "Canal de contacto preferido",
        }
        help_texts = {
            "telefono": "Ej: 9 1234 5678",
            "instagram": "Ej: @tiendamayorista",
            "facebook": "Ej: tiendamayorista (lo que va después de facebook.com/)",
            "canal_preferido": "Por dónde se le piden las reposiciones.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        aplicar_bootstrap(self)
        self.fields["rut"].label = "RUT"
        self.fields["canal_preferido"].choices = (
            [("", "— Sin definir —")] + list(Proveedor.CANALES)
        )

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

    def clean_instagram(self):
        return limpiar_usuario_red(
            self.cleaned_data.get("instagram"), "instagram.com/"
        )

    def clean_facebook(self):
        return limpiar_usuario_red(
            self.cleaned_data.get("facebook"), "facebook.com/"
        )

    def clean(self):
        cleaned_data = super().clean()
        canal = cleaned_data.get("canal_preferido")

        campo_del_canal = {
            "WHATSAPP": ("telefono", "Para usar WhatsApp ingresa el teléfono."),
            "CORREO": ("correo", "Para usar correo ingresa el correo."),
            "INSTAGRAM": ("instagram", "Para usar Instagram ingresa el usuario."),
            "FACEBOOK": ("facebook", "Para usar Facebook ingresa la página."),
        }

        if canal in campo_del_canal:
            campo, error = campo_del_canal[canal]

            if not cleaned_data.get(campo) and campo not in self.errors:
                self.add_error(campo, error)

        telefono = cleaned_data.get("telefono")

        if canal == "WHATSAPP" and telefono and not numero_whatsapp(telefono):
            self.add_error(
                "telefono",
                "El teléfono no sirve para WhatsApp. Ej: 9 1234 5678"
            )

        return cleaned_data