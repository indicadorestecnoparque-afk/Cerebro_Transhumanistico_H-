"""Endpoints del sistema: aviso de cierre de la ventana y apagado (modo aplicación)."""
import threading

from fastapi import APIRouter, HTTPException

from .. import apagado

router = APIRouter(prefix="/api/sistema", tags=["sistema"])


@router.post("/cerrando")
def cerrando():
    """La página lo envía al cerrarse; si no vuelve en unos segundos, se apaga el servidor."""
    apagado.cerrando()
    return {"ok": True}


@router.post("/apagar")
def apagar():
    """Botón «Apagar sistema». Solo en modo aplicación."""
    if not apagado.disponible():
        raise HTTPException(409, "El apagado solo está disponible al abrir Cerebro H+ como aplicación")
    threading.Timer(0.5, apagado.apagar_ya).start()   # responde primero y luego apaga
    return {"ok": True}
