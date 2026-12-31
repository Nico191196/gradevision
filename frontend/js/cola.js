// Cola de fotos: las achica, las manda de a una y reintenta si se corta internet.
// Vive fuera de las pantallas, así sigue trabajando mientras se navega.
import { api, h } from "./base.js";

const LADO = 2400;
const pendientes = []; // { examen, archivo, vista, estado: "espera" | "enviando" | "sin-red" | "error", mensaje, blob }
let trabajando = false;
// Fotos originales de hojas sin asignar. Quedan solo en la memoria de esta
// página: el servidor tapa el encabezado antes de guardar.
const originales = new Map(); // id de hoja -> URL local
export const originalDe = (hojaId) => originales.get(hojaId);
export function olvidarOriginal(hojaId) {
  URL.revokeObjectURL(originales.get(hojaId));
  originales.delete(hojaId);
}
let alCambiar = () => {};

export const deExamen = (examen) => pendientes.filter((p) => p.examen === examen);
export const cuandoCambie = (f) => { alCambiar = f; };

export function agregar(examen, archivos) {
  for (const archivo of archivos) pendientes.push({ examen, archivo, vista: URL.createObjectURL(archivo), estado: "espera" });
  alCambiar(examen);
  trabajar();
}

export function quitar(item, conservarVista = false) {
  if (!conservarVista) URL.revokeObjectURL(item.vista);
  pendientes.splice(pendientes.indexOf(item), 1);
  alCambiar(item.examen);
}

export function vaciar() {
  pendientes.splice(0).forEach((p) => URL.revokeObjectURL(p.vista));
  [...originales.keys()].forEach(olvidarOriginal);
}

export function reintentar() {
  for (const p of pendientes) if (p.estado === "sin-red") p.estado = "espera";
  trabajar();
}

async function achicar(archivo) {
  try {
    const mapa = await createImageBitmap(archivo, { imageOrientation: "from-image" });
    const factor = Math.min(1, LADO / Math.max(mapa.width, mapa.height));
    const lienzo = h("canvas", { width: Math.round(mapa.width * factor), height: Math.round(mapa.height * factor) });
    lienzo.getContext("2d").drawImage(mapa, 0, 0, lienzo.width, lienzo.height);
    mapa.close();
    return (await new Promise((r) => lienzo.toBlob(r, "image/jpeg", 0.85))) ?? archivo;
  } catch {
    return archivo; // el navegador no la pudo abrir: que decida el servidor
  }
}

const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

async function enviar(item) {
  item.blob ??= await achicar(item.archivo);
  for (let intento = 0; ; intento++) {
    const datos = new FormData();
    datos.append("foto", item.blob, "hoja.jpg");
    try {
      return await api("POST", `/examenes/${item.examen}/hojas`, datos);
    } catch (error) {
      if (error.estado !== 0 || intento === 2) throw error;
      await esperar(2000 * (intento + 1));
    }
  }
}

async function trabajar() {
  if (trabajando) return;
  trabajando = true;
  let item;
  while ((item = pendientes.find((p) => p.estado === "espera"))) {
    item.estado = "enviando";
    alCambiar(item.examen);
    try {
      const hoja = await enviar(item);
      if (pendientes.includes(item)) {
        const guardar = !hoja.alumno && !originales.has(hoja.id);
        if (guardar) originales.set(hoja.id, item.vista);
        quitar(item, guardar);
      }
      alCambiar(item.examen, hoja);
    } catch (error) {
      if (error.estado === 0) {
        // Sin conexión: se frenan todas y se retoman juntas
        for (const p of pendientes) if (p.estado === "espera" || p === item) p.estado = "sin-red";
      } else {
        item.estado = "error";
        item.mensaje = error.message ?? "No se pudo corregir esta foto.";
      }
      alCambiar(item.examen);
    }
  }
  trabajando = false;
}

addEventListener("online", reintentar);
addEventListener("beforeunload", (e) => { if (pendientes.some((p) => p.estado !== "error")) e.preventDefault(); });
