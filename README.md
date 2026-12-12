# 🎙️ Coursera Realtime AI Dubbing

Sistema cliente-servidor de doblaje neuronal en español en tiempo real para cursos de **Coursera** (como los certificados profesionales de Meta), diseñado para reproducir una pista de audio sincronizada sin latencia perceptible y mantener el audio original de fondo.

---

## 💡 Problemática y Optimización Técnica

Al estudiar cursos técnicos en inglés, la lectura constante de subtítulos ralentiza la asimilación de conceptos complejos y las soluciones de doblaje comercial tienen costos elevados o alta latencia.

Durante el desarrollo se superaron tres cuellos de botella clave:
1. **Generación síncrona inicial (~120s):** Procesar el archivo `.vtt` completo de forma secuencial bloqueaba el inicio de la reproducción.
2. **Sobrecarga de procesos (`FFmpeg` / disco):** Decodificar y mezclar fragmentos de audio en disco penalizaba el rendimiento en cada oración.
3. **Solución final (~1.5s de arranque):** Se implementó *streaming* progresivo por bloques en memoria (`io.BytesIO`) con descarga concurrente (`asyncio`), entregando el primer fragmento de audio de inmediato mientras el resto de la clase se procesa en paralelo en segundo plano.

---

## 🚀 Características principales

* **Arranque instantáneo (~1.5 segundos):** Implementa *streaming* progresivo por bloques; el primer fragmento de audio se genera y reproduce de inmediato mientras el resto de la clase se procesa en paralelo en segundo plano.
* **Sincronización exacta con el reproductor:** Se acopla directamente al reloj interno del elemento `<video>` de HTML5 (soporta Play, Pausa, adelanto/retroceso en la línea de tiempo y cambios de velocidad de reproducción).
* **Ajuste dinámico de cadencia:** Analiza las marcas de tiempo del archivo `.vtt` original y calcula la velocidad óptima por oración para mantener un ritmo natural sin atropellar las frases.
* **Sin APIs de pago ni archivos temporales:** Utiliza voces neuronales de alta calidad mediante `edge-tts` y ensamblaje binario en memoria (`BytesIO`) sin necesidad de APIs de pago ni archivos temporales en disco.

---

## 🏗️ Arquitectura del sistema

```text
[ Navegador Chrome / Edge (Extensión Manifest V3) ]
        │
        ├─ 1. Detecta la etiqueta <track> (.vtt en español) en el reproductor
        ├─ 2. Envía la URL del .vtt vía HTTP POST (fetch) ──► [ Servidor Local Python (Flask) ]
        │                                                            │
        │                                                            ├─ Parsea timestamps y agrupa oraciones
        │                                                            ├─ Genera Bloque 0 (~1.5s) y lo retorna
        │                                                            └─ Descarga bloques restantes en paralelo (asyncio)
        │
        └─ 3. Sincroniza la pista doblada con <video> y baja el audio original al 8%
```

---

## 🛠️ Requisitos e Instalación

### 1. Configurar el servidor en Python
Clona este repositorio e instala las dependencias necesarias:

```bash
git clone https://github.com/ashley-toloza/coursera-realtime-ai-dubbing
cd coursera-realtime-ai-dubbing
pip install -r requirements.txt
```

Inicia el servidor local:
```bash
python doblaje_google_coursera.py
```

### 2. Configuración del Cliente en el Navegador

El proyecto incluye una **extensión nativa para Chrome/Edge (Manifest V3)** (recomendada para mayor seguridad y cero dependencias externas), además de mantener compatibilidad con gestores de *userscripts*.

#### Opción A: Extensión Nativa de Chrome / Edge (Recomendada)
1. Abre tu navegador y dirígete a `chrome://extensions` (o `edge://extensions`).
2. Activa el interruptor **Modo de desarrollador** en la esquina superior derecha.
3. Haz clic en **Cargar descomprimida** (*Load unpacked*) y selecciona la carpeta `extension/` de este repositorio.
4. *(Recomendado)* Desactiva la reproducción automática (*Autoplay*) en el reproductor de Coursera para asegurar la sincronización inicial del audio.

#### Opción B: Tampermonkey / Violentmonkey (Alternativa para Firefox u otros navegadores)
1. Instala la extensión **Tampermonkey** o **Violentmonkey**.
2. Crea un nuevo script y pega el contenido del archivo `coursera_dubber.user.js`.
3. Guarda con `Ctrl + S`.

---

## 🎯 Uso

1. Mantén corriendo `python doblaje_google_coursera.py` en tu terminal.
2. Abre cualquier clase en video dentro de **Coursera** y asegúrate de tener seleccionados los subtítulos en **Español**.
3. Si usas la **extensión nativa**, la conexión al servidor local es automática. Si usas Tampermonkey, acepta el permiso de red hacia `127.0.0.1`.
4. En ~1.5 segundos comenzará el doblaje sincronizado automáticamente.

### Cambiar la voz o acento
En el archivo `doblaje_google_coursera.py`, puedes modificar la variable `VOZ` por cualquiera de las voces neuronales en español disponibles en Edge TTS:
* `"es-CL-LorenzoNeural"` (Hombre, Chile - Predeterminada)
* `"es-CL-CatalinaNeural"` (Mujer, Chile)
* `"es-MX-JorgeNeural"` (Hombre, México)
* `"es-MX-DaliaNeural"` (Mujer, México)
* `"es-ES-AlvaroNeural"` (Hombre, España)

## 🛠️ Solución de problemas

* **El servidor arranca pero no genera audio o falla al doblar:** Esto suele ocurrir tras actualizaciones de Windows, Microsoft Edge o cambios en el servicio de voz de Microsoft. Actualiza `edge-tts` desde la terminal con:
  ```bash
  python -m pip install -U edge-tts

---

## 📄 Licencia y Derechos de Autor

© 2026 Ashley Toloza. Todos los derechos reservados. Consulta el archivo [COPYRIGHT.md](./COPYRIGHT.md) para más detalles sobre los términos de uso y propiedad intelectual.

