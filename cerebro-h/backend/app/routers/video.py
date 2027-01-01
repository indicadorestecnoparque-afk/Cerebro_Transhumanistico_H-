"""Video fluido para el navegador y ajustes de imagen del dispositivo (mejoras del paso 2)."""
import asyncio
import time

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .. import ajustes_camara, config
from ..camara import aplicar_ajustes, camara

router = APIRouter(prefix="/api", tags=["video"])

FRONTERA = "cuadro"


@router.get("/video")
async def video(request: Request, maximo: int = 0):
    """Retransmite al navegador las imágenes que llegan del dispositivo como video MJPEG
    (un <img src="/api/video"> lo muestra en vivo). Funciona igual con el ESP32 y con el
    simulador, y nunca deja ver el dispositivo directamente desde otra red."""
    minimo = 1 / max(0.5, config.VIDEO_FPS_MAX)

    async def cuadros():
        enviado = -1
        ultimo_envio = 0.0
        enviados = 0                              # «maximo» > 0 corta el video (diagnóstico y pruebas)
        while not (maximo and enviados >= maximo) and not await request.is_disconnected():
            datos, seq = camara.ultimo_frame, camara.frame_seq
            ahora = time.monotonic()
            # imagen nueva, o repetir la última cada 5 s para que la conexión no se cierre
            if datos and (seq != enviado or ahora - ultimo_envio > 5):
                enviado, ultimo_envio = seq, ahora
                enviados += 1
                yield (f"--{FRONTERA}\r\nContent-Type: image/jpeg\r\n"
                       f"Content-Length: {len(datos)}\r\n\r\n").encode() + datos + b"\r\n"
                await asyncio.sleep(minimo)
            else:
                await asyncio.sleep(0.03)

    return StreamingResponse(cuadros(), media_type=f"multipart/x-mixed-replace; boundary={FRONTERA}",
                             headers={"Cache-Control": "no-store"})


class CambiosAjustes(BaseModel):
    resolucion: str | None = None
    calidad: str | None = None
    brillo: int | None = None
    contraste: int | None = None
    saturacion: int | None = None
    exposicion_nocturna: bool | None = None
    correccion_pixeles: bool | None = None
    realce_ia: bool | None = None


def _respuesta(aplicados: int | None = None) -> dict:
    a = ajustes_camara.ajustes
    return {
        "ajustes": a.__dict__,
        "opciones": {"resolucion": list(ajustes_camara.RESOLUCIONES), "calidad": list(ajustes_camara.CALIDADES)},
        "aplicados_en_dispositivo": aplicados,
        "dispositivo_conectado": camara.modo == "esp32" and camara.estado() == "conectado",
    }


async def _enviar() -> int | None:
    if camara.modo != "esp32" or camara.estado() != "conectado":
        return None          # se aplicarán solos cuando el dispositivo se conecte
    async with httpx.AsyncClient(trust_env=False) as cliente:
        return await aplicar_ajustes(cliente, ajustes_camara.ajustes)


@router.get("/camara/ajustes")
def ver_ajustes():
    return _respuesta()


@router.post("/camara/ajustes")
async def cambiar_ajustes(cambios: CambiosAjustes):
    ajustes_camara.actualizar(cambios.model_dump(exclude_none=True))
    return _respuesta(await _enviar())


@router.post("/camara/ajustes/restablecer")
async def restablecer_ajustes():
    ajustes_camara.restablecer()
    return _respuesta(await _enviar())
