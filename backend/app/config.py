"""Configuración por variables de entorno. Ver docs/despliegue.md."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _url_base():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        return f"sqlite:///{RAIZ / 'datos' / 'gradevision.db'}"
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):
            return "postgresql+psycopg://" + url.removeprefix(prefijo)
    return url


DATABASE_URL = _url_base()
# Si está definido, hay que saberlo para crear una cuenta
CODIGO_REGISTRO = os.environ.get("CODIGO_REGISTRO", "").strip()
DIAS_FOTOS = int(os.environ.get("DIAS_FOTOS", "30"))
DIAS_SESION = int(os.environ.get("DIAS_SESION", "30"))
MAX_FOTO_BYTES = 15 * 1024 * 1024
LECTURAS_SIMULTANEAS = int(os.environ.get("LECTURAS_SIMULTANEAS", "1"))
CARPETA_WEB = RAIZ / "frontend"
