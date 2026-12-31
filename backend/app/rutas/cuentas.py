import hmac
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config, seguridad
from app.db import obtener_db
from app.modelos import SesionWeb, Usuario

router = APIRouter(prefix="/api")

Email = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
ClaveNueva = Annotated[str, StringConstraints(min_length=8, max_length=200)]
Clave = Annotated[str, StringConstraints(max_length=200)]


class Ingreso(BaseModel):
    email: Email
    clave: Clave


class Registro(BaseModel):
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    email: Email
    clave: ClaveNueva
    codigo: Annotated[str, StringConstraints(max_length=200)] = ""


class CambioClave(BaseModel):
    actual: Clave
    nueva: ClaveNueva


class BajaCuenta(BaseModel):
    clave: Clave


def _datos(usuario: Usuario):
    return {"nombre": usuario.nombre, "email": usuario.email}


def _ip(request: Request):
    return f"ip:{request.client.host if request.client else '?'}"


@router.get("/config")
def configuracion():
    return {"pide_codigo": bool(config.CODIGO_REGISTRO), "dias_fotos": config.DIAS_FOTOS}


@router.post("/registro", status_code=201)
def registrar(datos: Registro, request: Request, response: Response, db: Session = Depends(obtener_db)):
    seguridad.intentos_por_ip.verificar(_ip(request))
    seguridad.intentos_por_ip.anotar(_ip(request))
    if config.CODIGO_REGISTRO and not hmac.compare_digest(
        datos.codigo.strip().encode(), config.CODIGO_REGISTRO.encode()
    ):
        raise HTTPException(403, "El código de invitación no es correcto. Pedíselo a quien administra GradeVision.")
    usuario = Usuario(nombre=datos.nombre, email=datos.email, clave_hash=seguridad.hash_clave(datos.clave))
    db.add(usuario)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Ya hay una cuenta con ese correo. Ingresá con tu contraseña.") from None
    seguridad.abrir_sesion(db, usuario, request, response)
    return _datos(usuario)


@router.post("/ingresar")
def ingresar(datos: Ingreso, request: Request, response: Response, db: Session = Depends(obtener_db)):
    claves_limite = ((seguridad.intentos_por_cuenta, datos.email), (seguridad.intentos_por_ip, _ip(request)))
    for limitador, clave in claves_limite:
        limitador.verificar(clave)
    usuario = db.scalar(select(Usuario).where(Usuario.email == datos.email))
    correcta = seguridad.verificar_clave(datos.clave, usuario.clave_hash if usuario else seguridad.HASH_SENUELO)
    if not usuario or not correcta:
        for limitador, clave in claves_limite:
            limitador.anotar(clave)
        raise HTTPException(401, "El correo o la contraseña no son correctos.")
    seguridad.intentos_por_cuenta.olvidar(datos.email)
    seguridad.abrir_sesion(db, usuario, request, response)
    return _datos(usuario)


@router.post("/salir", status_code=204)
def salir(response: Response, db: Session = Depends(obtener_db),
          token: str | None = Cookie(default=None, alias=seguridad.COOKIE)):
    seguridad.cerrar_sesion(db, token, response)


@router.get("/yo")
def yo(usuario: Usuario = Depends(seguridad.usuario_actual)):
    return _datos(usuario)


def _confirmar_clave(usuario: Usuario, clave: str):
    limite = f"confirmar:{usuario.id}"
    seguridad.intentos_por_cuenta.verificar(limite)
    if not seguridad.verificar_clave(clave, usuario.clave_hash):
        seguridad.intentos_por_cuenta.anotar(limite)
        raise HTTPException(403, "La contraseña actual no es correcta.")


@router.post("/cuenta/clave")
def cambiar_clave(datos: CambioClave, request: Request, response: Response,
                  usuario: Usuario = Depends(seguridad.usuario_actual), db: Session = Depends(obtener_db)):
    _confirmar_clave(usuario, datos.actual)
    usuario.clave_hash = seguridad.hash_clave(datos.nueva)
    # Cierra la sesión en los demás dispositivos
    db.execute(delete(SesionWeb).where(SesionWeb.usuario_id == usuario.id))
    seguridad.abrir_sesion(db, usuario, request, response)
    return _datos(usuario)


@router.post("/cuenta/borrar", status_code=204)
def borrar_cuenta(datos: BajaCuenta, response: Response,
                  usuario: Usuario = Depends(seguridad.usuario_actual), db: Session = Depends(obtener_db)):
    _confirmar_clave(usuario, datos.clave)
    db.execute(delete(Usuario).where(Usuario.id == usuario.id))
    db.commit()
    response.delete_cookie(seguridad.COOKIE, path="/")
