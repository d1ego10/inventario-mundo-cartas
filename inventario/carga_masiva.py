"""
Carga masiva de productos desde un Excel.

1. Se descarga una plantilla (vacía o con los productos actuales).
2. Se llena y se sube: cada fila se valida con los mismos formularios
   que usa la pantalla de crear/editar producto.
3. Se muestra una vista previa y solo se guarda cuando el admin confirma.

Si el SKU ya existe, la fila actualiza ese producto (las celdas vacías
mantienen el valor que tenía). El stock de productos existentes no se
toca aquí: para eso está "Registrar mercadería".
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .forms import ProductoForm, ProductoEditarForm
from .models import Categoria, Producto, MovimientoInventario, Proveedor

MAX_FILAS = 2000
MAX_BYTES = 5 * 1024 * 1024
MOTIVO_STOCK_INICIAL = "Carga masiva: stock inicial"

# (clave, título en el Excel, ancho, obligatoria)
COLUMNAS = [
    ("sku", "SKU*", 16, True),
    ("codigo_barras", "Código de barras", 18, False),
    ("nombre", "Nombre*", 40, True),
    ("categoria", "Categoría*", 28, True),
    ("idioma", "Idioma", 11, False),
    ("edicion", "Edición", 22, False),
    ("variante", "Variante", 18, False),
    ("descripcion", "Descripción", 30, False),
    ("unidad_venta", "Unidad de venta", 15, False),
    ("precio", "Precio*", 12, True),
    ("descuento", "Descuento (%)", 13, False),
    ("stock_inicial", "Stock inicial", 12, False),
    ("stock_minimo", "Stock mínimo", 12, False),
    ("proveedor", "Proveedor", 24, False),
]

TITULOS = {clave: titulo.rstrip("*") for clave, titulo, _, _ in COLUMNAS}

RELLENO_ENCABEZADO = PatternFill("solid", fgColor="212529")
RELLENO_OBLIGATORIA = PatternFill("solid", fgColor="0D6EFD")
FUENTE_BLANCA = Font(bold=True, color="FFFFFF")


class ErrorArchivo(Exception):
    """El archivo completo no se puede leer (no es una fila puntual)."""


def normalizar(texto):
    """Minúsculas, sin tildes, sin asteriscos ni espacios de más."""
    texto = unicodedata.normalize("NFD", str(texto or ""))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return " ".join(texto.replace("*", "").lower().split())


# ---------------------------------------------------------------- plantilla

def valores_de_producto(producto):
    return {
        "sku": producto.sku,
        "codigo_barras": producto.codigo_barras or "",
        "nombre": producto.nombre,
        "categoria": producto.categoria.ruta,
        "idioma": producto.get_idioma_display() if producto.idioma else "",
        "edicion": producto.edicion,
        "variante": producto.variante,
        "descripcion": producto.descripcion,
        "unidad_venta": producto.unidad_venta,
        "precio": int(producto.precio),
        "descuento": producto.descuento if producto.descuento_activo else 0,
        "stock_inicial": None,
        "stock_minimo": producto.stock_minimo,
        "proveedor": producto.proveedor.nombre if producto.proveedor else "",
    }


def escribir_listas(hoja):
    categorias = [c.ruta for c in Categoria.objects.ordenadas().select_related("padre")]
    idiomas = [nombre for _, nombre in Producto.IDIOMAS]
    proveedores = list(
        Proveedor.objects.filter(activo=True)
        .order_by("nombre")
        .values_list("nombre", flat=True)
    )

    for columna, (titulo, valores) in enumerate(
        (("Categorías", categorias), ("Idiomas", idiomas), ("Proveedores", proveedores)),
        start=1,
    ):
        celda = hoja.cell(row=1, column=columna, value=titulo)
        celda.font = FUENTE_BLANCA
        celda.fill = RELLENO_ENCABEZADO
        hoja.column_dimensions[celda.column_letter].width = 32

        for fila, valor in enumerate(valores, start=2):
            hoja.cell(row=fila, column=columna, value=valor)

    return len(categorias), len(idiomas), len(proveedores)


def agregar_lista(hoja, clave, columna_listas, cantidad, ultima_fila):
    """Menú desplegable en la columna de esa clave, con valores de la hoja Listas."""
    if not cantidad:
        return

    letra = hoja.cell(row=1, column=indice_columna(clave)).column_letter
    validacion = DataValidation(
        type="list",
        formula1=f"=Listas!${columna_listas}$2:${columna_listas}${cantidad + 1}",
        allow_blank=True,
        showErrorMessage=True,
        errorTitle="Valor no válido",
        error="Elige un valor de la lista (hoja Listas).",
    )
    hoja.add_data_validation(validacion)
    validacion.add(f"{letra}2:{letra}{ultima_fila}")


def indice_columna(clave):
    return [c for c, _, _, _ in COLUMNAS].index(clave) + 1


def escribir_instrucciones(hoja):
    hoja.column_dimensions["A"].width = 22
    hoja.column_dimensions["B"].width = 90

    hoja["A1"] = "Carga masiva de productos"
    hoja["A1"].font = Font(bold=True, size=14)

    lineas = [
        ("Cómo se usa", "Llena la hoja Productos (una fila por producto) y súbela en Productos › Carga masiva."),
        ("", "Antes de guardar verás una vista previa con lo que se crea, lo que se actualiza y los errores."),
        ("Obligatorias", "Las columnas con * (en azul): SKU, Nombre, Categoría y Precio."),
        ("SKU", "Si el SKU ya existe, la fila actualiza ese producto. Las celdas vacías mantienen lo que tenía."),
        ("Categoría", "Elige de la lista. Debe existir en el sistema (ej: TCG › Pokémon). Créala antes si falta."),
        ("Idioma", "Español, Inglés, Japonés u Otro. Vacío si no aplica."),
        ("Precio", "En pesos, sin decimales. Sirve 27000, 27.000 o $27.000."),
        ("Descuento (%)", "Número de 0 a 100. Si es mayor que 0, el descuento queda activo."),
        ("Stock inicial", "Solo para productos nuevos: entra como movimiento \"Carga masiva: stock inicial\"."),
        ("", "En productos que ya existen se ignora: usa Registrar mercadería para sumar o restar stock."),
        ("Proveedor", "Opcional. Nombre o RUT de un proveedor activo (ver hoja Listas)."),
        ("Código de barras", "Opcional. Puedes escanearlo directo en la celda con la pistola."),
        ("Límite", f"Hasta {MAX_FILAS} productos por archivo."),
    ]

    fila = 3
    for etiqueta, texto in lineas:
        hoja.cell(row=fila, column=1, value=etiqueta).font = Font(bold=True)
        hoja.cell(row=fila, column=2, value=texto).alignment = Alignment(wrap_text=True)
        fila += 1

    fila += 1
    hoja.cell(row=fila, column=1, value="Ejemplo de fila").font = Font(bold=True, size=12)
    fila += 1

    ejemplo = {
        "sku": "POK-SV08-ES",
        "codigo_barras": "7800000000017",
        "nombre": "Sobre Chispas Fulgurantes",
        "categoria": "TCG › Pokémon",
        "idioma": "Español",
        "edicion": "Escarlata y Púrpura",
        "variante": "",
        "descripcion": "",
        "unidad_venta": "unidad",
        "precio": "5.990",
        "descuento": "0",
        "stock_inicial": "36",
        "stock_minimo": "10",
        "proveedor": "",
    }

    for clave, titulo, _, _ in COLUMNAS:
        hoja.cell(row=fila, column=1, value=titulo).font = Font(color="6C757D")
        hoja.cell(row=fila, column=2, value=ejemplo[clave])
        fila += 1


def generar_plantilla(con_productos=False):
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Productos"

    for indice, (_, titulo, ancho, obligatoria) in enumerate(COLUMNAS, start=1):
        celda = hoja.cell(row=1, column=indice, value=titulo)
        celda.font = FUENTE_BLANCA
        celda.fill = RELLENO_OBLIGATORIA if obligatoria else RELLENO_ENCABEZADO
        celda.alignment = Alignment(horizontal="center", vertical="center")
        hoja.column_dimensions[celda.column_letter].width = ancho

    hoja.freeze_panes = "A2"

    productos = []
    if con_productos:
        productos = (
            Producto.objects.filter(activo=True)
            .select_related("categoria__padre", "proveedor")
            .order_by("categoria__padre__nombre", "categoria__nombre", "nombre")
        )

    for producto in productos:
        valores = valores_de_producto(producto)
        hoja.append([valores[clave] for clave, _, _, _ in COLUMNAS])

    ultima_fila = max(hoja.max_row, 1) + MAX_FILAS

    # SKU y código de barras como texto: así Excel no les quita los ceros
    for clave in ("sku", "codigo_barras"):
        columna = indice_columna(clave)
        for fila in range(2, ultima_fila + 1):
            hoja.cell(row=fila, column=columna).number_format = "@"

    for clave in ("precio",):
        columna = indice_columna(clave)
        for fila in range(2, hoja.max_row + 1):
            hoja.cell(row=fila, column=columna).number_format = '"$"#,##0'

    instrucciones = libro.create_sheet("Instrucciones")
    escribir_instrucciones(instrucciones)

    listas = libro.create_sheet("Listas")
    n_categorias, n_idiomas, n_proveedores = escribir_listas(listas)

    agregar_lista(hoja, "categoria", "A", n_categorias, ultima_fila)
    agregar_lista(hoja, "idioma", "B", n_idiomas, ultima_fila)
    agregar_lista(hoja, "proveedor", "C", n_proveedores, ultima_fila)

    archivo = BytesIO()
    libro.save(archivo)
    return archivo.getvalue()


# ------------------------------------------------------------------ lectura

def texto_celda(valor):
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "1" if valor else "0"
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def leer_archivo(archivo):
    """Devuelve [{"numero": fila del Excel, "datos": {clave: texto}}]."""
    if not archivo.name.lower().endswith(".xlsx"):
        raise ErrorArchivo("El archivo tiene que ser un Excel .xlsx (usa la plantilla).")

    if archivo.size > MAX_BYTES:
        raise ErrorArchivo("El archivo pesa más de 5 MB.")

    try:
        libro = load_workbook(archivo, read_only=True, data_only=True)
    except Exception:
        raise ErrorArchivo("No se pudo abrir el archivo. ¿Es un Excel .xlsx válido?")

    try:
        hoja = libro["Productos"] if "Productos" in libro.sheetnames else libro.active
        filas = hoja.iter_rows(values_only=True)

        claves_por_titulo = {normalizar(titulo): clave for clave, titulo, _, _ in COLUMNAS}
        mapa = None
        numero = 0

        # El encabezado tiene que estar en alguna de las primeras 5 filas
        for numero, fila in enumerate(filas, start=1):
            encontrados = {
                indice: claves_por_titulo[normalizar(valor)]
                for indice, valor in enumerate(fila)
                if normalizar(valor) in claves_por_titulo
            }
            if "sku" in encontrados.values() and "nombre" in encontrados.values():
                mapa = encontrados
                break
            if numero >= 5:
                break

        if mapa is None:
            raise ErrorArchivo(
                "No se encontró el encabezado (SKU, Nombre, Categoría, Precio...). "
                "Usa la plantilla sin cambiar los títulos."
            )

        faltantes = [
            TITULOS[clave]
            for clave, _, _, obligatoria in COLUMNAS
            if obligatoria and clave not in mapa.values()
        ]
        if faltantes:
            raise ErrorArchivo("Faltan columnas obligatorias: " + ", ".join(faltantes) + ".")

        resultado = []
        for numero, fila in enumerate(filas, start=numero + 1):
            datos = {clave: "" for clave, _, _, _ in COLUMNAS}

            for indice, clave in mapa.items():
                if indice < len(fila):
                    datos[clave] = texto_celda(fila[indice])

            if not any(datos.values()):
                continue

            if len(resultado) >= MAX_FILAS:
                raise ErrorArchivo(f"El archivo tiene más de {MAX_FILAS} productos. Divídelo en varios.")

            resultado.append({"numero": numero, "datos": datos})
    finally:
        libro.close()

    if not resultado:
        raise ErrorArchivo("El archivo no tiene productos (la hoja Productos está vacía).")

    return resultado


# --------------------------------------------------------------- validación

def leer_entero(texto, titulo, errores, minimo=0, maximo=None):
    """Acepta 27000, 27.000, $27.000 o 27000.0. Devuelve None si está vacío."""
    limpio = texto.replace("$", "").replace(" ", "")

    if not limpio:
        return None

    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", limpio):
        limpio = limpio.replace(".", "").replace(",", "")

    try:
        numero = Decimal(limpio.replace(",", "."))
    except InvalidOperation:
        errores.append(f"{titulo}: \"{texto}\" no es un número.")
        return None

    if numero != numero.to_integral_value():
        errores.append(f"{titulo}: \"{texto}\" no puede llevar decimales.")
        return None

    numero = int(numero)

    if numero < minimo or (maximo is not None and numero > maximo):
        rango = f"entre {minimo} y {maximo}" if maximo is not None else f"{minimo} o más"
        errores.append(f"{titulo}: tiene que ser {rango}.")
        return None

    return numero


class Catalogos:
    """Categorías, proveedores, idiomas y productos ya cargados, para no consultar fila por fila."""

    def __init__(self):
        self.categorias = {}
        for categoria in Categoria.objects.select_related("padre"):
            self.categorias[normalizar(categoria.nombre)] = categoria
            self.categorias[normalizar(categoria.ruta)] = categoria
            # También "TCG > Pokémon" o "TCG / Pokémon"
            if categoria.padre_id:
                for separador in (">", "/"):
                    self.categorias[normalizar(f"{categoria.padre.nombre} {separador} {categoria.nombre}")] = categoria

        self.proveedores = {}
        repetidos = set()
        for proveedor in Proveedor.objects.filter(activo=True):
            nombre = normalizar(proveedor.nombre)
            if nombre in self.proveedores:
                repetidos.add(nombre)
            self.proveedores[nombre] = proveedor
            self.proveedores[normalizar(proveedor.rut).replace(".", "")] = proveedor
        self.proveedores_repetidos = repetidos

        self.idiomas = {}
        for codigo, nombre in Producto.IDIOMAS:
            self.idiomas[normalizar(codigo)] = codigo
            self.idiomas[normalizar(nombre)] = codigo

        self.productos = {
            p.sku: p for p in Producto.objects.select_related("categoria", "proveedor")
        }


def datos_actuales(producto):
    """Lo que el producto ya tiene, en el formato que espera el formulario."""
    return {
        "nombre": producto.nombre,
        "variante": producto.variante,
        "idioma": producto.idioma,
        "edicion": producto.edicion,
        "descripcion": producto.descripcion,
        "sku": producto.sku,
        "codigo_barras": producto.codigo_barras or "",
        "categoria": str(producto.categoria_id),
        "unidad_venta": producto.unidad_venta,
        "precio": str(producto.precio),
        "descuento_activo": "on" if producto.descuento_activo else "",
        "descuento": str(producto.descuento),
        "stock_minimo": str(producto.stock_minimo),
        "proveedor": str(producto.proveedor_id or ""),
    }


def validar_fila(fila, catalogos):
    datos = fila["datos"]
    errores = []
    avisos = []

    producto = catalogos.productos.get(datos["sku"]) if datos["sku"] else None
    nuevo = producto is None

    if nuevo:
        for clave, _, _, obligatoria in COLUMNAS:
            if obligatoria and not datos[clave]:
                errores.append(f"{TITULOS[clave]}: es obligatorio.")

    # Valores de la fila ya convertidos; None = la celda venía vacía
    valores = {}

    for clave in ("nombre", "variante", "edicion", "descripcion", "codigo_barras", "unidad_venta"):
        valores[clave] = datos[clave] or None

    valores["sku"] = datos["sku"] or None

    if datos["categoria"]:
        categoria = catalogos.categorias.get(normalizar(datos["categoria"]))
        if categoria:
            valores["categoria"] = str(categoria.pk)
        else:
            errores.append(f"Categoría: no existe \"{datos['categoria']}\". Créala antes o elígela de la lista.")

    if datos["idioma"]:
        codigo = catalogos.idiomas.get(normalizar(datos["idioma"]))
        if codigo:
            valores["idioma"] = codigo
        else:
            errores.append(f"Idioma: \"{datos['idioma']}\" no es válido (Español, Inglés, Japonés u Otro).")

    if datos["proveedor"]:
        clave = normalizar(datos["proveedor"])
        proveedor = catalogos.proveedores.get(clave) or catalogos.proveedores.get(clave.replace(".", ""))
        if clave in catalogos.proveedores_repetidos:
            errores.append(f"Proveedor: hay varios llamados \"{datos['proveedor']}\". Usa el RUT.")
        elif proveedor:
            valores["proveedor"] = str(proveedor.pk)
        else:
            errores.append(f"Proveedor: no hay un proveedor activo \"{datos['proveedor']}\".")

    precio = leer_entero(datos["precio"], "Precio", errores)
    if precio is not None:
        valores["precio"] = str(precio)

    descuento = leer_entero(datos["descuento"], "Descuento (%)", errores, maximo=100)
    if descuento is not None:
        valores["descuento"] = str(descuento)
        valores["descuento_activo"] = "on" if descuento > 0 else ""

    stock_minimo = leer_entero(datos["stock_minimo"], "Stock mínimo", errores)
    if stock_minimo is not None:
        valores["stock_minimo"] = str(stock_minimo)

    stock_inicial = leer_entero(datos["stock_inicial"], "Stock inicial", errores)

    if nuevo:
        data = {
            "unidad_venta": "unidad",
            "descuento": "0",
            "descuento_activo": "",
            "stock_minimo": "0",
            "idioma": "",
            "proveedor": "",
        }
        data.update({k: v for k, v in valores.items() if v is not None})
        data["stock_inicial"] = str(stock_inicial or 0)
        form = ProductoForm(data)
    else:
        data = datos_actuales(producto)
        data.update({k: v for k, v in valores.items() if v is not None})
        form = ProductoEditarForm(data, instance=producto)

        if stock_inicial:
            avisos.append(
                "Ya existe: el stock inicial se ignora (usa Registrar mercadería para cambiar el stock)."
            )
        if not producto.activo:
            avisos.append("El producto está desactivado; se actualiza pero sigue desactivado.")

    # Si ya hay errores de conversión, el formulario solo agregaría ruido
    if not errores and not form.is_valid():
        for campo, mensajes in form.errors.items():
            titulo = TITULOS.get(campo) or (form.fields[campo].label if campo in form.fields else "")
            for mensaje in mensajes:
                errores.append(f"{titulo}: {mensaje}" if titulo else mensaje)

    if errores:
        accion = "error"
    elif nuevo:
        accion = "crear"
    elif form.changed_data:
        accion = "actualizar"
    else:
        accion = "sin_cambios"

    if accion == "actualizar":
        cambios = [TITULOS.get(c, c) for c in form.changed_data]
        avisos.insert(0, "Cambia: " + ", ".join(cambios) + ".")

    categoria = catalogos.categorias.get(normalizar(datos["categoria"])) if datos["categoria"] else None

    return {
        "numero": fila["numero"],
        "accion": accion,
        "sku": datos["sku"],
        "nombre": datos["nombre"] or (producto.nombre if producto else ""),
        "categoria": categoria.ruta if categoria else (producto.categoria.ruta if producto and not datos["categoria"] else datos["categoria"]),
        "precio": precio if precio is not None else (producto.precio if producto else None),
        "stock_inicial": (stock_inicial or 0) if nuevo else None,
        "errores": errores,
        "avisos": avisos,
        "form": form,
    }


def marcar_repetidos(filas, resultados):
    """El mismo SKU o código de barras en dos filas del archivo es un error."""
    for clave, titulo in (("sku", "SKU"), ("codigo_barras", "Código de barras")):
        vistos = {}
        for fila in filas:
            valor = fila["datos"][clave]
            if valor:
                vistos.setdefault(valor, []).append(fila["numero"])

        for fila, resultado in zip(filas, resultados):
            numeros = vistos.get(fila["datos"][clave], [])
            if len(numeros) > 1:
                otras = ", ".join(str(n) for n in numeros if n != fila["numero"])
                resultado["errores"].append(f"{titulo}: se repite en la fila {otras} del archivo.")
                resultado["accion"] = "error"


def validar_filas(filas):
    catalogos = Catalogos()
    resultados = [validar_fila(fila, catalogos) for fila in filas]
    marcar_repetidos(filas, resultados)

    resumen = {"crear": 0, "actualizar": 0, "sin_cambios": 0, "error": 0}
    for resultado in resultados:
        resumen[resultado["accion"]] += 1

    return resultados, resumen


# ---------------------------------------------------------------- guardado

def aplicar_carga(resultados, usuario):
    """Guarda las filas válidas (todo o nada). Las filas con error se saltan."""
    creados = actualizados = 0

    with transaction.atomic():
        for resultado in resultados:
            form = resultado["form"]

            if resultado["accion"] == "crear":
                producto = form.save(commit=False)
                stock = form.cleaned_data["stock_inicial"]
                producto.stock_actual = stock
                producto.save()

                if stock > 0:
                    MovimientoInventario.objects.create(
                        producto=producto,
                        tipo="ENTRADA",
                        cantidad=stock,
                        motivo=MOTIVO_STOCK_INICIAL,
                        stock_resultante=stock,
                        usuario=usuario,
                    )
                creados += 1

            elif resultado["accion"] == "actualizar":
                form.save()
                actualizados += 1

    return creados, actualizados
