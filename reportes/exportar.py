"""Genera el Excel y el PDF del inventario actual."""
from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from inventario.templatetags.formato import pesos


# ---------------------------------------------------------------- Excel

FORMATO_PESOS = '"$"#,##0'
FORMATO_ENTERO = "#,##0"

RELLENO_ENCABEZADO = PatternFill("solid", fgColor="212529")
RELLENO_TOTAL = PatternFill("solid", fgColor="E9ECEF")
RELLENO_ESTADO = {
    "Agotado": PatternFill("solid", fgColor="F8D7DA"),
    "Stock bajo": PatternFill("solid", fgColor="FFF3CD"),
}

# (título, clave de la fila, formato)
COLUMNAS_EXCEL = [
    ("SKU", "sku", "@"),
    ("Código de barras", "codigo_barras", "@"),
    ("Producto", "nombre", None),
    ("Sección", "seccion", None),
    ("Subcategoría", "subcategoria", None),
    ("Idioma", "idioma", None),
    ("Edición", "edicion", None),
    ("Variante", "variante", None),
    ("Unidad", "unidad", None),
    ("Proveedor", "proveedor", None),
    ("Precio", "precio", FORMATO_PESOS),
    ("Descuento (%)", "descuento", None),
    ("Precio final", "precio_final", FORMATO_PESOS),
    ("Stock actual", "stock", FORMATO_ENTERO),
    ("Stock mínimo", "stock_minimo", FORMATO_ENTERO),
    ("Estado", "estado", None),
    ("Valor del stock", "valor", FORMATO_PESOS),
]


def cantidad_productos(cantidad):
    return f"{cantidad} producto{'' if cantidad == 1 else 's'}"


def nombre_hoja(nombre, usados):
    """Excel no acepta []:*?/\\ ni más de 31 caracteres, y no repite nombres."""
    limpio = "".join(c for c in nombre if c not in '[]:*?/\\').strip() or "Sección"
    limpio = limpio[:31]
    base, numero = limpio, 2

    while limpio.lower() in usados:
        sufijo = f" ({numero})"
        limpio = base[:31 - len(sufijo)] + sufijo
        numero += 1

    usados.add(limpio.lower())
    return limpio


def ajustar_anchos(hoja, desde_fila=4, minimo=8, maximo=60):
    """
    Cada columna tan ancha como su texto más largo (con un tope), para que
    no se vea cortado. Se salta el título de arriba de la hoja.
    """
    anchos = {}

    for fila in hoja.iter_rows(min_row=desde_fila):
        for celda in fila:
            valor = celda.value

            if valor is None or valor == "":
                continue

            if isinstance(valor, str):
                largo = len(valor)
            else:
                largo = len(f"{valor:,.0f}") + 1  # +1 por el signo $

            letra = celda.column_letter
            anchos[letra] = max(anchos.get(letra, 0), largo)

    for letra, largo in anchos.items():
        hoja.column_dimensions[letra].width = max(minimo, min(maximo, largo + 2))


def escribir_encabezado(hoja, numero_fila, titulos):
    for columna, titulo in enumerate(titulos, start=1):
        celda = hoja.cell(row=numero_fila, column=columna, value=titulo)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = RELLENO_ENCABEZADO
        celda.alignment = Alignment(vertical="center")


def escribir_tabla_productos(hoja, filas, titulo, generado, columnas):
    hoja.append([titulo])
    hoja["A1"].font = Font(bold=True, size=14)
    hoja.append([f"Generado: {generado}"])
    hoja.append([])

    fila_encabezado = 4
    escribir_encabezado(hoja, fila_encabezado, [c[0] for c in columnas])

    for fila in filas:
        hoja.append([fila[clave] for _, clave, _ in columnas])
        numero = hoja.max_row

        for indice, (_, clave, formato) in enumerate(columnas, start=1):
            celda = hoja.cell(row=numero, column=indice)

            if formato:
                celda.number_format = formato

            if clave == "estado" and fila["estado"] in RELLENO_ESTADO:
                celda.fill = RELLENO_ESTADO[fila["estado"]]

    ultima = hoja.max_row
    hoja.freeze_panes = hoja.cell(row=fila_encabezado + 1, column=1)

    if filas:
        hoja.auto_filter.ref = (
            f"A{fila_encabezado}:{get_column_letter(len(columnas))}{ultima}"
        )

    # Fila de totales
    claves = [c[1] for c in columnas]
    total = [""] * len(columnas)
    total[0] = "TOTAL"
    total[claves.index("nombre")] = cantidad_productos(len(filas))
    total[claves.index("stock")] = sum(f["stock"] for f in filas)
    total[claves.index("valor")] = sum(f["valor"] for f in filas)
    hoja.append(total)

    for indice, (_, clave, formato) in enumerate(columnas, start=1):
        celda = hoja.cell(row=hoja.max_row, column=indice)
        celda.font = Font(bold=True)
        celda.fill = RELLENO_TOTAL

        if clave in ("stock", "valor") and formato:
            celda.number_format = formato

    ajustar_anchos(hoja)


def escribir_resumen(hoja, inventario, generado):
    hoja.append(["Inventario Mundo Cartas - Resumen"])
    hoja["A1"].font = Font(bold=True, size=14)
    hoja.append([f"Generado: {generado}"])
    hoja.append([])

    titulos = [
        "Sección / Subcategoría", "Productos", "Unidades",
        "Valor del stock", "Stock bajo", "Agotados",
    ]
    escribir_encabezado(hoja, 4, titulos)

    def agregar(nombre, resumen, negrita=False):
        hoja.append([
            nombre,
            resumen["productos"],
            resumen["unidades"],
            resumen["valor"],
            resumen["bajos"],
            resumen["agotados"],
        ])
        numero = hoja.max_row
        hoja.cell(row=numero, column=3).number_format = FORMATO_ENTERO
        hoja.cell(row=numero, column=4).number_format = FORMATO_PESOS

        if negrita:
            for columna in range(1, 7):
                hoja.cell(row=numero, column=columna).font = Font(bold=True)

    for seccion in inventario["secciones"]:
        agregar(seccion["seccion"], seccion["resumen"], negrita=True)

        for subcategoria in seccion["subcategorias"]:
            agregar(f"    {subcategoria['nombre']}", subcategoria["resumen"])

    agregar("TOTAL", inventario["total"], negrita=True)

    for columna in range(1, 7):
        hoja.cell(row=hoja.max_row, column=columna).fill = RELLENO_TOTAL

    hoja.freeze_panes = "A5"
    ajustar_anchos(hoja)


def generar_excel(inventario, generado):
    libro = Workbook()
    usados = set()

    resumen = libro.active
    resumen.title = nombre_hoja("Resumen", usados)
    escribir_resumen(resumen, inventario, generado)

    todos = libro.create_sheet(nombre_hoja("Todos", usados))
    escribir_tabla_productos(
        todos,
        inventario["filas"],
        "Inventario Mundo Cartas - Todos los productos",
        generado,
        COLUMNAS_EXCEL,
    )

    # En las hojas de sección la columna "Sección" sobra
    columnas_seccion = [c for c in COLUMNAS_EXCEL if c[1] != "seccion"]

    for seccion in inventario["secciones"]:
        hoja = libro.create_sheet(nombre_hoja(seccion["seccion"], usados))
        escribir_tabla_productos(
            hoja,
            seccion["filas"],
            f"Inventario Mundo Cartas - {seccion['seccion']}",
            generado,
            columnas_seccion,
        )

    archivo = BytesIO()
    libro.save(archivo)
    return archivo.getvalue()


# ------------------------------------------------------------------ PDF

ESTILOS = getSampleStyleSheet()
TEXTO = ParagraphStyle("texto", parent=ESTILOS["Normal"], fontSize=7.5, leading=9)
TEXTO_CHICO = ParagraphStyle("chico", parent=TEXTO, fontSize=6.5, leading=8, textColor=colors.grey)
NUMERO = ParagraphStyle("numero", parent=TEXTO, alignment=TA_RIGHT)
NEGRITA = ParagraphStyle("negrita", parent=TEXTO, fontName="Helvetica-Bold")
SANGRIA = ParagraphStyle("sangria", parent=TEXTO, leftIndent=12)
ENCABEZADO = ParagraphStyle("encabezado", parent=TEXTO, textColor=colors.white, fontName="Helvetica-Bold")
ENCABEZADO_NUMERO = ParagraphStyle("encabezado_numero", parent=ENCABEZADO, alignment=TA_RIGHT)

COLOR_ESTADO = {
    "Agotado": colors.HexColor("#F8D7DA"),
    "Stock bajo": colors.HexColor("#FFF3CD"),
}


def celda(texto, estilo=TEXTO):
    """Párrafo: el texto largo baja de línea en vez de salirse de la celda."""
    return Paragraph(escape(str(texto)), estilo)


def celda_producto(fila):
    detalles = " · ".join(
        valor for valor in (fila["idioma"], fila["edicion"], fila["variante"]) if valor
    )
    texto = f"<b>{escape(fila['nombre'])}</b>"

    if detalles:
        texto += f"<br/><font size='6.5' color='grey'>{escape(detalles)}</font>"

    return Paragraph(texto, TEXTO)


def estilo_tabla(cantidad_filas, filas_con_estado, columna_estado):
    comandos = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#212529")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#ADB5BD")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("BACKGROUND", (0, cantidad_filas - 1), (-1, cantidad_filas - 1), colors.HexColor("#E9ECEF")),
    ]

    for numero, estado in filas_con_estado:
        comandos.append(
            ("BACKGROUND", (columna_estado, numero), (columna_estado, numero), COLOR_ESTADO[estado])
        )

    return TableStyle(comandos)


# (título, ancho en puntos, función que arma la celda)
COLUMNAS_PDF = [
    ("SKU", 70, lambda f: celda(f["sku"])),
    ("Código de barras", 82, lambda f: celda(f["codigo_barras"] or "—")),
    ("Producto", 194, celda_producto),
    ("Subcategoría", 80, lambda f: celda(f["subcategoria"] or "—")),
    ("Unidad", 52, lambda f: celda(f["unidad"])),
    ("Precio", 56, lambda f: celda(pesos(f["precio"]), NUMERO)),
    ("Desc.", 38, lambda f: celda(f"{f['descuento']}%", NUMERO)),
    ("Precio final", 56, lambda f: celda(pesos(f["precio_final"]), NUMERO)),
    ("Stock", 38, lambda f: celda(f"{f['stock']:,}".replace(",", "."), NUMERO)),
    ("Mín.", 32, lambda f: celda(f["stock_minimo"], NUMERO)),
    ("Estado", 56, lambda f: celda(f["estado"])),
    ("Valor", 46, lambda f: celda(pesos(f["valor"]), NUMERO)),
]
COLUMNAS_NUMERICAS = {"Precio", "Desc.", "Precio final", "Stock", "Mín.", "Valor"}


def tabla_productos(filas):
    encabezado = [
        celda(titulo, ENCABEZADO_NUMERO if titulo in COLUMNAS_NUMERICAS else ENCABEZADO)
        for titulo, _, _ in COLUMNAS_PDF
    ]
    datos = [encabezado]
    con_estado = []
    columna_estado = [c[0] for c in COLUMNAS_PDF].index("Estado")

    for fila in filas:
        datos.append([armar(fila) for _, _, armar in COLUMNAS_PDF])

        if fila["estado"] in COLOR_ESTADO:
            con_estado.append((len(datos) - 1, fila["estado"]))

    total = [celda("") for _ in COLUMNAS_PDF]
    total[0] = celda("TOTAL", NEGRITA)
    total[2] = celda(cantidad_productos(len(filas)))
    total[8] = celda(f"{sum(f['stock'] for f in filas):,}".replace(",", "."), NUMERO)
    total[11] = celda(pesos(sum(f["valor"] for f in filas)), NUMERO)
    datos.append(total)

    tabla = Table(datos, colWidths=[c[1] for c in COLUMNAS_PDF], repeatRows=1)
    tabla.setStyle(estilo_tabla(len(datos), con_estado, columna_estado))
    return tabla


def tabla_resumen(inventario):
    estilo_negrita = NEGRITA
    titulos = ["Sección / Subcategoría", "Productos", "Unidades", "Valor del stock", "Stock bajo", "Agotados"]
    datos = [[
        celda(t, ENCABEZADO if i == 0 else ENCABEZADO_NUMERO)
        for i, t in enumerate(titulos)
    ]]

    def agregar(nombre, resumen, estilo=TEXTO):
        datos.append([
            celda(nombre, estilo),
            celda(resumen["productos"], NUMERO),
            celda(f"{resumen['unidades']:,}".replace(",", "."), NUMERO),
            celda(pesos(resumen["valor"]), NUMERO),
            celda(resumen["bajos"], NUMERO),
            celda(resumen["agotados"], NUMERO),
        ])

    for seccion in inventario["secciones"]:
        agregar(seccion["seccion"], seccion["resumen"], estilo_negrita)

        for subcategoria in seccion["subcategorias"]:
            agregar(subcategoria["nombre"], subcategoria["resumen"], SANGRIA)

    agregar("TOTAL", inventario["total"], estilo_negrita)

    tabla = Table(datos, colWidths=[230, 70, 70, 100, 70, 70], repeatRows=1)
    tabla.setStyle(estilo_tabla(len(datos), [], 0))
    return tabla


def generar_pdf(inventario, generado):
    archivo = BytesIO()

    def pie_de_pagina(canvas, documento):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.grey)
        canvas.drawString(20, 12, f"Inventario Mundo Cartas · Generado: {generado}")
        canvas.drawRightString(
            landscape(A4)[0] - 20, 12, f"Página {documento.page}"
        )
        canvas.restoreState()

    documento = SimpleDocTemplate(
        archivo,
        pagesize=landscape(A4),
        leftMargin=20,
        rightMargin=20,
        topMargin=24,
        bottomMargin=28,
        title="Inventario Mundo Cartas",
    )

    contenido = [
        Paragraph("Inventario Mundo Cartas", ESTILOS["Title"]),
        Paragraph(f"Generado: {escape(generado)}", ESTILOS["Normal"]),
        Spacer(1, 12),
        Paragraph("Resumen por sección", ESTILOS["Heading2"]),
        tabla_resumen(inventario),
    ]

    for seccion in inventario["secciones"]:
        contenido += [
            PageBreak(),
            Paragraph(escape(seccion["seccion"]), ESTILOS["Heading1"]),
            tabla_productos(seccion["filas"]),
        ]

    documento.build(
        contenido,
        onFirstPage=pie_de_pagina,
        onLaterPages=pie_de_pagina,
    )
    return archivo.getvalue()
