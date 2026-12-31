import numpy as np
import pytest
from hojas_sinteticas import como_jpg, foto, hoja_gradevision, hoja_propia

from gradevision_core import pipeline
from gradevision_core.errors import ErrorDeLectura
from gradevision_core.sheet import layout
from gradevision_core.sheet.printable import generar_hojas

CLAVE = {i: "ABCDDACB"[i % 8] for i in range(1, 31)}
TEMPLATE = {"total_preguntas": 30, "opciones_por_pregunta": 4, "bloques": 2, "preguntas_por_bloque": 15}


def leer(imagen, codigo=37):
    return pipeline.leer_hoja_gradevision(imagen, 30, 4, codigo)


@pytest.mark.parametrize("condiciones", [
    {}, {"giro": 90}, {"giro": 180}, {"giro": 270}, {"ancho": 700}, {"ancho": 3500},
    {"curva_mm": 3},
])
def test_lee_la_hoja_en_condiciones_reales(condiciones):
    lectura = leer(foto(hoja_gradevision(CLAVE), **condiciones))
    assert lectura.respuestas == CLAVE
    assert lectura.dudas == []


def test_el_borde_de_una_sombra_no_cambia_las_respuestas():
    lectura = leer(foto(hoja_gradevision(CLAVE), sombra=True))
    assert lectura.respuestas == CLAVE
    assert len(lectura.dudas) <= 3  # a lo sumo pide confirmar alguna


@pytest.mark.parametrize("preguntas, opciones", [(1, 2), (100, 4), (layout.maximo_preguntas(6), 6)])
def test_lee_todos_los_tamanos(preguntas, opciones):
    respuestas = {i: "ABCDEF"[i % opciones] for i in range(1, preguntas + 1)}
    imagen = foto(hoja_gradevision(respuestas, preguntas, opciones), ancho=2000)
    assert pipeline.leer_hoja_gradevision(imagen, preguntas, opciones, 37).respuestas == respuestas


def test_blancos_dobles_y_tenues():
    marcas = {**CLAVE, 1: "", 2: ("AB", (120, 40, 30)), 3: ("C", (205, 205, 205))}
    lectura = leer(foto(hoja_gradevision(marcas)))
    assert lectura.respuestas == {**CLAVE, 1: None, 2: "multiple", 3: "C"}
    assert lectura.dudas == [2, 3]


def test_hoja_toda_en_blanco_y_toda_marcada():
    assert set(leer(foto(hoja_gradevision({}))).respuestas.values()) == {None}
    todas = {i: "ABCD" for i in range(1, 31)}
    assert set(leer(foto(hoja_gradevision(todas))).respuestas.values()) == {"multiple"}


def test_marca_de_alumno():
    assert leer(foto(hoja_gradevision(CLAVE, alumno=431), giro=180)).alumno == 431
    assert leer(foto(hoja_gradevision(CLAVE))).alumno is None


def test_papel_muy_curvado_se_rechaza_en_vez_de_leer_mal():
    with pytest.raises(ErrorDeLectura, match="plana"):
        leer(foto(hoja_gradevision(CLAVE), curva_mm=8))


def test_hoja_de_otro_examen_se_rechaza():
    with pytest.raises(ErrorDeLectura, match="otro examen"):
        leer(foto(hoja_gradevision(CLAVE, codigo=12)))


def test_marca_tapada_dice_cual_falta():
    hoja = hoja_gradevision(CLAVE)
    hoja[-300:, -300:] = 245
    with pytest.raises(ErrorDeLectura, match="abajo a la derecha"):
        leer(foto(hoja))


@pytest.mark.parametrize("contenido", [b"", b"no soy una foto", como_jpg(np.zeros((40, 40, 3), np.uint8))[:60]])
def test_archivo_que_no_es_una_foto(contenido):
    with pytest.raises(ErrorDeLectura):
        pipeline.abrir_imagen(contenido)


@pytest.mark.parametrize("ancho", [700, 1300, 3000])
@pytest.mark.parametrize("radio", [10, 14, 20])
def test_hoja_propia_no_depende_de_la_resolucion(radio, ancho):
    assert pipeline.leer_hoja_propia(foto(hoja_propia(CLAVE, radio=radio), ancho=ancho), TEMPLATE).respuestas == CLAVE


@pytest.mark.parametrize("imagen", [
    np.full((900, 700, 3), 120, np.uint8),
    np.random.default_rng(1).integers(90, 150, (900, 700, 3), dtype=np.uint8),
])
def test_foto_sin_hoja_da_un_error_claro(imagen):
    with pytest.raises(ErrorDeLectura):
        pipeline.leer_hoja_propia(imagen, TEMPLATE)
    with pytest.raises(ErrorDeLectura):
        leer(imagen)


def test_las_burbujas_entran_en_la_hoja():
    for opciones in range(layout.OPCIONES_MIN, layout.OPCIONES_MAX + 1):
        for preguntas in (1, 26, layout.maximo_preguntas(opciones)):
            centros = [c for fila in layout.posiciones_burbujas(preguntas, opciones) for c in fila]
            assert len(set(centros)) == preguntas * opciones
            assert all(14 <= x <= 196 and 60 <= y <= 266 for x, y in centros)


def test_pdf_para_imprimir():
    pdf = generar_hojas("Biología <4º>", 30, 4, 37, "5to año", [(1, "K7M4X"), (2, "C3D4F")])
    assert pdf.startswith(b"%PDF") and b"/Count 2" in pdf
