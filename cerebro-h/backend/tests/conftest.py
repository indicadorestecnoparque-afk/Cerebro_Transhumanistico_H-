"""Configuración común de las pruebas: se carga ANTES que cualquier archivo de pruebas, así
todas usan el mismo entorno aislado (base de datos temporal, simulador y tiempos cortos),
sin importar el orden en que se ejecuten ni lo que diga el backend/.env real."""
import os
import tempfile

os.environ["CEREBRO_DATA_DIR"] = tempfile.mkdtemp(prefix="cerebro_test_")
os.environ["MODO_CAMARA"] = "simulador"
os.environ["SIM_DEMORA_INICIO"] = "0"
os.environ["INTERVALO_CAPTURA"] = "0.2"
os.environ["TIMEOUT_CONEXION"] = "1.0"
