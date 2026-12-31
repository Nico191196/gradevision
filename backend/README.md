# Backend

API de GradeVision (FastAPI). También sirve la web de `frontend/`.

| Archivo | Contenido |
|---|---|
| `app/main.py` | Arranque, encabezados de seguridad, borrado de fotos vencidas |
| `app/config.py` | Variables de entorno |
| `app/modelos.py` | Tablas |
| `app/seguridad.py` | Contraseñas, sesiones y límite de intentos |
| `app/rutas/` | Cuentas, bóveda de nombres cifrados, cursos, exámenes y hojas |
| `gestionar.py` | Cambiar una contraseña o importar `assets/` |

`requirements.txt` fija las versiones exactas que usa el contenedor.
