# Cámara, calidad de imagen y video

Cómo llega la imagen al sistema, qué la limita y qué se puede ajustar.
Complementa `OBSERVACIONES_ALIMENTACION_Y_WIFI.txt`.

## 1. Cómo llegan las imágenes (desde las mejoras del paso 2)

```
ESP32-CAM ──video continuo (MJPEG, puerto 81)──► servidor ──► navegador (/api/video, hasta 12 img/s)
                                                    │
                                                    └─► YOLO26n analiza la imagen más reciente
                                                        2 o 3 veces por segundo y dibuja los cuadros
```

- **Antes:** el servidor pedía **una foto por segundo** (`/capture`), así que la imagen se veía a saltos.
- **Ahora:** lee el **video continuo** del CameraWebServer y lo retransmite al navegador. La IA
  trabaja en paralelo sobre la imagen más reciente.
- Si el firmware no tiene video (por ejemplo, el firmware propio `cerebro_cam`), el sistema
  vuelve solo al modo de **fotos**.
- El CameraWebServer atiende **un solo video a la vez**: mientras Cerebro H+ está abierto no se
  puede ver el video del ESP32 en otra pestaña (`http://IP:81/stream`).

| Variable (`backend/.env`) | Por defecto | Efecto |
|---|---|---|
| `CAPTURA_MODO` | video | `video` (fluido) o `foto` (una cada `INTERVALO_CAPTURA` s) |
| `VIDEO_FPS_MAX` | 12 | Imágenes por segundo como máximo |
| `ESP32_URL_VIDEO` | (vacío) | Dirección del video; vacío = misma IP del ESP32, puerto 81, `/stream` |

**Consumo:** más imágenes por segundo = más Wi-Fi y más consumo del ESP32. Si aparecen cortes por
bajo voltaje (`E BOD` en el Monitor Serie), baje `VIDEO_FPS_MAX` a 6 o la resolución a QVGA hasta
tener la fuente de 5 V / 2 A.

## 2. Ajustes de imagen (Detección → «Ajustes de imagen»)

Se aplican en el **sensor** del ESP32, no solo en la pantalla, así mejora también lo que analiza
la IA. Se guardan en `data\ajustes_camara.json` y se vuelven a enviar cada vez que el ESP32 se
conecta (si se reinicia, pierde sus ajustes).

| Ajuste | Valores | Recomendado | Para qué sirve |
|---|---|---|---|
| Resolución | QVGA 320×240 · CIF · HVGA · **VGA 640×480** · SVGA 800×600 | VGA | Más resolución = más detalle, pero más peso por imagen |
| Calidad | **Alta** · Media · Baja | Alta | Compresión JPEG del sensor. Alta = menos «cuadritos» |
| Brillo | −2 … +2 | +1 | Aclara la imagen |
| Contraste | −2 … +2 | +1 | Separa mejor los objetos del fondo |
| Color (saturación) | −2 … +2 | 0 | Colores más vivos o más apagados |
| Exposición para poca luz | sí / no | sí | El sensor ajusta mejor la exposición en escenas oscuras |
| Corregir píxeles defectuosos | sí / no | sí | Quita puntos blancos o negros del sensor |
| Realce automático para la IA | sí / no | sí | Si la imagen es oscura, la IA la analiza también con más contraste |

El botón **«Valores recomendados»** vuelve a esta configuración.

## 3. Límites de la cámara actual (ESP32-CAM con OV2640)

| Límite | Por qué | Qué hacer |
|---|---|---|
| Borroso de cerca | Lente de **enfoque fijo** ajustado en fábrica | Mantener los objetos entre ~40 cm y 2 m |
| Imagen oscura y con ruido | Sensor pequeño de 2 MP, poco sensible a la luz | Buena **luz frontal**; brillo +1 y exposición para poca luz |
| Imagen opaca | Muchas cámaras nuevas traen una **lámina protectora** sobre el lente | Retirarla con cuidado |
| Detalle limitado | Resolución práctica VGA por velocidad y consumo | VGA es el equilibrio para este proyecto |

## 4. Recomendación de hardware (área de electrónica)

Para mejorar de fondo el enfoque y la nitidez, se recomienda un módulo **OV5640 con autoenfoque**:

- Sensor de **5 MP** (hasta 2592×1944) frente a los 2 MP del OV2640, y mejor en poca luz.
- **Autoenfoque:** enfoca de cerca y de lejos, lo que el lente fijo del OV2640 no puede.
- Es compatible con el controlador oficial de cámara de Espressif (`esp32-camera`) y con
  ESP32-S3; el autoenfoque se activa con la librería **«OV5640 Auto Focus for ESP32 Camera»**
  de Arduino. Cada fabricante del OV5640 tiene especificaciones ligeramente distintas: comprar
  la versión **AF** (con autoenfoque) y revisar su documentación.
- Funciona mejor con el **ESP32-S3-CAM** del proyecto (más memoria PSRAM y velocidad).
- No requiere cambios en Cerebro H+: el servidor recibe las imágenes igual.

## 5. Arranque más rápido (mejoras del paso 2)

- Doble clic en `iniciar.bat` abre ahora el **modo normal** (sin recarga automática del código),
  que arranca más rápido. Para desarrollar: `iniciar.bat dev`.
- Una sola revisión del entorno de Python al iniciar (antes eran dos).
- El modelo YOLO se carga en segundo plano: el servidor queda listo antes.
- La presentación y los pasos de conexión duran menos.
- En la ventana negra aparece `Servidor listo en X s` para medir el arranque.
- **Importante:** en modo normal, después de actualizar el código (`git pull`) hay que cerrar y
  volver a abrir la aplicación.
