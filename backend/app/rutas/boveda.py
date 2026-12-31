"""Guarda la bóveda cifrada de cada docente. Ver docs/anonimizacion.md."""
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import obtener_db
from app.modelos import Alumno, Boveda, Curso, Usuario
from app.seguridad import usuario_actual

router = APIRouter(prefix="/api/boveda")
CAMPOS = {"v", "id", "vueltas", "sal", "llave"}


class BovedaIn(BaseModel):
    datos: dict[str, Any]
    version: int                   # la que reemplaza; 0 si es la primera
    olvidar_nombres: bool = False  # frase olvidada: los nombres viejos ya no se pueden abrir


def _datos(boveda: Boveda | None):
    return {"datos": boveda.datos, "version": boveda.version} if boveda else {"datos": None, "version": 0}


@router.get("")
def ver(usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    return _datos(db.get(Boveda, usuario.id))


@router.put("")
def guardar(entrada: BovedaIn, usuario: Usuario = Depends(usuario_actual), db: Session = Depends(obtener_db)):
    if set(entrada.datos) != CAMPOS or len(json.dumps(entrada.datos)) > 1000:
        raise HTTPException(422, "La frase secreta no se pudo guardar. Recargá la página y probá de nuevo.")
    cambio = HTTPException(409, "La frase secreta cambió en otro dispositivo. Recargá la página y probá de nuevo.")
    boveda = db.get(Boveda, usuario.id, with_for_update=True)
    if entrada.version != (boveda.version if boveda else 0):
        raise cambio
    if boveda is None:
        boveda = Boveda(usuario_id=usuario.id, datos=entrada.datos, version=1)
        db.add(boveda)
    else:
        # Otra llave sin olvidar los nombres los dejaría ilegibles para siempre
        if boveda.datos["id"] != entrada.datos["id"] and not entrada.olvidar_nombres:
            raise cambio
        boveda.datos, boveda.version = entrada.datos, boveda.version + 1
    if entrada.olvidar_nombres:
        cursos = select(Curso.id).where(Curso.usuario_id == usuario.id)
        db.execute(update(Alumno).where(Alumno.curso_id.in_(cursos)).values(nombre_cifrado=None))
    try:
        db.commit()
    except IntegrityError:
        raise cambio from None
    return _datos(boveda)
