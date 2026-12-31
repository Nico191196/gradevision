import random
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import obtener_db
from app.modelos import Alumno, Curso, Usuario
from app.seguridad import usuario_actual
from gradevision_core.sheet import layout

router = APIRouter(prefix="/api/cursos")
Nombre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
# Sin vocales ni caracteres que se confunden entre sí (0/O, 1/I, 5/S, 8/B...)
Codigo = Annotated[str, StringConstraints(pattern=r"^[CDFHJKMNPRTVWXY34679]{5}$")]
# Rechaza cualquier cosa que no tenga forma de texto cifrado, como un nombre suelto
Cifrado = Annotated[str, StringConstraints(pattern=r"^v1\.[A-Za-z0-9+/]{100,580}={0,2}$")]


class AlumnoIn(BaseModel):
    id: int | None = None
    codigo: Codigo
    nombre_cifrado: Cifrado | None = None


class CursoIn(BaseModel):
    nombre: Nombre
    alumnos: list[AlumnoIn] = Field(max_length=200)


def buscar_curso(db: Session, usuario: Usuario, curso_id: int) -> Curso:
    curso = db.scalar(select(Curso).where(Curso.id == curso_id, Curso.usuario_id == usuario.id))
    if curso is None:
        raise HTTPException(404, "Ese curso no existe.")
    return curso


def datos_alumnos(curso: Curso):
    return [{"id": a.id, "codigo": a.codigo, "nombre_cifrado": a.nombre_cifrado}
            for a in sorted(curso.alumnos, key=lambda a: a.codigo)]


def _datos(curso: Curso):
    return {"id": curso.id, "nombre": curso.nombre, "alumnos": datos_alumnos(curso)}


def _verificar_codigos(db: Session, usuario: Usuario, alumnos: list[AlumnoIn], curso_id: int | None = None):
    codigos = [a.codigo for a in alumnos]
    en_otro_curso = db.scalar(
        select(func.count()).select_from(Alumno).join(Curso, Curso.id == Alumno.curso_id)
        .where(Curso.usuario_id == usuario.id, Curso.id != (curso_id or 0), Alumno.codigo.in_(codigos))
    )
    if en_otro_curso or len(set(codigos)) != len(codigos):
        raise HTTPException(409, "Un código salió repetido. Tocá Guardar otra vez para generar otros.")


def _alumnos_nuevos(entradas: list[AlumnoIn], numeros_usados: set[int]):
    libres = random.sample([n for n in range(layout.NUMEROS_ALUMNO) if n not in numeros_usados], len(entradas))
    return [Alumno(codigo=a.codigo, numero=n, nombre_cifrado=a.nombre_cifrado) for a, n in zip(entradas, libres)]


@router.get("")
def listar(usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    filas = db.execute(
        select(Curso.id, Curso.nombre, func.count(Alumno.id)).outerjoin(Alumno, Alumno.curso_id == Curso.id)
        .where(Curso.usuario_id == usuario.id).group_by(Curso.id, Curso.nombre).order_by(Curso.nombre)
    )
    return [{"id": i, "nombre": n, "alumnos": c} for i, n, c in filas]


@router.post("", status_code=201)
def crear(datos: CursoIn, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    _verificar_codigos(db, usuario, datos.alumnos)
    curso = Curso(usuario_id=usuario.id, nombre=datos.nombre, alumnos=_alumnos_nuevos(datos.alumnos, set()))
    db.add(curso)
    db.commit()
    return _datos(curso)


@router.get("/{curso_id}")
def ver(curso_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    return _datos(buscar_curso(db, usuario, curso_id))


@router.put("/{curso_id}")
def guardar(curso_id: int, datos: CursoIn, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    """
    Reemplaza la lista: los alumnos con id se conservan (con su código y
    sus hojas), el resto se crea o se borra.
    """
    curso = buscar_curso(db, usuario, curso_id)
    _verificar_codigos(db, usuario, datos.alumnos, curso.id)
    actuales = {a.id: a for a in curso.alumnos}
    numeros = {a.numero for a in curso.alumnos}
    conservados = []
    for a in datos.alumnos:
        if a.id is None:
            continue
        alumno = actuales.pop(a.id, None)
        if alumno is None or alumno.codigo != a.codigo:
            raise HTTPException(409, "La lista cambió en otro dispositivo. Recargá la página y probá de nuevo.")
        alumno.nombre_cifrado = a.nombre_cifrado
        conservados.append(alumno)
    nuevos = _alumnos_nuevos([a for a in datos.alumnos if a.id is None], numeros)
    curso.nombre, curso.alumnos = datos.nombre, conservados + nuevos
    db.commit()
    return _datos(curso)


@router.delete("/{curso_id}", status_code=204)
def borrar(curso_id: int, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    db.delete(buscar_curso(db, usuario, curso_id))
    db.commit()
