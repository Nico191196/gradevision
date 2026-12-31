// Cifrado de los nombres de los alumnos. Todo pasa en este navegador: el
// servidor nunca recibe la frase secreta ni un nombre legible.
//
//   frase secreta -> (PBKDF2) -> llave de la frase -> abre -> llave de nombres -> abre -> nombres
//
// Hay dos llaves para poder cambiar la frase sin volver a cifrar cada nombre.
import { api, avisar, campo, dialogo, ErrorApi, formulario, h } from "./base.js";
import { PALABRAS } from "./palabras.js";

const VUELTAS = 600_000; // hace lento probar frases al azar
const LARGO_MINIMO = 14;
const BLOQUE = 64; // los nombres se rellenan hasta múltiplos de esto, para no revelar su largo
const texto = new TextEncoder();

let correo = null;
let guardada = null; // lo que tiene el servidor: { datos, version }
let llave = null; // CryptoKey de los nombres, solo si está abierta

const aB64 = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes)));
const deB64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const alAzar = (n) => crypto.getRandomValues(new Uint8Array(n));

async function cifrar(clave, bytes, contexto) {
  const iv = alAzar(12);
  const cifrado = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: texto.encode(contexto) }, clave, bytes);
  return aB64([...iv, ...new Uint8Array(cifrado)]);
}

async function descifrar(clave, b64, contexto) {
  const todo = deB64(b64);
  return new Uint8Array(await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: todo.slice(0, 12), additionalData: texto.encode(contexto) }, clave, todo.slice(12)));
}

async function llaveDeFrase(frase, sal, vueltas) {
  const base = await crypto.subtle.importKey("raw", texto.encode(normalizar(frase)), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt: sal, iterations: vueltas }, base,
    { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}
// Mayúsculas y espacios de más no cambian la frase
const normalizar = (frase) => frase.normalize("NFKC").trim().replace(/\s+/g, " ").toLowerCase();

const importar = (bytes) => crypto.subtle.importKey("raw", bytes, "AES-GCM", false, ["encrypt", "decrypt"]);

async function envolver(bytes, frase, id) {
  const sal = alAzar(16);
  return { v: 1, id, vueltas: VUELTAS, sal: aB64(sal), llave: await cifrar(await llaveDeFrase(frase, sal, VUELTAS), bytes, id) };
}

async function desenvolver(datos, frase) {
  try {
    return await descifrar(await llaveDeFrase(frase, deB64(datos.sal), datos.vueltas), datos.llave, datos.id);
  } catch {
    throw new ErrorApi("Esa no es la frase secreta. Revisá que esté escrita igual.", 400);
  }
}

// --- Recordar la llave en este dispositivo (sin la frase, y sin que se pueda extraer) ---

function almacen(modo, accion) {
  return new Promise((listo) => {
    const pedido = indexedDB.open("gradevision", 1);
    pedido.onupgradeneeded = () => pedido.result.createObjectStore("llaves");
    pedido.onerror = () => listo(null);
    pedido.onsuccess = () => {
      const base = pedido.result;
      const operacion = accion(base.transaction("llaves", modo).objectStore("llaves"));
      operacion.onsuccess = () => { base.close(); listo(operacion.result); };
      operacion.onerror = () => { base.close(); listo(null); };
    };
  }).catch(() => null);
}

// --- Estado ---

export const existe = () => Boolean(guardada?.datos);
export const abierta = () => Boolean(llave);

export async function iniciar(email) {
  if (correo === email && guardada) return;
  correo = email;
  guardada = await api("GET", "/boveda");
  const recordada = guardada.datos && await almacen("readonly", (a) => a.get(email));
  if (recordada?.id === guardada.datos?.id) llave = recordada?.llave ?? null;
}

export async function cerrar({ olvidar = true } = {}) {
  llave = guardada = correo = null;
  if (olvidar) await almacen("readwrite", (a) => a.clear());
}

async function abrirCon(bytes, recordar) {
  llave = await importar(bytes);
  if (recordar) await almacen("readwrite", (a) => a.put({ id: guardada.datos.id, llave }, correo));
}

const guardar = async (datos, olvidarNombres = false) => {
  guardada = await api("PUT", "/boveda", { datos, version: guardada.version, olvidar_nombres: olvidarNombres });
};

// --- Nombres ---

export async function cifrarNombre(nombre, codigo) {
  const bytes = texto.encode(nombre);
  const relleno = new Uint8Array(Math.ceil(bytes.length / BLOQUE) * BLOQUE);
  relleno.set(bytes);
  return `v1.${await cifrar(llave, relleno, codigo)}`;
}

// Agrega `nombre` a cada alumno: el legible si está abierta, null si no.
export async function nombrar(alumnos) {
  await Promise.all(alumnos.map(async (a) => {
    a.nombre = null;
    if (!llave || !a.nombre_cifrado) return;
    try {
      a.nombre = new TextDecoder().decode(await descifrar(llave, a.nombre_cifrado.slice(3), a.codigo)).replace(/\0+$/, "");
    } catch {
      a.nombre = null; // se muestra el código
    }
  }));
  return alumnos;
}

export const etiqueta = (alumno) => alumno.nombre ?? alumno.codigo;
export const porEtiqueta = (a, b) => etiqueta(a).localeCompare(etiqueta(b), "es");

// --- Diálogos ---

function verificarNavegador() {
  if (!globalThis.crypto?.subtle) {
    avisar("Para cargar nombres hay que abrir GradeVision con una dirección que empiece con https.", true);
    return false;
  }
  return true;
}

const casillaRecordar = () => h("label", { class: "casilla" }, h("input", { type: "checkbox", name: "recordar" }),
  h("span", null, "Recordar en este dispositivo", h("span", { class: "ayuda" }, "Solo si es tuyo. Se olvida al salir de la cuenta.")));

// La nueva se muestra entera, para poder copiarla en papel
const entradaFrase = (nombre, nueva) => h(nueva ? "textarea" : "input", {
  name: nombre, type: nueva ? null : "password", class: nueva ? "frase" : null, autocomplete: "off", autocapitalize: "none", spellcheck: "false", maxlength: 200,
});

function sugerir() {
  const limite = 65536 - (65536 % PALABRAS.length);
  const elegidas = [];
  while (elegidas.length < 6) {
    const [n] = crypto.getRandomValues(new Uint16Array(1));
    if (n < limite) elegidas.push(PALABRAS[n % PALABRAS.length]);
  }
  return elegidas.join(" ");
}

function camposFraseNueva() {
  const frase = entradaFrase("frase", true);
  return [
    campo("Frase secreta nueva", frase, `Al menos ${LARGO_MINIMO} letras. Que no sea la contraseña de tu cuenta.`),
    h("button", { type: "button", class: "enlace", onclick: () => { frase.value = sugerir(); } }, "Sugerir una frase"),
    h("label", { class: "casilla" }, h("input", { type: "checkbox", name: "anotada" }),
      h("span", null, "La anoté en un lugar seguro", h("span", { class: "ayuda" }, "Nadie la puede recuperar, ni quien administra GradeVision."))),
  ];
}

function revisarFraseNueva(datos) {
  if (normalizar(datos.get("frase")).length < LARGO_MINIMO) throw new ErrorApi(`La frase tiene que tener al menos ${LARGO_MINIMO} letras.`, 400);
  if (!datos.get("anotada")) throw new ErrorApi("Anotá la frase y marcá la casilla para seguir.", 400);
  return datos.get("frase");
}

// Muestra un diálogo y devuelve true si se completó, false si se canceló.
function preguntar(titulo, intro, boton, campos, alEnviar, ...extra) {
  if (!verificarNavegador()) return Promise.resolve(false);
  return new Promise((resolver) => {
    let bien = false;
    const nodo = dialogo(h("h2", null, titulo),
      formulario({ boton, alEnviar: async (datos) => { await alEnviar(datos); bien = true; nodo.close(); } },
        h("p", null, intro), campos),
      extra.map((e) => e(() => nodo.close())), h("button", { class: "enlace", onclick: () => nodo.close() }, "Cancelar"));
    nodo.addEventListener("close", () => resolver(bien));
  });
}

const crear = () => preguntar("Elegí una frase secreta",
  "Los nombres se cifran en este navegador con tu frase. El servidor solo guarda códigos y nombres ilegibles.",
  "Empezar", [camposFraseNueva(), casillaRecordar()], async (datos) => {
    const bytes = alAzar(32);
    await guardar(await envolver(bytes, revisarFraseNueva(datos), aB64(alAzar(12))));
    await abrirCon(bytes, datos.get("recordar"));
  });

export const abrir = () => preguntar("Mostrar los nombres", "Escribí tu frase secreta para ver los nombres en este dispositivo.",
  "Mostrar nombres", [campo("Frase secreta", entradaFrase("frase")), casillaRecordar()],
  async (datos) => abrirCon(await desenvolver(guardada.datos, datos.get("frase")), datos.get("recordar")),
  (cerrarDialogo) => h("button", { class: "enlace", onclick: async () => { cerrarDialogo(); if (await empezarDeNuevo()) recargar(); } }, "Olvidé la frase"));

export const asegurar = () => (abierta() ? Promise.resolve(true) : existe() ? abrir() : crear());

export const cambiarFrase = () => preguntar("Cambiar la frase secreta", "Los nombres quedan como están; solo cambia la frase que los abre.",
  "Cambiar frase", [campo("Frase secreta actual", entradaFrase("actual")), camposFraseNueva()], async (datos) => {
    const bytes = await desenvolver(guardada.datos, datos.get("actual"));
    await guardar(await envolver(bytes, revisarFraseNueva(datos), guardada.datos.id));
    avisar("Frase secreta cambiada.");
  });

export const empezarDeNuevo = () => preguntar("Empezar con otra frase",
  "Se borran los nombres guardados, porque sin la frase no se pueden abrir. Los códigos, las hojas y las notas quedan. "
  + "Después, en cada curso, subí la lista de códigos que descargaste para recuperar los nombres.",
  "Borrar nombres y seguir", [camposFraseNueva(), casillaRecordar()], async (datos) => {
    const bytes = alAzar(32);
    await guardar(await envolver(bytes, revisarFraseNueva(datos), aB64(alAzar(12))), true);
    await abrirCon(bytes, datos.get("recordar"));
    avisar("Listo. Volvé a cargar los nombres en cada curso.");
  });

export const recargar = () => dispatchEvent(new HashChangeEvent("hashchange"));

// Aviso con botón para las pantallas que muestran alumnos mientras está cerrada.
export const avisoCerrada = (alumnos) => existe() && !abierta() && alumnos.length > 0 && h("div", { class: "aviso neutro" },
  h("p", null, "Los alumnos se ven con su código."),
  h("div", null, h("button", { class: "boton", onclick: async () => { if (await abrir()) recargar(); } }, "Mostrar nombres")));
