# CVertex

React es la interfaz principal y FastAPI sirve la API. CVertex permite crear o extraer perfiles profesionales, recomendar vacantes con TF-IDF o E5, analizar ofertas externas, conversar con evidencias y practicar entrevistas por texto o voz. Entrevistas y conversaciones se guardan temporalmente en SQLite; los perfiles web se mantienen en memoria. El catálogo sintético sirve para demostración académica.

## Estructura actual

`back-end/` contiene `main.py`, `pyproject.toml`, `app/`, datos sintéticos y contratos. Dentro de `app/`, `domain/` define DTO y contratos, `service/` implementa recomendaciones, entrevistas, asistente y voz, `useCase/` coordina flujos, `clients/` contiene el proveedor GGUF y `configuration/` sus parámetros. `frontend/` contiene React y Vite. Los antiguos imports `cvertex.*` se expresan como `app.*`; ejecuta los comandos Python desde `back-end/`. [Mapa de la adaptación](documentacion/adaptacion_dev_ref.md).

## Requisitos y modelos

Instala Git, Python **3.12** comprobado (el manifiesto admite `>=3.12,<3.15`; la disponibilidad de wheels para 3.13/3.14 requiere verificación), Node.js **22.12+ de la serie 22 o 24+** y npm. La preparación inicial necesita Internet. Windows 11 x64 es el entorno comprobado para CPU; otros sistemas requieren wheels compatibles. Un equipo con 8 GB de RAM ejecutó Qwen3 por CPU, pero no se ha medido un mínimo para todos los modelos simultáneos. El GGUF ocupa aproximadamente 2,5 GB; reserva espacio adicional para E5, Jobicy, Whisper y el entorno. CUDA y GPU son opcionales.

| Recurso | Necesario para | Preparación y ubicación |
| --- | --- | --- |
| Jobicy, revisión `3507dae643c4027901c9508f4b1f9bec294fc4a5` | Extraer habilidades de PDF | Descarga manual en `back-end/job-skills-extractor/` o ruta `JOBICY_MODEL_DIR` |
| E5 `intfloat/multilingual-e5-base`, revisión `d13f1b27baf31030b7fd040960d60d909913633f` | Rankings `embeddings` y `embeddings_con_requisitos` | Caché local `back-end/.venv/hf/hub` o `CVERTEX_CACHE_MODELOS`; no descarga al primer uso |
| Qwen3-4B-Instruct-2507 Q4_K_M GGUF | Chatbot, asistente y entrevistas `llm` con llama.cpp | Descarga manual en `back-end/models/`; define `CVERTEX_LLAMACPP_MODEL_PATH` |
| faster-whisper `base` | Respuestas por voz | Pesos locales; solo descarga en primer uso con `CVERTEX_WHISPER_PERMITIR_DESCARGA=1` |

El perfil manual, TF-IDF y las entrevistas por reglas permiten probar parte del sistema sin estos pesos. `pip` instala bibliotecas, no los archivos de modelos. Evita instalar `job-skills-extractor/requirements.txt` en el entorno conjunto: las versiones del grupo `extraccion` son compatibles con E5.

## Instalación e inicio rápido — Windows

Desde un clon nuevo, sustituye la URL del repositorio y entra al backend:

```powershell
git clone <URL-DEL-REPOSITORIO> cvertex
cd cvertex\back-end
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple "torch==2.11.0+cpu"
.\.venv\Scripts\python.exe -m pip install -e ".[backend,extraccion,semantico,voz,llamacpp]" --only-binary=llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
.\.venv\Scripts\python.exe -m pip check
Copy-Item ..\.env.example .env
```

Los extras `backend`, `extraccion`, `semantico`, `voz` y `llamacpp` están en `back-end/pyproject.toml`. El wheel CPU `llama-cpp-python==0.3.21` funcionó en el equipo de desarrollo; 0.3.38 produjo `0xc000001d` allí. No cambies de wheel sin comprobar compatibilidad. Para un backend mínimo sin pesos usa `pip install -e ".[backend]"`. `dev` añade herramientas de pruebas y notebooks.

Prepara solo los modelos que vayas a usar. El extra `semantico` instala `hf.exe`:

```powershell
.\.venv\Scripts\hf.exe download jobicy/job-skills-extractor skills_extractor.py decoder.py text_utils.py config.json crf.json skill_aliases.json tokenizer.json model.onnx artifact_manifest.json --revision 3507dae643c4027901c9508f4b1f9bec294fc4a5 --local-dir job-skills-extractor
.\.venv\Scripts\hf.exe download intfloat/multilingual-e5-base model.safetensors config.json modules.json sentence_bert_config.json tokenizer.json tokenizer_config.json special_tokens_map.json sentencepiece.bpe.model 1_Pooling/config.json --revision d13f1b27baf31030b7fd040960d60d909913633f --cache-dir .venv/hf/hub
New-Item -ItemType Directory -Force models | Out-Null
.\.venv\Scripts\hf.exe download unsloth/Qwen3-4B-Instruct-2507-GGUF Qwen3-4B-Instruct-2507-Q4_K_M.gguf --local-dir models
```

Comprueba `Test-Path job-skills-extractor/model.onnx`, `Test-Path .venv/hf/hub/models--intfloat--multilingual-e5-base` y `Test-Path models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf` para los modelos descargados. Qwen3 y Whisper no fijan revisión remota en estos comandos: conserva hash local si necesitas reproducción exacta. Para Whisper, usa `hf.exe download Systran/faster-whisper-base --local-dir .cache/modelos/whisper-base`, define `CVERTEX_WHISPER_MODELO=.cache/modelos/whisper-base` en la terminal y comprueba `model.bin`. La carga predeterminada usa CPU INT8 y no descarga pesos sin permiso explícito.

**Terminal 1, desde `back-end/`:**

```powershell
$env:CVERTEX_LLM_MOTOR = "llama_cpp"
$env:CVERTEX_LLAMACPP_MODEL_PATH = "models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Documentación API: <http://127.0.0.1:8000/docs>. **Terminal 2, desde la raíz del clon:**

```powershell
cd frontend
npm ci
npm run dev
```

React: <http://localhost:5173>. Vite envía `/api/*` a FastAPI quitando `/api`; `CVERTEX_BACKEND_URL` cambia el destino. SQLite, Whisper, TTS del navegador y Qwen3 con llama.cpp no son servicios separados. Ollama sí lo es cuando se selecciona expresamente. `GET /` del backend conserva el demostrador HTML histórico.

## Configuración CPU, GPU y variables

`back-end/app/configuration/settings.py` carga `back-end/.env` para `JOBICY_MODEL_DIR`, catálogo, retención, límites de PDF y `CVERTEX_ASISTENTE_VALIDACION_ESTRICTA`. Las variables explícitas del proceso tienen prioridad sobre `.env`. El proveedor Qwen3 y Whisper leen `os.getenv` directamente: **copiar `.env.example` no aplica sus variables**; defínelas en la terminal que inicia FastAPI. `CATALOGO_VACANTES` apunta por defecto a `datos/sinteticos/recomendadores/vacantes.json` dentro de `back-end/`; `CVERTEX_RETENCION_HORAS` predetermina 24. No subas `.env`, audios ni pesos al repositorio.

| Variable de proceso | Valor inicial |
| --- | --- |
| `CVERTEX_LLM_MOTOR` | `llama_cpp`; `ollama` es opcional |
| `CVERTEX_ASISTENTE_VALIDACION_ESTRICTA` | `0` (predeterminado): modo experimental; entrega texto del modelo sin validar evidencias. Las respuestas pueden ser imprecisas. `1`: restaura la validación estricta y sus reintentos. Aplica al chatbot y a `/asistente/consultar`. |
| `CVERTEX_LLAMACPP_MODEL_PATH` | Obligatoria para el GGUF local, sin valor predeterminado |
| `CVERTEX_LLAMACPP_CTX`, `CVERTEX_LLAMACPP_MAX_TOKENS`, `CVERTEX_LLAMACPP_TEMPERATURE` | `4096`, `1024`, `0` |
| `CVERTEX_LLAMACPP_THREADS`, `CVERTEX_LLAMACPP_THREADS_BATCH` | `4`, `4` |
| `CVERTEX_LLAMACPP_BATCH`, `CVERTEX_LLAMACPP_UBATCH` | `512`, `512` |
| `CVERTEX_LLAMACPP_DEVICE`, `CVERTEX_LLAMACPP_GPU_LAYERS` | `cpu`, `0` |
| `CVERTEX_WHISPER_MODELO`, `CVERTEX_WHISPER_PERMITIR_DESCARGA` | `base`, `0` |
| `CVERTEX_OLLAMA_URL`, `CVERTEX_OLLAMA_MODELO`, `CVERTEX_OLLAMA_TIMEOUT` | Solo si eliges Ollama |

CPU es la opción portátil. En el equipo de desarrollo, 8 hilos de generación y batch mejoraron una prueba corta; no se imponen a otros equipos. `DEVICE=auto` con capas GPU positivas intenta aceleración si el backend la admite y registra el cambio a CPU si falla la carga; `gpu` explícito falla si no puede acelerar. La instalación GPU 0.3.21 en Windows no está validada. [Mediciones y límites](documentacion/optimizacion_llama_cpp.md).

## Recorrido y diagnóstico

En React crea un perfil manual o carga un PDF si preparaste Jobicy, revisa el perfil y genera recomendaciones. E5 exige su caché; TF-IDF no. Abre el chatbot desde una vacante o entrevista; usa Qwen3 u Ollama configurado. Practica una entrevista con reglas para evitar la espera de Qwen3, o selecciónalo explícitamente. Escucha preguntas con TTS del navegador. Para voz prepara Whisper, graba y **confirma** la transcripción antes de evaluar. Consulta los resultados desde el chatbot. El análisis de ofertas externas también está disponible. [Contratos de entrevista](documentacion/integracion_07.md), [chatbot](documentacion/chatbot_orientacion_profesional.md), [voz](documentacion/integracion_08.md), [temporalidad y TTS](documentacion/fase_intermedia_temporalidad_tts.md).

Ante `jobicy_no_configurado`, comprueba directorio y `model.onnx`; ante dependencias ausentes, usa `pip check`. Ante modelo E5 no disponible, comprueba revisión y caché local. Ante GGUF inexistente o wheel incompatible, comprueba ruta, versión y arquitectura; `0xc000001d` se observó con un wheel incompatible. En CPU lenta, ajusta hilos tras medir o usa reglas; las salidas inválidas de Qwen3 tienen una regeneración y respaldo validado. Para Whisper comprueba `model.bin` o caché; para micrófono y TTS, permisos y voces del navegador. Si falla el proxy, revisa puertos 8000/5173 y `CVERTEX_BACKEND_URL`. HTTP 410 indica una sesión temporal vencida; revisa la retención antes de tocar SQLite.

Los notebooks de diagnóstico, recomendación, evaluación, asistente, entrevista y voz siguen en `notebooks_recomendacion/` y `notebooks/`; usa el kernel del entorno de `back-end/` y ejecuta desde esa carpeta para resolver `app.*` y los datos. Los scripts de piloto y muestras están en `back-end/app/script/` (`python -m app.script.piloto`). [Protocolo académico de evaluación](documentacion/incremento_04.md).
