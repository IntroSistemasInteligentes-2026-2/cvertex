# Integración de asistente y entrevistas en React

## Alcance y ejecución

El frontend de `frontend/` conserva Vite, React Router, MUI, `ProfileSession` y los clientes `fetch` existentes. El backend FastAPI sigue siendo la fuente de verdad de perfiles confirmados, ranking, evidencias, preguntas, transcripciones, respuestas, evaluaciones y resumen. React presenta y envía operaciones; no calcula puntuaciones ni valida semánticamente al LLM.

En dos terminales, desde la raíz del proyecto:

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
cd frontend
npm ci
npm run dev
```

Abre `http://127.0.0.1:5173`. Vite redirige `/api/*` a FastAPI y elimina `/api`. `CVERTEX_BACKEND_URL` permite cambiar el destino del proxy de desarrollo. Para producción hacen falta el mismo enrutamiento del API y fallback de rutas React a `index.html`; FastAPI `/` todavía sirve el demostrador HTML separado.

## Archivos y rutas

`src/shared/api/assistant.ts`, `interviews.ts` y `voice.ts` tipan los contratos y usan `client.ts` para JSON y errores HTTP. `voice.ts` envía audio por `FormData` sin fijar `Content-Type`. `RecommendationsPage.tsx` conserva las tarjetas actuales y agrega selección de vacante; `features/asistente/AssistantPanel.tsx` muestra preguntas, explicaciones, advertencias y fuentes; `features/entrevistas/InterviewSetup.tsx` permite elegir cantidad (3–5), motor y modalidad; `InterviewPage.tsx` muestra preguntas, respuestas, evaluaciones y resumen; `VoiceAnswer.tsx` maneja archivo, micrófono y confirmación. `App.tsx` agrega `/entrevistas/:entrevistaId`.

La selección guarda el `ejecucion_id` del ranking junto al ID y versión de la vacante. Solo se usa si el ranking actual sigue siendo `ready` y conserva ese mismo `ejecucion_id`. La consulta compone `confirmed.profile` con `confirmed.reference` (`perfil_id`, `version_perfil`) y envía `ranking.metodo`, que puede ser TF-IDF o E5. El borrador editable no sustituye la instantánea confirmada. Si se cambia de método, perfil o ranking, el panel seleccionado deja de estar disponible.

## Contratos y estados consumidos

- `POST /api/asistente/consultar`: perfil confirmado, vacante y versión, método y pregunta de hasta 500 caracteres. La respuesta distingue `respondida` de `informacion_insuficiente` y presenta `evidencias[]` y `advertencias[]` como texto JSX. El cliente comprueba que los IDs, versiones y método de la respuesta correspondan a la selección.
- `POST /api/entrevistas`: perfil confirmado, vacante, método, `cantidad_preguntas`, `motor` y `modalidad_respuesta`. Al crear, React navega al ID devuelto; no genera IDs localmente.
- `GET /api/entrevistas/{id}`: recupera la sesión SQLite tras recargar, incluso sin ranking React. `POST /respuestas` guarda únicamente respuestas textuales no vacías; `POST /evaluar` evalúa las registradas. El reintento pendiente requiere acción expresa y `?reintentar_pendientes=true`.
- `POST /api/entrevistas/{id}/preguntas/{pregunta_id}/transcripciones`: campo multipart `archivo`. `VoiceAnswer` ofrece WAV, WebM, OGG, MP3 y M4A, previene archivos vacíos o mayores de 10 MiB y limita la grabación a 60 s; FastAPI verifica realmente formato y duración. La transcripción se muestra como **provisional**. `POST /api/entrevistas/{id}/transcripciones/{transcripcion_id}/confirmar` envía `texto_final`; solo su respuesta oficial registra el texto de origen `voz`.

El estado de una entrevista puede ser `preparada`, `en_curso`, `finalizada` o `error`. Las cuatro puntuaciones por respuesta son `pertinencia`, `cobertura`, `razonamiento` y `claridad`, cada una entre 0 y 2. Una respuesta sin evaluación muestra estado pendiente sin puntaje. La entrevista finalizada se consulta sin repetir inferencias. La política de intentos vive en el backend.

Las operaciones muestran cargas separadas: consulta, generación, guardado, transcripción, confirmación y evaluación. Las respuestas antiguas del asistente se limpian antes de otra consulta; la selección tiene una clave de ejecución y las respuestas de una entrevista distinta no reemplazan la vista actual. Ante una operación de entrevista incierta o un conflicto, React solicita `GET` para reconciliar el estado. Los mensajes `detail` del backend se traducen en `client.ts`; el texto del modelo se presenta como JSX escapado. El micrófono se detiene al terminar, cancelar o desmontar el control. La grabación física requiere permisos del navegador y no se probó con un micrófono humano.

## Verificaciones realizadas el 8 de diciembre de 2026

- La corrección de concurrencia del servidor vuelve a leer la sesión y su `revision` después de Whisper, verifica otra vez la pregunta y escribe sobre el estado más reciente. Si una escritura ajena ocurre entre esa lectura y el `UPDATE`, reintenta una vez la escritura con la transcripción ya obtenida. Dos pruebas con solicitudes concurrentes comprueban conservación de otra transcripción/respuesta y conflicto 409 cuando la misma pregunta ya fue respondida; otra prueba cubre el choque de revisión justo antes del `UPDATE`. **352 pruebas y 10 subpruebas del backend aprobadas**; Whisper no se ejecuta en esas pruebas.
- `npm run typecheck` y `npm run build`: aprobados. No hay infraestructura de pruebas de componentes en el frontend; se verificó mediante navegador y API reales.
- Edge headless + Vite + FastAPI + motor de reglas real: perfil manual confirmado → cinco recomendaciones → vacante → entrevista textual de tres preguntas → tres respuestas → tres evaluaciones y resumen. La ruta `/entrevistas/{id}` recuperó el resumen tras recargar. Los puntajes provienen del motor de **reglas**, no de Qwen3.
- Edge headless + Whisper `base` real local: carga de `datos/audio/prueba_es.wav` → texto provisional editable → recarga conservando el estado → confirmación explícita → respuesta de voz registrada → evaluación con reglas. Como el audio dice una frase de prueba ajena a la pregunta, el resumen quedó **0 de 3 evaluadas**, con evaluación pendiente y sin puntajes ficticios. Esto prueba la integración técnica; no demuestra una respuesta oral relevante ni precisión suficiente de STT.
- Asistente en Edge con Qwen3 **real**: la inferencia devolvió HTTP 502 por salida inválida del modelo después de una espera larga. React mostró error controlado sin explicación obsoleta. Una prueba **simulada de la respuesta HTTP** verificó por separado que el panel presenta explicación, fuente, advertencia y `informacion_insuficiente`. La simulación no acredita una inferencia Qwen3 válida.

## Estabilización posterior a React (8 de diciembre de 2026)

El HTTP 502 anterior fue una `InferenciaAsistenteInvalida`, pero esa ejecución no conservó las salidas brutas ni el motivo de cada rechazo. No es posible atribuir retrospectivamente el 502 a una regla concreta. El servicio conserva un único intento de corrección. Ahora registra por salida rechazada la versión `asistente_vacantes_v8`, modelo, intento, cantidad de fuentes disponibles y motivo, sin guardar el CV ni la respuesta completa.

En una reproducción controlada, Qwen3 produjo una respuesta `respondida` con referencias existentes que atribuía compatibilidad del trabajo remoto a la disponibilidad del perfil, pese a que este no declaraba una preferencia de modalidad. El validador la aceptaba. La corrección exige fuentes concordantes del perfil y la vacante cuando se afirma compatibilidad de modalidad o ubicación; el prompt explica esa regla. Tres casos de regresión cubren rechazo y aceptación, y otro comprueba el diagnóstico de los dos intentos agotados. No se relajaron las comprobaciones de requisitos ni se cambió el contrato público.

En Edge headless, React, Vite, FastAPI y Qwen3 **real**, se confirmó un perfil sintético con Python, SQL y 12 meses, se seleccionó la primera vacante TF-IDF y se preguntó qué habilidades coincidían. `POST /asistente/consultar` devolvió **HTTP 200**, `respondida`, **un intento**, **50,98 s**, **seis fuentes** pertinentes (dos habilidades del perfil, dos requisitos de la vacante y dos comprobaciones `cumple` del ranking), sin advertencias. React mostró la explicación y las seis fuentes. Una segunda petición con HTTP 502 **simulado por interceptación del navegador** mostró el error y retiró respuesta y fuentes anteriores. Este caso real aprobado no mide la frecuencia general de fallos; el 502 histórico sigue sin causa específica confirmada.

La suite general terminó con **356 pruebas y 10 subpruebas aprobadas**. `npm run typecheck` y `npm run build` aprobaron. Se recargó en Edge una entrevista textual finalizada por su URL y aparecieron sus tres evaluaciones y resumen. Se recargó una entrevista de voz persistida: la transcripción `base`/CPU/INT8 quedó `generada/confirmada`; `pregunta_id`, `transcripcion_id` y `texto_final` coincidieron con la respuesta `voz` en SQLite. La frase del único WAV disponible (`datos/audio/prueba_es.wav`) es una prueba de audio y no responde a la pregunta de Python; la evaluación permanece pendiente, sin puntaje. Por eso no se completó la validación de una respuesta oral coherente ni se ejecutó EvaluadorLLM para esa grabación. Los reintentos pendientes, la revisión SQLite y el método de ranking siguen cubiertos por pruebas automatizadas.

**Estado para demostración:** el recorrido textual con reglas y esta consulta fundamentada con Qwen3 son demostrables en el entorno local. La demostración de voz como respuesta pertinente requiere una grabación oral en español que conteste una pregunta real, revisión explícita de la transcripción y evaluación posterior. El asistente puede seguir devolviendo 502 si Qwen3 incumple el contrato; el nuevo registro permitirá identificar el motivo de cada intento sin aceptar afirmaciones infundadas.

## Limitaciones

React mantiene perfil y ranking solo en memoria: al recargar `/recomendaciones` se requiere reconstruir o confirmar el perfil; el almacén de perfiles del backend también se pierde al reiniciar el proceso. La entrevista existente sí se recupera por el ID de su URL, pero no hay listado de entrevistas. Una creación de entrevista cuyo `fetch` se interrumpe puede haberse completado en el servidor sin que React reciba el ID; todavía no existe mecanismo de búsqueda de esa sesión. El backend local no tiene autenticación ni cifrado en reposo. Los IDs de entrevista no son autorizaciones. El micrófono físico y una respuesta oral real coherente con una pregunta quedan pendientes de verificación. La fiabilidad de Qwen3 en la consulta real observada requiere diagnóstico del backend antes de declarar terminado el recorrido inteligente completo.
