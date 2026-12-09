# Rendimiento de llama-cpp-python en CVertex

## Configuración y referencia

El equipo medido usa Windows 11, i5-12450H, 8 GB de RAM, GTX 1650 de 4 GB y `llama-cpp-python==0.3.21` CPU. El GGUF Qwen3-4B-Instruct-2507 Q4_K_M ocupa 2.497.280.480 bytes. La configuración inicial era `n_ctx=4096`, `n_threads=4`, `n_gpu_layers=0`, `max_tokens=1024`; batch y batch threads usaban los valores de la biblioteca. Una entrevista previa de cuatro preguntas tardó 694,2 s: Qwen3 generó 829 y 748 tokens y después se usaron reglas. Ese tiempo incluye dos inferencias y no se dispone de desglose anterior.

Se comparó la **misma solicitud corta**, JSON restringido y límite de 64 tokens, en procesos separados. Cada resultado produjo 34 tokens. Las cifras son una observación por configuración, no una distribución estadística. `prompt_s` y `generacion_s` proceden de `llama_perf_context`; `total_s` incluye carga del modelo.

| Hilos generación/batch | Carga (s) | Prompt: 39 tokens (s) | Generación: 34 tokens (s) | Tokens/s | Total (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 / 4 | 9,26 | 4,50 | 15,59 | 2,18 | 34,14 |
| 6 / 6 | 7,68 | 1,85 | 6,44 | 5,28 | 19,40 |
| 8 / 8 | 5,03 | 1,75 | 5,12 | 6,63 | 14,50 |
| 12 / 12 | No registrada | 2,01 | 5,80 | 5,86 | 14,89 |

La carga varía entre procesos y no permite atribuir toda la reducción de tiempo a los hilos. La mejora de generación medida de 4 a 8 hilos fue de 2,18 a 6,63 tokens/s en esta solicitud. Los tiempos de inferencia, sin carga, fueron 24,10, 11,14, 9,18 y 10,27 s respectivamente. No se midió RAM del proceso. `nvidia-smi` mostró 0 MiB de VRAM ocupada antes de las pruebas; no se midió VRAM durante inferencia. El tamaño del archivo GGUF no equivale a memoria total necesaria: contexto y buffers agregan consumo.

Se hizo una única comprobación representativa posterior con cuatro preguntas, la misma vacante sintética de mantenimiento de APIs, modalidad voz, `n_ctx=4096`, salida máxima 1024 y 8 hilos. El prompt tuvo 622 tokens y tardó 16,41 s en procesarse; Qwen3 generó 818 tokens en 135,51 s (6,04 tokens/s). La llamada de inferencia tardó 204,02 s y el flujo completo 209,71 s. La primera salida pasó el contrato, sin regeneración ni respaldo. Frente a los 694,2 s anteriores, la diferencia observada es 484,49 s, pero incluye además la eliminación de un segundo intento y del respaldo; por ello no se atribuye toda la diferencia al ajuste de hilos. La comparación corta de 4 y 8 hilos es la evidencia aislada de mejora de velocidad del motor.

## Cambios

El proveedor en `back-end/app/clients/llama_cpp_provider.py` registra carga, espera del bloqueo, tokens de entrada y salida, tiempo del prompt, tiempo de generación, tokens/s, reutilización del grafo de cálculo informada por llama.cpp, terminación y tiempo total, sin texto de usuario. Entrevistas y chatbot registran duración de validación e intentos; el endpoint de creación registra duración total. El modelo sigue compartido y serializado por configuración. La biblioteca ya compara prefijos de tokens en su método `generate`; no se añadió un caché propio que pudiera mezclar contextos de usuarios. Los reintentos y validadores existentes permanecen.

`CVERTEX_LLAMACPP_DEVICE=cpu|auto|gpu` elige dispositivo. CPU es el valor predeterminado universal. `auto` intenta GPU solo si el backend declara soporte y hay capas configuradas; si la inicialización falla, registra el cambio y carga CPU. `gpu` explícito falla si el backend no soporta GPU o si se configuran cero capas. No cambia a Ollama. `CVERTEX_LLAMACPP_THREADS`, `CVERTEX_LLAMACPP_THREADS_BATCH`, `CVERTEX_LLAMACPP_CTX`, `CVERTEX_LLAMACPP_BATCH`, `CVERTEX_LLAMACPP_UBATCH` y `CVERTEX_LLAMACPP_GPU_LAYERS` permiten ajuste sin editar código. Los valores predeterminados siguen siendo 4, 4, 4096, 512, 512 y 0. `max_tokens=1024` no cambió.

En este **equipo medido**, usar `CVERTEX_LLAMACPP_THREADS=8` y `CVERTEX_LLAMACPP_THREADS_BATCH=8` dio el mejor microbenchmark corto. La recomendación no se aplica a otros computadores automáticamente. Para la demostración, React inicia entrevistas en reglas; Qwen3 sigue disponible como elección explícita, con indicador de carga y aviso de respaldo.

## GPU y portabilidad

`nvidia-smi` detectó la GTX 1650, controlador 610.91 y 4096 MiB de VRAM. El wheel CPU instalado informa `llama_supports_gpu_offload() == False`. Los [índices oficiales cu121](https://abetlen.github.io/llama-cpp-python/whl/cu121/llama-cpp-python/) y [cu124](https://abetlen.github.io/llama-cpp-python/whl/cu124/llama-cpp-python/) listan 0.3.21 para Linux, sin wheel Windows para esa versión. Por ello no se reemplazó la instalación funcional ni se hizo benchmark GPU. La compatibilidad de un wheel nuevo o una compilación CUDA en este equipo, incluido el riesgo de `0xc000001d` observado con 0.3.38, queda sin verificar. Tampoco se puede asumir que 4 GB admitan todas las capas.

Para un equipo sin GPU, instale el extra `llamacpp` con un wheel CPU compatible y configure la ruta GGUF; deje `DEVICE=cpu`. Para un equipo con backend CUDA **ya comprobado en un entorno aislado**, configure `DEVICE=auto` y un número de capas positivo, empezando con descarga parcial y midiendo VRAM. Use `DEVICE=gpu` solo cuando se desee fallar explícitamente si no hay aceleración. La lógica de CVertex y los contratos son los mismos en ambos dispositivos.

## Límites

La velocidad del microbenchmark no predice linealmente una entrevista larga: el esquema JSON, el tamaño del prompt y la validación cambian el costo. La salida de cuatro preguntas debe seguir validándose; la mejora de hilos no garantiza evitar `pregunta_llm_no_anclada`. Los 209,71 s siguen siendo largos para interacción inmediata en este equipo. No se aumentó contexto ni se redujo la salida máxima. No se cambiaron prompts de chatbot o evaluación sin una medición que demostrara beneficio y mantuviera la fundamentación.
