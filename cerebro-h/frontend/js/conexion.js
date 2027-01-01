// Pantalla de conexión (aparece después de la presentación, ruta #/conexion).
// Muestra el progreso real de la conexión con el dispositivo y, al conectar,
// pasa a la pantalla de Bienvenida. Si no encuentra el dispositivo en ~20 s,
// ofrece opciones en lugar de quedarse esperando.
import { api } from "./api.js";
import { icono } from "./icons.js";

const ESPERA_OPCIONES_MS = 20000;   // tiempo buscando antes de mostrar opciones
const RITMO_PASOS_MS = 250;         // los pasos se marcan de a uno, para que se note el avance
const PAUSA_LISTO_MS = 700;         // tiempo que se muestra «Dispositivo listo»

const $c = () => document.getElementById("conexion");
let activo = false;
let inicio = 0;
let objetivo = 0;      // pasos que ya se cumplieron según el estado real
let mostrados = 0;     // pasos marcados en pantalla (avanzan de a uno)
let reloj = null;
let terminado = false;
let ultimo = null;
let escuchando = false;

const PASOS = [
  () => "Servidor listo",
  () => "Base de datos lista",
  (e) => (e && e.modo_camara === "simulador" ? "Iniciando el simulador…" : "Buscando el dispositivo en la red…"),
  (e) => {
    if (e && e.modo_camara === "simulador") return "Simulador listo";
    if (e && e.estado === "conectado" && e.direccion) return `Dispositivo encontrado (${String(e.direccion).replace(/^https?:\/\//, "")})`;
    return "Dispositivo encontrado";
  },
  () => "Recibiendo imágenes",
];

function actualizarDesborda() {
  const cont = $c();
  if (!cont) return;
  const haySobra = cont.scrollHeight - cont.clientHeight > 4;
  const cercaDelFinal = cont.scrollTop + cont.clientHeight >= cont.scrollHeight - 4;
  cont.classList.toggle("desborda", haySobra && !cercaDelFinal);
}

function plantilla() {
  $c().innerHTML = `
    <div class="conexion-tarjeta" role="status" aria-live="polite">
      <div class="conexion-cab">
        <div class="marca-logo" aria-hidden="true">H+</div>
        <div><h2 id="cx-titulo">Conectando con el dispositivo</h2>
          <p id="cx-sub">ESP32-S3-CAM · red del laboratorio</p></div>
      </div>
      <div class="barra-progreso"><span id="cx-barra" style="width:0%"></span></div>
      <ul class="conexion-pasos" id="cx-pasos"></ul>
      <div id="cx-extra"></div>
    </div>`;
}

function pintarPasos(e) {
  const ul = document.getElementById("cx-pasos");
  if (!ul) return;
  ul.innerHTML = PASOS.map((t, i) => {
    let clase = "";
    if (i < mostrados) clase = "hecho";
    else if (i === mostrados && !terminado) clase = "trabajando";
    return `<li class="${clase}"><span class="cx-ic">${i < mostrados ? icono("check") : ""}</span>${t(e)}</li>`;
  }).join("");
  const barra = document.getElementById("cx-barra");
  barra.style.width = `${(mostrados / PASOS.length) * 100}%`;
  barra.classList.toggle("lista", terminado);
  actualizarDesborda();
}

function opciones(motivo) {
  const extra = document.getElementById("cx-extra");
  if (extra.dataset.motivo === motivo) return;
  extra.dataset.motivo = motivo;
  const textos = {
    no_encontrado: "No encontramos el dispositivo en la red. Revise que esté encendido y conectado al Wi-Fi.",
    modo_ap: "El dispositivo está en modo configuración (punto de acceso). Configure la red del laboratorio para continuar.",
    perdida: "Se perdió la conexión con el dispositivo.",
  };
  extra.innerHTML = `
    <div class="aviso warn conexion-aviso"><span class="icono-circ">${icono("exclamacion")}</span>
      <div><p>${textos[motivo]}</p></div></div>
    <div class="conexion-opciones">
      <button class="btn btn-secundario" data-op="seguir">${icono("recargar")}Seguir buscando</button>
      <button class="btn btn-secundario" data-op="ap">${icono("wifi")}Configurar red (modo AP)</button>
      <button class="btn btn-secundario" data-op="sim">${icono("prueba")}Usar el simulador</button>
      <button class="btn btn-secundario" data-op="mem">${icono("memoria")}Ir a memoria e historial</button>
    </div>
    <div class="conexion-guia oculto" id="cx-guia">
      <strong>Configurar la red del dispositivo</strong>
      <ol><li>Conecte el celular o el PC a la red Wi-Fi <b>CerebroH-Config</b> (clave <b>cerebroh123</b>).</li>
        <li>Abra <b>192.168.4.1</b>, elija la red del laboratorio y escriba su clave.</li>
        <li>Vuelva a conectar el PC a la red del laboratorio y pulse «Seguir buscando».</li></ol>
    </div>`;
  actualizarDesborda();
}

function quitarOpciones() {
  const extra = document.getElementById("cx-extra");
  if (extra) { extra.innerHTML = ""; delete extra.dataset.motivo; }
}

async function accion(op) {
  if (op === "seguir") {
    inicio = Date.now();
    quitarOpciones();
    if (ultimo && ultimo.modo_camara !== ultimo.modo_configurado) await api.cambiarModo(ultimo.modo_configurado).catch(() => {});
    else await api.reintentar().catch(() => {});
  } else if (op === "ap") {
    document.getElementById("cx-guia").classList.toggle("oculto");
    actualizarDesborda();
  } else if (op === "sim") {
    inicio = Date.now();
    quitarOpciones();
    document.getElementById("cx-sub").textContent = "Modo simulador · sin el dispositivo";
    await api.cambiarModo("simulador").catch(() => {});
  } else if (op === "mem") {
    ocultar();
    location.hash = "#/memoria";
  }
}

function tic() {
  if (mostrados < objetivo) {
    mostrados++;
    pintarPasos(ultimo);
  }
  if (mostrados === PASOS.length && !terminado) {
    terminado = true;
    pintarPasos(ultimo);
    document.getElementById("cx-titulo").textContent = "Dispositivo listo";
    setTimeout(() => {
      if (!activo) return;
      ocultar();
      location.hash = "#/bienvenida";
    }, PAUSA_LISTO_MS);
  }
}

export function mostrar() {
  if (activo) return;
  activo = true;
  inicio = Date.now();
  objetivo = 0; mostrados = 0; terminado = false;
  document.documentElement.classList.add("con-conexion");
  plantilla();
  if (!escuchando) {
    escuchando = true;
    $c().addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-op]");
      if (b) accion(b.dataset.op);
    });
    $c().addEventListener("scroll", actualizarDesborda);
    window.addEventListener("resize", actualizarDesborda);
  }
  pintarPasos(null);
  reloj = setInterval(tic, RITMO_PASOS_MS);
}

export function ocultar() {
  activo = false;
  clearInterval(reloj);
  document.documentElement.classList.remove("con-conexion");
}

export function actualizar(e) {
  if (!activo || terminado) return;
  ultimo = e;
  if (!e) { objetivo = 0; return; }                  // el servidor no responde
  const sub = document.getElementById("cx-sub");
  if (e.modo_camara === "simulador") sub.textContent = "Modo simulador · sin el dispositivo";
  // 1 y 2: el servidor y la base de datos responden
  objetivo = Math.max(objetivo, 2);
  if (e.estado === "conectado") {
    quitarOpciones();
    objetivo = e.imagen && e.imagen.disponible ? 5 : 4;
    return;
  }
  const esperando = Date.now() - inicio;
  if (e.estado === "modo_ap") opciones("modo_ap");
  else if (esperando > ESPERA_OPCIONES_MS) opciones(e.estado === "buscando" ? "no_encontrado" : "perdida");
  pintarPasos(e);
}
