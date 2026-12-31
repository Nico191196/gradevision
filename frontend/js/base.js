// Utilidades compartidas: crear elementos, hablar con el servidor, avisos y diálogos.

const SVG = "http://www.w3.org/2000/svg";
const ETIQUETAS_SVG = new Set(["svg", "g", "path", "circle", "rect", "image"]);

// h("p", { class: "suave", onclick }, "texto", otroElemento)
// El texto siempre se agrega como texto, nunca como HTML.
export function h(etiqueta, atributos, ...hijos) {
  const nodo = ETIQUETAS_SVG.has(etiqueta) ? document.createElementNS(SVG, etiqueta) : document.createElement(etiqueta);
  for (const [nombre, valor] of Object.entries(atributos ?? {})) {
    if (valor == null || valor === false) continue;
    if (nombre.startsWith("on")) nodo.addEventListener(nombre.slice(2), valor);
    else if (["value", "checked", "selected"].includes(nombre)) nodo[nombre] = valor;
    else nodo.setAttribute(nombre, valor === true ? "" : valor);
  }
  nodo.append(...hijos.flat(Infinity).filter((x) => x != null && x !== false));
  return nodo;
}

const TRAZOS = {
  volver: "M15 5l-7 7 7 7",
  camara: "M4 8h3l2-3h6l2 3h3v11H4zM12 16.5a3.5 3.5 0 100-7 3.5 3.5 0 000 7z",
  galeria: "M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 4M15.5 9.5h.01",
  quitar: "M6 6l12 12M18 6L6 18",
  subir: "M12 16V5M7 10l5-5 5 5M5 19h14",
};
export const icono = (nombre) =>
  h("svg", { viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" },
    h("path", { d: TRAZOS[nombre] }));

export const LETRAS = "ABCDEF";
export const nota = (n) => String(n).replace(".", ",");
export const cuantos = (n, uno, muchos) => `${n} ${n === 1 ? uno : muchos}`;

export class ErrorApi extends Error {
  constructor(mensaje, estado) {
    super(mensaje);
    this.estado = estado; // 0 = no hubo respuesta del servidor
  }
}

let alPerderSesion = () => {};
export const cuandoPierdaSesion = (f) => { alPerderSesion = f; };

export async function api(metodo, ruta, cuerpo) {
  const esFormulario = cuerpo instanceof FormData;
  let respuesta;
  try {
    respuesta = await fetch(`/api${ruta}`, {
      method: metodo,
      headers: { "X-GradeVision": "1", ...(cuerpo && !esFormulario && { "Content-Type": "application/json" }) },
      body: esFormulario ? cuerpo : cuerpo && JSON.stringify(cuerpo),
    });
  } catch {
    throw new ErrorApi("No hay conexión. Revisá internet y probá de nuevo.", 0);
  }
  if (respuesta.status === 204) return null;
  const datos = await respuesta.json().catch(() => null);
  if (respuesta.ok) return datos;
  if (respuesta.status === 401 && !["/ingresar", "/yo"].includes(ruta)) alPerderSesion();
  const mensaje = typeof datos?.detail === "string" ? datos.detail : "El servicio no respondió bien. Probá de nuevo en un minuto.";
  // 502-504: el servidor está arrancando; se trata como falta de conexión
  throw new ErrorApi(mensaje, respuesta.status >= 502 && respuesta.status <= 504 ? 0 : respuesta.status);
}

export function avisar(texto, malo = false) {
  const p = h("p", { class: malo ? "malo" : null }, texto);
  document.querySelector("#avisos").replaceChildren(p);
  setTimeout(() => p.remove(), malo ? 7000 : 3500);
}

// Ejecuta una acción mostrando el error si falla. Devuelve true si salió bien.
export async function intentar(accion) {
  try {
    await accion();
    return true;
  } catch (error) {
    if (!(error instanceof ErrorApi)) throw error;
    if (error.estado !== 401) avisar(error.message, true);
    return false;
  }
}

// Formulario que muestra el error adentro y bloquea el botón mientras guarda.
export function formulario({ boton, alEnviar, clase }, ...campos) {
  const error = h("p", { class: "error", role: "alert" });
  const enviar = h("button", { class: "boton principal" }, boton);
  return h("form", {
    class: clase, novalidate: true,
    onsubmit: async (e) => {
      e.preventDefault();
      if (enviar.disabled) return;
      error.textContent = "";
      enviar.disabled = true;
      try {
        await alEnviar(new FormData(e.target));
      } catch (falla) {
        if (!(falla instanceof ErrorApi)) throw falla;
        error.textContent = falla.message;
      } finally {
        enviar.disabled = false;
      }
    },
  }, campos, error, h("div", { class: "acciones" }, enviar));
}

let numeroCampo = 0;
export function campo(etiqueta, entrada, ayuda) {
  const id = `campo${++numeroCampo}`;
  entrada.id = id;
  if (ayuda) entrada.setAttribute("aria-describedby", `${id}a`);
  return h("div", { class: "campo" }, h("label", { for: id }, etiqueta), entrada, ayuda && h("p", { class: "ayuda", id: `${id}a` }, ayuda));
}

export function dialogo(...contenido) {
  const nodo = h("dialog", { onclose: () => nodo.remove(), onclick: (e) => e.target === nodo && nodo.close() }, ...contenido);
  document.body.append(nodo);
  nodo.showModal();
  return nodo;
}

export function confirmar(titulo, texto, boton) {
  return new Promise((resolver) => {
    const nodo = dialogo(h("form", { method: "dialog" },
      h("h2", null, titulo), h("p", null, texto),
      h("div", { class: "acciones" },
        h("button", { class: "boton peligro", value: "si" }, boton),
        h("button", { class: "boton", value: "no" }, "Cancelar"))));
    nodo.addEventListener("close", () => resolver(nodo.returnValue === "si"));
  });
}

export const volver = (destino, texto) => h("a", { class: "volver", href: destino }, icono("volver"), texto);

export function mostrar(...nodos) {
  document.querySelector("#vista").replaceChildren(...nodos.flat().filter(Boolean));
}
