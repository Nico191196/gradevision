import cv2
import numpy as np


def binarizar(imagen_gris):
    """
    Convierte la imagen a blanco y negro puro usando un umbral adaptativo:
    en vez de un único punto de corte para toda la hoja, calcula el mejor
    corte para cada zona pequeña por separado. Esto la hace resistente a
    sombras leves o iluminación despareja en distintas partes de la foto.
    """
    binaria = cv2.adaptiveThreshold(
        imagen_gris, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        blockSize=25,  # tamaño de la zona local que analiza (debe ser impar)
        C=10           # ajuste fino de sensibilidad
    )
    return binaria


def cerrar_bordes(imagen_binaria, tam_kernel=9):
    """
    Rellena huecos pequeños (como el interior de un círculo vacío)
    para que burbujas marcadas y sin marcar den un área similar.
    """
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (tam_kernel, tam_kernel))
    return cv2.morphologyEx(imagen_binaria, cv2.MORPH_CLOSE, kernel)


def detectar_burbujas(imagen_cerrada, area_min=200, area_max=12000, tolerancia_forma=0.45):
    """
    Encuentra contornos que parezcan burbujas: tamaño razonable, forma
    aproximadamente circular y un tamaño similar entre sí (eso descarta
    números y letras sueltas). Los tamaños suponen una hoja de 1000 px de
    ancho. RETR_EXTERNAL cuenta solo el borde de afuera: con RETR_LIST
    cada burbuja vacía aparecía dos veces, por adentro y por afuera.
    """
    contornos, _ = cv2.findContours(imagen_cerrada, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    candidatas = []
    for contorno in contornos:
        (_, _, ancho, alto) = cv2.boundingRect(contorno)
        aspecto = ancho / float(alto)
        area_ok = area_min <= cv2.contourArea(contorno) <= area_max
        forma_ok = (1 - tolerancia_forma) <= aspecto <= (1 + tolerancia_forma)
        if area_ok and forma_ok:
            candidatas.append((np.sqrt(ancho * alto), contorno))

    return _grupo_de_tamano_similar(candidatas)


def _grupo_de_tamano_similar(candidatas, razon=1.4):
    """El grupo más numeroso cuyo tamaño varía como mucho 'razon'."""
    candidatas = sorted(candidatas, key=lambda c: c[0])
    mejor, inicio = (0, 0), 0
    for fin in range(len(candidatas)):
        while candidatas[fin][0] > candidatas[inicio][0] * razon:
            inicio += 1
        if fin + 1 - inicio > mejor[1] - mejor[0]:
            mejor = (inicio, fin + 1)
    return [contorno for _, contorno in candidatas[mejor[0]:mejor[1]]]


def radio_tipico(contornos):
    """Radio mediano, en píxeles, de un conjunto de burbujas."""
    lados = [np.sqrt(w * h) for _, _, w, h in map(cv2.boundingRect, contornos)]
    return float(np.median(lados)) / 2
