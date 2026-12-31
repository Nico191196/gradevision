import { avisoCerrada } from "./boveda.js";
import { api, avisar, campo, confirmar, h, intentar, mostrar, nota, volver } from "./base.js";
import { esPorRevisar, filaBurbujas, recorte, selectorAlumno, traerExamen } from "./examenes.js";

const COLOR = { bien: "#147a48", mal: "#c0271d", era: "#e9a800" };

function fotoMarcada(hoja) {
  const circulo = (r, letra, color) => {
    const [cx, cy] = hoja.burbujas[r.pregunta - 1]["ABCDEF".indexOf(letra)];
    return h("circle", { cx, cy, r: hoja.radio * 1.35, stroke: color });
  };
  const marcas = hoja.resultados.flatMap((r) => r.es_correcta
    ? [circulo(r, r.marcada, COLOR.bien)]
    : [r.marcada && r.marcada !== "multiple" && circulo(r, r.marcada, COLOR.mal), circulo(r, r.correcta, COLOR.era)]);
  return h("figure", { class: "foto" },
    h("svg", { viewBox: `0 0 ${hoja.ancho} ${hoja.alto}`, role: "img", "aria-label": "Foto de la hoja con la corrección marcada" },
      h("image", { href: `/api/hojas/${hoja.id}/foto?v=${hoja.foto_version}`, width: hoja.ancho, height: hoja.alto }),
      h("g", { fill: "none", "stroke-width": hoja.radio * 0.3 }, marcas)),
    h("figcaption", { class: "referencias" },
      h("span", { class: "r-verde" }, "Bien"), h("span", { class: "r-rojo" }, "Mal"), h("span", { class: "r-ambar" }, "La correcta")));
}

export async function vistaHoja(id) {
  let hoja = await api("GET", `/hojas/${id}`);
  const examen = await traerExamen(hoja.examen_id);

  // Actualiza la copia del examen para saber qué hojas quedan por revisar
  const recibir = (nueva) => {
    hoja = nueva;
    examen.hojas = examen.hojas.map((x) => (x.id === id ? nueva : x));
    dibujar();
  };
  // Los cambios se mandan de a uno, en el orden en que se tocaron
  let anterior = Promise.resolve();
  const cambiar = (cuerpo) => (anterior = anterior.then(() => intentar(async () => {
    const nueva = await api("PATCH", `/hojas/${id}`, cuerpo);
    if (location.hash === `#/hoja/${id}`) recibir(nueva);
  })));
  const elegir = (pregunta, letra, marcada) => cambiar({ respuestas: { [pregunta]: letra === marcada ? null : letra } });

  const fila = (r, conDuda) => filaBurbujas({
    numero: r.pregunta, opciones: examen.opciones, elegida: r.marcada,
    clase: (letra) => (letra === r.marcada ? (conDuda ? "" : r.es_correcta ? "bien" : "mal") : !conDuda && letra === r.correcta ? "era" : ""),
    alElegir: (letra) => elegir(r.pregunta, letra, conDuda ? undefined : r.marcada),
    lateral: r.marcada === null ? "en blanco" : r.marcada === "multiple" ? "más de una" : null,
  });

  const zonaDudas = () => {
    const dudas = hoja.resultados.filter((r) => hoja.preguntas_con_duda.includes(r.pregunta));
    if (!dudas.length) return null;
    return h("section", { class: "papel" },
      h("div", null, h("h2", null, "Para confirmar"), h("p", { class: "ayuda" }, "No quedó claro qué marcó el alumno. Mirá la foto y tocá la respuesta que vale.")),
      h("div", null, dudas.map((r) => {
        const centros = hoja.burbujas[r.pregunta - 1], margen = hoja.radio * 2.2;
        const x0 = centros[0][0] - margen * 2, x1 = centros.at(-1)[0] + margen * 2;
        return h("div", { class: "duda" },
          hoja.tiene_foto && recorte(id, [x0, centros[0][1] - margen, x1 - x0, margen * 2], [hoja.ancho, hoja.alto], "", `Foto de la pregunta ${r.pregunta}`, hoja.foto_version),
          fila(r, true),
          h("div", { class: "acciones" },
            r.marcada !== "multiple" && r.marcada !== null && h("button", { class: "enlace", onclick: () => cambiar({ respuestas: { [r.pregunta]: r.marcada } }) }, `Vale la ${r.marcada}`),
            h("button", { class: "enlace", onclick: () => cambiar({ respuestas: { [r.pregunta]: null } }) }, "Dejar en blanco"),
            h("button", { class: "enlace", onclick: () => cambiar({ respuestas: { [r.pregunta]: "multiple" } }) }, "Marcó más de una")));
      })));
  };

  const zonaOrientacion = () => !hoja.orientacion_ok && h("div", { class: "aviso" },
    h("p", null, "Mirá la foto: si la hoja está al revés, las respuestas se leyeron mal."),
    h("div", { class: "acciones" },
      hoja.tiene_foto && h("button", { class: "boton", onclick: () => intentar(async () => { recibir(await api("POST", `/hojas/${id}/girar`)); }) }, "Está al revés, girar"),
      !hoja.dudas && h("button", { class: "boton", onclick: () => cambiar({ confirmar: true }) }, "Está al derecho")));

  function dibujar() {
    const siguiente = examen.hojas.find((x) => x.id !== id && esPorRevisar(x));
    const porAhora = esPorRevisar(hoja);
    const scroll = scrollY;
    mostrar(
      volver(`#/examen/${examen.id}`, examen.nombre),
      h("div", { class: "hoja" },
        h("div", { class: "columna" },
          h("section", { class: "papel" },
            examen.curso?.alumnos.length ? campo("Alumno", selectorAlumno(examen, hoja, recibir)) : h("h1", null, `Hoja ${examen.hojas.findIndex((x) => x.id === id) + 1}`),
            h("p", { class: "nota-grande" }, h("strong", null, nota(hoja.nota)), h("span", { class: "suave" }, `${hoja.correctas} de ${hoja.total} correctas${porAhora ? ", falta revisar" : ""}`)),
            h("div", { class: "acciones" }, h("a", { class: "boton", href: `/api/hojas/${id}/informe`, download: true }, "Descargar informe"))),
          avisoCerrada(examen.curso?.alumnos ?? []), zonaOrientacion(), zonaDudas()),
        hoja.tiene_foto ? fotoMarcada(hoja) : h("p", { class: "papel suave" }, "La foto ya se borró. Las respuestas y la nota siguen guardadas."),
        h("section", { class: "papel respuestas" },
          h("div", null, h("h2", null, "Respuestas"), h("p", { class: "ayuda" }, "Si algo se leyó mal, tocá la respuesta que vale. Tocando la que ya está marcada queda en blanco.")),
          h("div", { class: "preguntas" }, hoja.resultados.filter((r) => !hoja.preguntas_con_duda.includes(r.pregunta)).map((r) => fila(r, false))))),
      h("button", {
        class: "enlace peligro",
        onclick: async () => {
          if (!(await confirmar("¿Borrar esta hoja?", "Se borran la foto y la nota de esta hoja.", "Borrar hoja"))) return;
          await intentar(async () => { await api("DELETE", `/hojas/${id}`); avisar("Hoja borrada."); location.hash = `#/examen/${examen.id}`; });
        },
      }, "Borrar hoja"),
      h("div", { class: "pie" }, h("div", { class: "acciones" },
        siguiente && !porAhora
          ? [h("a", { class: "boton", href: `#/examen/${examen.id}` }, "Ver todas"), h("a", { class: "boton principal", href: `#/hoja/${siguiente.id}` }, "Revisar la siguiente")]
          : h("a", { class: `boton ${porAhora ? "" : "principal"}`, href: `#/examen/${examen.id}` }, porAhora ? "Seguir después" : "Listo"))));
    scrollTo(0, scroll);
  }
  dibujar();
}
