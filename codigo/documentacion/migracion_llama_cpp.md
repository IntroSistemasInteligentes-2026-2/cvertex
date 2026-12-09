# Migración local de Qwen3 a llama-cpp-python

En la arquitectura actual, ejecuta los comandos Python de esta guía desde `back-end/`, donde están `main.py` y `pyproject.toml`. El transporte se encuentra en `back-end/app/clients/llama_cpp_provider.py` y su configuración en `back-end/app/configuration/llama_cpp.py`. El directorio `models/` de los comandos es `back-end/models/`; se ignora en Git. El README principal contiene el arranque de React y los modelos adicionales.

## Arquitectura

Antes, el asistente y el chatbot usaban `ProveedorOllama`; las entrevistas usaban `ClienteOllama`. Ahora sus fábricas seleccionan el transporte mediante `CVERTEX_LLM_MOTOR`. Los notebooks 06, 07 y 08 usan las mismas fábricas cuando invocan el LLM. `llama_cpp` llama a `llama_cpp.Llama` dentro de Python; `ollama` conserva los clientes HTTP existentes. Los servicios, prompts, esquemas JSON, validadores de fundamentación y rúbricas siguen siendo los mismos. La instancia GGUF se carga al primer uso y se comparte entre solicitudes con igual configuración. Una cerradura limita a una generación simultánea por instancia. Las rutas FastAPI son funciones síncronas, por lo que FastAPI las ejecuta en su grupo de hilos sin bloquear el event loop.

## Instalación en Windows y modelo

El entorno comprobado usa Python 3.12.10 x64, CPU Intel i5-12450H, 8 GB de RAM y una NVIDIA GTX 1650 de 4 GB. Se instaló `llama-cpp-python==0.3.21` con [wheel CPU para Windows](https://github.com/abetlen/llama-cpp-python#pre-built-wheel-new). El wheel 0.3.38 devolvió `0xc000001d` (instrucción ilegal) al iniciar el backend en este equipo; 0.3.21 sí leyó los metadatos del modelo. El grupo opcional `llamacpp` evita imponer esta dependencia a instalaciones que usen Ollama; no altera Whisper ni E5.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[backend,llamacpp]" --only-binary=llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
```

Si no hay wheel compatible, la instalación desde fuentes requiere CMake y Visual Studio Build Tools con compilador C/C++. Para usar GPU se necesita un wheel o compilación compatible con el backend y controladores de la máquina. La GTX 1650 detectada tiene 4 GB de VRAM; se configuró CPU (`CVERTEX_LLAMACPP_GPU_LAYERS=0`) para esta comprobación. Ajuste las capas GPU solo tras comprobar el backend instalado y la memoria disponible. No se presupone CUDA.

El único archivo requerido es [`Qwen3-4B-Instruct-2507-Q4_K_M.gguf`](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/blob/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf), de 2.497.281.120 bytes en esa distribución. Se encontró una copia local compatible en los blobs de Ollama, de 2.497.280.480 bytes: sus metadatos indican `Qwen3 4B Instruct 2507`, arquitectura `qwen3`, cuantización `Q4_K_M` y plantilla de chat. Se reutilizó mediante un enlace físico en `models/`; los pesos locales no requieren que Ollama esté ejecutándose. La diferencia de 640 bytes con la distribución de Unsloth corresponde a un archivo GGUF distinto, por lo que no se afirma igualdad de hash. Si no dispone de la copia local, verifique al menos 3 GB libres y descargue solo el archivo indicado, sin clonar el repositorio:

```powershell
.\.venv\Scripts\hf.exe download unsloth/Qwen3-4B-Instruct-2507-GGUF Qwen3-4B-Instruct-2507-Q4_K_M.gguf --local-dir models
```

`models/` y todos los `*.gguf` están excluidos de Git. El adaptador usa la plantilla de chat de los metadatos GGUF, sin fijar `chat_format`.

## Configuración y arranque

En PowerShell, desde `back-end/`:

```powershell
$env:CVERTEX_LLM_MOTOR = "llama_cpp"
$env:CVERTEX_LLAMACPP_MODEL_PATH = "models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
$env:CVERTEX_LLAMACPP_CTX = "4096"
$env:CVERTEX_LLAMACPP_MAX_TOKENS = "1024"
$env:CVERTEX_LLAMACPP_THREADS = "4"
$env:CVERTEX_LLAMACPP_GPU_LAYERS = "0"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

`CVERTEX_LLAMACPP_TEMPERATURE` vale `0` por defecto. Los valores de este transporte se leen de las variables de entorno del proceso; la configuración de ejemplo anterior se establece en la terminal que inicia Uvicorn. Si falta el GGUF, la ruta o el paquete, el servicio devuelve un error controlado 503 y no cambia automáticamente a Ollama. Los errores de generación y de contexto producen 502; el límite de tokens de salida se configura con `CVERTEX_LLAMACPP_MAX_TOKENS`.

Para usar el motor anterior, configure `$env:CVERTEX_LLM_MOTOR = "ollama"` antes de iniciar la API; siguen disponibles `CVERTEX_OLLAMA_URL`, `CVERTEX_OLLAMA_MODELO` y `CVERTEX_OLLAMA_TIMEOUT`. El valor predeterminado del selector es `llama_cpp`. Las entrevistas conservan su selector funcional `CVERTEX_ENTREVISTA_MOTOR=reglas|llm`; cuando es `llm`, usan el proveedor LLM seleccionado.

## Verificación y límites

Las 134 pruebas focalizadas de transporte, asistente, chatbot y entrevistas pasaron. Tras actualizar el Notebook 06, se repitió solo su prueba de recuperación sin LLM; pasó. Los tres notebooks modificados se comprobaron como JSON válido. La validación semántica de evidencias, fuentes y rúbricas continúa en los servicios existentes después de la generación JSON.

Con el GGUF local y el wheel CPU 0.3.21 se realizó una sola prueba mínima de carga y generación: devolvió `{"ok": true}`. Después se ejecutó una consulta real del chatbot sobre habilidades del perfil: HTTP 200, `respondida` y cuatro fuentes. Una creación real de entrevista con `motor=llm` devolvió HTTP 201 y tres preguntas. Ambas operaciones usaron el mismo archivo GGUF sin iniciar Ollama. La evaluación real de respuestas y una consulta real de `POST /asistente/consultar` quedan sin repetir; sus rutas e interfaces están cubiertas por las pruebas focalizadas, y la generación de evaluación comparte el transporte de la creación de preguntas.

La ejecución dentro del proceso permite limitar tokens y detectar errores de contexto, pero no ofrece un corte seguro de una inferencia C++ ya iniciada equivalente al timeout HTTP de Ollama. Una inferencia local larga ocupa un hilo de FastAPI y la cerradura del modelo hasta terminar; el resto del event loop permanece disponible. Ajuste contexto y tokens según memoria y latencia observadas.
