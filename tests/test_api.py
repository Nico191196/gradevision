from datetime import timedelta
from io import BytesIO

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from hojas_sinteticas import como_jpg, foto, hoja_gradevision, hoja_propia
from openpyxl import load_workbook
from sqlalchemy import select, update

from app import config, seguridad
from app.db import Base, Sesion, motor
from app.main import app, limpiar
from app.modelos import Alumno, Examen, Hoja, ahora

CLAVE = "ABCDDACBAB"
RESPUESTAS = {i: letra for i, letra in enumerate(CLAVE, start=1)}


@pytest.fixture(autouse=True)
def base_limpia():
    Base.metadata.drop_all(motor)
    Base.metadata.create_all(motor)
    for limitador in (seguridad.intentos_por_cuenta, seguridad.intentos_por_ip):
        limitador._intentos.clear()


def cliente():
    return TestClient(app, headers={"X-GradeVision": "1"})


def docente(email="ana@escuela.edu.ar"):
    c = cliente()
    r = c.post("/api/registro", json={"nombre": "Ana", "email": email, "clave": "clave-segura"})
    assert r.status_code == 201, r.text
    return c


@pytest.fixture
def ana():
    return docente()


CIFRADO = "v1." + "A" * 124  # con la forma de un nombre cifrado por el navegador
BOVEDA = {"v": 1, "id": "llave-1", "vueltas": 600000, "sal": "c2Fs", "llave": "bGxhdmU="}


def crear_curso(c, *codigos):
    alumnos = [{"codigo": x, "nombre_cifrado": CIFRADO} for x in codigos]
    r = c.post("/api/cursos", json={"nombre": "5to B", "alumnos": alumnos})
    assert r.status_code == 201, r.text
    return r.json()


def numero(alumno):
    """El número que va impreso en la marca de la hoja de ese alumno."""
    with Sesion() as db:
        return db.scalar(select(Alumno.numero).where(Alumno.id == alumno["id"]))


def ref(alumno):
    return {"id": alumno["id"], "codigo": alumno["codigo"]}


def crear_examen(c, **cambios):
    datos = {"nombre": "Biología", "preguntas": 10, "opciones": 4, "clave": CLAVE, **cambios}
    r = c.post("/api/examenes", json=datos)
    assert r.status_code == 201, r.text
    return r.json()


def codigo(examen_id):
    with Sesion() as db:
        return db.scalar(select(Examen.codigo_hoja).where(Examen.id == examen_id))


def subir(c, examen, respuestas=RESPUESTAS, **opciones):
    imagen = foto(hoja_gradevision(respuestas, 10, 4, codigo(examen["id"]), **opciones))
    return c.post(f"/api/examenes/{examen['id']}/hojas", files={"foto": ("h.jpg", como_jpg(imagen))})


# --- Cuentas ---

def test_ingreso_y_salida(ana):
    assert ana.get("/api/yo").json()["nombre"] == "Ana"
    assert ana.post("/api/salir").status_code == 204
    assert ana.get("/api/yo").status_code == 401
    assert ana.post("/api/ingresar", json={"email": "ANA@escuela.edu.ar ", "clave": "clave-segura"}).status_code == 200


def test_registro_invalido(ana, monkeypatch):
    base = {"nombre": "B", "email": "b@b.com", "clave": "clave-segura"}
    c = cliente()
    assert c.post("/api/registro", json={**base, "clave": "corta"}).status_code == 422
    assert c.post("/api/registro", json={**base, "email": "ana@escuela.edu.ar"}).status_code == 409
    monkeypatch.setattr(config, "CODIGO_REGISTRO", "secreto")
    assert c.post("/api/registro", json=base).status_code == 403
    assert c.post("/api/registro", json={**base, "codigo": "secreto"}).status_code == 201


def test_limite_de_intentos(ana):
    c = cliente()
    malo = {"email": "ana@escuela.edu.ar", "clave": "incorrecta"}
    assert [c.post("/api/ingresar", json=malo).status_code for _ in range(11)] == [401] * 10 + [429]


def test_cambiar_clave_cierra_otras_sesiones(ana):
    otro = cliente()
    otro.post("/api/ingresar", json={"email": "ana@escuela.edu.ar", "clave": "clave-segura"})
    assert ana.post("/api/cuenta/clave", json={"actual": "mal", "nueva": "otra-clave-1"}).status_code == 403
    assert ana.post("/api/cuenta/clave", json={"actual": "clave-segura", "nueva": "otra-clave-1"}).status_code == 200
    assert ana.get("/api/yo").status_code == 200
    assert otro.get("/api/yo").status_code == 401


def test_borrar_cuenta_borra_todo(ana):
    subir(ana, crear_examen(ana))
    assert ana.post("/api/cuenta/borrar", json={"clave": "clave-segura"}).status_code == 204
    with Sesion() as db:
        for tabla in Base.metadata.sorted_tables:
            assert db.execute(select(tabla)).first() is None, tabla.name


# --- Seguridad ---

def test_sin_sesion_no_se_accede_a_nada():
    c = cliente()
    for ruta in ("cursos", "cursos/1", "examenes", "examenes/1", "examenes/1/planilla", "examenes/1/informes",
                 "examenes/1/imprimir", "hojas/1", "hojas/1/foto", "hojas/1/informe"):
        assert c.get(f"/api/{ruta}").status_code == 401, ruta


def test_un_docente_no_ve_ni_toca_lo_de_otro(ana):
    curso = crear_curso(ana, "K7M4X")
    examen = crear_examen(ana, curso_id=curso["id"])
    hoja = subir(ana, examen).json()
    otro = docente("beto@escuela.edu.ar")
    e, h, k = f"/api/examenes/{examen['id']}", f"/api/hojas/{hoja['id']}", f"/api/cursos/{curso['id']}"
    datos = {"nombre": "x", "preguntas": 10, "opciones": 4, "clave": CLAVE}
    pedidos = [("GET", e, None), ("PUT", e, datos), ("DELETE", e, None), ("GET", e + "/planilla", None),
               ("GET", e + "/informes", None), ("GET", e + "/imprimir", None), ("GET", h, None), ("GET", h + "/foto", None),
               ("GET", h + "/informe", None), ("PATCH", h, {"confirmar": True}), ("POST", h + "/girar", None), ("DELETE", h, None),
               ("GET", k, None), ("PUT", k, {"nombre": "x", "alumnos": []}), ("DELETE", k, None)]
    for metodo, ruta, cuerpo in pedidos:
        assert otro.request(metodo, ruta, json=cuerpo).status_code == 404, (metodo, ruta)
    assert subir(otro, examen).status_code == 404
    assert otro.post("/api/examenes", json={**datos, "curso_id": curso["id"]}).status_code == 404
    propio = crear_examen(otro)
    hoja_propia_ = subir(otro, propio).json()
    ajeno = curso["alumnos"][0]["id"]
    assert otro.patch(f"/api/hojas/{hoja_propia_['id']}", json={"alumno_id": ajeno}).status_code == 404
    assert otro.get("/api/examenes").json()[0]["hojas"] == 1


def test_pedidos_de_otro_sitio_se_rechazan(ana):
    r = ana.post("/api/cursos", json={"nombre": "x", "alumnos": []}, headers={"X-GradeVision": ""})
    assert r.status_code == 403


def test_encabezados_y_archivo_demasiado_grande(ana):
    r = ana.get("/")
    assert "GradeVision" in r.text and "default-src 'none'" in r.headers["content-security-policy"]
    examen = crear_examen(ana)
    grande = {"foto": ("h.jpg", b"0" * (config.MAX_FOTO_BYTES + 200_000))}
    assert ana.post(f"/api/examenes/{examen['id']}/hojas", files=grande).status_code == 413


def test_cookie_segura_con_https():
    c = TestClient(app, base_url="https://testserver", headers={"X-GradeVision": "1"})
    r = c.post("/api/registro", json={"nombre": "C", "email": "c@c.com", "clave": "clave-segura"})
    galleta = r.headers["set-cookie"].lower()
    assert "secure" in galleta and "httponly" in galleta and "samesite=lax" in galleta


# --- Cursos ---

def test_editar_curso_conserva_las_hojas(ana):
    curso = crear_curso(ana, "K7M4X", "C3D4F")
    examen = crear_examen(ana, curso_id=curso["id"])
    rosa = next(a for a in curso["alumnos"] if a["codigo"] == "K7M4X")
    impreso = numero(rosa)
    hoja = subir(ana, examen).json()
    ana.patch(f"/api/hojas/{hoja['id']}", json={"alumno_id": rosa["id"]})
    url = f"/api/cursos/{curso['id']}"
    r = ana.put(url, json={"nombre": "5to C", "alumnos": [ref(rosa), {"codigo": "H9J7K"}]})
    assert [a["codigo"] for a in r.json()["alumnos"]] == ["H9J7K", "K7M4X"]
    assert numero(rosa) == impreso  # las hojas ya impresas siguen sirviendo
    assert ana.get(f"/api/hojas/{hoja['id']}").json()["alumno"] == ref(rosa)
    # Un código no se puede cambiar ni repetir, tampoco entre cursos
    assert ana.put(url, json={"nombre": "x", "alumnos": [{**ref(rosa), "codigo": "P3R4T"}]}).status_code == 409
    assert ana.put(url, json={"nombre": "x", "alumnos": [{"codigo": "P3R4T"}] * 2}).status_code == 409
    assert ana.post("/api/cursos", json={"nombre": "x", "alumnos": [{"codigo": "K7M4X"}]}).status_code == 409
    assert ana.delete(url).status_code == 204
    assert ana.get(f"/api/hojas/{hoja['id']}").json()["alumno"] is None


# --- Anonimización ---

def test_un_nombre_sin_cifrar_se_rechaza(ana):
    for malo in ({"codigo": "Castro"}, {"codigo": "K7M4X", "nombre_cifrado": "Castro, Damaris"},
                 {"codigo": "K7M4X", "nombre_cifrado": "v1.Castro"}):
        assert ana.post("/api/cursos", json={"nombre": "x", "alumnos": [malo]}).status_code == 422, malo


def test_boveda(ana):
    url = "/api/boveda"
    assert ana.get(url).json() == {"datos": None, "version": 0}
    assert ana.put(url, json={"datos": BOVEDA, "version": 0}).json()["version"] == 1
    assert docente("beto@escuela.edu.ar").get(url).json()["datos"] is None
    # Cambiar la frase conserva la llave; una versión vieja no pisa a la nueva
    assert ana.put(url, json={"datos": {**BOVEDA, "sal": "b3RyYQ=="}, "version": 1}).json()["version"] == 2
    assert ana.put(url, json={"datos": BOVEDA, "version": 1}).status_code == 409
    assert ana.put(url, json={"datos": {**BOVEDA, "frase": "x"}, "version": 2}).status_code == 422
    # Otra llave dejaría los nombres ilegibles: solo se acepta si se los descarta
    curso, otra = crear_curso(ana, "K7M4X"), {**BOVEDA, "id": "llave-2"}
    assert ana.put(url, json={"datos": otra, "version": 2}).status_code == 409
    assert ana.put(url, json={"datos": otra, "version": 2, "olvidar_nombres": True}).status_code == 200
    alumno = ana.get(f"/api/cursos/{curso['id']}").json()["alumnos"][0]
    assert alumno["codigo"] == "K7M4X" and alumno["nombre_cifrado"] is None


def test_la_foto_guardada_no_tiene_encabezado(ana):
    examen = crear_examen(ana)
    hoja = hoja_gradevision(RESPUESTAS, 10, 4, codigo(examen["id"]))
    cv2.putText(hoja, "Damaris Castro", (260, 170), 0, 2, (0, 0, 0), 6)      # donde va el título
    cv2.putText(hoja, "Damaris Castro", (300, 2300), 0, 2, (0, 0, 0), 6)     # al pie
    r = ana.post(f"/api/examenes/{examen['id']}/hojas", files={"foto": ("h.jpg", como_jpg(foto(hoja)))}).json()
    assert r["nota"] == 10.0
    guardada = cv2.imdecode(np.frombuffer(ana.get(f"/api/hojas/{r['id']}/foto").content, "uint8"), cv2.IMREAD_GRAYSCALE)
    assert guardada[:165].min() > 235 and guardada[1625:].min() > 235


# --- Corrección ---

def test_corregir_revisar_y_recalcular(ana):
    examen = crear_examen(ana)
    hoja = subir(ana, examen, {**RESPUESTAS, 1: ("AB", (120, 40, 30)), 2: "C"}).json()
    assert (hoja["correctas"], hoja["nota"], hoja["dudas"], hoja["tira"]) == (8, 8.0, 1, "?011111111")
    url = f"/api/hojas/{hoja['id']}"
    assert ana.patch(url, json={"respuestas": {"1": "E"}}).status_code == 422
    r = ana.patch(url, json={"respuestas": {"1": "A"}}).json()
    assert (r["nota"], r["dudas"]) == (9.0, 0)
    # Cambiar la clave recalcula las notas ya puestas
    nueva = {"nombre": "Biología", "preguntas": 10, "opciones": 4, "clave": "AC" + CLAVE[2:]}
    assert ana.put(f"/api/examenes/{examen['id']}", json=nueva).json()["hojas"][0]["nota"] == 10.0


def test_la_misma_foto_no_se_duplica(ana):
    examen = crear_examen(ana)
    primera, segunda = subir(ana, examen), subir(ana, examen)
    assert (primera.status_code, segunda.status_code) == (201, 200)
    assert segunda.json()["repetida"] and segunda.json()["id"] == primera.json()["id"]


def test_asignacion_automatica_y_manual(ana):
    curso = crear_curso(ana, "C3D4F", "K7M4X")
    luis, rosa = curso["alumnos"]
    examen = crear_examen(ana, curso_id=curso["id"])
    a = subir(ana, examen, alumno=numero(luis)).json()
    assert a["alumno"] == ref(luis)
    # Otra hoja con el mismo código no pisa a la primera
    b = subir(ana, examen, {**RESPUESTAS, 1: "D"}, alumno=numero(luis)).json()
    assert b["alumno"] is None
    assert ana.patch(f"/api/hojas/{b['id']}", json={"alumno_id": luis["id"]}).status_code == 409
    assert ana.patch(f"/api/hojas/{b['id']}", json={"alumno_id": rosa["id"]}).json()["alumno"] == ref(rosa)
    assert ana.patch(f"/api/hojas/{b['id']}", json={"alumno_id": None}).json()["alumno"] is None


def test_foto_ilegible_devuelve_el_motivo(ana):
    examen, otro = crear_examen(ana), crear_examen(ana)
    imagen = como_jpg(foto(hoja_gradevision(RESPUESTAS, 10, 4, codigo(otro["id"]))))
    r = ana.post(f"/api/examenes/{examen['id']}/hojas", files={"foto": ("h.jpg", imagen)})
    assert r.status_code == 422 and "otro examen" in r.json()["detail"]
    r = ana.post(f"/api/examenes/{examen['id']}/hojas", files={"foto": ("h.jpg", b"basura")})
    assert r.status_code == 422 and "No se pudo abrir" in r.json()["detail"]


def test_hoja_propia_al_reves_se_gira(ana):
    clave = "".join("ABCDDACB"[i % 8] for i in range(30))
    examen = crear_examen(ana, preguntas=30, clave=clave, tipo_hoja="propia", columnas=2)
    hoja = hoja_propia({i: letra for i, letra in enumerate(clave, start=1)})
    r = ana.post(f"/api/examenes/{examen['id']}/hojas", files={"foto": ("h.jpg", como_jpg(foto(hoja, giro=180)))}).json()
    assert r["nota"] < 10 and not r["orientacion_ok"]
    antes = ana.get(f"/api/hojas/{r['id']}").json()["foto_version"]
    girada = ana.post(f"/api/hojas/{r['id']}/girar").json()
    assert girada["foto_version"] != antes
    assert girada["nota"] == 10.0 and not girada["orientacion_ok"]
    assert ana.patch(f"/api/hojas/{r['id']}", json={"confirmar": True}).json()["orientacion_ok"]


def test_examen_invalido_o_con_hojas(ana):
    base = {"nombre": "x", "preguntas": 10, "opciones": 4, "clave": CLAVE}
    for mal in ({"clave": "ABC"}, {"clave": "ABCDDACBAF"}, {"preguntas": 0}, {"opciones": 9}, {"preguntas": 500},
                {"nombre": " "}, {"tipo_hoja": "propia", "columnas": 3}):
        assert ana.post("/api/examenes", json={**base, **mal}).status_code == 422, mal
    examen = crear_examen(ana)
    subir(ana, examen)
    cambio = {**base, "preguntas": 9, "clave": CLAVE[:9]}
    assert ana.put(f"/api/examenes/{examen['id']}", json=cambio).status_code == 409


def test_cambiar_el_formato_invalida_las_hojas_impresas(ana):
    examen = crear_examen(ana)
    antes = codigo(examen["id"])
    ana.put(f"/api/examenes/{examen['id']}", json={"nombre": "x", "preguntas": 9, "opciones": 4, "clave": CLAVE[:9]})
    assert codigo(examen["id"]) != antes


def test_descargas(ana):
    curso = crear_curso(ana, "C3D4F", "K7M4X", "P3R4T")
    examen = crear_examen(ana, nombre="Año 5º/B", curso_id=curso["id"])
    primero = curso["alumnos"][0]
    hoja = subir(ana, examen, alumno=numero(primero)).json()
    e = f"/api/examenes/{examen['id']}"
    for ruta in (f"{e}/imprimir", f"{e}/imprimir?por_alumno=true", f"{e}/informes", f"/api/hojas/{hoja['id']}/informe"):
        r = ana.get(ruta)
        assert r.status_code == 200 and r.content.startswith(b"%PDF"), ruta
    notas = load_workbook(BytesIO(ana.get(f"{e}/planilla").content))["Notas"]
    assert notas["A2"].value == "C3D4F" and notas["A2"].data_type == "s"
    assert notas["B2"].value == 10 and notas["B3"].value == "Sin hoja"


def test_las_fotos_vencen_y_las_notas_quedan(ana):
    hoja = subir(ana, crear_examen(ana)).json()
    limpiar()
    assert ana.get(f"/api/hojas/{hoja['id']}/foto").headers["content-type"] == "image/jpeg"
    with Sesion() as db:
        db.execute(update(Hoja).values(creada=ahora() - timedelta(days=config.DIAS_FOTOS + 1)))
        db.commit()
    limpiar()
    assert ana.get(f"/api/hojas/{hoja['id']}/foto").status_code == 404
    detalle = ana.get(f"/api/hojas/{hoja['id']}").json()
    assert detalle["nota"] == 10.0 and not detalle["tiene_foto"]
    assert ana.get(f"/api/hojas/{hoja['id']}/informe").status_code == 200
