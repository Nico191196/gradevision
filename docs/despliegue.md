# Cómo publicar GradeVision

Usa dos servicios con plan gratuito: **Neon** guarda los datos y **Render** corre la aplicación. Los límites pueden cambiar; revisalos al crear las cuentas.

## 1. Base de datos en Neon

1. Creá una cuenta en https://neon.com y un proyecto nuevo. Elegí la misma región que vas a usar en Render.
2. Tocá **Connect** y copiá la cadena de conexión (`postgresql://...`). Es una contraseña: no la subas a GitHub ni la mandes por chat.

> No uses la base gratuita de Render: vence a los 30 días.

## 2. Aplicación en Render

1. Creá una cuenta en https://render.com y conectala con GitHub.
2. **New > Blueprint** y elegí este repositorio. Render lee `render.yaml`.
3. Completá las dos variables que pide:
   - `DATABASE_URL`: la cadena de Neon.
   - `CODIGO_REGISTRO`: una palabra que inventes. Solo quien la sepa puede crear una cuenta. **Si la dejás vacía, cualquiera puede registrarse.**
4. Cuando termine, abrí la dirección `https://....onrender.com` y creá tu cuenta.

En el celular, "Agregar a pantalla de inicio" la deja como una aplicación más.

## 3. Antes de usarla con un curso

- [ ] Cargá un curso de prueba, descargá la lista de códigos y guardala.
- [ ] Imprimí una hoja, completala y corregila con tu celular.
- [ ] Probá una marca suave, una pregunta con dos marcas y una foto con sombra.
- [ ] Compará unas 10 hojas reales contra tu corrección a mano.

## Variables

| Variable | Para qué | Si falta |
|---|---|---|
| `DATABASE_URL` | Dónde se guardan los datos | SQLite en `datos/` (solo para uso local) |
| `CODIGO_REGISTRO` | Código para crear cuentas | Registro abierto |
| `DIAS_FOTOS` | Días que se guardan las fotos | 30 |
| `DIAS_SESION` | Días que dura el ingreso | 30 |
| `LECTURAS_SIMULTANEAS` | Fotos que se leen a la vez | 1 |

## Mantenimiento

**Un docente olvidó la contraseña.** No hay recuperación por correo. Desde tu computadora, con el proyecto instalado:

```
# PowerShell
$env:DATABASE_URL = "la cadena de Neon"
python backend/gestionar.py cambiar-clave docente@escuela.edu.ar
```

**Un docente olvidó la frase secreta.** No se puede recuperar. Ver [anonimizacion.md](anonimizacion.md).

**Traer los exámenes de `assets/`** a una cuenta ya creada: `python backend/gestionar.py importar docente@escuela.edu.ar`

**Respaldo.** `pg_dump "la cadena de Neon" > respaldo.sql`. Tiene datos de alumnos: guardalo en un lugar privado. Cada docente también puede bajar sus notas en Excel.

**Demora al abrir.** El plan gratuito se duerme tras 15 minutos sin uso y tarda hasta un minuto en volver. La aplicación lo avisa. Se evita con el plan pago de Render.

**Otro servidor.** Sirve cualquiera que corra Docker. `docker compose up --build` la levanta con SQLite en un volumen. Para usarla desde internet hace falta HTTPS adelante (por ejemplo, Caddy).

## Datos de alumnos

Se guardan notas de alumnos, probablemente menores (en Argentina, Ley 25.326). Lo que ya hace la aplicación: los nombres llegan cifrados y el servidor no puede leerlos ([detalle](anonimizacion.md)), cada docente ve solo lo suyo, las fotos se borran a los 30 días y borrar la cuenta borra todo. Lo que te toca: consultar con la escuela si hace falta autorización y si los datos pueden alojarse fuera del país.
