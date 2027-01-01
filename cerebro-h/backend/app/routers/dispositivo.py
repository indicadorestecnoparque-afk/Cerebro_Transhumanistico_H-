"""Endpoints del dispositivo: estado de conexión, imagen actual y recepción desde el ESP32."""
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from .. import apagado, config, database
from ..camara import camara
from ..procesador import procesador
from ..simulador import ESCENARIOS

router = APIRouter(prefix="/api", tags=["dispositivo"])


@router.get("/estado")
def estado():
    """Lo consulta el frontend cada medio segundo (polling, ADR-07)."""
    apagado.latido()
    datos = camara.resumen()
    datos["modo_app"] = apagado.disponible()
    datos["conteos"] = {
        "memoria": database.contar("elementos_memoria"),
        "detecciones": database.contar("detecciones"),
    }
    datos["escenarios_habilitados"] = config.PERMITIR_ESCENARIOS and camara.modo == "simulador"
    datos["deteccion"] = procesador.resumen()
    return datos


@router.get("/imagen/actual")
def imagen_actual():
    """Última imagen válida. Se sirve desde memoria, nunca desde una carpeta pública (RNF-05)."""
    if camara.ultimo_frame is None:
        raise HTTPException(404, "Todavía no se ha recibido ninguna imagen")
    return Response(
        content=camara.ultimo_frame,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store", "X-Frame-Seq": str(camara.frame_seq)},
    )


@router.post("/esp32/imagen")
async def recibir_desde_esp32(request: Request):
    """El ESP32 puede ENVIAR cada imagen con un POST (cuerpo = bytes JPEG). RF-02."""
    datos = await request.body()
    valida = camara.recibir_imagen(datos)
    return {"recibida": True, "valida": valida, "seq": camara.frame_seq}


@router.post("/conexion/reintentar")
def reintentar():
    """Botón «Reintentar conexión» de P07-A."""
    camara.solicitar_reconexion()
    return camara.resumen()


@router.post("/conexion/aviso/descartar")
def descartar_aviso():
    """Botón «Entendido» del aviso verde de reconexión (P07-C)."""
    camara.descartar_aviso()
    return {"ok": True}


class ModoCamara(BaseModel):
    modo: str


@router.post("/camara/modo")
def cambiar_modo(body: ModoCamara):
    """Pantalla de conexión: «Usar el simulador» (simulador) o «Buscar el dispositivo» (esp32)."""
    try:
        camara.cambiar_modo(body.modo)
    except ValueError:
        raise HTTPException(422, "Modo no válido. Opciones: simulador, esp32")
    return camara.resumen()


class Escenario(BaseModel):
    escenario: str
    duracion: float = 20.0


@router.post("/simulador/escenario")
def fijar_escenario(body: Escenario):
    """Solo en modo simulador: fuerza desconexión, modo AP o imagen dañada para probar P01/P07."""
    if not (config.PERMITIR_ESCENARIOS and camara.modo == "simulador"):
        raise HTTPException(403, "Los escenarios solo están disponibles en modo simulador")
    if body.escenario not in ESCENARIOS:
        raise HTTPException(422, f"Escenario no válido. Opciones: {', '.join(ESCENARIOS)}")
    camara.simulador.fijar_escenario(body.escenario, body.duracion)
    return {"ok": True, "escenario": body.escenario}
