import { api, cuandoPierdaSesion, ErrorApi, h, mostrar } from "./base.js";
import * as boveda from "./boveda.js";
import * as cola from "./cola.js";
import { vistaCuenta, vistaIngreso } from "./cuentas.js";
import { vistaCurso, vistaCursos } from "./cursos.js";
import { vistaEditarExamen, vistaExamen, vistaExamenes } from "./examenes.js";
import { vistaHoja } from "./hoja.js";

let usuario = null;

const RUTAS = [
  [/^\/?$/, () => vistaExamenes(), "Exámenes"],
  [/^\/examen\/nuevo$/, () => vistaEditarExamen(null), "Exámenes"],
  [/^\/examen\/(\d+)$/, vistaExamen, "Exámenes"],
  [/^\/examen\/(\d+)\/editar$/, vistaEditarExamen, "Exámenes"],
  [/^\/hoja\/(\d+)$/, vistaHoja, "Exámenes"],
  [/^\/cursos$/, () => vistaCursos(), "Cursos"],
  [/^\/curso\/nuevo$/, () => vistaCurso(null), "Cursos"],
  [/^\/curso\/(\d+)$/, vistaCurso, "Cursos"],
  [/^\/cuenta$/, () => vistaCuenta(usuario, salir), "Cuenta"],
];

function dibujarBarra(seccion) {
  const barra = document.querySelector("#barra");
  barra.hidden = !usuario;
  if (!usuario) return;
  const enlace = (texto, destino) => h("a", { href: destino, "aria-current": texto === seccion && "page" }, texto);
  barra.replaceChildren(h("div", { class: "barra-interior" },
    h("a", { class: "marca", href: "#/" }, "GradeVision"),
    h("nav", { "aria-label": "Secciones" }, enlace("Exámenes", "#/"), enlace("Cursos", "#/cursos"), enlace("Cuenta", "#/cuenta"))));
}

async function navegar() {
  if (!usuario) {
    dibujarBarra();
    return vistaIngreso(entrar);
  }
  const ruta = location.hash.slice(1);
  const [patron, vista, seccion] = RUTAS.find(([p]) => p.test(ruta)) ?? RUTAS[0];
  const id = ruta.match(patron)?.[1];
  dibujarBarra(seccion);
  document.querySelectorAll("dialog").forEach((d) => d.close());
  try {
    await boveda.iniciar(usuario.email);
    await vista(id && Number(id));
    scrollTo(0, 0);
    document.querySelector("#vista").focus({ preventScroll: true });
  } catch (error) {
    if (!(error instanceof ErrorApi)) throw error;
    if (error.estado === 401) return;
    mostrar(h("section", { class: "papel" }, h("h1", null, error.estado === 404 ? "No se encontró" : "No se pudo cargar"), h("p", null, error.message),
      h("div", { class: "acciones" },
        error.estado !== 404 && h("button", { class: "boton principal", onclick: navegar }, "Reintentar"),
        h("a", { class: "boton", href: "#/" }, "Ir a mis exámenes"))));
  }
}

function entrar(datos) {
  usuario = datos;
  navegar();
}

function salir() {
  usuario = null;
  cola.vaciar();
  boveda.cerrar();
  history.replaceState(null, "", "#/");
  navegar();
}

async function iniciar() {
  // El hosting gratuito se duerme cuando nadie lo usa: avisar si tarda en despertar
  const demora = setTimeout(() => mostrar(h("p", { class: "cargando" }, "Iniciando el servicio. La primera vez del día puede tardar un minuto…")), 3000);
  try {
    usuario = await api("GET", "/yo");
  } catch (error) {
    if (error.estado !== 401) {
      clearTimeout(demora);
      mostrar(h("section", { class: "papel" }, h("h1", null, "No se pudo conectar"), h("p", null, error.message),
        h("div", { class: "acciones" }, h("button", { class: "boton principal", onclick: () => location.reload() }, "Reintentar"))));
      return;
    }
    boveda.cerrar(); // la sesión terminó: este dispositivo olvida la llave de los nombres
  }
  clearTimeout(demora);
  cuandoPierdaSesion(() => { usuario = null; boveda.cerrar(); navegar(); });
  addEventListener("hashchange", navegar);
  navegar();
}

iniciar();
