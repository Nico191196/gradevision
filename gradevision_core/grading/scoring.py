"""
Decide qué marcó el alumno en cada pregunta.

Cada burbuja se mide contra el papel que tiene alrededor, así una sombra
sobre parte de la hoja no cambia el resultado. Lo que no es claro no se
adivina: se informa como duda para que el docente lo confirme.
"""
import string

import cv2
import numpy as np

MARCADA = 0.22   # desde acá, la burbuja cuenta como marcada
VACIA = 0.10     # hasta acá, cuenta como vacía. En el medio: duda


def medir_rellenos(gris, centros, radio, sectores=8):
    """
    Qué tan oscuro es el interior de cada burbuja respecto del papel que
    la rodea: 0 = igual que el papel, 1 = negro.

    Se compara por sectores (como porciones de una pizza): si el borde de
    una sombra cruza la burbuja, cada porción se mide contra el papel que
    tiene de su mismo lado.
    """
    borde = int(np.ceil(radio * 1.6)) + 1
    ampliada = cv2.copyMakeBorder(gris, borde, borde, borde, borde, cv2.BORDER_REPLICATE)
    lado = 2 * borde + 1
    zonas = np.stack([ampliada[y:y + lado, x:x + lado] for x, y in np.rint(centros).astype(int)]).astype("float32")

    yy, xx = np.mgrid[-borde:borde + 1, -borde:borde + 1]
    distancia = np.hypot(xx, yy)
    sector = ((np.arctan2(yy, xx) + np.pi) / (2 * np.pi) * sectores).astype(int) % sectores
    interior = distancia <= radio * 0.68
    alrededor = (distancia >= radio * 1.22) & (distancia <= radio * 1.55)

    relleno = np.zeros(len(zonas))
    for s in range(sectores):
        papel = np.percentile(zonas[:, alrededor & (sector == s)], 75, axis=1)
        dentro = zonas[:, interior & (sector == s)].mean(axis=1)
        relleno += 1 - dentro / np.maximum(papel, 1)
    return np.clip(relleno / sectores, 0, 1)


def clasificar(rellenos):
    """
    rellenos: relleno de cada opción de una pregunta, sin el nivel base.
    Devuelve (respuesta, hay_duda); la respuesta es una letra, None (en
    blanco) o "multiple".
    """
    letras = string.ascii_uppercase
    marcadas = [i for i, r in enumerate(rellenos) if r >= MARCADA]
    dudosas = [i for i, r in enumerate(rellenos) if VACIA < r < MARCADA]

    if len(marcadas) > 1:
        return "multiple", True
    if len(marcadas) == 1:
        return letras[marcadas[0]], bool(dudosas)
    if len(dudosas) == 1:
        return letras[dudosas[0]], True
    return None, bool(dudosas)


def leer_respuestas(imagen_gris, burbujas, radio):
    """
    burbujas: por pregunta, los centros (x, y) en píxeles de sus opciones.
    Devuelve ({pregunta: respuesta}, [preguntas con duda]).
    """
    gris = cv2.GaussianBlur(imagen_gris, (3, 3), 0)
    medidas = medir_rellenos(gris, [c for fila in burbujas for c in fila], radio).reshape(len(burbujas), -1)

    # Una burbuja vacía no mide 0: tiene una letra impresa adentro. Ese
    # nivel base sale de las burbujas más claras de la propia hoja. Se
    # limita para que una hoja con todo marcado no se lea como vacía.
    base = min(float(np.percentile(medidas, 15)), 0.15)

    respuestas, dudas = {}, []
    for numero, fila in enumerate(medidas, start=1):
        respuesta, duda = clasificar([m - base for m in fila])
        respuestas[numero] = respuesta
        if duda:
            dudas.append(numero)
    return respuestas, dudas
