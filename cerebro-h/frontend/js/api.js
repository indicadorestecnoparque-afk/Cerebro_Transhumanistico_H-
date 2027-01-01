// Comunicación con el backend (FastAPI). Todas las rutas son relativas al mismo servidor.

async function pedir(ruta, opciones = {}) {
  const r = await fetch(ruta, {
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    ...opciones,
  });
  if (!r.ok) {
    let detalle = r.statusText;
    try { detalle = (await r.json()).detail || detalle; } catch { /* sin cuerpo JSON */ }
    throw new Error(detalle);
  }
  return r.json();
}

export const api = {
  estado: () => pedir("/api/estado"),
  reintentar: () => pedir("/api/conexion/reintentar", { method: "POST" }),
  descartarAviso: () => pedir("/api/conexion/aviso/descartar", { method: "POST" }),
  escenario: (escenario, duracion = 20) =>
    pedir("/api/simulador/escenario", { method: "POST", body: JSON.stringify({ escenario, duracion }) }),
  apagar: () => pedir("/api/sistema/apagar", { method: "POST" }),
  cambiarModo: (modo) => pedir("/api/camara/modo", { method: "POST", body: JSON.stringify({ modo }) }),
  urlImagenActual: (seq) => `/api/imagen/actual?seq=${seq}`,
  urlImagenAnalizada: (seq) => `/api/imagen/analizada?seq=${seq}`,
  detecciones: (resultado = "", limite = 100) =>
    pedir(`/api/detecciones?limite=${limite}${resultado ? `&resultado=${resultado}` : ""}`),
  urlRecorte: (id) => `/api/detecciones/${id}/recorte`,
  urlVideo: () => `/api/video?t=${Date.now()}`,
  ajustesCamara: () => pedir("/api/camara/ajustes"),
  cambiarAjustesCamara: (cambios) => pedir("/api/camara/ajustes", { method: "POST", body: JSON.stringify(cambios) }),
  restablecerAjustesCamara: () => pedir("/api/camara/ajustes/restablecer", { method: "POST" }),
  // Memoria por semejanza (paso 3)
  memoria: () => pedir("/api/memoria"),
  prepararEnsenanza: (seq, indice) => pedir("/api/memoria/preparar", { method: "POST", body: JSON.stringify({ seq, indice }) }),
  urlFotoPreparada: (token) => `/api/memoria/preparar/${token}/foto`,
  ensenar: (datos) => pedir("/api/memoria", { method: "POST", body: JSON.stringify(datos) }),
  agregarVista: (id, datos) => pedir(`/api/memoria/${id}/vistas`, { method: "POST", body: JSON.stringify(datos) }),
  cambiarElemento: (id, cambios) => pedir(`/api/memoria/${id}`, { method: "PATCH", body: JSON.stringify(cambios) }),
  borrarElemento: (id) => pedir(`/api/memoria/${id}`, { method: "DELETE" }),
  urlFotoMemoria: (id, v = "") => `/api/memoria/${id}/foto?v=${v}`,
};

// Utilidades de formato compartidas por las vistas
export function fechaHora(iso) {
  if (!iso) return "--";
  const d = new Date(iso);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} · ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

export function hace(segundos) {
  if (segundos == null) return "--";
  if (segundos < 2) return "hace 1 s";
  if (segundos < 60) return `hace ${Math.round(segundos)} s`;
  const m = Math.floor(segundos / 60);
  return `hace ${m} min`;
}

export function escapar(texto) {
  return String(texto ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
