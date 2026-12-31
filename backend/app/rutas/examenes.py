import random
import re
import string
import unicodedata
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import obtener_db
from app.modelos import Examen, Hoja, Usuario
from app.rutas.cursos import buscar_curso, datos_alumnos
from app.seguridad import usuario_actual
from gradevision_core.export import pdf_report, xlsx_exporter
from gradevision_core.grading import grader
from gradevision_core.sheet import layout
from gradevision_core.sheet.printable import generar_hojas

router = APIRouter(prefix="/api/examenes")


class ExamenIn(BaseModel):
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    curso_id: int | None = None
    preguntas: int
    opciones: int
    clave: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, max_length=100)]
    tipo_hoja: Literal["gradevision", "propia"] = "gradevision"
    columnas: int = 1


def buscar_examen(db: Session, usuario: Usuario, examen_id: int) -> Examen:
    examen = db.scalar(select(Examen).where(Examen.id == examen_id, Examen.usuario_id == usuario.id))
    if examen is None:
        raise HTTPException(404, "Ese examen no existe.")
    return examen


def clave_como_dict(examen: Examen):
    return {i: letra for i, letra in enumerate(examen.clave, start=1)}


def calificar(examen: Examen, hoja: Hoja):
    """Resultado de una hoja con la clave actual del examen."""
    respuestas = {int(p): r for p, r in hoja.respuestas.items()}
    resultados, correctas, total, nota = grader.calificar(respuestas, clave_como_dict(examen))
    return {"resultados": resultados, "correctas": correctas, "total": total, "nota": nota}


def codigo_de_hoja(hoja: Hoja):
    return hoja.alumno.codigo if hoja.alumno else f"Sin asignar (hoja {hoja.id})"


def resumen_hoja(examen: Examen, hoja: Hoja):
    r = calificar(examen, hoja)
    dudas = set(hoja.dudas)
    tira = "".join("?" if x["pregunta"] in dudas else "1" if x["es_correcta"] else "0" for x in r["resultados"])
    return {
        "id": hoja.id, "alumno": {"id": hoja.alumno.id, "codigo": hoja.alumno.codigo} if hoja.alumno else None,
        "nota": r["nota"], "correctas": r["correctas"], "total": r["total"],
        "tira": tira, "dudas": len(dudas), "orientacion_ok": hoja.orientacion_ok,
        "creada": hoja.creada.isoformat(), "tiene_foto": hoja.tiene_foto,
    }


def _datos(examen: Examen):
    return {
        "id": examen.id, "nombre": examen.nombre, "preguntas": examen.preguntas, "opciones": examen.opciones,
        "clave": examen.clave, "tipo_hoja": examen.tipo_hoja, "columnas": examen.columnas,
        "curso": {
            "id": examen.curso.id, "nombre": examen.curso.nombre,
            "alumnos": datos_alumnos(examen.curso),
        } if examen.curso else None,
        "hojas": [resumen_hoja(examen, h) for h in examen.hojas],
    }


def _validar(datos: ExamenIn):
    letras = string.ascii_uppercase[:max(datos.opciones, 0)]
    try:
        if datos.tipo_hoja == "gradevision":
            layout.validar(datos.preguntas, datos.opciones)
        elif not (1 <= datos.preguntas <= 100 and 2 <= datos.opciones <= 6 and 1 <= datos.columnas <= 6):
            raise ValueError("Una hoja propia puede tener hasta 100 preguntas, 6 opciones y 6 columnas.")
        elif datos.preguntas % datos.columnas:
            raise ValueError(f"{datos.preguntas} preguntas no se reparten en partes iguales entre {datos.columnas} columnas.")
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    if len(datos.clave) != datos.preguntas or set(datos.clave) - set(letras):
        raise HTTPException(422, "Falta marcar la respuesta correcta en alguna pregunta.")


def _codigo_nuevo(db: Session, usuario: Usuario):
    usados = set(db.scalars(select(Examen.codigo_hoja).where(Examen.usuario_id == usuario.id)))
    libres = [c for c in range(layout.CODIGOS) if c not in usados]
    return random.choice(libres or range(layout.CODIGOS))


@router.get("/limites")
def limites(_: Usuario = Depends(usuario_actual)):
    """Máximo de preguntas de la hoja imprimible según la cantidad de opciones."""
    return {o: layout.maximo_preguntas(o) for o in range(layout.OPCIONES_MIN, layout.OPCIONES_MAX + 1)}


@router.get("")
def listar(usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    cantidades = dict(db.execute(select(Hoja.examen_id, func.count()).group_by(Hoja.examen_id)
                                 .join(Examen, Examen.id == Hoja.examen_id).where(Examen.usuario_id == usuario.id)).all())
    examenes = db.scalars(select(Examen).where(Examen.usuario_id == usuario.id).order_by(Examen.id.desc()))
    return [{"id": e.id, "nombre": e.nombre, "preguntas": e.preguntas,
             "curso": e.curso.nombre if e.curso else None, "hojas": cantidades.get(e.id, 0)} for e in examenes]


@router.post("", status_code=201)
def crear(datos: ExamenIn, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    _validar(datos)
    if datos.curso_id is not None:
        buscar_curso(db, usuario, datos.curso_id)
    examen = Examen(usuario_id=usuario.id, codigo_hoja=_codigo_nuevo(db, usuario), **datos.model_dump())
    db.add(examen)
    db.commit()
    return _datos(examen)


@router.get("/{examen_id}")
def ver(examen_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    return _datos(buscar_examen(db, usuario, examen_id))


@router.put("/{examen_id}")
def guardar(examen_id: int, datos: ExamenIn, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    _validar(datos)
    examen = buscar_examen(db, usuario, examen_id)
    if datos.curso_id is not None:
        buscar_curso(db, usuario, datos.curso_id)
    formato = ("preguntas", "opciones", "tipo_hoja", "columnas")
    cambia_formato = any(getattr(examen, c) != getattr(datos, c) for c in formato)
    if cambia_formato and examen.hojas:
        raise HTTPException(409, "Ya hay hojas corregidas: no se puede cambiar la cantidad de preguntas ni el tipo de hoja. Creá otro examen.")
    if datos.curso_id != examen.curso_id and any(h.alumno_id for h in examen.hojas):
        raise HTTPException(409, "Ya hay hojas asignadas a alumnos de este curso. Para usar otro curso, creá otro examen.")
    if cambia_formato:
        examen.codigo_hoja = _codigo_nuevo(db, usuario)  # las hojas ya impresas dejan de servir
    for campo, valor in datos.model_dump().items():
        setattr(examen, campo, valor)
    db.commit()
    db.refresh(examen)
    return _datos(examen)


@router.delete("/{examen_id}", status_code=204)
def borrar(examen_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    db.delete(buscar_examen(db, usuario, examen_id))
    db.commit()


# --- Descargas ---

def archivo(contenido: bytes, tipo: str, nombre: str, extension: str):
    limpio = re.sub(r"[^\w .-]", "", nombre).strip() or "gradevision"
    ascii_ = unicodedata.normalize("NFKD", limpio).encode("ascii", "ignore").decode() or "gradevision"
    return Response(contenido, media_type=tipo, headers={
        "Content-Disposition": f"attachment; filename=\"{ascii_}.{extension}\"; filename*=UTF-8''{quote(limpio)}.{extension}"
    })


PDF = "application/pdf"


@router.get("/{examen_id}/imprimir")
def imprimir(examen_id: int, por_alumno: bool = False,
             usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    examen = buscar_examen(db, usuario, examen_id)
    if examen.tipo_hoja != "gradevision":
        raise HTTPException(409, "Este examen usa tu propia hoja, así que no hay nada para imprimir.")
    curso = examen.curso
    alumnos = [(a.numero, a.codigo) for a in sorted(curso.alumnos, key=lambda a: a.codigo)] if curso and por_alumno else ()
    pdf = generar_hojas(examen.nombre, examen.preguntas, examen.opciones, examen.codigo_hoja,
                        curso.nombre if curso else "", alumnos)
    return archivo(pdf, PDF, f"Hojas - {examen.nombre}", "pdf")


def _hojas_ordenadas(examen: Examen):
    return sorted(examen.hojas, key=lambda h: (h.alumno is None, codigo_de_hoja(h)))


@router.get("/{examen_id}/planilla")
def planilla(examen_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    examen = buscar_examen(db, usuario, examen_id)
    hojas = [{"alumno": codigo_de_hoja(h), **calificar(examen, h)} for h in _hojas_ordenadas(examen)]
    con_hoja = {h.alumno_id for h in examen.hojas}
    ausentes = sorted(a.codigo for a in examen.curso.alumnos if a.id not in con_hoja) if examen.curso else ()
    return archivo(xlsx_exporter.generar_planilla(hojas, clave_como_dict(examen), ausentes),
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"Notas - {examen.nombre}", "xlsx")


@router.get("/{examen_id}/informes")
def informes(examen_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    examen = buscar_examen(db, usuario, examen_id)
    if not examen.hojas:
        raise HTTPException(409, "Todavía no hay hojas corregidas.")
    hojas = [{"alumno": codigo_de_hoja(h), **calificar(examen, h)} for h in _hojas_ordenadas(examen)]
    return archivo(pdf_report.generar_informes(examen.nombre, hojas), PDF, f"Informes - {examen.nombre}", "pdf")
