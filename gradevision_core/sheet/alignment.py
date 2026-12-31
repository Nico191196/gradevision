"""
Ajuste fino: ubica los círculos impresos de cada pregunta.

Las marcas de las esquinas alcanzan si el papel está plano. Si está
curvado, las filas del medio se corren unos milímetros, y leer en la
posición teórica daría respuestas equivocadas sin ningún aviso. Acá se
busca dónde quedó impresa cada fila; si alguna no aparece, la foto se
rechaza.
"""
import cv2
import numpy as np

from gradevision_core.errors import ErrorDeLectura

# Límites de búsqueda en mm. El vertical es menor que media distancia
# entre filas: así nunca se puede confundir una pregunta con la vecina.
BUSCAR_X, BUSCAR_Y = 2.0, 3.0
CONTRASTE_MINIMO = 0.15


def _mapa_de_anillos(gris, radio):
    """Para cada píxel, cuánto se parece a ser el centro de un círculo impreso."""
    papel = cv2.blur(cv2.dilate(gris, np.ones((9, 9), np.uint8)), (61, 61)).astype("float32")
    oscuro = np.clip(1 - gris.astype("float32") / np.maximum(papel, 1), 0, 1)
    borde = int(np.ceil(radio * 1.45))
    yy, xx = np.mgrid[-borde:borde + 1, -borde:borde + 1]
    d = np.hypot(xx, yy)
    linea = (np.abs(d - radio) <= 1.3).astype("float32")
    afuera = ((d >= radio * 1.2) & (d <= radio * 1.42)).astype("float32")
    return cv2.filter2D(oscuro, cv2.CV_32F, linea / linea.sum() - afuera / afuera.sum())


def ajustar_burbujas(gris, burbujas, radio, px_por_mm):
    """Devuelve las burbujas corridas a donde realmente quedaron impresas."""
    mapa = _mapa_de_anillos(gris, radio)
    mx, my = int(BUSCAR_X * px_por_mm), int(BUSCAR_Y * px_por_mm)
    ajustadas, perdidas = [], 0

    for fila in burbujas:
        puntaje = np.zeros((2 * my + 1, 2 * mx + 1), dtype="float32")
        for x, y in fila:
            x, y = int(round(x)), int(round(y))
            puntaje += mapa[y - my:y + my + 1, x - mx:x + mx + 1]
        puntaje /= len(fila)
        dy, dx = np.unravel_index(np.argmax(puntaje), puntaje.shape)
        if puntaje[dy, dx] < CONTRASTE_MINIMO:
            perdidas += 1
        ajustadas.append([[float(x + dx - mx), float(y + dy - my)] for x, y in fila])

    if perdidas:
        raise ErrorDeLectura(
            "No se distinguen bien todos los círculos de la hoja. Apoyala bien plana, "
            "con buena luz, y sacá la foto de frente."
        )
    return ajustadas
