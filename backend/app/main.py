import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, update

from app import config
from app.db import Sesion, crear_tablas
from app.modelos import Hoja, SesionWeb, ahora
from app.rutas import boveda, cuentas, cursos, examenes, hojas

log = logging.getLogger("uvicorn.error")
CADA_CUANTO_LIMPIAR = 6 * 60 * 60


def limpiar():
    """Borra las fotos vencidas (las notas quedan) y las sesiones terminadas."""
    with Sesion() as db:
        limite = ahora() - timedelta(days=config.DIAS_FOTOS)
        borradas = db.execute(update(Hoja).where(Hoja.creada < limite, Hoja.tiene_foto)
                              .values(foto=None, tiene_foto=False)).rowcount
        db.execute(delete(SesionWeb).where(SesionWeb.vence < ahora()))
        db.commit()
    if borradas:
        log.info("Se borraron %s fotos con más de %s días", borradas, config.DIAS_FOTOS)


async def _limpiar_siempre():
    while True:
        try:
            await asyncio.to_thread(limpiar)
        except Exception:
            log.exception("Falló la limpieza de fotos; se reintenta más tarde")
        await asyncio.sleep(CADA_CUANTO_LIMPIAR)


@asynccontextmanager
async def _vida(_: FastAPI):
    crear_tablas()
    tarea = asyncio.create_task(_limpiar_siempre())
    yield
    tarea.cancel()


app = FastAPI(title="GradeVision", lifespan=_vida, docs_url=None, redoc_url=None, openapi_url=None)

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' blob: data:; "
       "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


@app.middleware("http")
async def _proteger(request: Request, siguiente):
    es_api = request.url.path.startswith("/api/")
    if es_api and request.method not in ("GET", "HEAD"):
        # Otro sitio no puede mandar este encabezado: evita pedidos falsificados (CSRF)
        if request.headers.get("x-gradevision") != "1":
            return JSONResponse({"detail": "Pedido no permitido."}, 403)
        tamano = request.headers.get("content-length", "")
        if not tamano.isdigit() or int(tamano) > config.MAX_FOTO_BYTES + 100_000:
            if tamano or "transfer-encoding" in request.headers:
                return JSONResponse({"detail": "El archivo es demasiado grande."}, 413)
    respuesta = await siguiente(request)
    respuesta.headers["Content-Security-Policy"] = CSP
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["Referrer-Policy"] = "same-origin"
    if request.url.scheme == "https":
        respuesta.headers["Strict-Transport-Security"] = "max-age=31536000"
    es_fuente = request.url.path.startswith("/fuentes/")
    respuesta.headers.setdefault("Cache-Control", "no-store" if es_api else "max-age=31536000" if es_fuente else "no-cache")
    return respuesta


@app.exception_handler(RequestValidationError)
async def _datos_invalidos(_: Request, error: RequestValidationError):
    campo = str(error.errors()[0]["loc"][-1])
    mensajes = {
        "email": "Revisá el correo: tiene que ser como nombre@ejemplo.com.",
        "clave": "La contraseña tiene que tener al menos 8 caracteres.",
        "nueva": "La contraseña nueva tiene que tener al menos 8 caracteres.",
        "nombre": "Falta el nombre, o tiene más de 80 letras.",
        "alumnos": "Un curso puede tener hasta 200 alumnos.",
        "nombre_cifrado": "Los nombres tienen que llegar cifrados. Recargá la página y probá de nuevo.",
    }
    return JSONResponse({"detail": mensajes.get(campo, "Hay un dato que falta o no es válido.")}, 422)


@app.get("/health")
def salud():
    # No consulta la base a propósito: el hosting llama seguido a esta ruta
    # y mantendría despierta una base gratuita que cobra por hora de uso.
    return {"status": "ok"}


for modulo in (boveda, cuentas, cursos, examenes, hojas):
    app.include_router(modulo.router)
app.mount("/", StaticFiles(directory=config.CARPETA_WEB, html=True), name="web")
