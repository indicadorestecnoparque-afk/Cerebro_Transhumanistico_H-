"""Punto de entrada del backend de Cerebro H+ (Fase 1 · Módulo de Visión).

Ejecutar desde la carpeta `backend/`:
    uvicorn app.main:app --reload
y abrir http://127.0.0.1:8000 en el navegador.
"""
import logging
import time
from contextlib import asynccontextmanager

_INICIO = time.perf_counter()

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config, database, registro
from .camara import camara
from .procesador import procesador
from .routers import detecciones, dispositivo, memoria, sistema, video

logging.basicConfig(level=logging.INFO, format=registro.FORMATO)
registro.preparar_consola()
registro.guardar_en_archivo()


class _SinConsultasDeEstado(logging.Filter):
    """Oculta del registro las consultas automáticas (estado, imagen, video y miniaturas)."""
    RUTAS = ("/api/estado", "/api/imagen/actual", "/api/imagen/analizada", "/api/video", "/recorte", "/foto")

    def filter(self, record: logging.LogRecord) -> bool:
        return not any(ruta in record.getMessage() for ruta in self.RUTAS)


logging.getLogger("uvicorn.access").addFilter(_SinConsultasDeEstado())
logging.getLogger("httpx").setLevel(logging.WARNING)  # no registrar cada foto pedida al ESP32

FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<circle cx="32" cy="32" r="32" fill="#22C7D8"/>'
    '<text x="32" y="42" font-family="Arial" font-weight="700" font-size="28" '
    'text-anchor="middle" fill="#10243A">H+</text></svg>'
)


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    database.inicializar()
    camara.iniciar()
    procesador.iniciar()
    logging.getLogger("cerebro").info("Servidor listo en %.1f s", time.perf_counter() - _INICIO)
    yield
    await procesador.detener()
    await camara.detener()


app = FastAPI(title="Cerebro H+ · Módulo de Visión", version="2.1.0", lifespan=ciclo_de_vida)
app.include_router(dispositivo.router)
app.include_router(sistema.router)
app.include_router(detecciones.router)
app.include_router(video.router)
app.include_router(memoria.router)


@app.middleware("http")
async def sin_cache_del_frontend(request, call_next):
    """Obliga al navegador a revisar si la página cambió (evita que use archivos viejos tras actualizar)."""
    respuesta = await call_next(request)
    ruta = request.url.path
    if ruta == "/" or ruta.startswith(("/js/", "/css/")):
        respuesta.headers["Cache-Control"] = "no-cache"
    return respuesta


@app.get("/api/salud")
def salud():
    return {"ok": True, "version": app.version, "modo_camara": config.MODO_CAMARA}


# --- Frontend ---------------------------------------------------------------
# Solo se publica la carpeta frontend/. Las imágenes capturadas (data/imagenes) NO se publican.
app.mount("/css", StaticFiles(directory=config.FRONTEND_DIR / "css"), name="css")
app.mount("/js", StaticFiles(directory=config.FRONTEND_DIR / "js"), name="js")


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(config.FRONTEND_DIR / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(content=FAVICON, media_type="image/svg+xml")
