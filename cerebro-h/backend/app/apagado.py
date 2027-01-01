"""Apagado automático cuando Cerebro H+ se usa como aplicación (sin ventana negra).

En modo aplicación (variable CEREBRO_MODO_APP=1, la pone ejecutar.py) el servidor se apaga solo:
  - unos segundos después de cerrar la ventana del aplicativo (la página avisa al cerrarse), o
  - si deja de recibir consultas de la página durante APAGADO_SIN_LATIDO_SEG (respaldo), o
  - con el botón «Apagar sistema».
En modo desarrollo (iniciar.bat con la ventana negra) nada de esto se activa.
"""
import logging
import os
import threading
import time

log = logging.getLogger("cerebro.apagado")

ACTIVO = os.getenv("CEREBRO_MODO_APP") == "1"
ESPERA_TRAS_CIERRE = float(os.getenv("APAGADO_TRAS_CIERRE_SEG", "6"))
# Chrome reduce los temporizadores de las ventanas minimizadas a uno por minuto,
# por eso el respaldo espera más de dos minutos antes de apagar.
ESPERA_SIN_LATIDO = float(os.getenv("APAGADO_SIN_LATIDO_SEG", "150"))

_callback = None
_ultimo_latido: float | None = None
_cierre_pedido: float | None = None


def registrar(callback) -> None:
    """ejecutar.py registra aquí la función que detiene el servidor."""
    global _callback
    _callback = callback
    if ACTIVO:
        threading.Thread(target=_vigilar, daemon=True).start()


def disponible() -> bool:
    return ACTIVO and _callback is not None


def latido() -> None:
    """Cada consulta de la página a /api/estado indica que la ventana sigue abierta."""
    global _ultimo_latido, _cierre_pedido
    _ultimo_latido = time.monotonic()
    _cierre_pedido = None


def cerrando() -> None:
    """La página avisa que se está cerrando (o recargando)."""
    global _cierre_pedido
    _cierre_pedido = time.monotonic()


def apagar_ya(motivo: str = "botón Apagar sistema") -> None:
    if _callback:
        log.info("Apagando Cerebro H+ (%s)", motivo)
        _callback()


def _vigilar() -> None:
    while True:
        time.sleep(1)
        ahora = time.monotonic()
        if _cierre_pedido and ahora - _cierre_pedido > ESPERA_TRAS_CIERRE:
            apagar_ya("se cerró la ventana del aplicativo")
            return
        if _ultimo_latido and ahora - _ultimo_latido > ESPERA_SIN_LATIDO:
            apagar_ya("la página dejó de responder")
            return
