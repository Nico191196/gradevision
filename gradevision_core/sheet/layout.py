"""
Geometría de la hoja de respuestas de GradeVision, en milímetros sobre A4.

Es la única fuente de verdad: el PDF que se imprime y el lector que
interpreta la foto usan estas mismas coordenadas.
"""
import math

ANCHO, ALTO = 210.0, 297.0

MARCA = 14.0          # lado de cada marca cuadrada de esquina
MARGEN = 10.0         # distancia de la marca al borde de la hoja
RADIO = 2.6           # radio de cada burbuja
PASO_OPCION = 7.0     # distancia entre opciones de una misma pregunta
ANCHO_NUMERO = 9.0    # lugar para el número de pregunta
SEPARACION = 8.0      # mínimo entre columnas de preguntas

# Marca chica que identifica al alumno en las hojas impresas con nombre
MARCA_ALUMNO = (166.0, 11.0, 12.0)  # x, y, lado
NUMEROS_ALUMNO = 1000

LARGO_CODIGO = 5
# Lo único que se conserva de la foto (mm): el código y los círculos. El
# resto se tapa, por si alguien escribió su nombre igual.
ZONA_CODIGO = (12.0, 28.5, 104.0, 41.5)      # x0, y0, x1, y1
ZONA_RESPUESTAS = (10.0, 56.0, 200.0, 270.0)

ZONA_X = (14.0, 196.0)
ZONA_Y = (60.0, 266.0)
FILAS_COMODAS, FILAS_MAXIMAS = 25, 29

OPCIONES_MIN, OPCIONES_MAX = 2, 6
CODIGOS = 250         # cantidad de códigos de hoja distintos (ver scanner/markers.py)


def _ancho_columna(opciones):
    return ANCHO_NUMERO + (opciones - 1) * PASO_OPCION + 2 * RADIO


def maximo_preguntas(opciones):
    ancho = ZONA_X[1] - ZONA_X[0]
    columnas = int((ancho + SEPARACION) // (_ancho_columna(opciones) + SEPARACION))
    return min(100, columnas * FILAS_MAXIMAS)


def validar(preguntas, opciones):
    if not OPCIONES_MIN <= opciones <= OPCIONES_MAX:
        raise ValueError(f"Las opciones por pregunta tienen que ser entre {OPCIONES_MIN} y {OPCIONES_MAX}.")
    maximo = maximo_preguntas(opciones)
    if not 1 <= preguntas <= maximo:
        raise ValueError(f"Con {opciones} opciones entran entre 1 y {maximo} preguntas en la hoja.")


def posiciones_burbujas(preguntas, opciones):
    """
    Devuelve una lista con una entrada por pregunta; cada entrada es la
    lista de centros (x, y) en mm de sus opciones, de la A en adelante.
    """
    validar(preguntas, opciones)
    columna = _ancho_columna(opciones)
    ancho = ZONA_X[1] - ZONA_X[0]
    columnas_max = int((ancho + SEPARACION) // (columna + SEPARACION))
    columnas = min(columnas_max, math.ceil(preguntas / FILAS_COMODAS))
    filas = math.ceil(preguntas / columnas)
    paso_y = min(9.0, (ZONA_Y[1] - ZONA_Y[0]) / filas)
    # Las columnas se reparten centradas en la hoja
    hueco = (ancho - columnas * columna) / (columnas + 1)

    resultado = []
    for i in range(preguntas):
        c, f = divmod(i, filas)
        x0 = ZONA_X[0] + hueco + c * (columna + hueco) + ANCHO_NUMERO + RADIO
        y = ZONA_Y[0] + (f + 0.5) * paso_y
        resultado.append([(x0 + o * PASO_OPCION, y) for o in range(opciones)])
    return resultado


def esquinas_marcas():
    """
    Para cada marca (0 arriba-izq, 1 arriba-der, 2 abajo-der, 3 abajo-izq),
    sus 4 vértices en mm, en el orden en que los devuelve el detector.
    """
    izq, der = MARGEN, ANCHO - MARGEN - MARCA
    arr, aba = MARGEN, ALTO - MARGEN - MARCA
    origenes = [(izq, arr), (der, arr), (der, aba), (izq, aba)]
    m = MARCA
    return [[(x, y), (x + m, y), (x + m, y + m), (x, y + m)] for x, y in origenes]
