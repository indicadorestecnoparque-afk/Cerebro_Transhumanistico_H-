/*
 * Cerebro H+ · Firmware de prueba para la cámara (Fase 1 · Módulo de Visión)
 * ---------------------------------------------------------------------------
 * Sirve para el ESP32-CAM (AI-Thinker) que se usa en las pruebas y, cambiando
 * el modelo de abajo, para el ESP32-S3-CAM del proyecto.
 *
 * Qué hace:
 *  1. Intenta conectarse a la red Wi-Fi del laboratorio (modo estación).
 *  2. Si no lo logra, crea su propia red "CerebroH-Config" (modo punto de acceso,
 *     dirección 192.168.4.1) con una página para escribir la red y la contraseña.
 *  3. Publica la cámara para el backend de Cerebro H+:
 *        GET /capture  -> una foto JPEG (el backend la pide cada segundo)
 *        GET /estado   -> estado del dispositivo en JSON
 *        GET /olvidar  -> borra la red guardada y reinicia en modo configuración
 *
 * Compatible con el backend:  MODO_CAMARA=esp32  y  ESP32_URL=http://<IP del ESP32>
 *
 * Arduino IDE 2 + paquete "esp32 by Espressif Systems" 3.x
 *   Placa:  "AI Thinker ESP32-CAM"   (para el S3: "ESP32S3 Dev Module", PSRAM: OPI PSRAM)
 *   Velocidad del monitor serie: 115200
 */

#include <WiFi.h>
#include <WebServer.h>
#include <Preferences.h>
#include "esp_camera.h"

// ============================ 1. MODELO DE PLACA ============================
// Deje sin comentar SOLO una línea:
#define MODELO_AI_THINKER        // ESP32-CAM AI-Thinker (el de las pruebas)
// #define MODELO_ESP32S3_CAM    // ESP32-S3-CAM tipo ESP32-S3-EYE / Freenove (verificar pines de su placa)

// ===================== 2. RED WI-FI (opcional) =============================
// Si escribe aquí la red, se usa la primera vez. Si las deja vacías, la red se
// configura desde el celular o el PC con la red "CerebroH-Config".
const char *WIFI_RED_DEFECTO = "";
const char *WIFI_CLAVE_DEFECTO = "";

// Red propia del dispositivo en modo configuración (la clave debe tener 8+ caracteres)
// ADVERTENCIA: cambiar AP_CLAVE antes de usar el dispositivo en producción
// (ver docs/ESTRUCTURA.md). Mientras tanto queda con el valor de pruebas.
const char *AP_NOMBRE = "CerebroH-Config";
const char *AP_CLAVE = "cerebroh123";

const uint32_t ESPERA_CONEXION_MS = 20000;   // tiempo máximo para conectarse a la red

// ============================ PINES DE LA CÁMARA ============================
#if defined(MODELO_AI_THINKER)
  #define NOMBRE_PLACA "ESP32-CAM (AI-Thinker)"
  #define PWDN_GPIO_NUM 32
  #define RESET_GPIO_NUM -1
  #define XCLK_GPIO_NUM 0
  #define SIOD_GPIO_NUM 26
  #define SIOC_GPIO_NUM 27
  #define Y9_GPIO_NUM 35
  #define Y8_GPIO_NUM 34
  #define Y7_GPIO_NUM 39
  #define Y6_GPIO_NUM 36
  #define Y5_GPIO_NUM 21
  #define Y4_GPIO_NUM 19
  #define Y3_GPIO_NUM 18
  #define Y2_GPIO_NUM 5
  #define VSYNC_GPIO_NUM 25
  #define HREF_GPIO_NUM 23
  #define PCLK_GPIO_NUM 22
  #define LED_FLASH_GPIO 4
#elif defined(MODELO_ESP32S3_CAM)
  #define NOMBRE_PLACA "ESP32-S3-CAM"
  #define PWDN_GPIO_NUM -1
  #define RESET_GPIO_NUM -1
  #define XCLK_GPIO_NUM 15
  #define SIOD_GPIO_NUM 4
  #define SIOC_GPIO_NUM 5
  #define Y9_GPIO_NUM 16
  #define Y8_GPIO_NUM 17
  #define Y7_GPIO_NUM 18
  #define Y6_GPIO_NUM 12
  #define Y5_GPIO_NUM 10
  #define Y4_GPIO_NUM 8
  #define Y3_GPIO_NUM 9
  #define Y2_GPIO_NUM 11
  #define VSYNC_GPIO_NUM 6
  #define HREF_GPIO_NUM 7
  #define PCLK_GPIO_NUM 13
  #define LED_FLASH_GPIO -1
#else
  #error "Seleccione un modelo de placa en la sección 1"
#endif

WebServer servidor(80);
Preferences preferencias;
bool camaraLista = false;
bool modoConfiguracion = false;
uint32_t capturas = 0;
uint32_t capturasFallidas = 0;

// ------------------------------------------------------------------ cámara
bool iniciarCamara() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM;
  c.pin_d1 = Y3_GPIO_NUM;
  c.pin_d2 = Y4_GPIO_NUM;
  c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM;
  c.pin_d5 = Y7_GPIO_NUM;
  c.pin_d6 = Y8_GPIO_NUM;
  c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM;
  c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM;
  c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM;
  c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM;
  c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.grab_mode = CAMERA_GRAB_LATEST;      // siempre la foto más reciente

  if (psramFound()) {
    c.frame_size = FRAMESIZE_VGA;        // 640 x 480: suficiente para YOLO y CLIP
    c.jpeg_quality = 12;                 // 0-63 (menor = mejor calidad)
    c.fb_count = 2;
    c.fb_location = CAMERA_FB_IN_PSRAM;
  } else {
    c.frame_size = FRAMESIZE_QVGA;       // 320 x 240 si la placa no tiene PSRAM
    c.jpeg_quality = 15;
    c.fb_count = 1;
    c.fb_location = CAMERA_FB_IN_DRAM;
  }

  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("[CAMARA] Error al iniciar la camara: 0x%x\n", err);
    return false;
  }
  Serial.printf("[CAMARA] Lista. PSRAM: %s\n", psramFound() ? "si" : "no");
  return true;
}

// --------------------------------------------------------------- respuestas
void encabezadosComunes() {
  servidor.sendHeader("Access-Control-Allow-Origin", "*");
  servidor.sendHeader("Cache-Control", "no-store");
}

void responderCaptura() {
  encabezadosComunes();
  if (!camaraLista) {
    servidor.send(503, "text/plain", "Camara no disponible");
    return;
  }
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    capturasFallidas++;
    servidor.send(500, "text/plain", "No se pudo capturar la imagen");
    return;
  }
  capturas++;
  servidor.setContentLength(fb->len);
  servidor.send(200, "image/jpeg", "");
  servidor.client().write(fb->buf, fb->len);
  esp_camera_fb_return(fb);
}

void responderEstado() {
  encabezadosComunes();
  String ip = modoConfiguracion ? WiFi.softAPIP().toString() : WiFi.localIP().toString();
  String json = "{";
  json += "\"dispositivo\":\"" NOMBRE_PLACA "\",";
  json += "\"modo\":\"" + String(modoConfiguracion ? "punto_de_acceso" : "estacion") + "\",";
  json += "\"red\":\"" + String(modoConfiguracion ? AP_NOMBRE : WiFi.SSID().c_str()) + "\",";
  json += "\"ip\":\"" + ip + "\",";
  json += "\"senal_dbm\":" + String(modoConfiguracion ? 0 : WiFi.RSSI()) + ",";
  json += "\"camara\":" + String(camaraLista ? "true" : "false") + ",";
  json += "\"psram\":" + String(psramFound() ? "true" : "false") + ",";
  json += "\"capturas\":" + String(capturas) + ",";
  json += "\"capturas_fallidas\":" + String(capturasFallidas) + ",";
  json += "\"memoria_libre\":" + String(ESP.getFreeHeap()) + ",";
  json += "\"segundos_encendido\":" + String(millis() / 1000);
  json += "}";
  servidor.send(200, "application/json", json);
}

String escaparHtml(const String &s) {
  String r;
  for (size_t i = 0; i < s.length(); i++) {
    char ch = s[i];
    if (ch == '<') r += "&lt;";
    else if (ch == '>') r += "&gt;";
    else if (ch == '"') r += "&quot;";
    else if (ch == '&') r += "&amp;";
    else r += ch;
  }
  return r;
}

void responderPaginaConfiguracion() {
  int n = WiFi.scanNetworks();
  String opciones;
  for (int i = 0; i < n; i++) {
    String nombre = escaparHtml(WiFi.SSID(i));
    opciones += "<option value=\"" + nombre + "\">" + nombre + " (" + String(WiFi.RSSI(i)) + " dBm)</option>";
  }
  String html =
    "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
    "<meta name='viewport' content='width=device-width,initial-scale=1'>"
    "<title>Cerebro H+ · Configurar red</title>"
    "<style>body{font-family:Arial,sans-serif;background:#F4F7FB;color:#10243A;margin:0;padding:24px}"
    ".t{max-width:420px;margin:auto;background:#fff;border-radius:12px;padding:24px;box-shadow:0 4px 16px #10243a1a}"
    "h1{font-size:22px;margin:0 0 4px}p{color:#64748B}label{display:block;margin:14px 0 6px;font-weight:bold}"
    "input,select{width:100%;padding:10px;border:1px solid #DCE3EE;border-radius:8px;font-size:16px;box-sizing:border-box}"
    "button{margin-top:20px;width:100%;padding:12px;border:0;border-radius:8px;background:#2563EB;color:#fff;font-size:16px;font-weight:bold}"
    "</style></head><body><div class='t'><h1>Cerebro H+</h1>"
    "<p>Modo configuración (punto de acceso). Escriba la red Wi-Fi del laboratorio (solo 2,4 GHz).</p>"
    "<form method='POST' action='/guardar'>"
    "<label>Redes encontradas</label><select onchange=\"document.getElementById('r').value=this.value\">"
    "<option value=''>-- Elegir --</option>" + opciones + "</select>"
    "<label for='r'>Nombre de la red</label><input id='r' name='red' required maxlength='32'>"
    "<label for='c'>Contraseña</label><input id='c' name='clave' type='password' maxlength='64'>"
    "<button type='submit'>Guardar y conectar</button></form></div></body></html>";
  servidor.send(200, "text/html; charset=utf-8", html);
}

void guardarRed() {
  String red = servidor.arg("red");
  String clave = servidor.arg("clave");
  red.trim();
  if (red.length() == 0) {
    servidor.send(400, "text/plain; charset=utf-8", "Falta el nombre de la red");
    return;
  }
  preferencias.putString("red", red);
  preferencias.putString("clave", clave);
  servidor.send(200, "text/html; charset=utf-8",
    "<meta charset='utf-8'><body style='font-family:Arial;padding:24px'>"
    "<h2>Red guardada</h2><p>El dispositivo se reinicia y se conecta a <b>" + escaparHtml(red) +
    "</b>. Vuelva a conectar su computador a la red del laboratorio y busque la IP en el monitor serie.</p></body>");
  delay(1500);
  ESP.restart();
}

void olvidarRed() {
  preferencias.remove("red");
  preferencias.remove("clave");
  servidor.send(200, "text/plain; charset=utf-8", "Red borrada. Reiniciando en modo configuración...");
  delay(1000);
  ESP.restart();
}

// ------------------------------------------------------------------ red
bool conectarRed() {
  String red = preferencias.getString("red", WIFI_RED_DEFECTO);
  String clave = preferencias.getString("clave", WIFI_CLAVE_DEFECTO);
  if (red.length() == 0) {
    Serial.println("[WIFI] No hay red guardada.");
    return false;
  }
  Serial.printf("[WIFI] Conectando a \"%s\"", red.c_str());
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);          // menos latencia al pedir imágenes
  WiFi.setAutoReconnect(true);   // si se cae la red, se reconecta solo
  WiFi.begin(red.c_str(), clave.c_str());
  uint32_t inicio = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - inicio < ESPERA_CONEXION_MS) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  return WiFi.status() == WL_CONNECTED;
}

void iniciarModoConfiguracion() {
  modoConfiguracion = true;
  WiFi.mode(WIFI_AP_STA);        // AP para configurar + STA para buscar redes
  WiFi.softAP(AP_NOMBRE, AP_CLAVE);
  Serial.println("[WIFI] MODO CONFIGURACION (punto de acceso)");
  Serial.printf("[WIFI] Conecte el celular o el PC a la red \"%s\" (clave: %s)\n", AP_NOMBRE, AP_CLAVE);
  Serial.printf("[WIFI] y abra http://%s\n", WiFi.softAPIP().toString().c_str());
}

// ------------------------------------------------------------------ inicio
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println();
  Serial.println("=== Cerebro H+ · Firmware de camara (" NOMBRE_PLACA ") ===");

#if LED_FLASH_GPIO >= 0
  pinMode(LED_FLASH_GPIO, OUTPUT);
  digitalWrite(LED_FLASH_GPIO, LOW);   // flash apagado
#endif

  preferencias.begin("cerebro", false);
  camaraLista = iniciarCamara();

  if (conectarRed()) {
    Serial.println("[WIFI] CONECTADO a la red del laboratorio");
    Serial.printf("[WIFI] IP del dispositivo: %s   <-- use esta IP en ESP32_URL\n", WiFi.localIP().toString().c_str());
    Serial.printf("[WIFI] Prueba rapida: http://%s/capture\n", WiFi.localIP().toString().c_str());
    servidor.on("/", responderEstado);
    servidor.on("/olvidar", olvidarRed);
  } else {
    iniciarModoConfiguracion();
    servidor.on("/", responderPaginaConfiguracion);
    servidor.on("/guardar", HTTP_POST, guardarRed);
  }
  servidor.on("/capture", responderCaptura);
  servidor.on("/estado", responderEstado);
  servidor.onNotFound([]() { servidor.send(404, "text/plain", "Ruta no encontrada"); });
  servidor.begin();
  Serial.println("[HTTP] Servidor listo en el puerto 80");
}

void loop() {
  servidor.handleClient();

  // Aviso por el monitor serie si se pierde / recupera la red (modo estación)
  static bool conectadoAntes = true;
  static uint32_t ultimaRevision = 0;
  if (!modoConfiguracion && millis() - ultimaRevision > 2000) {
    ultimaRevision = millis();
    bool conectado = WiFi.status() == WL_CONNECTED;
    if (conectado != conectadoAntes) {
      Serial.println(conectado ? "[WIFI] Red recuperada" : "[WIFI] Se perdio la red; reintentando...");
      conectadoAntes = conectado;
    }
  }
  delay(2);
}
