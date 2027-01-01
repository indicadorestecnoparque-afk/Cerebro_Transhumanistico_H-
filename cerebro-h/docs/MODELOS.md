# Modelos de IA usados por Cerebro H+

Por el requisito RNF-04, el sistema usa modelos **preentrenados** y no entrena modelos propios.
Cada modelo se usa a través de un adaptador (`backend/app/detector.py`, ADR-03), así que se
puede cambiar sin tocar el resto del sistema.

## Paso 2 · Detección de personas y objetos

### Modelo en uso: YOLO26n

| Dato | Valor |
|---|---|
| Modelo | **YOLO26n** («nano», la variante más pequeña y rápida), de Ultralytics |
| Publicado | 14 de enero de 2026 |
| Entrenado con | COCO 2017: 80 categorías (persona, botella, silla, celular, mochila…) |
| Archivo | `backend/modelos/yolo26n.onnx` (≈ 10,6 MB) |
| Formato | ONNX con entrada dinámica, exportado desde `yolo26n.pt` (Ultralytics 8.4) con `opset=17` |
| Motor | ONNX Runtime en la CPU (sin PyTorch ni tarjeta gráfica) |
| Respaldo | `backend/modelos/yolo11n.onnx` (el modelo usado al inicio del paso 2) |
| Licencia | AGPL-3.0 (Ultralytics). Válida para este prototipo académico; para un uso comercial se requiere la licencia de Ultralytics o cambiar de modelo |

Para volver a YOLO11n: en `backend/.env`, `DETECCION_MODELO=modelos/yolo11n.onnx`
(ruta relativa a la carpeta `backend`).

### Por qué se cambió de YOLO11n a YOLO26n
Comparación hecha en el entorno de desarrollo, con las mismas imágenes y el mismo código:

| | YOLO11n | **YOLO26n** |
|---|---|---|
| Tiempo por imagen a 480 px (2 núcleos) | 26 ms | **22 ms** (≈ 15 % más rápido) |
| Tiempo por imagen a 640 px | 42 ms | **35 ms** |
| Segunda persona en una foto de prueba | 0,64 (media) | **0,86 (alta)** |
| Persona en una foto oscura y borrosa | 0,65 | **0,70** |
| Detecciones falsas en las pruebas | 1 (corbata 0,30) | **0** |

Según Ultralytics, la versión nano de YOLO26 es hasta un 43 % más rápida en procesadores
normales y más precisa que las anteriores (40,9 de mAP frente a 37,3 de YOLOv8n). En el PC del
proyecto (i3-4005U, sin GPU) eso significa más análisis por segundo y menos resultados inciertos.

### ¿Qué significa tener un modelo «más avanzado»?
Un modelo se compara con cuatro criterios:

1. **Precisión (mAP):** qué tan seguido acierta y qué tan bien ubica el cuadro. Más precisión
   significa menos resultados «inciertos» y menos confusiones (p. ej., una sombra tomada por persona).
2. **Velocidad en CPU:** cuántas imágenes por segundo puede analizar el PC. Más velocidad
   permite percibir antes los cambios del entorno.
3. **Vocabulario:** cuántas cosas distintas sabe reconocer. Los YOLO de COCO conocen 80.
4. **Tamaño:** cuánta memoria y disco ocupa.

Las variantes más grandes (s, m, l, x) son más precisas pero 2 a 10 veces más lentas; en un
PC sin GPU la variante **n** es la adecuada.

### Mejoras posibles a futuro
| Opción | Qué aporta | Costo | Cuándo considerarla |
|---|---|---|---|
| **YOLO26s** | Más precisión (objetos pequeños y lejanos) | ≈ 2–3 veces más lento | Si el PC final tiene un procesador más potente |
| **YOLOE-26** (vocabulario abierto) | Detecta cosas fuera de las 80 de COCO (p. ej., «termo») por texto o con un vocabulario de miles de clases | Más pesado; requiere más pruebas | Después del paso 3, si hacen falta objetos que COCO no tiene |
| Ejecutar con GPU / NPU | 5 a 20 veces más rápido | Requiere otro equipo | Si se cambia el PC del laboratorio |

Lo que el modelo no conoce no se resuelve solo con un YOLO mejor: para eso el sistema tiene la
**memoria por semejanza (paso 3)** y la **enseñanza conversacional (paso 4)**, donde el operador
le pone nombre propio a cada elemento.

### Ajustes (archivo `backend/.env`)
| Variable | Por defecto | Efecto |
|---|---|---|
| `DETECCION_MODELO` | modelos/yolo26n.onnx | Modelo a usar |
| `DETECCION_TAMANO` | 480 | 320 = más rápido · 640 = detecta mejor objetos pequeños |
| `DETECCION_INTERVALO` | 0.4 | Segundos entre análisis (0,4 ≈ 2,5 análisis por segundo) |
| `DETECCION_HILOS` | 2 | Núcleos del procesador para el modelo |
| `CONFIANZA_MINIMA` | 0.30 | Por debajo no se muestra |
| `CONFIANZA_MEDIA` | 0.50 | Entre MÍNIMA y MEDIA: confianza **baja** → resultado **incierto** (P02-B) |
| `CONFIANZA_ALTA` | 0.70 | Desde aquí la confianza es **alta** |
| `REGISTRO_PAUSA_SEG` | 15 | Segundos sin ver un elemento para volver a registrarlo |
| `REALCE_LUMINANCIA` | 80 | Brillo medio (0–255) por debajo del cual la IA prueba también con la imagen realzada |

Los rangos de confianza son una propuesta inicial (RF-05). Se deben confirmar con las pruebas
reales y formalizar en la ERS.

### Realce automático para la IA
Si la imagen es oscura y el primer análisis no encuentra nada claro, el sistema la analiza otra
vez con el contraste estirado y los tonos medios aclarados, y se queda con el mejor de los dos
resultados (nunca empeora). En las pruebas, una persona en una foto oscura y borrosa pasó de
0,53 a 0,78 de confianza. Se activa o desactiva en Detección → «Ajustes de imagen».

### Cómo se generó el archivo ONNX
```bash
pip install ultralytics onnx onnxslim
yolo export model=yolo26n.pt format=onnx imgsz=640 dynamic=True simplify=True opset=17
```

---

## Paso 3 · Memoria por semejanza (huellas)

Una **huella** es una lista de 512 números que resume cómo se ve algo. El sistema guarda las
huellas de lo que se le enseña y, cada vez que detecta algo, calcula su huella y la compara
con las guardadas. La **semejanza** va de 0 a 1 (1 = idéntico).

### Modelos en uso
| Uso | Modelo | Archivo | Tamaño | Tiempo* | Licencia |
|---|---|---|---|---|---|
| Apariencia (objetos y personas) | **CLIP ViT-B/32** de OpenCLIP, entrenado con LAION-400M | `huella_clip_vitb32_q4.onnx` | 74 MB | ~0,1 s | MIT (OpenCLIP) |
| Encontrar la cara dentro de una persona | **SCRFD-500M** (InsightFace *buffalo_s*) | `rostro_scrfd_500m.onnx` | 2,5 MB | ~0,02 s | Solo investigación, no comercial |
| Huella del rostro | **ArcFace MobileFaceNet** (InsightFace *buffalo_s*, w600k) | `rostro_arcface_mbf.onnx` | 13,6 MB | ~0,04 s | Solo investigación, no comercial |

\* Medido en el equipo de desarrollo; en el i3-4005U del laboratorio puede ser 2 a 3 veces más.
La huella se calcula como máximo una vez por segundo por elemento (`RECONOCER_INTERVALO`).

**Licencia de los modelos faciales:** InsightFace publica *buffalo_s* solo para investigación no
comercial. Sirve para el prototipo del SENA; para un producto comercial habría que cambiarlo por
un modelo con licencia comercial o comprar la licencia.

**Privacidad (RNF-05):** las huellas del rostro son datos biométricos. Se guardan solo en la base
de datos local (`data/cerebro.db`) y las fotos de referencia en `data/imagenes/memoria/`, que no
se publican ni se suben al repositorio. «Olvidar» un elemento borra su foto y sus huellas.

### Por qué CLIP con los pesos a 4 bits
El modelo original pesa 352 MB y GitHub no acepta archivos de más de 100 MB. Se probaron tres
reducciones con imágenes reales del ESP32:

| Versión | Tamaño | Tiempo | Diferencia máxima de semejanza frente al original |
|---|---|---|---|
| Original (32 bits) | 352 MB | 101 ms | — |
| 8 bits clásico (pesos y cálculo) | 89 MB | 87 ms | hasta 0,12 (demasiado) |
| 8 bits solo pesos | 98 MB | 234 ms | 0,003 (muy lento) |
| **4 bits solo pesos, bloques de 16** | **74 MB** | **96 ms** | **0,036** ✔ |

Como las huellas guardadas y las nuevas se calculan con el mismo modelo, esa pequeña diferencia
no cambia qué elemento se parece más.

### Cómo decide
- **Objetos:** se compara la apariencia con los objetos aprendidos.
- **Personas:** si se ve la cara, **manda el rostro** (reconoce aunque cambie de ropa). Si la cara
  no coincide, una ropa parecida no basta. Si no se ve la cara, se usa la apariencia.
- Cada elemento guarda varias vistas: la de la enseñanza, las que el operador confirma («Sí, es
  él/ella») y las que el sistema suma solo cuando reconoce algo con una vista nueva (máximo 15
  por tipo; salen primero las automáticas más viejas).

| Resultado | Condición | Qué muestra |
|---|---|---|
| **Reconocido** | semejanza ≥ RECONOCER | Cuadro verde con el nombre y el porcentaje; historial «Reconocido» |
| **Se parece** | MÍNIMA ≤ semejanza < RECONOCER | «¿Es X?» con botones *Sí, es X* / *No, es otro* |
| **Nuevo** (RF-12) | semejanza < MÍNIMA | «Requiere enseñanza» y botón *Enseñar al sistema* |

### Ajustes (archivo `backend/.env`)
| Variable | Por defecto | Efecto |
|---|---|---|
| `MEMORIA_ACTIVA` | 1 | 0 = no compara con la memoria |
| `ROSTRO_ACTIVO` | 1 | 0 = personas solo por apariencia |
| `SEMEJANZA_OBJETO_RECONOCER` / `_MINIMA` | 0.88 / 0.78 | Umbrales para objetos |
| `SEMEJANZA_PERSONA_RECONOCER` / `_MINIMA` | 0.90 / 0.82 | Umbrales de apariencia para personas (sin cara visible) |
| `SEMEJANZA_ROSTRO_RECONOCER` / `_MINIMA` | 0.45 / 0.30 | Umbrales del rostro |
| `RECONOCER_INTERVALO` | 1.0 | Segundos entre cálculos de huella de un mismo elemento |
| `HUELLAS_MAXIMO` | 15 | Vistas guardadas por elemento y tipo |

Los umbrales son valores iniciales; se ajustan con la guía `docs/GUIA_PRUEBAS_PASO3.md`. Si el
sistema confunde dos cosas distintas, suba RECONOCER; si no reconoce algo ya enseñado, bájelo
un poco o enséñele más vistas.

### Cómo se generaron los archivos
```bash
pip install torch open_clip_torch onnx onnxruntime
# pesos de OpenCLIP (GitHub): vit_b_32-quickgelu-laion400m_e32-46683a32.pt
python -c "import open_clip; m = open_clip.create_model('ViT-B-32-quickgelu', pretrained='vit_b_32-quickgelu-laion400m_e32-46683a32.pt')"
# exportar m.visual a ONNX (entrada 1x3x224x224, opset 17) y reducir a 4 bits:
#   onnxruntime.quantization.matmul_nbits_quantizer.MatMulNBitsQuantizer(bits=4, block_size=16, is_symmetric=True)
# rostro: buffalo_s.zip de github.com/deepinsight/insightface/releases (det_500m.onnx y w600k_mbf.onnx)
```
