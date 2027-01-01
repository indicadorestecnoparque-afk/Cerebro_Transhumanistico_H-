// P05 · Memoria del sistema (CDU-05, HU5, RF-08, RF-10)
// Paso 1: estado vacío (P05-B).
// Paso 3: lista de lo aprendido con foto, nombre, descripción, huellas y última detección;
//         cambiar nombre/descripción y borrar. El detalle con la conversación llega en el paso 5.
import { api, escapar } from "../api.js";
import { icono } from "../icons.js";

let $ = null;
let elementos = [];
let editando = null;      // id del elemento cuyo nombre/descripción se está cambiando
let cargando = false;
let ultimoN = null;

function render(cont, estado) {
  cont.innerHTML = `
    <div class="encabezado-vista">
      <div class="tarjeta-icono">${icono("memoria")}</div>
      <div><h2>Memoria del sistema</h2><p>Lo que el sistema ha aprendido y reconoce por semejanza</p></div>
      <span class="chip info" id="p05-contador">${icono("memoria")}0 elementos aprendidos</span>
    </div>
    <div id="p05-mensaje" aria-live="polite"></div>
    <div id="p05-cuerpo"></div>`;
  $ = (id) => cont.querySelector(id);
  editando = null; ultimoN = null;
  $("#p05-cuerpo").addEventListener("click", alPulsar);
  $("#p05-cuerpo").addEventListener("submit", alGuardar);
  cargar();
  actualizar(estado);
}

async function cargar() {
  if (!$ || cargando) return;
  cargando = true;
  try {
    elementos = (await api.memoria()).elementos;
    pintar();
  } catch (e) {
    $("#p05-cuerpo").innerHTML = `<div class="tarjeta"><p class="sub">No se pudo cargar la memoria: ${escapar(e.message)}</p></div>`;
  } finally {
    cargando = false;
  }
}

function actualizar(estado) {
  if (!$) return;
  const n = estado ? estado.conteos.memoria : elementos.length;
  $("#p05-contador").innerHTML = `${icono("memoria")}${n} ${n === 1 ? "elemento aprendido" : "elementos aprendidos"}`;
  if (ultimoN !== null && n !== ultimoN && !editando) cargar();   // se enseñó o borró algo en otra pantalla
  ultimoN = n;
}

const fecha = (t) => (t ? t.replace(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}:\d{2}).*/, "$3/$2/$1 · $4") : "—");

function tarjeta(e) {
  const cat = e.categoria === "persona"
    ? `<span class="chip info">${icono("usuario")}Persona</span>`
    : `<span class="chip objeto">${icono("caja")}Objeto${e.clase ? ` · ${escapar(e.clase)}` : ""}</span>`;
  const cara = e.categoria === "persona"
    ? (e.huellas.rostro ? `<span class="chip ok">${icono("check")}Rostro</span>` : `<span class="chip borde">Sin rostro</span>`)
    : "";
  const vistas = e.huellas.apariencia;
  const cuerpo = editando === e.id
    ? `<form class="form-ensenar" data-id="${e.id}" autocomplete="off">
         <label>Nombre<input name="nombre" maxlength="60" required value="${escapar(e.nombre)}"></label>
         <label>Descripción<textarea name="descripcion" maxlength="400" rows="2">${escapar(e.descripcion || "")}</textarea></label>
         <div class="dos-botones">
           <button type="submit" class="btn btn-primario">${icono("check")}Guardar</button>
           <button type="button" class="btn btn-secundario" data-accion="cancelar">Cancelar</button>
         </div>
       </form>`
    : `<h3>${escapar(e.nombre)}</h3>
       <p class="sub">${e.descripcion ? escapar(e.descripcion) : "Sin descripción"}</p>
       <div class="chips-deteccion">${cat}${cara}</div>
       <dl class="datos">
         <dt>Vistas guardadas</dt><dd>${vistas}${e.huellas.rostro ? ` (${e.huellas.rostro} con rostro)` : ""}</dd>
         <dt>Reconocido</dt><dd>${e.veces_visto ? `${e.veces_visto} ${e.veces_visto === 1 ? "vez" : "veces"}` : "Aún no"}</dd>
         <dt>Última vez</dt><dd>${fecha(e.ultima_deteccion)}</dd>
         <dt>Aprendido</dt><dd>${fecha(e.creado_en)}</dd>
       </dl>
       <div class="dos-botones">
         <button class="btn btn-secundario" data-accion="editar" data-id="${e.id}">Cambiar nombre</button>
         <button class="btn btn-peligro" data-accion="borrar" data-id="${e.id}">Olvidar</button>
       </div>`;
  return `<article class="tarjeta memoria-tarjeta">
      <div class="memoria-foto">${e.tiene_foto
        ? `<img src="${api.urlFotoMemoria(e.id, e.creado_en)}" alt="Foto de ${escapar(e.nombre)}" loading="lazy">`
        : icono(e.categoria === "persona" ? "usuario" : "caja")}</div>
      <div class="memoria-datos">${cuerpo}</div>
    </article>`;
}

function pintar() {
  if (!$) return;
  $("#p05-cuerpo").innerHTML = elementos.length === 0
    ? `<div class="tarjeta"><div class="vacio-estado">
         <div class="vacio-ilus">${icono("caja")}</div>
         <h3>Aún no hay elementos en la memoria</h3>
         <p>En el panel de detección, apunte la cámara a una persona u objeto y pulse «Enseñar al sistema».
            Después lo reconocerá por semejanza y mostrará su nombre.</p>
         <a class="btn btn-primario" href="#/deteccion">${icono("camara")}Ir al panel de detección</a>
       </div></div>`
    : `<div class="memoria-grid">${elementos.map(tarjeta).join("")}</div>`;
}

function mensaje(tipo, texto) {
  $("#p05-mensaje").innerHTML = `<div class="aviso ${tipo} compacto" style="margin-bottom:16px"><span class="icono-circ">${icono(tipo === "ok" ? "check" : "exclamacion")}</span><div><p>${escapar(texto)}</p></div></div>`;
  setTimeout(() => { if ($) $("#p05-mensaje").innerHTML = ""; }, 5000);
}

async function alPulsar(ev) {
  const b = ev.target.closest("[data-accion]");
  if (!b) return;
  const id = Number(b.dataset.id);
  if (b.dataset.accion === "editar") {
    editando = id; pintar();
    $("#p05-cuerpo").querySelector("input[name=nombre]").focus();
  } else if (b.dataset.accion === "cancelar") {
    editando = null; pintar();
  } else if (b.dataset.accion === "borrar") {
    const e = elementos.find((x) => x.id === id);
    if (!window.confirm(`¿Olvidar «${e.nombre}»? Se borran su foto y sus huellas; el historial se conserva.`)) return;
    try {
      await api.borrarElemento(id);
      mensaje("ok", `Se olvidó «${e.nombre}».`);
      await cargar();
    } catch (err) {
      mensaje("warn", `No se pudo borrar: ${err.message}`);
    }
  }
}

async function alGuardar(ev) {
  ev.preventDefault();
  const form = ev.target;
  const id = Number(form.dataset.id);
  try {
    await api.cambiarElemento(id, { nombre: form.nombre.value.trim(), descripcion: form.descripcion.value.trim() });
    editando = null;
    mensaje("ok", "Cambios guardados.");
    await cargar();
  } catch (err) {
    mensaje("warn", `No se pudo guardar: ${err.message}`);
  }
}

export default {
  titulo: "Memoria del sistema",
  subtitulo: "Elementos aprendidos con nombre, descripción, características y última detección",
  render, actualizar,
  salir() { $ = null; editando = null; },
};
