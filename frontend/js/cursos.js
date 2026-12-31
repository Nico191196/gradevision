import { abierta, abrir, asegurar, cifrarNombre, etiqueta, nombrar, porEtiqueta, recargar } from "./boveda.js";
import { api, avisar, campo, confirmar, cuantos, ErrorApi, formulario, h, icono, intentar, mostrar, volver } from "./base.js";
import { crearExcel, descargar, leerListado } from "./planilla.js";

export async function vistaCursos() {
  const cursos = await api("GET", "/cursos");
  mostrar(
    h("div", { class: "titulo" }, h("h1", null, "Cursos"), cursos.length > 0 && h("a", { class: "boton principal", href: "#/curso/nuevo" }, "Crear curso")),
    h("section", { class: "papel" }, cursos.length
      ? h("ul", { class: "lista" }, cursos.map((c) => h("li", null,
          h("a", { class: "fila-enlace", href: `#/curso/${c.id}` }, h("strong", null, c.nombre), h("span", { class: "suave" }, cuantos(c.alumnos, "alumno", "alumnos"))))))
      : [h("p", null, "Subí el listado de alumnos y cada uno recibe un código. Las hojas, las fotos y las notas llevan ese código en lugar del nombre."),
         h("div", { class: "acciones" }, h("a", { class: "boton principal", href: "#/curso/nuevo" }, "Crear curso"))]));
}

// --- Códigos ---

// Sin vocales ni caracteres que se confunden al leerlos. Tiene que coincidir con backend/app/rutas/cursos.py
const SIGNOS = "CDFHJKMNPRTVWXY34679";

function codigoNuevo(usados) {
  for (;;) {
    const codigo = Array.from(crypto.getRandomValues(new Uint8Array(40))).filter((n) => n < 240).slice(0, 5).map((n) => SIGNOS[n % 20]).join("");
    // Con letras y números no se confunde con un apellido
    if (codigo.length === 5 && /\d/.test(codigo) && /[A-Z]/.test(codigo) && !usados.has(codigo)) {
      usados.add(codigo);
      return codigo;
    }
  }
}

// Al azar, para que el orden en que se guardan no revele el orden alfabético
function mezclar(lista) {
  const claves = new Map(lista.map((x) => [x, crypto.getRandomValues(new Uint32Array(1))[0]]));
  return lista.sort((a, b) => claves.get(a) - claves.get(b));
}

// Acepta listas pegadas de Excel o Word: saca numeración, tabulaciones y espacios de más.
const leerRenglones = (texto) =>
  texto.split("\n").map((l) => l.replace(/\s+/g, " ").replace(/^\s*\d+\s*[.)-]?\s+/, "").trim()).filter(Boolean);

// Separa los renglones "CÓDIGO nombre" (de una lista descargada antes) de los nombres nuevos.
function separarCodigos(renglones, alumnos) {
  const conocidos = new Set(alumnos.map((a) => a.codigo));
  const porCodigo = new Map(), nuevos = [];
  for (const r of renglones) {
    const [, codigo, nombre] = r.match(/^([A-Z\d]{5}) (.+)$/) ?? [];
    if (conocidos.has(codigo)) porCodigo.set(codigo, nombre);
    else if (codigo && /\d/.test(codigo)) throw new ErrorApi(`El código ${codigo} no es de este curso. Revisá que la lista sea la correcta.`, 400);
    else nuevos.push(r);
  }
  return { porCodigo, nuevos };
}

function verificarNombres(nombres) {
  const vistos = new Set();
  for (const n of nombres) {
    if (n.length > 80) throw new ErrorApi(`“${n.slice(0, 30)}…” tiene más de 80 letras.`, 400);
    if (vistos.has(n.toLocaleLowerCase("es"))) throw new ErrorApi(`“${n}” está dos veces. Agregale algo que los distinga, como el segundo nombre.`, 400);
    vistos.add(n.toLocaleLowerCase("es"));
  }
}

function descargarCodigos(curso) {
  const filas = curso.alumnos.map((a) => [a.codigo, a.nombre ?? ""]);
  const hoja = (orden) => ({ anchos: [12, 40], filas: [["Código", "Nombre"], ...[...filas].sort((a, b) => a[orden].localeCompare(b[orden], "es"))] });
  descargar(crearExcel({ "Por código": hoja(0), "Por nombre": hoja(1) }), `Códigos - ${curso.nombre}.xlsx`);
}

// --- Pantalla ---

export async function vistaCurso(id) {
  const curso = id ? await api("GET", `/cursos/${id}`) : { nombre: "", alumnos: [] };
  (await nombrar(curso.alumnos)).sort(porEtiqueta);
  const conNombres = abierta();

  const filas = curso.alumnos.map((alumno) => {
    const entrada = conNombres && h("input", { value: alumno.nombre ?? "", maxlength: 80, placeholder: "Sin nombre", "aria-label": `Nombre de ${alumno.codigo}` });
    const nodo = h("li", { class: "alumno con-codigo" }, h("span", { class: "codigo" }, alumno.codigo), entrada || h("span"),
      h("button", { type: "button", class: "icono", "aria-label": `Quitar a ${etiqueta(alumno)}`, onclick: () => nodo.remove() }, icono("quitar")));
    return { alumno, entrada, nodo };
  });
  const nuevos = h("textarea", { autocapitalize: "words", spellcheck: "false", placeholder: "Castro, Damaris\nRíos, Joaquín" });
  const estadoArchivo = h("p", { class: "ayuda", role: "status" });
  const archivo = h("input", {
    type: "file", accept: ".xlsx,.csv,.txt,.xls", hidden: true,
    onchange: () => intentar(async () => {
      const [elegido] = archivo.files;
      archivo.value = "";
      if (!elegido) return;
      const renglones = await leerListado(elegido);
      nuevos.value = [...leerRenglones(nuevos.value), ...renglones].join("\n");
      estadoArchivo.textContent = `Se leyeron ${cuantos(renglones.length, "nombre", "nombres")}. Revisalos antes de guardar.`;
    }),
  });

  const guardar = async (datos) => {
    const quedan = filas.filter((f) => f.nodo.isConnected);
    const { porCodigo, nuevos: agregados } = separarCodigos(leerRenglones(nuevos.value), quedan.map((f) => f.alumno));
    const nombres = new Map(quedan.map(({ alumno, entrada }) => [alumno, porCodigo.get(alumno.codigo) ?? (entrada ? entrada.value.trim() : null)]));
    const vacio = quedan.find(({ alumno }) => alumno.nombre && nombres.get(alumno) === "");
    if (vacio) throw new ErrorApi(`${vacio.alumno.codigo} quedó sin nombre. Escribilo de nuevo, o quitá al alumno con la cruz.`, 400);
    verificarNombres([...nombres.values(), ...agregados].filter(Boolean));

    const quitados = curso.alumnos.length - quedan.length;
    if (quitados > 0 && !(await confirmar(`¿Quitar ${cuantos(quitados, "alumno", "alumnos")}?`,
      "Si ya tienen hojas corregidas, esas hojas quedan sin asignar.", "Quitar"))) return;
    if ((agregados.length || porCodigo.size) && !(await asegurar())) return;

    const usados = new Set(curso.alumnos.map((a) => a.codigo));
    const cuerpo = {
      nombre: datos.get("nombre"),
      alumnos: await Promise.all([
        ...quedan.map(async ({ alumno: a }) => {
          const nombre = nombres.get(a);
          return { id: a.id, codigo: a.codigo, nombre_cifrado: nombre && nombre !== a.nombre ? await cifrarNombre(nombre, a.codigo) : a.nombre_cifrado };
        }),
        ...mezclar(agregados.map((nombre) => ({ nombre }))).map(async ({ nombre }) => {
          const codigo = codigoNuevo(usados);
          return { codigo, nombre_cifrado: await cifrarNombre(nombre, codigo) };
        }),
      ]),
    };
    const guardado = await (id ? api("PUT", `/cursos/${id}`, cuerpo) : api("POST", "/cursos", cuerpo));
    avisar(agregados.length ? `Curso guardado. Se ${agregados.length === 1 ? "generó 1 código" : `generaron ${agregados.length} códigos`}.` : "Curso guardado.");
    if (id) recargar();
    else location.hash = `#/curso/${guardado.id}`;
  };

  mostrar(
    volver("#/cursos", "Cursos"),
    h("div", { class: "titulo" }, h("h1", null, id ? curso.nombre : "Crear curso"),
      curso.alumnos.length > 0 && h("button", {
        class: "boton", onclick: async () => {
          if (conNombres) descargarCodigos(curso);
          else if (await abrir()) recargar();
        },
      }, conNombres ? "Descargar lista de códigos" : "Mostrar nombres")),
    conNombres && curso.alumnos.length > 0 && h("p", null, "Usá la lista de códigos para repartir las hojas. Guardala: también sirve para recuperar los nombres si olvidás tu frase secreta."),
    !conNombres && curso.alumnos.length > 0 && h("p", { class: "aviso neutro" }, "Los alumnos se ven con su código. Mostrá los nombres para editarlos."),
    h("section", { class: "papel" }, formulario({ boton: "Guardar curso", alEnviar: guardar },
      campo("Nombre del curso", h("input", { name: "nombre", value: curso.nombre, maxlength: 80, placeholder: "5to año B" })),
      filas.length > 0 && h("fieldset", null, h("legend", null, "Alumnos"), h("ul", { class: "lista" }, filas.map((f) => f.nodo))),
      h("div", { class: "campo" },
        campo(id ? "Agregar alumnos" : "Alumnos", nuevos, "Un nombre por línea. Podés pegar la lista o subir un archivo de Excel. Los nombres se cifran antes de salir de este dispositivo."),
        h("div", null, archivo, h("button", { type: "button", class: "boton", onclick: () => archivo.click() }, icono("subir"), "Subir listado")),
        estadoArchivo))),
    id && h("button", {
      class: "enlace peligro",
      onclick: async () => {
        if (!(await confirmar("¿Borrar este curso?", "Se borra la lista de alumnos. Los exámenes quedan, pero sus hojas quedan sin asignar.", "Borrar curso"))) return;
        await intentar(async () => { await api("DELETE", `/cursos/${id}`); location.hash = "#/cursos"; });
      },
    }, "Borrar curso"));
}
