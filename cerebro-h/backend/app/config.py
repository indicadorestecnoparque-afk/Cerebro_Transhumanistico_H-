"""Configuración del backend de Cerebro H+.

Todos los valores se pueden cambiar con variables de entorno o con un archivo
`.env` en la carpeta `backend/` (ver `.env.ejemplo`).
"""
import os
from pathlib import Path


def _cargar_env(ruta: Path) -> None:
    """Lee un archivo .env sencillo (CLAVE=valor) sin dependencias externas."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip())


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROYECTO_DIR = BACKEND_DIR.parent
_cargar_env(BACKEND_DIR / ".env")

# --- Carpetas -------------------------------------------------------------
DATA_DIR = Path(os.getenv("CEREBRO_DATA_DIR", PROYECTO_DIR / "data"))
IMAGENES_DIR = DATA_DIR / "imagenes"          # carpeta PRIVADA (RNF-05): nunca se publica
SIMULADOR_DIR = DATA_DIR / "simulador"        # fotos opcionales para el simulador
DB_PATH = DATA_DIR / "cerebro.db"
FRONTEND_DIR = PROYECTO_DIR / "frontend"

# --- Cámara ---------------------------------------------------------------
# "simulador": genera imágenes de prueba (no necesita el ESP32).
# "esp32":     el backend pide cada imagen a ESP32_URL + /capture (firmware CameraWebServer).
# En ambos modos el ESP32 también puede ENVIAR imágenes con POST /api/esp32/imagen.
MODO_CAMARA = os.getenv("MODO_CAMARA", "simulador").lower()
ESP32_URL = os.getenv("ESP32_URL", "http://192.168.1.50").rstrip("/")
ESP32_RUTA_CAPTURA = os.getenv("ESP32_RUTA_CAPTURA", "/capture")
# Dirección del dispositivo cuando está en modo punto de acceso (AP); 192.168.4.1 es la
# habitual del ESP32. Si el PC está conectado a esa red, se muestra el estado «modo AP».
ESP32_AP_URL = os.getenv("ESP32_AP_URL", "http://192.168.4.1").rstrip("/")

# Simulador: segundos que tarda en "encontrar" el dispositivo al arrancar (para ver P01-A).
SIM_DEMORA_INICIO = float(os.getenv("SIM_DEMORA_INICIO", "4"))

# Cada cuánto se pide / genera una imagen (segundos).
INTERVALO_CAPTURA = float(os.getenv("INTERVALO_CAPTURA", "1.0"))
# Si no llega ninguna imagen válida en este tiempo, se considera conexión perdida (RF-03).
TIMEOUT_CONEXION = float(os.getenv("TIMEOUT_CONEXION", "5.0"))
# Tiempo máximo de espera de cada petición al ESP32.
TIMEOUT_PETICION = float(os.getenv("TIMEOUT_PETICION", "3.0"))
# Cuántos segundos se muestra el aviso verde de "conexión restablecida" (P07-C).
AVISO_RECONEXION_SEG = float(os.getenv("AVISO_RECONEXION_SEG", "8"))
# Cuántos segundos se muestra el aviso de imagen dañada (P07-D).
AVISO_IMAGEN_DANADA_SEG = float(os.getenv("AVISO_IMAGEN_DANADA_SEG", "6"))

# Permite usar los endpoints del simulador para forzar escenarios (desconexión, imagen dañada...).
PERMITIR_ESCENARIOS = os.getenv("PERMITIR_ESCENARIOS", "1") == "1"

# Resolución que se le pide al ESP32 (firmware CameraWebServer) al conectarse.
# QVGA = 320x240 (por defecto del ejemplo), VGA = 640x480 (mejor para detectar).
# Déjelo vacío para no cambiarla. Si el ESP32 se reinicia por bajo voltaje, use QVGA.
ESP32_RESOLUCION = os.getenv("ESP32_RESOLUCION", "VGA").strip().upper()

# Cómo se reciben las imágenes del ESP32:
#   video -> se lee el video continuo (MJPEG) del CameraWebServer: imagen fluida (recomendado)
#   foto  -> se pide una foto cada INTERVALO_CAPTURA segundos (más lento, consume menos)
# Si el video no está disponible (otro firmware), se usa «foto» automáticamente.
CAPTURA_MODO = os.getenv("CAPTURA_MODO", "video").strip().lower()
# Dirección del video. Vacía = la misma del ESP32 en el puerto 81 (CameraWebServer).
ESP32_URL_VIDEO = os.getenv("ESP32_URL_VIDEO", "").strip().rstrip("/")
# Imágenes por segundo como máximo (más = más fluido, pero más Wi-Fi, CPU y consumo del ESP32)
VIDEO_FPS_MAX = float(os.getenv("VIDEO_FPS_MAX", "12"))

# --- Detección de personas y objetos (paso 2 · RF-04, RF-05, RF-06, RF-11) ---------
MODELOS_DIR = BACKEND_DIR / "modelos"
DETECCION_ACTIVA = os.getenv("DETECCION_ACTIVA", "1") == "1"
# YOLO26n (enero de 2026): más rápido y preciso en CPU que YOLO11n (que se conserva como respaldo)
DETECCION_MODELO = Path(os.getenv("DETECCION_MODELO", MODELOS_DIR / "yolo26n.onnx"))
# Tamaño (px) al que se reduce la imagen para el modelo: 320 = más rápido, 640 = más preciso.
DETECCION_TAMANO = int(os.getenv("DETECCION_TAMANO", "480"))
# Cada cuánto se analiza la imagen más reciente (segundos). 1 imagen por segundo basta (RNF-01).
DETECCION_INTERVALO = float(os.getenv("DETECCION_INTERVALO", "0.4"))
# Núcleos del procesador que puede usar el modelo (el resto queda para el servidor).
DETECCION_HILOS = int(os.getenv("DETECCION_HILOS", "2"))
# Rangos de confianza (RF-05): por debajo de MINIMA no se muestra; entre MINIMA y MEDIA es
# «baja» (resultado incierto, P02-B); desde MEDIA «media» y desde ALTA «alta».
CONFIANZA_MINIMA = float(os.getenv("CONFIANZA_MINIMA", "0.30"))
CONFIANZA_MEDIA = float(os.getenv("CONFIANZA_MEDIA", "0.50"))
CONFIANZA_ALTA = float(os.getenv("CONFIANZA_ALTA", "0.70"))
DETECCION_IOU = float(os.getenv("DETECCION_IOU", "0.45"))       # para quitar cajas repetidas
DETECCION_MAXIMO = int(os.getenv("DETECCION_MAXIMO", "20"))     # objetos por imagen
# Un elemento que sigue en la imagen no se vuelve a registrar en el historial; se registra
# otra vez solo si desaparece durante al menos estos segundos (RF-11).
REGISTRO_PAUSA_SEG = float(os.getenv("REGISTRO_PAUSA_SEG", "15"))
# Recortes de cada detección registrada: dentro de la carpeta PRIVADA (RNF-05).
RECORTES_DIR = IMAGENES_DIR / "detecciones"
# Realce para la IA: si la imagen es oscura (brillo medio < este valor, de 0 a 255) y la
# detección sale vacía o incierta, se analiza otra vez con el contraste realzado.
REALCE_LUMINANCIA = float(os.getenv("REALCE_LUMINANCIA", "80"))

# --- Memoria por semejanza (paso 3 · RF-08, RF-09, RF-10, RF-12) ---------------------
MEMORIA_ACTIVA = os.getenv("MEMORIA_ACTIVA", "1") == "1"
# Huella de apariencia (objetos y personas): CLIP ViT-B/32 (OpenCLIP, LAION-400M), pesos a 4 bits.
MODELO_HUELLA = Path(os.getenv("MODELO_HUELLA", MODELOS_DIR / "huella_clip_vitb32_q4.onnx"))
# Rostro (solo personas): detector SCRFD y huella ArcFace (InsightFace buffalo_s).
MODELO_ROSTRO_DETECCION = Path(os.getenv("MODELO_ROSTRO_DETECCION", MODELOS_DIR / "rostro_scrfd_500m.onnx"))
MODELO_ROSTRO_HUELLA = Path(os.getenv("MODELO_ROSTRO_HUELLA", MODELOS_DIR / "rostro_arcface_mbf.onnx"))
ROSTRO_ACTIVO = os.getenv("ROSTRO_ACTIVO", "1") == "1"
# Semejanza de 0 a 1. Desde RECONOCER se muestra el nombre («Reconocido»); entre MINIMA y
# RECONOCER se muestra «Se parece a…» (pide confirmar); bajo MINIMA es nuevo y requiere
# enseñanza (RF-12). Valores iniciales: se ajustan con las pruebas del paso 3.
SEMEJANZA_OBJETO_RECONOCER = float(os.getenv("SEMEJANZA_OBJETO_RECONOCER", "0.88"))
SEMEJANZA_OBJETO_MINIMA = float(os.getenv("SEMEJANZA_OBJETO_MINIMA", "0.78"))
SEMEJANZA_PERSONA_RECONOCER = float(os.getenv("SEMEJANZA_PERSONA_RECONOCER", "0.90"))
SEMEJANZA_PERSONA_MINIMA = float(os.getenv("SEMEJANZA_PERSONA_MINIMA", "0.82"))
SEMEJANZA_ROSTRO_RECONOCER = float(os.getenv("SEMEJANZA_ROSTRO_RECONOCER", "0.45"))
SEMEJANZA_ROSTRO_MINIMA = float(os.getenv("SEMEJANZA_ROSTRO_MINIMA", "0.30"))
# Cada cuántos segundos se vuelve a calcular la huella de un mismo tipo de elemento.
RECONOCER_INTERVALO = float(os.getenv("RECONOCER_INTERVALO", "1.0"))
# Huellas que se guardan como máximo por elemento y tipo (la memoria se enriquece sola).
HUELLAS_MAXIMO = int(os.getenv("HUELLAS_MAXIMO", "15"))
MEMORIA_DIR = IMAGENES_DIR / "memoria"      # fotos de referencia (carpeta PRIVADA, RNF-05)

for carpeta in (DATA_DIR, IMAGENES_DIR, SIMULADOR_DIR, RECORTES_DIR, MEMORIA_DIR):
    carpeta.mkdir(parents=True, exist_ok=True)
