// P06 · Historial de detecciones (CDU-05, HU5, RF-11)
// Paso 1: estado vacío (P06-B).
// Paso 2: tabla básica con recorte, etiqueta, categoría, resultado, confianza y fecha, con
//         filtros por resultado. En el paso 5 se completa (detalle, búsqueda, paginación).
// Paso 3: las detecciones reconocidas muestran el nombre del elemento y la semejanza.
import { api, escapar } from "../api.js";
import { icono } from "../icons.js";

let $ = null;
let filtro = "";
let ultimaClave = "";
let pidiendo = false;

const RESULTADOS = {
  reconocido: `<span class="chip ok">${icono("check")}Reconocido</span>`,
  requiere_ensenanza: `<span class="chip borde">+ Requiere enseñanza</span>`,
  incierto: `<span class="chip aviso">${icono("alerta")}Incierto</span>`,
};

function render(cont, estado) {
  cont.innerHTML = `
    <div class="encabezado-vista">
      <div class="tarjeta-icono">${icono("historial")}</div>
      <div><h2>Historial de detecciones</h2><p>Cada detección queda registrada con fecha y hora y puede consultarse después.</p></div>
    </div>
    <div class="tarjeta">
      <div class="filtros" id="p06-filtros"></div>
      <div id="p06-cuerpo"></div>
    </div>`;
  $ = (id) => cont.querySelector(id);
  $("#p06-filtros").addEventListener("click", (e) => {
    const b = e.target.closest("[data-filtro]");
    if (!b) return;
    filtro = b.dataset.filtro;
    ultimaClave = "";
    cargar();
  });
  ultimaClave = "";
  actualizar(estado);
}

function actualizar(estado) {
  if (!$) return;
  const n = estado && estado.conteos ? estado.conteos.detecciones : 0;
  const clave = `${n}|${filtro}`;
  if (clave === ultimaClave) return;
  ultimaClave = clave;
  if (n === 0) { pintarVacio(); return; }
  cargar();
}

function pintarVacio() {
  $("#p06-filtros").innerHTML = filtros({ reconocido: 0, requiere_ensenanza: 0, incierto: 0 }, 0);
  $("#p06-cuerpo").innerHTML = `<div class="vacio-estado">
      <div class="vacio-ilus">${icono("carpeta")}</div>
      <h3>Todavía no hay detecciones registradas</h3>
      <p>Cuando el dispositivo envíe imágenes y el sistema detecte personas u objetos, cada detección aparecerá aquí con su fecha y hora.</p>
      <a class="btn btn-primario" href="#/deteccion">${icono("camara")}Ir al panel de detección</a>
    </div>`;
}

function filtros(conteos, total) {
  const b = (valor, clase, texto) =>
    `<button class="chip ${clase} ${filtro === valor ? "activo" : ""}" data-filtro="${valor}">${texto}</button>`;
  return b("", "todos", `Todos (${total})`)
    + b("reconocido", "ok", `${icono("check")}Reconocidos (${conteos.reconocido})`)
    + b("requiere_ensenanza", "borde", `+ Requieren enseñanza (${conteos.requiere_ensenanza})`)
    + b("incierto", "aviso", `${icono("alerta")}Inciertos (${conteos.incierto})`);
}

async function cargar() {
  if (pidiendo || !$) return;
  pidiendo = true;
  try {
    const datos = await api.detecciones(filtro, 100);
    if (!$) return;
    $("#p06-filtros").innerHTML = filtros(datos.conteos, datos.total);
    if (!datos.detecciones.length) {
      $("#p06-cuerpo").innerHTML = `<p class="sub" style="margin-top:12px">No hay detecciones con este filtro.</p>`;
      return;
    }
    $("#p06-cuerpo").innerHTML = `
      <table class="tabla-historial">
        <thead><tr><th>Imagen</th><th>Detección</th><th>Categoría</th><th>Resultado</th><th>Confianza</th><th>Fecha y hora</th></tr></thead>
        <tbody>${datos.detecciones.map(fila).join("")}</tbody>
      </table>
      <p class="sub" style="margin-top:10px">Se muestran las últimas ${datos.detecciones.length}. Los recortes se guardan en la carpeta privada del servidor.</p>`;
  } catch (e) {
    if ($) $("#p06-cuerpo").innerHTML = `<p class="sub">No se pudo cargar el historial: ${escapar(e.message)}</p>`;
  } finally {
    pidiendo = false;
  }
}

function fila(d) {
  const [fecha, hora] = String(d.fecha_hora).split(" ");
  const [a, m, dia] = (fecha || "").split("-");
  const img = d.tiene_recorte
    ? `<img src="${api.urlRecorte(d.id)}" alt="Recorte de ${escapar(d.etiqueta)}" loading="lazy">`
    : `<span class="sub">—</span>`;
  const cat = d.categoria === "persona"
    ? `<span class="chip info">${icono("usuario")}Persona</span>`
    : `<span class="chip objeto">${icono("caja")}Objeto</span>`;
  const etiqueta = d.resultado === "incierto" ? `Posible ${d.etiqueta}` : d.etiqueta.charAt(0).toUpperCase() + d.etiqueta.slice(1);
  return `<tr>
    <td>${img}</td>
    <td class="etq">${escapar(etiqueta)}</td>
    <td>${cat}</td>
    <td>${RESULTADOS[d.resultado] || escapar(d.resultado)}${d.resultado === "reconocido" && d.semejanza != null
      ? ` <small class="semejanza">${Math.round(d.semejanza * 100)} %</small>` : ""}</td>
    <td>${Number(d.confianza).toFixed(2).replace(".", ",")}</td>
    <td>${dia}/${m}/${a} · ${hora}</td>
  </tr>`;
}

export default {
  titulo: "Historial de detecciones",
  subtitulo: "Registro de cada detección con imagen, etiqueta, confianza, fecha y hora",
  render, actualizar,
  salir() { $ = null; },
};
