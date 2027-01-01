# Guía de pruebas con el ESP32-CAM · Cerebro H+

Objetivo: comprobar que **hardware (ESP32-CAM) → firmware → aplicativo web** funcionan juntos:
el aplicativo debe reconocer el dispositivo, mostrar sus imágenes y reaccionar a las pérdidas de conexión.

> **¿Sirve el ESP32-CAM si el proyecto usa el ESP32-S3-CAM?** Sí, para estas pruebas.
> El aplicativo no depende del chip: solo pide fotos por Wi-Fi a `http://IP/capture`.
> Lo que cambia con el ESP32-S3-CAM es la placa elegida en Arduino y los pines de la cámara
> (en el firmware basta con cambiar `MODELO_AI_THINKER` por `MODELO_ESP32S3_CAM` y revisar los
> pines contra el diagrama de su placa). El procesamiento de IA (YOLO, CLIP, Ollama) corre en el PC, no en el ESP32.

---

## 1. Materiales

- ESP32-CAM (AI-Thinker, cámara OV2640) con su antena o antena interna.
- Uno de estos para programarlo:
  - **Base ESP32-CAM-MB** (placa con micro-USB, la más fácil), o
  - **Adaptador USB-TTL** (FTDI, CP2102 o CH340) + cables dupont.
- Cable USB **de datos** (no solo de carga).
- Fuente de **5 V y al menos 1 A** (el puerto USB del PC normalmente sirve; si aparece *brownout*, use otra fuente).
- Red Wi-Fi de **2,4 GHz** (el ESP32 no se conecta a 5 GHz). Si la red del SENA tiene página de inicio de
  sesión, use la zona Wi-Fi del celular en 2,4 GHz. El PC y el ESP32 deben estar en **la misma red**.

## 2. Conexión para programarlo

**Con la base ESP32-CAM-MB:** encaje el ESP32-CAM en la base y conecte el micro-USB al PC.
Si Windows no muestra un puerto COM nuevo, instale el driver **CH340**.

**Con adaptador USB-TTL:**

| Adaptador | ESP32-CAM |
|---|---|
| 5V | 5V |
| GND | GND |
| TX | U0R (GPIO3) |
| RX | U0T (GPIO1) |
| — | **IO0 a GND** (puente solo para cargar el programa) |

Después de cargar el programa: quite el puente IO0–GND y presione **RST**.

## 3. Preparar Arduino IDE (una sola vez)

1. Instale **Arduino IDE 2** (arduino.cc).
2. **Archivo → Preferencias → URLs adicionales del gestor de placas**, pegue:
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
3. **Herramientas → Placa → Gestor de placas**, busque **esp32** (*by Espressif Systems*) e instale la versión 3.x.
4. **Herramientas → Placa → esp32 → AI Thinker ESP32-CAM**.
5. **Herramientas → Puerto →** el COM del ESP32.

## 4. Cargar el firmware de Cerebro H+

1. Abra `firmware/cerebro_cam/cerebro_cam.ino` (desde la carpeta del proyecto).
2. Verifique que esté activa la línea `#define MODELO_AI_THINKER`.
3. (Opcional) escriba su red en `WIFI_RED_DEFECTO` y `WIFI_CLAVE_DEFECTO`. Si las deja vacías,
   la red se configura desde el celular (paso 5).
4. Clic en **Subir** (flecha →). Cuando diga *Connecting…*, si no avanza, mantenga presionado
   **IO0** (en la base MB) y presione **RST** una vez.
5. Abra **Herramientas → Monitor serie** a **115200** y presione **RST** en el ESP32.

El firmware ya fue compilado sin errores ni advertencias para *AI Thinker ESP32-CAM* (núcleo esp32 3.0.7).

## 5. Conectar el ESP32 a la red

**Primera vez (sin red guardada)** el monitor serie muestra `MODO CONFIGURACION (punto de acceso)`:

1. Con el celular o el PC, conéctese a la red **CerebroH-Config** (clave **cerebroh123**).
2. Abra `http://192.168.4.1`, elija la red del laboratorio (o la zona Wi-Fi del celular), escriba la clave y
   pulse **Guardar y conectar**.
3. El ESP32 se reinicia. En el monitor serie aparece:
   `IP del dispositivo: 192.168.x.x   <-- use esta IP en ESP32_URL`

Para cambiar de red más adelante abra `http://IP/olvidar` (vuelve al modo configuración).

**Prueba rápida:** en Chrome abra `http://IP/capture` → debe verse una foto. `http://IP/estado` muestra el estado en texto.

## 6. Diagnóstico antes de conectar el aplicativo

En la terminal de VS Code, dentro de `backend`:

```bat
.venv\Scripts\python herramientas\probar_esp32.py http://192.168.x.x
```

Debe terminar con `[ OK ] Todo bien` y guardar la foto `prueba_esp32.jpg`. Si el tiempo promedio
supera 1 segundo, ponga `INTERVALO_CAPTURA=2.0` en el `.env`.

## 7. Conectar el aplicativo al ESP32

1. Abra `backend\.env` y cambie:
   ```
   MODO_CAMARA=esp32
   ESP32_URL=http://192.168.x.x
   ```
2. **Cierre y vuelva a abrir el servidor** (`iniciar.bat`); los cambios del `.env` no se cargan solos.
3. Abra `http://127.0.0.1:8000`: la bienvenida debe pasar de *Buscando dispositivo* a **Conectado** y el panel
   de detección debe mostrar la **imagen real** de la cámara.

Para volver al simulador: `MODO_CAMARA=simulador` y reinicie el servidor.

## 8. Casos de prueba de integración

Registre el resultado de cada caso en la matriz (hoja *Control de Desarrollo*).

| ID | Prueba | Cómo hacerla | Resultado esperado | Requisito / pantalla |
|---|---|---|---|---|
| PI-01 | Conexión a la red | Encender el ESP32 con red guardada | El monitor serie muestra la IP | RF-01 |
| PI-02 | Modo configuración | Sin red guardada, conectar el PC a *CerebroH-Config* con el aplicativo en modo `esp32` | El aplicativo muestra **Modo configuración (AP)** | RF-01 · P01-B |
| PI-03 | Diagnóstico de imágenes | `probar_esp32.py` con 10 capturas | 10/10 fotos correctas, < 1 s cada una | RF-02 · RNF-01 |
| PI-04 | Reconocimiento del dispositivo | Configurar `.env` y abrir el aplicativo | *Buscando* → **Conectado**; botón habilitado; imagen real en Detección | RF-01, RF-02 · P01-C, P02 |
| PI-05 | Pérdida de conexión | Desconectar la alimentación del ESP32 | A los ~5 s: aviso rojo, *Sin conexión*, última imagen congelada | RF-03 · P07-A |
| PI-06 | Reconexión | Pulsar *Reintentar conexión* y volver a conectar la alimentación | *Reconectando…* y luego aviso verde *Conexión restablecida* | RF-03 · P07-B, P07-C |
| PI-07 | Caída del Wi-Fi | Apagar la zona Wi-Fi o el router 30 s y volver a encenderla | Mismo comportamiento de PI-05 y PI-06; el ESP32 se reconecta solo | RF-03 · RNF-03 |
| PI-08 | Estabilidad | Dejar el sistema 10 minutos en Detección | Sin cortes; en `http://IP/estado`, `capturas_fallidas` cerca de 0 | RNF-01 |

## 9. Problemas frecuentes

| Mensaje o síntoma | Causa probable | Solución |
|---|---|---|
| `Brownout detector was triggered` | Alimentación débil | Fuente de 5 V / 1-2 A, cable USB corto y de buena calidad |
| `Camera init failed with error 0x105` o `0x20001` | Cable plano de la cámara flojo o modelo de placa equivocado | Apagar, reinsertar el cable plano (pestaña negra cerrada) y revisar `MODELO_AI_THINKER` |
| `Timed out waiting for packet header` al subir | No entró en modo programación | IO0 a GND (o mantener el botón IO0) y presionar RST al empezar *Connecting…* |
| No aparece el puerto COM | Falta el driver o el cable solo carga | Instalar CH340/CP210x; cambiar el cable |
| No se conecta a la red | Red de 5 GHz, clave errada o página de inicio de sesión | Usar una red de 2,4 GHz sin portal (zona Wi-Fi del celular) |
| El aplicativo sigue en *Buscando* | IP equivocada, `.env` sin recargar o redes distintas | Probar `http://IP/capture` en Chrome; reiniciar el servidor; PC y ESP32 en la misma red |
| Abre en Chrome pero no desde el aplicativo | La red aísla a los dispositivos entre sí | Desactivar el *aislamiento de clientes* del router o usar otra red |
| Imagen lenta o con cortes | Señal débil (menos de -75 dBm) | Acercar el ESP32 al router; `INTERVALO_CAPTURA=2.0` |
| Imagen verdosa o muy oscura al inicio | El sensor se está ajustando | Esperar unos segundos; mejorar la iluminación |
