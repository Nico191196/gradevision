import math
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from gradevision_core.export.formato import formatear_nota, texto_marcada

FILAS_POR_COLUMNA = 25


def _tabla_detalle(resultados):
    """Detalle pregunta por pregunta, repartido en columnas para que entre en una página."""
    columnas = math.ceil(len(resultados) / FILAS_POR_COLUMNA)
    filas = min(len(resultados), FILAS_POR_COLUMNA)
    datos = [["N.º", "Marcó", "Correcta"] * columnas]
    datos += [[""] * (3 * columnas) for _ in range(filas)]
    estilo = [
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
    ]
    for i, r in enumerate(resultados):
        columna, fila = divmod(i, FILAS_POR_COLUMNA)
        x, y = columna * 3, fila + 1
        datos[y][x:x + 3] = [str(r["pregunta"]), texto_marcada(r["marcada"]), r["correcta"]]
        fondo = "#dff0e4" if r["es_correcta"] else "#f9dedb"
        estilo.append(("BACKGROUND", (x, y), (x + 2, y), colors.HexColor(fondo)))
        estilo.append(("BOX", (x, y), (x + 2, y), 0.4, colors.white))
    ancho = 17 * cm / columnas / 3 if columnas > 1 else 2.4 * cm
    return Table(datos, colWidths=[ancho] * (3 * columnas), style=TableStyle(estilo), hAlign="LEFT")


def generar_informes(examen, hojas):
    """
    PDF con el informe de una o varias hojas corregidas.

    hojas: lista de diccionarios {"alumno", "resultados", "correctas",
    "total", "nota", "imagen"}; "imagen" es el JPG de la hoja marcada, o
    None si ya no está guardada.
    """
    estilos = getSampleStyleSheet()
    salida = BytesIO()
    documento = SimpleDocTemplate(
        salida, pagesize=A4, title=f"Informe - {examen}",
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.5 * cm,
    )
    elementos = []
    for i, hoja in enumerate(hojas):
        if i:
            elementos.append(PageBreak())
        elementos += [
            Paragraph(escape(hoja["alumno"]), estilos["Heading1"]),
            Paragraph(escape(examen), estilos["Normal"]),
            Spacer(1, 0.3 * cm),
            Paragraph(
                f"<b>Nota: {formatear_nota(hoja['nota'])}</b> &nbsp;&nbsp; "
                f"{hoja['correctas']} de {hoja['total']} respuestas correctas", estilos["Heading3"]),
            Spacer(1, 0.3 * cm),
            _tabla_detalle(hoja["resultados"]),
        ]
        if hoja.get("imagen"):
            ancho_px, alto_px = ImageReader(BytesIO(hoja["imagen"])).getSize()
            escala = min(17 * cm / ancho_px, 24.5 * cm / alto_px)
            elementos += [PageBreak(), Image(BytesIO(hoja["imagen"]), ancho_px * escala, alto_px * escala)]
    documento.build(elementos)
    return salida.getvalue()
