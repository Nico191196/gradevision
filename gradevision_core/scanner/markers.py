"""
Marcas de esquina de la hoja de GradeVision (códigos ArUco).

Cada hoja lleva 4 marcas cuyo número combina el código del examen y la
esquina: numero = codigo * 4 + esquina. Con eso la foto se puede sacar en
cualquier orientación, y una hoja de otro examen se rechaza en vez de
corregirse con la clave equivocada.
"""
import cv2
import numpy as np

from gradevision_core.errors import ErrorDeLectura
from gradevision_core.sheet import layout

DICCIONARIO = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_1000)
DICCIONARIO_ALUMNO = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_1000)
PX_POR_MM = 6
NOMBRES = ["arriba a la izquierda", "arriba a la derecha", "abajo a la derecha", "abajo a la izquierda"]


def matriz_marca(codigo, esquina):
    """Matriz de 7x7 (borde incluido) con 0 = negro y 255 = blanco."""
    return cv2.aruco.generateImageMarker(DICCIONARIO, codigo * 4 + esquina, 7)


def matriz_marca_alumno(numero):
    """Matriz de 6x6 (borde incluido) con 0 = negro y 255 = blanco."""
    return cv2.aruco.generateImageMarker(DICCIONARIO_ALUMNO, numero, 6)


def leer_marca_alumno(hoja_gris):
    """
    Número impreso en la marca del alumno, o None si la hoja no la tiene o
    no se lee perfecta: ante la duda, la asignación la hace el docente.
    """
    x, y, lado = layout.MARCA_ALUMNO
    x0, y0, x1, y1 = (int(v * PX_POR_MM) for v in (x - 4, y - 4, x + lado + 4, y + lado + 4))
    parametros = cv2.aruco.DetectorParameters()
    parametros.errorCorrectionRate = 0.0
    _, ids, _ = cv2.aruco.ArucoDetector(DICCIONARIO_ALUMNO, parametros).detectMarkers(hoja_gris[y0:y1, x0:x1])
    return int(np.ravel(ids)[0]) if ids is not None and len(ids) == 1 else None


def _detectar(gris):
    parametros = cv2.aruco.DetectorParameters()
    parametros.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    esquinas, ids, _ = cv2.aruco.ArucoDetector(DICCIONARIO, parametros).detectMarkers(gris)
    if ids is None:
        return []
    return [(int(i), e.reshape(4, 2)) for i, e in zip(np.ravel(ids), esquinas)]


def enderezar_por_marcas(imagen, gris, codigo):
    """
    Devuelve la hoja A4 enderezada a PX_POR_MM. Lanza ErrorDeLectura si
    falta alguna marca, si la hoja es de otro examen o si hay dos hojas.
    """
    encontradas = _detectar(gris)
    propias = [(i % 4, e) for i, e in encontradas if i // 4 == codigo]

    if not propias:
        ajenas = {}
        for i, _ in encontradas:
            ajenas[i // 4] = ajenas.get(i // 4, 0) + 1
        if any(n >= 2 for n in ajenas.values()):
            raise ErrorDeLectura(
                "Esta hoja es de otro examen, o se imprimió antes de cambiar la cantidad de "
                "preguntas. Corregila desde el examen que corresponde."
            )
        raise ErrorDeLectura(
            "No se ven las marcas cuadradas de las esquinas. Sacá la foto con la hoja completa, "
            "bien enfocada y con buena luz."
        )

    vistas = [n for n, _ in propias]
    if len(vistas) != len(set(vistas)):
        raise ErrorDeLectura("Hay más de una hoja en la foto. Sacá una foto por hoja.")

    faltan = [NOMBRES[n] for n in range(4) if n not in vistas]
    if faltan:
        raise ErrorDeLectura(
            f"No se ve la marca de {' ni la de '.join(faltan)}. "
            "Sacá la foto de nuevo con las 4 marcas de las esquinas a la vista."
        )

    modelo = layout.esquinas_marcas()
    origen = np.concatenate([e for _, e in propias]).astype("float32")
    destino = np.concatenate([np.float32(modelo[n]) for n, _ in propias]) * PX_POR_MM
    matriz, _ = cv2.findHomography(origen, destino)
    if matriz is None:
        raise ErrorDeLectura("No se pudo enderezar la hoja. Sacá la foto de frente, con la hoja apoyada y plana.")

    # Si la hoja está curvada o arrugada, las 4 marcas no caen en un mismo plano
    proyectados = cv2.perspectiveTransform(origen.reshape(-1, 1, 2), matriz).reshape(-1, 2)
    desvio = float(np.max(np.linalg.norm(proyectados - destino, axis=1))) / PX_POR_MM
    if desvio > 1.2:
        raise ErrorDeLectura("La hoja está muy doblada o curvada. Apoyala plana y sacá la foto de nuevo.")

    tamano = (int(layout.ANCHO * PX_POR_MM), int(layout.ALTO * PX_POR_MM))
    return cv2.warpPerspective(imagen, matriz, tamano, borderValue=(255, 255, 255))
