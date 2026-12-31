from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, deferred, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.db import Base


def ahora():
    return datetime.now(timezone.utc)


class FechaUTC(TypeDecorator):
    """SQLite no guarda la zona horaria; esto la repone al leer."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, valor, dialecto):
        return valor.replace(tzinfo=timezone.utc) if valor and valor.tzinfo is None else valor


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    nombre: Mapped[str] = mapped_column(String(80))
    clave_hash: Mapped[str] = mapped_column(String(200))
    creado: Mapped[datetime] = mapped_column(FechaUTC, default=ahora)


class SesionWeb(Base):
    __tablename__ = "sesiones"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    vence: Mapped[datetime] = mapped_column(FechaUTC)
    usuario: Mapped[Usuario] = relationship()


class Curso(Base):
    __tablename__ = "cursos"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(80))
    alumnos: Mapped[list["Alumno"]] = relationship(
        order_by="Alumno.codigo", cascade="all, delete-orphan", passive_deletes=True
    )


class Boveda(Base):
    """
    La llave que abre los nombres de los alumnos, cerrada a su vez con la
    frase secreta del docente. El navegador la arma y la abre; el servidor
    solo la guarda y no puede leerla. Ver docs/anonimizacion.md.
    """

    __tablename__ = "bovedas"
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True)
    datos: Mapped[dict] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(default=1)


class Alumno(Base):
    """Para el servidor, un alumno es un código. No hay ninguna columna con su nombre legible."""

    __tablename__ = "alumnos"
    __table_args__ = (
        UniqueConstraint("curso_id", "codigo", name="alumno_codigo_unico"),
        UniqueConstraint("curso_id", "numero", name="alumno_numero_unico"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    curso_id: Mapped[int] = mapped_column(ForeignKey("cursos.id", ondelete="CASCADE"), index=True)
    codigo: Mapped[str] = mapped_column(String(5))         # lo que se imprime y se exporta
    numero: Mapped[int]                                    # el código en la marca que lee la cámara
    nombre_cifrado: Mapped[str | None] = mapped_column(String(600))


class Examen(Base):
    __tablename__ = "examenes"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    curso_id: Mapped[int | None] = mapped_column(ForeignKey("cursos.id", ondelete="SET NULL"), index=True)
    nombre: Mapped[str] = mapped_column(String(80))
    preguntas: Mapped[int]
    opciones: Mapped[int]
    clave: Mapped[str] = mapped_column(String(100))        # una letra por pregunta
    tipo_hoja: Mapped[str] = mapped_column(String(12))     # "gradevision" | "propia"
    columnas: Mapped[int] = mapped_column(default=1)       # solo para hoja propia
    codigo_hoja: Mapped[int]                               # va impreso en las marcas de la hoja
    creado: Mapped[datetime] = mapped_column(FechaUTC, default=ahora)
    curso: Mapped[Curso | None] = relationship()
    hojas: Mapped[list["Hoja"]] = relationship(
        order_by="Hoja.id", cascade="all, delete-orphan", passive_deletes=True
    )


class Hoja(Base):
    """
    Una hoja corregida. Se guardan las respuestas, no la nota: la nota se
    calcula siempre con la clave actual, así corregir la clave actualiza
    todas las notas.
    """

    __tablename__ = "hojas"
    __table_args__ = (
        UniqueConstraint("examen_id", "huella", name="hoja_foto_unica"),
        UniqueConstraint("examen_id", "alumno_id", name="hoja_alumno_unico"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    examen_id: Mapped[int] = mapped_column(ForeignKey("examenes.id", ondelete="CASCADE"), index=True)
    alumno_id: Mapped[int | None] = mapped_column(ForeignKey("alumnos.id", ondelete="SET NULL"), index=True)
    huella: Mapped[str] = mapped_column(String(64))        # evita cargar dos veces la misma foto
    respuestas: Mapped[dict] = mapped_column(JSON)         # {"1": "A" | null | "multiple"}
    dudas: Mapped[list] = mapped_column(JSON)              # preguntas que falta confirmar
    burbujas: Mapped[list] = mapped_column(JSON)
    radio: Mapped[float]
    ancho: Mapped[int]
    alto: Mapped[int]
    orientacion_ok: Mapped[bool]                           # en hoja propia la confirma el docente
    creada: Mapped[datetime] = mapped_column(FechaUTC, default=ahora, index=True)
    foto: Mapped[bytes | None] = deferred(mapped_column(LargeBinary))
    tiene_foto: Mapped[bool] = mapped_column(default=True)
    alumno: Mapped[Alumno | None] = relationship()
    examen: Mapped[Examen] = relationship(viewonly=True)
