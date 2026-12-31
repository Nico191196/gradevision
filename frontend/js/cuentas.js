import * as boveda from "./boveda.js";
import { api, avisar, campo, dialogo, formulario, h, mostrar } from "./base.js";

const muestra = () => {
  const fila = (numero, clases) => h("div", null, h("b", null, numero), clases.map((c, i) => h("span", { class: c }, "ABCD"[i])));
  return h("div", { class: "muestra", "aria-hidden": "true" },
    fila("1", [null, "bien", null, null]), fila("2", ["era", null, "mal", null]), fila("3", [null, null, null, "bien"]));
};

export async function vistaIngreso(alEntrar, registrando = false) {
  const config = registrando ? await api("GET", "/config") : null;
  const email = h("input", { name: "email", type: "email", autocomplete: "username", inputmode: "email", autocapitalize: "none" });
  const clave = h("input", { name: "clave", type: "password", autocomplete: registrando ? "new-password" : "current-password" });

  const campos = registrando
    ? [
        campo("Tu nombre", h("input", { name: "nombre", autocomplete: "name", maxlength: 80 })),
        campo("Correo electrónico", email),
        campo("Contraseña", clave, "Al menos 8 caracteres."),
        config.pide_codigo && campo("Código de invitación", h("input", { name: "codigo", autocomplete: "off", autocapitalize: "none" }), "Te lo da quien administra GradeVision."),
        h("p", { class: "ayuda" }, `Las fotos de las hojas se borran solas a los ${config.dias_fotos} días. Los nombres de los alumnos se guardan cifrados: solo se ven con tu frase secreta.`),
      ]
    : [campo("Correo electrónico", email), campo("Contraseña", clave)];

  mostrar(h("div", { class: "portada" },
    h("div", { class: "presentacion" }, h("h1", null, "GradeVision"), h("p", null, "Corregí exámenes de opción múltiple con la cámara del celular.")),
    !registrando && muestra(),
    h("section", { class: "papel" },
      h("h2", null, registrando ? "Crear cuenta" : "Ingresar"),
      formulario({
        boton: registrando ? "Crear cuenta" : "Ingresar",
        alEnviar: async (datos) => alEntrar(await api("POST", registrando ? "/registro" : "/ingresar", Object.fromEntries(datos))),
      }, campos),
      h("button", { class: "enlace", onclick: () => vistaIngreso(alEntrar, !registrando) },
        registrando ? "Ya tengo cuenta" : "Crear una cuenta"))));
}

export function vistaCuenta(usuario, alSalir) {
  const actual = h("input", { name: "actual", type: "password", autocomplete: "current-password" });
  const nueva = h("input", { name: "nueva", type: "password", autocomplete: "new-password" });

  const borrar = () => {
    const nodo = dialogo(h("h2", null, "Borrar la cuenta"),
      formulario({
        boton: "Borrar todo",
        alEnviar: async (datos) => {
          await api("POST", "/cuenta/borrar", { clave: datos.get("clave") });
          nodo.close();
          alSalir();
          avisar("Se borraron tu cuenta y todos sus datos.");
        },
      },
      h("p", null, "Se borran tus exámenes, cursos, alumnos, notas y fotos. No se puede deshacer."),
      campo("Escribí tu contraseña para confirmar", h("input", { name: "clave", type: "password", autocomplete: "current-password" }))),
      h("button", { class: "enlace", onclick: () => nodo.close() }, "Cancelar"));
  };

  mostrar(
    h("div", { class: "titulo" }, h("div", null, h("h1", null, usuario.nombre), h("p", { class: "suave" }, usuario.email)),
      h("button", { class: "boton", onclick: async () => { await api("POST", "/salir").catch(() => {}); alSalir(); } }, "Salir")),
    h("section", { class: "papel" }, h("h2", null, "Cambiar la contraseña"),
      formulario({
        boton: "Cambiar contraseña",
        alEnviar: async (datos) => {
          await api("POST", "/cuenta/clave", Object.fromEntries(datos));
          actual.value = nueva.value = "";
          avisar("Contraseña cambiada. Se cerró la sesión en tus otros dispositivos.");
        },
      }, h("div", { class: "dos" }, campo("Contraseña actual", actual), campo("Contraseña nueva", nueva, "Al menos 8 caracteres.")))),
    h("section", { class: "papel" }, h("h2", null, "Nombres de los alumnos"),
      h("p", null, !boveda.existe() ? "Vas a elegir una frase secreta cuando cargues tu primer curso. Con ella se cifran los nombres."
        : boveda.abierta() ? "Los nombres se ven en este dispositivo." : "Los nombres están cerrados en este dispositivo. Se ven los códigos."),
      boveda.existe() && h("div", { class: "acciones" },
        boveda.abierta()
          ? h("button", { class: "boton", onclick: async () => { await boveda.cerrar(); boveda.recargar(); } }, "Ocultar nombres")
          : h("button", { class: "boton", onclick: async () => { if (await boveda.abrir()) boveda.recargar(); } }, "Mostrar nombres"),
        h("button", { class: "boton", onclick: boveda.cambiarFrase }, "Cambiar frase secreta"))),
    h("button", { class: "enlace peligro", onclick: borrar }, "Borrar mi cuenta y todos los datos"));
}
