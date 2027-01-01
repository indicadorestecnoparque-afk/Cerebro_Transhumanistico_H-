"""Registro del servidor: archivo diario y ventana negra que no se congela.

- Todo lo que aparece en la ventana negra se guarda también en
  data/registros/registro_AAAA-MM-DD.log (se conservan los últimos DIAS_A_CONSERVAR días).
  Así el registro de una prueba no se pierde aunque se cierre la ventana.
- En Windows se desactiva la «selección rápida» de la ventana negra: con ella activada, un
  clic dentro de la ventana la pone en modo «Seleccionar» y Windows detiene el servidor
  hasta que se pulsa una tecla (el aplicativo parece desconectado y no se recupera).
"""
import logging
import sys
from datetime import date

from . import config

REGISTROS_DIR = config.DATA_DIR / "registros"
DIAS_A_CONSERVAR = 30
FORMATO = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def ruta_de_hoy():
    return REGISTROS_DIR / f"registro_{date.today().isoformat()}.log"


def manejador_archivo() -> logging.FileHandler:
    REGISTROS_DIR.mkdir(parents=True, exist_ok=True)
    manejador = logging.FileHandler(ruta_de_hoy(), encoding="utf-8")
    manejador.setFormatter(logging.Formatter(FORMATO))
    manejador.set_name("cerebro_archivo")
    return manejador


def limpiar_antiguos() -> None:
    archivos = sorted(REGISTROS_DIR.glob("registro_*.log"))
    for viejo in archivos[:-DIAS_A_CONSERVAR]:
        try:
            viejo.unlink()
        except OSError:
            pass


def guardar_en_archivo() -> None:
    """Añade el archivo diario al registro general y al de uvicorn (una sola vez)."""
    raiz = logging.getLogger()
    if any(m.get_name() == "cerebro_archivo" for m in raiz.handlers):
        return
    try:
        manejador = manejador_archivo()
    except OSError:
        return          # sin permiso de escritura: el servidor sigue, solo sin archivo
    raiz.addHandler(manejador)
    # uvicorn usa registros propios que no pasan por el general
    for nombre in ("uvicorn", "uvicorn.access"):
        registro = logging.getLogger(nombre)
        if not registro.propagate:
            registro.addHandler(manejador)
    limpiar_antiguos()


def preparar_consola() -> None:
    """Windows: quita la selección rápida para que un clic no congele el servidor."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        entrada = kernel32.GetStdHandle(-10)            # STD_INPUT_HANDLE
        modo = ctypes.c_uint32()
        if kernel32.GetConsoleMode(entrada, ctypes.byref(modo)):
            SELECCION_RAPIDA, OPCIONES_EXTENDIDAS = 0x0040, 0x0080
            kernel32.SetConsoleMode(entrada, (modo.value | OPCIONES_EXTENDIDAS) & ~SELECCION_RAPIDA)
    except Exception:   # sin ventana (modo aplicación) o API no disponible: no hace falta
        pass
