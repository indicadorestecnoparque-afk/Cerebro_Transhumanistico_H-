// P01 · Bienvenida y conexión (CDU-01, HU1, RF-01)
import { hace } from "../api.js";
import { icono } from "../icons.js";

let $ = null;
let ultimoEstado = null;

const TEXTOS = {
  buscando: {
    titulo: "Buscando dispositivo…", detalle: "Escaneando en la red local del laboratorio.",
    que: "El sistema está buscando el ESP32-S3-CAM en la red Wi-Fi del laboratorio.",
    siguiente: "Verifique que el dispositivo esté encendido. Si no aparece, configure su red en modo AP.",
  },
  modo_ap: {
    titulo: "Modo configuración (punto de acceso)",
    detalle: "El dispositivo creó su propia red Wi-Fi para que se configure la red del laboratorio.",
    que: "El ESP32-S3-CAM no encontró la red del laboratorio y está esperando la configuración.",
    siguiente: "Conéctese a la red del dispositivo, ingrese los datos de la red del laboratorio y espere la conexión.",
  },
  conectado: {
    titulo: "Conectado", detalle: "Dispositivo disponible. Recibiendo imágenes.",
    que: "El sistema recibe imágenes del dispositivo y está listo para detectar personas y objetos.",
    siguiente: "Ingrese al panel de detección para ver lo que capta la cámara en tiempo real.",
  },
  sin_conexion: {
    titulo: "Sin conexión", detalle: "Dejaron de llegar imágenes del dispositivo.",
    que: "Se conserva la última detección válida mientras se recupera la conexión.",
    siguiente: "Verifique que el dispositivo esté encendido y dentro de la red, o reintente desde el panel de detección.",
  },
  reconectando: {
    titulo: "Reconectando…", detalle: "Intentando restablecer la comunicación.",
    que: "El sistema está intentando recuperar la conexión con el dispositivo.",
    siguiente: "Espere unos segundos; el panel se actualizará solo.",
  },
};

function pasoClase(n, est) {
  // 1 Buscar · 2 Configurar red (AP) · 3 Conectado
  const yaConectado = ["conectado", "sin_conexion", "reconectando"].includes(est);
  if (yaConectado) return "hecho";
  if (est === "modo_ap") return n === 1 ? "hecho" : n === 2 ? "activo" : "";
  return n === 1 ? "activo" : "";
}

function render(cont, estado) {
  cont.innerHTML = `
    <section class="bienvenida">
      <div class="tarjeta hero">
        <h2>Cerebro H+</h2>
        <p class="subtitulo">Módulo de Visión · Fase 1</p>
        <p class="desc">Sistema de visión que recibe imágenes del entorno a través del ESP32-S3-CAM,
          detecta personas y objetos, aprende lo nuevo conversando con el operador y lo reconoce después por semejanza.</p>
        <div class="pasos" id="p01-pasos"></div>
        <div id="p01-accion"></div>
      </div>

      <div class="tarjeta">
        <div class="tarjeta-cab">
          <div class="tarjeta-icono">${icono("chip")}</div>
          <div><h3>Dispositivo de captura</h3><p class="sub">ESP32-S3-CAM</p></div>
        </div>
        <div class="dispositivo-ilus" id="p01-ilus">${icono("camara")}<span class="luz"></span></div>
        <div class="estado-grande" id="p01-estado"></div>
        <div id="p01-extra"></div>
        <dl class="datos" id="p01-datos"></dl>
      </div>

      <div class="tres">
        <div class="tarjeta"><div class="tarjeta-cab"><div class="tarjeta-icono">${icono("engranaje")}</div>
          <div><h3>¿Qué está haciendo el sistema?</h3><p class="sub" id="p01-que"></p></div></div></div>
        <div class="tarjeta"><div class="tarjeta-cab"><div class="tarjeta-icono">${icono("flecha")}</div>
          <div><h3>Siguiente paso</h3><p class="sub" id="p01-sig"></p></div></div></div>
        <div class="tarjeta"><div class="tarjeta-cab"><div class="tarjeta-icono">${icono("info")}</div>
          <div><h3>Importante</h3><p class="sub">La detección y la enseñanza se habilitan cuando el estado sea «Conectado». La memoria y el historial se pueden consultar en todo momento.</p></div></div></div>
      </div>
    </section>`;
  $ = (id) => cont.querySelector(id);
  ultimoEstado = null;
  actualizar(estado);
}

function actualizar(estado) {
  if (!$) return;
  const est = estado ? estado.estado : "buscando";
  const t = TEXTOS[est] || TEXTOS.buscando;
  const conectado = est === "conectado";
  const yaConectado = ["conectado", "sin_conexion", "reconectando"].includes(est);
  pintarDatos(estado, est, yaConectado);
  if (est === ultimoEstado) return;      // solo se redibuja lo demás cuando cambia el estado
  ultimoEstado = est;

  const nombres = ["Buscar dispositivo", "Configurar red (AP)", "Conectado"];
  $("#p01-pasos").innerHTML = nombres.map((n, i) => {
    const c = pasoClase(i + 1, est);
    const linea = i < 2 ? `<span class="paso-linea ${c === "hecho" ? "hecha" : ""}"></span>` : "";
    return `<div class="paso ${c}"><span class="num">${c === "hecho" ? icono("check") : i + 1}</span>${n}</div>${linea}`;
  }).join("");

  $("#p01-accion").innerHTML = yaConectado
    ? `<a class="btn btn-primario" href="#/deteccion">Ingresar al panel de detección ${icono("flecha")}</a>
       ${conectado ? `<div class="aviso ok" style="margin-top:16px"><span class="icono-circ">${icono("check")}</span>
         <div><strong>El dispositivo está listo</strong><p>La detección quedó habilitada.</p></div></div>` : ""}`
    : `<button class="btn" disabled>Ingresar al panel de detección ${icono("flecha")}</button>
       <div class="ayuda-btn">Se habilita cuando el estado sea «Conectado».</div>`;

  $("#p01-ilus").className = `dispositivo-ilus ${est}`;
  const colorIcono = { conectado: "ok", buscando: "info", modo_ap: "warn", sin_conexion: "error", reconectando: "warn" }[est];
  const ic = { conectado: "check", buscando: "lupa", modo_ap: "wifi", sin_conexion: "x", reconectando: "recargar" }[est];
  $("#p01-estado").innerHTML = `
    <span class="aviso ${colorIcono}" style="padding:0;border:0;background:none"><span class="icono-circ">${icono(ic)}</span></span>
    <div><strong>${t.titulo}</strong><small>${t.detalle}</small></div>`;

  $("#p01-extra").innerHTML = est === "buscando"
    ? `<div class="barra-progreso indeterminada" aria-label="Buscando"><span></span></div>`
    : est === "modo_ap"
      ? `<ol class="lista-pasos"><li>Conecte el computador a la red Wi-Fi del dispositivo.</li>
           <li>Ingrese el nombre y la contraseña de la red del laboratorio.</li>
           <li>Vuelva a conectar el computador a la red del laboratorio y espere.</li></ol>`
      : "";

  $("#p01-que").textContent = t.que;
  $("#p01-sig").textContent = t.siguiente;
}

function pintarDatos(estado, est, yaConectado) {
  const s = estado || {};
  const sim = s.modo_camara === "simulador";
  $("#p01-datos").innerHTML = `
    <dt>Red Wi-Fi</dt><dd>${sim ? "No aplica (simulador)" : s.red || "--"}</dd>
    <dt>Modo</dt><dd>${sim ? "Simulador" : est === "modo_ap" ? "Punto de acceso" : yaConectado ? "Estación (en la red)" : "--"}</dd>
    <dt>Dirección</dt><dd>${yaConectado ? (s.direccion || "--") : "--"}</dd>
    <dt>Última comunicación</dt><dd>${yaConectado ? hace(s.segundos_desde_contacto) : "--"}</dd>`;

}

export default {
  titulo: "Bienvenida y conexión",
  subtitulo: "Identidad del sistema y estado del ESP32-S3-CAM",
  render, actualizar,
  salir() { $ = null; ultimoEstado = null; },
};
