import hashlib
import json
import string
import zlib
from threading import BoundedSemaphore

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.db import obtener_db
from app.modelos import Alumno, Examen, Hoja, Usuario
from app.rutas.examenes import PDF, archivo, buscar_examen, calificar, codigo_de_hoja, resumen_hoja
from app.seguridad import usuario_actual
from gradevision_core import pipeline
from gradevision_core.errors import ErrorDeLectura
from gradevision_core.export import pdf_report, visual_marker

router = APIRouter(prefix="/api")

# Leer una foto usa bastante memoria: en un hosting chico, de a una por vez
_turno = BoundedSemaphore(config.LECTURAS_SIMULTANEAS)


def _template(examen: Examen):
    return {"total_preguntas": examen.preguntas, "opciones_por_pregunta": examen.opciones,
            "bloques": examen.columnas, "preguntas_por_bloque": examen.preguntas // examen.columnas}


def _aplicar_lectura(hoja: Hoja, lectura: pipeline.Lectura):
    hoja.respuestas = {str(p): r for p, r in lectura.respuestas.items()}
    hoja.dudas = lectura.dudas
    hoja.burbujas = lectura.burbujas
    hoja.radio = lectura.radio
    hoja.alto, hoja.ancho = lectura.imagen.shape[:2]
    hoja.foto = cv2.imencode(".jpg", lectura.imagen, [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes()
    hoja.tiene_foto = True


def _alumno_de_la_marca(examen: Examen, lectura: pipeline.Lectura):
    """El alumno impreso en la hoja, si es inequívoco y todavía no tiene otra."""
    if lectura.alumno is None or examen.curso is None:
        return None
    posibles = [a.id for a in examen.curso.alumnos if a.numero == lectura.alumno]
    ocupados = {h.alumno_id for h in examen.hojas}
    return posibles[0] if len(posibles) == 1 and posibles[0] not in ocupados else None


def buscar_hoja(db: Session, usuario: Usuario, hoja_id: int) -> Hoja:
    hoja = db.scalar(select(Hoja).join(Examen, Examen.id == Hoja.examen_id)
                     .where(Hoja.id == hoja_id, Examen.usuario_id == usuario.id))
    if hoja is None:
        raise HTTPException(404, "Esa hoja no existe.")
    return hoja


def _detalle(hoja: Hoja):
    examen = hoja.examen
    return {
        **resumen_hoja(examen, hoja), "examen_id": examen.id, "resultados": calificar(examen, hoja)["resultados"],
        "preguntas_con_duda": hoja.dudas, "burbujas": hoja.burbujas, "radio": hoja.radio,
        "ancho": hoja.ancho, "alto": hoja.alto,
        # Cambia al girar la hoja, para que el navegador no muestre la foto anterior
        "foto_version": zlib.crc32(json.dumps(hoja.burbujas).encode()),
    }


@router.post("/examenes/{examen_id}/hojas", status_code=201)
def corregir(examen_id: int, response: Response, foto: UploadFile = File(),
             usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    examen = buscar_examen(db, usuario, examen_id)
    contenido = foto.file.read(config.MAX_FOTO_BYTES + 1)
    if len(contenido) > config.MAX_FOTO_BYTES:
        raise HTTPException(413, "La foto pesa más de 15 MB. Sacala con menor resolución.")

    huella = hashlib.sha256(contenido).hexdigest()
    repetida = select(Hoja).where(Hoja.examen_id == examen.id, Hoja.huella == huella)
    if hoja := db.scalar(repetida):  # reintento por mala conexión, o la misma foto elegida dos veces
        response.status_code = 200
        return {**resumen_hoja(examen, hoja), "repetida": True}

    db.commit()  # libera la conexión mientras espera su turno
    try:
        with _turno:
            imagen = pipeline.abrir_imagen(contenido)
            if examen.tipo_hoja == "gradevision":
                lectura = pipeline.leer_hoja_gradevision(imagen, examen.preguntas, examen.opciones, examen.codigo_hoja)
            else:
                lectura = pipeline.leer_hoja_propia(imagen, _template(examen))
    except ErrorDeLectura as error:
        raise HTTPException(422, str(error)) from None

    hoja = Hoja(examen_id=examen.id, huella=huella, orientacion_ok=examen.tipo_hoja == "gradevision",
                alumno_id=_alumno_de_la_marca(examen, lectura))
    _aplicar_lectura(hoja, lectura)
    db.add(hoja)
    try:
        db.commit()
    except IntegrityError:  # la misma foto llegó dos veces a la vez
        db.rollback()
        hoja = db.scalar(repetida)
        if hoja is None:
            raise HTTPException(409, "El examen cambió mientras se corregía. Recargá la página.") from None
        return {**resumen_hoja(examen, hoja), "repetida": True}
    return {**resumen_hoja(examen, hoja), "repetida": False}


@router.get("/hojas/{hoja_id}")
def ver(hoja_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    return _detalle(buscar_hoja(db, usuario, hoja_id))


class CambioHoja(BaseModel):
    # Solo se modifica lo que viene en el pedido
    alumno_id: int | None = None
    respuestas: dict[int, str | None] = Field(default_factory=dict)
    confirmar: bool = False


@router.patch("/hojas/{hoja_id}")
def modificar(hoja_id: int, datos: CambioHoja, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    hoja = buscar_hoja(db, usuario, hoja_id)
    db.refresh(hoja, with_for_update=True)  # dos cambios a la vez no se pisan
    examen = hoja.examen

    if "alumno_id" in datos.model_fields_set:
        if datos.alumno_id is not None:
            alumno = db.get(Alumno, datos.alumno_id)
            if alumno is None or alumno.curso_id != examen.curso_id:
                raise HTTPException(404, "Ese alumno no está en el curso de este examen.")
        hoja.alumno_id = datos.alumno_id

    if datos.respuestas:
        letras = set(string.ascii_uppercase[:examen.opciones])
        for pregunta, respuesta in datos.respuestas.items():
            if not 1 <= pregunta <= examen.preguntas or (respuesta not in letras and respuesta not in (None, "multiple")):
                raise HTTPException(422, "Esa respuesta no es válida para este examen.")
        hoja.respuestas = {**hoja.respuestas, **{str(p): r for p, r in datos.respuestas.items()}}
        hoja.dudas = [p for p in hoja.dudas if p not in datos.respuestas]

    if datos.confirmar:
        hoja.dudas, hoja.orientacion_ok = [], True

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ese alumno ya tiene otra hoja en este examen. Cambiá o borrá la otra primero.") from None
    db.refresh(hoja)
    return _detalle(hoja)


@router.post("/hojas/{hoja_id}/girar")
def girar(hoja_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    """Relee una hoja con diseño propio que quedó al revés."""
    hoja = buscar_hoja(db, usuario, hoja_id)
    if hoja.examen.tipo_hoja != "propia" or not hoja.foto:
        raise HTTPException(409, "Esta hoja no se puede girar.")
    imagen = cv2.rotate(cv2.imdecode(np.frombuffer(hoja.foto, "uint8"), cv2.IMREAD_COLOR), cv2.ROTATE_180)
    try:
        with _turno:
            _aplicar_lectura(hoja, pipeline.leer_hoja_enderezada(imagen, _template(hoja.examen)))
    except ErrorDeLectura as error:
        raise HTTPException(422, str(error)) from None
    hoja.orientacion_ok = False
    db.commit()
    db.refresh(hoja)
    return _detalle(hoja)


@router.delete("/hojas/{hoja_id}", status_code=204)
def borrar(hoja_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    db.delete(buscar_hoja(db, usuario, hoja_id))
    db.commit()


@router.get("/hojas/{hoja_id}/foto")
def foto(hoja_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    hoja = buscar_hoja(db, usuario, hoja_id)
    if not hoja.foto:
        raise HTTPException(404, "La foto ya se borró.")
    return Response(hoja.foto, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})


@router.get("/hojas/{hoja_id}/informe")
def informe(hoja_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    hoja = buscar_hoja(db, usuario, hoja_id)
    resultado = calificar(hoja.examen, hoja)
    imagen = None
    if hoja.foto:
        base = cv2.imdecode(np.frombuffer(hoja.foto, "uint8"), cv2.IMREAD_COLOR)
        marcada = visual_marker.marcar_hoja(base, hoja.burbujas, hoja.radio, resultado["resultados"])
        imagen = cv2.imencode(".jpg", marcada, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
    codigo = codigo_de_hoja(hoja)
    pdf = pdf_report.generar_informes(hoja.examen.nombre, [{"alumno": codigo, "imagen": imagen, **resultado}])
    return archivo(pdf, PDF, f"{codigo} - {hoja.examen.nombre}", "pdf")
