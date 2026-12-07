"""
Catálogo en Excel para enviar a clientes: solo datos comerciales
(nada de proveedores, stock mínimo, costos ni valor del inventario).
"""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.hyperlink import Hyperlink

from .exportar import FORMATO_PESOS, nombre_hoja

# Datos de la tienda que aparecen en la portada del catálogo.
# Revísalos con Claudio y cámbialos aquí si algo no corresponde.
DATOS_TIENDA = [
    ("Dirección", "General Lagos #476, Arica"),
    ("Horario", "Lunes a viernes 12:30 a 22:00 · Domingos 16:00 a 22:00"),
    ("Web", "mundocartas.cl"),
    ("Instagram", "@mundo_cartas"),
]

COLOR_MARCA = "212529"
RELLENO_ENCABEZADO = PatternFill("solid", fgColor=COLOR_MARCA)
RELLENO_SUBCATEGORIA = PatternFill("solid", fgColor="E9ECEF")
RELLENO_OFERTA = PatternFill("solid", fgColor="D1E7DD")
FUENTE_BLANCA = Font(bold=True, color="FFFFFF")

LINEA = Side(style="thin", color="ADB5BD")
BORDE = Border(left=LINEA, right=LINEA, top=LINEA, bottom=LINEA)

# Columnas cortas que se ven mejor centradas
CENTRADAS = {"Idioma", "Precio", "Antes", "Oferta", "Disponibilidad", "Stock"}


def disponibilidad(fila):
    if fila["estado"] == "Stock bajo":
        return "Últimas unidades"
    return "Disponible"


def columnas_catalogo(con_stock):
    """(título, ancho, función que da el valor, formato)"""
    columnas = [
        ("Código", 14, lambda f: f["sku"], "@"),
        ("Producto", 48, lambda f: f["nombre"], None),
        ("Idioma", 11, lambda f: f["idioma"], None),
        ("Edición", 22, lambda f: f["edicion"], None),
        ("Variante", 18, lambda f: f["variante"], None),
        ("Precio", 13, lambda f: f["precio_final"], FORMATO_PESOS),
        ("Antes", 13, lambda f: f["precio"] if f["descuento"] else None, FORMATO_PESOS),
        ("Oferta", 10, lambda f: f"-{f['descuento']}%" if f["descuento"] else "", None),
    ]

    if con_stock:
        columnas.append(("Stock", 9, lambda f: f["stock"], "#,##0"))
    else:
        columnas.append(("Disponibilidad", 18, disponibilidad, None))

    return columnas


def preparar_impresion(hoja):
    """Hoja horizontal y ajustada al ancho de la página al imprimir."""
    hoja.sheet_view.showGridLines = False
    hoja.page_setup.orientation = "landscape"
    hoja.page_setup.fitToWidth = 1
    hoja.page_setup.fitToHeight = 0
    hoja.sheet_properties.pageSetUpPr.fitToPage = True


def escribir_portada(hoja, secciones, generado):
    hoja.column_dimensions["A"].width = 18
    hoja.column_dimensions["B"].width = 60

    hoja["A1"] = "MUNDO CARTAS"
    hoja["A1"].font = Font(bold=True, size=22)
    hoja["A2"] = "Catálogo de productos"
    hoja["A2"].font = Font(size=14, color="6C757D")
    hoja["A3"] = f"Precios y disponibilidad al {generado}"
    hoja["A3"].font = Font(italic=True, color="6C757D")

    fila = 5
    for etiqueta, valor in DATOS_TIENDA:
        hoja.cell(row=fila, column=1, value=etiqueta).font = Font(bold=True)
        hoja.cell(row=fila, column=2, value=valor)
        fila += 1

    fila += 1
    hoja.cell(row=fila, column=1, value="Secciones").font = Font(bold=True, size=13)
    fila += 1

    for titulo, columna in (("Sección", 1), ("Productos", 2)):
        celda = hoja.cell(row=fila, column=columna, value=titulo)
        celda.font = FUENTE_BLANCA
        celda.fill = RELLENO_ENCABEZADO

    for seccion in secciones:
        fila += 1
        celda = hoja.cell(row=fila, column=1, value=seccion["seccion"])
        # Enlace a la hoja de esa sección
        celda.hyperlink = Hyperlink(
            ref=celda.coordinate,
            location=f"'{seccion['hoja']}'!A1",
        )
        celda.font = Font(color="0D6EFD", underline="single")
        hoja.cell(row=fila, column=2, value=len(seccion["filas"])).alignment = Alignment(horizontal="left")

    fila += 2
    hoja.cell(
        row=fila,
        column=1,
        value="Precios en pesos chilenos. Stock sujeto a disponibilidad al momento de la compra.",
    ).font = Font(italic=True, size=9, color="6C757D")

    preparar_impresion(hoja)


def escribir_seccion(hoja, seccion, generado, columnas):
    hoja["A1"] = f"Mundo Cartas · {seccion['seccion']}"
    hoja["A1"].font = Font(bold=True, size=16)
    hoja["A2"] = f"Precios y disponibilidad al {generado}"
    hoja["A2"].font = Font(italic=True, color="6C757D")

    fila_encabezado = 4

    for indice, (titulo, ancho, _, _) in enumerate(columnas, start=1):
        celda = hoja.cell(row=fila_encabezado, column=indice, value=titulo)
        celda.font = FUENTE_BLANCA
        celda.fill = RELLENO_ENCABEZADO
        celda.border = BORDE
        celda.alignment = Alignment(
            horizontal="center" if titulo in CENTRADAS else "left",
            vertical="center",
        )
        hoja.column_dimensions[celda.column_letter].width = ancho

    hoja.freeze_panes = f"A{fila_encabezado + 1}"

    subcategoria_actual = None

    for fila in seccion["filas"]:
        # Una fila de título cada vez que cambia la subcategoría
        if fila["subcategoria"] != subcategoria_actual:
            subcategoria_actual = fila["subcategoria"]

            if subcategoria_actual:
                hoja.append([subcategoria_actual])
                numero = hoja.max_row

                for indice in range(1, len(columnas) + 1):
                    celda = hoja.cell(row=numero, column=indice)
                    celda.fill = RELLENO_SUBCATEGORIA
                    celda.font = Font(bold=True)
                    celda.border = BORDE

                # La subcategoría ocupa toda la fila, sin divisiones
                hoja.merge_cells(
                    start_row=numero,
                    start_column=1,
                    end_row=numero,
                    end_column=len(columnas),
                )

        hoja.append([valor(fila) for _, _, valor, _ in columnas])
        numero = hoja.max_row

        for indice, (titulo, _, _, formato) in enumerate(columnas, start=1):
            celda = hoja.cell(row=numero, column=indice)
            celda.border = BORDE
            celda.alignment = Alignment(
                horizontal="center" if titulo in CENTRADAS else "left",
                vertical="top",
                wrap_text=titulo == "Producto",
            )

            if formato:
                celda.number_format = formato

            if titulo == "Precio":
                celda.font = Font(bold=True)
            elif titulo == "Antes" and celda.value:
                celda.font = Font(strike=True, color="6C757D")
            elif titulo == "Oferta" and celda.value:
                celda.font = Font(bold=True, color="0F5132")
                celda.fill = RELLENO_OFERTA
            elif titulo == "Disponibilidad" and celda.value == "Últimas unidades":
                celda.font = Font(bold=True, color="B02A37")

    preparar_impresion(hoja)
    hoja.print_title_rows = f"{fila_encabezado}:{fila_encabezado}"


def generar_catalogo(inventario, generado, con_stock=False):
    """Solo productos con stock. Una hoja de portada y una por sección."""
    secciones = []

    for seccion in inventario["secciones"]:
        filas = [f for f in seccion["filas"] if f["stock"] > 0]

        if filas:
            secciones.append({"seccion": seccion["seccion"], "filas": filas})

    libro = Workbook()
    usados = set()

    portada = libro.active
    portada.title = nombre_hoja("Inicio", usados)

    for seccion in secciones:
        seccion["hoja"] = nombre_hoja(seccion["seccion"], usados)

    escribir_portada(portada, secciones, generado)

    columnas = columnas_catalogo(con_stock)

    for seccion in secciones:
        hoja = libro.create_sheet(seccion["hoja"])
        escribir_seccion(hoja, seccion, generado, columnas)

    archivo = BytesIO()
    libro.save(archivo)
    return archivo.getvalue()
