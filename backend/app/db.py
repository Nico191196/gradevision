from pathlib import Path

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app import config

_url = make_url(config.DATABASE_URL)
_es_sqlite = _url.get_backend_name() == "sqlite"

if _es_sqlite:
    if _url.database:
        Path(_url.database).parent.mkdir(parents=True, exist_ok=True)
    motor = create_engine(_url, connect_args={"check_same_thread": False, "timeout": 15})

    @event.listens_for(motor, "connect")
    def _preparar_sqlite(conexion, _):
        conexion.execute("PRAGMA foreign_keys=ON")
        conexion.execute("PRAGMA journal_mode=WAL")
else:
    # Las bases gratuitas cortan las conexiones ociosas: se verifican antes de usarlas
    motor = create_engine(_url, pool_pre_ping=True, pool_recycle=240, pool_size=3, max_overflow=5)

Sesion = sessionmaker(motor, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def crear_tablas():
    from app import modelos  # noqa: F401  (registra las tablas)

    tablas = inspect(motor)
    if tablas.has_table("alumnos") and "nombre" in {c["name"] for c in tablas.get_columns("alumnos")}:
        raise SystemExit(
            "Esta base es de una versión anterior, que guardaba los nombres de los alumnos sin cifrar. "
            "Usá una base nueva (en tu computadora, borrá la carpeta datos/)."
        )
    Base.metadata.create_all(motor)


def obtener_db():
    with Sesion() as db:
        yield db
