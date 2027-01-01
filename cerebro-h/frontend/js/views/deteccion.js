// P02 · Panel de detección + P07 · Errores y recuperación (CDU-02, CDU-06)
// Paso 1: imagen en vivo, estado del dispositivo y manejo de la conexión (RF-02, RF-03).
// Paso 2: cuadros delimitadores, etiqueta, categoría, confianza y tiempo de respuesta
//         (RF-04, RF-05, RF-06, RF-11, RNF-01). P02-A: detección clara · P02-B: incierto.
// Paso 3: comparación con la memoria por semejanza (RF-09, RF-10, RF-12): nombre del
//         elemento reconocido, «¿Es X?» cuando solo se parece y enseñanza rápida.
import { api, fechaHora, hace, escapar } from "../api.js";
import { icono } from "../icons.js";

let $ = null;
let imagenMostrada = "";
let ultimoEstado = null;
let ultimoAviso = null;
let claveDeteccion = "";
let ensenando = null;          // formulario de enseñanza abierto: {token, etiqueta, categoria, rostro}
let mensajeMemoria = null;     // {tipo, texto, hasta}

const capital = (t) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : "");
const NIVELES = { alta: "Alta", media: "Media", baja: "Baja" };
const PUNTOS = { alta: 3, media: 2, baja: 1 };

function render(cont, estado) {
  cont.innerHTML = `
    <div class="leyenda-categorias" aria-label="Categorías">
      <span class="rotulo">Categorías:</span>
      <span class="chip info">${icono("usuario")}Persona</span>
      <span class="chip objeto">${icono("caja")}Objeto</span>
      <span class="chip ok">${icono("check")}Reconocido</span>
      <span class="chip borde">+ Requiere enseñanza</span>
      <span class="chip aviso">${icono("alerta")}Incierto</span>
    </div>
    <div class="pila-avisos" id="p02-avisos" aria-live="polite"></div>
    <section class="deteccion">
      <div>
        <div class="visor" id="p02-visor">
          <img id="p02-img" alt="Imagen recibida del ESP32-S3-CAM">
          <svg class="cajas" id="p02-cajas" preserveAspectRatio="xMidYMid meet" aria-hidden="true"></svg>
          <div class="vacio" id="p02-vacio">Esperando la primera imagen del dispositivo…</div>
          <span class="etiqueta-vivo" id="p02-vivo">EN VIVO · ESP32-S3-CAM</span>
          <div class="sugerencia oculto" id="p02-sugerencia">Sugerencia: mejora la iluminación o acerca el elemento a la cámara</div>
          <div class="congelado oculto" id="p02-congelado">${icono("pausa")}Imagen congelada: última imagen válida</div>
          <div class="descartada oculto" id="p02-descartada">${icono("x")}<br>Imagen dañada<br>descartada</div>
          <span class="sello" id="p02-sello">--</span>
        </div>
        <div class="tarjeta franja">
          <div><div class="rotulo">Detección actual</div><div class="valor" id="p02-etiqueta">—</div>
            <div class="chips-deteccion" id="p02-chips"></div>
            <div class="rotulo otros" id="p02-otros"></div></div>
          <div><div class="rotulo">Confianza</div><div class="valor" id="p02-confianza">—</div></div>
          <div><div class="rotulo">Fecha y hora</div><div class="valor" id="p02-fecha" style="font-size:18px">--</div>
            <div class="rotulo" id="p02-fecha-nota">Actualizado al recibir la imagen</div></div>
        </div>
      </div>

      <div class="columna">
        <div class="tarjeta">
          <div class="tarjeta-cab"><div class="tarjeta-icono">${icono("monitor")}</div>
            <div><h3>Estado del dispositivo</h3><div id="p02-chip-estado"></div></div></div>
          <dl class="datos"><dt>Último contacto</dt><dd id="p02-contacto">--</dd>
            <dt>Origen</dt><dd id="p02-origen">--</dd></dl>
        </div>
        <div class="tarjeta oculto" id="p02-conexion"></div>
        <div class="tarjeta" id="p02-comparacion"></div>
        <div class="tarjeta">
          <div class="tarjeta-cab"><div class="tarjeta-icono">${icono("engranaje")}</div><div><h3>Procesamiento</h3></div></div>
          <ul class="proceso" id="p02-proceso"></ul>
          <div class="proceso-pie" id="p02-tiempo">Sin recargar la página</div>
        </div>
        <details class="tarjeta ajustes-imagen" id="p02-ajustes">
          <summary><span class="tarjeta-icono">${icono("ajustes")}</span><span><strong>Ajustes de imagen</strong>
            <small>Resolución, calidad, brillo, contraste y color del dispositivo</small></span></summary>
          <div class="ajustes-cuerpo" id="p02-ajustes-cuerpo"><p class="sub">Cargando…</p></div>
        </details>
        <div class="dos-botones">
          <a class="btn btn-secundario" href="#/memoria">${icono("memoria")}Ver memoria</a>
          <a class="btn btn-secundario" href="#/historial">${icono("historial")}Ver historial</a>
        </div>
      </div>
    </section>`;
  $ = (id) => cont.querySelector(id);
  imagenMostrada = ""; ultimoEstado = null; ultimoAviso = undefined; claveDeteccion = "";
  ensenando = null; mensajeMemoria = null;
  $("#p02-comparacion").addEventListener("click", alPulsarComparacion);
  $("#p02-comparacion").addEventListener("submit", alEnviarEnsenanza);
  $("#p02-ajustes").addEventListener("toggle", (e) => { if (e.target.open) cargarAjustes(); });
  actualizar(estado);
}

// Video fluido: el navegador recibe /api/video (MJPEG) y muestra las imágenes a medida que
// llegan del dispositivo (hasta ~12 por segundo). Las cajas de la IA se dibujan encima con
// el último resultado (2 o 3 análisis por segundo).
const ESPERA_REINTENTO_VIDEO_MS = 2000;
let reintentoVideo = null;

function abrirVideo() {
  const img = $("#p02-img");
  img.onerror = () => {                       // el servidor se reinició o se cortó el video
    clearTimeout(reintentoVideo);
    reintentoVideo = setTimeout(() => { if ($) abrirVideo(); }, ESPERA_REINTENTO_VIDEO_MS);
  };
  img.src = api.urlVideo();
}

function cerrarVideo() {
  clearTimeout(reintentoVideo);
  const img = $ && $("#p02-img");
  if (img) { img.onerror = null; img.removeAttribute("src"); }   // cierra la conexión
}

function cargarImagen(estado) {
  const img = estado.imagen || {};
  if (!img.disponible) return;
  const visor = $("#p02-img");
  if (!imagenMostrada) { imagenMostrada = "video"; abrirVideo(); }
  $("#p02-vacio").classList.toggle("oculto", visor.naturalWidth > 0);
  $("#p02-sello").textContent = fechaHora(img.fecha_hora);
  $("#p02-fecha").textContent = fechaHora((estado.deteccion || {}).fecha_hora || img.fecha_hora);
  const svg = $("#p02-cajas");
  if (visor.naturalWidth && (svg.dataset.w != visor.naturalWidth || svg.dataset.h != visor.naturalHeight)) {
    svg.setAttribute("viewBox", `0 0 ${visor.naturalWidth} ${visor.naturalHeight}`);
    svg.dataset.w = visor.naturalWidth; svg.dataset.h = visor.naturalHeight;
    claveDeteccion = "";                      // repintar las cajas con el nuevo tamaño
  }
}

// Cuadros delimitadores (RF-06): cian si la detección es clara; ámbar discontinuo si es incierta.
function pintarCajas(objetos, seq) {
  const svg = $("#p02-cajas");
  const w = Number(svg.dataset.w || 0), h = Number(svg.dataset.h || 0);
  if (!w || !h) { svg.innerHTML = ""; return; }
  const fuente = Math.max(11, Math.round(Math.min(w, h) * 0.036));
  const grosor = Math.max(2, Math.round(h * 0.006));
  svg.innerHTML = objetos.map((o) => {
    const [x1, y1, x2, y2] = o.caja;
    const X = x1 * w, Y = y1 * h, W = (x2 - x1) * w, H = (y2 - y1) * h;
    const m = o.memoria;
    const generico = o.categoria === "persona" ? "Persona" : `${capital(o.etiqueta)} · Objeto`;
    const texto = o.incierto ? `¿${capital(o.etiqueta)}? · Incierto`
      : m && m.nivel === "reconocido" ? `${m.nombre} · ${porcentaje(m.semejanza)}`
      : m ? `${generico} · ¿${m.nombre}?` : generico;
    const anchoTexto = texto.length * fuente * 0.56 + fuente;
    const altoTexto = fuente * 1.5;
    const ty = Y - altoTexto - 2 >= 0 ? Y - altoTexto - 2 : Y + 2;
    const tx = Math.min(Math.max(0, X + W / 2 - anchoTexto / 2), w - anchoTexto);
    const clase = o.incierto ? "caja incierta" : m && m.nivel === "reconocido" ? "caja reconocida" : "caja";
    return `<g class="${clase}" data-seq="${seq}">
      <rect x="${X}" y="${Y}" width="${W}" height="${H}" rx="${grosor * 2}" stroke-width="${grosor}"></rect>
      <rect class="fondo" x="${tx}" y="${ty}" width="${anchoTexto}" height="${altoTexto}" rx="${altoTexto / 4}"></rect>
      <text x="${tx + anchoTexto / 2}" y="${ty + altoTexto * 0.7}" font-size="${fuente}" text-anchor="middle">${escapar(texto)}</text>
    </g>`;
  }).join("");
}

function principal(objetos) {
  // Lo reconocido por la memoria primero; luego lo más confiable; lo incierto al final.
  const reconocidos = objetos.filter((o) => !o.incierto && o.memoria && o.memoria.nivel === "reconocido");
  const claras = objetos.filter((o) => !o.incierto);
  return (reconocidos.length ? reconocidos : claras.length ? claras : objetos)[0] || null;
}

const porcentaje = (s) => `${Math.round((s || 0) * 100)} %`;
const POR = { rostro: "por el rostro", apariencia: "por la apariencia" };

function puntos(nivel) {
  const n = PUNTOS[nivel] || 0;
  return `<span class="puntos-nivel ${nivel}">${[1, 2, 3].map((i) => `<i class="${i <= n ? "lleno" : ""}"></i>`).join("")}</span>`;
}

function pintarDeteccion(estado, problema) {
  const det = estado.deteccion || {};
  const objetos = det.objetos || [];
  const p = principal(objetos);
  const clave = `${det.modelo}|${det.seq}|${problema}|${det.tiempo_respuesta_ms}`;
  if (clave === claveDeteccion) return;
  claveDeteccion = clave;

  const etiqueta = $("#p02-etiqueta"), conf = $("#p02-confianza"), chips = $("#p02-chips"), otros = $("#p02-otros");
  $("#p02-sugerencia").classList.toggle("oculto", !(p && p.incierto) || problema);
  if (det.modelo !== "listo") {
    const textos = { cargando: "Cargando el modelo de detección…", no_disponible: "Detección no disponible", apagado: "Detección desactivada" };
    etiqueta.textContent = "—"; etiqueta.style.color = "var(--gris)";
    conf.textContent = "—";
    chips.innerHTML = `<span class="chip ${det.modelo === "no_disponible" ? "error" : "info"}">${textos[det.modelo] || det.modelo}</span>`;
    otros.textContent = det.modelo === "no_disponible" && det.error ? det.error : "";
  } else if (!p) {
    etiqueta.textContent = "Sin personas ni objetos"; etiqueta.style.color = "var(--gris)";
    conf.textContent = "—";
    chips.innerHTML = "";
    otros.textContent = "Apunte la cámara hacia una persona u objeto.";
  } else {
    etiqueta.style.color = "";
    const m = p.memoria;
    const reconocido = !p.incierto && m && m.nivel === "reconocido";
    etiqueta.textContent = p.incierto ? `Posible ${p.etiqueta}` : reconocido ? m.nombre : capital(p.etiqueta);
    const cat = p.categoria === "persona"
      ? `<span class="chip info">${icono("usuario")}Persona</span>`
      : `<span class="chip objeto">${icono("caja")}Objeto</span>`;
    chips.innerHTML = p.incierto
      ? `<span class="chip aviso">${icono("alerta")}Incierto</span>`
      : reconocido ? `${cat}<span class="chip ok">${icono("check")}Reconocido</span>`
      : `${cat}<span class="chip borde">+ Requiere enseñanza</span>`;
    conf.innerHTML = `<span class="nivel ${p.nivel}">${NIVELES[p.nivel]}</span> ${puntos(p.nivel)}
      <small>(${p.confianza.toFixed(2).replace(".", ",")})</small>`;
    const resto = objetos.filter((o) => o !== p);
    otros.textContent = resto.length
      ? "También: " + resumirOtros(resto)
      : "";
  }
  pintarComparacion(det, p, problema);
  if ($("#p02-cajas").dataset.w) pintarCajas(problema ? [] : objetos, det.seq);
}

function resumirOtros(objetos) {
  const cuenta = {};
  objetos.forEach((o) => { cuenta[o.etiqueta] = (cuenta[o.etiqueta] || 0) + 1; });
  return Object.entries(cuenta).map(([e, n]) => (n > 1 ? `${n} × ${e}` : e)).join(", ");
}

// Tarjeta «Comparación con la memoria» (paso 3 · RF-09, RF-10, RF-12).
// Mientras el formulario de enseñanza está abierto no se repinta (para no borrar lo escrito).
function pintarComparacion(det, p, problema) {
  const t = $("#p02-comparacion");
  if (ensenando) return;
  const cab = (extra = "") => `<div class="tarjeta-cab"><div class="tarjeta-icono">${icono("base")}</div><div><h3>Comparación con la memoria</h3>${extra}`;
  const mem = det.memoria || {};
  const msg = mensajeMemoria && mensajeMemoria.hasta > Date.now()
    ? `<div class="aviso ${mensajeMemoria.tipo} compacto mensaje-memoria"><span class="icono-circ">${icono(mensajeMemoria.tipo === "ok" ? "check" : "exclamacion")}</span><div><p>${escapar(mensajeMemoria.texto)}</p></div></div>` : "";
  if (problema || det.modelo !== "listo" || !p) {
    t.innerHTML = `${cab()}<p class="sub">${problema ? "En pausa mientras se recupera la conexión."
      : "Cuando se detecte una persona u objeto, aquí se indicará si ya está en la memoria."}</p></div></div>${msg}`;
    return;
  }
  if (p.incierto) {
    t.innerHTML = `${cab()}</div></div>
      <div class="aviso warn compacto"><span class="icono-circ">${icono("exclamacion")}</span>
        <div><strong>Resultado incierto</strong><p>No se presenta como un resultado seguro.</p></div></div>
      <button class="btn btn-bloque" disabled style="margin-top:12px">${icono("ensenanza")}Enseñar (requiere detección clara)</button>${msg}`;
    return;
  }
  if (mem.estado !== "listo") {
    const textos = { cargando: "Cargando la memoria…", no_disponible: "La memoria no está disponible (revise la ventana negra).", apagado: "La memoria está desactivada (MEMORIA_ACTIVA=0)." };
    t.innerHTML = `${cab()}<p class="sub">${textos[mem.estado] || "Cargando la memoria…"}</p></div></div>${msg}`;
    return;
  }
  const m = p.memoria;
  const nombre = m ? escapar(m.nombre) : "";
  if (m && m.nivel === "reconocido") {
    t.innerHTML = `${cab()}</div></div>
      <div class="aviso ok compacto"><span class="icono-circ">${icono("check")}</span>
        <div><strong>Reconocido: ${nombre}</strong><p>Semejanza ${porcentaje(m.semejanza)} ${POR[m.por] || ""}.</p></div></div>
      <a class="btn btn-secundario btn-bloque" style="margin-top:12px" href="#/memoria">${icono("memoria")}Ver en la memoria</a>${msg}`;
  } else if (m) {
    t.innerHTML = `${cab()}</div></div>
      <div class="aviso info compacto"><span class="icono-circ">${icono("exclamacion")}</span>
        <div><strong>¿Es ${nombre}?</strong><p>Se parece en un ${porcentaje(m.semejanza)} ${POR[m.por] || ""}. Confirme para que lo reconozca mejor.</p></div></div>
      <div class="dos-botones" style="margin-top:12px">
        <button class="btn btn-primario" data-accion="confirmar" data-elemento="${m.elemento_id}">${icono("check")}Sí, es ${nombre}</button>
        <button class="btn btn-secundario" data-accion="abrir">No, es otro</button>
      </div>${msg}`;
  } else {
    const vacia = !mem.elementos;
    t.innerHTML = `${cab()}<p class="sub">${vacia ? "La memoria está vacía. Enséñele este elemento para que lo reconozca después."
      : "Sin coincidencia: este elemento aún no está en la memoria. Puede enseñárselo al sistema."}</p></div></div>
      <button class="btn btn-primario btn-bloque" data-accion="abrir">+ Enseñar al sistema</button>
      <div class="ayuda-btn">Enseñanza rápida: nombre y descripción. La conversación con preguntas llega en el paso 4.</div>${msg}`;
  }
  t.dataset.seq = det.seq;
  t.dataset.indice = (det.objetos || []).indexOf(p);
  t.dataset.etiqueta = p.etiqueta;
  t.dataset.categoria = p.categoria;
}

function avisarMemoria(tipo, texto) {
  mensajeMemoria = { tipo, texto, hasta: Date.now() + 5000 };
  claveDeteccion = "";        // repintar en la próxima actualización
}

function formularioEnsenanza() {
  const persona = ensenando.categoria === "persona";
  const cara = persona ? (ensenando.rostro
    ? `<span class="chip ok">${icono("check")}Rostro visible</span>`
    : `<span class="chip aviso">${icono("alerta")}Sin rostro: se reconocerá por la apariencia</span>`) : "";
  return `<div class="tarjeta-cab"><div class="tarjeta-icono">${icono("ensenanza")}</div><div><h3>Enseñar al sistema</h3>
      <p class="sub">${persona ? "Persona" : capital(ensenando.etiqueta)} · esta es la imagen que se guardará.</p></div></div>
    <div class="vista-previa"><img src="${api.urlFotoPreparada(ensenando.token)}" alt="Elemento que se va a enseñar">${cara}</div>
    <form class="form-ensenar" autocomplete="off">
      <label>Nombre<input name="nombre" maxlength="60" required placeholder="${persona ? "Ej.: Jhonny" : "Ej.: Mi taza azul"}"></label>
      <label>Descripción (opcional)<textarea name="descripcion" maxlength="400" rows="2" placeholder="${persona ? "Ej.: operador del laboratorio" : "Ej.: taza de cerámica con el logo del SENA"}"></textarea></label>
      ${persona ? `<p class="ayuda-btn">Para reconocer a una persona sirve que la cara se vea de frente y con buena luz.</p>` : ""}
      <div class="dos-botones">
        <button type="submit" class="btn btn-primario">${icono("check")}Guardar en la memoria</button>
        <button type="button" class="btn btn-secundario" data-accion="cancelar">Cancelar</button>
      </div>
      <p class="estado-form" aria-live="polite"></p>
    </form>`;
}

async function alPulsarComparacion(e) {
  const boton = e.target.closest("[data-accion]");
  if (!boton) return;
  const t = $("#p02-comparacion");
  const accion = boton.dataset.accion;
  if (accion === "abrir") {
    boton.disabled = true;
    try {
      const r = await api.prepararEnsenanza(Number(t.dataset.seq), Number(t.dataset.indice));
      ensenando = { token: r.token, etiqueta: r.etiqueta, categoria: r.categoria, rostro: r.rostro_detectado };
      t.innerHTML = formularioEnsenanza();
      t.querySelector("input[name=nombre]").focus();
    } catch (err) {
      boton.disabled = false;
      avisarMemoria("warn", `No se pudo preparar la enseñanza: ${err.message}`);
    }
  } else if (accion === "cancelar") {
    ensenando = null; claveDeteccion = "";
  } else if (accion === "confirmar") {
    boton.disabled = true;
    try {
      const r = await api.agregarVista(Number(boton.dataset.elemento), { seq: Number(t.dataset.seq), indice: Number(t.dataset.indice) });
      avisarMemoria("ok", `Listo: se sumó esta vista a ${r.nombre}.`);
    } catch (err) {
      avisarMemoria("warn", `No se pudo guardar: ${err.message}`);
    }
  }
}

async function alEnviarEnsenanza(e) {
  e.preventDefault();
  if (!ensenando) return;
  const form = e.target;
  const estadoTxt = form.querySelector(".estado-form");
  const datos = { nombre: form.nombre.value.trim(), descripcion: form.descripcion.value.trim(),
                  token: ensenando.token };
  if (!datos.nombre) { estadoTxt.textContent = "Escriba un nombre."; return; }
  form.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  estadoTxt.textContent = "Guardando…";
  try {
    const r = await api.ensenar(datos);
    ensenando = null;
    const cara = r.categoria === "persona"
      ? (r.rostro_detectado ? " Se guardó también su rostro." : " No se vio la cara: se reconocerá por la apariencia.") : "";
    avisarMemoria("ok", `«${r.nombre}» quedó en la memoria.${cara}`);
  } catch (err) {
    estadoTxt.textContent = `No se pudo guardar: ${err.message}`;
    form.querySelectorAll("button").forEach((b) => { b.disabled = false; });
  }
}

const marca = (tipo, texto) => {
  const ic = { ok: "check", error: "x", pausa: "", espera: "puntos" }[tipo];
  return `<li><span class="marca-estado ${tipo}">${ic ? icono(ic) : ""}</span>${texto}</li>`;
};

function pintarAvisos(est, aviso, estado) {
  const clave = `${est}|${aviso ? aviso.tipo : ""}|${estado.intento_reconexion}`;
  if (clave === ultimoAviso) return;
  ultimoAviso = clave;
  let html = "";
  if (est === "sin_conexion") {
    html = `<div class="aviso error"><span class="icono-circ">${icono("x")}</span><div>
      <strong>Se perdió la conexión con el ESP32-S3-CAM.</strong>
      <p>El aviso permanece visible hasta recuperar la conexión. Se conserva la última imagen válida.</p></div></div>`;
  } else if (est === "reconectando") {
    html = `<div class="aviso warn"><span class="icono-circ">${icono("exclamacion")}</span><div>
      <strong>Reconectando con el dispositivo… (intento ${estado.intento_reconexion || 1})</strong>
      <p>La última imagen válida sigue visible mientras se restablece la comunicación.</p></div></div>`;
  } else if (aviso && aviso.tipo === "reconexion") {
    html = `<div class="aviso ok"><span class="icono-circ">${icono("check")}</span><div>
      <strong>Conexión restablecida.</strong><p>La recepción de imágenes y la detección continúan normalmente.</p></div>
      <div class="acciones"><button class="btn btn-secundario" id="p02-entendido">Entendido</button></div></div>`;
  } else if (aviso && aviso.tipo === "imagen_danada") {
    html = `<div class="aviso error"><span class="icono-circ">${icono("x")}</span><div>
      <strong>Se recibió una imagen dañada o incompleta.</strong>
      <p>Se descartó y se mantiene la última imagen válida. El sistema espera la siguiente imagen.</p></div></div>`;
  }
  $("#p02-avisos").innerHTML = html;
  const b = $("#p02-entendido");
  if (b) b.onclick = async () => { await api.descartarAviso(); $("#p02-avisos").innerHTML = ""; };
}

function pintarConexion(est) {
  const tarjeta = $("#p02-conexion");
  if (est === "sin_conexion") {
    tarjeta.innerHTML = `<div class="tarjeta-cab"><div class="tarjeta-icono">${icono("wifi")}</div><div><h3>Conexión</h3>
      <p class="sub">No se reciben imágenes del dispositivo. Verifique que esté encendido y dentro de la red del laboratorio.</p></div></div>
      <button class="btn btn-primario btn-bloque" id="p02-reintentar">${icono("recargar")}Reintentar conexión</button>`;
    tarjeta.querySelector("#p02-reintentar").onclick = async (e) => {
      const boton = e.currentTarget;
      boton.disabled = true;
      try { await api.reintentar(); } catch (err) { console.error(err); }
      // Si el estado no cambió (el intento no alcanzó a registrarse), el botón vuelve a quedar disponible
      setTimeout(() => { if (boton.isConnected) boton.disabled = false; }, 3000);
    };
  } else if (est === "reconectando") {
    tarjeta.innerHTML = `<div class="tarjeta-cab"><div class="tarjeta-icono">${icono("wifi")}</div><div><h3>Conexión</h3>
      <p class="sub">Intentando restablecer la comunicación…</p></div></div>
      <div class="barra-progreso ambar indeterminada" style="margin-bottom:12px"><span></span></div>
      <button class="btn btn-bloque" disabled>Reconectando…</button>`;
  } else {
    tarjeta.innerHTML = "";
  }
  tarjeta.classList.toggle("oculto", !tarjeta.innerHTML);
}

function pasoMemoria(det, p) {
  const mem = det.memoria || {};
  if (det.modelo !== "listo" || !p) return marca("pausa", "Comparación con la memoria");
  if (p.incierto) return marca("pausa", "Comparación no concluyente");
  if (mem.estado === "cargando") return marca("espera", "Cargando la memoria");
  if (mem.estado !== "listo") return marca("error", "Memoria no disponible");
  const m = p.memoria;
  if (m && m.nivel === "reconocido") return marca("ok", `Reconocido en la memoria: ${escapar(m.nombre)}`);
  if (m) return marca("espera", `Se parece a ${escapar(m.nombre)} (falta confirmar)`);
  return marca("ok", mem.elementos ? "Sin coincidencia en la memoria" : "Memoria vacía");
}

function actualizar(estado) {
  if (!$ || !estado) return;
  const est = estado.estado;
  const aviso = estado.aviso;
  const problema = est === "sin_conexion" || est === "reconectando";
  const danada = aviso && aviso.tipo === "imagen_danada";

  cargarImagen(estado);
  pintarAvisos(est, aviso, estado);

  $("#p02-contacto").textContent = problema
    ? (estado.ultimo_contacto ? fechaHora(estado.ultimo_contacto).split(" · ")[1] : "--")
    : hace(estado.segundos_desde_contacto);
  $("#p02-origen").textContent = estado.modo_camara === "simulador" ? "Simulador" : estado.direccion;

  const vivo = $("#p02-vivo");
  vivo.textContent = problema || danada ? "ÚLTIMA IMAGEN VÁLIDA"
    : estado.modo_camara === "simulador" ? "EN VIVO · SIMULADOR" : "EN VIVO · ESP32-S3-CAM";
  vivo.classList.toggle("congelada", problema || danada);
  $("#p02-congelado").classList.toggle("oculto", !problema);
  $("#p02-descartada").classList.toggle("oculto", !danada);
  $("#p02-fecha-nota").textContent = problema || danada ? "Última imagen válida (conservada)" : "Actualizado al recibir la imagen";

  const det = estado.deteccion || {};
  const objetos = det.objetos || [];
  const p = principal(objetos);
  let pasoDeteccion, pasoRegistro;
  if (det.modelo === "listo") {
    pasoDeteccion = !p ? marca("ok", "Sin personas ni objetos en la imagen")
      : p.incierto ? marca("espera", "Confianza baja: marcado como incierto")
      : marca("ok", `Personas y objetos detectados (${objetos.length})`);
    pasoRegistro = (det.registrados || []).length
      ? marca("ok", "Registrada en el historial")
      : marca("ok", p ? "Ya registrada en el historial" : "Nada nuevo que registrar");
  } else {
    pasoDeteccion = marca(det.modelo === "no_disponible" ? "error" : "espera",
      det.modelo === "cargando" ? "Cargando el modelo de detección" : "Detección no disponible");
    pasoRegistro = marca("pausa", "Registro en el historial");
  }
  const proc = problema
    ? [marca(est === "reconectando" ? "espera" : "error", est === "reconectando" ? "Reconectando con el dispositivo" : "Recepción de imágenes detenida"),
       marca("pausa", "Detección en pausa"), marca("ok", "Última imagen conservada"), marca("ok", "Memoria e historial disponibles")]
    : danada
      ? [marca("error", "Imagen descartada (dañada)"), marca("ok", "Última imagen conservada"),
         marca("espera", "Esperando la siguiente imagen"), marca("ok", "Conexión activa")]
      : [marca("ok", "Imagen recibida"), pasoDeteccion, pasoMemoria(det, p), pasoRegistro];
  $("#p02-proceso").innerHTML = proc.join("");
  const partes = [];
  if (!problema && estado.fps) partes.push(`Video: ${Math.round(estado.fps)} img/s${estado.fuente === "foto" ? " (modo foto)" : ""}`);
  if (!problema && det.tiempo_respuesta_ms != null) partes.push(`Tiempo de respuesta: ${(det.tiempo_respuesta_ms / 1000).toFixed(1).replace(".", ",")} s`);
  if (!problema && det.realce_usado) partes.push("realce de imagen oscura");
  $("#p02-tiempo").textContent = partes.length ? partes.join(" · ") : "Sin recargar la página";
  pintarDeteccion(estado, problema);

  if (est !== ultimoEstado) {
    ultimoEstado = est;
    const chips = {
      conectado: `<span class="chip ok">${icono("check")}Conectado</span>`,
      sin_conexion: `<span class="chip error">${icono("x")}Sin conexión</span>`,
      reconectando: `<span class="chip aviso">${icono("recargar")}Reconectando…</span>`,
    };
    $("#p02-chip-estado").innerHTML = chips[est] || `<span class="chip info">${est}</span>`;
    pintarConexion(est);
  }
}

// ------------------------------------------------------------------ ajustes de imagen
const ETIQUETAS_NIVEL = { "-2": "−2", "-1": "−1", "0": "0", "1": "+1", "2": "+2" };

async function cargarAjustes() {
  try { pintarAjustes(await api.ajustesCamara()); }
  catch (e) { $("#p02-ajustes-cuerpo").innerHTML = `<p class="sub">No se pudieron leer los ajustes: ${escapar(e.message)}</p>`; }
}

function pintarAjustes(datos, mensaje = "") {
  if (!$) return;
  const a = datos.ajustes;
  const select = (campo, opciones, nombres) => `<select data-campo="${campo}">${opciones.map((o) =>
    `<option value="${o}" ${a[campo] === o ? "selected" : ""}>${nombres ? nombres[o] : o}</option>`).join("")}</select>`;
  const rango = (campo, texto) => `<label class="ajuste-rango"><span>${texto}</span>
      <input type="range" min="-2" max="2" step="1" value="${a[campo]}" data-campo="${campo}">
      <output>${ETIQUETAS_NIVEL[a[campo]]}</output></label>`;
  const casilla = (campo, texto, ayuda) => `<label class="ajuste-casilla"><input type="checkbox" data-campo="${campo}" ${a[campo] ? "checked" : ""}>
      <span>${texto}<small>${ayuda}</small></span></label>`;
  $("#p02-ajustes-cuerpo").innerHTML = `
    <div class="ajustes-fila"><label>Resolución ${select("resolucion", datos.opciones.resolucion,
      { QVGA: "QVGA · 320×240", CIF: "CIF · 400×296", HVGA: "HVGA · 480×320", VGA: "VGA · 640×480", SVGA: "SVGA · 800×600" })}</label>
      <label>Calidad ${select("calidad", datos.opciones.calidad, { alta: "Alta", media: "Media", baja: "Baja" })}</label></div>
    ${rango("brillo", "Brillo")}${rango("contraste", "Contraste")}${rango("saturacion", "Color (saturación)")}
    ${casilla("exposicion_nocturna", "Exposición para poca luz", "El sensor ajusta mejor la exposición en escenas oscuras")}
    ${casilla("correccion_pixeles", "Corregir píxeles defectuosos", "Quita puntos blancos o negros del sensor")}
    ${casilla("realce_ia", "Realce automático para la IA", "Si la imagen es oscura, la IA la analiza también con más contraste")}
    <div class="ajustes-pie"><span class="sub" id="p02-ajustes-estado">${mensaje || (datos.dispositivo_conectado
      ? "Los cambios se aplican al instante en el dispositivo."
      : "Se aplicarán cuando el dispositivo esté conectado.")}</span>
      <button class="btn btn-secundario" data-accion="restablecer">Valores recomendados</button></div>`;
  const cuerpo = $("#p02-ajustes-cuerpo");
  cuerpo.querySelectorAll("input[type=range]").forEach((r) => {
    r.oninput = () => { r.nextElementSibling.textContent = ETIQUETAS_NIVEL[r.value]; };
  });
  cuerpo.onchange = (e) => {
    const c = e.target.dataset.campo;
    if (!c) return;
    const valor = e.target.type === "checkbox" ? e.target.checked
      : e.target.type === "range" ? Number(e.target.value) : e.target.value;
    guardarAjuste({ [c]: valor });
  };
  cuerpo.querySelector("[data-accion=restablecer]").onclick = () => guardarAjuste(null);
}

async function guardarAjuste(cambios) {
  const estadoTxt = $("#p02-ajustes-estado");
  if (estadoTxt) estadoTxt.textContent = "Aplicando…";
  try {
    const datos = cambios ? await api.cambiarAjustesCamara(cambios) : await api.restablecerAjustesCamara();
    const n = datos.aplicados_en_dispositivo;
    pintarAjustes(datos, n == null ? "Guardado. Se aplicará cuando el dispositivo esté conectado."
      : n > 0 ? "Aplicado en el dispositivo." : "Guardado, pero el dispositivo no aceptó los cambios (¿otro firmware?).");
  } catch (e) {
    if (estadoTxt) estadoTxt.textContent = `No se pudo aplicar: ${e.message}`;
  }
}

export default {
  titulo: "Panel de detección",
  subtitulo: "Interpretación visual en tiempo real",
  render, actualizar,
  salir() { cerrarVideo(); $ = null; ensenando = null; },
};
