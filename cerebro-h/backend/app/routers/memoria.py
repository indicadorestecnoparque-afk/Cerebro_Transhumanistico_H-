"""Endpoints de la memoria por semejanza (paso 3 · RF-08, RF-09, RF-10, RF-12).

La enseñanza aquí es la «rápida» (nombre y descripción). La conversación con preguntas de
seguimiento (Ollama) llega en el paso 4 y usará estos mismos datos.
"""
import io

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from PIL import Image
from pydantic import BaseModel, Field

from .. import database
from ..memoria import memoria, ruta_foto
from ..procesador import procesador, ruta_recorte_segura

router = APIRouter(prefix="/api/memoria", tags=["memoria"])


class Origen(BaseModel):
    """De dónde sale la imagen: un elemento apartado con /preparar (token), uno de una imagen
    analizada hace unos segundos (seq + índice) o una detección del historial."""
    token: str | None = None
    seq: int | None = None
    indice: int | None = None
    deteccion_id: int | None = None


class Seleccion(BaseModel):
    seq: int
    indice: int


class Ensenanza(Origen):
    nombre: str = Field(..., min_length=1, max_length=60)
    descripcion: str = Field("", max_length=400)


class Cambios(BaseModel):
    nombre: str | None = Field(None, min_length=1, max_length=60)
    descripcion: str | None = Field(None, max_length=400)


def _preparar(origen: Origen):
    """Devuelve (recorte, categoría, etiqueta genérica, huellas) o lanza el error HTTP adecuado."""
    if procesador.motor is None:
        raise HTTPException(503, "La memoria todavía se está cargando. Espere unos segundos.")
    try:
        if origen.token:
            reserva = procesador.reserva(origen.token)
            if reserva is None:
                raise HTTPException(409, "La imagen apartada ya no está disponible. Vuelva a pulsar «Enseñar».")
            o = reserva["objeto"]
            return reserva["recorte"], o.categoria, o.etiqueta, reserva["huellas"]
        if origen.deteccion_id is not None:
            with database.sesion() as con:
                fila = con.execute("SELECT etiqueta, categoria, resultado, imagen_ruta FROM detecciones "
                                   "WHERE id = ?", (origen.deteccion_id,)).fetchone()
            if fila is None:
                raise HTTPException(404, "Detección no encontrada")
            if fila["resultado"] == "incierto":
                raise HTTPException(422, "Solo se puede enseñar una detección clara (confianza media o alta).")
            ruta = ruta_recorte_segura(fila["imagen_ruta"])
            if ruta is None:
                raise HTTPException(404, "Esta detección no tiene recorte")
            recorte = Image.open(ruta).convert("RGB")
            return recorte, fila["categoria"], fila["etiqueta"], procesador.motor.calcular(recorte, fila["categoria"])
        if origen.seq is None or origen.indice is None:
            raise HTTPException(422, "Indique seq e indice, o deteccion_id")
        recorte, objeto, huellas = procesador.elemento_para_ensenar(origen.seq, origen.indice)
        return recorte, objeto.categoria, objeto.etiqueta, huellas
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(422, str(e))
    except LookupError as e:
        raise HTTPException(409, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))


@router.post("/preparar", status_code=201)
def preparar(sel: Seleccion):
    """Aparta el elemento elegido para enseñarlo (mientras se escribe el nombre)."""
    try:
        token = procesador.reservar(sel.seq, sel.indice)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except LookupError as e:
        raise HTTPException(409, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    reserva = procesador.reserva(token)
    return {"token": token, "categoria": reserva["objeto"].categoria, "etiqueta": reserva["objeto"].etiqueta,
            "rostro_detectado": reserva["huellas"].rostro is not None}


@router.get("/preparar/{token}/foto")
def foto_preparada(token: str):
    reserva = procesador.reserva(token)
    if reserva is None:
        raise HTTPException(404, "Reserva no encontrada")
    buf = io.BytesIO()
    reserva["recorte"].save(buf, "JPEG", quality=85)
    return Response(content=buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("")
def listar():
    elementos = memoria.listar()
    return {"elementos": elementos, "total": len(elementos), "estado": procesador.estado_memoria}


@router.post("", status_code=201)
def ensenar(datos: Ensenanza):
    """Enseñanza rápida: guarda el elemento con su nombre, descripción, foto y huellas."""
    recorte, categoria, etiqueta, huellas = _preparar(datos)
    elemento_id = memoria.ensenar(datos.nombre, categoria, etiqueta, recorte, huellas, datos.descripcion)
    if datos.token:
        procesador.soltar_reserva(datos.token)
    procesador.olvidar_cache()
    return {**memoria.obtener(elemento_id), "rostro_detectado": huellas.rostro is not None}


@router.post("/{elemento_id}/vistas", status_code=201)
def agregar_vista(elemento_id: int, datos: Origen):
    """«Sí, es él/ella»: suma esta vista al elemento para reconocerlo mejor."""
    if memoria.obtener(elemento_id) is None:
        raise HTTPException(404, "Elemento no encontrado")
    _, categoria, _, huellas = _preparar(datos)
    if categoria != memoria.obtener(elemento_id)["categoria"]:
        raise HTTPException(422, "La categoría no coincide (persona / objeto)")
    memoria.agregar_vista(elemento_id, huellas)
    procesador.olvidar_cache()
    return {**memoria.obtener(elemento_id), "rostro_detectado": huellas.rostro is not None}


@router.get("/{elemento_id}")
def obtener(elemento_id: int):
    elemento = memoria.obtener(elemento_id)
    if elemento is None:
        raise HTTPException(404, "Elemento no encontrado")
    return elemento


@router.patch("/{elemento_id}")
def actualizar(elemento_id: int, cambios: Cambios):
    if not memoria.actualizar(elemento_id, cambios.nombre, cambios.descripcion):
        raise HTTPException(404, "Elemento no encontrado")
    procesador.olvidar_cache()
    return memoria.obtener(elemento_id)


@router.delete("/{elemento_id}")
def borrar(elemento_id: int):
    if not memoria.borrar(elemento_id):
        raise HTTPException(404, "Elemento no encontrado")
    procesador.olvidar_cache()
    return {"borrado": elemento_id}


@router.get("/{elemento_id}/foto")
def foto(elemento_id: int):
    """Foto de referencia: se lee de la carpeta privada y solo se entrega por la API (RNF-05)."""
    with database.sesion() as con:
        fila = con.execute("SELECT imagen_ruta FROM elementos_memoria WHERE id = ?", (elemento_id,)).fetchone()
    ruta = ruta_foto(fila["imagen_ruta"]) if fila else None
    if ruta is None:
        raise HTTPException(404, "Sin foto")
    return FileResponse(ruta, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

