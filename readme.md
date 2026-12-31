# GradeVision

Corrige exámenes de opción múltiple con la cámara del celular. Se usa desde el navegador, sin instalar nada.

1. Creás el examen y marcás las respuestas correctas.
2. Subís el listado de alumnos y cada uno recibe un código. Imprimís las hojas con ese código.
3. Les sacás una foto. GradeVision las lee, las asigna y pone la nota.
4. Confirmás las respuestas dudosas y descargás las notas en Excel o PDF.

También lee hojas con diseño propio, con círculos para rellenar.

## Publicarlo

Paso a paso en [docs/despliegue.md](docs/despliegue.md).

## Probarlo en tu computadora

Hace falta Python 3.12 o más nuevo.

```
python -m venv venv
.\venv\Scripts\activate
pip install -e ".[dev,backend]"
uvicorn app.main:app --app-dir backend --reload
```

Abrí http://localhost:8000. Los datos quedan en `datos/`, fuera de Git.

## Tests

```
pytest
```

Dibujan hojas y fotos con respuestas conocidas, así que no usan datos de alumnos. GitHub los corre en cada cambio, con SQLite y con Postgres.

## Más información

- [Anonimización](docs/anonimizacion.md): cómo se protegen los nombres de los alumnos.
- [Arquitectura](docs/arquitectura.md): cómo está armado y por qué.
- [Requisitos de negocio](docs/requisitos_negocio.md), [requisitos técnicos](docs/requisitos_tecnicos.md) y [roadmap](docs/roadmap.md): el plan original.
- La versión de terminal (`crear_examen.py` y `main.py`) sigue funcionando para hojas con diseño propio.
