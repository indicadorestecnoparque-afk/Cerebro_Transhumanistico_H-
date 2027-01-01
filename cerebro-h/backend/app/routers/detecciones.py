"""Endpoints de la detección (paso 2): imagen analizada, historial y recortes privados.
Desde el paso 3 cada detección reconocida trae elemento_id y semejanza."""
from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse

from .. import database
from ..procesador import procesador, ruta_recorte_segura

router = APIRouter(prefix="/api", tags=["detección"])

RESULTADOS = ("reconocido", "requiere_ensenanza", "incierto")


@router.get("/imagen/analizada")
def imagen_analizada():
    """La imagen sobre la que se calcularon las cajas actuales (así coinciden con el visor)."""
    if procesador.frame is None:
        raise HTTPException(404, "Todavía no se ha analizado ninguna imagen")
    return Response(content=procesador.frame, media_type="image/jpeg",
                    headers={"Cache-Control": "no-store", "X-Frame-Seq": str(procesador.seq)})


@router.get("/detecciones")
def listar(limite: int = Query(50, ge=1, le=500), resultado: str | None = None):
    """Historial de detecciones, de la más reciente a la más antigua (RF-11)."""
    sql = ("SELECT id, etiqueta, categoria, resultado, confianza, fecha_hora, elemento_id, semejanza, "
           "imagen_ruta IS NOT NULL AS tiene_recorte FROM detecciones")
    parametros: list = []
    if resultado:
        if resultado not in RESULTADOS:
            raise HTTPException(422, f"Resultado no válido. Opciones: {', '.join(RESULTADOS)}")
        sql += " WHERE resultado = ?"
        parametros.append(resultado)
    sql += " ORDER BY id DESC LIMIT ?"
    parametros.append(limite)
    with database.sesion() as con:
        filas = [dict(f) for f in con.execute(sql, parametros)]
        conteos = {r: 0 for r in RESULTADOS}
        for fila in con.execute("SELECT resultado, COUNT(*) AS n FROM detecciones GROUP BY resultado"):
            conteos[fila["resultado"]] = fila["n"]
    for f in filas:
        f["tiene_recorte"] = bool(f["tiene_recorte"])
    return {"detecciones": filas, "conteos": conteos, "total": sum(conteos.values())}


@router.get("/detecciones/{deteccion_id}/recorte")
def recorte(deteccion_id: int):
    """Recorte del elemento detectado. Se lee de la carpeta PRIVADA data/imagenes y solo se
    entrega a través de la API, nunca como archivo público (RNF-05)."""
    with database.sesion() as con:
        fila = con.execute("SELECT imagen_ruta FROM detecciones WHERE id = ?", (deteccion_id,)).fetchone()
    if fila is None:
        raise HTTPException(404, "Detección no encontrada")
    ruta = ruta_recorte_segura(fila["imagen_ruta"])
    if ruta is None:
        raise HTTPException(404, "Esta detección no tiene recorte")
    return FileResponse(ruta, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
