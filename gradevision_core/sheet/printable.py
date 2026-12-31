"""Genera el PDF de la hoja de respuestas para imprimir."""
import string
from io import BytesIO

from reportlab.lib.colors import HexColor, black
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from gradevision_core.scanner.markers import matriz_marca, matriz_marca_alumno
from gradevision_core.sheet import layout

GRIS_LETRA = HexColor("#9a9a9a")


def _recortar(texto, fuente, tamano, ancho):
    texto = texto.encode("cp1252", "replace").decode("cp1252")
    if stringWidth(texto, fuente, tamano) <= ancho:
        return texto
    while texto and stringWidth(texto + "...", fuente, tamano) > ancho:
        texto = texto[:-1]
    return texto + "..."


def _dibujar_marca(c, x, y_arriba, lado, matriz):
    celda = lado / len(matriz)
    c.setFillGray(0)
    c.rect(x * mm, (layout.ALTO - y_arriba - lado) * mm, lado * mm, lado * mm, stroke=0, fill=1)
    c.setFillGray(1)
    for f, fila in enumerate(matriz):
        for k, valor in enumerate(fila):
            if valor:
                c.rect((x + k * celda) * mm, (layout.ALTO - y_arriba - (f + 1) * celda) * mm,
                       celda * mm, celda * mm, stroke=0, fill=1)
    c.setFillGray(0)


def _dibujar_hoja(c, titulo, curso, alumno, preguntas, opciones, codigo):
    def y(valor):  # el PDF mide desde abajo; layout, desde arriba
        return (layout.ALTO - valor) * mm

    numero, codigo_alumno = alumno
    for esquina, vertices in enumerate(layout.esquinas_marcas()):
        _dibujar_marca(c, *vertices[0], layout.MARCA, matriz_marca(codigo, esquina))
    if numero is not None:
        _dibujar_marca(c, *layout.MARCA_ALUMNO, matriz_marca_alumno(numero))

    izq, der = 30, 160
    c.setFont("Helvetica-Bold", 15)
    c.drawString(izq * mm, y(17), _recortar(titulo, "Helvetica-Bold", 15, (der - izq) * mm))
    c.setFont("Helvetica", 10)
    c.setLineWidth(0.5)
    if curso:
        c.drawString(izq * mm, y(23), _recortar(curso, "Helvetica", 10, (der - izq) * mm))
    c.drawString(14 * mm, y(37), "Código")
    if codigo_alumno:
        c.setFont("Courier-Bold", 24)
        c.drawString(30 * mm, y(38), " ".join(codigo_alumno))
        c.setFont("Helvetica", 10)
    else:  # hoja para fotocopiar: el código se escribe a mano
        for i in range(layout.LARGO_CODIGO):
            c.rect((30 + i * 10) * mm, y(40), 8 * mm, 10 * mm)
    c.drawString(147 * mm, y(37), "Fecha")
    c.line(159 * mm, y(38), 196 * mm, y(38))

    c.setFont("Helvetica", 9)
    c.drawString(14 * mm, y(47), "Rellená por completo un solo círculo por pregunta, con birome azul o negra.")
    c.drawString(14 * mm, y(51.5), "No escribas tu nombre en esta hoja, ni nada sobre los cuadrados de las esquinas.")
    r = layout.RADIO
    c.circle(150 * mm, y(48.5), r * mm, stroke=1, fill=1)
    c.drawString(155 * mm, y(49.5), "bien")
    c.circle(172 * mm, y(48.5), r * mm, stroke=1, fill=0)
    c.line(170.6 * mm, y(49.9), 173.4 * mm, y(47.1))
    c.line(170.6 * mm, y(47.1), 173.4 * mm, y(49.9))
    c.drawString(177 * mm, y(49.5), "mal")

    c.setLineWidth(0.8)
    for numero, centros in enumerate(layout.posiciones_burbujas(preguntas, opciones), start=1):
        x0, y0 = centros[0]
        c.setFillColor(black)
        c.setFont("Helvetica-Bold", 10)
        c.drawRightString((x0 - r - 2.2) * mm, y(y0 + 1.25), str(numero))
        c.setFont("Helvetica", 7.5)
        c.setFillColor(GRIS_LETRA)
        for (cx, cy), letra in zip(centros, string.ascii_uppercase):
            c.circle(cx * mm, y(cy), r * mm, stroke=1, fill=0)
            c.drawCentredString(cx * mm, y(cy + 0.95), letra)
    c.setFillColor(black)
    c.showPage()


def generar_hojas(titulo, preguntas, opciones, codigo, curso="", alumnos=()):
    """
    PDF con una hoja por alumno, o una sola hoja en blanco para fotocopiar
    si no se pasan alumnos. alumnos: lista de (numero, codigo); el número
    (0 a 999) va en una marca que permite asignar la hoja sola.
    """
    layout.validar(preguntas, opciones)
    salida = BytesIO()
    c = Canvas(salida, pagesize=A4)
    c.setTitle(f"Hoja de respuestas - {titulo}")
    for alumno in alumnos or [(None, "")]:
        _dibujar_hoja(c, titulo, curso, alumno, preguntas, opciones, codigo)
    c.save()
    return salida.getvalue()
