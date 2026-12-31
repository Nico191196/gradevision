# Arquitectura

```
Celular o computadora                Un solo contenedor                 Base de datos
┌───────────────────────┐   HTTPS   ┌──────────────────────────┐       ┌──────────────┐
│ frontend/             │ ────────> │ backend/  (FastAPI)      │ ────> │ Postgres     │
│ web, sin instalar     │           │   usa gradevision_core/  │       │ (o SQLite en │
│ achica y encola fotos │           │   sirve frontend/        │       │ uso local)   │
└───────────────────────┘           └──────────────────────────┘       └──────────────┘
```

| Carpeta | Qué hace | Qué no hace |
|---|---|---|
| `gradevision_core/` | De una foto a respuestas; notas; PDF y Excel | No sabe de web, usuarios ni base de datos |
| `backend/app/` | Cuentas, permisos, guardado, API | No procesa imágenes por su cuenta |
| `frontend/` | Pantallas. HTML, CSS y JavaScript sin compilar | No calcula notas |

## Cambios respecto del plan original

| Plan (docs/roadmap.md) | Ahora | Por qué |
|---|---|---|
| SQLite en el hosting | Postgres externo (SQLite solo local) | El disco del plan gratuito de Render se borra cuando el servicio se duerme: se perderían las notas |
| Fotos en una carpeta del servidor | En la base, ya enderezadas (unos 200 KB) | Mismo motivo. Además un solo lugar para respaldar y borrar |
| Frontend y backend por separado | Un solo servicio | Un despliegue en lugar de dos, sin problemas de CORS |
| Token JWT | Cookie `HttpOnly` con sesión en la base | JavaScript no la puede leer, y se puede cerrar de verdad |
| Detectar burbujas en cualquier hoja | Hoja propia de GradeVision, con marcas en las esquinas | Resuelve orientación, resolución y mezcla de exámenes |

Las hojas con diseño del docente siguen funcionando, pero piden confirmar que la foto esté al derecho: sin marcas no hay forma de saberlo.

## Cómo se lee una hoja de GradeVision

1. **Marcas de esquina** (`scanner/markers.py`): dan la orientación y enderezan la foto. Llevan el código del examen, así una hoja de otro examen se rechaza.
2. **Ajuste fino** (`sheet/alignment.py`): busca los círculos impresos de cada fila. Si el papel está curvado y no aparecen, rechaza la foto.
3. **Relleno** (`grading/scoring.py`): compara cada burbuja con el papel de alrededor. Lo que no es claro queda como duda.
4. **Marca de alumno**: si la hoja se imprimió con el código de un alumno, se asigna sola.
5. **Recorte**: antes de guardar la foto se tapa todo menos el código y los círculos.

La posición de cada burbuja está en un solo lugar, `sheet/layout.py`, que usan el PDF y el lector. **Cambiarla deja sin efecto las hojas ya impresas.**

## Decisiones que conviene conocer

- **El servidor no conoce los nombres de los alumnos.** Llegan cifrados desde el navegador. Ver [anonimizacion.md](anonimizacion.md).
- **La nota no se guarda, se calcula** con la clave actual. Corregir la clave actualiza todas las notas.
- **Subir dos veces la misma foto no la duplica.** Por eso el celular puede reintentar cuando se corta internet.
- **Un solo proceso.** El límite de intentos de ingreso está en memoria; con más de un proceso habría que pasarlo a la base.
- **Las tablas se crean solas al arrancar, pero no se modifican solas.** Antes de cambiar una columna en `modelos.py` con datos cargados, hay que incorporar Alembic.
