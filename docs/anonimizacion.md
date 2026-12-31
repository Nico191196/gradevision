# Cómo se protegen los nombres de los alumnos

Cada alumno recibe un código al azar, como `K7M4X`. El servidor, las hojas impresas, las fotos y los informes usan solo ese código. Los nombres se cifran en el navegador del docente con una **frase secreta** que nunca sale de su dispositivo.

| Dónde | Qué hay |
|---|---|
| Hoja impresa | Código y marca que lee la cámara |
| Base de datos | Código, nombre cifrado, respuestas y foto recortada |
| Informes y Excel para compartir | Código |
| Lista de códigos y Excel con nombres | Nombre y código. Se arman en el navegador y quedan solo donde el docente los guarde |

## El recorrido

1. El docente sube el listado (`.xlsx`, `.csv`, `.txt`) o lo pega. El archivo se lee en el navegador; se descartan DNI, correos y otros números.
2. La primera vez elige la frase secreta. Se genera un código por alumno.
3. Descarga la **lista de códigos**, que usa para repartir las hojas.
4. Imprime una hoja por alumno. Al fotografiarla, se asigna sola por el código.
5. Descarga las notas con códigos, para compartir, o con nombres, para su uso.

## Si olvida la frase

Nadie la puede recuperar. Los códigos, las hojas y las notas no se pierden. En **Mostrar nombres > Olvidé la frase** elige otra y después sube en cada curso la lista de códigos que descargó. Sin esa lista, tiene que escribir los nombres a mano.

La frase secreta es distinta de la contraseña de la cuenta. Cambiar o restablecer la contraseña no afecta los nombres.

## Fotos

Antes de guardar una foto se tapa todo, salvo el código y los círculos. En hojas con diseño propio se tapa lo que está arriba y abajo de los círculos.

## Lo que esto no resuelve

- **Es seudonimización, no anonimización completa.** Quien tenga la lista de códigos puede volver a los nombres, así que las notas siguen siendo datos personales y hay que tratarlas como tales.
- **La foto original pasa por el servidor** un instante, para leerla. No se guarda. Si un alumno escribió su nombre, está en esa foto; por eso la hoja pide no escribirlo.
- **Un nombre escrito entre los círculos** o en el casillero del código no se tapa.
- **Los archivos con nombres** ya no están cifrados una vez descargados.
- **Quien controla el servidor** podría publicar una versión alterada de la página que capture la frase. Conviene que lo administre alguien de confianza.
- Los nombres de cursos y exámenes no se cifran: no hay que poner ahí nombres de alumnos.

## Detalles técnicos

- Nombres: AES-256-GCM, con una llave al azar por docente. Cada nombre queda atado a su código y se rellena para no revelar su largo.
- Esa llave se guarda cifrada con otra, derivada de la frase con PBKDF2-SHA-256 (600.000 vueltas). Cambiar la frase no obliga a recifrar los nombres.
- "Recordar en este dispositivo" guarda la llave en el navegador de forma que no se puede extraer. Se borra al salir de la cuenta o al vencer la sesión.
- Los códigos no tienen vocales ni signos que se confundan, y no siguen el orden alfabético.
- El cifrado necesita `https` (o `localhost`).

Código: `frontend/js/boveda.js`, `frontend/js/planilla.js`, `backend/app/rutas/boveda.py` y `backend/app/rutas/cursos.py`.
