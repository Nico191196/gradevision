// Lee y escribe planillas de Excel (.xlsx) sin salir del navegador, para que
// los nombres no pasen por el servidor. Un .xlsx es un zip con archivos XML.
import { ErrorApi } from "./base.js";

const texto = new TextEncoder();
const legible = new TextDecoder();

// --- Zip ---

const TABLA_CRC = Array.from({ length: 256 }, (_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n >>> 0;
});
const crc32 = (bytes) => ~bytes.reduce((c, b) => TABLA_CRC[(c ^ b) & 255] ^ (c >>> 8), -1) >>> 0;

function armarZip(archivos) {
  const partes = [], indice = [];
  let posicion = 0;
  for (const [nombre, contenido] of Object.entries(archivos)) {
    const n = texto.encode(nombre), datos = texto.encode(contenido);
    // Campos comunes a la entrada y al índice: versión, UTF-8, sin comprimir, fecha fija, crc, tamaños
    const comun = new DataView(new ArrayBuffer(26));
    [[0, 20], [2, 0x800], [4, 0], [6, 0], [8, 0x21], [22, n.length], [24, 0]].forEach(([p, v]) => comun.setUint16(p, v, true));
    [[10, crc32(datos)], [14, datos.length], [18, datos.length]].forEach(([p, v]) => comun.setUint32(p, v, true));
    const cola = new DataView(new ArrayBuffer(14));
    cola.setUint32(10, posicion, true);
    partes.push(Uint8Array.of(0x50, 0x4b, 3, 4), comun.buffer, n, datos);
    indice.push(Uint8Array.of(0x50, 0x4b, 1, 2, 20, 0), comun.buffer, cola.buffer, n);
    posicion += 30 + n.length + datos.length;
  }
  const largo = indice.reduce((s, p) => s + p.byteLength, 0), cantidad = Object.keys(archivos).length;
  const fin = new DataView(new ArrayBuffer(22));
  fin.setUint32(0, 0x06054b50, true);
  fin.setUint16(8, cantidad, true);
  fin.setUint16(10, cantidad, true);
  fin.setUint32(12, largo, true);
  fin.setUint32(16, posicion, true);
  return new Blob([...partes, ...indice, fin.buffer], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
}

async function abrirZip(bytes) {
  const v = new DataView(bytes.buffer);
  let fin = bytes.length - 22;
  while (fin >= 0 && v.getUint32(fin, true) !== 0x06054b50) fin--;
  if (fin < 0) throw new Error("no es un zip");
  const archivos = {};
  let p = v.getUint32(fin + 16, true);
  for (let i = v.getUint16(fin + 10, true); i > 0; i--) {
    const metodo = v.getUint16(p + 10, true), comprimido = v.getUint32(p + 20, true), largo = v.getUint32(p + 24, true);
    const n = v.getUint16(p + 28, true), inicio = v.getUint32(p + 42, true);
    const nombre = legible.decode(bytes.subarray(p + 46, p + 46 + n));
    const desde = inicio + 30 + v.getUint16(inicio + 26, true) + v.getUint16(inicio + 28, true);
    archivos[nombre] = async () => {
      if (largo > 20_000_000) throw new Error("demasiado grande");
      const datos = bytes.subarray(desde, desde + comprimido);
      if (metodo === 0) return legible.decode(datos);
      return new Response(new Blob([datos]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
    };
    p += 46 + n + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
  }
  return archivos;
}

// --- Escribir ---

const escapar = (s) => String(s).replace(/[\0-\x08\x0b\x0c\x0e-\x1f]/g, "").replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
const columna = (i) => String.fromCharCode(65 + i);

// hojas: { "Nombre de la hoja": { anchos: [30, 10], filas: [["Título", ...], [...]] } }
// La primera fila va en negrita. Los números quedan como números.
export function crearExcel(hojas) {
  const nombres = Object.keys(hojas);
  const XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
  const NS = "http://schemas.openxmlformats.org";
  const archivos = {
    "[Content_Types].xml": `${XML}<Types xmlns="${NS}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${nombres.map((_, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join("")}</Types>`,
    "_rels/.rels": `${XML}<Relationships xmlns="${NS}/package/2006/relationships"><Relationship Id="rId1" Type="${NS}/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    "xl/workbook.xml": `${XML}<workbook xmlns="${NS}/spreadsheetml/2006/main" xmlns:r="${NS}/officeDocument/2006/relationships"><sheets>${nombres.map((n, i) => `<sheet name="${escapar(n)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join("")}</sheets></workbook>`,
    "xl/_rels/workbook.xml.rels": `${XML}<Relationships xmlns="${NS}/package/2006/relationships">${nombres.map((_, i) => `<Relationship Id="rId${i + 1}" Type="${NS}/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join("")}<Relationship Id="rId${nombres.length + 1}" Type="${NS}/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`,
    "xl/styles.xml": `${XML}<styleSheet xmlns="${NS}/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf/><xf fontId="1" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`,
  };
  nombres.forEach((nombre, i) => {
    const { anchos, filas } = hojas[nombre];
    archivos[`xl/worksheets/sheet${i + 1}.xml`] = `${XML}<worksheet xmlns="${NS}/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${anchos.map((a, c) => `<col min="${c + 1}" max="${c + 1}" width="${a}" customWidth="1"/>`).join("")}</cols><sheetData>${filas.map((fila, f) => `<row r="${f + 1}">${fila.map((valor, c) => {
      const ref = `r="${columna(c)}${f + 1}"${f === 0 ? ' s="1"' : ""}`;
      return typeof valor === "number" ? `<c ${ref}><v>${valor}</v></c>` : `<c ${ref} t="inlineStr"><is><t xml:space="preserve">${escapar(valor)}</t></is></c>`;
    }).join("")}</row>`).join("")}</sheetData></worksheet>`;
  });
  return armarZip(archivos);
}

export function descargar(blob, nombre) {
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre.replace(/[^\p{L}\d ._-]/gu, "").trim();
  enlace.click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

// --- Leer un listado ---

async function filasDeExcel(bytes) {
  const archivos = await abrirZip(bytes);
  const xml = async (nombre) => new DOMParser().parseFromString(await archivos[nombre](), "text/xml");
  // Las hojas pueden tener cualquier nombre interno: el libro dice cuál es la primera
  const primera = (await xml("xl/workbook.xml")).getElementsByTagNameNS("*", "sheet")[0];
  const rel = [...primera.attributes].find((a) => a.localName === "id" && a.namespaceURI)?.value;
  const relaciones = [...(await xml("xl/_rels/workbook.xml.rels")).getElementsByTagNameNS("*", "Relationship")];
  const destino = relaciones.find((r) => r.getAttribute("Id") === rel).getAttribute("Target");
  const juntar = (nodo) => [...nodo.getElementsByTagNameNS("*", "t")].filter((t) => t.parentNode.localName !== "rPh").map((t) => t.textContent).join("");
  const comunes = archivos["xl/sharedStrings.xml"] ? [...(await xml("xl/sharedStrings.xml")).getElementsByTagNameNS("*", "si")].map(juntar) : [];
  const hoja = await xml(destino.startsWith("/") ? destino.slice(1) : `xl/${destino}`);
  return [...hoja.getElementsByTagNameNS("*", "row")].map((fila) => [...fila.getElementsByTagNameNS("*", "c")].map((c) => {
    const valor = c.getElementsByTagNameNS("*", "v")[0]?.textContent ?? "";
    return c.getAttribute("t") === "s" ? comunes[Number(valor)] ?? "" : c.getAttribute("t") === "inlineStr" ? juntar(c) : valor;
  }));
}

function filasDeTexto(bytes, esCsv) {
  let contenido;
  try {
    contenido = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    contenido = new TextDecoder("windows-1252").decode(bytes); // así guarda Excel los .csv
  }
  const lineas = contenido.split(/\r?\n/);
  const separador = contenido.includes("\t") ? "\t" : contenido.includes(";") ? ";" : esCsv ? "," : null;
  if (!separador) return lineas.map((l) => [l]);
  return lineas.map((l) => l.match(new RegExp(`("([^"]|"")*"|[^${separador}]*)(${separador}|$)`, "g"))
    .map((c) => c.replace(new RegExp(`${separador}$`), "").replace(/^"(.*)"$/, "$1").replaceAll('""', '"')));
}

const ES_TITULO = /^(apellidos?|nombres?|alumn[oa]s?|estudiantes?|apellidos? y nombres?|nombres? y apellidos?|c[oó]digo|dni|documento|legajo|n[°ºro.]*|orden|curso|e-?mail|correo)$/i;
const ES_COLUMNA_DE_NOMBRE = /apellido|nombre|alumn|estudiante/i;

// Devuelve un renglón por alumno. Junta apellido y nombre si vienen en columnas
// separadas y descarta números, correos y títulos: no hace falta subir un DNI.
export async function leerListado(archivo) {
  if (/\.xls$/i.test(archivo.name)) throw new ErrorApi("Ese archivo es de un Excel viejo (.xls). Guardalo como .xlsx y subilo de nuevo.", 400);
  if (archivo.size > 5_000_000) throw new ErrorApi("El archivo es muy grande para ser un listado. Revisá que sea el correcto.", 400);
  let filas;
  try {
    const bytes = new Uint8Array(await archivo.arrayBuffer());
    filas = /\.xlsx$/i.test(archivo.name) ? await filasDeExcel(bytes) : filasDeTexto(bytes, /\.csv$/i.test(archivo.name));
  } catch {
    throw new ErrorApi("No se pudo leer el archivo. Probá con un .xlsx o .csv, o pegá los nombres a mano.", 400);
  }
  const limpias = filas.map((f) => f.map((c) => c.replace(/\s+/g, " ").trim()).filter((c) => /\p{L}/u.test(c) && !c.includes("@")));
  // Si hay una fila de títulos ("Apellido", "Nombre"...), lo de arriba es el encabezado de la planilla
  const esTitulos = (f) => f.length > 0 && f.every((c) => ES_TITULO.test(c));
  const titulos = limpias.findIndex((f) => esTitulos(f) && f.some((c) => ES_COLUMNA_DE_NOMBRE.test(c)));
  const renglones = limpias.slice(titulos + 1).filter((f) => f.length && !esTitulos(f)).map((f) => f.join(" "));
  if (!renglones.length) throw new ErrorApi("No se encontraron nombres en el archivo.", 400);
  return renglones;
}
