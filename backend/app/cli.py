"""
Tareas de administración. Se corren desde la raíz del repositorio:

    python backend/gestionar.py cambiar-clave docente@escuela.edu.ar
    python backend/gestionar.py importar docente@escuela.edu.ar

Para trabajar sobre la base publicada, definir antes DATABASE_URL.
"""
import argparse
import getpass
import sys

from sqlalchemy import delete, select

from app import config
from app.db import Sesion, crear_tablas
from app.modelos import Examen, SesionWeb, Usuario
from app.seguridad import hash_clave


def cambiar_clave(db, usuario):
    nueva = getpass.getpass("Contraseña nueva: ")
    if len(nueva) < 8:
        sys.exit("Tiene que tener al menos 8 caracteres.")
    usuario.clave_hash = hash_clave(nueva)
    db.execute(delete(SesionWeb).where(SesionWeb.usuario_id == usuario.id))
    db.commit()
    print(f"Contraseña cambiada para {usuario.email}.")


def importar(db, usuario):
    """
    Copia los exámenes de assets/ (versión de terminal) a la cuenta. Las
    listas de alumnos no: los nombres solo se pueden cifrar desde la web.
    """
    from gradevision_core.grading.answer_key import cargar_clave
    from gradevision_core.templates import template_loader

    assets = config.RAIZ / "assets"
    for e in template_loader.listar_examenes_disponibles(assets / "templates", assets / "answer_keys"):
        plantilla, clave = template_loader.cargar_template(e["ruta_template"]), cargar_clave(e["ruta_clave"])
        db.add(Examen(
            usuario_id=usuario.id, nombre=e["nombre"], preguntas=plantilla["total_preguntas"],
            opciones=plantilla["opciones_por_pregunta"], columnas=plantilla["bloques"], tipo_hoja="propia",
            codigo_hoja=0, clave="".join(clave[i] for i in range(1, plantilla["total_preguntas"] + 1)).upper(),
        ))
        print(f"Examen: {e['nombre']}")
    db.commit()
    print("Las listas de alumnos cargalas desde la web, en Cursos: ahí se cifran los nombres.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("accion", choices=["cambiar-clave", "importar"])
    parser.add_argument("email")
    args = parser.parse_args()
    crear_tablas()
    with Sesion() as db:
        usuario = db.scalar(select(Usuario).where(Usuario.email == args.email.strip().lower()))
        if usuario is None:
            sys.exit("No hay ninguna cuenta con ese correo.")
        (cambiar_clave if args.accion == "cambiar-clave" else importar)(db, usuario)
