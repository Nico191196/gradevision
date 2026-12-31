from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from gradevision_core.export.formato import texto_marcada

VERDE, ROJO = PatternFill("solid", fgColor="DFF0E4"), PatternFill("solid", fgColor="F9DEDB")


def _texto(celda, valor):
    """Escribe texto sin que Excel lo tome como fórmula (ej. '=cmd')."""
    celda.value = valor
    celda.data_type = "s"


def generar_planilla(hojas, clave, ausentes=()):
    """
    Planilla de Excel con las notas (una fila por alumno, como números) y
    el detalle de lo que marcó cada uno.
    """
    libro = Workbook()
    notas = libro.active
    notas.title = "Notas"
    notas.append(["Código", "Nota", "Correctas", "Preguntas"])
    for i, hoja in enumerate(hojas, start=2):
        _texto(notas.cell(i, 1), hoja["alumno"])
        notas.cell(i, 2, hoja["nota"]).number_format = "0.00"
        notas.cell(i, 3, hoja["correctas"])
        notas.cell(i, 4, hoja["total"])
    for i, codigo in enumerate(ausentes, start=len(hojas) + 2):
        _texto(notas.cell(i, 1), codigo)
        notas.cell(i, 2, "Sin hoja")
    notas.column_dimensions["A"].width = 34

    detalle = libro.create_sheet("Respuestas")
    preguntas = sorted(clave)
    detalle.append(["Código", *preguntas])
    detalle.append(["Clave", *(clave[p] for p in preguntas)])
    for i, hoja in enumerate(hojas, start=3):
        _texto(detalle.cell(i, 1), hoja["alumno"])
        for r in hoja["resultados"]:
            celda = detalle.cell(i, preguntas.index(r["pregunta"]) + 2, texto_marcada(r["marcada"]))
            celda.fill = VERDE if r["es_correcta"] else ROJO
            celda.alignment = Alignment(horizontal="center")
    detalle.column_dimensions["A"].width = 34
    for columna in range(2, len(preguntas) + 2):
        detalle.column_dimensions[get_column_letter(columna)].width = 11

    for pagina, fijo in ((notas, "A2"), (detalle, "B3")):
        pagina.freeze_panes = fijo
        for celda in pagina[1]:
            celda.font = Font(bold=True)
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
