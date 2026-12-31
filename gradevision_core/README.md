# gradevision_core

Motor de visión por computadora y calificación de exámenes de opción múltiple, usado por el proyecto GradeVision. Este paquete es agnóstico de interfaz (no sabe nada de terminal, web, ni base de datos) — solo procesa imágenes y calcula resultados.

## Instalación (desde otro proyecto)

Con el entorno virtual del proyecto que lo va a usar activado, parado en la raíz de GradeVision (donde está `pyproject.toml`): 

pip install -e /ruta/a/Gradevision

O, si el proyecto que lo consume vive en una subcarpeta del mismo repositorio (como será el caso de `backend/`):

pip install -e ../..

## Uso básico

```python
from gradevision_core import pipeline
from gradevision_core.errors import ErrorDeLectura
from gradevision_core.grading import grader

with open("foto.jpg", "rb") as archivo:
    imagen = pipeline.abrir_imagen(archivo.read())

try:
    # Hoja impresa desde GradeVision (30 preguntas, 4 opciones, código 37)
    lectura = pipeline.leer_hoja_gradevision(imagen, 30, 4, 37)
except ErrorDeLectura as error:
    print(error)  # mensaje listo para mostrarle al docente
else:
    clave = {1: "A", 2: "C"}  # una letra por pregunta
    resultados, correctas, total, nota = grader.calificar(lectura.respuestas, clave)
    print(nota, "revisar:", lectura.dudas)
```

Para hojas con diseño propio: `pipeline.leer_hoja_propia(imagen, template)`.

Para el flujo completo de principio a fin, ver `main.py` en la raíz del repositorio — es el ejemplo de referencia de cómo se conectan todos los módulos.

## Estructura de módulos

| Módulo | Responsabilidad |
|---|---|
| `pipeline` | Punto de entrada: de una foto a las respuestas |
| `sheet` | Hoja imprimible: geometría, PDF y ajuste fino |
| `scanner` | Localización de la hoja y corrección de perspectiva |
| `detection` | Detección de burbujas y organización en grilla |
| `grading` | Determinación de respuestas y calificación |
| `export` | Generación de Excel, PDF y hoja marcada visualmente |
| `templates` | Gestión de configuración de exámenes y listas de alumnos |

## Notas para quien lo consuma desde un backend

- Todas las funciones reciben las rutas de archivo como parámetros (o con valores por defecto sobreescribibles) — no asumen ninguna estructura de carpetas fija.
- Ninguna función imprime a consola ni pide `input()` salvo las de `templates/template_editor.py` y `templates/roster_loader.py`, que son específicamente para uso interactivo por terminal (no deberían usarse desde un backend; en su lugar, crear/editar templates y rosters directamente contra la base de datos).