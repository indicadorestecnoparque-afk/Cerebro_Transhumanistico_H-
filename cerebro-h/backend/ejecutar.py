"""Arranque de Cerebro H+ como aplicación (lo usa «Cerebro H+.vbs» a través de iniciar.bat).

A diferencia del modo desarrollo, aquí no hay ventana negra: los mensajes se guardan en
data/registros/registro_AAAA-MM-DD.log y el servidor se apaga solo al cerrar la ventana del
aplicativo.
"""
import logging
import os
import sys
from pathlib import Path

os.environ["CEREBRO_MODO_APP"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn  # noqa: E402

from app import apagado, registro  # noqa: E402

logging.basicConfig(level=logging.INFO, format=registro.FORMATO,
                    handlers=[registro.manejador_archivo()], force=True)
registro.limpiar_antiguos()

from app.main import app  # noqa: E402

servidor = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=8000, log_config=None,
                                         timeout_graceful_shutdown=2))
apagado.registrar(lambda: setattr(servidor, "should_exit", True))

if __name__ == "__main__":
    logging.getLogger("cerebro").info("Cerebro H+ iniciado como aplicación")
    servidor.run()
