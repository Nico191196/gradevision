import { abierta, avisoCerrada, etiqueta, nombrar, porEtiqueta } from "./boveda.js";
import { api, avisar, campo, confirmar, cuantos, dialogo, formulario, h, icono, intentar, LETRAS, mostrar, nota, volver } from "./base.js";
import * as cola from "./cola.js";
import { crearExcel, descargar } from "./planilla.js";

export async function vistaExamenes() {
  const examenes = await api("GET", "/examenes");
  const crear = () => h("a", { class: "boton principal", href: "#/examen/nuevo" }, "Crear examen");
  mostrar(
    h("div", { class: "titulo" }, h("h1", null, "Exámenes"), examenes.length > 0 && crear()),
    h("section", { class: "papel" }, examenes.length
      ? h("ul", { class: "lista" }, examenes.map((e) => h("li", null,
          h("a", { class: "fila-enlace", href: `#/examen/${e.id}` },
            h("strong", null, e.nombre),
            h("span", { class: "suave" }, [e.curso, cuantos(e.preguntas, "pregunta", "preguntas")].filter(Boolean).join(", ")),
            h("span", { class: "lado suave" }, e.hojas ? cuantos(e.hojas, "hoja", "hojas") : "Sin hojas")))))
      : [h("h2", null, "Así funciona"),
         h("ol", { class: "pasos" },
           h("li", null, h("p", null, "Creá el examen y marcá las respuestas correctas.")),
           h("li", null, h("p", null, "Imprimí la hoja de respuestas y repartila.")),
           h("li", null, h("p", null, "Sacales una foto a las hojas y mirá las notas."))),
         h("div", { class: "acciones" }, crear())]));
}

// El servidor manda códigos; acá se les agrega el nombre si se puede abrir.
export async function traerExamen(id) {
  const examen = await api("GET", `/examenes/${id}`);
  if (examen.curso) (await nombrar(examen.curso.alumnos)).sort(porEtiqueta);
  return examen;
}
const alumnoDe = (examen, hoja) => hoja.alumno && (examen.curso?.alumnos.find((a) => a.id === hoja.alumno.id) ?? hoja.alumno);

export const esPorRevisar = (hoja) => hoja.dudas > 0 || !hoja.orientacion_ok;

// Fila de burbujas para elegir una respuesta. `clase(letra)` pinta cada una.
export function filaBurbujas({ numero, opciones, elegida, clase, alElegir, lateral }) {
  return h("div", { class: `pregunta${opciones > 5 ? " muchas" : ""}`, role: "group", "aria-label": `Pregunta ${numero}` },
    h("span", { class: "numero" }, numero),
    [...LETRAS.slice(0, opciones)].map((letra) => h("button", {
      type: "button", class: `burbuja ${clase?.(letra) ?? ""}`, "aria-pressed": String(letra === elegida),
      "data-letra": letra, onclick: () => alElegir(letra),
    }, h("span", null, letra))),
    lateral && h("span", { class: "nota-lateral" }, lateral));
}

const segmentos = (nombre, valores, actual, bloqueado) =>
  h("div", { class: "opciones-linea" }, valores.map((v) =>
    h("label", null, h("input", { type: "radio", name: nombre, value: String(v), checked: v === actual, disabled: bloqueado }), String(v))));

export async function vistaEditarExamen(id) {
  const [examen, cursos, limites] = await Promise.all([
    id ? api("GET", `/examenes/${id}`) : { nombre: "", preguntas: 20, opciones: 4, clave: "", tipo_hoja: "gradevision", columnas: 1, curso: null, hojas: [] },
    api("GET", "/cursos"), api("GET", "/examenes/limites"),
  ]);
  const fijo = examen.hojas.length > 0;
  let clave = [...examen.clave];

  const preguntas = h("input", { name: "preguntas", type: "number", inputmode: "numeric", min: 1, max: 100, value: String(examen.preguntas), disabled: fijo });
  const columnas = h("input", { type: "number", inputmode: "numeric", min: 1, max: 6, value: String(examen.columnas), disabled: fijo });
  const campoColumnas = campo("¿En cuántas columnas están las preguntas?", columnas, "Contá los bloques de preguntas que hay uno al lado del otro.");
  const grilla = h("div", { class: "preguntas" });
  const faltan = h("p", { class: "ayuda", role: "status" });
  const deCorrido = h("input", { autocapitalize: "characters", autocomplete: "off", spellcheck: "false", placeholder: "ABDCA…" });
  const maximo = h("p", { class: "ayuda" });

  const estado = () => {
    const datos = new FormData(form);
    return {
      opciones: fijo ? examen.opciones : Number(datos.get("opciones")),
      tipo_hoja: fijo ? examen.tipo_hoja : datos.get("tipo_hoja"),
      preguntas: Math.min(100, Math.max(0, Math.floor(Number(preguntas.value)) || 0)),
      columnas: Number(columnas.value) || 1,
    };
  };
  const contar = () => {
    const n = estado().preguntas - clave.filter(Boolean).length;
    faltan.textContent = n > 0 ? `Falta marcar ${cuantos(n, "pregunta", "preguntas")}.` : "Todas las preguntas tienen su respuesta.";
  };
  const dibujar = () => {
    const { preguntas: total, opciones, tipo_hoja } = estado();
    clave = Array.from({ length: total }, (_, i) => (LETRAS.slice(0, opciones).includes(clave[i] ?? "-") ? clave[i] : ""));
    campoColumnas.hidden = tipo_hoja !== "propia";
    maximo.textContent = tipo_hoja === "propia" ? "" : `Con ${opciones} opciones entran hasta ${limites[opciones]} preguntas.`;
    grilla.replaceChildren(...clave.map((letra, i) => filaBurbujas({
      numero: i + 1, opciones, elegida: letra,
      alElegir(nueva) {
        clave[i] = nueva;
        for (const b of grilla.children[i].querySelectorAll(".burbuja")) b.setAttribute("aria-pressed", String(b.dataset.letra === nueva));
        contar();
      },
    })));
    contar();
  };
  deCorrido.addEventListener("input", () => {
    const letras = [...deCorrido.value.toUpperCase()].filter((l) => LETRAS.slice(0, estado().opciones).includes(l));
    letras.slice(0, clave.length).forEach((l, i) => { clave[i] = l; });
    dibujar();
  });

  const eleccion = (valor, titulo, texto) => h("label", null,
    h("input", { type: "radio", name: "tipo_hoja", value: valor, checked: examen.tipo_hoja === valor, disabled: fijo }),
    h("strong", null, titulo), h("span", { class: "ayuda" }, texto));

  const form = formulario({
    boton: id ? "Guardar cambios" : "Crear examen",
    alEnviar: async (datos) => {
      const cuerpo = {
        ...estado(), nombre: datos.get("nombre"), clave: clave.map((l) => l || "-").join(""),
        curso_id: Number(datos.get("curso")) || null,
      };
      if (cuerpo.tipo_hoja === "gradevision") cuerpo.columnas = 1;
      const guardado = await (id ? api("PUT", `/examenes/${id}`, cuerpo) : api("POST", "/examenes", cuerpo));
      avisar(id ? "Cambios guardados." : "Examen creado.");
      location.hash = `#/examen/${guardado.id}`;
    },
  },
  h("section", { class: "papel" },
    campo("Nombre del examen", h("input", { name: "nombre", value: examen.nombre, maxlength: 80, placeholder: "Biología, primer trimestre" })),
    campo("Curso", h("select", { name: "curso" }, h("option", { value: "" }, "Sin curso"),
      cursos.map((c) => h("option", { value: String(c.id), selected: c.id === examen.curso?.id }, c.nombre))),
      cursos.length ? null : "Todavía no cargaste cursos. Podés crear uno después y elegirlo acá."),
    fijo && h("p", { class: "aviso" }, "Ya hay hojas corregidas. Podés cambiar las respuestas correctas y las notas se recalculan solas; la cantidad de preguntas y el tipo de hoja quedan fijos."),
    h("div", { class: "dos" },
      h("div", { class: "campo" }, campo("Cantidad de preguntas", preguntas), maximo),
      h("fieldset", null, h("legend", null, "Opciones por pregunta"), segmentos("opciones", [2, 3, 4, 5, 6], examen.opciones, fijo))),
    h("fieldset", { class: "eleccion" }, h("legend", null, "Hoja de respuestas"),
      eleccion("gradevision", "La de GradeVision", "La imprimís desde acá. Se lee en cualquier posición y es la más confiable."),
      eleccion("propia", "Mi propia hoja", "Ya tenés una con círculos para rellenar. Se tapa todo lo que está arriba y abajo de los círculos, y vas a tener que revisar que cada foto haya quedado al derecho.")),
    campoColumnas),
  h("section", { class: "papel" },
    h("div", null, h("h2", null, "Respuestas correctas"), faltan),
    campo("Escribilas de corrido, si te resulta más rápido", deCorrido),
    grilla));

  form.addEventListener("change", (e) => { if (e.target.type === "radio" || e.target === preguntas) dibujar(); });
  preguntas.addEventListener("input", dibujar);
  dibujar();
  mostrar(volver(id ? `#/examen/${id}` : "#/", id ? examen.nombre : "Exámenes"), h("h1", null, id ? "Editar examen" : "Crear examen"), form);
}

function dialogoImprimir(examen) {
  const alumnos = examen.curso?.alumnos.length ?? 0;
  const url = `/api/examenes/${examen.id}/imprimir`;
  const nodo = dialogo(h("h2", null, "Imprimir hojas"),
    h("form", { onsubmit: (e) => e.preventDefault() },
      h("p", null, "Se descarga un PDF. Imprimilo en hoja A4 y sin recortar los cuadrados de las esquinas."),
      alumnos > 0 && h("p", null, "Las hojas salen ordenadas por código. Para saber a quién darle cada una, usá la lista de códigos del curso."),
      alumnos > 0 && h("a", { class: "boton principal", href: `${url}?por_alumno=true`, download: true, onclick: () => nodo.close() }, `Una por alumno, con su código (${alumnos})`),
      h("a", { class: `boton ${alumnos ? "" : "principal"}`, href: url, download: true, onclick: () => nodo.close() }, "Una en blanco para fotocopiar"),
      h("button", { class: "enlace", type: "button", onclick: () => nodo.close() }, "Cancelar")));
}

// Muestra solo un pedazo de la foto de una hoja (coordenadas en píxeles de la hoja).
export const recorte = (hojaId, [x, y, ancho, alto], total, clase, titulo, version = 0) =>
  h("svg", { class: `recorte ${clase ?? ""}`, viewBox: `${x} ${y} ${ancho} ${alto}`, role: "img", "aria-label": titulo },
    h("image", { href: `/api/hojas/${hojaId}/foto?v=${version}`, width: total[0], height: total[1] }));

// Selector de alumno; los que ya tienen hoja aparecen deshabilitados.
export function selectorAlumno(examen, hoja, alCambiar) {
  const ocupados = new Set(examen.hojas.filter((x) => x.id !== hoja.id && x.alumno).map((x) => x.alumno.id));
  return h("select", {
    "aria-label": "Alumno",
    onchange: async (e) => {
      const elegido = e.target;
      const bien = await intentar(async () => alCambiar(await api("PATCH", `/hojas/${hoja.id}`, { alumno_id: Number(elegido.value) || null })));
      if (!bien) elegido.value = String(hoja.alumno?.id ?? "");
    },
  }, h("option", { value: "" }, "Elegir alumno"),
  examen.curso.alumnos.map((a) => h("option", { value: String(a.id), selected: a.id === hoja.alumno?.id, disabled: ocupados.has(a.id) },
    `${a.nombre ? `${a.nombre} (${a.codigo})` : a.codigo}${ocupados.has(a.id) ? ", ya tiene hoja" : ""}`)));
}

const tira = (hoja) => h("span", { class: "tira", "aria-hidden": "true" },
  [...hoja.tira].map((c) => h("i", { class: c === "1" ? "t1" : c === "?" ? "td" : null })));

function filaHoja(examen, hoja, recargar) {
  const alumno = alumnoDe(examen, hoja);
  const original = !alumno && examen.tipo_hoja === "propia" && cola.originalDe(hoja.id);
  const pendiente = hoja.dudas ? `Revisar ${cuantos(hoja.dudas, "respuesta", "respuestas")}` : !hoja.orientacion_ok && "Confirmar que está al derecho";
  return h("li", null,
    h("a", { class: "fila-enlace", href: `#/hoja/${hoja.id}` },
      h("strong", null, alumno ? etiqueta(alumno) : (examen.curso ? "Sin asignar" : `Hoja ${examen.hojas.indexOf(hoja) + 1}`)),
      h("span", null, tira(hoja)),
      pendiente && h("span", null, h("span", { class: "etiqueta" }, pendiente)),
      h("span", { class: "lado" }, h("span", { class: "nota" }, nota(hoja.nota)), h("br"), h("span", { class: "suave" }, `${hoja.correctas} de ${hoja.total}`))),
    !hoja.alumno && examen.curso?.alumnos.length > 0 && h("div", { class: "sin-asignar" },
      examen.tipo_hoja === "gradevision" && hoja.tiene_foto && recorte(hoja.id, [72, 171, 552, 78], [1260, 1782], "nombre", "Código escrito en la hoja"),
      original && h("figure", { class: "original" }, h("img", { src: original, alt: "Foto original de la hoja" }),
        h("figcaption", { class: "ayuda" }, "Esta foto completa está solo en tu dispositivo, hasta que cierres la página.")),
      selectorAlumno(examen, hoja, () => { cola.olvidarOriginal(hoja.id); return recargar(); })));
}

function descargarConNombres(examen) {
  const hojaDe = new Map(examen.hojas.filter((x) => x.alumno).map((x) => [x.alumno.id, x]));
  const filas = examen.curso.alumnos.map((a) => {
    const x = hojaDe.get(a.id);
    return [a.nombre ?? "", a.codigo, ...(x ? [x.nota, x.correctas, x.total] : ["Sin hoja", "", ""])];
  });
  descargar(crearExcel({ Notas: { anchos: [36, 10, 10, 11, 11], filas: [["Alumno", "Código", "Nota", "Correctas", "Preguntas"], ...filas] } }),
    `Notas con nombres - ${examen.nombre}.xlsx`);
}

function dialogoExcel(examen) {
  const nodo = dialogo(h("h2", null, "Descargar notas en Excel"),
    h("form", { onsubmit: (e) => e.preventDefault() },
      h("a", { class: "boton principal", href: `/api/examenes/${examen.id}/planilla`, download: true, onclick: () => nodo.close() }, "Con códigos, para compartir"),
      h("button", { class: "boton", type: "button", onclick: () => { descargarConNombres(examen); nodo.close(); } }, "Con nombres, solo para vos"),
      h("p", { class: "ayuda" }, "El archivo con nombres se arma en este dispositivo. Una vez descargado ya no está cifrado: cuidá dónde lo guardás."),
      h("button", { class: "enlace", type: "button", onclick: () => nodo.close() }, "Cancelar")));
}

export async function vistaExamen(id) {
  let examen = await traerExamen(id);
  const zonaCola = h("section", { class: "papel", hidden: true });
  const zonaResultados = h("section", { class: "papel" });
  let totalTanda = 0;

  const elegirFotos = (directo) => h("input", {
    type: "file", accept: "image/*", multiple: !directo, capture: directo && "environment", hidden: true,
    onchange: (e) => { cola.agregar(id, [...e.target.files]); e.target.value = ""; },
  });
  const camara = elegirFotos(true), galeria = elegirFotos(false);

  const dibujarCola = () => {
    const items = cola.deExamen(id);
    const activos = items.filter((i) => i.estado === "espera" || i.estado === "enviando").length;
    const sinRed = items.filter((i) => i.estado === "sin-red").length;
    const errores = items.filter((i) => i.estado === "error");
    totalTanda = activos ? Math.max(totalTanda, activos) : 0;
    zonaCola.hidden = !items.length;
    zonaCola.replaceChildren(...[
      activos > 0 && h("div", { role: "status" }, h("p", null, `Corrigiendo ${cuantos(activos, "hoja", "hojas")}…`),
        h("progress", { max: totalTanda, value: totalTanda - activos, "aria-label": "Avance" })),
      sinRed > 0 && h("div", { class: "aviso" }, h("p", null, `Sin conexión. ${sinRed === 1 ? "Queda 1 foto" : `Quedan ${sinRed} fotos`} por enviar; no cierres esta página.`),
        h("div", null, h("button", { class: "boton", onclick: cola.reintentar }, "Reintentar"))),
      errores.length > 0 && h("div", null, h("h2", null, errores.length === 1 ? "Esta foto no se pudo leer" : `Estas ${errores.length} fotos no se pudieron leer`),
        h("ul", { class: "lista cola" }, errores.map((item) => h("li", null,
          h("img", { src: item.vista, alt: "" }),
          h("div", null, h("p", null, item.mensaje), h("div", { class: "acciones" },
            h("button", { class: "enlace", onclick: () => { cola.quitar(item); camara.click(); } }, "Sacar de nuevo"),
            h("button", { class: "enlace", onclick: () => cola.quitar(item) }, "Descartar"))))))),
    ].filter(Boolean));
  };

  const dibujarResultados = () => {
    const { hojas } = examen;
    zonaResultados.hidden = !hojas.length && examen.tipo_hoja !== "gradevision";
    if (!hojas.length) {
      zonaResultados.replaceChildren(h("h2", null, "Antes de tomar el examen"),
        h("ol", { class: "pasos" },
          h("li", null, h("p", null, "Imprimí las hojas de respuestas.")),
          h("li", null, h("p", null, "Pediles a los alumnos que rellenen un círculo por pregunta, con birome.")),
          h("li", null, h("p", null, "Cuando las juntes, sacale una foto a cada una. Tienen que verse los 4 cuadrados de las esquinas."))));
      return;
    }
    const porRevisar = hojas.filter(esPorRevisar);
    const orden = [...hojas].sort((a, b) => !!a.alumno - !!b.alumno || esPorRevisar(b) - esPorRevisar(a)
      || (a.alumno ? porEtiqueta(alumnoDe(examen, a), alumnoDe(examen, b)) : a.id - b.id));
    const promedio = hojas.reduce((s, x) => s + x.nota, 0) / hojas.length;
    const dato = (titulo, valor) => h("div", null, h("dt", null, titulo), h("dd", null, valor));
    zonaResultados.replaceChildren(
      h("dl", { class: "resumen" },
        dato("corregidas", examen.curso ? `${hojas.length} de ${Math.max(hojas.length, examen.curso.alumnos.length)}` : hojas.length),
        dato("promedio", nota(promedio.toFixed(2).replace(/\.?0+$/, ""))),
        porRevisar.length > 0 && dato("por revisar", porRevisar.length)),
      h("div", { class: "acciones" },
        porRevisar.length > 0 && h("a", { class: "boton principal", href: `#/hoja/${porRevisar[0].id}` }, "Revisar dudas"),
        abierta() && examen.curso?.alumnos.some((a) => a.nombre)
          ? h("button", { class: "boton", onclick: () => dialogoExcel(examen) }, "Descargar Excel")
          : h("a", { class: "boton", href: `/api/examenes/${id}/planilla`, download: true }, "Descargar Excel"),
        h("a", { class: "boton", href: `/api/examenes/${id}/informes`, download: true }, "Descargar informes")),
      h("ul", { class: "lista" }, orden.map((x) => filaHoja(examen, x, recargar))));
  };

  let pedido = 0;
  const recargar = async () => {
    const este = ++pedido;
    const nuevo = await traerExamen(id);
    if (este !== pedido) return;
    examen = nuevo;
    dibujarResultados();
  };

  cola.cuandoCambie((cual, hoja) => {
    if (cual !== id || !zonaCola.isConnected) return;
    dibujarCola();
    if (hoja?.repetida) avisar("Esa foto ya estaba corregida.");
    if (hoja) intentar(recargar);
  });
  dibujarCola();
  dibujarResultados();

  mostrar(
    volver("#/", "Exámenes"),
    h("div", { class: "titulo" }, h("div", null, h("h1", null, examen.nombre),
      h("p", { class: "suave" }, [examen.curso?.nombre, cuantos(examen.preguntas, "pregunta", "preguntas")].filter(Boolean).join(", "))),
      examen.tipo_hoja === "gradevision" && h("button", { class: "boton", onclick: () => dialogoImprimir(examen) }, "Imprimir hojas")),
    h("section", { class: "papel" }, h("h2", null, "Corregir hojas"), camara, galeria,
      h("div", { class: "acciones anchas" },
        h("button", { class: "boton principal", onclick: () => camara.click() }, icono("camara"), "Sacar foto"),
        h("button", { class: "boton", onclick: () => galeria.click() }, icono("galeria"), "Elegir fotos"))),
    avisoCerrada(examen.curso?.alumnos ?? []), zonaCola, zonaResultados,
    h("div", { class: "acciones" },
      h("a", { class: "boton", href: `#/examen/${id}/editar` }, "Editar examen y respuestas"),
      h("button", {
        class: "enlace peligro",
        onclick: async () => {
          if (!(await confirmar("¿Borrar este examen?", "Se borran también las hojas corregidas y sus notas. No se puede deshacer.", "Borrar examen"))) return;
          await intentar(async () => { await api("DELETE", `/examenes/${id}`); location.hash = "#/"; });
        },
      }, "Borrar examen")));
}
