import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta
from threading import Lock

from fastapi import Cookie, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app import config
from app.db import obtener_db
from app.modelos import SesionWeb, Usuario, ahora

COOKIE = "gv_sesion"
_N, _R, _P = 2**14, 8, 1


def hash_clave(clave: str) -> str:
    sal = secrets.token_bytes(16)
    derivada = hashlib.scrypt(clave.encode(), salt=sal, n=_N, r=_R, p=_P)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${derivada.hex()}"


def verificar_clave(clave: str, guardada: str) -> bool:
    _, n, r, p, sal, esperada = guardada.split("$")
    derivada = hashlib.scrypt(clave.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p))
    return hmac.compare_digest(derivada.hex(), esperada)


# Se verifica contra esto cuando el correo no existe, para que la demora
# de la respuesta no revele qué correos tienen cuenta.
HASH_SENUELO = hash_clave(secrets.token_hex(16))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def abrir_sesion(db: Session, usuario: Usuario, request: Request, response: Response):
    token = secrets.token_urlsafe(32)
    duracion = timedelta(days=config.DIAS_SESION)
    db.add(SesionWeb(token_hash=_hash_token(token), usuario_id=usuario.id, vence=ahora() + duracion))
    db.commit()
    response.set_cookie(
        COOKIE, token, max_age=int(duracion.total_seconds()), httponly=True, samesite="lax",
        secure=request.url.scheme == "https", path="/",
    )


def cerrar_sesion(db: Session, token: str | None, response: Response):
    if token and (sesion := db.get(SesionWeb, _hash_token(token))):
        db.delete(sesion)
        db.commit()
    response.delete_cookie(COOKIE, path="/")


def usuario_actual(
    db: Session = Depends(obtener_db), token: str | None = Cookie(default=None, alias=COOKIE)
) -> Usuario:
    sesion = db.get(SesionWeb, _hash_token(token)) if token else None
    if sesion is None or sesion.vence < ahora():
        raise HTTPException(401, "Tu sesión terminó. Ingresá de nuevo.")
    return sesion.usuario


class Limitador:
    """Cuenta intentos en memoria; alcanza porque la app corre en un solo proceso."""

    def __init__(self, maximo: int, segundos: int):
        self.maximo, self.segundos = maximo, segundos
        self._intentos: dict[str, deque] = defaultdict(deque)
        self._candado = Lock()

    def _limpiar(self, momento):
        for clave in list(self._intentos):
            intentos = self._intentos[clave]
            while intentos and intentos[0] < momento - self.segundos:
                intentos.popleft()
            if not intentos:
                del self._intentos[clave]

    def verificar(self, clave: str):
        with self._candado:
            self._limpiar(time.monotonic())
            if len(self._intentos.get(clave, ())) >= self.maximo:
                raise HTTPException(429, "Demasiados intentos. Esperá 15 minutos y probá de nuevo.")

    def anotar(self, clave: str):
        with self._candado:
            self._intentos[clave].append(time.monotonic())

    def olvidar(self, clave: str):
        with self._candado:
            self._intentos.pop(clave, None)


intentos_por_cuenta = Limitador(10, 15 * 60)
intentos_por_ip = Limitador(60, 15 * 60)
