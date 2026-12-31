"""Dibuja hojas y "fotos" con respuestas conocidas, para no depender de fotos reales."""
import cv2
import numpy as np

from gradevision_core.scanner import markers
from gradevision_core.sheet import layout

PX = 8  # píxeles por mm
TINTA = (120, 40, 30)


def _marca(hoja, x, y, lado, matriz):
    n = round(lado * PX)
    x, y = round(x * PX), round(y * PX)
    hoja[y:y + n, x:x + n] = cv2.resize(matriz, (n, n), interpolation=cv2.INTER_NEAREST)[:, :, None]


def hoja_gradevision(respuestas, preguntas=30, opciones=4, codigo=37, alumno=None):
    """respuestas: {pregunta: "A"} o {pregunta: ("AB", color)} para marcas múltiples o tenues."""
    hoja = np.full((round(layout.ALTO * PX), round(layout.ANCHO * PX), 3), 245, np.uint8)
    for esquina, vertices in enumerate(layout.esquinas_marcas()):
        _marca(hoja, *vertices[0], layout.MARCA, markers.matriz_marca(codigo, esquina))
    if alumno is not None:
        _marca(hoja, *layout.MARCA_ALUMNO, markers.matriz_marca_alumno(alumno))
    radio = layout.RADIO * PX
    for numero, centros in enumerate(layout.posiciones_burbujas(preguntas, opciones), start=1):
        marcadas = respuestas.get(numero) or ""
        letras, color = marcadas if isinstance(marcadas, tuple) else (marcadas, TINTA)
        for (x, y), letra in zip(centros, "ABCDEF"):
            centro = (round(x * PX), round(y * PX))
            cv2.putText(hoja, letra, (centro[0] - 7, centro[1] + 7), 0, 0.6, (165,) * 3, 1, cv2.LINE_AA)
            if letra in letras:
                cv2.circle(hoja, centro, round(radio * 0.9), color, -1, cv2.LINE_AA)
            cv2.circle(hoja, centro, round(radio), (30,) * 3, 2, cv2.LINE_AA)
    return hoja


def hoja_propia(respuestas, preguntas=30, columnas=2, radio=14):
    """Una hoja sin marcas, como las que ya usa un docente (1000 x 1400)."""
    hoja = np.full((1400, 1000, 3), 245, np.uint8)
    filas = preguntas // columnas
    for i in range(preguntas):
        c, f = divmod(i, filas)
        y = 250 + f * 70
        cv2.putText(hoja, str(i + 1), (90 + c * 470, y + 8), 0, 0.7, (40,) * 3, 2)
        for o, letra in enumerate("ABCD"):
            centro = (190 + c * 470 + o * 70, y)
            cv2.circle(hoja, centro, radio, (40,) * 3, 2, cv2.LINE_AA)
            if respuestas.get(i + 1) == letra:
                cv2.circle(hoja, centro, radio - 3, TINTA, -1, cv2.LINE_AA)
    return hoja


def foto(hoja, giro=0, ancho=1500, curva_mm=0, sombra=False, perspectiva=0.04, semilla=0):
    """Foto de la hoja sobre una mesa oscura. giro: 0, 90, 180 o 270."""
    azar = np.random.default_rng(semilla)
    alto_h, ancho_h = hoja.shape[:2]
    if curva_mm:
        yy, xx = np.mgrid[0:alto_h, 0:ancho_h].astype("float32")
        corrida = yy + curva_mm * PX * np.sin(np.pi * xx / ancho_h)
        hoja = cv2.remap(hoja, xx, corrida, cv2.INTER_LINEAR, borderValue=(245,) * 3)
    margen = int(ancho_h * 0.12)
    origen = np.float32([[0, 0], [ancho_h, 0], [ancho_h, alto_h], [0, alto_h]])
    destino = np.float32(origen + margen + azar.uniform(-perspectiva, perspectiva, (4, 2)) * ancho_h)
    tamano = (ancho_h + 2 * margen, alto_h + 2 * margen)
    imagen = np.full((tamano[1], tamano[0], 3), (60, 75, 90), np.uint8)
    imagen = cv2.warpPerspective(hoja, cv2.getPerspectiveTransform(origen, destino), tamano, imagen,
                                 cv2.INTER_LINEAR, cv2.BORDER_TRANSPARENT)
    if sombra:
        imagen[:, : tamano[0] * 2 // 5] = (imagen[:, : tamano[0] * 2 // 5] * 0.65).astype(np.uint8)
    if giro:
        imagen = cv2.rotate(imagen, {90: 0, 180: 1, 270: 2}[giro])
    factor = ancho / imagen.shape[1]
    imagen = cv2.resize(imagen, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA).astype("float32")
    return np.clip(imagen + azar.normal(0, 3, imagen.shape), 0, 255).astype(np.uint8)


def como_jpg(imagen):
    return cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
