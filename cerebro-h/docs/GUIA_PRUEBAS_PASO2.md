# Guía de pruebas · Paso 2 (detección de personas y objetos, con mejoras)

Requisitos que se validan: RF-04 (detección genérica), RF-05 (nivel de confianza),
RF-06 (mostrar la detección), RF-11 (registro histórico), RNF-01 (tiempo de respuesta),
RNF-04 (modelo preentrenado) y RNF-05 (imágenes privadas).
Tareas de la matriz: T-21 a T-25 y las mejoras del paso 2 (video, YOLO26n, imagen, arranque).

## Antes de empezar
1. Actualice el código: en VS Code, **Control de código fuente → Sincronizar** (o `git pull`).
2. Revise que `ESP32_URL` en `backend\.env` tenga la dirección actual del ESP32.
3. Abra `iniciar.bat`. Si es la primera vez después de actualizar, puede instalar librerías.
4. En la ventana negra deben aparecer:
   - `Servidor listo en X s`
   - `Detector listo: YOLO26n · ONNX Runtime …`
   - `Recibiendo video del dispositivo (http://…:81/stream)`
   - `Ajustes de imagen enviados al dispositivo: 9 de 9 aceptados (VGA, calidad alta)`
5. No hace falta hacer clic en la ventana negra ni copiar su texto: todo queda guardado en
   `data\registros\registro_AAAA-MM-DD.log` (un archivo por día).

> Qué sabe reconocer el modelo: personas y 79 tipos de objetos comunes (botella, taza, celular,
> mochila, silla, portátil, teclado, mouse, libro, reloj, tijeras, planta…). Lo que no está en
> esa lista no se detecta o se confunde con algo parecido. Ponerle **nombre propio** a cada
> elemento llega con la memoria (paso 3) y la enseñanza (paso 4).

## Pruebas

| N.º | Prueba | Cómo hacerla | Resultado esperado |
|---|---|---|---|
| P2-01 | Arranque | Cronometre desde el doble clic en `iniciar.bat` hasta la Bienvenida en «Conectado» | Menos de ~30 s (anote el tiempo y el valor de «Servidor listo en X s») |
| P2-02 | Video fluido | En Detección, mueva la mano frente a la cámara | Movimiento continuo, sin saltos de un segundo. Pie de «Procesamiento»: «Video: 8–12 img/s» |
| P2-03 | Persona | Párese frente a la cámara, con buena luz, a 1 m | Cuadro **cian** «Persona». Franja: «Persona», chips Persona y «+ Requiere enseñanza», confianza **Alta** o **Media** |
| P2-04 | Objeto | Muestre una botella, taza o celular | Cuadro cian «Botella · Objeto» (o el que corresponda) y chip **Objeto** |
| P2-05 | Varios elementos | Persona + objeto a la vez | Un cuadro por elemento; debajo de la etiqueta aparece «También: …» |
| P2-06 | Resultado incierto (P02-B) | Poca luz, elemento lejos o tapado a medias | Cuadro **ámbar discontinuo** «¿Persona? · Incierto», sugerencia de mejorar la luz, «Posible persona», confianza **Baja**, aviso «Resultado incierto» y botón de enseñar deshabilitado |
| P2-07 | Tiempo de respuesta (RNF-01) | Mire el pie de «Procesamiento» | «Tiempo de respuesta: X s», menor a 5 s (se espera menos de 1 s) |
| P2-08 | Ajustes de imagen | Abra «Ajustes de imagen», suba el brillo a +2 y luego pulse «Valores recomendados» | Mensaje «Aplicado en el dispositivo» y la imagen se aclara en 1–2 s; luego vuelve a lo recomendado |
| P2-09 | Realce para la IA | Con poca luz, mire el pie de «Procesamiento» | Cuando la imagen está oscura aparece «realce de imagen oscura» y mejora la detección |
| P2-10 | Registro en el historial (RF-11) | Vaya a **Historial** | Una fila por elemento con recorte, etiqueta, categoría, resultado, confianza y fecha/hora. Los filtros cambian la lista |
| P2-11 | Sin registros repetidos | Quédese frente a la cámara 1 minuto; luego salga 20 s y vuelva | Mientras está a la vista no se repite la fila; al volver se crea **una** fila nueva |
| P2-12 | Privacidad (RNF-05) | Abra `data\imagenes\detecciones\AAAA-MM-DD` y luego, en Chrome, `http://127.0.0.1:8000/data/imagenes/` | Los recortes están en la carpeta; la dirección web responde **404** |
| P2-13 | Desconexión | Con detecciones en pantalla, desconecte los 5 V | Aviso rojo, «Detección en pausa», la imagen queda congelada y los cuadros se ocultan |
| P2-14 | Reconexión | Vuelva a conectar | Vuelve solo el video; en la ventana negra se envían otra vez los ajustes de imagen |
| P2-15 | Pruebas automáticas | En `backend`: `.venv\Scripts\python -m pytest -q tests` | **32 passed** (puede salir «1 warning»: es normal) |

## Cómo registrar las evidencias
Guarde todo en `C:\Proyectos\evidencias\paso-2\`:
- `capturas\` → `P2-03_persona.png`, `P2-06_incierto.png`, `P2-08_ajustes.png`, `P2-10_historial.png`…
- `videos\` → `P2-02_video_fluido_AAAA-MM-DD.mp4`, `P2-13_desconexion_AAAA-MM-DD.mp4`…
- `registro\` → copia de `data\registros\registro_AAAA-MM-DD.log` del día de la prueba.

Con eso se completa el informe de validación del paso 2, el índice de evidencias, la matriz
(T-21 a T-25) y la bitácora, igual que en el paso 1.

## Si algo falla
| Síntoma | Causa probable | Solución |
|---|---|---|
| «Detección no disponible» y un error de `onnxruntime` | Falta la librería o el Visual C++ de Microsoft | Cierre todo y abra `iniciar.bat` de nuevo; si sigue, instale «Microsoft Visual C++ Redistributable x64» |
| «Video: 1 img/s (modo foto)» | El video del ESP32 no está disponible (otro firmware o el puerto 81 ocupado) | Cierre cualquier pestaña con `http://IP:81/stream`; pulse «Reintentar conexión» |
| Cortes cada pocos minutos que se recuperan solos | Red Wi-Fi débil (celular) o bajo voltaje del ESP32 | Ver la sección 5 de `docs/OBSERVACIONES_ALIMENTACION_Y_WIFI.txt`: cómo saber cuál es por el registro y qué ajustar |
| La imagen se corta más que antes | Más imágenes y VGA consumen más energía (bajo voltaje) | `VIDEO_FPS_MAX=6` en `backend\.env` o resolución QVGA en «Ajustes de imagen», hasta tener la fuente de 5 V / 2 A |
| El PC se pone lento | El modelo usa la CPU | `DETECCION_INTERVALO=0.8` o `DETECCION_TAMANO=320` en `backend\.env` |
| Casi todo sale «Incierto» | Imagen oscura o pequeña | Mejore la luz, acerque el elemento, brillo +1/+2 o `DETECCION_TAMANO=640` |
| El aplicativo queda «sin conexión» y la ventana negra dice «Seleccionar» en el título | Un clic dentro de la ventana negra la pausó (versiones anteriores al 06/12) | Pulse Esc en la ventana negra. Desde el 06/12 la ventana ya no se pausa |
| «0 de 9 cambios aceptados» en el registro | El ESP32 no responde las órdenes (muchos cortes seguidos o bajo voltaje) | Apague y encienda el ESP32; ver la sección 6 de `docs/OBSERVACIONES_ALIMENTACION_Y_WIFI.txt` |
| Los cambios de código no aparecen | El modo normal no recarga solo | Cierre la aplicación (las dos ventanas) y vuelva a abrir `iniciar.bat` |

## Sin el ESP32
Copie fotos (`.jpg`) en `data\simulador\` y use **«Usar el simulador»**: el sistema las
analiza igual que si vinieran de la cámara.
