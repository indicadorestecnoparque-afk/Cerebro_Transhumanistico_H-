// Aplicación principal: menú, enrutador por hash (#/seccion) y consulta periódica del estado.
import { api } from "./api.js";
import { icono } from "./icons.js";
import bienvenida from "./views/bienvenida.js";
import deteccion from "./views/deteccion.js";
import memoria from "./views/memoria.js";
import historial from "./views/historial.js";
import { vistaPendiente } from "./views/pendiente.js";
import * as conexion from "./conexion.js";

const INTERVALO_ESTADO_MS = 350;   // las cajas de la IA se actualizan casi 3 veces por segundo

const SECCIONES = [
  { id: "bienvenida", texto: "Bienvenida", icono: "inicio", vista: bienvenida },
  { id: "deteccion", texto: "Detección", icono: "camara", vista: deteccion, requiereConexion: true },
  { id: "ensenanza", texto: "Enseñanza", icono: "ensenanza", requiereConexion: true,
    vista: vistaPendiente("Enseñanza conversacional", "El sistema pregunta y el operador responde; lo aprendido se guarda en la memoria.", "ensenanza", 4) },
  { id: "memoria", texto: "Memoria", icono: "memoria", vista: memoria },
  { id: "historial", texto: "Historial", icono: "historial", vista: historial },
  { id: "operador", texto: "Operador", icono: "usuario",
    vista: vistaPendiente("Perfil del operador", "Información del operador y del sistema.", "usuario", 6) },
];

const INDICADOR = {
  buscando: { texto: "Buscando dispositivo", icono: "lupa" },
  modo_ap: { texto: "Modo configuración (AP)", icono: "wifi" },
  conectado: { texto: "Conectado", icono: "check" },
  sin_conexion: { texto: "Sin conexión", icono: "x" },
  reconectando: { texto: "Reconectando…", icono: "recargar" },
  servidor: { texto: "Servidor no disponible", icono: "x" },
};

let estado = null;
let vistaActual = null;
let seccionActual = null;
const $vista = document.getElementById("vista");

// Detección y Enseñanza se bloquean mientras el dispositivo nunca se ha conectado
// (buscando / modo AP). Si la conexión se pierde después, Detección sigue disponible (P07).
function bloqueada(sec) {
  return sec.requiereConexion && (!estado || ["buscando", "modo_ap", "servidor"].includes(estado.estado));
}

function pintarMenu() {
  const menu = document.getElementById("menu");
  // Mientras Detección esté bloqueada, los botones «Ir al panel de detección» se ven deshabilitados
  document.body.classList.toggle("sin-dispositivo", bloqueada(SECCIONES.find((x) => x.id === "deteccion")));
  menu.innerHTML = SECCIONES.map((s) => {
    const bloq = bloqueada(s);
    return `<a href="#/${s.id}" data-id="${s.id}" class="${s.id === seccionActual ? "activo" : ""} ${bloq ? "bloqueado" : ""}"
              ${bloq ? 'aria-disabled="true" title="Se habilita cuando el dispositivo esté conectado"' : ""}>
              ${icono(s.icono)}<span>${s.texto}</span>${bloq ? icono("candado", "candado") : ""}</a>`;
  }).join("") + `<div class="menu-pie"><strong>Fase 1</strong><small>Módulo de Visión</small></div>`;
}

function pintarIndicador() {
  const est = estado ? estado.estado : "servidor";
  const cfg = INDICADOR[est] || INDICADOR.buscando;
  const el = document.getElementById("indicador-conexion");
  el.className = `capsula ${est === "servidor" ? "sin_conexion" : est}`;
  el.innerHTML = `${icono(cfg.icono)}${cfg.texto}`;

  // Aviso cuando se está usando el simulador aunque el .env diga que hay un ESP32
  let chip = document.getElementById("chip-simulador");
  const usandoSimulador = estado && estado.modo_camara === "simulador" && estado.modo_configurado === "esp32";
  if (usandoSimulador && !chip) {
    chip = document.createElement("button");
    chip.id = "chip-simulador";
    chip.className = "capsula modo_ap chip-simulador";
    chip.title = "Volver a buscar el dispositivo real";
    chip.innerHTML = `${icono("prueba")}Simulador · usar el dispositivo`;
    chip.onclick = async () => {
      await api.cambiarModo("esp32").catch(() => {});
      location.hash = "#/conexion";
    };
    el.before(chip);
  } else if (!usandoSimulador && chip) {
    chip.remove();
  }

  // Botón «Apagar sistema»: solo cuando Cerebro H+ se abrió como aplicación
  let apagar = document.getElementById("btn-apagar");
  if (estado && estado.modo_app && !apagar) {
    apagar = document.createElement("button");
    apagar.id = "btn-apagar";
    apagar.className = "icono-btn";
    apagar.title = "Apagar Cerebro H+";
    apagar.setAttribute("aria-label", "Apagar Cerebro H+");
    apagar.innerHTML = icono("apagar");
    apagar.onclick = apagarSistema;
    document.querySelector(".barra-acciones").appendChild(apagar);
  }
}

async function apagarSistema() {
  if (!confirm("¿Apagar Cerebro H+? Se detendrá el servidor y la conexión con la cámara.")) return;
  try { await api.apagar(); } catch { /* el servidor ya se está apagando */ }
  apagado = true;
  document.body.innerHTML = `<div class="apagado"><div class="marca-logo">H+</div>
    <h2>Cerebro H+ se apagó</h2><p>Ya puede cerrar esta ventana.</p></div>`;
  setTimeout(() => window.close(), 1500);
}

function pintarPruebas() {
  const cont = document.getElementById("pruebas");
  if (!estado || !estado.escenarios_habilitados) { cont.classList.add("oculto"); return; }
  if (!cont.dataset.listo) {
    cont.innerHTML = `
      <button type="button" id="pruebas-abrir">${icono("prueba")}Pruebas (simulador)</button>
      <div class="pruebas-panel oculto" id="pruebas-panel">
        <h4>Escenarios de prueba</h4>
        <p>Solo en modo simulador. Sirven para probar las pantallas P01 y P07 sin desconectar el ESP32.</p>
        <button data-esc="sin_conexion" data-dur="20">✕ Perder la conexión (20 s)</button>
        <button data-esc="imagen_danada">▧ Enviar una imagen dañada</button>
        <button data-esc="modo_ap">⌁ Poner el dispositivo en modo AP</button>
        <button data-esc="normal">✓ Volver a la normalidad</button>
      </div>`;
    cont.dataset.listo = "1";
    cont.querySelector("#pruebas-abrir").onclick = () => cont.querySelector("#pruebas-panel").classList.toggle("oculto");
    cont.querySelectorAll("[data-esc]").forEach((b) => {
      b.onclick = async () => {
        try { await api.escenario(b.dataset.esc, Number(b.dataset.dur || 20)); } catch (e) { alert(e.message); }
        cont.querySelector("#pruebas-panel").classList.add("oculto");
        refrescar();
      };
    });
  }
  cont.classList.remove("oculto");
}

function navegar() {
  let id = (location.hash.replace(/^#\/?/, "") || "bienvenida").split("?")[0];
  // #/conexion: pantalla de conexión encima de la Bienvenida (viene de la presentación)
  if (id === "conexion") {
    conexion.mostrar();
    conexion.actualizar(estado);
    id = "bienvenida";
  } else {
    conexion.ocultar();
  }
  let sec = SECCIONES.find((s) => s.id === id) || SECCIONES[0];
  if (bloqueada(sec)) {               // no se puede entrar a Detección sin conexión inicial
    sec = SECCIONES[0];
    if (!location.hash.startsWith("#/conexion") && location.hash !== "#/bienvenida") {
      history.replaceState(null, "", "#/bienvenida");
    }
  }
  if (sec.id === seccionActual && vistaActual) return;
  if (vistaActual && vistaActual.salir) vistaActual.salir();
  seccionActual = sec.id;
  vistaActual = sec.vista;
  document.getElementById("titulo-vista").textContent = vistaActual.titulo;
  document.getElementById("subtitulo-vista").textContent = vistaActual.subtitulo;
  document.title = `${vistaActual.titulo} · Cerebro H+`;
  $vista.innerHTML = "";
  vistaActual.render($vista, estado);
  pintarMenu();
  $vista.focus({ preventScroll: true });
}

let consultando = false;
let apagado = false;
async function refrescar() {
  if (consultando || apagado) return;            // evita consultas superpuestas si el servidor tarda
  consultando = true;
  try {
    estado = await api.estado();
  } catch {
    estado = null;                    // el backend no responde
  } finally {
    consultando = false;
  }
  pintarIndicador();
  pintarMenu();
  pintarPruebas();
  conexion.actualizar(estado);
  // si la sección actual quedó bloqueada (p. ej., volvió a modo AP), regresar a Bienvenida
  const sec = SECCIONES.find((s) => s.id === seccionActual);
  if (sec && bloqueada(sec)) navegar();
  else if (vistaActual && vistaActual.actualizar) vistaActual.actualizar(estado);
}

document.getElementById("btn-notificaciones").innerHTML = icono("campana");
document.querySelector(".avatar").innerHTML = icono("usuario");
document.getElementById("menu").addEventListener("click", (e) => {
  const a = e.target.closest("a.bloqueado");
  if (a) e.preventDefault();
});
window.addEventListener("hashchange", navegar);
// Aviso al servidor de que la ventana se cierra (en modo aplicación se apaga a los pocos segundos;
// si solo se recargó la página, vuelve a consultar y no se apaga)
window.addEventListener("pagehide", () => { if (!apagado) navigator.sendBeacon("/api/sistema/cerrando"); });

// La pantalla de conexión se arma de inmediato (antes de la primera consulta al servidor)
if (location.hash.startsWith("#/conexion")) conexion.mostrar();
await refrescar();
navegar();
setInterval(refrescar, INTERVALO_ESTADO_MS);
