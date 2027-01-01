// Vista temporal para las secciones que se construyen en pasos posteriores.
import { icono } from "../icons.js";

export function vistaPendiente(titulo, subtitulo, nombreIcono, paso) {
  return {
    titulo,
    subtitulo,
    render(cont) {
      cont.innerHTML = `
        <div class="encabezado-vista">
          <div class="tarjeta-icono">${icono(nombreIcono)}</div>
          <div><h2>${titulo}</h2><p>${subtitulo}</p></div>
        </div>
        <div class="tarjeta vacio-estado">
          <div class="vacio-ilus">${icono(nombreIcono)}</div>
          <h3>Sección en construcción</h3>
          <p>Esta sección se desarrolla en el paso ${paso} del plan de programación.</p>
          <a class="btn btn-secundario" href="#/bienvenida">${icono("inicio")}Volver a la bienvenida</a>
        </div>`;
    },
  };
}
