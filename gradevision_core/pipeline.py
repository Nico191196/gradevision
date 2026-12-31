"""
Punto de entrada del motor: de una foto a las respuestas marcadas.
Lo usan tanto la aplicación web como el programa de terminal.
"""
from dataclasses import dataclass, field
from io import BytesIO

import cv2
import numpy as np
from PIL import Image

from gradevision_core.detection import bubbles, grid
from gradevision_core.errors import ErrorDeLectura
from gradevision_core.grading import scoring
from gradevision_core.scanner import document, markers, perspective, preprocessing, validation
from gradevision_core.sheet import alignment, layout

LADO_MAXIMO = 2400      # las fotos más grandes se reducen antes de leerlas
ANCHO_HOJA_PROPIA = 1000
PIXELES_MAXIMOS = 80_000_000


@dataclass
class Lectura:
    respuestas: dict            # {pregunta: "A".. | None | "multiple"}
    dudas: list                 # preguntas que el docente debería mirar
    burbujas: list              # por pregunta, centro [x, y] de cada opción
    radio: float
    imagen: np.ndarray = field(repr=False)   # hoja enderezada, en color
    alumno: int | None = None   # número de la marca de alumno, si la hoja la trae


def abrir_imagen(contenido):
    """Decodifica los bytes de una foto (respeta la rotación del celular)."""
    no_abre = ErrorDeLectura("No se pudo abrir la foto. Probá con una imagen JPG o PNG.")
    try:
        # Lee solo el encabezado: el tamaño se controla antes de ocupar memoria
        with Image.open(BytesIO(contenido)) as encabezado:
            pixeles = encabezado.width * encabezado.height
    except Exception:
        raise no_abre from None
    if pixeles > PIXELES_MAXIMOS:
        raise ErrorDeLectura("La foto es demasiado grande. Sacala con menor resolución.")
    modo = cv2.IMREAD_REDUCED_COLOR_2 if pixeles > 20_000_000 else cv2.IMREAD_COLOR
    imagen = cv2.imdecode(np.frombuffer(contenido, dtype="uint8"), modo)
    if imagen is None:
        raise no_abre
    return imagen


def _reducir(imagen):
    lado = max(imagen.shape[:2])
    if lado <= LADO_MAXIMO:
        return imagen
    factor = LADO_MAXIMO / lado
    return cv2.resize(imagen, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)


def leer_hoja_gradevision(imagen, preguntas, opciones, codigo):
    """Lee una hoja impresa desde GradeVision, en cualquier orientación."""
    imagen = _reducir(imagen)
    gris = preprocessing.convertir_a_grises(imagen)
    hoja = markers.enderezar_por_marcas(imagen, gris, codigo)
    escala = markers.PX_POR_MM
    burbujas = [
        [[round(x * escala, 1), round(y * escala, 1)] for x, y in fila]
        for fila in layout.posiciones_burbujas(preguntas, opciones)
    ]
    radio = layout.RADIO * escala
    hoja_gris = preprocessing.convertir_a_grises(hoja)
    burbujas = alignment.ajustar_burbujas(hoja_gris, burbujas, radio, escala)
    respuestas, dudas = scoring.leer_respuestas(hoja_gris, burbujas, radio)
    zonas = [[v * escala for v in zona] for zona in (layout.ZONA_CODIGO, layout.ZONA_RESPUESTAS)]
    return Lectura(respuestas, dudas, burbujas, radio, _tapar_salvo(hoja, zonas), markers.leer_marca_alumno(hoja_gris))


def leer_hoja_propia(imagen, template):
    """
    Lee una hoja con diseño propio del docente, buscando el borde del papel
    y las burbujas. No puede saber si la hoja está al revés: eso lo tiene
    que confirmar una persona mirando la imagen.
    """
    imagen = _reducir(imagen)
    gris = preprocessing.convertir_a_grises(imagen)
    _validar_foto(gris)

    contorno = document.encontrar_contorno_hoja(preprocessing.detectar_bordes(preprocessing.suavizar(gris)))
    alto, ancho = gris.shape
    if contorno is None:
        raise ErrorDeLectura("No se encontró la hoja. Sacá la foto con buena luz, sobre un fondo que contraste con el papel.")
    puntos = document.obtener_cuatro_esquinas(contorno)
    if puntos is None:
        crudos = cv2.approxPolyDP(contorno, 0.02 * cv2.arcLength(contorno, True), True).reshape(-1, 2)
        raise ErrorDeLectura(validation.diagnosticar_falla_esquinas(crudos, ancho, alto))
    if cv2.contourArea(contorno) < ancho * alto * 0.15:
        raise ErrorDeLectura(validation.diagnosticar_falla_esquinas(puntos, ancho, alto))

    hoja = perspective.enderezar_hoja(imagen, document.ordenar_esquinas(puntos))
    if hoja.shape[1] > hoja.shape[0]:
        hoja = cv2.rotate(hoja, cv2.ROTATE_90_CLOCKWISE)
    return leer_hoja_enderezada(hoja, template)


def leer_hoja_enderezada(hoja, template):
    """Segunda mitad de leer_hoja_propia; sirve para releer una hoja girada."""
    # Ancho fijo: los tamaños que busca el detector están en píxeles
    factor = ANCHO_HOJA_PROPIA / hoja.shape[1]
    if factor != 1:
        hoja = cv2.resize(hoja, None, fx=factor, fy=factor,
                          interpolation=cv2.INTER_AREA if factor < 1 else cv2.INTER_CUBIC)
    gris = preprocessing.convertir_a_grises(hoja)

    contornos = bubbles.detectar_burbujas(bubbles.cerrar_bordes(bubbles.binarizar(gris)))
    esperadas = template["total_preguntas"] * template["opciones_por_pregunta"]
    if len(contornos) != esperadas:
        raise ErrorDeLectura(
            f"Se esperaban {esperadas} burbujas y se encontraron {len(contornos)}. Revisá que el examen "
            "tenga la cantidad correcta de preguntas y opciones, y que no haya tildes, cruces ni manchas "
            "cerca de las burbujas."
        )
    try:
        filas = grid.organizar_en_grilla(contornos, template)
    except ValueError as error:
        raise ErrorDeLectura(str(error)) from error

    burbujas = [[[c["cx"], c["cy"]] for c in fila] for fila in filas]
    radio = bubbles.radio_tipico(contornos)
    respuestas, dudas = scoring.leer_respuestas(gris, burbujas, radio)
    alturas = [y for fila in burbujas for _, y in fila]
    zona = (0, min(alturas) - 2.5 * radio, hoja.shape[1], max(alturas) + 2.5 * radio)
    return Lectura(respuestas, dudas, burbujas, radio, _tapar_salvo(hoja, [zona]))


def _tapar_salvo(hoja, zonas):
    """
    Pone en blanco toda la hoja menos las zonas (x0, y0, x1, y1). Así un
    nombre escrito en el encabezado nunca llega a guardarse.
    """
    tapada = np.full_like(hoja, 255)
    for x0, y0, x1, y1 in zonas:
        franja = slice(max(0, round(y0)), round(y1)), slice(max(0, round(x0)), round(x1))
        tapada[franja] = hoja[franja]
    return tapada


def _validar_foto(gris):
    nitida, _ = validation.verificar_nitidez(gris)
    if not nitida:
        raise ErrorDeLectura("La foto salió borrosa. Sacala de nuevo con la cámara quieta y bien enfocada.")
    iluminada, _ = validation.verificar_iluminacion(gris)
    if not iluminada:
        raise ErrorDeLectura("La foto está muy oscura o muy quemada. Sacala con luz pareja, sin sombras fuertes ni reflejos.")
