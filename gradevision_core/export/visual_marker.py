import string

import cv2

VERDE, ROJO, AMARILLO = (74, 128, 20), (30, 40, 200), (0, 180, 240)  # BGR


def marcar_hoja(hoja, burbujas, radio, resultados):
    """
    Devuelve una copia de la hoja enderezada con la corrección dibujada:
    verde = acierto, rojo = lo que marcó mal, amarillo = la correcta que
    no marcó.

    burbujas: por pregunta, centro (x, y) de cada opción.
    resultados: la lista que devuelve grader.calificar.
    """
    marcada = hoja.copy()
    grosor = max(2, round(radio / 5))

    def circulo(pregunta, letra, color):
        x, y = burbujas[pregunta - 1][string.ascii_uppercase.index(letra)]
        cv2.circle(marcada, (round(x), round(y)), round(radio * 1.35), color, grosor, cv2.LINE_AA)

    for r in resultados:
        if r["es_correcta"]:
            circulo(r["pregunta"], r["marcada"], VERDE)
            continue
        if r["marcada"] not in (None, "multiple"):
            circulo(r["pregunta"], r["marcada"], ROJO)
        circulo(r["pregunta"], r["correcta"], AMARILLO)
    return marcada
